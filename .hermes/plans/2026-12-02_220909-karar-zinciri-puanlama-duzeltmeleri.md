# Karar Zinciri & Puanlama Düzeltmeleri (Sweep+CHoCH çekirdeği)

**Hedef:** 02.12 denetiminde bulunan 4 hatayı ve 2 riski giriş kararını (hangi adayın işlem açtığını) değiştirmeden kapatmak: puan = kırılım toplamı, gerçek takılma nedenleri, elle uygulamada `ZONE_USED` paritesi, doğru ayarla V5 kontrolü, bozuk ayarda yeni işlem kilidi, Strateji sayfası metinleri.

> Plan kodu scratch'te çalıştırıldı: `/opt/data/cache/scratch/plan_chain_fix` (repo kopyası + bu plandaki kod) → **tam suite 574 passed** (bugün 549 + 25 yeni). Yeni 25 testin 19'u bugünkü kodla **kırmızı**, kalan 6'sı mevcut davranışı koruyan bekçi testleri.

---

## 1. Mevcut durum (kodda doğrulandı, `master` @ `cef1535` + başka oturumun commit'lenmemiş audit-log işi)

| # | Bulgu | Kod | Kanıt |
|---|---|---|---|
| 1 | Sweep puanı kırılım toplamına eşit değil: `NO_ZONE` puan 20 / kırılım 0, `R_BAND` puan 40 / kırılım 60 | `src/execution/screener_engine.py:104-109` | Canlı `/screener/radar`: 5 sembolde `score 20`, `score_breakdown` hepsi 0 |
| 2 | 75 altı her sweep adayı huni/izde `NO_DIRECTION` ("puan 60'ın altında") görünüyor; `NO_ZONE/WAIT_ZONE/R_BAND/NO_DATA` kodları REASONS'ta var ama hiç üretilmiyor | `src/execution/decision_chain.py:89-95` | `/strategy/pipeline` funnel: `NO_DIRECTION ×5` |
| 3 | V5 (`journal_check`) eski formülle yeniden puanlıyor (`exp_cfg` ve canlı fiyat geçilmiyor) | `src/backtest/journal_check.py:60` | Örneklemde 430 adayın 427'sinde sahte sapma |
| 4 | Elle uygulama (`POST /signals/{id}/execute`) `ZONE_USED` kontrol etmiyor, bölgeyi işaretlemiyor | `src/api/routes.py:370-416` | Sinyal tablosunda bölge bilgisi yok |
| 5 | `chain_experiment_config` KV bozuksa sessizce `legacy` çekirdek + sabit SL + sabit lota düşüyor | `src/execution/autopilot_engine.py:344-346` | `ChainExperimentConfig()` varsayılanı `legacy` |
| 8 | Strateji sayfası: kurulum adımının açıklaması eski formül; sinyal ömrü sembol bazlı ömürleri göstermiyor | `decision_chain.py:24` (`STAGES.plain`), `:243/:247` | Sayfa "Trend, geri çekilme, RSI…" ve "60 dk" yazıyor; XAU/NAS 15 dk |

**Doğrulanan, değişmeyen davranış:** 1–2 Aralık günlüğündeki 44.593 sweep adayı canlı ayarla yeniden puanlandı → score/setup/SL/bölge alanlarında **0 fark**. Yeni V5 kodu 01.12 günlüğünde yalnız `score` alanında fark buluyor: `20→0` (21.566) ve `40→60` (187). Bu fark tam olarak Görev 1'in bilinçli değişikliği; başka alan farkı yok.

**Giriş kararı değişmez:** `qualifies()` yalnız `score ≥ 75 && setup ∈ {BUY,SELL}` ister. Sweep çekirdeğinde bu yalnız `score == 85` (her iki kodda da) iken doğrudur. Yeni puanlar (0/40/60) hepsi `setup="NONE"`. Backtest/canlı işlem listesi birebir aynı kalır.

## 2. Mimari yaklaşım

