# Giriş Kalkanları ve Risk Geometrisi — Uygulama Planı (B fazı)

> **Hermes için:** Görevleri sırayla, TDD ile uygula (önce kırmızı test → kod → yeşil → commit). Her görev ayrı commit. Dağıtım en sonda, tek seferde. **Push yalnızca kullanıcı onayıyla.** Uygulamaya başlamadan önce §8'deki kararlar onaylanmış olmalı (kullanıcı "başla" der).

**Amaç:** 26.11 işlem analizinde (`vault/04_Gelisme_ve_Hafiza/Islem_Analizi_2026-11-26.md`) bulunan sorunları kapatmak. Bu sorunlar şunlar: engellenen adayların kaydedilmemesi, açık riskin devre kesicide yok sayılması, tatil ve seans dışı işlemler, bölgeden kaçmış fiyatla giriş, gürültü içindeki stoplar ve sabit lot, bir de RSI tavanının etkisiz olması.

**Mimari:** Yeni saf modül `src/execution/entry_guards.py`: seans, bölge mesafesi ve yapısal SL hesabı. Ağ ve DB kullanmaz; ileride Strateji Laboratuvarı da aynı fonksiyonları import edebilir. Ayarlar mevcut desenle tutulur: pydantic `EntryGuardConfig` → KV `entry_guard_config` → `AutopilotEngine._load_config()` → `GET/PUT /operations/entry-guards` → Strateji sayfasında yeni akordiyon. Her ret, yeni `entry_rejections` tablosuna günlük ve tekrar sayaçlı olarak yazılır.

**Teknoloji:** Python 3.11, FastAPI, pydantic v2, SQLite (UPSERT), mevcut `ui/index.html` (vanilla JS + Tailwind). **Yeni paket yok.**

---

## 0. Bağlam ve doğrulanmış öncüller

Hepsi 26.11 12:50 UTC'de kodda kontrol edildi.

| Öncül | Durum | Kanıt |
|---|---|---|
| Test tabanı | **187 passed** | `PYTHONPATH=. .venv/bin/pytest tests -q` |
| Aday döngüsü | Yalnızca `run_cycle` sonucu `blocked` listesine yazıyor; DB kaydı yok. Bekleme süresi ve rollover sessizce `continue` | `src/execution/autopilot_engine.py:705-792` |
| Sabit SL ve lot | XAU 6,0 / NAS 50 / JPY 0,35 / FX 0,0020; lot XAU 0,5, diğerleri 1,0 | `autopilot_engine.py:733-744, 777` |
| Devre kesici | `daily_net = bugünkü kapanışlar + yüzen PnL`; açık işlemlerin **stop riski** hesaba katılmıyor | `autopilot_engine.py:564-572` |
| En fazla 5 pozisyon | `len(open_trades) < 5`; `open_trades` döngü başında okunuyor, aynı döngüde açılanlar sayılmıyor | `autopilot_engine.py:702, 770, 776` |
| Haber bekçisi | `impact` yalnızca HIGH/MEDIUM, diğerleri LOW. FF `Holiday` olayları LOW sayılıp **yok sayılıyor** | `src/ml/news_guard.py:67-73` |
| Takvimde tatil | Var: `Bank Holiday, USD, 2026-11-26T08:00:00-05:00, Holiday` | `data/cache/economic_calendar.json` |
| "OB test edildi" | Yalnızca **son H1 mumunun** fitili bölgeye değiyor mu diye bakıyor; canlı fiyat o an bölgeden uzak olabilir | `src/execution/screener_engine.py:164-175` |
| RSI tavanı | `score = min(score, 45)` SMC puanlarından **önce** çalışıyor; OB(25)+FVG(15) sonradan ekleniyor | `screener_engine.py:138-152` |
| Aday alanları | `atr14`, `bar_time`, `ob_top`, `ob_bottom`, `ob_created_at` var | `screener_engine.py:28-36` |
| Ayar deseni | `CircuitBreakerConfig` → KV → `_load_config` → `save_*` → route; bozuk KV'de varsayılan | `settings_schema.py:139-145`, `autopilot_engine.py:301-305, 330-334`, `routes.py:137-181` |
| Bilgi Bankası | `/knowledge` bölümleri `routes.py:604-680` içinde; skorlama bölümü yok | `routes.py:604` |
| Strateji akordiyonu | 5 bölüm; `STRATEGY_SECTIONS` dizisi ve `tests/test_ui_strategy_accordion.py` id listeleri | `ui/index.html:640-690, 1914-1920` |
| Test yardımcıları | `ap` fixture'ı (`tests/conftest.py:41-58`), `tests/helpers_ap.py` (`FakeScreener`, `cand`, `open_trade`). Ayrıca `tests/test_autopilot_lifecycle.py:37` içinde ayrı bir `env` fixture'ı var | — |
| Eşzamanlı plan | `.hermes/plans/2026-11-26_102500-smc-lab-uygulama-plani.md` (Lab; başka oturum). Bu plan Lab ile çakışmaz: canlı paper otopilotun risk ve geometri düzeltmeleridir | — |

**Kapsam dışı:**
- Korelasyon kalkanı ve ask/bid girişi: kullanıcı reddetti.
- Kurulum yön değiştirince çıkış (analizdeki madde 11): Lab'a bırakıldı.
- Reddedilen adayların varsayımsal sonuçlarının ölçülmesi: Lab G6/L9 gölge modu.

---

## 1. Bugün bu paket açık olsaydı (elle hesap, yalnızca örnek)

Tablodaki sayılar tek günlük 7 işlemden hesaplandı. Bu, bir **kenar (edge) kanıtı değildir**.

| # | Saat UTC | Sonuç | Engelleyecek kalkan |
|---|---|---|---|
| 96 USDJPY SELL | 00:00 | açık | Seans dışı (eski kodla açıldı) |
| 97 XAUUSD BUY | 02:21 | −301,90 | Seans dışı. Yapısal SL 1,28 ATR olurdu (girişten sonraki en kötü düşüş ≈30 puan = 0,80 ATR; stop olmazdı) |
| 98 NAS100 BUY | 05:32 | −50,73 | Seans dışı, USD tatili, RSI 71 tavanı. Yapısal SL ile lot 2,19 olurdu ve **−460 $** kaybedilirdi |
| 99 XAUUSD SELL | 06:16 | −302,85 | Seans dışı, bölgeden kaçmış (0,47 ATR) |
| 100 EURUSD BUY | 07:45 | açık | Bölgeden kaçmış (1,26 ATR) |
| 101 GBPUSD BUY | 09:22 | açık | Yapısal SL 2,05 ATR olurdu; `max_sl_atr`=2,0 ile reddedilir |
| 102 XAUUSD SELL | 10:18 | açık | Bölgeden kaçmış (0,28 ATR) ve açık risk (en kötü gün −1.575 $ < −1.500 $) |

**Sonuç:** Paket bugün 7 işlemin **hiçbirini** açmazdı. Bu, filtrelerin sıkı olabileceğini de gösterir. Bu yüzden `guards_mode="observe"` seçeneği var (strateji filtreleri yalnızca kaydeder, engellemez) ve 5 işlem günü sonunda ret defteriyle gözden geçirme öneriliyor (§8 K-B4).

---

## 2. Uygulama sırası

T1 ayarlar → T2 ret defteri ve döngü düzeni → T3 seans → T4 tatil → T5 açık risk → T6 bölge yakınlığı → T7 yapısal SL ve riskten lot → T8 skor v1.1 ve Bilgi Bankası → T9 UI → T10 dağıtım ve vault.

Her görevin sonunda tam paket çalıştırılır. Beklenen kümülatif sayılar: T1 **193**, T2 **200**, T3 **208**, T4 **218**, T5 **224**, T6 **230**, T7 **243**, T8 **246**, T9 **247** passed.

**Ortak komutlar:**
```bash
cd /opt/data/Sinyalci_Mumcu
PYTHONPATH=. .venv/bin/pytest tests -q          # tam paket (PYTHONPATH şart)
PYTHONPATH=. .venv/bin/pytest tests/<dosya> -q  # tek dosya
```

---

## T1 — `EntryGuardConfig` ayarı, kalıcılık, API ve test nötrleştirme

**Amaç:** Bütün kalkanlar için tek ayar modeli. Mevcut testler eski davranışı sabitlemeye devam eder.

