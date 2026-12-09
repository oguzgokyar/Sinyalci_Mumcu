# Sinyalci Mumcu — Kalıcı Çözüm İçin Derin Analiz ve Uygulama Planı (rev 3)

> **Revizyon Günlüğü:**
> - `rev 1 (2026-11-29 22:15 UTC)`: İlk derin analiz, modül envanteri, katmanlı ablasyon matrisi ve `K0–K5` karar tablosu.
> - `rev 2 (2026-11-29 22:30 UTC)`: `/plan` modunda sıfır bağlamlı uygulayıcı için **adım adım copy-paste kod blokları, TDD testleri, beklenen komut çıktıları** ve scratch doğrulaması eklendi (`plan code: 38 passed in scratch`).
> - `rev 3 (2026-11-29 22:45 UTC)`: OB bölge kalkanı (`ZONE_USED`) denetimi sonrası düzeltmeler eklendi: canlı `traded_zones` biçimi (`SYM|DIR|CREATED_AT|TOP|BOTTOM -> ts_iso`, DB'den doğrulandı) bozulmadan `E11` örtüşme ayrıştırması, `K3=A` için Faz 0 `require_ob` / `fallback_zone_key` koruması ve `P3` (`Sweep + CHoCH`) `zone_time/fvg_* -> ob_*` eşlemesi (aynı saat içinde cooldown sonrası tekrar girişi engellemek için). Canlı `master` (`8d12b28`) üzerinde kod değişikliği yapılmamıştır; `K0–K5` kararları ve `"başla"` onayı beklenir.
> **Geçersiz Kılınan / Ayrı Tutulan Taslaklar:**
> - `.hermes/plans/2026-11-28_234001-smc-v2-tek-zincir.md`: `smc-v2` dalında kodlanıp Lab Run 24'te ölçüldü (`102 işlem, −0,286R, WR %24,5`); G2 rastgele-taban kapısını geçemediği için canlı önerisi **geçersiz kılındı**.
> - `.hermes/plans/2026-11-29_211500-karar-mimarisi-11-adim-kiyas-plani.md`: Harici 11 adımlı şemayı kıyaslamaya yönelik ayrı taslak (reddedilmiş CISD/spread/korelasyon öğelerini test eder); bu plan ona dayanmaz.

---

**Goal:** Mevcut kârsız ve Order Block'suz tetiklenen `score_bars` + sabit-pip/sabit-lot zincirini, Faz 0 güvenlik kalkanlarıyla korunan `master` üzerinde istikrarlı hale getirip, izole `exp/permanent-edge` dalında ATR stop + risk bazlı `%1` lot + zaman/sıklık süzgeci + lookahead-safe `Sweep + CHoCH` dönüş mimarisini K8+G2 kanıt kapısından geçirerek tek karar zinciriyle (`INVARIANT 8`) değiştirmek.

**Architecture:** Faz 0 acil güvenlik düzeltmeleri (`isOpen` mum ayrımı, açık stop riskli devre kesici, `/knowledge` metin düzeltmesi) varsayılanı geriye uyumlu bayraklarla `master` üzerinde uygulanır. Faz 1–2 tamamen izole git worktree (`exp/permanent-edge` → `/opt/data/Sinyalci_Mumcu_perm`) içinde `ChainExperimentConfig`, `HistoricalMarket.bars_tf` ve saf `src/smc/sweep_reversal.py` modülü ile geliştirilir; tüm kollar `BASE` Run 18'e karşı `scripts/bt.py` ile ölçülür ve yalnızca K8+G2 kapısını geçen tek kazanan mimari kullanıcı onayıyla `master`'a alınır.

**Tech Stack:** Python 3.11 (`.venv`), FastAPI, Polars, NumPy, SQLite WAL, DuckDB, `pytest`.

---

## 1. Doğrulanmış Mevcut Durum, Ön Koşullar ve Doğrulama Özeti

- **Canlı Çalışan Kod (*koddan doğrulandı*):** `master @ 8d12b28` (`479` test toplanıyor), `:8000` `uvicorn src.api.main:app`, `watchlist_symbols=["XAUUSD"]`, `autopilot_enabled=true`, `market_calendar_guard.enabled=true` (`block_weekly_open=false`).
- **65 → 75 Güvensizlik Mekanizması (*koddan + canlı GET + günlükten doğrulandı*):**
  - `src/execution/screener_engine.py:78-213` (`score_bars`): `50 SMA` (+20) + `10 EMA ±%0,8` (+15; XAU'da `~$29 = 1,63 ATR`, EUR'da `~88 pip = 9 ATR`) + `RSI 35–60` (+15) + "son 50 mumda aktif FVG var mı" (+15; `XAUUSD` fiyatın `$33` uzağındaki FVG'den puan alıyor) = **65 taban puan**.
  - Son 3 H1 mumundan birinde (Biquote `"isOpen": true` oluşan mum dahil, `src/ingestion/live_feed.py:67-96`) yönsüz `displacement` (+10) geldiğinde **75 puan** ile OB olmadan işlem açılır.
  - `NO_OB` adaylarında `AutopilotEngine.zone_key()` (`src/execution/autopilot_engine.py:341-344`) `None` döner → `ZONE_USED` kalkanı baypas edilir (`27.11` günlüğünde `≥75` adayların **%70,9**'u `NO_OB`; son 5 işlem `#109–#113` tamamı `75 NO_OB`).
- **4 Yıllık Ampirik Kanıt (`BASE` Koşu 18, `n=8.346` / `trades_feat.jsonl`, `n=8.128`):**
  - Net **−0,0652R** `[−0,0956; −0,0336]`, Brüt −0,0230R, Rastgele net↔net **−0,032R** `[−0,060; −0,002]`.
  - `XAUUSD` sabit `$6` stop = medyan `0,70 ATR` (`p10=0,28 ATR`) → **spread maliyeti tek başına 0,0980R/işlem** (`-243,7R` toplam kaybın `~201R`'si spread).
  - `SL ≥ 2,0 ATR` Simpson paradoksu olmadan **5 sembolün tamamında pozitif ve rastgeleden iyi** (`EUR +0,156R`, `GBP +0,173R`, `JPY +0,096R`, `XAU +0,041R`, `NAS +0,003R`), ancak sabit pip altında düşük volatiliteyle örtüştüğü için `SL = k × ATR` Lab'da ölçülmelidir.
  - Yön isabeti `%48,2–%48,9`; `EUR` (`+0,0841R`) ve `GBP` (`+0,0181R`) ters yönde (`flip_net`) ve `H4 ters` her iki yarıda üstün. Buna karşılık `smc-v2` (trend devamı) Run 24 **−0,286R** verdi.
  - `Cuma gün içi + sembol/gün 3.+ işlem + 12–16 UTC` çıkarılınca 5 sembolde de net R iyileşir.
- **Ölü Ayarlar (*grep ile doğrulandı*):** `AppSettings.risk` (`src/common/settings_schema.py:78-91`), `SetupScorer`, `state_machine.py`, `cisd_trigger.py`, `smt_engine.py`, `risk_manager.py`, `routes.py:/knowledge` içindeki `CatBoost >= %68` ve `BE` metinleri canlı kararda kullanılmıyor.
- **Mevcut Test Dikkat Noktaları (*koddan doğrulandı*):**
  - `tests/test_decision_chain.py:169` (`test_max_positions_counts_trades_opened_in_same_cycle`) `sl = p * 0.9` ile `$17.500` açık stop riskli sahte işlemler açar → `CircuitBreakerConfig.include_open_stop_risk` **varsayılanı `False` olmalı** (canlıda KV ile açılır, legacy testleri bozmaz).
  - `ui/index.html:1953-1959` (`saveCircuitConfig`) yalnızca 4 alanı gönderir → yeni `CircuitBreakerConfig` alanı eklenince UI kaydetmesi bu alanı sıfırlamasın diye `saveCircuitConfig` mevcut `circuitCfg`'yi spread etmeli ve `routes.py:/operations/circuit-breaker` merge yapmalıdır.
- **Plan kodu scratch doğrulaması:** `plan code: 38 passed in scratch` (`/opt/data/cache/scratch/plan_verify/` altında `test_sweep_reversal.py`, `test_lot_and_atr_sl.py`, `test_market_tf.py`, `test_live_feed_closed.py`, `test_breaker_open_risk.py` — bu plandan `awk` ile çıkarılan kodlar gerçek `src.common` ve `calculate_trade_metrics` ile çalıştırılıp geçti).

---

## 2. Adım Adım Uygulama Planı (TDD + Copy-Paste Kod)

---

### FAZ 0 — Acil Güvenlik ve Gerçeğe Uyum (`master`, `K0`/`K3` Onayına Bağlı)

#### Görev 0.1 — Canlı KV Koruması (`K0=A` seçilirse)
**Objective:** Pazar açılışı (`23:00 UTC`) için otopilotu duraklatmak ve `block_weekly_open` kalkanını açmak (kod değişikliği yoktur).
```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/control/pause
curl -s -X PUT http://127.0.0.1:8000/api/v1/operations/market-calendar \
  -H 'Content-Type: application/json' -d '{"block_weekly_open": true}'
```
**Beklenen çıktı:** `{"status":"ok","is_paused":true,...}` ve `"block_weekly_open":true`.

---

#### Görev 0.2 — Biquote `isOpen` Oluşan Mum Ayrımı (`closed_only`)
**Objective:** Biquote `/ohlc` yanıtındaki `"isOpen": true` oluşan mumu `OHLCVBar.is_open` alanında işaretlemek ve istendiğinde (`closed_only=True`) süzmek.

**Files:**
- Modify: `src/common/types.py:35-44` (`OHLCVBar`)
- Modify: `src/ingestion/live_feed.py:67-96` (`fetch_biquote_bars`)
- Test: `tests/test_live_feed_closed.py` (oluştur)

**Step 1: Başarısız testi yaz (`tests/test_live_feed_closed.py`)**

<!-- code:test_live_feed_closed -->
```python
"""Biquote isOpen oluşan mum ayrımı (closed_only)."""
import io
import json
from datetime import datetime, timezone

import src.ingestion.live_feed as lf
from src.common.types import TimeFrame


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_fetch_biquote_bars_marks_and_drops_is_open(monkeypatch):
    payload = {
        "symbol": "XAUUSD",
        "interval": "1h",
        "bars": [
            {"openTime": "2026-11-27T19:00:00Z", "open": 3641.0, "high": 3655.0, "low": 3639.0, "close": 3654.0, "tickVolume": 100, "isOpen": True},
            {"openTime": "2026-11-27T18:00:00Z", "open": 3647.0, "high": 3656.0, "low": 3637.0, "close": 3641.0, "tickVolume": 200, "isOpen": False},
            {"openTime": "2026-11-27T17:00:00Z", "open": 3634.0, "high": 3649.0, "low": 3628.0, "close": 3648.0, "tickVolume": 300, "isOpen": False},
        ],
    }
    monkeypatch.setattr(lf.urllib.request, "urlopen", lambda req, timeout=6: _Resp(json.dumps(payload).encode()))
    all_bars = lf.fetch_biquote_bars("XAUUSD", TimeFrame.H1, limit=3, closed_only=False)
    assert len(all_bars) == 3
    assert [b.timestamp for b in all_bars] == sorted(b.timestamp for b in all_bars)
    assert all_bars[-1].is_open is True and all_bars[0].is_open is False

    closed = lf.fetch_biquote_bars("XAUUSD", TimeFrame.H1, limit=3, closed_only=True)
    assert len(closed) == 2
    assert all(not b.is_open for b in closed)
    assert closed[-1].timestamp == datetime(2026, 11, 27, 18, 0, tzinfo=timezone.utc)
```

**Step 2: Testi çalıştır (kırmızı)**
`PYTHONPATH=. .venv/bin/pytest tests/test_live_feed_closed.py -v` → **FAIL** (`TypeError: unexpected keyword argument 'closed_only'`).

**Step 3: Uygulama (`src/common/types.py:43` ve `src/ingestion/live_feed.py:67-96`)**
- `src/common/types.py:43` (`volume: float = 0.0` altına):
```python
    is_open: bool = False
```
- `src/ingestion/live_feed.py:67-96` (`fetch_biquote_bars`):
```python
def fetch_biquote_bars(symbol: str, timeframe: TimeFrame, limit: int = 50, closed_only: bool = False) -> List[OHLCVBar]:
    tf_str = TF_MAP.get(timeframe, "1h")
    api_symbol = SYMBOL_ALIAS_MAP.get(symbol.upper(), symbol.upper())
    url = f"https://biquote.io/api/{api_symbol}/ohlc?interval={tf_str}&limit={limit}"
    req = urllib.request.Request(url, headers={"User-Agent": "SinyalciMumcu/1.0"})

    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode())
        raw_bars = list(reversed(data.get("bars", [])))
        parsed_bars: List[OHLCVBar] = []
        for b in raw_bars:
            is_open = bool(b.get("isOpen", False))
            if closed_only and is_open:
                continue
            dt = datetime.fromisoformat(b["openTime"].replace("Z", "+00:00"))
            parsed_bars.append(OHLCVBar(
                symbol=symbol,
                timeframe=timeframe,
                timestamp=dt,
                open=float(b["open"]),
                high=float(b["high"]),
                low=float(b["low"]),
                close=float(b["close"]),
                volume=float(b.get("tickVolume") or b.get("volume") or 100.0),
                is_open=is_open,
            ))
        return parsed_bars
    except Exception as e:
        print(f"Error fetching {symbol} {timeframe}: {e}")
        return []
```

**Step 4: Doğrula ve Commit**
`PYTHONPATH=. .venv/bin/pytest tests/test_live_feed_closed.py tests/core/test_score_bars.py -v` → **5 passed**
```bash
git add src/common/types.py src/ingestion/live_feed.py tests/test_live_feed_closed.py
git commit -m "fix(feed): mark isOpen candles and add closed_only filter"
```

---

#### Görev 0.3 — Açık İşlem Stop Riski Dahil Devre Kesici (`E12`) + UI Kaydetme Koruması
**Objective:** Açık pozisyonların SL'e gitmesi halinde oluşacak en kötü günlük kaybı (`effective_daily_net`) devre kesici kontrolüne eklemek (`CircuitBreakerConfig.include_open_stop_risk`, varsayılan `False` — legacy testler korunur; canlıda ve `E12` B kolunda `True`).

**Files:**
- Modify: `src/common/settings_schema.py:136-142` (`CircuitBreakerConfig`)
- Modify: `src/execution/autopilot_engine.py:181-214, 594-656` (`AutopilotState`, `get_operations_summary`)
- Modify: `src/api/routes.py:209-214` (`update_circuit_breaker`)
- Modify: `ui/index.html:1953-1959` (`saveCircuitConfig`)
- Test: `tests/test_breaker_open_risk.py` (oluştur)

**Step 1: Başarısız testi yaz (`tests/test_breaker_open_risk.py`)**

<!-- code:test_breaker_open_risk -->
```python
"""E12 — Devre kesici açık pozisyonların SL riskini hesaba katar."""
import asyncio
from datetime import datetime, timezone

from helpers_ap import FakeScreener, cand, open_trade
from src.common.clock import SimClock
from src.common.settings_schema import CircuitBreakerConfig
from src.execution.autopilot_engine import AutopilotEngine
from src.storage.db_manager import DatabaseManager

UTC = timezone.utc
NOW = datetime(2026, 11, 25, 10, 5, tzinfo=UTC)
PX = {"GBPUSD": 1.3100, "EURUSD": 1.1000, "XAUUSD": 3500.0}


def _make(tmp_path, include_open=True):
    clock = SimClock(NOW)
    db = DatabaseManager(sqlite_path=str(tmp_path / "s.db"), duckdb_path=str(tmp_path / "a.duckdb"), clock=clock)
    db.set_kv("circuit_breaker_config", CircuitBreakerConfig(include_open_stop_risk=include_open).model_dump_json())
    eng = AutopilotEngine(db=db, screener=FakeScreener(), clock=clock,
                          price_source=lambda s: PX.get(s.upper()), rollover_fn=lambda dt: False)
    eng.news_service.blocks_new_trade = lambda *a, **k: None
    return eng, db


def test_open_stop_risk_locks_new_trades_without_double_counting_floating(tmp_path):
    eng, db = _make(tmp_path, include_open=True)
    open_trade(db, symbol="GBPUSD", direction="BUY", entry=1.3100, sl=1.3050, tp=1.3200, lot=1.0)
    open_trade(db, symbol="EURUSD", direction="BUY", entry=1.1000, sl=1.0950, tp=1.1100, lot=1.0)
    open_trade(db, symbol="XAUUSD", direction="BUY", entry=3500.0, sl=3490.0, tp=3520.0, lot=0.5)
    PX["GBPUSD"] = 1.3120  # +$200 yüzen kâr
    s = eng.get_operations_summary()
    assert s.daily_net_pnl == 200.0
    assert s.open_stop_risk_usd == 1500.0
    assert s.daily_circuit_breaker_active is True

    eng_old, db_old = _make(tmp_path / "old", include_open=False)
    open_trade(db_old, symbol="GBPUSD", direction="BUY", entry=1.3100, sl=1.3050, tp=1.3200, lot=1.0)
    open_trade(db_old, symbol="EURUSD", direction="BUY", entry=1.1000, sl=1.0950, tp=1.1100, lot=1.0)
    open_trade(db_old, symbol="XAUUSD", direction="BUY", entry=3500.0, sl=3490.0, tp=3520.0, lot=0.5)
    assert eng_old.get_operations_summary().daily_circuit_breaker_active is False


def test_open_risk_lock_still_manages_open_positions(tmp_path):
    eng, db = _make(tmp_path, include_open=True)
    open_trade(db, symbol="GBPUSD", direction="BUY", entry=1.3100, sl=1.3050, tp=1.3200, lot=1.0)
    open_trade(db, symbol="EURUSD", direction="BUY", entry=1.1000, sl=1.0950, tp=1.1100, lot=1.0)
    open_trade(db, symbol="XAUUSD", direction="BUY", entry=3500.0, sl=3490.0, tp=3520.0, lot=0.5)
    PX["GBPUSD"] = 1.3205  # TP1 üstünde
    eng.screener.next_candidates = [cand("GBPUSD", price=1.3205, atr14=0.0020, bar_time=NOW.replace(minute=0).isoformat())]
    res = asyncio.run(eng.run_cycle())
    assert res["trades_closed"] == 1
```

**Step 2: Testi çalıştır** → **FAIL** (`ValidationError: Extra inputs are not permitted` / `include_open_stop_risk`).

**Step 3: Uygulama (`settings_schema.py`, `autopilot_engine.py`, `routes.py`, `ui/index.html`)**
- `src/common/settings_schema.py:141`:
```python
    include_open_stop_risk: bool = Field(default=False, description="Açık işlemlerin SL riskini günlük limite dahil et (E12)")
```
- `src/execution/autopilot_engine.py:212` (`AutopilotState` sonu):
```python
    open_stop_risk_usd: float = 0.0
```
- `src/execution/autopilot_engine.py:613-655` (`get_operations_summary` içindeki devre kesici hesaplaması):
```python
        open_worst_pnl = 0.0
        open_stop_risk_usd = 0.0
        for t in open_trades:
            sl_pnl, _, sl_risk, _, _, _ = calculate_trade_metrics(
                t["symbol"], t["direction"], t["entry_price"], t["stop_loss"], t["stop_loss"], t["take_profit"], t["lot_size"]
            )
            open_stop_risk_usd += sl_risk
            cur_p = next((p.pnl for p in live_positions if p.id == t["id"]), sl_pnl)
            open_worst_pnl += min(cur_p, sl_pnl)

        now_dt = self.clock.now()
        daily = self._daily_totals(now_dt)
        daily_net = daily["loss"] + daily["profit"] + unrealized_pnl
        effective_daily_net = (daily["loss"] + daily["profit"] + open_worst_pnl) if self.circuit_cfg.include_open_stop_risk else daily_net
        daily_loss_limit = -(self.initial_balance * (self.daily_drawdown_limit_pct / 100.0))
        limit_exceeded = effective_daily_net <= daily_loss_limit
```
  ve `AutopilotState(...)` dönüşüne `open_stop_risk_usd=round(open_stop_risk_usd, 2)` ekle.
- `src/api/routes.py:209-214` (`update_circuit_breaker`):
```python
@router.put("/operations/circuit-breaker")
def update_circuit_breaker(body: Dict[str, Any] = Body(...)):
    """Gönderilen alanları mevcut devre kesici ayarıyla birleştirir, kaydeder ve canlı motora uygular."""
    from fastapi import HTTPException
    from pydantic import ValidationError
    try:
        cfg = CircuitBreakerConfig.model_validate({**autopilot_engine.circuit_cfg.model_dump(), **body})
    except ValidationError as e:
        raise HTTPException(422, e.errors(include_url=False, include_context=False))
    saved = autopilot_engine.save_circuit_breaker_config(cfg)
    return {"status": "ok", "message": "Devre kesici ayarları kaydedildi ve canlı motora uygulandı.",
            "config": saved.model_dump()}
```
- `ui/index.html:1953-1959` (`saveCircuitConfig`):
```javascript
      const body = {
        ...(circuitCfg || {}),
        enabled: document.getElementById('circuit-enabled').checked,
        generate_signals_when_locked: document.getElementById('circuit-gen-signals').checked,
        day_boundary: document.getElementById('circuit-day-boundary').value,
        override_day: circuitCfg ? circuitCfg.override_day : null
      };
```

**Step 4: Doğrula ve Commit**
`PYTHONPATH=. .venv/bin/pytest tests/test_breaker_open_risk.py tests/test_decision_chain.py tests/test_breaker_recheck.py tests/test_daily_pnl.py -v` → **PASSED**
```bash
git add src/common/settings_schema.py src/execution/autopilot_engine.py src/api/routes.py ui/index.html tests/test_breaker_open_risk.py
git commit -m "feat(risk): add include_open_stop_risk circuit breaker flag (E12)"
```

---

#### Görev 0.4 — `/knowledge` Hayali Metin Temizliği (`src/api/routes.py:550-585`)
**Objective:** `/api/v1/knowledge` yanıtındaki gerçekte çalışmayan "CatBoost >= %68", "TP1 %50 BE" ve "%1 Sabit Risk" metinlerini `decision_chain` gerçeğiyle uyumlu hale getirmek.

**Files:**
- Modify: `src/api/routes.py:550-581`
- Modify: `tests/test_api.py` (sonuna test ekle)

**Step 1: Test ekle (`tests/test_api.py`)**
```python
def test_knowledge_reflects_live_chain(client):
    d = client.get("/api/v1/knowledge").json()
    text = str(d)
    assert "CatBoost" not in text
    assert "TP1'de tam kapanış" in text
```

**Step 2: Çalıştır** → **FAIL** (`AssertionError: 'CatBoost' not in text`).

**Step 3: `src/api/routes.py:550-581` bölümünü güncelle:**
```python
            {
                "id": "ai_quant",
                "category": "Karar Zinciri ve Rejim Bilgisi",
                "items": [
                    {
                        "term": "Hidden Markov Model (HMM)",
                        "definition": "Piyasanın gözlemlenemeyen 3 rejimini (Trend, Yatay, Şok) kokpitte bilgi amaçlı sınıflandırır.",
                        "rule": "Salt bilgi kartıdır; tek karar zincirindeki emir açılış/kapanış kararlarına katılmaz."
                    },
                    {
                        "term": "Tek Karar Zinciri (INVARIANT 8)",
                        "definition": "Otopilot, elle uygulama ve Backtest Lab aynı karar fonksiyonunu ve aynı kalkan/risk kilitlerini kullanır.",
                        "rule": "Ayrıntılı canlı kurallar ve günlük huni Strateji sekmesinde doğrudan kod sabitlerinden gösterilir."
                    }
                ]
            },
            {
                "id": "risk_discipline",
                "category": "Sermaye Yönetimi & Çıkış Kuralı",
                "items": [
                    {
                        "term": "Günlük Zarar Devre Kesicisi",
                        "definition": "Günlük realize + yüzen kayıp sınırı (%3) aşıldığında yalnızca yeni işlem açılışı kilitlenir.",
                        "rule": "Açık işlemlerin SL/TP yönetimi ve piyasa taraması her 2 saniyede çalışmayı sürdürür."
                    },
                    {
                        "term": "1:2.0R TP1'de Tam Kapanış",
                        "definition": "Hedef risk mesafesinin 2 katıdır (2.0R). Fiyat TP1'e ulaştığında pozisyon %100 kapanır.",
                        "rule": "SL/TP kontrolü 2 saniyede bir canlı mid fiyatla değerlendirilir; aynı mumda SL önceliklidir."
                    }
                ]
            },
```

**Step 4: Doğrula ve Commit**
`PYTHONPATH=. .venv/bin/pytest tests/test_api.py -v` → **5 passed**
```bash
git add src/api/routes.py tests/test_api.py
git commit -m "fix(api): align /knowledge text with live decision chain"
```

---

### FAZ 1 — İzole Worktree ve Lab Ölçüm Portları (`exp/permanent-edge`)

#### Görev 1.1 — Worktree Oluşturma ve Baz Doğrulama
```bash
cd /opt/data/Sinyalci_Mumcu
git worktree add -b exp/permanent-edge /opt/data/Sinyalci_Mumcu_perm master
cd /opt/data/Sinyalci_Mumcu_perm
ln -s /opt/data/Sinyalci_Mumcu/.venv .venv
ln -s /opt/data/Sinyalci_Mumcu/data data
PYTHONPATH=. .venv/bin/pytest -q tests | tail -n 3
```
**Beklenen çıktı:** Tüm mevcut testler yeşil (`483+ passed`).

---

#### Görev 1.2 — `HistoricalMarket.bars_tf` (Sıfır-Lookahead M15 / H1 / H4 / D1)
**Objective:** M1 verisinden lookahead olmadan (`ts + tf_min <= as_of`) istenen zaman diliminde mum üretmek.

**Files:**
- Modify: `src/backtest/market.py:1-126`
- Create: `tests/backtest/test_market_tf.py`

**Step 1: Başarısız testi yaz (`tests/backtest/test_market_tf.py`)**

<!-- code:test_market_tf -->
```python
"""Çoklu zaman dilimi kapalı mum sentezi ve önek (lookahead-free) testi."""
from datetime import datetime, timedelta, timezone

import numpy as np
import polars as pl
import pytest

from src.backtest.market import HistoricalMarket
from src.backtest.market_data.resample import resample

UTC = timezone.utc


def _walk(n=60 * 24 * 6, start=datetime(2026, 3, 2, 0, 0, tzinfo=UTC)):
    rng = np.random.default_rng(11)
    c = 1.10 + np.cumsum(rng.normal(0, 0.0002, n))
    o = np.concatenate([[1.10], c[:-1]])
    h = np.maximum(o, c) + 0.0001
    l = np.minimum(o, c) - 0.0001
    ts = [start + timedelta(minutes=i) for i in range(n)]
    return pl.DataFrame({"ts": ts, "open": o, "high": h, "low": l, "close": c, "volume": np.ones(n)}).with_columns(
        pl.col("ts").dt.cast_time_unit("ms")
    )


def test_bars_tf_strictly_closed_and_matches_resample():
    df = _walk()
    m = HistoricalMarket({"EURUSD": df})
    as_of = datetime(2026, 3, 4, 15, 59, tzinfo=UTC)  # H4 12:00 mumu 16:00'da kapanır -> henüz kapalı değil
    h4 = m.bars_tf("EURUSD", as_of, tf_minutes=240, limit=50, include_forming=False)
    assert h4[-1].timestamp == datetime(2026, 3, 4, 8, 0, tzinfo=UTC)

    h4_next = m.bars_tf("EURUSD", as_of + timedelta(minutes=1), tf_minutes=240, limit=50, include_forming=False)
    assert h4_next[-1].timestamp == datetime(2026, 3, 4, 12, 0, tzinfo=UTC)

    ref = resample(df.filter(pl.col("ts") < as_of + timedelta(minutes=1)), 240).filter(
        pl.col("close_ts") <= as_of + timedelta(minutes=1)
    )
    last_ref = ref.row(-1, named=True)
    assert h4_next[-1].open == pytest.approx(last_ref["open"])
    assert h4_next[-1].high == pytest.approx(last_ref["high"])
    assert h4_next[-1].low == pytest.approx(last_ref["low"])
    assert h4_next[-1].close == pytest.approx(last_ref["close"])


@pytest.mark.parametrize("tf", [15, 60, 240])
def test_bars_tf_prefix_no_lookahead(tf):
    full = _walk()
    t = datetime(2026, 3, 5, 13, 17, tzinfo=UTC)
    mf = HistoricalMarket({"EURUSD": full})
    mc = HistoricalMarket({"EURUSD": full.filter(pl.col("ts") < t)})
    assert [b.model_dump() for b in mf.bars_tf("EURUSD", t, tf)] == [b.model_dump() for b in mc.bars_tf("EURUSD", t, tf)]
```

**Step 2: Testi çalıştır** → **FAIL** (`AttributeError: 'HistoricalMarket' object has no attribute 'bars_tf'`).

**Step 3: Minimum uygulama (`src/backtest/market.py`)**

<!-- code:market_bars_tf -->
```python
TF_ENUM_BY_MIN = {
    1: TimeFrame.M1,
    5: TimeFrame.M5,
    15: TimeFrame.M15,
    60: TimeFrame.H1,
    240: TimeFrame.H4,
    1440: TimeFrame.D1,
}


def _build_tf_arrays(series, tf_minutes: int):
    tf_ms = tf_minutes * MIN_MS
    buckets = (series.ts // tf_ms) * tf_ms
    uniq, first = np.unique(buckets, return_index=True)
    last = np.append(first[1:], len(series.ts)) - 1
    return (
        uniq,
        series.o[first],
        np.maximum.reduceat(series.h, first) if len(first) else np.array([]),
        np.minimum.reduceat(series.l, first) if len(first) else np.array([]),
        series.c[last],
        np.add.reduceat(series.v, first) if len(first) else np.array([]),
    )


def bars_tf_from_market(market, symbol: str, as_of: datetime, tf_minutes: int = 60,
                       limit: int = 100, include_forming: bool = False) -> List[OHLCVBar]:
    if tf_minutes == 60:
        return market.bars(symbol, as_of, limit=limit, include_forming=include_forming)
    sym = symbol.upper()
    if sym not in market.s:
        return []
    S = market.s[sym]
    cache = getattr(S, "_tf_cache", None)
    if cache is None:
        cache = {}
        S._tf_cache = cache
    if tf_minutes not in cache:
        cache[tf_minutes] = _build_tf_arrays(S, tf_minutes)
    open_ts, Ao, Ah, Al, Ac, Av = cache[tf_minutes]
    tf_ms = tf_minutes * MIN_MS
    a = _ms(as_of)
    n_closed = int(np.searchsorted(open_ts, a - tf_ms, side="right"))
    tf_enum = TF_ENUM_BY_MIN.get(tf_minutes, TimeFrame.H1)
    start = max(0, n_closed - limit)
    out = [
        OHLCVBar.model_construct(
            symbol=sym, timeframe=tf_enum, timestamp=_dt(int(open_ts[i])),
            open=float(Ao[i]), high=float(Ah[i]), low=float(Al[i]), close=float(Ac[i]), volume=float(Av[i]),
        )
        for i in range(start, n_closed)
    ]
    if include_forming:
        cur_bucket = (a // tf_ms) * tf_ms
        k = market._closed_minutes_end(sym, a)
        j0 = int(np.searchsorted(S.ts, cur_bucket, side="left"))
        if k > j0:
            out.append(OHLCVBar.model_construct(
                symbol=sym, timeframe=tf_enum, timestamp=_dt(cur_bucket),
                open=float(S.o[j0]), high=float(S.h[j0:k].max()), low=float(S.l[j0:k].min()),
                close=float(S.c[k - 1]), volume=float(S.v[j0:k].sum()),
            ))
    return out[-limit:]
```
`HistoricalMarket` sınıfına metot ekle (`src/backtest/market.py:111`):
```python
    def bars_tf(self, symbol: str, as_of: datetime, tf_minutes: int = 60,
                limit: int = 100, include_forming: bool = False) -> List[OHLCVBar]:
        return bars_tf_from_market(self, symbol, as_of, tf_minutes=tf_minutes, limit=limit, include_forming=include_forming)
```

**Step 4: Doğrula ve Commit**
`PYTHONPATH=. .venv/bin/pytest tests/backtest/test_market_tf.py tests/backtest/test_market.py -v` → **12 passed**
```bash
git add src/backtest/market.py tests/backtest/test_market_tf.py
git commit -m "feat(backtest): add lookahead-safe HistoricalMarket.bars_tf"
```

---

#### Görev 1.3 — `ChainExperimentConfig`, Risk Bazlı `%1` Lot, ATR SL ve Örtüşme Yardımcıları
**Objective:** Varsayılanı bugünkü `master` davranışı olan `ChainExperimentConfig` şemasını, `risk_based_lot()`, `atr_sl_distance()` ve `zones_overlap()` fonksiyonlarını eklemek.

**Files:**
- Modify: `src/common/settings_schema.py` (`ChainExperimentConfig` ekle)
- Modify: `src/execution/decision_chain.py` (`REASONS`, `risk_based_lot`, `atr_sl_distance`, `zones_overlap`)
- Test: `tests/test_lot_and_atr_sl.py` (oluştur)

**Step 1: Başarısız testi yaz (`tests/test_lot_and_atr_sl.py`)**

<!-- code:test_lot_and_atr_sl -->
```python
"""Risk bazlı lot (calculate_trade_metrics tek kaynağı), ATR SL ve bölge örtüşme yardımcıları."""
from src.common.settings_schema import ChainExperimentConfig
from src.execution import decision_chain as chain


def test_experiment_config_defaults_preserve_live():
    cfg = ChainExperimentConfig()
    assert cfg.strategy_core == "legacy"
    assert cfg.sl_mode == "fixed" and cfg.lot_mode == "fixed"
    assert cfg.require_ob is False and cfg.directional_disp is False and cfg.fvg_in_zone is False
    assert cfg.ema_atr_max is None and cfg.zone_overlap_ratio == 0.0
    assert cfg.block_friday_intraday is False and cfg.block_hours_utc == [] and cfg.max_trades_per_symbol_day is None


def test_risk_based_lot_matches_calculate_trade_metrics():
    assert chain.risk_based_lot("GBPUSD", "BUY", 1.3100, 1.3050, 50000.0, 1.0) == 1.00
    assert chain.risk_based_lot("XAUUSD", "BUY", 3600.0, 3588.0, 50000.0, 1.0) == 0.41
    assert chain.risk_based_lot("NAS100", "BUY", 26000.0, 25940.0, 50000.0, 1.0) == 8.33
    assert chain.risk_based_lot("USDJPY", "SELL", 150.0, 150.75, 50000.0, 1.0) == 1.00
    assert chain.risk_based_lot("GBPUSD", "BUY", 1.3100, 1.3100, 50000.0, 1.0) == 0.01


def test_atr_sl_distance_with_floor():
    assert chain.atr_sl_distance("XAUUSD", atr14=15.0, mult=2.0) == 30.0
    assert chain.atr_sl_distance("XAUUSD", atr14=0.0, mult=2.0) == 6.0


def test_zones_overlap_ratio():
    assert chain.zones_overlap((1.3000, 1.3010), (1.3003, 1.3012)) >= 0.50
    assert chain.zones_overlap((1.3000, 1.3010), (1.3020, 1.3030)) == 0.0
```

**Step 2: Testi çalıştır** → **FAIL** (`ImportError: ChainExperimentConfig`).

**Step 3: Uygulama (`src/common/settings_schema.py` ve `src/execution/decision_chain.py`)**
- `src/common/settings_schema.py` sonuna ekle:

<!-- code:chain_exp_schema -->
```python
class ChainExperimentConfig(BaseModel):
    """Lab deney bayrakları (varsayılanı bugünkü canlı master davranışıdır)."""
    strategy_core: Literal["legacy", "sweep_reversal"] = "legacy"
    closed_only: bool = False
    require_ob: bool = False
    directional_disp: bool = False
    fvg_in_zone: bool = False
    fvg_pad_atr: float = 0.25
    ema_atr_max: Optional[float] = None
    sl_mode: Literal["fixed", "atr", "structural"] = "fixed"
    sl_atr_mult: float = 2.0
    r_min_atr: float = 0.5
    r_max_atr: float = 3.0
    lot_mode: Literal["fixed", "risk_pct"] = "fixed"
    zone_overlap_ratio: float = 0.0
    fallback_zone_key: bool = False
    block_friday_intraday: bool = False
    block_hours_utc: List[int] = Field(default_factory=list)
    max_trades_per_symbol_day: Optional[int] = None
    entry_mode: Literal["confirm", "retest"] = "confirm"
```
- `src/execution/decision_chain.py`: `REASONS` içine yeni kodları ekle:
```python
    "NO_OB": ("setup", "Order Block teması yok"),
    "NO_ZONE": ("setup", "Geçerli kurulum bölgesi yok"),
    "WAIT_ZONE": ("setup", "Fiyat giriş bölgesini bekliyor"),
    "R_BAND": ("setup", "Stop mesafesi izin verilen ATR bandı dışında"),
    "FRIDAY_BLOCK": ("shields", "Cuma gün içi filtresi"),
    "SESSION_HOUR": ("shields", "Seans saat filtresi"),
    "DAILY_SYM_CAP": ("shields", "Sembol günlük işlem sınırı"),
```
  ve `lot_size` fonksiyonunun altına ekle:

<!-- code:decision_chain_helpers -->
```python
def atr_sl_distance(symbol: str, atr14: float, mult: float = 2.0) -> float:
    if atr14 and atr14 > 0 and mult > 0:
        return round(float(atr14) * float(mult), 5)
    return fixed_sl_distance(symbol)


def risk_based_lot(symbol: str, direction: str, entry: float, sl: float, equity: float, risk_pct: float) -> float:
    import math
    from src.execution.autopilot_engine import calculate_trade_metrics
    if equity <= 0 or risk_pct <= 0 or abs(entry - sl) <= 0:
        return 0.01
    risk_budget = float(equity) * (float(risk_pct) / 100.0)
    _, _, risk_1_lot, _, _, _ = calculate_trade_metrics(symbol, direction, entry, entry, sl, entry, 1.0)
    if risk_1_lot <= 0:
        return 0.01
    return max(0.01, math.floor((risk_budget / risk_1_lot) * 100.0 + 1e-9) / 100.0)


def zones_overlap(a: Tuple[float, float], b: Tuple[float, float]) -> float:
    """İki [bottom, top] fiyat aralığının kesişim / min(uzunluk) oranı (0..1)."""
    lo_a, hi_a = min(a), max(a)
    lo_b, hi_b = min(b), max(b)
    inter = max(0.0, min(hi_a, hi_b) - max(lo_a, lo_b))
    if inter <= 0:
        return 0.0
    min_len = min(hi_a - lo_a, hi_b - lo_b)
    return 1.0 if min_len <= 0 else round(inter / min_len, 4)
```

**Step 4: Doğrula ve Commit**
`PYTHONPATH=. .venv/bin/pytest tests/test_lot_and_atr_sl.py tests/test_decision_chain.py -v` → **PASSED**
```bash
git add src/common/settings_schema.py src/execution/decision_chain.py tests/test_lot_and_atr_sl.py
git commit -m "feat(chain): add ChainExperimentConfig, risk_based_lot, atr_sl_distance, zones_overlap"
```

---

#### Görev 1.4 — Temiz Skor Bayrakları (`E02–E05`), Örtüşmeli Bölge (`E11`), Zaman/Sıklık Kalkanları (`P2`) ve `Runner` Kablosu
**Objective:** `score_bars(..., exp_cfg=None)` içine opsiyonel temizlik bayraklarını (`require_ob`, `directional_disp`, `fvg_in_zone`, `ema_atr_max`), `AutopilotEngine` içine `chain_experiment_config` KV yükleme + `zone_overlap_ratio` + `block_friday_intraday` / `block_hours_utc` / `max_trades_per_symbol_day` + `atr_sl_distance` + `risk_based_lot` kablolamak; `BacktestRunner`'a `LIVE_KV_KEYS += ("chain_experiment_config",)` eklemek.

**Files:**
- Modify: `src/execution/screener_engine.py:78-213`
- Modify: `src/execution/autopilot_engine.py:296-357, 709-742, 871-940`
- Modify: `src/backtest/runner.py:31, 86-98`
- Modify: `src/backtest/catalog.py:17-46`
- Create: `tests/test_chain_ab_flags.py`

**Step 1: Başarısız testi yaz (`tests/test_chain_ab_flags.py`)**

<!-- code:test_chain_ab_flags -->
```python
"""E02-E07, E11 ve P2 (zaman/sıklık) deney bayrakları; varsayılanlar eski davranışı korur."""
import asyncio
from datetime import datetime, timedelta, timezone

from helpers_ap import FakeScreener, cand
from src.common.clock import SimClock
from src.common.settings_schema import ChainExperimentConfig
from src.common.types import OHLCVBar, TimeFrame
from src.execution.autopilot_engine import AutopilotEngine
from src.execution.screener_engine import score_bars
from src.storage.db_manager import DatabaseManager

UTC = timezone.utc
T_WED = datetime(2026, 11, 25, 10, 5, tzinfo=UTC)  # Çarşamba 10:05 UTC
T_FRI = datetime(2026, 11, 27, 10, 5, tzinfo=UTC)  # Cuma 10:05 UTC
T_NYO = datetime(2026, 11, 25, 13, 5, tzinfo=UTC)  # Çarşamba 13:05 UTC (12-16)


def _eng(tmp_path, now, cfg: ChainExperimentConfig):
    clock = SimClock(now)
    db = DatabaseManager(sqlite_path=str(tmp_path / "s.db"), duckdb_path=str(tmp_path / "a.duckdb"), clock=clock)
    db.set_kv("chain_experiment_config", cfg.model_dump_json())
    px = {"XAUUSD": 3600.0, "GBPUSD": 1.3100}
    eng = AutopilotEngine(db=db, screener=FakeScreener(), clock=clock,
                          price_source=lambda s: px.get(s.upper()), rollover_fn=lambda dt: False)
    eng.news_service.blocks_new_trade = lambda *a, **k: None
    return eng, db


def _bars_with_bear_disp():
    # 40 normal yükselen mum + son mumda büyük AYI displacement (fiyat hâlâ SMA50 üstünde)
    bars = []
    p = 3500.0
    for i in range(45):
        o, c = p, p + 2.0
        bars.append(OHLCVBar(symbol="XAUUSD", timeframe=TimeFrame.H1, timestamp=T_WED - timedelta(hours=50 - i),
                             open=o, high=c + 0.5, low=o - 0.5, close=c, volume=100.0))
        p = c
    # Küçük geri çekilme + ters yönlü dev kırmızı mum (gövde = 15, atr ~ 3 -> is_displacement=True)
    bars.append(OHLCVBar(symbol="XAUUSD", timeframe=TimeFrame.H1, timestamp=T_WED - timedelta(hours=1),
                         open=3590.0, high=3590.5, low=3574.5, close=3575.0, volume=100.0))
    return bars


def test_directional_disp_and_require_ob_flags():
    bars = _bars_with_bear_disp()
    c_legacy = score_bars("XAUUSD", bars, now=T_WED, exp_cfg=None)
    c_clean = score_bars("XAUUSD", bars, now=T_WED, exp_cfg=ChainExperimentConfig(require_ob=True, directional_disp=True))
    assert "Displacement" in c_legacy.reason
    assert "Displacement" not in c_clean.reason
    assert c_clean.score < 75  # OB yoksa 75'e ulaşamaz


def test_zone_overlap_blocks_shifted_ob(tmp_path):
    cfg = ChainExperimentConfig(zone_overlap_ratio=0.5)
    eng, _ = _eng(tmp_path, T_WED, cfg)
    c1 = cand("GBPUSD", price=1.3100, atr14=0.0020, bar_time=T_WED.replace(minute=0).isoformat(),
              ob_bottom=1.3080, ob_top=1.3100, ob_created_at="2026-11-25T08:00:00+00:00")
    eng.screener.next_candidates = [c1]
    assert asyncio.run(eng.run_cycle())["trades_opened"] == 1
    eng.db.close_trade(eng.db.get_open_trades()[0]["id"], exit_price=1.3080, pnl=-200.0, exit_reason="SL_HIT")
    eng.clear_symbol_cooldown()

    # Aynı bölgenin %75 örtüşen yeni OB anahtarı (created_at farklı, sınırlar kaymış) -> engellenmeli!
    c2 = cand("GBPUSD", price=1.3100, atr14=0.0020, bar_time=T_WED.replace(minute=0).isoformat(),
              ob_bottom=1.3085, ob_top=1.3105, ob_created_at="2026-11-25T09:00:00+00:00")
    eng.screener.next_candidates = [c2]
    res = asyncio.run(eng.run_cycle())
    assert res["trades_opened"] == 0 and res["blocked"][0]["reason"] == "ZONE_USED"


def test_friday_hour_and_daily_symbol_cap(tmp_path):
    # 1. Cuma günü
    eng_f, _ = _eng(tmp_path / "f", T_FRI, ChainExperimentConfig(block_friday_intraday=True))
    eng_f.screener.next_candidates = [cand("GBPUSD", price=1.3100, atr14=0.0020, bar_time=T_FRI.replace(minute=0).isoformat())]
    res_f = asyncio.run(eng_f.run_cycle())
    assert res_f["trades_opened"] == 0 and res_f["blocked"][0]["reason"] == "FRIDAY_BLOCK"

    # 2. 12-16 UTC saati
    eng_h, _ = _eng(tmp_path / "h", T_NYO, ChainExperimentConfig(block_hours_utc=[12, 13, 14, 15]))
    eng_h.screener.next_candidates = [cand("GBPUSD", price=1.3100, atr14=0.0020, bar_time=T_NYO.replace(minute=0).isoformat())]
    res_h = asyncio.run(eng_h.run_cycle())
    assert res_h["trades_opened"] == 0 and res_h["blocked"][0]["reason"] == "SESSION_HOUR"

    # 3. Sembol günlük max 2 işlem
    eng_c, _ = _eng(tmp_path / "c", T_WED, ChainExperimentConfig(max_trades_per_symbol_day=2))
    for i in range(3):
        c_i = cand("GBPUSD", price=1.3100, atr14=0.0020, bar_time=T_WED.replace(minute=0).isoformat(),
                   ob_bottom=1.30 + i * 0.01, ob_top=1.301 + i * 0.01, ob_created_at=f"2026-11-25T0{i}:00:00+00:00")
        eng_c.screener.next_candidates = [c_i]
        r = asyncio.run(eng_c.run_cycle())
        if i < 2:
            assert r["trades_opened"] == 1
            eng_c.db.close_trade(eng_c.db.get_open_trades()[0]["id"], exit_price=1.314, pnl=400.0, exit_reason="TP1_HIT")
            eng_c.clear_symbol_cooldown()
        else:
            assert r["trades_opened"] == 0 and r["blocked"][0]["reason"] == "DAILY_SYM_CAP"
```

**Step 2: Testi çalıştır** → **FAIL** (`TypeError: unexpected keyword argument 'exp_cfg'`).

**Step 3: Uygulama (`screener_engine.py`, `autopilot_engine.py`, `runner.py`, `catalog.py`)**
- `src/execution/screener_engine.py:78-190`: `score_bars(..., exp_cfg=None)` imzasını ekle; `exp_cfg` `None` değilse:
  - `dist_ema_ok = (abs(price - ema10) <= exp_cfg.ema_atr_max * atr14)` (if `exp_cfg.ema_atr_max is not None and atr14 > 0`, yoksa eski `dist_ema10 <= 0.8`).
  - `fvg_ok = ... and (not exp_cfg.fvg_in_zone or ((recent_fvg.bottom - exp_cfg.fvg_pad_atr * atr14) <= price <= (recent_fvg.top + exp_cfg.fvg_pad_atr * atr14)))`.
  - `disp_ok = ...`: `exp_cfg.directional_disp` ise `disp_df.tail(3)` içinde `is_displacement` **ve** `(close > open) == is_bullish` kontrol edilir.
  - `if exp_cfg.require_ob and not ob_tapped: score = min(score, 74); reasons.append("Order Block teması yok (OB zorunlu)")`.
- `src/execution/autopilot_engine.py`:
  - `_load_config()`: `raw_exp = self.db.get_kv("chain_experiment_config", "")` ile `self.exp_cfg = ChainExperimentConfig.model_validate_json(raw_exp) if raw_exp else ChainExperimentConfig()`.
  - `_load_traded_zones()` / `_mark_zone_traded(key)`: canlı `data/sinyalci.db` `traded_zones` biçimi zaten `SYM|DIR|CREATED_AT|TOP|BOTTOM -> ts_iso` şeklindedir (*salt okuma DB'den doğrulandı*). Veri şemasını bozmadan `_is_zone_used(cand, zkey)` önce exact key'e bakar; sonra `exp_cfg.zone_overlap_ratio > 0` ve `cand.ob_bottom is not None` ise `traded_zones` anahtarlarını `k.split("|")` ile ayrıştırıp aynı `(symbol, direction)` için `chain.zones_overlap((cand.ob_bottom, cand.ob_top), (float(bot_s), float(top_s))) >= exp_cfg.zone_overlap_ratio` kontrolü yapar. `fallback_zone_key=True` ve `ob_created_at is None` ise `f"{sym}|{cand.setup}|{cand.bar_time}|{round(cand.price, 5)}|{round(cand.price, 5)}"` anahtarı üretir.
  - `entry_shield_block(symbol, now)`: mevcut cooldown/haber/takvim kontrollerinden sonra `exp_cfg.block_friday_intraday`, `exp_cfg.block_hours_utc` ve `exp_cfg.max_trades_per_symbol_day` kontrol eder (`db.get_open_trades()` + `db.get_closed_trades_since(day_start.isoformat())` içinde `symbol` sayısı `>= cap` ise `"DAILY_SYM_CAP"`).
  - `_run_cycle_impl` (`:901-935`): `sl_dist = chain.atr_sl_distance(cand.ticker, cand.atr14, exp_cfg.sl_atr_mult)` (eğer `exp_cfg.sl_mode == "atr"` ise) ve `lot = chain.risk_based_lot(...)` (eğer `exp_cfg.lot_mode == "risk_pct"` ise) `open_paper_trade(..., lot_override=lot)` ile kullanılır.
- `src/backtest/runner.py:31`: `LIVE_KV_KEYS` içine `"chain_experiment_config"` ekle; `_SimScreener.scan_all`: `self.market.bars(sym, now, 50, False if cfg.closed_only else self.include_forming)` ve `self.scorer(sym, bars, now, exp_cfg)` geçir.
- `src/backtest/catalog.py`: `E02, E03, E04, E05, E07, E11, E12, P2, P3A, P3B` maddelerinin `"flag": "chain_experiment_config"` (ve `E12` için `"circuit_breaker_config"`) + `"b_kv"` alanlarını doldur.

**Step 4: Doğrula ve Commit**
`PYTHONPATH=. .venv/bin/pytest tests/test_chain_ab_flags.py tests/backtest/test_runner.py tests/test_bt_api.py -v` → **PASSED**
```bash
git add src/execution/screener_engine.py src/execution/autopilot_engine.py src/backtest/runner.py src/backtest/catalog.py tests/test_chain_ab_flags.py
git commit -m "feat(ab): wire E02-E07/E11/P2 experiment flags with legacy defaults"
```

---

### FAZ 2 — Lookahead-Safe `Sweep + CHoCH` Dönüş Modülü (`P3`) ve Lab Koşuları

#### Görev 2.1 — Saf Modül `src/smc/sweep_reversal.py` + Önek Eşitliği Testi
**Objective:** Kapanmış H1 mumları üzerinde sıfır-lookahead likidite süpürmesi + CHoCH dönüşü + FVG bölgesi tespiti.

**Files:**
- Create: `src/smc/sweep_reversal.py`
- Create: `tests/test_sweep_reversal.py`

**Step 1: Başarısız testi yaz (`tests/test_sweep_reversal.py`)**

<!-- code:test_sweep_reversal -->
```python
"""Lookahead-safe likidite süpürmesi + CHoCH dönüş kurulumu testleri."""
import random
from datetime import datetime, timedelta, timezone

import pytest

from src.common.types import OHLCVBar, TimeFrame
from src.smc import sweep_reversal as sr

T0 = datetime(2026, 3, 2, 0, tzinfo=timezone.utc)


def mk(rows):
    return [
        OHLCVBar.model_construct(
            symbol="EURUSD", timeframe=TimeFrame.H1, timestamp=T0 + timedelta(hours=i),
            open=o, high=h, low=l, close=c, volume=100.0,
        )
        for i, (o, h, l, c) in enumerate(rows)
    ]


def mirror(rows):
    return [(2.0 - o, 2.0 - l, 2.0 - h, 2.0 - c) for o, h, l, c in rows]


BULL_REV = [
    (1.000, 1.003, 0.999, 1.002),  # 0
    (1.002, 1.006, 1.001, 1.005),  # 1
    (1.005, 1.010, 1.004, 1.006),  # 2: Swing High 1.010
    (1.006, 1.007, 1.000, 1.001),  # 3
    (1.001, 1.002, 0.995, 0.996),  # 4
    (0.996, 0.998, 0.992, 0.993),  # 5
    (0.993, 0.995, 0.990, 0.994),  # 6: Swing Low 0.990 (onay index 8)
    (0.994, 1.005, 0.993, 1.004),  # 7: internal high 1.005 (onay index 9)
    (1.004, 1.004, 0.996, 0.997),  # 8
    (0.997, 0.998, 0.992, 0.993),  # 9
    (0.993, 0.995, 0.985, 0.992),  # 10: 0.990 altı fitil (0.985), kapanış 0.992 -> BULL SWEEP
    (0.992, 1.0045, 0.991, 1.004), # 11: güçlü boğa gövdesi (FVG orta mumu, close > bar10.high 0.995; 1.005 henüz kırılmadı)
    (1.004, 1.012, 1.000, 1.010),  # 12: close 1.010 > 1.005 (CHoCH) + FVG (0.995..1.000) tamamlanır
]
P = sr.Params(min_bars=8, swing_k=2, r_min_atr=0.5, r_max_atr=5.0, fvg_min_gap_atr=0.1)


def walk(n=260, seed=19):
    random.seed(seed)
    rows, p = [], 1.10
    for _ in range(n):
        o, c = p, p + random.gauss(0, 0.002)
        h = max(o, c) + abs(random.gauss(0, 0.0015))
        l = min(o, c) - abs(random.gauss(0, 0.0015))
        rows.append((o, h, l, c))
        p = c
    return mk(rows)


def test_sweep_requires_wick_pierce_and_body_close_inside():
    bars = mk(BULL_REV)
    sw = sr.swings(bars, k=2)
    sweeps = sr.detect_sweeps(bars, sw, max_lookback=36)
    assert len(sweeps) == 1
    assert sweeps[0].direction == "BULL" and sweeps[0].idx == 10 and sweeps[0].extreme == pytest.approx(0.985)

    broken = list(BULL_REV)
    broken[10] = (0.993, 0.995, 0.985, 0.987)
    assert sr.detect_sweeps(mk(broken), sr.swings(mk(broken), k=2), max_lookback=36) == []


def test_bull_and_bear_mirror_symmetry():
    ev_bull = sr.evaluate(mk(BULL_REV), live_price=1.010, params=P, entry_mode="confirm")
    assert ev_bull.code is None and ev_bull.direction == "BUY"
    assert ev_bull.sl < 0.985 and ev_bull.fvg_bottom == pytest.approx(0.995) and ev_bull.fvg_top == pytest.approx(1.000)

    ev_bear = sr.evaluate(mk(mirror(BULL_REV)), live_price=0.990, params=P, entry_mode="confirm")
    assert ev_bear.code is None and ev_bear.direction == "SELL"
    assert ev_bear.sl > 1.015


def test_retest_mode_waits_until_price_enters_fvg():
    bars = mk(BULL_REV)
    assert sr.evaluate(bars, live_price=1.010, params=P, entry_mode="retest").code == "WAIT_ZONE"
    ev = sr.evaluate(bars, live_price=0.998, params=P, entry_mode="retest")
    assert ev.code is None and ev.direction == "BUY"


def test_r_band_rejects_oversized_and_tight_stops():
    tight = sr.Params(min_bars=8, swing_k=2, r_min_atr=10.0, r_max_atr=20.0, fvg_min_gap_atr=0.1)
    assert sr.evaluate(mk(BULL_REV), live_price=1.010, params=tight, entry_mode="confirm").code == "R_BAND"


@pytest.mark.parametrize("t", list(range(30, 260, 10)))
def test_no_lookahead_prefix_equivalence(t):
    full = walk()
    pre = full[: t + 1]
    assert [s for s in sr.swings(full, 2) if s.confirmed_idx <= t] == [
        s for s in sr.swings(pre, 2) if s.confirmed_idx <= t
    ]
    assert [x for x in sr.detect_sweeps(full, sr.swings(full, 2), 36) if x.idx <= t] == sr.detect_sweeps(
        pre, sr.swings(pre, 2), 36
    )
    assert sr.find_setup(pre, sr.Params()) == sr.find_setup(full[: t + 1], sr.Params())
```

**Step 2: Testi çalıştır** → **FAIL** (`ModuleNotFoundError: No module named 'src.smc.sweep_reversal'`).

**Step 3: Saf modülü yaz (`src/smc/sweep_reversal.py`)**

<!-- code:sweep_reversal -->
```python
"""Lookahead-safe likidite süpürmesi + CHoCH dönüş kurulumu (saf modül; I/O ve saat yok)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import List, Optional, Sequence


@dataclass(frozen=True)
class Params:
    swing_k: int = 2
    sweep_lookback_bars: int = 36
    choch_window_bars: int = 8
    max_setup_age_h1: int = 12
    fvg_min_gap_atr: float = 0.3
    sl_buffer_atr: float = 0.25
    r_min_atr: float = 1.0
    r_max_atr: float = 3.0
    atr_period: int = 14
    min_bars: int = 40


@dataclass(frozen=True)
class Swing:
    kind: str  # "H" | "L"
    idx: int
    confirmed_idx: int
    price: float
    timestamp: datetime


@dataclass(frozen=True)
class Sweep:
    direction: str  # "BULL" (low swept) | "BEAR" (high swept)
    idx: int
    sw_idx: int
    swept_level: float
    extreme: float
    timestamp: datetime


@dataclass(frozen=True)
class Setup:
    direction: str  # "BULL" | "BEAR"
    sweep_idx: int
    choch_idx: int
    sweep_time: datetime
    sweep_extreme: float
    choch_level: float
    fvg_bottom: float
    fvg_top: float
    atr14: float
    sl: float


@dataclass(frozen=True)
class EvalResult:
    code: Optional[str]
    direction: Optional[str]
    sl: Optional[float]
    atr14: float
    fvg_bottom: Optional[float]
    fvg_top: Optional[float]
    zone_time: Optional[datetime]
    reason: str


def closed_bars(bars: Sequence, now: datetime, tf_hours: int = 1) -> List:
    dt = timedelta(hours=tf_hours)
    return [b for b in bars if not getattr(b, "is_open", False) and (b.timestamp + dt <= now)]


def atr(bars: Sequence, period: int = 14) -> List[float]:
    n = len(bars)
    if n == 0:
        return []
    tr = []
    for i, b in enumerate(bars):
        if i == 0:
            tr.append(b.high - b.low)
        else:
            pc = bars[i - 1].close
            tr.append(max(b.high - b.low, abs(b.high - pc), abs(b.low - pc)))
    out = []
    for i in range(n):
        lo = max(0, i - period + 1)
        out.append(sum(tr[lo : i + 1]) / (i - lo + 1))
    return out


def swings(bars: Sequence, k: int = 2) -> List[Swing]:
    n = len(bars)
    if n < 2 * k + 1:
        return []
    out: List[Swing] = []
    for i in range(k, n - k):
        hi, lo = bars[i].high, bars[i].low
        is_h = all(hi > bars[i - j].high and hi >= bars[i + j].high for j in range(1, k + 1))
        is_l = all(lo < bars[i - j].low and lo <= bars[i + j].low for j in range(1, k + 1))
        if is_h:
            out.append(Swing("H", i, i + k, hi, bars[i].timestamp))
        if is_l:
            out.append(Swing("L", i, i + k, lo, bars[i].timestamp))
    return out


def detect_sweeps(bars: Sequence, sw_list: Sequence[Swing], max_lookback: int = 36) -> List[Sweep]:
    """Kronolojik tek geçişte önek-eşdeğer süpürme tespiti (geleceğe bakmaz)."""
    by_conf = {}
    for s in sw_list:
        by_conf.setdefault(s.confirmed_idx, []).append(s)

    intact_h: List[Swing] = []
    intact_l: List[Swing] = []
    out: List[Sweep] = []

    for i, b in enumerate(bars):
        for s in by_conf.get(i - 1, []):
            (intact_h if s.kind == "H" else intact_l).append(s)

        keep_h = []
        for sh in intact_h:
            if b.close > sh.price:
                continue
            if b.high > sh.price and b.close < sh.price and (i - sh.idx) <= max_lookback:
                out.append(Sweep("BEAR", i, sh.idx, sh.price, b.high, b.timestamp))
                continue
            keep_h.append(sh)
        intact_h = keep_h

        keep_l = []
        for sl in intact_l:
            if b.close < sl.price:
                continue
            if b.low < sl.price and b.close > sl.price and (i - sl.idx) <= max_lookback:
                out.append(Sweep("BULL", i, sl.idx, sl.price, b.low, b.timestamp))
                continue
            keep_l.append(sl)
        intact_l = keep_l

    return out


def _find_leg_fvg(bars: Sequence, atrs: Sequence[float], start_idx: int, end_idx: int,
                  direction: str, min_gap_atr: float) -> Optional[tuple]:
    lo_i = max(2, start_idx)
    for k in range(end_idx, lo_i - 1, -1):
        a = atrs[k] or (bars[k].high - bars[k].low)
        if direction == "BULL":
            if bars[k].low > bars[k - 2].high and bars[k - 1].close > bars[k - 2].high:
                gap = bars[k].low - bars[k - 2].high
                if gap >= min_gap_atr * a:
                    return (bars[k - 2].high, bars[k].low)
        else:
            if bars[k].high < bars[k - 2].low and bars[k - 1].close < bars[k - 2].low:
                gap = bars[k - 2].low - bars[k].high
                if gap >= min_gap_atr * a:
                    return (bars[k].high, bars[k - 2].low)
    return None


def find_setup(bars: Sequence, params: Params = Params()) -> Optional[Setup]:
    n = len(bars)
    if n < params.min_bars:
        return None
    atrs = atr(bars, params.atr_period)
    sw_list = swings(bars, params.swing_k)
    sweeps = detect_sweeps(bars, sw_list, params.sweep_lookback_bars)
    if not sweeps:
        return None

    for swp in reversed(sweeps):
        if (n - 1 - swp.idx) > params.max_setup_age_h1:
            break
        want = swp.direction
        opp_kind = "H" if want == "BULL" else "L"
        max_b = min(n - 1, swp.idx + params.choch_window_bars)
        choch_idx = None
        choch_level = None

        for b_idx in range(swp.idx, max_b + 1):
            cands = [s for s in sw_list if s.kind == opp_kind and s.confirmed_idx < b_idx and s.idx < swp.idx]
            if not cands:
                continue
            ref = cands[-1]
            if (want == "BULL" and bars[b_idx].close > ref.price) or (
                want == "BEAR" and bars[b_idx].close < ref.price
            ):
                choch_idx = b_idx
                choch_level = ref.price
                break
        if choch_idx is None or choch_level is None:
            continue

        fvg = _find_leg_fvg(bars, atrs, swp.idx, choch_idx, want, params.fvg_min_gap_atr)
        if fvg is None:
            continue

        sweep_ext = (
            min(bars[j].low for j in range(swp.idx, choch_idx + 1))
            if want == "BULL"
            else max(bars[j].high for j in range(swp.idx, choch_idx + 1))
        )
        invalid = any(
            (bars[j].close < sweep_ext) if want == "BULL" else (bars[j].close > sweep_ext)
            for j in range(choch_idx + 1, n)
        )
        if invalid:
            continue

        atr_now = float(atrs[-1])
        sl = (sweep_ext - params.sl_buffer_atr * atr_now) if want == "BULL" else (sweep_ext + params.sl_buffer_atr * atr_now)
        return Setup(
            direction=want,
            sweep_idx=swp.idx,
            choch_idx=choch_idx,
            sweep_time=swp.timestamp,
            sweep_extreme=sweep_ext,
            choch_level=choch_level,
            fvg_bottom=fvg[0],
            fvg_top=fvg[1],
            atr14=atr_now,
            sl=sl,
        )
    return None


def evaluate(bars: Sequence, live_price: float, params: Params = Params(), entry_mode: str = "confirm") -> EvalResult:
    if len(bars) < params.min_bars or live_price <= 0:
        return EvalResult("NO_DATA", None, None, 0.0, None, None, None, "Yetersiz veri")
    setup = find_setup(bars, params)
    if setup is None:
        atr_now = float(atr(bars, params.atr_period)[-1])
        return EvalResult("NO_ZONE", None, None, atr_now, None, None, None, "Sweep+CHoCH kurulumu yok")

    n = len(bars)
    if entry_mode == "confirm":
        if setup.choch_idx != n - 1:
            return EvalResult("WAIT_ZONE", None, setup.sl, setup.atr14, setup.fvg_bottom, setup.fvg_top, setup.sweep_time,
                              "CHoCH teyit mumu kapandı/eski")
    else:
        touched = any(bars[j].low <= setup.fvg_top and bars[j].high >= setup.fvg_bottom for j in range(setup.choch_idx + 1, n))
        if touched or not (setup.fvg_bottom <= live_price <= setup.fvg_top):
            return EvalResult("WAIT_ZONE", None, setup.sl, setup.atr14, setup.fvg_bottom, setup.fvg_top, setup.sweep_time,
                              "Dönüş FVG bölgesi bekleniyor")

    r_dist = abs(live_price - setup.sl)
    if setup.atr14 <= 0 or r_dist < params.r_min_atr * setup.atr14 or r_dist > params.r_max_atr * setup.atr14:
        return EvalResult("R_BAND", None, setup.sl, setup.atr14, setup.fvg_bottom, setup.fvg_top, setup.sweep_time,
                          "Stop mesafesi R bandı dışında")

    direction = "BUY" if setup.direction == "BULL" else "SELL"
    return EvalResult(None, direction, setup.sl, setup.atr14, setup.fvg_bottom, setup.fvg_top, setup.sweep_time,
                      f"Sweep+CHoCH {direction} ({entry_mode})")
```

**Step 4: Doğrula ve Commit**
`PYTHONPATH=. .venv/bin/pytest tests/test_sweep_reversal.py -v` → **30 passed**
```bash
git add src/smc/sweep_reversal.py tests/test_sweep_reversal.py
git commit -m "feat(smc): add lookahead-safe sweep_reversal module with prefix tests"
```

---

#### Görev 2.2 — `sweep_reversal` Entegrasyonu & Lab Ablasyon Koşuları
**Objective:** `ChainExperimentConfig.strategy_core == "sweep_reversal"` bayrağını `screener_engine` + `AutopilotEngine` içine bağlamak (`EvalResult.zone_time/fvg_bottom/fvg_top` değerlerini `ScreenerCandidate.ob_created_at/ob_bottom/ob_top` alanlarına eşleyerek `ZONE_USED` kalkanının `P3a_confirm` dahil her iki modda da aynı saat içinde tekrar girişi kilitlemesini sağlamak) ve ön kayıtlı YAML dosyalarını (`bt/experiments/`) oluşturup `scripts/bt.py` ile Run 18'e karşı ölçmek.

**Files:**
- Modify: `src/execution/screener_engine.py`, `src/execution/autopilot_engine.py`
- Create: `bt/experiments/E07_A15_B.yaml`, `E07_A20_B.yaml`, `E02_CLEAN_B.yaml`, `P2_TIMEFREQ_B.yaml`, `P3A_SWEEP_B.yaml`, `P3B_SWEEP_B.yaml`
- Create: `scripts/bt_compare_base.py` (BASE Run 18 ile yeniden koşmadan kıyas)

**Ön kayıtlı deney koşu sırası (`K4=A` seçilirse: önce `cadence=0` ~13 dk/kol ön eleme, sonra kazananlar + `E01` için `cadence=5` ~1,75 s doğrulama):**
1. Smoke test (1 ay `2025-03-01 → 2025-04-01`): `accounting["ok"] == True`, `sim_agreement >= 0.98`.
2. `E07_A15` (`1.5×ATR` + `%1` lot) ve `E07_A20` (`2.0×ATR` + `%1` lot) vs BASE Run 18.
3. `E02_CLEAN` (`E01@5m` + `require_ob` + `directional_disp` + `fvg_in_zone` + `ema_atr_max=0.5` + `overlap=0.5`) vs BASE Run 18.
4. `P2_TIMEFREQ` (en iyi ATR SL + `block_friday_intraday` + `max_trades_per_symbol_day=2` + `block_hours_utc=[12,13,14,15]`).
5. `P3A_SWEEP` (`confirm`) ve `P3B_SWEEP` (`retest`) vs BASE Run 18 (`compare_trades` + `vs_random` + `cost_mult ∈ {1.0, 1.5, 2.0}`).
6. *(Koşullu)* Yukarıdakilerden en az biri nötr/pozitif yakalarsa `P4_META_ML` (2023–24 eğitim + 72s purge boşluğu, 2025–26.07 OOS üzerinde `HistGradientBoostingClassifier`).

---

### FAZ 3 — Kabul Kapısı (`K8 + G2`), Holdout ve `master` Geçişi

1. **Kabul kriteri:** `Δ CI_lo > 0` **ve** Walk-Forward `%60+` **ve** `vs_random` net↔net `CI_lo > 0` **ve** `cost_mult=1.5/2.0 > 0`.
2. **Holdout:** Yalnızca K8+G2 kapısını geçen tek aday için kullanıcı onayıyla `scripts/bt.py holdout <KOD>`.
3. **Canlıya Geçiş (`INVARIANT 8`):** Kazanan tek mimari `master`'a alınır; kaybeden bayraklar, eski `score_bars`, lookahead'li `structure_engine.py`/`fvg_engine.py`, ölü `SetupScorer`/`AppSettings.risk` alanları silinir; `strategy_changelog.json` ve `vault/` güncellenir.

---

## 3. Açık Kararlar Tablosu (Uygulamaya Geçmeden Onay Bekleyenler)

| # | Karar | Seçenekler | Önerilen Varsayılan | Neden |
|---|---|---|---|---|
| **K0** | **Faz 0 Anlık Canlı Koruma** | **(A)** Otopilotu duraklat + `block_weekly_open=true` / **(B)** Otopilot açık kalsın, sadece Faz 0 korumalarıyla sürsün | **(A)** | Canlı kasa `-$4.974`'te; pozitif kenar kanıtlanana kadar otomatik yeni zarar açmayı durdurur. |
| **K1** | **İzleme Listesi** | **(A)** Canlıda `["XAUUSD"]` kalsın, Lab 5 sembol test etsin / **(B)** Canlı da 5 sembole döndürülsün | **(A)** | Canlı tercihinizi değiştirmeden Lab'da tam 5 sembol ölçülür. |
| **K2** | **Risk Bazlı `%1` Lot** | **(A)** `SL = k×ATR` ile `%1` dinamik lot *(NAS riski ~$50 → %1 (~$450–500), XAU ~$300 → %1, FX ~$200 → %1)* / **(B)** Sabit lot kalsın | **(A)** | Sabit lotla `2×ATR` stop XAU'da tek işlem riskini `$1.800`'a (%3,6) çıkarır. |
| **K3** | **Faz 0 `master` Kapsamı** | **(A)** `isOpen` + açık risk devre kesicisi + `require_ob` + `/knowledge` hepsi `master`'a / **(B)** Yalnız açık risk devre kesicisi + `/knowledge` `master`'a | **(B)** *(K0=A ise)* / **(A)** *(K0=B ise)* | K0=A ile otopilot kapalıyken `BASE` referansı kirletilmeden Lab'da temiz ölçüm yapılır. |
| **K4** | **Lab Koşu Hızı** | **(A)** `P1/E02/P2/P3` için `cadence=0` (~13 dk/kol) ön eleme, ardından kazananlar + `E01` için `cadence=5` (~1,75 s) / **(B)** Direkt `cadence=5` | **(A)** | Aynı gün tüm aday kolları görüp yalnızca en güçlüleri `cadence=5` ile doğrulamak için. |
| **K5** | **`P3` Dönüş Girişi** | **(A)** CHoCH teyit kapanışı / **(B)** FVG geri çekilme / **(C)** İkisi ayrı alt kol (`P3a` vs `P3b`) | **(C)** | Limit emirler "adverse selection" riski taşır; A/B ölçümüyle seçilmelidir. |