Puan, `SWEEP_WEIGHTS` sabitinden türetilen kırılımın toplamı olur (tek kaynak). Takılma kodu sweep çekirdeğinde `reason` başındaki koddan okunur. Sinyal kaydı bölge anahtarını (`zone_key` kolonu) taşır, böylece elle uygulama otopilotla aynı `ZONE_USED` kuralını uygular. Karar günlüğü her kayda o anki zincir ayarını yazar; V5 bunu (yoksa canlı KV'yi) kullanır. Bozuk zincir ayarı yeni bir kalkan kodu (`CONFIG_INVALID`) ile yeni işlemleri kilitler; SL/TP yönetimi ve tarama etkilenmez (Invariant 2).

## 3. Kararlar

| # | Karar | Önerilen (varsayılan) | Alternatif |
|---|---|---|---|
| D0 | Başka oturumun commit'lenmemiş audit-log işi (`autopilot_engine.py`, `routes.py`, `db_manager.py`, `main.py`, `settings_manager.py`, `runner.py`, `ui/index.html`, `event_logger.py`, 4 test dosyası, vault) | **Görev 0'da kendi commit'i olarak önce commit'lenir** (bugün 549 passed). Bu plan aynı dosyalara dokunuyor ve `audit_logger`'a dayanıyor | Kullanıcı kendisi commit'ler; plan bekler |
| D1 | Sweep puan eşlemesi | **Puan = kırılım toplamı:** NO_DATA 0, NO_ZONE 0, WAIT_ZONE 40, R_BAND 60, hazır 85 | Eski puanları koruyup kırılıma görünmez "veri 20" anahtarı eklemek (85'i bozar, önerilmez) |
| D2 | Bozuk zincir ayarı | **Yeni işlem `CONFIG_INVALID` ile kilitlenir**, radar taraması ve SL/TP sürer; ayar kaydedilince kilit kalkar | Canlı değerleri koda gömmek (ikinci gerçek kaynağı yaratır) |
| D3 | Boş (hiç yazılmamış) zincir ayarı | **Bugünkü gibi `legacy`** — Backtest Lab BASE koşuları boş KV'ye dayanıyor | Boşu da hata saymak (BT'yi kırar) |
| D4 | Elle uygulamada `_entry_gate` (FEED_STALE/DRIFT) | **Eklenmez**: sinyal yaşam döngüsü zaten aynı işi yapıyor (TTL en geç sonraki H1 kapanışı, canlı fiyat kayması ≤ 0,25R, `manual_execute_policy=reject`) | `atr14/bar_time`'ı sinyale yazıp kapıyı çalıştırmak (YAGNI) |

## 4. Görevler

Ortak komut öneki (repo kökünden):

```bash
cd /opt/data/Sinyalci_Mumcu
T="env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest -q -p no:cacheprovider"
```

> `ui/index.html`'e bu planda **dokunulmaz** (Kokpit kartı zaten `score_breakdown` + `score` okuyor; puan = toplam olunca kendiliğinden tutarlı).

### Görev 0 — Ön koşul: temiz başlangıç (D0)

1. `git status --short` → listede yukarıdaki audit-log dosyaları duruyorsa **dur ve kullanıcıya sor**: "Audit-log işini ayrı commit'leyeyim mi?" Onay gelirse:
2. `$T tests` → beklenen: `549 passed`.
3. Yalnız o işin dosyalarını açık yolla stage'le (dizin stage etme), `git status --short | grep '^A\|^M '` ile kontrol et, önceki commit'in yazarıyla `git commit -m "feat(audit): işlem/olay loglama ve audit API"`.
4. `git status --short src tests` → boş olmalı.

### Görev 1 — Puan = kırılım toplamı (Bulgu 1)

**1a. Kırmızı test.** `tests/test_chain_scoring_audit.py` dosyasını oluştur:

```python
"""Karar zinciri & puanlama denetimi (2026-12-02): puan = kırılım toplamı, gerçek takılma kodu,
bozuk zincir ayarında yeni işlem kilidi, Strateji sayfası metinleri, sinyalde bölge anahtarı."""
import asyncio
from datetime import datetime, timedelta, timezone
from unittest import mock

import pytest

from src.common.clock import SimClock
from src.common.settings_schema import ChainExperimentConfig
from src.common.types import OHLCVBar, TimeFrame
from src.execution import decision_chain as chain
from src.execution import screener_engine as se
from src.execution.autopilot_engine import AutopilotEngine
from src.smc import sweep_reversal as sr
from src.storage.db_manager import DatabaseManager

from helpers_ap import FakeScreener, cand

NOW = datetime(2026, 11, 25, 10, 5, tzinfo=timezone.utc)   # Çarşamba, piyasa açık
PX = {"GBPUSD": 1.31, "EURUSD": 1.10}
SWEEP_CFG = ChainExperimentConfig(strategy_core="sweep_reversal", entry_mode="confirm", sl_mode="structural",
                                  lot_mode="risk_pct", closed_only=True, r_min_atr=1.0, r_max_atr=4.5)


class _News:
    guard = None

    def blocks_new_trade(self, symbol, now=None):
        return None

    def is_stale(self, now=None):
        return False

    def holidays(self):
        return {}


def _engine(db, clock):
    return AutopilotEngine(db=db, screener=FakeScreener(), news_service=_News(), clock=clock,
                           price_source=lambda s: PX.get(s.upper()), rollover_fn=lambda dt: False)


def _make(tmp_path, kv=None):
    clock = SimClock(NOW)
    db = DatabaseManager(sqlite_path=str(tmp_path / "s.db"), duckdb_path=str(tmp_path / "a.duckdb"), clock=clock)
    for k, v in (kv or {}).items():
        db.set_kv(k, v)
    return _engine(db, clock), db


def _c(sym="GBPUSD", **kw):
    p = PX[sym]
    return cand(sym, price=p, atr14=p * 0.002, bar_time=NOW.replace(minute=0).isoformat(),
                updated_at=NOW.isoformat(), **kw)


def _flat_bars(n=60):
    t0 = NOW - timedelta(hours=n)
    return [OHLCVBar(symbol="EURUSD", timeframe=TimeFrame.H1, timestamp=t0 + timedelta(hours=i),
                     open=1.08, high=1.0802, low=1.0798, close=1.0801, volume=1.0) for i in range(n)]


# ---------- 1) puan = kırılım toplamı ----------

@pytest.mark.parametrize("code,score", [("NO_DATA", 0), ("NO_ZONE", 0), ("WAIT_ZONE", 40), ("R_BAND", 60), (None, 85)])
def test_sweep_score_equals_breakdown_sum(code, score):
    ev = sr.EvalResult(code, "BUY" if code is None else None, 1.07, 0.001, 1.079, 1.0795, NOW, "x")
    with mock.patch.object(sr, "evaluate", return_value=ev):
        c = se.score_bars("EURUSD", _flat_bars(), now=NOW, exp_cfg=SWEEP_CFG, live_price=1.081)
    assert c.score == score
    assert c.score == sum(c.score_breakdown.values())
    assert chain.qualifies(c) is (code is None)


def test_sweep_weights_total_is_ready_score():
    assert se.SWEEP_WEIGHTS == {"sweep_choch": 40, "confirm": 20, "r_band": 25}
    assert sum(se.SWEEP_WEIGHTS.values()) == 85 >= chain.MIN_SIGNAL_SCORE
```

Çalıştır: `$T tests/test_chain_scoring_audit.py` → beklenen: **3 failed, 3 passed** (`NO_ZONE-0`, `R_BAND-60` ve `SWEEP_WEIGHTS` yok → kırmızı).

**1b. Uygulama.** `src/execution/screener_engine.py`:

`DIRECTION_MIN_SCORE = 60 ...` satırının hemen altına ekle:

```python
# Sweep+CHoCH çekirdeğinin aşama puanları (toplam 85 = giriş hazır; MIN_SIGNAL_SCORE 75)
SWEEP_WEIGHTS = {"sweep_choch": 40, "confirm": 20, "r_band": 25}
```

`score_bars` içindeki şu bloğu:

```python
        score = 85 if ok else (40 if ev.code in ("WAIT_ZONE", "R_BAND") else (20 if ev.code == "NO_ZONE" else 0))
        bd = {
            "sweep_choch": 40 if ev.code not in ("NO_DATA", "NO_ZONE") else 0,
            "confirm": 20 if ev.code not in ("NO_DATA", "NO_ZONE", "WAIT_ZONE") else 0,
            "r_band": 25 if ev.code is None else 0,
        }
```

şununla değiştir:

```python
        # Puan = kırılımın toplamı (tek kaynak): NO_DATA/NO_ZONE 0, WAIT_ZONE 40, R_BAND 60, hazır 85
        bd = {
            "sweep_choch": SWEEP_WEIGHTS["sweep_choch"] if ev.code in (None, "WAIT_ZONE", "R_BAND") else 0,
            "confirm": SWEEP_WEIGHTS["confirm"] if ev.code in (None, "R_BAND") else 0,
            "r_band": SWEEP_WEIGHTS["r_band"] if ev.code is None else 0,
        }
        score = sum(bd.values())
```

(`ok = ...` satırı kalır; `setup` ve `reason` için kullanılıyor.)

**1c. Yeşil.** `$T tests/test_chain_scoring_audit.py tests/core/test_score_bars.py tests/test_sweep_integration.py` → `All passed` (beklenen `6` + mevcutlar; başarısız 0).

**1d. Commit:** `git add src/execution/screener_engine.py tests/test_chain_scoring_audit.py && git commit -m "fix(score): sweep puanı = kırılım toplamı (NO_ZONE 0, R_BAND 60)"`

### Görev 2 — Gerçek takılma kodu (Bulgu 2)

**2a. Kırmızı test.** `tests/test_chain_scoring_audit.py` sonuna ekle:

```python


# ---------- 2) takılma kodu ----------

@pytest.mark.parametrize("head", ["NO_DATA", "NO_ZONE", "WAIT_ZONE", "R_BAND"])
def test_base_code_uses_sweep_reason_code(head):
    c = cand(setup="NONE", score=0, reason=f"{head}: açıklama", strategy_core="sweep_reversal")
    assert chain.base_code(c) == head


def test_base_code_legacy_unchanged():
    assert chain.base_code(cand(setup="NONE", score=55, reason="NO_ZONE: x")) == "NO_DIRECTION"
    assert chain.base_code(cand(setup="NONE", score=0, reason="garip", strategy_core="sweep_reversal")) == "NO_DIRECTION"


def test_sweep_insufficient_bars_trace_is_no_data():
    c = se.score_bars("EURUSD", _flat_bars(30), now=NOW, exp_cfg=SWEEP_CFG, live_price=1.081)
    assert c.price > 0 and chain.base_code(c) == "NO_DATA"
```

Çalıştır: `$T tests/test_chain_scoring_audit.py -k "base_code or insufficient"` → **5 failed, 1 passed**.

**2b. Uygulama.** `src/execution/decision_chain.py`:

`REASONS` sözlüğünün kapanış `}`'inden hemen sonra ekle:

```python

# Sweep+CHoCH çekirdeğinin kurulum adımı kodları (sweep_reversal.evaluate → reason başı)
SWEEP_SETUP_CODES = ("NO_DATA", "NO_ZONE", "WAIT_ZONE", "R_BAND")
```

`base_code` fonksiyonunun tamamını şununla değiştir:

```python
def base_code(cand) -> str:
    """Puan/yön/veri yüzünden elenen adayın nedeni (qualifies False iken).

    Sweep+CHoCH çekirdeği nedenini `reason` başına yazar ("NO_ZONE: ..."); o kod aynen kullanılır.
    """
    if not cand.price or cand.price <= 0:
        return "NO_DATA"
    if getattr(cand, "strategy_core", "legacy") == "sweep_reversal":
        head = (cand.reason or "").split(":", 1)[0].strip()
        if head in SWEEP_SETUP_CODES:
            return head
    if cand.setup not in ("BUY", "SELL"):
        return "NO_DIRECTION"
    return "LOW_SCORE"
```

**2c. Yeşil.** `$T tests/test_chain_scoring_audit.py tests/test_decision_chain.py` → 0 failed (mevcut `test_base_code_and_qualifies` ve `test_trace_circuit_locked_early_return` legacy adaylarla `NO_DIRECTION` beklemeye devam eder ve geçer).

**2d. Commit:** `git add src/execution/decision_chain.py tests/test_chain_scoring_audit.py && git commit -m "fix(chain): sweep adayının gerçek takılma kodu (NO_ZONE/WAIT_ZONE/R_BAND/NO_DATA)"`

### Görev 3 — Sinyal bölge anahtarını taşır + elle uygulamada `ZONE_USED` (Bulgu 4)

**3a. Kırmızı testler.**

`tests/test_chain_scoring_audit.py` sonuna ekle:

```python


# ---------- 4) sinyal bölge anahtarını taşır ----------

def test_signal_stores_zone_key(tmp_path):
    eng, db = _make(tmp_path)
    eng.toggle_autopilot(False)
    c = _c("GBPUSD", ob_top=1.3110, ob_bottom=1.3090, ob_created_at="2026-11-25T08:00:00+00:00")
    eng.screener.next_candidates = [c]
    asyncio.run(eng.run_cycle())
    sig = db.get_signals(limit=1)[0]
    assert sig["zone_key"] == AutopilotEngine.zone_key(c)


def test_zone_used_by_key(tmp_path):
    eng, _ = _make(tmp_path)
    key = "GBPUSD|BUY|2026-11-25T08:00:00+00:00|1.311|1.309"
    assert eng.zone_used_by_key(key) is False and eng.zone_used_by_key(None) is False
    eng._mark_zone_traded(key)
    assert eng.zone_used_by_key(key) is True
```

`tests/test_signal_api.py` sonuna ekle (dosyadaki `api` fixture'ını ve `_sig`'i kullanır):

```python


# ---------- Elle uygulama: bölge başına tek işlem (otopilotla aynı ZONE_USED kuralı) ----------

ZKEY = "GBPUSD|BUY|2026-11-25T08:00:00+00:00|1.311|1.309"


def _zone_sig(db):
    exp = (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat()
    return db.record_signal(symbol="GBPUSD", direction="BUY", entry_price=1.3100, stop_loss=1.3080,
                            take_profit_1=1.3140, take_profit_2=1.3180, score=85, reason="t",
                            expires_at=exp, zone_key=ZKEY)


def test_manual_execute_blocks_used_zone(api):
    client, db, engine, prices = api
    sid = _zone_sig(db)
    engine._mark_zone_traded(ZKEY)
    prices["GBPUSD"] = 1.3101
    r = client.post(f"/api/v1/signals/{sid}/execute").json()
    assert r["status"] == "error" and r["code"] == "ZONE_USED"
    assert db.get_open_trades() == []
    assert db.get_signal(sid)["status"] == "ACTIVE"


def test_manual_execute_marks_zone_traded(api):
    client, db, engine, prices = api
    sid = _zone_sig(db)
    prices["GBPUSD"] = 1.3101
    r = client.post(f"/api/v1/signals/{sid}/execute").json()
    assert r["status"] == "ok"
    assert ZKEY in engine.traded_zones


def test_manual_execute_without_zone_key_still_works(api):
    client, db, engine, prices = api
    sid = _sig(db)
    prices["GBPUSD"] = 1.3101
    assert client.post(f"/api/v1/signals/{sid}/execute").json()["status"] == "ok"
    assert engine.traded_zones == {} or all("GBPUSD" not in k for k in engine.traded_zones)
```

Çalıştır: `$T tests/test_chain_scoring_audit.py tests/test_signal_api.py -k "zone"` → **4 failed** (KeyError `zone_key`, AttributeError `zone_used_by_key`, TypeError `record_signal(zone_key=)`), `without_zone_key` geçer.

**3b. Uygulama — `src/storage/db_manager.py`:**

Sinyal migration döngüsüne bir satır ekle:

```python
            for ddl in (
                "ALTER TABLE signals ADD COLUMN expires_at TEXT;",
                "ALTER TABLE signals ADD COLUMN invalidation_reason TEXT;",
                "ALTER TABLE signals ADD COLUMN setup_miss_count INTEGER NOT NULL DEFAULT 0;",
                "ALTER TABLE signals ADD COLUMN zone_key TEXT;",
            ):
```

`record_signal` imzası:

```python
        signal_uid: Optional[str] = None,
        expires_at: Optional[str] = None,
        zone_key: Optional[str] = None,
    ) -> int:
```

`record_signal` içindeki INSERT:

```python
            cursor.execute("""
                INSERT INTO signals (
                    symbol, timeframe, direction, entry_price, stop_loss,
                    take_profit_1, take_profit_2, score, ml_prob, reason, status, created_at, signal_uid,
                    expires_at, zone_key
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ACTIVE', ?, ?, ?, ?)
            """, (symbol, timeframe, direction, entry_price, stop_loss,
                  take_profit_1, take_profit_2, score, ml_prob, reason, now_str, signal_uid, expires_at, zone_key))
```

**3c. Uygulama — `src/execution/autopilot_engine.py`:**

İmport bloğunda `from datetime import datetime, timezone, timedelta` satırının altına:

```python
from types import SimpleNamespace
```

`_is_zone_used` metodunun hemen altına (`save_chain_experiment_config`'den önce) ekle:

```python
    def zone_used_by_key(self, zkey: Optional[str]) -> bool:
        """Sinyalde saklı bölge anahtarıyla ZONE_USED kontrolü (elle uygulama; otopilotla aynı kural)."""
        if not zkey:
            return False
        parts = zkey.split("|")
        try:
            top, bottom = float(parts[3]), float(parts[4])
        except (IndexError, ValueError):
            return zkey in self.traded_zones
        probe = SimpleNamespace(ticker=parts[0], setup=parts[1], ob_top=top, ob_bottom=bottom)
        return self._is_zone_used(probe, zkey)
```

`_run_cycle_impl` içindeki `self.db.record_signal(...)` çağrısında son satırı:

```python
                signal_uid=signal_uid, expires_at=expires_at, zone_key=zkey
            )
```

(Anahtar sırası `SYM|DIR|CREATED_AT|TOP|BOTTOM`; `zone_key()` ile aynı. Örtüşme kontrolü `_is_zone_used` içinde `(bot, top)` olarak zaten doğru çevriliyor.)

**3d. Uygulama — `src/api/routes.py` `execute_signal`:**

```python
    shield = autopilot_engine.entry_shield_block(sym, autopilot_engine.clock.now())
    zkey = target.get("zone_key")
    if not shield and autopilot_engine.zone_used_by_key(zkey):
        shield = ("ZONE_USED", None)
    open_trades = autopilot_engine.db.get_open_trades()
```

ve `open_paper_trade(...)` çağrısının hemen altına:

```python
    if zkey:
        autopilot_engine._mark_zone_traded(zkey)
```

(Kontrol sırası otopilotla aynı: kalkanlar → bölge → risk kilitleri. Engellenen istek mevcut `MANUAL_EXECUTE_BLOCKED` log + `{"status":"error","code":"ZONE_USED"}` yolundan döner; sinyal ACTIVE kalır.)

**3e. Yeşil.** `$T tests/test_chain_scoring_audit.py tests/test_signal_api.py tests/test_storage.py tests/test_autopilot_lifecycle.py tests/test_audit_api.py tests/test_cockpit_analytics.py` → 0 failed.

**3f. Commit:** `git add src/storage/db_manager.py src/execution/autopilot_engine.py src/api/routes.py tests/test_chain_scoring_audit.py tests/test_signal_api.py && git commit -m "fix(chain): elle uygulamada ZONE_USED paritesi (sinyal zone_key taşır)"`

### Görev 4 — V5 doğru zincir ayarıyla (Bulgu 3)

**4a. Kırmızı test.** `tests/backtest/test_journal_check.py` sonuna ekle:

```python


# ---------- Sweep+CHoCH çekirdeği: kayıt kendi zincir ayarını taşır ----------

def _write_sweep(tmp_path, monkeypatch, with_state_cfg=True, tamper=False):
    from datetime import timedelta
    from src.common.settings_schema import ChainExperimentConfig
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from test_sweep_integration import _closed_bars

    monkeypatch.setenv("SINYALCI_JOURNAL_DIR", str(tmp_path))
    cfg = ChainExperimentConfig(strategy_core="sweep_reversal", entry_mode="confirm", sl_mode="structural",
                                lot_mode="risk_pct", closed_only=True, r_min_atr=0.5, r_max_atr=5.0)
    bars = _closed_bars()
    now = bars[-1].timestamp + timedelta(hours=1)
    c = score_bars("EURUSD", bars, now=now, exp_cfg=cfg, live_price=1.010).model_dump()
    assert c["setup"] == "BUY" and c["score"] == 85
    if tamper:
        c["structural_sl"] = 0.9
    rows = [{"t": b.timestamp.isoformat(), "o": b.open, "h": b.high, "l": b.low, "c": b.close, "v": b.volume}
            for b in bars]
    jw = JournalWriter()
    state = {"exp_cfg": cfg.model_dump()} if with_state_cfg else {}
    return jw.write({"ts": now.isoformat(), "candidates": [c], "bars": {"EURUSD": jw.bars_entry("EURUSD", rows[:-1], rows[-1])},
                     "prices": {}, "state": state, "result": {}}, now=now), cfg


def test_journal_replay_sweep_uses_record_cfg(tmp_path, monkeypatch):
    from src.backtest.journal_check import check_file
    path, _ = _write_sweep(tmp_path, monkeypatch)
    rep = check_file(path)
    assert rep["candidates"] == 1 and rep["mismatches"] == [] and rep["ok"]


def test_journal_replay_sweep_detects_divergence(tmp_path, monkeypatch):
    from src.backtest.journal_check import check_file
    path, _ = _write_sweep(tmp_path, monkeypatch, tamper=True)
    rep = check_file(path)
    assert not rep["ok"] and rep["mismatches"][0]["fields"] == ["structural_sl"]


def test_journal_replay_sweep_without_cfg_is_skipped_not_mismatched(tmp_path, monkeypatch):
    from src.backtest.journal_check import check_file
    path, cfg = _write_sweep(tmp_path, monkeypatch, with_state_cfg=False)
    rep = check_file(path)
    assert rep["skipped_no_cfg"] == 1 and rep["candidates"] == 0 and rep["mismatches"] == [] and not rep["ok"]
    rep2 = check_file(path, exp_cfg=cfg)          # eski günlük: canlı ayarla yeniden puanlanır
    assert rep2["ok"] and rep2["candidates"] == 1
```

Çalıştır: `$T tests/backtest/test_journal_check.py` → **3 failed, 3 passed**.

**4b. Uygulama — `src/backtest/journal_check.py`:**

İmportları şöyle yap:

```python
from typing import Any, Dict, List, Optional

from src.common.settings_schema import ChainExperimentConfig
from src.common.types import OHLCVBar, TimeFrame
from src.execution.screener_engine import score_bars
```

`check_file` fonksiyonunun tamamını şu iki fonksiyonla değiştir:

```python
def _record_cfg(rec: Dict[str, Any], default: Optional[ChainExperimentConfig]) -> Optional[ChainExperimentConfig]:
    """Kaydın kendi zincir ayarı (state.exp_cfg); yoksa/bozuksa çağıranın verdiği varsayılan."""
    raw = (rec.get("state") or {}).get("exp_cfg")
    if raw:
        try:
            return ChainExperimentConfig.model_validate(raw)
        except Exception:
            return default
    return default


def check_file(path: Path, exp_cfg: Optional[ChainExperimentConfig] = None) -> Dict[str, Any]:
    """exp_cfg: state.exp_cfg taşımayan (eski) kayıtlar için zincir ayarı. Sweep adayı ayarsız yeniden puanlanmaz."""
    closed: Dict[str, List[Dict[str, Any]]] = {}
    records = n_cand = 0
    mismatches: List[Dict[str, Any]] = []
    missing = no_cfg = 0
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            rec = json.loads(line)
            records += 1
            now = datetime.fromisoformat(rec["ts"])
            cfg = _record_cfg(rec, exp_cfg)
            for sym, be in (rec.get("bars") or {}).items():
                if "closed" in be:
                    closed[sym] = be["closed"]
            for c in rec.get("candidates", []):
                sym = c["ticker"]
                be = (rec.get("bars") or {}).get(sym)
                if be is None or sym not in closed:
                    missing += 1
                    continue
                is_sweep = c.get("strategy_core") == "sweep_reversal"
                if is_sweep and (cfg is None or cfg.strategy_core != "sweep_reversal"):
                    no_cfg += 1
                    continue
                rows = closed[sym] + ([be["forming"]] if be.get("forming") else [])
                n_cand += 1
                # Sweep çekirdeği R bandını canlı REST fiyatıyla ölçer; aday o fiyatı `price` alanında taşır
                got = score_bars(sym, _bars(sym, rows), now=now, exp_cfg=cfg,
                                 live_price=c.get("price") if is_sweep else None).model_dump()
                fields = _diff(c, got)
                if fields:
                    mismatches.append({"ts": rec["ts"], "symbol": sym, "fields": fields,
                                       "live": {k: c.get(k) for k in fields}, "replay": {k: got.get(k) for k in fields}})
    return {"file": str(path), "records": records, "candidates": n_cand, "missing_bars": missing,
            "skipped_no_cfg": no_cfg, "mismatches": mismatches, "ok": not mismatches and n_cand > 0}
```

**4c. Uygulama — `src/execution/autopilot_engine.py` `_write_journal`:** `"state"` sözlüğünde `"enabled": self.enabled,` satırının altına:

```python
                    "exp_cfg": self.exp_cfg.model_dump() if getattr(self, "exp_cfg", None) else None,
```

**4d. Uygulama — `scripts/bt_journal_check.py`:** `def main():` satırının hemen üstüne ekle:

```python
def _live_exp_cfg():
    """state.exp_cfg taşımayan eski günlükler için canlı zincir ayarı (salt okunur; yoksa/bozuksa None)."""
    import sqlite3
    from src.common.settings_schema import ChainExperimentConfig
    db_path = os.environ.get("SINYALCI_SQLITE_PATH") or str(ROOT / "data" / "sinyalci.db")
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        try:
            row = con.execute("SELECT value FROM system_kv WHERE key = 'chain_experiment_config'").fetchone()
        finally:
            con.close()
        return ChainExperimentConfig.model_validate_json(row[0]) if row and row[0] else None
    except Exception:
        return None
```

`main()` içinde `rep = check_file(f)` → `rep = check_file(f, exp_cfg=_live_exp_cfg())`.

Özet çıktı satırı `{k: rep[k] for k in ("day", "ok", "records", "candidates")}` → `{k: rep.get(k) for k in ("day", "ok", "records", "candidates", "skipped_no_cfg")}`.

**4e. Yeşil.** `$T tests/backtest/test_journal_check.py tests/test_decision_chain.py tests/test_chain_scoring_audit.py` → 0 failed.

**4f. Salt okunur gerçek veri kontrolü** (Görev 1 sonrası beklenen fark yalnız `score`):

```bash
env -u PYTHONHOME PYTHONPATH=. .venv/bin/python -c "
import sys; sys.path.insert(0,'scripts')
from collections import Counter; from pathlib import Path
from src.backtest.journal_check import check_file; from bt_journal_check import _live_exp_cfg
r=check_file(Path('data/journal/2026-12-01.jsonl.gz'), exp_cfg=_live_exp_cfg())
print(r['candidates'], r['skipped_no_cfg'], Counter(tuple(m['fields']) for m in r['mismatches']), Counter((m['live']['score'],m['replay']['score']) for m in r['mismatches']))"
```

Beklenen (scratch'te ölçüldü, ~4 dk): `23308 0 Counter({('score',): 21753}) Counter({(20, 0): 21566, (40, 60): 187})`. **Başka alan çıkarsa dur ve raporla.** Not: script `data/journal/check_*.json` yazar; bu komut yazmaz.

**4g. Commit:** `git add src/backtest/journal_check.py src/execution/autopilot_engine.py scripts/bt_journal_check.py tests/backtest/test_journal_check.py && git commit -m "fix(bt): V5 sweep adaylarını kaydın zincir ayarıyla yeniden puanlar"`

### Görev 5 — Bozuk zincir ayarında yeni işlem kilidi (Risk 5, D2/D3)

**5a. Kırmızı test.** `tests/test_chain_scoring_audit.py` sonuna ekle:

```python


# ---------- 5) bozuk zincir ayarı ----------

def test_corrupt_chain_config_blocks_new_entries(tmp_path):
    eng, db = _make(tmp_path, kv={"chain_experiment_config": "{bozuk"})
    assert eng.exp_cfg_error and "chain_experiment_config" in eng.exp_cfg_error
    code, _ = eng.entry_shield_block("GBPUSD", NOW)
    assert code == "CONFIG_INVALID"
    eng.screener.next_candidates = [_c("GBPUSD")]
    res = asyncio.run(eng.run_cycle())
    assert res["trades_opened"] == 0
    assert res["trace"][0]["code"] == "CONFIG_INVALID"
    assert {"symbol": "GBPUSD", "reason": "CONFIG_INVALID",
            "detail": eng.exp_cfg_error} in res["blocked"]


def test_saving_chain_config_clears_lock(tmp_path):
    eng, db = _make(tmp_path, kv={"chain_experiment_config": "{bozuk"})
    eng.save_chain_experiment_config(SWEEP_CFG)
    assert eng.exp_cfg_error is None
    assert eng.entry_shield_block("GBPUSD", NOW) is None


def test_missing_chain_config_is_not_an_error(tmp_path):
    eng, _ = _make(tmp_path)
    assert eng.exp_cfg_error is None and eng.exp_cfg.strategy_core == "legacy"
```

Çalıştır: `$T tests/test_chain_scoring_audit.py -k chain_config` → **3 failed**.

**5b. Uygulama — `src/execution/decision_chain.py`:** `REASONS` içinde `"CIRCUIT_LOCKED": ...` satırının altına:

```python
    "CONFIG_INVALID": ("shields", "Strateji ayarı okunamadı: yeni işlem kapalı"),
```

**5c. Uygulama — `src/execution/autopilot_engine.py`:**

`_load_config` içindeki zincir ayarı bloğunu:

```python
        raw_exp = self.db.get_kv(CHAIN_EXP_KV_KEY, "")
        try:
            self.exp_cfg = ChainExperimentConfig.model_validate_json(raw_exp) if raw_exp else ChainExperimentConfig()
        except Exception:
            self.exp_cfg = ChainExperimentConfig()
```

şununla değiştir:

```python
        raw_exp = self.db.get_kv(CHAIN_EXP_KV_KEY, "")
        self.exp_cfg_error: Optional[str] = None
        try:
            self.exp_cfg = ChainExperimentConfig.model_validate_json(raw_exp) if raw_exp else ChainExperimentConfig()
        except Exception as e:
            # Bozuk ayar sessizce eski stratejiye dönmesin: yeni işlem CONFIG_INVALID ile kilitlenir
            self.exp_cfg = ChainExperimentConfig()
            self.exp_cfg_error = f"{CHAIN_EXP_KV_KEY} okunamadı: {type(e).__name__}"
            print(f"UYARI: {self.exp_cfg_error} — yeni işlem açılışı kilitlendi")
```

`save_chain_experiment_config` içinde `self.exp_cfg = cfg` satırının altına:

```python
        self.exp_cfg_error = None
```

`entry_shield_block` docstring'inin hemen altına (cooldown kontrolünden ÖNCE):

```python
        cfg_err = getattr(self, "exp_cfg_error", None)
        if cfg_err:
            return "CONFIG_INVALID", cfg_err
```

(`entry_shield_block` otopilot ve elle uygulamanın ortak kalkanı → ikisi de kilitlenir. `_manage_open_trades` ve `scan_all` bu yoldan geçmez → Invariant 2 korunur.)

**5d. Yeşil.** `$T tests/test_chain_scoring_audit.py tests/test_decision_chain.py tests/test_chain_ab_flags.py tests/test_signal_api.py` → 0 failed.

**5e. Commit:** `git add src/execution/decision_chain.py src/execution/autopilot_engine.py tests/test_chain_scoring_audit.py && git commit -m "fix(chain): bozuk zincir ayarında yeni işlem CONFIG_INVALID ile kilitlenir"`

### Görev 6 — Strateji sayfası metinleri (Bulgu 8)

**6a. Test.** `tests/test_chain_scoring_audit.py` sonuna ekle:

```python


# ---------- 8) Strateji sayfası metinleri ----------

def test_sweep_setup_plain_text_and_symbol_ttl(tmp_path):
    eng, _ = _make(tmp_path)
    eng.save_chain_experiment_config(SWEEP_CFG)
    eng.signal_cfg = eng.signal_cfg.model_copy(update={"default_ttl_min": 60,
                                                       "ttl_min_by_symbol": {"XAUUSD": 15, "EURUSD": 60}})
    st = {s["id"]: s for s in chain.stages_with_rules(eng.chain_params())}
    assert "CHoCH" in st["setup"]["plain"] and "RSI" not in st["setup"]["plain"]
    assert "sinyal ömrü 60 dk (XAUUSD 15 dk)" in st["signal"]["rule"]


def test_legacy_setup_plain_text_kept(tmp_path):
    eng, _ = _make(tmp_path)
    st = {s["id"]: s for s in chain.stages_with_rules(eng.chain_params())}
    assert st["setup"]["plain"] == next(s for s in chain.STAGES if s["id"] == "setup")["plain"]
```

Çalıştır: `$T tests/test_chain_scoring_audit.py -k "plain or ttl"` → **1 failed, 1 passed** (legacy bekçi testi zaten geçer).

**6b. Uygulama — `src/execution/decision_chain.py`:**

`SWEEP_SETUP_CODES` satırının altına:

```python

SWEEP_SETUP_PLAIN = ("Fiyatın önceki bir dip/tepedeki stopları süpürüp geri kapanması (Sweep) ve ardından "
                     "ters yöndeki son yapının kapanışla kırılması (CHoCH) aranır. Kurulum hazırsa puan 85 olur; "
                     "75'in altı işlem açmaz.")
```

`stages_with_rules` içinde `signal_rule` bloğunun iki dalındaki `sinyal ömrü {p['signal_ttl_min']} dk` ifadelerini `sinyal ömrü {_ttl_text(p)}` yap (iki yer).

Fonksiyonun `return` ifadesini:

```python
    return [{**s, "rule": rules[s["id"]],
             "plain": SWEEP_SETUP_PLAIN if (is_sweep and s["id"] == "setup") else s["plain"],
             "notes": [] if (is_sweep and is_struct_sl) else STAGE_NOTES.get(s["id"], [])}
            for s in STAGES]


def _ttl_text(p: Dict[str, Any]) -> str:
    """Varsayılan sinyal ömrü + ondan farklı sembol ömürleri: '60 dk (NAS100 15 dk, XAUUSD 15 dk, ...)'."""
    base = p["signal_ttl_min"]
    by = {k: v for k, v in sorted((p.get("signal_ttl_by_symbol") or {}).items()) if v != base}
    extra = ", ".join(f"{k} {v:g} dk" for k, v in by.items())
    return f"{base:g} dk" + (f" ({extra})" if extra else "")
```

**6c. Uygulama — `src/execution/autopilot_engine.py` `chain_params`:** `"signal_ttl_min": ...` satırının altına:

```python
            "signal_ttl_by_symbol": dict(self.signal_cfg.ttl_min_by_symbol),
```

**6d. Yeşil.** `$T tests/test_chain_scoring_audit.py tests/test_decision_chain.py tests/test_new_endpoints.py tests/test_ui_strategy_page.py` → 0 failed.

**6e. Commit:** `git add src/execution/decision_chain.py src/execution/autopilot_engine.py tests/test_chain_scoring_audit.py && git commit -m "fix(strategy-page): sweep kurulum açıklaması ve sembol bazlı sinyal ömrü"`

### Görev 7 — Değişiklik günlüğü, tam suite, vault

1. `src/execution/strategy_changelog.json` — dizinin **ilk** elemanı olarak ekle (`[` satırından sonra):

```json
  {
    "date": "2026-12-02",
    "kind": "zincir",
    "title": "Sweep+CHoCH puanı = kırılım toplamı; takılma nedenleri ve elle uygulama paritesi",
    "what": "Kurulum yok 0, bölge bekleniyor 40, R bandı dışı 60, giriş hazır 85 (40+20+25). Huni artık NO_ZONE / WAIT_ZONE / R_BAND kodlarını gösteriyor. Elle uygulanan sinyal aynı bölge kuralına (ZONE_USED) tabi. Zincir ayarı okunamazsa yeni işlem CONFIG_INVALID ile kilitlenir.",
    "why": "Denetim (02.12): radar puanı ile kırılım toplamı tutmuyordu (NO_ZONE 20≠0, R_BAND 40≠60); tüm elemeler eski 'puan 60 altı' etiketiyle görünüyordu; bozuk ayar sessizce eski stratejiye dönüyordu. Giriş kararı değişmedi: yalnız 85 puanlı aday işlem açar.",
    "evidence": "vault/04_Gelisme_ve_Hafiza/Karar_Zinciri_Puanlama_Denetimi_2026-12-02.md"
  },
```

2. Tam suite: `$T tests` → beklenen **`574 passed`** (Görev 0 sonrası 549 + 25). Farklıysa dur.
3. Vault (açık yollarla, dizin stage etme):
   - Yeni not `vault/04_Gelisme_ve_Hafiza/Karar_Zinciri_Puanlama_Denetimi_2026-12-02.md`: 6 bulgu (`file:line`), yeni puan tablosu (0/0/40/60/85), D1–D4 kararları, 4f'deki gerçek veri sayıları, "giriş kararı değişmedi" kanıtı (44.593 aday 0 fark).
   - `vault/02_Cekirdek_Moduller/Karar_Zinciri_ve_Strateji_Sayfasi.md`: puan tablosu + `CONFIG_INVALID` + `zone_key`.
   - `vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md`: `toplam_test:: 574_passed` + tablo satırı (`test_chain_scoring_audit.py`, `test_signal_api.py`, `backtest/test_journal_check.py`).
   - `vault/00_Index.md`: `[[Karar_Zinciri_Puanlama_Denetimi_2026-12-02]]`.
4. Commit: `git add src/execution/strategy_changelog.json vault/04_Gelisme_ve_Hafiza/Karar_Zinciri_Puanlama_Denetimi_2026-12-02.md vault/02_Cekirdek_Moduller/Karar_Zinciri_ve_Strateji_Sayfasi.md vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md vault/00_Index.md && git commit -m "docs(chain): puanlama denetimi değişiklik günlüğü ve vault"`

### Görev 8 — Canlıya alma (yalnız kullanıcı "canlıya al" derse)

1. `ps aux | grep [u]vicorn` → `src.api.main` PID'ini `kill <PID>` (asla `pkill -f`). `run_server.sh` yeniden başlatır.
2. HTTP 200 bekle: `for i in $(seq 1 30); do curl -s -o /dev/null -w "%{http_code}" localhost:8000/api/v1/operations/summary | grep -q 200 && break; sleep 2; done`
3. Puan = toplam:
   `curl -s localhost:8000/api/v1/screener/radar | python3 -c "import sys,json;c=json.load(sys.stdin)['candidates'];print([(x['ticker'],x['score'],sum(x['score_breakdown'].values())) for x in c])"` → her demette 2. ve 3. değer eşit; kurulum yoksa `0`.
4. Huni kodu: `curl -s localhost:8000/api/v1/strategy/pipeline | python3 -c "import sys,json;d=json.load(sys.stdin);print({s['symbol']:s['code'] for s in d['symbols']});st={s['id']:s for s in d['stages']};print(st['setup']['plain'][:40]);print(st['signal']['rule'])"` → kodlar `NO_ZONE`/`WAIT_ZONE`/`R_BAND` (tarama sonrası; `NO_DIRECTION` değil), açıklama "Fiyatın önceki bir dip…", kural "… 60 dk (NAS100 15 dk, USDJPY 90 dk, USTEC 15 dk, XAUUSD 15 dk)".
5. Kolon (salt okunur): `env -u PYTHONHOME .venv/bin/python -c "import sqlite3;c=sqlite3.connect('file:data/sinyalci.db?mode=ro',uri=True);print([r[1] for r in c.execute('PRAGMA table_info(signals)')][-1])"` → `zone_key`.
6. Ertesi gün: `env -u PYTHONHOME PYTHONPATH=. .venv/bin/python scripts/bt_journal_check.py --day <canlıya alma gününden sonraki UTC gün>` → `"ok": true, ... "mismatch": 0`. (Canlıya alma gününün dosyası eski/yeni puanları karışık içerir; o gün için yalnız `ts >= yeniden başlatma` kayıtlarında 0 fark beklenir.)
7. Doğrulama geçince otomatik `git push` (skill kuralı).

## 5. Riskler ve takaslar

- **Paylaşılan dosyalar:** `autopilot_engine.py`, `routes.py`, `db_manager.py` başka oturumun commit'lenmemiş işini içeriyor → Görev 0 olmadan başlama (D0).
- **Görsel değişim:** Radar/sidebar'da kurulumu olmayan semboller `20/100` yerine `0/100` gösterir; R bandı dışı `40` yerine `60`. Kokpit kartı rengi `≥40 mavi` olduğu için R_BAND mavi kalır. Bilinçli (D1).
- **Eski V5 raporları:** Canlıya alma öncesi günlerde (`state.exp_cfg` yok) V5 canlı KV ile çalışır ve yalnız `score` farkı raporlar (20→0, 40→60). Bu beklenen; 4f'deki sayılarla karşılaştır.
- **`CONFIG_INVALID` görünürlüğü:** Kilit yalnız iz/huni ve `blocked` listesinde görünür; ayrı UI uyarısı bu planda yok (YAGNI). Ayar kaydedilince (`PUT` zincir ayarı → `save_chain_experiment_config`) kalkar; yeniden başlatma gerekmez.
- **Elle uygulamada eski sinyaller:** Bu sürümden önce yazılmış ACTIVE sinyallerin `zone_key`'i `NULL` → kontrol atlanır (bugünkü davranış). TTL en fazla ~2 saat olduğu için geçici.
- **Günlük boyutu:** Her kayda ~0,5 KB `exp_cfg` eklenir (gzip içinde ihmal edilebilir).
- **Skill güncellemesi:** `sinyalci-mumcu-workflow` skill'indeki "`20` (`NO_ZONE`)… `40` (`WAIT_ZONE`/`R_BAND`)" eşlemesi uygulama sonrası "0 / 40 / 60 / 85" olarak düzeltilmeli.

## 6. Sonraki fazlar (bu planda YOK — ön kayıtlı Lab deneyi gerektirir)

1. **Kademeli kurulum kalitesi** (Bulgu 6): sweep derinliği, FVG boyu, displacement gibi ölçülerle 85'i kademelendirmek; aynı anda birden çok hazır aday varken sıralama. Ölçülmeden canlıya girmez.
2. **Geç giriş sınırı** (Bulgu 7): CHoCH kapanışından uzaklık için en fazla X ATR; Lab'de BASE Run 35'e karşı.
3. **Açık pozisyon için haber koruması** (işlem 116: 13:59'da 8,7 pip sıçrama, 1,28R zarar): ayrı analiz.
4. `ml_prob = score/100` alanının kaldırılması/yeniden adlandırılması (UI ve DB etkisi geniş).