**Dosyalar:**
- Değişecek: `src/common/settings_schema.py` (`CircuitBreakerConfig` sonrası, satır 145)
- Değişecek: `src/execution/autopilot_engine.py` (importlar, sabitler, `_load_config`, yeni metotlar)
- Değişecek: `src/api/routes.py` (import satırı 8-14, yeni route'lar `override-today` sonrası, satır 181)
- Değişecek: `tests/helpers_ap.py`, `tests/conftest.py`
- Yeni test: `tests/test_entry_guard_config.py`

**Adım 1 — Kırmızı test.** `tests/test_entry_guard_config.py`:
```python
"""B-T1 — Giriş kalkanı ayarları: doğrulama, kalıcılık, API."""
import pytest
from fastapi.testclient import TestClient

from src.common.settings_schema import EntryGuardConfig

pytestmark = pytest.mark.entry_guards


def test_defaults():
    c = EntryGuardConfig()
    assert (c.guards_mode, c.session_filter_enabled, c.session_start_utc, c.session_end_utc) == ("enforce", True, 7, 16)
    assert (c.holiday_mode, c.open_risk_breaker, c.zone_proximity_atr) == ("index_only", True, 0.25)
    assert (c.sl_mode, c.sl_buffer_atr, c.min_sl_atr, c.max_sl_atr, c.tp_rr) == ("structural", 0.25, 0.5, 2.0, 2.0)


def test_session_end_must_follow_start():
    with pytest.raises(ValueError):
        EntryGuardConfig(session_start_utc=10, session_end_utc=9)


def test_max_sl_must_exceed_min():
    with pytest.raises(ValueError):
        EntryGuardConfig(min_sl_atr=1.0, max_sl_atr=1.0)


def test_persist_and_reload(ap):
    from src.execution.autopilot_engine import AutopilotEngine
    engine, db, screener, _ = ap
    engine.save_entry_guard_config(EntryGuardConfig(session_start_utc=8))
    assert engine.entry_cfg.session_start_utc == 8
    assert AutopilotEngine(db=db, screener=screener).entry_cfg.session_start_utc == 8


def test_corrupt_kv_falls_back_to_defaults(ap):
    from src.execution.autopilot_engine import AutopilotEngine, ENTRY_GUARD_KV_KEY
    engine, db, screener, _ = ap
    db.set_kv(ENTRY_GUARD_KV_KEY, "{bozuk")
    assert AutopilotEngine(db=db, screener=screener).entry_cfg == EntryGuardConfig()


def test_api_roundtrip():
    from src.api.main import create_app
    client = TestClient(create_app())
    cfg = client.get("/api/v1/operations/entry-guards").json()["config"]
    cfg["session_end_utc"] = 17
    r = client.put("/api/v1/operations/entry-guards", json=cfg)
    assert r.status_code == 200 and r.json()["config"]["session_end_utc"] == 17
    assert client.put("/api/v1/operations/entry-guards", json=dict(cfg, session_start_utc=18)).status_code == 422
```

**Adım 2 — Kırmızıyı doğrula.**
Çalıştır: `PYTHONPATH=. .venv/bin/pytest tests/test_entry_guard_config.py -q`
Beklenen: toplama hatası, `ImportError: cannot import name 'EntryGuardConfig'`.

**Adım 3a — Model.** `src/common/settings_schema.py`, `CircuitBreakerConfig` sınıfından hemen sonra:
```python
class EntryGuardConfig(BaseModel):
    """Giriş kalkanları (B fazı) — DB KV 'entry_guard_config' içinde saklanır."""
    guards_mode: Literal["enforce", "observe"] = Field(
        default="enforce",
        description="Strateji filtreleri (seans, bölge yakınlığı, SL bandı): enforce = engeller, observe = yalnızca kaydeder")
    session_filter_enabled: bool = Field(default=True, description="Yeni işlem yalnızca seans penceresinde açılır")
    session_start_utc: int = Field(default=7, ge=0, le=23, description="Seans başlangıcı (UTC saat, dahil)")
    session_end_utc: int = Field(default=16, ge=1, le=24, description="Seans bitişi (UTC saat, hariç)")
    holiday_mode: Literal["off", "index_only", "all"] = Field(
        default="index_only", description="Banka tatili: kapalı / yalnızca endeksler / ilgili tüm semboller")
    open_risk_breaker: bool = Field(
        default=True, description="Açık işlemler + yeni işlem stop olursa günlük limit aşılacaksa yeni işlem açma")
    zone_proximity_atr: float = Field(
        default=0.25, ge=0.0, le=2.0, description="Canlı fiyat OB yakın kenarından en fazla bu kadar ATR dışarıda olabilir (0 = kapalı)")
    sl_mode: Literal["fixed", "structural"] = Field(
        default="structural", description="fixed: sabit pip SL + sabit lot (eski); structural: OB uzak kenarı + tampon, lot %risk'ten")
    sl_buffer_atr: float = Field(default=0.25, ge=0.0, le=1.0, description="Yapısal SL tamponu (ATR)")
    min_sl_atr: float = Field(default=0.5, ge=0.1, le=2.0, description="Yapısal SL en az (ATR); altı gürültü")
    max_sl_atr: float = Field(default=2.0, ge=0.5, le=5.0, description="Yapısal SL en çok (ATR); üstü reddedilir")
    tp_rr: float = Field(default=2.0, ge=1.0, le=5.0, description="TP1 = giriş ± tp_rr × R")

    @field_validator("session_end_utc")
    @classmethod
    def _end_after_start(cls, v, info):
        if v <= info.data.get("session_start_utc", 0):
            raise ValueError("session_end_utc, session_start_utc'den büyük olmalı")
        return v

    @field_validator("max_sl_atr")
    @classmethod
    def _max_above_min(cls, v, info):
        if v <= info.data.get("min_sl_atr", 0.0):
            raise ValueError("max_sl_atr, min_sl_atr'den büyük olmalı")
        return v
```
(`Literal`, `Field` ve `field_validator` dosyanın 2-3. satırlarında zaten import ediliyor.)

**Adım 3b — Motor.** `src/execution/autopilot_engine.py`:
- Satır 14'ü şununla değiştir: `from src.common.settings_schema import SignalLifecycleConfig, CircuitBreakerConfig, EntryGuardConfig`
- Satır 21'in (`TRADED_ZONE_TTL = ...`) altına ekle: `ENTRY_GUARD_KV_KEY = "entry_guard_config"`
- `_load_config` içinde `self._load_traded_zones()` satırının (309) altına ekle: `self.entry_cfg = self._load_entry_guard_config()`
- `save_circuit_breaker_config` metodundan önce (satır 330) ekle:
```python
    # ---------- B: giriş kalkanları ----------
    def _load_entry_guard_config(self) -> EntryGuardConfig:
        raw = self.db.get_kv(ENTRY_GUARD_KV_KEY, "")
        try:
            return EntryGuardConfig.model_validate_json(raw) if raw else EntryGuardConfig()
        except Exception:
            return EntryGuardConfig()

    def save_entry_guard_config(self, cfg: EntryGuardConfig) -> EntryGuardConfig:
        """Giriş kalkanı ayarlarını kalıcı yazar ve çalışan motora anında uygular."""
        self.db.set_kv(ENTRY_GUARD_KV_KEY, cfg.model_dump_json())
        self.entry_cfg = cfg
        return cfg
```

**Adım 3c — API.** `src/api/routes.py`:
- Import bloğunda `CircuitBreakerConfig,` satırının altına `EntryGuardConfig,` ekle.
- `override_circuit_breaker_today` fonksiyonundan sonra ekle:
```python
@router.get("/operations/entry-guards")
def get_entry_guards():
    """Giriş kalkanı ayarları (seans, tatil, açık risk, bölge yakınlığı, SL yöntemi)."""
    return {"config": autopilot_engine.entry_cfg.model_dump()}


@router.put("/operations/entry-guards")
def update_entry_guards(cfg: EntryGuardConfig):
    """Kaydeder (DB KV) ve çalışan otopilot motoruna anında uygular."""
    saved = autopilot_engine.save_entry_guard_config(cfg)
    return {"status": "ok", "config": saved.model_dump()}
```

**Adım 3d — Test yardımcıları.**

`tests/helpers_ap.py` dosyasının sonuna ekle:
```python
def guards(**overrides):
    """Yalnızca test edilen kalkanı açan EntryGuardConfig: diğerleri kapalı, eski sabit SL planı."""
    from src.common.settings_schema import EntryGuardConfig
    base = dict(guards_mode="enforce", session_filter_enabled=False, holiday_mode="off",
                open_risk_breaker=False, zone_proximity_atr=0.0, sl_mode="fixed")
    base.update(overrides)
    return EntryGuardConfig(**base)
```

`tests/conftest.py` içinde `import pytest  # noqa: E402` satırının altına ekle:
```python
def pytest_configure(config):
    config.addinivalue_line("markers", "entry_guards: giriş kalkanlarını gerçek ayarla test eder (nötr ayar uygulanmaz)")


@pytest.fixture(autouse=True)
def _neutral_entry_guards(request, monkeypatch):
    """Eski testler eski giriş davranışını sabitler (kalkanlar kapalı, sabit SL).
    Yeni kalkan testleri @pytest.mark.entry_guards ile gerçek yükleyiciyi kullanır."""
    if request.node.get_closest_marker("entry_guards"):
        return
    from helpers_ap import guards
    from src.execution.autopilot_engine import AutopilotEngine
    monkeypatch.setattr(AutopilotEngine, "_load_entry_guard_config", lambda self: guards())
```
Neden gerekli: `ap`, `env` (`test_autopilot_lifecycle.py`) ve `test_news_service._engine` fixture'ları gerçek saatte çalışır. Varsayılan seans filtresi açık olursa bu testler günün saatine göre kırılır. Varsayılan yapısal SL de OB alanı olmayan adayları reddeder.

**Adım 4 — Yeşil.**
- `PYTHONPATH=. .venv/bin/pytest tests/test_entry_guard_config.py -q` → `6 passed`
- Tam paket → `193 passed`

**Adım 5 — Commit.**
```bash
git add src/common/settings_schema.py src/execution/autopilot_engine.py src/api/routes.py tests/helpers_ap.py tests/conftest.py tests/test_entry_guard_config.py
git commit -m "feat(guards): EntryGuardConfig (KV entry_guard_config) + GET/PUT /operations/entry-guards; neutral guards for legacy tests (B-T1)"
```

---

## T2 — Ret defteri (`entry_rejections`) ve aday döngüsünün düzeni

**Amaç:** İşlem eşiğini geçen (skor ≥ 75) her aday, hangi nedenle açılmadıysa günlük olarak kaydedilir. Bekleme süresi, rollover, açık pozisyon ve en fazla pozisyon nedenleri de görünür olur.

**Dosyalar:**
- Değişecek: `src/storage/db_manager.py` (`_init_sqlite` içinde `conn.commit()` öncesi, satır 146; yeni metotlar `set_kv` sonrasında)
- Değişecek: `src/execution/autopilot_engine.py` (sabit, `fixed_trade_plan`, `_block`, `_record_rejection`, `_guard_hit`, döngü 705-792)
- Değişecek: `src/api/routes.py` (satır 3 importu, yeni route `/autopilot/scan-now` sonrasında)
- Yeni test: `tests/test_entry_rejections.py`

**Adım 1 — Kırmızı test.** `tests/test_entry_rejections.py`:
```python
"""B-T2 — Engellenen adaylar günlük ret defterine yazılır; tekrarlar sayılır."""
import asyncio
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from helpers_ap import cand, open_trade


def _bar():
    return datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0).isoformat()


def _today(engine):
    from src.execution.autopilot_engine import compute_day_start, day_label
    b = engine.circuit_cfg.day_boundary
    return day_label(compute_day_start(datetime.now(timezone.utc), b), b)


def _drift_cand():
    return cand(setup="SELL", price=1.30632, atr14=0.0019, bar_time=_bar())


def test_rejection_recorded_with_reason(ap):
    engine, db, screener, prices = ap
    prices["GBPUSD"] = 1.30870
    screener.next_candidates = [_drift_cand()]
    asyncio.run(engine.run_cycle())
    rows = db.get_entry_rejections(_today(engine))
    assert len(rows) == 1
    r = rows[0]
    assert (r["symbol"], r["setup"], r["reason"], r["hits"], r["score"]) == ("GBPUSD", "SELL", "FEED_DRIFT", 1, 80)
    assert r["live_price"] == 1.30870


def test_repeated_rejection_increments_hits(ap):
    engine, db, screener, prices = ap
    prices["GBPUSD"] = 1.30870
    screener.next_candidates = [_drift_cand()]
    asyncio.run(engine.run_cycle())
    asyncio.run(engine.run_cycle())
    rows = db.get_entry_rejections(_today(engine))
    assert len(rows) == 1 and rows[0]["hits"] == 2


def test_non_qualifying_not_logged(ap):
    engine, db, screener, prices = ap
    prices["GBPUSD"] = 1.30870
    screener.next_candidates = [cand(score=60, price=1.30632, atr14=0.0019, bar_time=_bar())]
    asyncio.run(engine.run_cycle())
    assert db.get_entry_rejections(_today(engine)) == []


def test_cooldown_logged(ap):
    engine, db, screener, prices = ap
    prices["GBPUSD"] = 1.3100
    engine.set_symbol_cooldown("GBPUSD", 15)
    screener.next_candidates = [cand(price=1.3100, atr14=0.0020, bar_time=_bar())]
    res = asyncio.run(engine.run_cycle())
    assert {"symbol": "GBPUSD", "reason": "COOLDOWN"} in res["blocked"]


def test_open_position_logged(ap):
    engine, db, screener, prices = ap
    prices["GBPUSD"] = 1.3100
    open_trade(db)
    screener.next_candidates = [cand(price=1.3100, atr14=0.0020, bar_time=_bar())]
    res = asyncio.run(engine.run_cycle())
    assert {"symbol": "GBPUSD", "reason": "OPEN_POSITION"} in res["blocked"]


def test_max_positions_counts_trades_opened_this_cycle(ap):
    engine, db, screener, prices = ap
    for s in ["EURUSD", "USDJPY", "XAUUSD", "NAS100", "AUDUSD"]:
        open_trade(db, symbol=s)
    prices["GBPUSD"] = 1.3100
    screener.next_candidates = [cand(price=1.3100, atr14=0.0020, bar_time=_bar())]
    res = asyncio.run(engine.run_cycle())
    assert {"symbol": "GBPUSD", "reason": "MAX_POSITIONS"} in res["blocked"]
    assert len(db.get_open_trades()) == 5


def test_rejections_api():
    import src.api.routes as routes
    from src.api.main import create_app
    day = "2026-11-26"
    for _ in range(2):
        routes.db.record_entry_rejection(day, "XAUUSD", "SELL", "ZONE_LEFT",
                                         bar_time="2026-11-26T10:00:00+00:00", score=75)
    d = TestClient(create_app()).get(f"/api/v1/autopilot/rejections?day={day}").json()
    assert d["day"] == day and d["totals"]["ZONE_LEFT"] == 2 and d["rows"][0]["hits"] == 2
```

**Adım 2 — Kırmızı.**
Çalıştır: `PYTHONPATH=. .venv/bin/pytest tests/test_entry_rejections.py -q`
Beklenen: `AttributeError: 'DatabaseManager' object has no attribute 'get_entry_rejections'` / `record_entry_rejection` (7 failed).

**Adım 3a — Tablo.** `db_manager.py`, `_init_sqlite` içinde `daily_pnl` tablosundan sonra, `conn.commit()` öncesine:
```python
            # Engellenen giriş adayları (B-T2): her (gün, sembol, yön, neden, mum) bir satır; tekrarlar hits'i artırır
            conn.execute("""
                CREATE TABLE IF NOT EXISTS entry_rejections (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    day TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    setup TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    bar_time TEXT NOT NULL DEFAULT '',
                    score INTEGER,
                    live_price REAL,
                    detail TEXT,
                    first_seen TEXT NOT NULL,
                    last_seen TEXT NOT NULL,
                    hits INTEGER NOT NULL DEFAULT 1,
                    UNIQUE(day, symbol, setup, reason, bar_time)
                );
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_rejections_day ON entry_rejections(day);")
```

**Adım 3b — Metotlar.** `db_manager.py`, `set_kv` metodundan sonra:
```python
    def record_entry_rejection(self, day: str, symbol: str, setup: str, reason: str,
                               bar_time: Optional[str] = None, score: Optional[int] = None,
                               live_price: Optional[float] = None, detail: Optional[str] = None):
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.execute("""
                INSERT INTO entry_rejections (day, symbol, setup, reason, bar_time, score, live_price, detail,
                                              first_seen, last_seen, hits)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                ON CONFLICT(day, symbol, setup, reason, bar_time) DO UPDATE SET
                    last_seen = excluded.last_seen, hits = hits + 1,
                    score = excluded.score, live_price = excluded.live_price, detail = excluded.detail
            """, (day, symbol.upper(), setup, reason, bar_time or "", score, live_price, detail, now, now))
            conn.commit()

    def get_entry_rejections(self, day: str) -> List[Dict[str, Any]]:
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM entry_rejections WHERE day = ? ORDER BY last_seen DESC", (day,)
            ).fetchall()
            return [dict(r) for r in rows]
```

**Adım 3c — Motor yardımcıları.** `autopilot_engine.py`:
- `ENTRY_GUARD_KV_KEY` satırının altına: `MAX_OPEN_POSITIONS = 5`
- `calculate_trade_metrics` fonksiyonundan sonra (satır 133) modül fonksiyonu:
```python
def fixed_trade_plan(symbol: str, direction: str, price: float) -> Tuple[float, float, float, float]:
    """Eski sabit plan: sabit SL mesafesi, TP1 = 2R, TP2 = 4R, sabit lot (XAU 0.5, diğerleri 1.0)."""
    s = symbol.upper()
    if "XAU" in s:
        sl_dist = 6.0
    elif "NAS" in s or "TEC" in s:
        sl_dist = 50.0
    elif "JPY" in s:
        sl_dist = 0.35
    else:
        sl_dist = 0.0020
    sign = 1.0 if direction == "BUY" else -1.0
    sl = round(price - sign * sl_dist, 5)
    tp1 = round(price + sign * sl_dist * 2.0, 5)
    tp2 = round(price + sign * sl_dist * 4.0, 5)
    lot = 0.50 if "XAU" in s else 1.0
    return sl, tp1, tp2, lot
```
- `_entry_gate` metodundan önce sınıf metotları:
```python
    def _record_rejection(self, cand: ScreenerCandidate, reason: str,
                          live_price: Optional[float] = None, detail: Optional[str] = None):
        """Ret defterine yazar (B-T2). Kayıt hatası işlem kararını etkilemez."""
        try:
            boundary = self.circuit_cfg.day_boundary
            day = day_label(compute_day_start(_utcnow(), boundary), boundary)
            self.db.record_entry_rejection(day, cand.ticker, cand.setup, reason, bar_time=cand.bar_time,
                                           score=cand.score, live_price=live_price, detail=detail)
        except Exception as e:
            print(f"entry_rejections yazılamadı: {e}")

    def _block(self, blocked: List[Dict[str, Any]], cand: ScreenerCandidate, reason: str,
               signal_uid: Optional[str] = None, live_price: Optional[float] = None, detail: Optional[str] = None):
        """Adayı döngü sonucunun 'blocked' listesine ekler ve ret defterine yazar."""
        blocked.append({"signal_uid": signal_uid, "symbol": cand.ticker, "reason": reason})
        self._record_rejection(cand, reason, live_price=live_price, detail=detail)

    def _guard_hit(self, blocked: List[Dict[str, Any]], cand: ScreenerCandidate, reason: str,
                   live_price: Optional[float] = None, detail: Optional[str] = None) -> bool:
        """Strateji filtresi tetiklendi. enforce → engelle (True). observe → 'OBSERVE_<neden>' kaydet ve devam et (False)."""
        if self.entry_cfg.guards_mode == "observe":
            self._record_rejection(cand, f"OBSERVE_{reason}", live_price=live_price, detail=detail)
            return False
        self._block(blocked, cand, reason, live_price=live_price, detail=detail)
        return True
```

**Adım 3d — Döngü.** `_run_cycle_impl` içinde `for cand in candidates:` satırından `self._mark_zone_traded(zkey)` satırına kadar olan bloğu (705-792) **tamamen** şununla değiştir:
```python
        for cand in candidates:
            # Yalnızca işlem eşiğini geçen adaylar değerlendirilir (ve reddedilirse kaydedilir)
            qualifies = cand.score >= 75 and cand.setup in ["BUY", "SELL"] and cand.price > 0
            if not qualifies:
                continue
            direction = cand.setup

            # 1. Yeniden giriş bekleme süresi (A3)
            if self.is_in_cooldown(cand.ticker, now_dt):
                self._block(trades_blocked, cand, "COOLDOWN")
                continue
            # 2. Haber kalkanı — tek kaynak (A5)
            news_reason = self.news_service.blocks_new_trade(cand.ticker)
            if news_reason:
                self._block(trades_blocked, cand, news_reason)
                continue
            # 3. Gece rollover penceresi
            if is_in_rollover_window(now_dt):
                self._block(trades_blocked, cand, "ROLLOVER")
                continue
            # 4. Bölge başına tek işlem (A7)
            zkey = self.zone_key(cand)
            if zkey and zkey in self.traded_zones:
                self._block(trades_blocked, cand, "ZONE_USED")
                continue
            # 5. Canlı mid + bayat veri kapısı (A2)
            gate_ok, live_price, gate_reason = self._entry_gate(cand)
            if not gate_ok:
                self._block(trades_blocked, cand, gate_reason, live_price=live_price or None)
                continue
            price = live_price

            # 6. İşlem planı (SL / TP / lot)
            sl, tp1, tp2, lot = fixed_trade_plan(cand.ticker, direction, price)

            signal_uid = generate_signal_uid(cand.ticker)
            expires_at = (
                compute_expires_at(now_dt, cand.ticker, self.signal_cfg).isoformat()
                if self.signal_cfg.enabled else None
            )
            sig_id = self.db.record_signal(
                symbol=cand.ticker,
                direction=direction,
                entry_price=price,
                stop_loss=sl,
                take_profit_1=tp1,
                take_profit_2=tp2,
                score=cand.score,
                reason=cand.reason,
                timeframe=cand.timeframe,
                ml_prob=round(cand.score / 100.0, 2),
                signal_uid=signal_uid,
                expires_at=expires_at
            )
            signals_created.append({"signal_uid": signal_uid, "symbol": cand.ticker, "direction": direction})

            # 7. Yürütme
            if not self.enabled:
                continue
            if cand.ticker in open_symbols:
                self._block(trades_blocked, cand, "OPEN_POSITION", signal_uid=signal_uid, live_price=price)
                continue
            if len(open_symbols) >= MAX_OPEN_POSITIONS:
                self._block(trades_blocked, cand, "MAX_POSITIONS", signal_uid=signal_uid, live_price=price)
                continue
            # Tarama ~20 sn sürer: kilidi işlem açmadan hemen önce taze veriyle yeniden kontrol et (A4)
            fresh = self.get_operations_summary()
            if fresh.daily_circuit_breaker_active:
                locked = True
            if locked:
                self._block(trades_blocked, cand, "CIRCUIT", signal_uid=signal_uid, live_price=price)
                continue

            trade_id = self.db.record_trade(
                symbol=cand.ticker,
                direction=direction,
                entry_price=price,
                stop_loss=sl,
                take_profit=tp1,
                lot_size=lot,
                fsm_state="IN_POSITION",
                signal_uid=signal_uid
            )
            self.db.update_signal_status(sig_id, "EXECUTED")
            trades_opened.append({"trade_id": trade_id, "signal_uid": signal_uid, "symbol": cand.ticker})
            open_symbols.add(cand.ticker)
            if zkey:
                self._mark_zone_traded(zkey)
```
`_is_locked_now` metodu silinmez (geriye dönük uyumluluk), ama döngü artık `fresh` özetini kullanır. Bu özet T5'te açık risk için de kullanılacak.

**Adım 3e — API.** `routes.py` satır 3: `from datetime import datetime, timezone`. `trigger_autopilot_scan` fonksiyonundan sonra:
```python
@router.get("/autopilot/rejections")
def get_entry_rejections(day: Optional[str] = Query(None)):
    """Engellenen giriş adayları (B-T2). day verilmezse bugün (devre kesici gün sınırına göre)."""
    from src.execution.autopilot_engine import compute_day_start, day_label
    if not day:
        b = autopilot_engine.circuit_cfg.day_boundary
        day = day_label(compute_day_start(datetime.now(timezone.utc), b), b)
    rows = autopilot_engine.db.get_entry_rejections(day)
    totals: Dict[str, int] = {}
    for r in rows:
        totals[r["reason"]] = totals.get(r["reason"], 0) + r["hits"]
    return {"day": day, "totals": totals, "rows": rows}
```

**Adım 4 — Yeşil.**
- Dosya → `7 passed`
- Tam paket → `200 passed`. Özellikle `test_autopilot_lifecycle.py::test_locked_still_creates_signals_but_opens_no_trade` (`trades_blocked == 1`) ve `test_breaker_recheck.py` yeşil kalmalı.

**Adım 5 — Commit:** `git commit -m "feat(autopilot): persistent entry_rejections ledger (daily, deduped), log COOLDOWN/ROLLOVER/OPEN_POSITION/MAX_POSITIONS, /autopilot/rejections; count positions opened this cycle (B-T2)"`

---

## T3 — Seans filtresi

**Amaç:** Yeni işlem yalnızca `[session_start_utc, session_end_utc)` aralığında açılır. Varsayılan 07–16 UTC (10:00–19:00 TSİ): Londra açılışından NY sabah seansının sonuna kadar.

**Dosyalar:**
- Yeni: `src/execution/entry_guards.py`
- Değişecek: `autopilot_engine.py` (import ve döngü)
- Yeni test: `tests/test_session_guard.py`

**Adım 1 — Kırmızı test.** `tests/test_session_guard.py`:
```python
"""B-T3 — Seans filtresi: yeni işlem yalnızca seans penceresinde (UTC)."""
import asyncio
from datetime import datetime, timezone

import pytest

from helpers_ap import cand, guards
from src.common.settings_schema import EntryGuardConfig
from src.execution.entry_guards import in_session

pytestmark = pytest.mark.entry_guards
UTC = timezone.utc


@pytest.mark.parametrize("h,m,expected", [(6, 59, False), (7, 0, True), (15, 59, True), (16, 0, False), (2, 21, False)])
def test_in_session_bounds(h, m, expected):
    assert in_session(datetime(2026, 11, 26, h, m, tzinfo=UTC), EntryGuardConfig()) is expected


def test_disabled_always_open():
    assert in_session(datetime(2026, 11, 26, 2, 0, tzinfo=UTC), EntryGuardConfig(session_filter_enabled=False)) is True


def _at(monkeypatch, h, m):
    import src.execution.autopilot_engine as ape
    now = datetime(2026, 11, 26, h, m, tzinfo=UTC)
    monkeypatch.setattr(ape, "_utcnow", lambda: now)
    return now.replace(minute=0).isoformat()  # o saatin H1 mumu → bayat veri kapısından geçer


def test_engine_blocks_off_session(ap, monkeypatch):
    engine, db, screener, prices = ap
    engine.save_entry_guard_config(guards(session_filter_enabled=True))
    bar = _at(monkeypatch, 5, 32)  # #98 NAS100 saati (08:32 TSİ)
    prices["GBPUSD"] = 1.3100
    screener.next_candidates = [cand(price=1.3100, atr14=0.0020, bar_time=bar)]
    res = asyncio.run(engine.run_cycle())
    assert db.get_open_trades() == []
    assert {"symbol": "GBPUSD", "reason": "OFF_SESSION"} in res["blocked"]


def test_observe_mode_logs_but_trades(ap, monkeypatch):
    engine, db, screener, prices = ap
    engine.save_entry_guard_config(guards(session_filter_enabled=True, guards_mode="observe"))
    bar = _at(monkeypatch, 5, 32)
    prices["GBPUSD"] = 1.3100
    screener.next_candidates = [cand(price=1.3100, atr14=0.0020, bar_time=bar)]
    res = asyncio.run(engine.run_cycle())
    assert len(db.get_open_trades()) == 1
    assert all(b["reason"] != "OFF_SESSION" for b in res["blocked"])
    assert [r["reason"] for r in db.get_entry_rejections("2026-11-26")] == ["OBSERVE_OFF_SESSION"]
```

**Adım 2 — Kırmızı:** `ModuleNotFoundError: No module named 'src.execution.entry_guards'`.

**Adım 3a.** Yeni dosya `src/execution/entry_guards.py`:
```python
"""Giriş kalkanları (B fazı): saf fonksiyonlar — ağ ve DB yok. Strateji Laboratuvarı da aynı kodu kullanabilir."""
from datetime import datetime, timezone
from typing import Optional, Tuple

from src.common.settings_schema import EntryGuardConfig


def in_session(now: datetime, cfg: EntryGuardConfig) -> bool:
    """Yeni işlem yalnızca [başlangıç, bitiş) UTC saatleri arasında açılır."""
    if not cfg.session_filter_enabled:
        return True
    h = now.astimezone(timezone.utc).hour
    return cfg.session_start_utc <= h < cfg.session_end_utc
```

**Adım 3b.** `autopilot_engine.py`: import ekle `from src.execution.entry_guards import in_session`. Döngüde "3. Gece rollover penceresi" bloğunun hemen altına:
```python
            # 3b. Seans penceresi (B-T3)
            if not in_session(_utcnow(), self.entry_cfg) and self._guard_hit(trades_blocked, cand, "OFF_SESSION"):
                continue
```

**Adım 4:** dosya → `8 passed`; tam paket → `208 passed`.
**Adım 5:** `git commit -m "feat(guards): session window filter (default 07-16 UTC), observe mode logs OBSERVE_* (B-T3)"`

---

## T4 — Banka tatili kalkanı

**Amaç:** FF `Holiday` olaylarını ayrıştırmak. Tatil, olayın kendi saat dilimindeki takvim gününün tamamıdır (FF `-05:00` → New York günü). `index_only` modunda yalnızca o para birimine bağlı endeksler (NAS100 vb.), `all` modunda o para birimini içeren tüm semboller engellenir.

**Dosyalar:**
- Değişecek: `src/ml/news_guard.py`
- Değişecek: `src/ml/news_service.py`
- Değişecek: `autopilot_engine.py` (haber çağrısı)
- Yeni test: `tests/test_holiday_guard.py`

**Adım 1 — Kırmızı test.** `tests/test_holiday_guard.py`:
```python
"""B-T4 — Banka tatili kalkanı (ForexFactory 'Holiday' olayları)."""
import asyncio
import json
from datetime import datetime, timezone, timedelta

import pytest

from helpers_ap import cand, guards
from src.ml.news_guard import ImpactLevel, NewsGuard

pytestmark = pytest.mark.entry_guards
UTC = timezone.utc
THANKSGIVING = {"title": "Bank Holiday", "country": "USD", "date": "2026-11-26T08:00:00-05:00",
                "impact": "Holiday", "forecast": "", "previous": ""}
T = datetime(2026, 11, 26, 13, 0, tzinfo=UTC)


def _guard():
    g = NewsGuard()
    g.load_from_calendar_events([THANKSGIVING])
    return g


def test_holiday_parsed_as_new_york_day():
    e = _guard().events[0]
    assert e.impact == ImpactLevel.HOLIDAY
    assert e.window_start == datetime(2026, 11, 26, 5, 0, tzinfo=UTC)
    assert e.window_end == datetime(2026, 11, 27, 5, 0, tzinfo=UTC)


def test_holiday_currencies():
    g = _guard()
    assert g.holiday_currencies("NAS100", T) == ["USD"]
    assert g.holiday_currencies("EURUSD", T) == ["USD"]
    assert g.holiday_currencies("EURGBP", T) == []
    assert g.holiday_currencies("NAS100", datetime(2026, 11, 27, 6, 0, tzinfo=UTC)) == []


def test_holiday_is_not_a_high_impact_blackout():
    assert _guard().is_in_blackout("NAS100", T) is False


def _svc(tmp_path):
    from src.ml.calendar_sync import CalendarSyncWorker
    from src.ml.news_service import NewsService
    cache = tmp_path / "cal.json"
    cache.write_text(json.dumps([THANKSGIVING]))
    svc = NewsService(worker=CalendarSyncWorker(cache_path=cache))
    svc.worker.last_sync_time = T
    return svc


@pytest.mark.parametrize("symbol,mode,expected", [
    ("NAS100", "index_only", "NEWS_HOLIDAY"), ("EURUSD", "index_only", None),
    ("EURUSD", "all", "NEWS_HOLIDAY"), ("XAUUSD", "all", "NEWS_HOLIDAY"), ("NAS100", "off", None),
])
def test_blocks_new_trade_modes(tmp_path, symbol, mode, expected):
    assert _svc(tmp_path).blocks_new_trade(symbol, now=T, holiday_mode=mode) == expected


def test_status_lists_active_holiday(tmp_path):
    s = _svc(tmp_path).status(["NAS100"], now=T)
    assert s["holidays_now"] == [{"currency": "USD", "title": "Bank Holiday",
                                  "from": "2026-11-26T05:00:00+00:00", "to": "2026-11-27T05:00:00+00:00"}]


def test_engine_blocks_index_on_holiday(ap):
    engine, db, screener, prices = ap
    ny_now = datetime.now(timezone(timedelta(hours=-5)))
    ev = dict(THANKSGIVING, date=ny_now.replace(hour=8, minute=0, second=0, microsecond=0).isoformat())
    engine.news_guard.load_from_calendar_events([ev])
    engine.save_entry_guard_config(guards(holiday_mode="index_only"))
    prices["NAS100"] = 26341.45
    bar = datetime.now(UTC).replace(minute=0, second=0, microsecond=0).isoformat()
    screener.next_candidates = [cand(ticker="NAS100", price=26341.45, atr14=247.0, bar_time=bar)]
    res = asyncio.run(engine.run_cycle())
    assert db.get_open_trades() == []
    assert {"symbol": "NAS100", "reason": "NEWS_HOLIDAY"} in res["blocked"]
```

**Adım 2 — Kırmızı:** `AttributeError: HOLIDAY` (enum üyesi yok).

**Adım 3a — `news_guard.py`.**
- `ImpactLevel` içine `HIGH` satırının altına: `HOLIDAY = "HOLIDAY"`
- `EconomicEvent` sonuna:
```python
    # Banka tatili penceresi (impact=HOLIDAY): olayın yerel takvim gününün tamamı, UTC
    window_start: Optional[datetime] = None
    window_end: Optional[datetime] = None
```
- `load_from_calendar_events` içinde `elif raw_impact == "MEDIUM":` dalının üstüne: `elif raw_impact == "HOLIDAY": impact = ImpactLevel.HOLIDAY` (iki satır, mevcut girintiyle).
- `dt = datetime.fromisoformat(raw_date).astimezone(timezone.utc)` satırının altına:
```python
                hol_start = hol_end = None
                if impact == ImpactLevel.HOLIDAY:
                    # Tatil, olayın kendi saat dilimindeki takvim gününün tamamıdır (FF -05:00 → New York günü)
                    local = datetime.fromisoformat(raw_date)
                    hol_start = local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
                    hol_end = hol_start + timedelta(days=1)
```
- `EconomicEvent(...)` çağrısına `window_start=hol_start, window_end=hol_end,` ekle.
- `is_in_blackout` metodundan sonra:
```python
    def holiday_currencies(self, symbol: str, current_time: Optional[datetime] = None) -> List[str]:
        """Sembolün para birimlerinden şu an banka tatilinde olanlar."""
        now = (current_time or datetime.now(timezone.utc)).astimezone(timezone.utc)
        rel = symbol_currencies(symbol)
        out: List[str] = []
        for e in self.events:
            if (e.impact == ImpactLevel.HOLIDAY and e.currency in rel and e.window_start
                    and e.window_start <= now < e.window_end and e.currency not in out):
                out.append(e.currency)
        return out
```

**Adım 3b — `news_service.py`.**
- İmport satırını `from src.ml.news_guard import ImpactLevel, NewsGuard, USD_INDICES` yap.
- `blocks_new_trade` metodunu şununla değiştir:
```python
    def blocks_new_trade(self, symbol: str, now: Optional[datetime] = None,
                         holiday_mode: str = "off") -> Optional[str]:
        """Yeni işlem açılmasını engelleyen haber nedeni (yoksa None)."""
        if self.is_stale(now):
            return "NEWS_FEED_STALE"
        if self.guard.is_in_blackout(symbol, now):
            return "NEWS_BLACKOUT"
        if holiday_mode != "off" and self.guard.holiday_currencies(symbol, now):
            if holiday_mode == "all" or symbol.upper() in USD_INDICES:
                return "NEWS_HOLIDAY"
        return None
```
- `status()` dönüş sözlüğüne `"blackouts"` anahtarından önce ekle:
```python
            "holidays_now": [
                {"currency": e.currency, "title": e.title,
                 "from": e.window_start.isoformat(), "to": e.window_end.isoformat()}
                for e in events
                if e.impact == ImpactLevel.HOLIDAY and e.window_start and e.window_start <= now < e.window_end
            ],
```

**Adım 3c — Motor.** Döngüde `self.news_service.blocks_new_trade(cand.ticker)` çağrısını `self.news_service.blocks_new_trade(cand.ticker, holiday_mode=self.entry_cfg.holiday_mode)` yap.

**Adım 4:** dosya → `10 passed`; tam paket → `218 passed`. `test_news_service.py` yeşil kalmalı (varsayılan `holiday_mode="off"`).
**Adım 5:** `git commit -m "feat(news): parse FF Holiday events as local-day windows; holiday shield (index_only/all) → NEWS_HOLIDAY; holidays_now in /news/status (B-T4)"`

---

## T5 — Açık risk dahil devre kesici

**Amaç:** "Bugünkü realize + açık işlemlerin hepsi SL'den kapanırsa + yeni işlemin riski ≤ günlük limit" ise yeni işlem açılmaz (`CIRCUIT_OPEN_RISK`). Açık pozisyonların yönetimine dokunulmaz (değişmez kural #2). Devre kesici kapalıysa ya da bugünkü kilit elle açıldıysa bu kontrol uygulanmaz.

**Dosyalar:**
- Değişecek: `autopilot_engine.py` (`worst_case_open_pnl`, `AutopilotState`, `get_operations_summary`, döngü)
- Değişecek: `routes.py` (`get_circuit_breaker` state)
- Yeni test: `tests/test_open_risk_breaker.py`

**Adım 1 — Kırmızı test.** `tests/test_open_risk_breaker.py`:
```python
"""B-T5 — Açık risk dahil devre kesici (26.11 #102 yeniden oynatma)."""
import asyncio
from datetime import datetime, timezone

import pytest

from helpers_ap import cand, guards, open_trade
from src.execution.autopilot_engine import worst_case_open_pnl

pytestmark = pytest.mark.entry_guards


def _bar():
    return datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0).isoformat()


def _closed_today(db, pnl):
    tid = db.record_trade(symbol="XAUUSD", direction="BUY", entry_price=3590.0, stop_loss=3584.0,
                          take_profit=3602.0, lot_size=0.5)
    db.close_trade(tid, exit_price=3584.0, pnl=pnl, exit_reason="SL_HIT")


def _open_three(db):
    open_trade(db, symbol="USDJPY", direction="SELL", entry=159.1945, sl=159.5445, tp=158.4945)
    open_trade(db, symbol="EURUSD", direction="BUY", entry=1.09777, sl=1.09577, tp=1.10177)
    open_trade(db, symbol="GBPUSD", direction="BUY", entry=1.311365, sl=1.30936, tp=1.31536)


def _replay(db):
    """26.11 10:18 UTC: realize −655,48 $; açık #96 USDJPY, #100 EURUSD, #101 GBPUSD (≈ −620 $ stop riski)."""
    _closed_today(db, -655.48)
    _open_three(db)


def _xau_102(prices):
    prices["XAUUSD"] = 3562.2855
    return cand(ticker="XAUUSD", setup="SELL", price=3562.2855, atr14=23.08, bar_time=_bar())


def test_worst_case_open_pnl(ap):
    _, db, _, _ = ap
    open_trade(db)                                                      # GBPUSD 1 lot, 20 pip → −200 $
    open_trade(db, symbol="EURUSD", entry=1.1000, sl=1.1000, tp=1.1040)  # başa baş → 0 $
    assert worst_case_open_pnl(db.get_open_trades()) == pytest.approx(-200.0)


def test_summary_exposes_worst_case(ap):
    engine, db, _, _ = ap
    _replay(db)
    s = engine.get_operations_summary()
    assert s.open_risk_usd == pytest.approx(620.0, abs=1.0)
    assert s.worst_case_net == pytest.approx(-655.48 - 620.0, abs=1.0)


def test_blocks_trade_102_replay(ap):
    engine, db, screener, prices = ap
    engine.save_entry_guard_config(guards(open_risk_breaker=True))
    _replay(db)
    screener.next_candidates = [_xau_102(prices)]
    res = asyncio.run(engine.run_cycle())
    assert {"symbol": "XAUUSD", "reason": "CIRCUIT_OPEN_RISK"} in res["blocked"]
    assert len(db.get_open_trades()) == 3


def test_allows_when_within_limit(ap):
    engine, db, screener, prices = ap
    engine.save_entry_guard_config(guards(open_risk_breaker=True))
    _open_three(db)
    screener.next_candidates = [_xau_102(prices)]
    asyncio.run(engine.run_cycle())
    assert len(db.get_open_trades()) == 4


def test_flag_off_allows(ap):
    engine, db, screener, prices = ap
    engine.save_entry_guard_config(guards(open_risk_breaker=False))
    _replay(db)
    screener.next_candidates = [_xau_102(prices)]
    asyncio.run(engine.run_cycle())
    assert len(db.get_open_trades()) == 4


def test_override_today_allows(ap):
    engine, db, screener, prices = ap
    engine.save_entry_guard_config(guards(open_risk_breaker=True))
    engine.override_circuit_breaker_today(True)
    _replay(db)
    screener.next_candidates = [_xau_102(prices)]
    asyncio.run(engine.run_cycle())
    assert len(db.get_open_trades()) == 4
```
Hesap: USDJPY SL'de −219,37 $, EUR −200,00 $, GBP −200,50 $, toplam −619,87 $. Yeniden oynatma: −655,48 − 619,87 − 300 (XAU 0,5 lot × 6 puan) = **−1.575,35 ≤ −1.500** → engellenir.

**Adım 2 — Kırmızı:** `ImportError: cannot import name 'worst_case_open_pnl'`.

**Adım 3a.** `autopilot_engine.py`, `fixed_trade_plan` fonksiyonundan sonra:
```python
def worst_case_open_pnl(open_trades: List[Dict[str, Any]]) -> float:
    """Açık işlemlerin hepsi şu anki SL'den kapanırsa toplam PnL (başa baş veya izleyen stoplarda 0/pozitif olabilir)."""
    total = 0.0
    for t in open_trades:
        pnl, _, _, _, _, _ = calculate_trade_metrics(
            t["symbol"], t["direction"], t["entry_price"], t["stop_loss"],
            t["stop_loss"], t["take_profit"], t["lot_size"]
        )
        total += pnl
    return round(total, 2)
```

**Adım 3b.** `AutopilotState` içinde `generate_signals_when_locked` alanının altına:
```python
    # Açık risk (B-T5): açık işlemlerin hepsi stop olursa
    open_risk_usd: float = 0.0          # >= 0
    worst_case_net: float = 0.0         # bugünkü realize + açıkların SL'deki PnL'i
```
`get_operations_summary` içinde `daily = self._daily_totals(now_dt)` satırının altına `worst_open = worst_case_open_pnl(open_trades)` ekle. `AutopilotState(...)` çağrısına:
```python
            open_risk_usd=round(max(0.0, -worst_open), 2),
            worst_case_net=round(daily["loss"] + daily["profit"] + worst_open, 2),
```

**Adım 3c.** Döngüde `CIRCUIT` bloğunun (`if locked: ... continue`) hemen altına:
```python
            # 7b. Açık risk (B-T5): açıklar + bu işlem stop olursa günlük limit aşılıyor mu?
            if self.entry_cfg.open_risk_breaker and self.circuit_cfg.enabled and not fresh.circuit_override_active:
                new_risk = calculate_trade_metrics(cand.ticker, direction, price, price, sl, tp1, lot)[2]
                projected = round(fresh.worst_case_net - new_risk, 2)
                if projected <= fresh.daily_loss_limit_usd:
                    self._block(trades_blocked, cand, "CIRCUIT_OPEN_RISK", signal_uid=signal_uid, live_price=price,
                                detail=f"en kötü gün {projected:.2f} / limit {fresh.daily_loss_limit_usd:.2f}")
                    continue
```

**Adım 3d.** `routes.py` `get_circuit_breaker` içinde `"state"` sözlüğüne:
```python
            "open_risk_usd": s.open_risk_usd,
            "worst_case_net": s.worst_case_net,
            "open_risk_breaker": autopilot_engine.entry_cfg.open_risk_breaker,
```

**Adım 4:** dosya → `6 passed`; tam paket → `224 passed`.
**Adım 5:** `git commit -m "feat(breaker): include open-trade stop risk in circuit breaker (CIRCUIT_OPEN_RISK); expose open_risk_usd/worst_case_net (B-T5)"`

---

## T6 — Bölge yakınlığı ("bölgeden kaçmış fiyat")

**Amaç:** Canlı fiyat, OB'nin işlem yönündeki yakın kenarından `zone_proximity_atr` × ATR'den fazla dışarıdaysa girme (`ZONE_LEFT`). Bölge içindeki fiyat için mesafe 0'dır.

**Dosyalar:**
- Değişecek: `src/execution/entry_guards.py`
- Değişecek: `autopilot_engine.py` (import ve döngü)
- Yeni test: `tests/test_zone_proximity.py`

**Adım 1 — Kırmızı test.** `tests/test_zone_proximity.py`:
```python
"""B-T6 — Canlı fiyat OB bölgesinden kaçmışsa giriş yok (ZONE_LEFT)."""
import asyncio
from datetime import datetime, timezone

import pytest

from helpers_ap import cand, guards
from src.execution.entry_guards import zone_distance_atr

pytestmark = pytest.mark.entry_guards


def _bar():
    return datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0).isoformat()


@pytest.mark.parametrize("direction,live,top,bottom,atr,expected", [
    ("BUY", 1.09777, 1.09667, 1.09573, 0.00087, 1.26),       # #100 EURUSD
    ("BUY", 1.311365, 1.31133, 1.30967, 0.00094, 0.04),      # #101 GBPUSD
    ("SELL", 3562.2855, 3577.2605, 3568.7605, 23.08, 0.28),  # #102 XAUUSD
])
def test_zone_distance_today(direction, live, top, bottom, atr, expected):
    assert zone_distance_atr(direction, live, top, bottom, atr) == pytest.approx(expected, abs=0.01)


def test_inside_zone_is_zero():
    assert zone_distance_atr("BUY", 1.3100, 1.3105, 1.3090, 0.0020) == 0.0


def _zone_cand(price):
    return cand(price=price, atr14=0.0020, bar_time=_bar(), ob_top=1.3105, ob_bottom=1.3090,
                ob_created_at="2026-11-26T07:00:00+00:00")


def test_engine_blocks_zone_left(ap):
    engine, db, screener, prices = ap
    engine.save_entry_guard_config(guards(zone_proximity_atr=0.25))
    prices["GBPUSD"] = 1.3120   # yakın kenardan 0,75 ATR yukarıda
    screener.next_candidates = [_zone_cand(1.3120)]
    res = asyncio.run(engine.run_cycle())
    assert db.get_open_trades() == []
    assert {"symbol": "GBPUSD", "reason": "ZONE_LEFT"} in res["blocked"]


def test_engine_allows_inside_zone(ap):
    engine, db, screener, prices = ap
    engine.save_entry_guard_config(guards(zone_proximity_atr=0.25))
    prices["GBPUSD"] = 1.3100
    screener.next_candidates = [_zone_cand(1.3100)]
    asyncio.run(engine.run_cycle())
    assert len(db.get_open_trades()) == 1
```

**Adım 2 — Kırmızı:** `ImportError: cannot import name 'zone_distance_atr'`.

**Adım 3a.** `entry_guards.py` sonuna:
```python
def zone_distance_atr(direction: str, live: float, ob_top: float, ob_bottom: float, atr: float) -> float:
    """Canlı fiyatın OB yakın kenarından işlem yönünde dışarıya uzaklığı (ATR). Bölge içindeyse 0."""
    if atr <= 0:
        return 0.0
    if direction == "BUY":
        return max(0.0, live - ob_top) / atr
    return max(0.0, ob_bottom - live) / atr
```

**Adım 3b.** `autopilot_engine.py`: importu `from src.execution.entry_guards import in_session, zone_distance_atr` yap. Döngüde `price = live_price` satırının altına:
```python
            # 5b. Bölge yakınlığı (B-T6): "OB test edildi" son H1 fitiline bakar; canlı fiyat bölgeden kaçmışsa girme
            tol = self.entry_cfg.zone_proximity_atr
            if tol > 0 and cand.ob_top is not None and cand.ob_bottom is not None and cand.atr14 > 0:
                dist = zone_distance_atr(direction, price, cand.ob_top, cand.ob_bottom, cand.atr14)
                if dist > tol and self._guard_hit(trades_blocked, cand, "ZONE_LEFT", live_price=price,
                                                  detail=f"{dist:.2f} ATR"):
                    continue
```

**Adım 4:** dosya → `6 passed`; tam paket → `230 passed`.
**Adım 5:** `git commit -m "feat(guards): reject entries when live price has left the tapped OB zone (ZONE_LEFT) (B-T6)"`

---

## T7 — Yapısal SL ve riskten lot

**Amaç:** `sl_mode="structural"` modunda kurallar şunlar:
- **SL:** OB uzak kenarı ∓ `sl_buffer_atr` × ATR
- **Risk bandı:** R, [`min_sl_atr`, `max_sl_atr`] × ATR aralığında olmalı. Altındaysa `SL_IN_NOISE`, üstündeyse `SL_TOO_WIDE`, bölge yoksa `NO_ZONE`.
- **Hedefler:** TP1 = giriş ± `tp_rr` × R, TP2 = 2 × `tp_rr` × R
- **Lot:** "stop olunursa kayıp ≤ %risk" koşulunu sağlayacak şekilde 0,01 adımına aşağı yuvarlanır. `calculate_trade_metrics` çarpanları **aynen** kullanılır.

`fixed` modu eski davranışı korur.

**Dosyalar:**
- Değişecek: `src/execution/entry_guards.py`
- Değişecek: `autopilot_engine.py` (`import math`, `LOT_STEP`, `lot_for_risk`, döngü planı)
- Yeni test: `tests/test_structural_sl.py`

**Adım 1 — Kırmızı test.** `tests/test_structural_sl.py`:
```python
"""B-T7 — Yapısal SL (OB uzak kenarı + tampon), risk bandı ve %risk'ten lot."""
import asyncio
from datetime import datetime, timezone

import pytest

from helpers_ap import cand, guards
from src.common.settings_schema import EntryGuardConfig
from src.execution.autopilot_engine import calculate_trade_metrics, lot_for_risk
from src.execution.entry_guards import structural_plan

pytestmark = pytest.mark.entry_guards
CFG = EntryGuardConfig()


def _bar():
    return datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0).isoformat()


def test_plan_trade_97():
    plan, why = structural_plan("BUY", 3590.4185, 3584.3175, 3551.4445, 37.75786, CFG)
    assert why == ""
    sl, tp1, tp2 = plan
    assert sl == pytest.approx(3551.4445 - 0.25 * 37.75786, abs=1e-4)
    r = 3590.4185 - sl
    assert r / 37.75786 == pytest.approx(1.28, abs=0.01)
    assert tp1 == pytest.approx(3590.4185 + 2 * r, abs=1e-4)
    assert tp2 == pytest.approx(3590.4185 + 4 * r, abs=1e-4)


def test_plan_sell_mirrors():
    plan, why = structural_plan("SELL", 1.3100, 1.3110, 1.3095, 0.0020, CFG)
    assert why == "" and plan[0] == pytest.approx(1.3115) and plan[1] == pytest.approx(1.3070)


def test_trade_101_too_wide():
    assert structural_plan("BUY", 1.311365, 1.31133, 1.30967, 0.00094, CFG) == (None, "SL_TOO_WIDE")


def test_stop_in_noise():
    assert structural_plan("BUY", 1.3091, 1.3105, 1.3090, 0.0020, CFG) == (None, "SL_IN_NOISE")


def test_no_zone():
    assert structural_plan("BUY", 1.3100, None, None, 0.0020, CFG) == (None, "NO_ZONE")


def test_lot_for_xau_97():
    assert lot_for_risk("XAUUSD", "BUY", 3590.4185, 3542.005, 460.37) == 0.09


@pytest.mark.parametrize("symbol,direction,entry,sl", [
    ("XAUUSD", "BUY", 3590.4185, 3542.005), ("NAS100", "BUY", 26341.45, 26131.70),
    ("GBPUSD", "BUY", 1.311365, 1.3094), ("USDJPY", "SELL", 159.1945, 159.5445),
])
def test_lot_risk_never_exceeds_budget(symbol, direction, entry, sl):
    risk = 460.37
    lot = lot_for_risk(symbol, direction, entry, sl, risk)
    per_lot = calculate_trade_metrics(symbol, direction, entry, entry, sl, entry, 1.0)[2]
    assert lot * per_lot <= risk + 0.01
    assert (lot + 0.01) * per_lot > risk


def test_metrics_multipliers_unchanged():
    assert calculate_trade_metrics("XAUUSD", "BUY", 3000.0, 3001.0, 2990.0, 3020.0, 1.0)[0] == 100.0
    assert calculate_trade_metrics("EURUSD", "BUY", 1.1000, 1.1001, 1.0980, 1.1040, 1.0)[0] == 10.0
    assert calculate_trade_metrics("NAS100", "BUY", 20000.0, 20001.0, 19950.0, 20100.0, 1.0)[0] == 1.0


def test_engine_structural_trade(ap):
    engine, db, screener, prices = ap
    engine.save_entry_guard_config(guards(sl_mode="structural"))
    prices["GBPUSD"] = 1.3100
    screener.next_candidates = [cand(price=1.3100, atr14=0.0020, bar_time=_bar(), ob_top=1.3105,
                                     ob_bottom=1.3080, ob_created_at="2026-11-26T07:00:00+00:00")]
    asyncio.run(engine.run_cycle())
    t = db.get_open_trades()[0]
    assert t["stop_loss"] == pytest.approx(1.3075) and t["take_profit"] == pytest.approx(1.3150)
    assert t["lot_size"] == pytest.approx(2.0)   # 500 $ risk / 250 $ lot başına


def test_engine_structural_without_zone_blocked(ap):
    engine, db, screener, prices = ap
    engine.save_entry_guard_config(guards(sl_mode="structural"))
    prices["GBPUSD"] = 1.3100
    screener.next_candidates = [cand(price=1.3100, atr14=0.0020, bar_time=_bar())]
    res = asyncio.run(engine.run_cycle())
    assert db.get_open_trades() == []
    assert {"symbol": "GBPUSD", "reason": "NO_ZONE"} in res["blocked"]
```

**Adım 2 — Kırmızı:** `ImportError: cannot import name 'lot_for_risk'`.

**Adım 3a.** `entry_guards.py` sonuna:
```python
def structural_plan(direction: str, entry: float, ob_top: Optional[float], ob_bottom: Optional[float],
                    atr: float, cfg: EntryGuardConfig) -> Tuple[Optional[Tuple[float, float, float]], str]:
    """SL = OB uzak kenarı ∓ tampon·ATR; TP1 = giriş ± tp_rr·R; TP2 = giriş ± 2·tp_rr·R. Döner: (plan, ret_nedeni)."""
    if ob_top is None or ob_bottom is None or atr <= 0:
        return None, "NO_ZONE"
    buf = cfg.sl_buffer_atr * atr
    if direction == "BUY":
        sl = ob_bottom - buf
        r = entry - sl
    else:
        sl = ob_top + buf
        r = sl - entry
    if r < cfg.min_sl_atr * atr:
        return None, "SL_IN_NOISE"
    if r > cfg.max_sl_atr * atr:
        return None, "SL_TOO_WIDE"
    sign = 1.0 if direction == "BUY" else -1.0
    return (round(sl, 5), round(entry + sign * cfg.tp_rr * r, 5), round(entry + sign * 2 * cfg.tp_rr * r, 5)), ""
```

**Adım 3b.** `autopilot_engine.py`:
- En üste `import math` ekle.
- `MAX_OPEN_POSITIONS` satırının altına `LOT_STEP = 0.01` ekle.
- `worst_case_open_pnl` fonksiyonundan sonra:
```python
def lot_for_risk(symbol: str, direction: str, entry: float, sl: float, risk_usd: float) -> float:
    """Stop olunursa kayıp ≤ risk_usd olacak lot (0.01 adımına aşağı yuvarlanır). Çarpanlar calculate_trade_metrics'ten."""
    per_lot = calculate_trade_metrics(symbol, direction, entry, entry, sl, entry, 1.0)[2]
    if per_lot <= 0:
        return 0.0
    return round(math.floor(risk_usd / per_lot / LOT_STEP + 1e-9) * LOT_STEP, 2)
```
- Importu `from src.execution.entry_guards import in_session, zone_distance_atr, structural_plan` yap.
- Döngüdeki `sl, tp1, tp2, lot = fixed_trade_plan(cand.ticker, direction, price)` satırını şununla değiştir:
```python
            if self.entry_cfg.sl_mode == "structural":
                plan, why = structural_plan(direction, price, cand.ob_top, cand.ob_bottom, cand.atr14, self.entry_cfg)
                if plan is None:
                    if self._guard_hit(trades_blocked, cand, why, live_price=price):
                        continue
                    sl, tp1, tp2, lot = fixed_trade_plan(cand.ticker, direction, price)  # gözlem modu: eski plan
                else:
                    sl, tp1, tp2 = plan
                    lot = lot_for_risk(cand.ticker, direction, price, sl, summary.risk_per_trade_usd)
                    if lot < LOT_STEP:
                        self._block(trades_blocked, cand, "LOT_TOO_SMALL", live_price=price)
                        continue
            else:
                sl, tp1, tp2, lot = fixed_trade_plan(cand.ticker, direction, price)
```
(`summary`, `_run_cycle_impl` başında hesaplanan özet; `risk_per_trade_usd` = bakiye × %risk.)

**Adım 4:** dosya → `13 passed`; tam paket → `243 passed`. `test_entry_gate.py::test_sl_tp_from_live_entry` nötr ayarla sabit planı doğrulamaya devam eder.
**Adım 5:** `git commit -m "feat(risk): structural SL (OB distal + buffer, 0.5-2.0 ATR band) with lot sized from %risk; fixed mode kept (B-T7)"`

---

## T8 — Skor modeli v1.1 (RSI tavanı) ve Bilgi Bankası "Skorlama Modeli"

**Amaç:** RSI tükenişi tavanını (45) tüm puanlar eklendikten **sonra** uygulamak. Skorlama modelini sürüm ve değişiklik geçmişiyle Bilgi Bankası'na yazmak (kullanıcının skor değişikliklerini izleme isteği).

**Dosyalar:**
- Değişecek: `src/execution/screener_engine.py` (sabitler, `analyze_symbol` 120-193, `build_score_knowledge`)
- Değişecek: `routes.py` (import ve `/knowledge` bölüm listesi)
- Yeni test: `tests/test_score_model_v11.py`

**Adım 1 — Kırmızı test.** `tests/test_score_model_v11.py`:
```python
"""B-T8 — Skor modeli v1.1: RSI tükenişi tavanı SMC puanlarından sonra uygulanır; Bilgi Bankası bölümü."""
from datetime import datetime, timezone, timedelta

import pytest
from fastapi.testclient import TestClient

from src.common.types import Direction, OHLCVBar, OrderBlock, TimeFrame

T0 = datetime(2026, 11, 20, tzinfo=timezone.utc)


def _screen(monkeypatch, bullish: bool):
    import src.execution.screener_engine as se
    bars = []
    for i in range(50):
        c = 1.0000 + i * 0.0010 if bullish else 1.0500 - i * 0.0010
        o = c - 0.0004 if bullish else c + 0.0004
        bars.append(OHLCVBar(symbol="GBPUSD", timeframe=TimeFrame.H1, timestamp=T0 + timedelta(hours=i),
                             open=o, high=c + 0.0005, low=c - 0.0006, close=c, volume=100.0))
    last = bars[-1]
    if bullish:
        ob = OrderBlock(symbol="GBPUSD", timeframe=TimeFrame.H1, direction=Direction.BULLISH,
                        top=last.low + 0.0002, bottom=last.low - 0.0010, open_price=last.low,
                        close_price=last.low - 0.0005, created_at=T0 + timedelta(hours=40))
    else:
        ob = OrderBlock(symbol="GBPUSD", timeframe=TimeFrame.H1, direction=Direction.BEARISH,
                        top=last.high + 0.0010, bottom=last.high - 0.0002, open_price=last.high,
                        close_price=last.high + 0.0005, created_at=T0 + timedelta(hours=40))
    monkeypatch.setattr(se, "fetch_biquote_bars", lambda *a, **k: bars)
    monkeypatch.setattr(se, "detect_structure_and_obs", lambda *a, **k: ([], [ob]))
    return se.ScreenerEngine(watchlist=["GBPUSD"]).analyze_symbol("GBPUSD")


@pytest.mark.parametrize("bullish,word", [(True, "aşırı alım"), (False, "aşırı satım")])
def test_rsi_cap_applies_after_smc_points(monkeypatch, bullish, word):
    c = _screen(monkeypatch, bullish)
    assert word in c.reason and "Order Block" in c.reason
    assert c.score <= 45 and c.setup == "NONE"


def test_score_model_in_knowledge_base():
    from src.api.main import create_app
    from src.execution.screener_engine import SCORE_MODEL_CHANGELOG, SCORE_MODEL_VERSION
    secs = TestClient(create_app()).get("/api/v1/knowledge").json()["sections"]
    sec = next(s for s in secs if s["id"] == "score_model")
    assert SCORE_MODEL_VERSION == "v1.1" and SCORE_MODEL_VERSION in sec["category"]
    assert SCORE_MODEL_CHANGELOG[-1]["version"] == SCORE_MODEL_VERSION
    assert any("v1.1" in i["term"] for i in sec["items"])
```

**Adım 2 — Kırmızı:** parametreli iki test `assert c.score <= 45` satırında düşer (bugün OB +25 ve FVG +15 tavandan sonra eklendiği için skor ≥ 60, kurulum BUY/SELL). Üçüncü test `ImportError` verir.

**Adım 3a.** `screener_engine.py`, importlardan sonra:
```python
SCORE_MODEL_VERSION = "v1.1"
SCORE_THRESHOLD = 75        # otopilotun işlem eşiği (autopilot_engine'de de 75)
RSI_EXTREME_CAP = 45
SCORE_COMPONENTS = [
    ("Trend (50 SMA)", 20, "Fiyat 50 SMA üstündeyse BUY, altındaysa SELL yönü; her iki durumda +20."),
    ("10 EMA geri çekilmesi", 15, "Fiyat 10 EMA'ya %0,8'den yakın."),
    ("RSI bölgesi", 15, "BUY: 35–60, SELL: 40–65."),
    ("H1 Order Block teması", 25, "Son geçerli (gövdeyle kırılmamış) OB'ye son H1 mumu dokundu ve trend yönüyle uyumlu."),
    ("FVG", 15, "Son açık FVG trend yönünde."),
    ("Displacement", 10, "Son 3 mumda güçlü kopuş (yönden bağımsız)."),
]
SCORE_MODEL_CHANGELOG = [
    {"version": "v1.0", "date": "2026-11-24",
     "change": "İlk sürüm: trend 20, 10 EMA 15, RSI 15, OB 25, FVG 15, displacement 10; kurulum ≥ 60, işlem ≥ 75."},
    {"version": "v1.1", "date": "2026-11-26",
     "change": "RSI aşırı alım (>70, BUY) / aşırı satım (<30, SELL) tavanı (45) artık tüm puanlardan SONRA uygulanıyor. "
               "Önceden OB/FVG puanları tavanı aşıyordu (ör. #98 NAS100, RSI 71 → 75 puan)."},
]


def build_score_knowledge() -> dict:
    """Bilgi Bankası 'Skorlama Modeli' bölümü — koddaki sabitlerden üretilir."""
    items = [{"term": f"{name} (+{pts})", "definition": desc, "rule": "Puanlar toplanır, en fazla 100."}
             for name, pts, desc in SCORE_COMPONENTS]
    items.append({"term": "RSI tükenişi tavanı",
                  "definition": f"BUY'da RSI > 70, SELL'de RSI < 30 ise skor en fazla {RSI_EXTREME_CAP} olur.",
                  "rule": "v1.1'den itibaren tavan tüm puanlar eklendikten sonra uygulanır."})
    items.append({"term": "Eşikler",
                  "definition": f"Skor ≥ 60 → kurulum yönü (BUY/SELL); skor ≥ {SCORE_THRESHOLD} → sinyal ve işlem adayı.",
                  "rule": "Aday ayrıca giriş kalkanlarından geçmelidir (Strateji › 6. Giriş Kalkanları)."})
    for ch in SCORE_MODEL_CHANGELOG:
        items.append({"term": f"Sürüm {ch['version']} ({ch['date']})", "definition": ch["change"], "rule": ""})
    return {"id": "score_model", "category": f"Skorlama Modeli ({SCORE_MODEL_VERSION})", "items": items}
```

**Adım 3b.** `analyze_symbol` içinde:
- `setup = "NONE"` satırının (122) altına `rsi_capped = False` ekle.
- Satır 140'taki `score = min(score, 45)` → `rsi_capped = True`
- Satır 152'deki `score = min(score, 45)` → `rsi_capped = True`
- `# Final Karar & Normalizasyon` satırının (192) üstüne:
```python
        # v1.1: RSI tükenişi tavanı tüm puanlardan sonra uygulanır
        if rsi_capped:
            score = min(score, RSI_EXTREME_CAP)
```

**Adım 3c.** `routes.py`: importu `from src.execution.screener_engine import ScreenerEngine, ScreenerCandidate, build_score_knowledge` yap. `/knowledge` bölüm listesinde `build_signal_lifecycle_knowledge(autopilot_engine.signal_cfg)` satırını `build_signal_lifecycle_knowledge(autopilot_engine.signal_cfg),` yap ve altına `build_score_knowledge()` ekle.

**Adım 4:** dosya → `3 passed`; tam paket → `246 passed`. `test_ob_lifecycle.py::test_valid_ob_tap_gets_points_and_zone_fields` yeşil kalmalı (skoru değil, nedeni ve alanları kontrol eder).
**Adım 5:** `git commit -m "fix(score): apply RSI exhaustion cap after SMC points (score model v1.1); Bilgi Bankası scoring section with changelog (B-T8)"`

---

## T9 — UI: "6. Giriş Kalkanları" akordiyonu, ret şeridi, tatil rozeti

**Dosyalar:**
- Değişecek: `ui/index.html` (akordiyon 5'ten sonra; JS `toggleCircuitOverride` sonrası; `STRATEGY_SECTIONS`; `loadCircuitConfig();` çağrısı satır 2557; `loadNewsBadge`)
- Değişecek: `tests/test_ui_strategy_accordion.py`

**Adım 1 — Kırmızı test.** `tests/test_ui_strategy_accordion.py` dosyasında:
- `REQUIRED_STRATEGY_IDS` sonuna şu id'leri ekle: `"guard-mode", "guard-session-enabled", "guard-session-start", "guard-session-end", "guard-holiday-mode", "guard-open-risk", "guard-zone-tol", "guard-sl-mode", "guard-min-sl", "guard-max-sl", "guard-reject-strip", "guard-worst-case"`
- `STRATEGY_ACCORDION_SECTIONS` sonuna `"strat-acc-guards"` ekle.
- Dosya sonuna:
```python
def test_entry_guards_panel_wired():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")
    assert "/api/v1/operations/entry-guards" in content
    assert "/api/v1/autopilot/rejections" in content
    start = content.index("const STRATEGY_SECTIONS")
    assert "'strat-acc-guards'" in content[start:content.index("];", start)]
    assert "loadEntryGuards();" in content
    assert "holidays_now" in content
```
Çalıştır: `PYTHONPATH=. .venv/bin/pytest tests/test_ui_strategy_accordion.py -q` → beklenen: 3 failed.

**Adım 2 — HTML.** `patch` ile şu bloğu bul:
```
          </div>

        </div>
      </div>

      <!-- Interactive Backtest Simulator (2 cols) -->
```
İlk `          </div>` satırından sonra, boş satırın yerine şunu ekle:
```html

          <!-- Accordion 6: Giriş Kalkanları (B fazı) -->
          <div class="bg-dark-950/80 border border-gray-800 rounded-lg overflow-hidden shadow transition-all">
            <div onclick="toggleStrategyAccordion('strat-acc-guards', event)" class="flex justify-between items-center p-3 bg-dark-900 hover:bg-dark-800/60 cursor-pointer select-none transition">
              <div class="flex items-center gap-2">
                <svg id="strat-acc-guards-chevron" class="w-4 h-4 text-gray-400 transform transition-transform duration-200" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7"></path>
                </svg>
                <span class="font-bold text-gray-200 text-xs">6. Giriş Kalkanları</span>
              </div>
              <span id="guard-status-badge" class="text-[10px] text-gray-400 font-mono bg-dark-950 px-1.5 py-0.5 rounded border border-gray-800">-</span>
            </div>
            <div id="strat-acc-guards-body" class="hidden p-3.5 border-t border-gray-800/70 bg-dark-950/40 space-y-2.5">
              <div id="guard-worst-case" class="text-[11px] text-gray-400 bg-dark-950 border border-gray-800 rounded p-2 font-num">-</div>
              <div id="guard-reject-strip" class="text-[11px] text-gray-400 bg-dark-950 border border-gray-800 rounded p-2 flex flex-wrap gap-1">-</div>

              <div>
                <label class="block text-[11px] text-gray-400 mb-1">Strateji filtreleri (seans, bölge, SL bandı):</label>
                <select id="guard-mode" onchange="saveEntryGuards()" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 text-gray-100 text-xs">
                  <option value="enforce">Uygula (engeller)</option>
                  <option value="observe">Gözlem (yalnızca kaydeder)</option>
                </select>
              </div>

              <label class="flex items-center justify-between gap-2 text-[11px] text-gray-300 cursor-pointer">
                <span>Seans filtresi <span class="text-gray-500">(UTC saat; TSİ = UTC+3)</span></span>
                <input type="checkbox" id="guard-session-enabled" class="accent-blue-500 w-4 h-4" onchange="saveEntryGuards()" />
              </label>
              <div class="grid grid-cols-2 gap-2">
                <input type="number" id="guard-session-start" min="0" max="23" step="1" onchange="saveEntryGuards()" title="Başlangıç (UTC, dahil)" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 text-gray-100 font-num text-xs" />
                <input type="number" id="guard-session-end" min="1" max="24" step="1" onchange="saveEntryGuards()" title="Bitiş (UTC, hariç)" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 text-gray-100 font-num text-xs" />
              </div>

              <div>
                <label class="block text-[11px] text-gray-400 mb-1">Banka tatili:</label>
                <select id="guard-holiday-mode" onchange="saveEntryGuards()" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 text-gray-100 text-xs">
                  <option value="index_only">Yalnızca endeksler (NAS100…)</option>
                  <option value="all">İlgili tüm semboller</option>
                  <option value="off">Kapalı</option>
                </select>
              </div>

              <label class="flex items-center justify-between gap-2 text-[11px] text-gray-300 cursor-pointer">
                <span>Açık risk dahil devre kesici <span class="text-gray-500">(açıklar stop olursa limit aşılıyorsa yeni işlem yok)</span></span>
                <input type="checkbox" id="guard-open-risk" class="accent-blue-500 w-4 h-4" onchange="saveEntryGuards()" />
              </label>

              <div>
                <label class="block text-[11px] text-gray-400 mb-1">Bölge yakınlığı (ATR, 0 = kapalı):</label>
                <input type="number" id="guard-zone-tol" step="0.05" min="0" max="2" onchange="saveEntryGuards()" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 text-gray-100 font-num text-xs" />
              </div>

              <div>
                <label class="block text-[11px] text-gray-400 mb-1">SL yöntemi:</label>
                <select id="guard-sl-mode" onchange="saveEntryGuards()" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 text-gray-100 text-xs">
                  <option value="structural">Yapısal (OB uzak kenarı + tampon, lot %risk'ten)</option>
                  <option value="fixed">Sabit pip + sabit lot (eski)</option>
                </select>
              </div>
              <div class="grid grid-cols-2 gap-2">
                <input type="number" id="guard-min-sl" step="0.1" min="0.1" max="2" onchange="saveEntryGuards()" title="En küçük SL (ATR)" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 text-gray-100 font-num text-xs" />
                <input type="number" id="guard-max-sl" step="0.1" min="0.5" max="5" onchange="saveEntryGuards()" title="En büyük SL (ATR)" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 text-gray-100 font-num text-xs" />
              </div>
            </div>
          </div>
```
Ardından `<div` ve `</div>` sayılarını karşılaştır (ikisi de 12 artmalı ve eşit kalmalı):
`python3 -c "s=open('ui/index.html',encoding='utf-8').read();print(s.count('<div'),s.count('</div>'))"`

**Adım 3 — JS.**
- `STRATEGY_SECTIONS` dizisinde `'strat-acc-circuit'` → `'strat-acc-circuit',` ve altına `'strat-acc-guards'` ekle.
- `toggleCircuitOverride` fonksiyonundan sonra:
```js
    // ==============================================================
    // GİRİŞ KALKANLARI (B fazı)
    // ==============================================================
    let guardCfg = null;

    async function loadEntryGuards() {
      try {
        const [gRes, cRes, rRes] = await Promise.all([
          fetch('/api/v1/operations/entry-guards'),
          fetch('/api/v1/operations/circuit-breaker'),
          fetch('/api/v1/autopilot/rejections')
        ]);
        guardCfg = (await gRes.json()).config;
        const st = (await cRes.json()).state;
        const rej = await rRes.json();

        document.getElementById('guard-mode').value = guardCfg.guards_mode;
        document.getElementById('guard-session-enabled').checked = !!guardCfg.session_filter_enabled;
        document.getElementById('guard-session-start').value = guardCfg.session_start_utc;
        document.getElementById('guard-session-end').value = guardCfg.session_end_utc;
        document.getElementById('guard-holiday-mode').value = guardCfg.holiday_mode;
        document.getElementById('guard-open-risk').checked = !!guardCfg.open_risk_breaker;
        document.getElementById('guard-zone-tol').value = guardCfg.zone_proximity_atr;
        document.getElementById('guard-sl-mode').value = guardCfg.sl_mode;
        document.getElementById('guard-min-sl').value = guardCfg.min_sl_atr;
        document.getElementById('guard-max-sl').value = guardCfg.max_sl_atr;

        const worstCls = st.worst_case_net <= st.daily_loss_limit_usd ? 'text-red-400' : 'text-gray-200';
        document.getElementById('guard-worst-case').innerHTML =
          `Açık işlemler stop olursa gün: <span class="${worstCls}">${fmtUsd(st.worst_case_net)}</span>` +
          ` · Açık risk: ${fmtUsd(st.open_risk_usd)} · Limit: ${fmtUsd(st.daily_loss_limit_usd)}`;

        const chips = Object.entries(rej.totals || {}).sort((a, b) => b[1] - a[1]).map(([k, v]) =>
          `<span class="px-1.5 rounded border ${k.startsWith('OBSERVE_') ? 'border-sky-800 text-sky-300' : 'border-gray-700 text-gray-300'}">${k} ${v}</span>`);
        document.getElementById('guard-reject-strip').innerHTML = chips.length
          ? `<span class="text-gray-500">Bugün engellenen (${rej.day}):</span> ${chips.join(' ')}`
          : '<span class="text-gray-500">Bugün engellenen aday yok</span>';

        document.getElementById('guard-status-badge').innerText =
          guardCfg.guards_mode === 'observe' ? 'Gözlem' : (guardCfg.sl_mode === 'structural' ? 'Yapısal SL' : 'Sabit SL');
      } catch (e) {
        console.error('Entry guards load error:', e);
      }
    }

    async function saveEntryGuards() {
      const num = (id) => parseFloat(document.getElementById(id).value);
      const body = Object.assign({}, guardCfg || {}, {
        guards_mode: document.getElementById('guard-mode').value,
        session_filter_enabled: document.getElementById('guard-session-enabled').checked,
        session_start_utc: parseInt(document.getElementById('guard-session-start').value, 10),
        session_end_utc: parseInt(document.getElementById('guard-session-end').value, 10),
        holiday_mode: document.getElementById('guard-holiday-mode').value,
        open_risk_breaker: document.getElementById('guard-open-risk').checked,
        zone_proximity_atr: num('guard-zone-tol'),
        sl_mode: document.getElementById('guard-sl-mode').value,
        min_sl_atr: num('guard-min-sl'),
        max_sl_atr: num('guard-max-sl')
      });
      try {
        const res = await fetch('/api/v1/operations/entry-guards', {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body)
        });
        const d = await res.json();
        if (!res.ok) throw new Error(JSON.stringify(d.detail || d));
        logEvent(`Giriş kalkanları: ${d.config.guards_mode}, seans ${d.config.session_start_utc}-${d.config.session_end_utc} UTC, tatil ${d.config.holiday_mode}, SL ${d.config.sl_mode}`);
      } catch (e) {
        alert('Giriş kalkanı ayarı kaydedilemedi: ' + e.message);
      }
      loadEntryGuards();
    }
```
- Satır 2557'deki `loadCircuitConfig();` çağrısının altına `loadEntryGuards();` ekle.
- `setInterval(loadNewsBadge, 60000);` satırının altına `setInterval(loadEntryGuards, 60000);` ekle.
- `loadNewsBadge` içinde `const blk = ...` tanımından sonra ekle:
```js
        const hol = (s.holidays_now || []).length
          ? `<span class="text-amber-300">· Tatil: ${s.holidays_now.map(h => h.currency).join(', ')}</span>` : '';
```
Aynı fonksiyonda `<span>· ${nxt}</span> <span>· ${blk}</span>` parçasını `<span>· ${nxt}</span> <span>· ${blk}</span> ${hol}` yap.

**Adım 4:**
- `PYTHONPATH=. .venv/bin/pytest tests/test_ui_strategy_accordion.py -q` → hepsi passed
- Tam paket → `247 passed`

**Adım 5:** `git commit -m "feat(ui): Strategy › 6. Giriş Kalkanları accordion (settings, worst-case day, today's rejections), holiday in news badge (B-T9)"`

---

## T10 — Dağıtım, canlı doğrulama, vault

**Adım 1 — Son kontroller.**
- `PYTHONPATH=. .venv/bin/pytest tests -q` → `247 passed`
- `git status -uall`: yalnızca bu planın dosyaları olmalı. Başka oturumun `vault/*` ve `.hermes/plans/2026-11-26_*smc*` dosyalarına dokunma.

**Adım 2 — Dağıtım.** Açık pozisyonlar sunucu yeniden başlarken yaklaşık 3 sn yönetilmez; bu kabul edilebilir.
```bash
PID=$(ps aux | grep "[u]vicorn src.api.main" | awk '{print $2}'); kill $PID; sleep 8
ps aux | grep "[u]vicorn src.api.main" | awk '{print $2}'          # yeni PID
curl -s -o /dev/null -w "%{http_code}\n" localhost:8000/api/v1/health  # 200
```
(`pkill -f` kullanma; desen aracın kendi komut satırıyla da eşleşir.)

**Adım 3 — Canlı doğrulama.** `B=localhost:8000/api/v1`:

| Komut | Beklenen |
|---|---|
| `curl -s $B/operations/entry-guards` | §8'de onaylanan değerler (KV boşsa varsayılanlar: enforce, 7–16, index_only, açık risk açık, 0,25, structural) |
| `curl -s $B/news/status \| python3 -m json.tool \| grep -A4 holidays_now` | 27.11 05:00 UTC'ye kadar `USD Bank Holiday` |
| `curl -s $B/operations/circuit-breaker` | `state.worst_case_net` ve `open_risk_usd` dolu. 26.11'de 4 açık pozisyonla yaklaşık −1.575 $ / 920 $ |
| `curl -s -X POST $B/autopilot/scan-now` | `blocked` listesinde yeni nedenler görülebilir (`CIRCUIT_OPEN_RISK`, `NEWS_HOLIDAY`, `OFF_SESSION`…); hata yok |
| `curl -s $B/autopilot/rejections` | `day: 2026-11-26` (TSİ), `totals` dolmaya başlar |
| `curl -s $B/knowledge \| grep -o "Skorlama Modeli (v1.1)"` | eşleşme |
| `curl -s localhost:8000/ \| grep -c 'strat-acc-guards'` | ≥ 3 |
| `curl -s $B/screener/radar` | XAU/NAS gibi RSI > 70 adaylarda skor ≤ 45 |

Not: dağıtım 26.11'de yapılırsa en kötü gün senaryosu zaten limitin altında. Açık pozisyonlar kapanana kadar **yeni işlem açılmaz** (`CIRCUIT_OPEN_RISK`); bu beklenen davranıştır.

**Adım 4 — Tarayıcı kontrolü.**
- Strateji › 6. Giriş Kalkanları'nı aç. Bir ayarı değiştir (ör. seans bitişi 17) ve kaydedildiğini gör, sonra 16'ya geri al. Ret şeridi ve en kötü gün satırı dolu olmalı.
- Pipeline rozetinde "Tatil: USD" görünmeli.

**Adım 5 — Vault ve skill.**
- Yeni not `vault/04_Gelisme_ve_Hafiza/Giris_Kalkanlari_2026-11-26.md` (`durum::`, `toplam_test:: 247_passed`). İçerik: kalkan tablosu, ret nedenleri sözlüğü, §1 tablosu, kararlar.
- `Islem_Analizi_2026-11-26.md` → `durum:: cozuldu (bkz. [[Giris_Kalkanlari_2026-11-26]])`
- `02_Cekirdek_Moduller/Risk_ve_Yurutme_Motoru.md` → "6. Giriş kalkanları (B)"
- `03_AI_ve_Filtreler/Haber_Kalkani_ve_Swap_Yonetimi.md` → tatil kalkanı
- `Uygulama_Fazi_ve_Test_Raporu.md` → `toplam_test:: 247_passed` + satır
- `00_Index.md` → wikilink
- `00_Index.md` ve test raporunda başka oturumun commit edilmemiş değişiklikleri var. Yalnızca kendi bölümlerini `git add -p` ile stage et ya da commit dışı bırakıp kullanıcıya bildir.
- Skill `sinyalci-mumcu-workflow`:
  - `blocked` nedenleri listesine şunları ekle: COOLDOWN, ROLLOVER, OFF_SESSION, NEWS_HOLIDAY, ZONE_LEFT, SL_IN_NOISE, SL_TOO_WIDE, NO_ZONE, LOT_TOO_SMALL, OPEN_POSITION, MAX_POSITIONS, CIRCUIT_OPEN_RISK, OBSERVE_*
  - Şu notları ekle: `@pytest.mark.entry_guards` ve nötr ayar fixture'ı; `helpers_ap.guards()`; `entry_rejections` tablosu.
- Commit: `docs(vault): entry guards (B phase) note; update risk/news notes`

**Adım 6 — Rapor.** Kullanıcıya şunları raporla: değişenler, test sayısı, canlı doğrulama çıktıları, uyarılar (§7). **Push için onay iste.**

**Geri alma:**
- Her görev ayrı commit: `git revert <sha>` ve servis yeniden başlatma.
- Dağıtım gerektirmeden davranışı geri çevirmek için `PUT /operations/entry-guards` ile `sl_mode="fixed"`, `guards_mode="observe"`, `open_risk_breaker=false`, `holiday_mode="off"` ayarlanabilir.

---

## 7. Riskler ve ödünleşimler

1. **Kenar kanıtı yok.** Seans, bölge yakınlığı ve yapısal SL'nin beklentiyi iyileştirdiği ölçülmedi. 25.11 backtest'inde hiçbir SL/TP varyantı rastgele tabandan anlamlı ayrışmadı. Bu paket **risk ve geometri tutarlılığı** düzeltmesidir; performans iddiası değildir. Ölçüm Lab'ın (L8/L9) işidir.
2. **Çok sıkı olabilir.** Bugün 7 işlemin 0'ını açardı. `observe` modu ve ret defteri bu yüzden var. Ret defterinde canlı fiyat ve mum saati tutulduğu için reddedilen adayların varsayımsal sonucu sonradan 5m veriyle hesaplanabilir (Lab G6).
3. **Yapısal SL dolar riskini eşitler, NAS'ta riski artırır.** NAS100 işlem başına riski yaklaşık 50 $'dan %1'e (≈460 $) çıkar; #98 yapısal modda −460 $ kaybederdi. Daha önce ertelenen "riske göre lot" kararı bu görevle yeniden açılıyor (K-B1).
4. **FX'te büyük lot.** 0,5 ATR (≈4–5 pip) stopla lot 10'un üstüne çıkabilir. Paper hesapta sorun değil; gerçek brokerda spread ve kayma bu stopları yer. Ask/bid kullanılmadığı için (kullanıcı kararı) bu risk görünmez.
5. **Seans saatleri UTC'de sabit.** Yaz saatinde (Mart 2027) Londra açılışı 06 UTC olur ve pencere bir saat kayar. Mart'ta gözden geçirilmeli.
6. **Tatil penceresi olayın saat dilimine bağlı.** FF her olayı `-05:00` ile verir. JPY tatili de New York gününe göre işlenir (Tokyo günüyle 14 saat fark). `index_only` modunda yalnızca ABD endeksleri etkilendiği için pratik etkisi yok.
7. **Ret defteri büyümesi.** Gün/sembol/yön/neden/mum başına tek satır tutuluyor; günde yaklaşık 5 sembol × 24 mum × birkaç neden, yani en fazla birkaç yüz satır. Temizlik gerekmez.
8. **Lab paritesi.** Lab G2 ("canlı kuralların simülatörde birebir uygulanması") bu kalkanları içermeli. `entry_guards.py` saf olduğu için doğrudan import edilebilir; Lab planının sahibine not düşülmeli.

---

## 8. Kararlar (uygulamadan önce onay)

| # | Karar | Seçenekler | Önerim |
|---|---|---|---|
| K-B1 | SL yöntemi ve lot | **structural** (OB uzak kenarı + 0,25 ATR, 0,5–2,0 ATR bandı, lot %1 riskten) / fixed (bugünkü sabit pip ve sabit lot) | **structural.** Stop, kurulumun geçersiz olduğu yere konur ve işlem başı risk eşitlenir (madde 1 ve 6). Bunun için ertelenen "riske göre lot" kararının açılması gerekir. Onay vermezsen `fixed` kalır, T7 yalnızca kod olarak eklenir ve kapalı durur |
| K-B2 | Seans penceresi | **07–16 UTC** (10–19 TSİ) / yalnızca killzone'lar (07–10 ve 12–15 UTC) / kapalı | **07–16 UTC.** Basit, Londra ve NY örtüşmesini içerir. Bugünkü 3 zararlı işlem bu pencerenin dışındaydı (n=3, kanıt değil) |
| K-B3 | Tatil modu | **index_only** / all / off | **index_only.** Tatilde ABD endeksinin nakit seansı kapalı. FX'te Londra açık; `all` bugün bütün sembolleri kapatırdı |
| K-B4 | Strateji filtrelerinin modu | **enforce** / observe | **enforce,** 5 işlem günü sonunda ret defteriyle gözden geçirme. Risk kontrolleri (açık risk, tatil, haber) her iki modda da uygulanır |
| K-B5 | Bölge yakınlığı / en büyük SL | 0,25 ATR / 2,0 ATR | **0,25 / 2,0.** #101 2,05 ATR ile reddedilir; 2,5 seçilirse açılır |
| K-B6 | RSI tavanı düzeltmesi (skor v1.1) | evet / hayır | **Evet.** Kod, belgelenmiş kuralı uygulamıyordu. Bilgi Bankası'nda sürümle izlenecek |
| K-B7 | Açık risk dahil devre kesici | evet / hayır | **Evet.** Bugün açıklar stop olsaydı gün limiti aşılırdı (−1.575 $). Dağıtım günü yeni işlem açılmayabilir |
| K-B8 | En fazla 5 pozisyon sayımı (aynı döngüde açılanlar dahil) | evet / hayır | **Evet.** Küçük bir doğruluk düzeltmesi |

## 9. Sonraki fazlar (bu planın dışında)
- Kurulum yön değiştirince açık pozisyondan çıkış (analizdeki madde 11): Lab'da ölçülerek.
- Reddedilen adayların varsayımsal sonuç raporu (ret defteri + 5m veri): Lab G6 gölge modu.
- Açık pozisyonu olan sembolde her döngüde yeni sinyal üretilmesi (bugün USDJPY için 27 SELL sinyali EXPIRED oldu). Artık `OPEN_POSITION` olarak görünüyor; sinyal üretiminin durdurulup durdurulmayacağı ayrı bir karar.
- Seans saatlerinin yaz saatine göre ayarlanması (Mart 2027).
