# Canlı Kokpit Alt Sekmeleri ("Canlı Durum" + "Analizler") Uygulama Planı

> **For Hermes:** Use `subagent-driven-development` (or step-by-step TDD) to execute this plan task-by-task after user approval.

**Goal:** Keep `<!-- Metric Cards -->` untouched while splitting the cockpit body beneath it into **"Canlı Durum"** and **"Analizler"** subtabs powered by a deterministic, non-misleading strategy & market analytics endpoint (`GET /api/v1/cockpit/analytics`).

**Yerine Geçtiği Plan:** `.hermes/plans/2026-12-01_123000-kokpit-gunluk-ozet-karti.md`  
**Ön Koşul / Plan Bağlamı:** `git log --oneline -10` (`26b02d0` son commit) ve çalışma ağacındaki paralel oturuma ait uncommitted `audit_events` çalışması (`src/api/routes.py`, `src/storage/db_manager.py`, `ui/index.html`) koddan doğrulandı. Backend plan kodu `/opt/data/cache/scratch` altında gerçek testlerle doğrulandı (`plan code: 13 passed in scratch` — 3 yeni analiz testi + 10 `test_daily_pnl.py`).

---

## 1. Current Context & Assumptions (Verified in Code)

1. **Cockpit Layout (`ui/index.html:141-391`):**
   - `<!-- Metric Cards -->` (`ui/index.html:141-191`) has 4 cards (`lg:grid-cols-4`). It MUST remain untouched.
   - Immediately below it (`ui/index.html:193-390`) is `<!-- Kokpit Ana Grid: Sol 2 Kolon ... -->` containing `#chart-container`, the 2×2 bottom cards (`#cockpit-radar-card`, `#cockpit-chain-card`, `#cockpit-poi-card`, `#cockpit-logs-card`), and `#cockpit-positions-panel`.
   - `tests/test_ui_sidebar.py` asserts `#cockpit-radar-card`, `#cockpit-chain-card`, `#cockpit-poi-card`, `#cockpit-logs-card`, and `#cockpit-positions-panel` exist inside `#tab-cockpit` in that relative order.
   - `tests/test_ui_strategy_page.py:55,59` forbids the strings `setup_score` and `setup_prob` anywhere in `ui/index.html` and asserts `h.count("<div") == h.count("</div>")`.
2. **Chart Resize Trap (`ui/index.html:1266-1268, 1316-1318`):**
   - `switchTab('cockpit')` and `window.addEventListener('resize', ...)` call `chart.applyOptions({ width: container.clientWidth })`.
   - If `#cockpit-subtab-live` has Tailwind's `hidden` class (`display: none`) when `Analizler` is active, `container.clientWidth` is `0`, which collapses LightweightCharts.
   - Guard both resize sites with `activeCockpitSubtab === 'live'`, and trigger `chart.applyOptions({ width: container.clientWidth })` inside `switchCockpitSubtab('live')` after removing `hidden`.
3. **Live Engine & Strategy Data (`src/smc/sweep_reversal.py`, `src/execution/screener_engine.py`, `src/execution/autopilot_engine.py`, `src/storage/db_manager.py`):**
   - `screener_engine.last_bars[sym]` caches the latest 100 H1 bars per watchlist symbol on every 18s scan (`src/execution/screener_engine.py:315,330`).
   - `src/smc/sweep_reversal.py` computes `closed_bars`, `atr`, `swings`, `detect_sweeps`, `find_setup`, `evaluate` (`closed_only=True`, `r_min_atr=1.0`, `r_max_atr=4.5`).
   - `autopilot_engine.pipeline_snapshot()` provides today's in-memory funnel & per-symbol decision code (`decision_chain.REASONS`).
   - `trades` stores `entry_price`, `stop_loss`, `take_profit`, `lot_size`, `entry_time`, `exit_time`, `pnl`, `exit_reason` → exact `R` multiple and holding duration (`hours`) are computable without estimation.
   - Run 35 (`P3A_WIDER_5M`) verified OOS baseline (`vault/04_Gelisme_ve_Hafiza/Kalici_Cozum_Ablasyon_ve_Sweep_CHoCH_2026-11-30.md:35`): `n=424`, WR `36.1%`, `E[R] +0.061R`, `Max DD 20.0R`, median hold `38.3h`, basket frequency `~9.9/mo`.
4. **Concurrent Session Hygiene:**
   - `ui/index.html`, `src/api/routes.py`, `src/storage/db_manager.py` currently have uncommitted changes from another session (`audit_events` / Loglar tab). Edit strictly around verified anchors and commit only hunks belonging to this feature if requested.

---

## 2. Architecture / Proposed Approach

Keep `ui/index.html` minimally modified by extracting the **Analizler** UI controller into a standalone static script (`ui/cockpit_analytics.js`, matching `ui/strategy.js` and `ui/bt.js`) and exposing a single read-only backend endpoint (`GET /api/v1/cockpit/analytics?day=YYYY-MM-DD&symbol=SYM`) powered by `src/execution/cockpit_analytics.py`. The analyzer combines `trades`, `signals`, `daily_pnl`, `screener_engine.last_bars`, `sweep_reversal` diagnostics (nearest intact BSL/SSL levels + 4-step readiness), deterministic market character metrics (ATR volatility ratio, 24h efficiency ratio, 7-day range position, 24h high-impact news), and Run 35 vs 30-day live expectancy stats—with zero LLM calls and zero speculative price predictions.

---

## 3. Step-by-Step Tasks (TDD)

### Task 1: Add Date-Window Query Methods to `DatabaseManager`

**Objective:** Add `get_trades_opened_between` and `get_signals_between` to `src/storage/db_manager.py` so day-level analytics can query opened trades and generated signals cleanly.

**Files:**
- Modify: `src/storage/db_manager.py` (immediately after `count_trades_opened_between`)
- Test: `tests/test_cockpit_analytics.py`

**Step 1: Write failing test (`tests/test_cockpit_analytics.py`)**

```python
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from helpers_ap import open_trade
from src.common.types import OHLCVBar, TimeFrame

UTC = timezone.utc


def _closed(db, pnl, exit_dt, symbol="XAUUSD", entry=2650.0, sl=2640.0, tp=2670.0, lot=0.5, reason=None, entry_dt=None):
    tid = open_trade(db, symbol=symbol, entry=entry, sl=sl, tp=tp, lot=lot)
    reason = reason or ("TP1_HIT" if pnl > 0 else "SL_HIT")
    db.close_trade(tid, exit_price=tp if pnl > 0 else sl, pnl=pnl, exit_reason=reason)
    with sqlite3.connect(db.sqlite_path) as conn:
        conn.execute(
            "UPDATE trades SET exit_time=?, entry_time=? WHERE id=?",
            (exit_dt.isoformat(), (entry_dt or exit_dt - timedelta(hours=4)).isoformat(), tid),
        )
        conn.commit()
    return tid


def test_db_opened_trades_and_signals_between(ap):
    _, db, _, _ = ap
    t0 = datetime(2026, 11, 30, 10, 0, tzinfo=UTC)
    tid = open_trade(db, symbol="EURUSD")
    with sqlite3.connect(db.sqlite_path) as conn:
        conn.execute("UPDATE trades SET entry_time=? WHERE id=?", (t0.isoformat(), tid))
        conn.commit()
    sig_id = db.record_signal("EURUSD", "BUY", 1.10, 1.095, 1.11, 1.12, 85, "Sweep+CHoCH", signal_uid="#SIG-EUR-T1")
    with sqlite3.connect(db.sqlite_path) as conn:
        conn.execute("UPDATE signals SET created_at=? WHERE id=?", (t0.isoformat(), sig_id))
        conn.commit()

    start_iso = datetime(2026, 11, 30, 0, 0, tzinfo=UTC).isoformat()
    end_iso = datetime(2026, 12, 1, 0, 0, tzinfo=UTC).isoformat()
    assert len(db.get_trades_opened_between(start_iso, end_iso)) == 1
    assert len(db.get_signals_between(start_iso, end_iso)) == 1
```

**Step 2: Run test to verify failure**
```bash
PYTHONPATH=. .venv/bin/pytest tests/test_cockpit_analytics.py::test_db_opened_trades_and_signals_between -v
```
Expected: `FAIL` (`AttributeError: 'DatabaseManager' object has no attribute 'get_trades_opened_between'`).

**Step 3: Implement minimal methods in `src/storage/db_manager.py`** (insert right after `count_trades_opened_between`, before `count_symbol_trades_opened_since`):

```python
    def get_trades_opened_between(self, start_iso: str, end_iso: str) -> List[Dict[str, Any]]:
        """[start, end) aralığında açılmış tüm işlemler."""
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM trades WHERE entry_time >= ? AND entry_time < ? ORDER BY id",
                (start_iso, end_iso),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_signals_between(self, start_iso: str, end_iso: str) -> List[Dict[str, Any]]:
        """[start, end) aralığında oluşturulmuş tüm sinyaller."""
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM signals WHERE created_at >= ? AND created_at < ? ORDER BY id",
                (start_iso, end_iso),
            ).fetchall()
            return [dict(r) for r in rows]
```

**Step 4: Run test to verify pass**
```bash
PYTHONPATH=. .venv/bin/pytest tests/test_cockpit_analytics.py::test_db_opened_trades_and_signals_between -v
```
Expected: `1 passed`.

---

### Task 2: Create Deterministic Strategy & Market Analyzer (`src/execution/cockpit_analytics.py`)

**Objective:** Implement `build_cockpit_analytics(engine, day, symbol)` computing `signal_diagnosis` (BSL/SSL + 4 Sweep+CHoCH stages), `market_character` (ATR ratio, 24h efficiency, 7d range position, RSI, HMM regime, 24h news), `expectancy_profile` (1R/2R budget + Run 35 vs live 30d), and `day_autopsy` (trades with R & duration, signal expire reasons).

**Files:**
- Create: `src/execution/cockpit_analytics.py`
- Modify: `tests/test_cockpit_analytics.py`

**Step 1: Add failing tests to `tests/test_cockpit_analytics.py`**

```python
def _make_bars(symbol="XAUUSD", count=60):
    now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    start = now - timedelta(hours=count + 1)
    bars = []
    px = 2650.0
    for i in range(count):
        ts = start + timedelta(hours=i)
        delta = 2.5 if (i % 8) < 4 else -2.2
        op = px
        cl = op + delta
        hi = max(op, cl) + 1.5
        lo = min(op, cl) - 1.5
        bars.append(OHLCVBar(symbol=symbol, timeframe=TimeFrame.H1, timestamp=ts, open=op, high=hi, low=lo, close=cl, volume=100.0))
        px = cl
    return bars


def test_build_cockpit_analytics_aggregates_autopsy_and_diagnosis(ap):
    from src.execution.cockpit_analytics import build_cockpit_analytics

    engine, db, screener, prices = ap
    engine.circuit_cfg = engine.circuit_cfg.model_copy(update={"day_boundary": "tsi"})
    bars = _make_bars("XAUUSD", 60)
    screener.last_bars = {"XAUUSD": bars}
    prices["XAUUSD"] = bars[-1].close

    d = datetime(2026, 11, 30, 10, 0, tzinfo=UTC)
    _closed(db, 1000.0, d, symbol="XAUUSD", entry=2650.0, sl=2640.0, tp=2670.0, lot=0.5, reason="TP1_HIT", entry_dt=d - timedelta(hours=5))
    _closed(db, -500.0, d + timedelta(hours=1), symbol="XAUUSD", entry=2660.0, sl=2650.0, tp=2680.0, lot=0.5, reason="SL_HIT", entry_dt=d - timedelta(hours=1))
    sig_id = db.record_signal("XAUUSD", "BUY", 2650.0, 2640.0, 2670.0, 2690.0, 85, "Sweep+CHoCH", signal_uid="#SIG-XAU-1")
    with sqlite3.connect(db.sqlite_path) as conn:
        conn.execute("UPDATE signals SET created_at=? WHERE id=?", (d.isoformat(), sig_id))
        conn.commit()
    db.expire_signal(sig_id, "PRICE_DRIFT")

    res_hist = build_cockpit_analytics(engine, day="2026-11-30", symbol="XAUUSD")
    assert res_hist["day_autopsy"]["overall"]["realized_net"] == pytest.approx(500.0)
    assert res_hist["day_autopsy"]["symbol_summary"]["trades_closed"] == 2
    assert res_hist["day_autopsy"]["trades"][0]["r_multiple"] == pytest.approx(2.0)
    assert res_hist["day_autopsy"]["trades"][0]["hold_hours"] == pytest.approx(5.0)
    assert res_hist["expectancy_profile"]["baseline_run35"]["trades_count"] == 424

    res_today = build_cockpit_analytics(engine, symbol="XAUUSD")
    assert res_today["signal_diagnosis"]["has_data"] is True
    assert len(res_today["signal_diagnosis"]["steps"]) == 4
    assert res_today["signal_diagnosis"]["nearest_bsl"] is not None or res_today["signal_diagnosis"]["nearest_ssl"] is not None
    assert res_today["market_character"]["has_data"] is True
    assert 0.0 <= res_today["market_character"]["efficiency_24h"] <= 1.0
    assert 0.0 <= res_today["market_character"]["range_pos_pct"] <= 100.0
```

**Step 2: Run test to verify failure**
```bash
PYTHONPATH=. .venv/bin/pytest tests/test_cockpit_analytics.py::test_build_cockpit_analytics_aggregates_autopsy_and_diagnosis -v
```
Expected: `FAIL` (`ModuleNotFoundError: No module named 'src.execution.cockpit_analytics'`).

**Step 3: Create `src/execution/cockpit_analytics.py`**

```python
"""Kokpit Analizler sekmesi için deterministik strateji, likidite ve dönem özeti."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from statistics import median
from typing import Any, Dict, List, Optional, Tuple, TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover
    from src.execution.autopilot_engine import AutopilotEngine

_SYM_ALIASES = {"USTEC": "NAS100", "US100": "NAS100", "NDX": "NAS100"}

# Doğrulanmış Run 35 (P3A_WIDER_5M, 2023-01 -> 2026-07, n=424) referans değerleri
RUN35_BASELINE: Dict[str, Any] = {
    "label": "Run 35 (P3A_WIDER_5M · 43 ay OOS)",
    "trades_count": 424,
    "win_rate_pct": 36.1,
    "expected_r": 0.061,
    "total_r": 25.85,
    "max_dd_r": 20.0,
    "median_hold_hours": 38.3,
    "freq_basket_per_month": 9.9,
    "freq_symbol_per_month": 2.0,
}


def normalize_symbol(symbol: Optional[str]) -> str:
    s = (symbol or "EURUSD").strip().upper()
    return _SYM_ALIASES.get(s, s)


def _symbol_match(a: Optional[str], b: Optional[str]) -> bool:
    return normalize_symbol(a) == normalize_symbol(b)


def _price_decimals(symbol: str) -> int:
    s = normalize_symbol(symbol)
    if "XAU" in s or "NAS" in s or "US30" in s or "SPX" in s:
        return 2
    if "JPY" in s:
        return 3
    return 5


def day_window_utc(day_str: str, boundary: str = "utc") -> Tuple[datetime, datetime]:
    from src.execution.autopilot_engine import DAY_START_HOUR_UTC

    d = date.fromisoformat(day_str)
    hour = DAY_START_HOUR_UTC.get(boundary, 0)
    shift = timedelta(hours=(24 - hour) % 24)
    start_utc = datetime(d.year, d.month, d.day, 0, 0, tzinfo=timezone.utc) - shift
    return start_utc, start_utc + timedelta(days=1)


def _trade_r_and_hold(t: Dict[str, Any]) -> Tuple[Optional[float], Optional[float]]:
    from src.execution.autopilot_engine import calculate_trade_metrics

    r_mult: Optional[float] = None
    try:
        _, _, sl_risk, _, _, _ = calculate_trade_metrics(
            t["symbol"], t["direction"], float(t["entry_price"]),
            float(t["stop_loss"]), float(t["stop_loss"]), float(t["take_profit"]), float(t["lot_size"]),
        )
        if sl_risk > 0 and t.get("pnl") is not None:
            r_mult = round(float(t["pnl"]) / sl_risk, 2)
    except Exception:
        r_mult = None

    hold_h: Optional[float] = None
    if t.get("entry_time") and t.get("exit_time"):
        try:
            et = datetime.fromisoformat(t["entry_time"])
            xt = datetime.fromisoformat(t["exit_time"])
            hold_h = round(max(0.0, (xt - et).total_seconds() / 3600.0), 2)
        except Exception:
            hold_h = None
    return r_mult, hold_h


def _get_h1_bars(engine: "AutopilotEngine", symbol: str) -> List[Any]:
    sc = getattr(engine, "screener", None)
    last_bars = getattr(sc, "last_bars", None) or {}
    for key in (symbol, symbol.upper(), "USTEC" if symbol == "NAS100" else symbol):
        bars = last_bars.get(key)
        if bars:
            return list(bars)
    le = getattr(engine, "live_engine", None)
    if le is not None and _symbol_match(getattr(le, "primary_symbol", None), symbol):
        from src.common.types import TimeFrame
        cb = getattr(le, "cached_bars", {}) or {}
        if cb.get(TimeFrame.H1):
            return list(cb[TimeFrame.H1])
    return []


def _diagnose_sweep_and_market(
    engine: "AutopilotEngine",
    symbol: str,
    now_dt: datetime,
    is_today: bool,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    from src.smc import sweep_reversal as sr
    from src.execution import decision_chain as chain
    from src.execution.screener_engine import calculate_technicals

    dec = _price_decimals(symbol)
    exp_cfg = getattr(engine, "exp_cfg", None)
    r_min = exp_cfg.r_min_atr if exp_cfg else 1.0
    r_max = exp_cfg.r_max_atr if exp_cfg else 4.5
    entry_mode = exp_cfg.entry_mode if exp_cfg else "confirm"

    raw_bars = _get_h1_bars(engine, symbol)
    c_bars = sr.closed_bars(raw_bars, now_dt) if raw_bars else []
    live_px = engine.get_realtime_price(symbol, fallback_price=None, allow_cache=True)
    if (not live_px or live_px <= 0) and c_bars:
        live_px = float(c_bars[-1].close)

    next_hour = now_dt.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    next_h1_min = max(0, int((next_hour - now_dt).total_seconds() // 60))

    shield_block = engine.entry_shield_block(symbol, now_dt) if is_today else None
    snap = engine.pipeline_snapshot() if is_today else {"symbols": [], "funnel": {}}
    sym_pipe = next((s for s in (snap.get("symbols") or []) if _symbol_match(s.get("symbol"), symbol)), None)

    if len(c_bars) < 20 or not live_px or live_px <= 0:
        diag = {
            "has_data": False,
            "live_price": live_px,
            "next_h1_close_min": next_h1_min,
            "stage_code": sym_pipe.get("code") if sym_pipe else "NO_DATA",
            "stage_label": sym_pipe.get("label") if sym_pipe else "Yeterli kapalı H1 mumu bekleniyor",
            "shield_block": {"code": shield_block[0], "detail": shield_block[1]} if shield_block else None,
            "steps": [],
            "nearest_bsl": None,
            "nearest_ssl": None,
            "trigger_note": "İlk tarama döngüsüyle H1 mumları dolduğunda likidite seviyeleri hesaplanır.",
        }
        market = {
            "has_data": False,
            "volatility_label": "Veri bekleniyor",
            "atr_ratio": None,
            "atr14": None,
            "trend_label": "Veri bekleniyor",
            "efficiency_24h": None,
            "range_pos_pct": None,
            "rsi14": None,
            "hmm_regime": None,
            "upcoming_news": [],
        }
        return diag, market

    atrs = sr.atr(c_bars, 14)
    atr_now = float(atrs[-1]) if atrs else 0.0
    sw_list = sr.swings(c_bars, k=2)

    n = len(c_bars)
    intact_highs = []
    intact_lows = []
    for sw in sw_list:
        after = c_bars[sw.idx + 1 :]
        if sw.kind == "H" and sw.price > live_px:
            if not any(b.high > sw.price for b in after):
                intact_highs.append(sw)
        elif sw.kind == "L" and sw.price < live_px:
            if not any(b.low < sw.price for b in after):
                intact_lows.append(sw)

    nearest_bsl = None
    if intact_highs:
        top_sw = min(intact_highs, key=lambda s: s.price - live_px)
        dist = top_sw.price - live_px
        nearest_bsl = {
            "price": round(top_sw.price, dec),
            "distance": round(dist, dec),
            "distance_atr": round(dist / atr_now, 2) if atr_now > 0 else None,
            "bars_ago": n - 1 - top_sw.idx,
        }

    nearest_ssl = None
    if intact_lows:
        bot_sw = max(intact_lows, key=lambda s: s.price)
        dist = live_px - bot_sw.price
        nearest_ssl = {
            "price": round(bot_sw.price, dec),
            "distance": round(dist, dec),
            "distance_atr": round(dist / atr_now, 2) if atr_now > 0 else None,
            "bars_ago": n - 1 - bot_sw.idx,
        }

    params = sr.Params(r_min_atr=r_min, r_max_atr=r_max)
    sweeps = sr.detect_sweeps(c_bars, sw_list, params.sweep_lookback_bars)
    recent_sweeps = [s for s in sweeps if (n - 1 - s.idx) <= params.max_setup_age_h1]
    latest_sweep = recent_sweeps[-1] if recent_sweeps else None
    setup = sr.find_setup(c_bars, params)
    ev = sr.evaluate(c_bars, live_px, params=params, entry_mode=entry_mode)

    step_sweep_ok = latest_sweep is not None
    step_choch_ok = setup is not None
    step_fvg_ok = setup is not None
    step_confirm_ok = ev.code in (None, "R_BAND")
    step_rband_ok = ev.code is None

    steps = [
        {
            "id": "sweep",
            "title": "1. Likidite Süpürme (Sweep)",
            "ok": step_sweep_ok,
            "detail": (
                f"{'Boğa (dip süpürme)' if latest_sweep.direction == 'BULL' else 'Ayı (tepe süpürme)'} · "
                f"{n - 1 - latest_sweep.idx} mum önce @ {round(latest_sweep.swept_level, dec)}"
                if latest_sweep
                else "Son 12 kapalı H1 mumunda kırılmamış swing süpürmesi yok"
            ),
        },
        {
            "id": "choch_fvg",
            "title": "2. CHoCH + Bacak FVG (≥0.3 ATR)",
            "ok": step_choch_ok and step_fvg_ok,
            "detail": (
                f"CHoCH @ {round(setup.choch_level, dec)} · FVG {round(setup.fvg_bottom, dec)}–{round(setup.fvg_top, dec)}"
                if setup
                else ("Sweep sonrası ters yapı kırılımı veya FVG bekleniyor" if step_sweep_ok else "Önce Sweep bekleniyor")
            ),
        },
        {
            "id": "confirm",
            "title": "3. Giriş Teyidi",
            "ok": step_confirm_ok,
            "detail": "Teyit mumu kapandı / hazır" if step_confirm_ok else ev.reason,
        },
        {
            "id": "r_band",
            "title": f"4. Yapısal SL & R Bandı ({r_min:g}–{r_max:g} ATR)",
            "ok": step_rband_ok,
            "detail": (
                f"SL {round(ev.sl, dec)} ({round(abs(live_px - ev.sl) / atr_now, 2)}x ATR)"
                if (ev.sl is not None and atr_now > 0)
                else "Aktif kurulum oluştuğunda kontrol edilir"
            ),
        },
    ]

    if ev.code is None and ev.direction:
        trigger_note = f"Kurulum hazır ({ev.direction}) — kalkanlar açıksa bir sonraki döngüde işleme dönebilir."
    elif nearest_bsl and nearest_ssl:
        trigger_note = (
            f"Yukarıda BSL {nearest_bsl['price']} (+{nearest_bsl['distance_atr']} ATR), "
            f"aşağıda SSL {nearest_ssl['price']} (-{nearest_ssl['distance_atr']} ATR) süpürmesi izleniyor."
        )
    elif nearest_bsl:
        trigger_note = f"En yakın tepe likiditesi BSL {nearest_bsl['price']} (+{nearest_bsl['distance_atr']} ATR)."
    elif nearest_ssl:
        trigger_note = f"En yakın dip likiditesi SSL {nearest_ssl['price']} (-{nearest_ssl['distance_atr']} ATR)."
    else:
        trigger_note = "Yeni swing yüksek/düşük seviyelerinin oluşması bekleniyor."

    code = (sym_pipe.get("code") if sym_pipe else None) or (ev.code or "READY")
    diag = {
        "has_data": True,
        "live_price": round(live_px, dec),
        "next_h1_close_min": next_h1_min,
        "stage_code": code,
        "stage_label": chain.label(code) if code != "READY" else "Kurulum hazır (85/100)",
        "shield_block": {"code": shield_block[0], "detail": shield_block[1]} if shield_block else None,
        "steps": steps,
        "nearest_bsl": nearest_bsl,
        "nearest_ssl": nearest_ssl,
        "trigger_note": trigger_note,
    }

    atr_window = [a for a in atrs[-100:] if a > 0]
    med_atr = float(median(atr_window)) if atr_window else atr_now
    atr_ratio = round(atr_now / med_atr, 2) if med_atr > 0 else 1.0
    if atr_ratio < 0.80:
        vol_label = "Düşük Volatilite / Sıkışma"
    elif atr_ratio > 1.25:
        vol_label = "Yüksek Volatilite / Geniş Bant"
    else:
        vol_label = "Normal Volatilite"

    k_eff = min(24, len(c_bars) - 1)
    closes = [float(b.close) for b in c_bars]
    net_move = abs(closes[-1] - closes[-1 - k_eff])
    path_move = sum(abs(closes[i] - closes[i - 1]) for i in range(len(closes) - k_eff, len(closes)))
    eff = round(net_move / path_move, 2) if path_move > 0 else 0.0
    net_dir = "Yukarı" if closes[-1] > closes[-1 - k_eff] else ("Aşağı" if closes[-1] < closes[-1 - k_eff] else "Yatay")
    if eff >= 0.35:
        trend_label = f"Temiz {net_dir} Trend"
    elif eff >= 0.18:
        trend_label = f"Dalgalı / Geçiş ({net_dir})"
    else:
        trend_label = "Yatay Testere / Menzil"

    hi_w = max(float(b.high) for b in c_bars[-100:])
    lo_w = min(float(b.low) for b in c_bars[-100:])
    range_pos = round(((live_px - lo_w) / (hi_w - lo_w)) * 100.0, 1) if hi_w > lo_w else 50.0
    techs = calculate_technicals(closes)

    news_svc = getattr(engine, "news_service", None)
    upcoming_news: List[Dict[str, Any]] = []
    if news_svc is not None and hasattr(news_svc, "guard"):
        try:
            upcoming_news = news_svc.guard.get_upcoming_events(symbol=symbol, hours_ahead=24)[:4]
        except Exception:
            upcoming_news = []

    regime_val = None
    le = getattr(engine, "live_engine", None)
    if le is not None and _symbol_match(getattr(le, "primary_symbol", None), symbol):
        reg = getattr(le, "latest_regime", None)
        regime_val = reg.value if reg is not None else None

    market = {
        "has_data": True,
        "bars_count": len(c_bars),
        "volatility_label": vol_label,
        "atr_ratio": atr_ratio,
        "atr14": round(atr_now, dec),
        "trend_label": trend_label,
        "efficiency_24h": eff,
        "range_pos_pct": range_pos,
        "range_high": round(hi_w, dec),
        "range_low": round(lo_w, dec),
        "rsi14": techs.get("rsi"),
        "hmm_regime": regime_val,
        "upcoming_news": upcoming_news,
    }
    return diag, market


def build_cockpit_analytics(
    engine: "AutopilotEngine",
    day: Optional[str] = None,
    symbol: Optional[str] = None,
) -> Dict[str, Any]:
    """Kokpit Analizler sekmesi için birleşik günlük + parite + strateji röntgeni."""
    from src.execution.autopilot_engine import compute_day_start, day_label
    from src.execution.signal_lifecycle import REASON_LABELS_TR

    boundary = engine.circuit_cfg.day_boundary
    now_dt = engine.clock.now().astimezone(timezone.utc)
    today_str = day_label(compute_day_start(now_dt, boundary), boundary)
    target_day = day or today_str
    target_date = date.fromisoformat(target_day)
    today_date = date.fromisoformat(today_str)
    is_today = target_day == today_str
    req_sym = normalize_symbol(symbol)

    archived = engine.db.get_daily_row(target_day)
    if archived and archived.get("day_start_utc") and archived.get("day_end_utc"):
        win_start = datetime.fromisoformat(archived["day_start_utc"])
        win_end = datetime.fromisoformat(archived["day_end_utc"])
        eff_boundary = archived.get("day_boundary") or boundary
    else:
        win_start, win_end = day_window_utc(target_day, boundary)
        eff_boundary = boundary

    start_iso, end_iso = win_start.isoformat(), win_end.isoformat()
    closed_trades = engine.db.get_closed_trades_between(start_iso, end_iso)
    opened_trades = engine.db.get_trades_opened_between(start_iso, end_iso)
    day_signals = engine.db.get_signals_between(start_iso, end_iso)

    seen_ids = set()
    all_day_trades: List[Dict[str, Any]] = []
    for t in closed_trades + opened_trades:
        if t["id"] in seen_ids:
            continue
        seen_ids.add(t["id"])
        r_mult, hold_h = _trade_r_and_hold(t)
        all_day_trades.append({
            "id": t["id"],
            "symbol": normalize_symbol(t["symbol"]),
            "direction": t["direction"],
            "status": t["status"],
            "entry_price": t["entry_price"],
            "exit_price": t.get("exit_price"),
            "lot_size": t["lot_size"],
            "pnl": round(float(t["pnl"]), 2) if t.get("pnl") is not None else None,
            "r_multiple": r_mult,
            "hold_hours": hold_h,
            "exit_reason": t.get("exit_reason"),
            "entry_time": t.get("entry_time"),
            "exit_time": t.get("exit_time"),
        })

    sym_closed = [t for t in closed_trades if _symbol_match(t["symbol"], req_sym)]
    sym_opened = [t for t in opened_trades if _symbol_match(t["symbol"], req_sym)]
    sym_signals = [s for s in day_signals if _symbol_match(s["symbol"], req_sym)]

    overall_profit = round(sum(float(t["pnl"]) for t in closed_trades if (t.get("pnl") or 0) > 0), 2)
    overall_loss = round(sum(float(t["pnl"]) for t in closed_trades if (t.get("pnl") or 0) < 0), 2)
    overall_net = round(overall_profit + overall_loss, 2)
    overall_wins = sum(1 for t in closed_trades if (t.get("pnl") or 0) > 0)
    overall_losses = sum(1 for t in closed_trades if (t.get("pnl") or 0) < 0)

    sym_net = round(sum(float(t.get("pnl") or 0.0) for t in sym_closed), 2)
    sym_wins = sum(1 for t in sym_closed if (t.get("pnl") or 0) > 0)
    sym_losses = sum(1 for t in sym_closed if (t.get("pnl") or 0) < 0)

    sig_reasons: Dict[str, int] = {}
    sig_status = {"ACTIVE": 0, "EXECUTED": 0, "EXPIRED": 0, "CANCELLED": 0}
    for s in sym_signals:
        st = (s.get("status") or "").upper()
        if st in sig_status:
            sig_status[st] += 1
        if st == "EXPIRED":
            rk = s.get("invalidation_reason") or "TTL_EXPIRED"
            lbl = REASON_LABELS_TR.get(rk, rk)
            sig_reasons[lbl] = sig_reasons.get(lbl, 0) + 1

    live_pos_sym: List[Dict[str, Any]] = []
    unrealized_total = 0.0
    sym_unrealized = 0.0
    if is_today:
        for p in engine.get_live_positions():
            unrealized_total += float(p.pnl or 0.0)
            if _symbol_match(p.symbol, req_sym):
                sym_unrealized += float(p.pnl or 0.0)
                live_pos_sym.append({
                    "id": p.id,
                    "direction": p.direction,
                    "pnl": round(float(p.pnl or 0.0), 2),
                    "holding_hours": round((p.holding_minutes or 0) / 60.0, 1),
                    "distance_to_tp_pips": p.distance_to_tp_pips,
                    "distance_to_sl_pips": p.distance_to_sl_pips,
                })

    since_30d = (now_dt - timedelta(days=30)).isoformat()
    recent_30d = engine.db.get_closed_trades_between(since_30d, (now_dt + timedelta(minutes=1)).isoformat())
    recent_sym = [t for t in recent_30d if _symbol_match(t["symbol"], req_sym)]

    def _summarize_live(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
        rs: List[float] = []
        holds: List[float] = []
        w = 0
        tot_pnl = 0.0
        for r in rows:
            p = float(r.get("pnl") or 0.0)
            tot_pnl += p
            if p > 0:
                w += 1
            rm, hh = _trade_r_and_hold(r)
            if rm is not None:
                rs.append(rm)
            if hh is not None:
                holds.append(hh)
        cnt = len(rows)
        return {
            "trades_count": cnt,
            "win_rate_pct": round(w / cnt * 100.0, 1) if cnt > 0 else None,
            "total_pnl": round(tot_pnl, 2),
            "avg_r": round(sum(rs) / len(rs), 2) if rs else None,
            "median_hold_hours": round(float(median(holds)), 1) if holds else None,
        }

    stats = engine.db.get_closed_trade_stats()
    cur_balance = round(engine.initial_balance + stats["pnl"], 2)
    risk_1r = round(cur_balance * (engine.risk_pct / 100.0), 2)
    target_2r = round(risk_1r * 2.0, 2)

    diag, market = _diagnose_sweep_and_market(engine, req_sym, now_dt, is_today)

    prev_day = (target_date - timedelta(days=1)).isoformat()
    next_day = (target_date + timedelta(days=1)).isoformat() if target_date < today_date else None

    return {
        "day": target_day,
        "today": today_str,
        "is_today": is_today,
        "prev_day": prev_day,
        "next_day": next_day,
        "can_go_next": next_day is not None,
        "day_boundary": eff_boundary,
        "symbol": req_sym,
        "signal_diagnosis": diag,
        "market_character": market,
        "expectancy_profile": {
            "balance_usd": cur_balance,
            "risk_pct": engine.risk_pct,
            "risk_1r_usd": risk_1r,
            "target_2r_usd": target_2r,
            "baseline_run35": RUN35_BASELINE,
            "live_30d_all": _summarize_live(recent_30d),
            "live_30d_symbol": _summarize_live(recent_sym),
            "open_positions_symbol": live_pos_sym,
        },
        "day_autopsy": {
            "overall": {
                "realized_net": overall_net,
                "realized_profit": overall_profit,
                "realized_loss": overall_loss,
                "unrealized_pnl": round(unrealized_total, 2),
                "trades_closed": len(closed_trades),
                "trades_opened": len(opened_trades),
                "win_count": overall_wins,
                "loss_count": overall_losses,
                "signals_total": len(day_signals),
                "breaker_triggered": bool(archived and archived.get("breaker_triggered")),
            },
            "symbol_summary": {
                "symbol": req_sym,
                "realized_net": sym_net,
                "unrealized_pnl": round(sym_unrealized, 2),
                "trades_closed": len(sym_closed),
                "trades_opened": len(sym_opened),
                "win_count": sym_wins,
                "loss_count": sym_losses,
                "signals_total": len(sym_signals),
                "signals_by_status": sig_status,
                "signal_expire_reasons": sig_reasons,
            },
            "trades": all_day_trades,
        },
    }
```

**Step 4: Run test to verify pass**
```bash
PYTHONPATH=. .venv/bin/pytest tests/test_cockpit_analytics.py::test_build_cockpit_analytics_aggregates_autopsy_and_diagnosis -v
```
Expected: `1 passed`.

---

### Task 3: Expose `GET /api/v1/cockpit/analytics` Route (`src/api/routes.py`)

**Objective:** Wire `/api/v1/cockpit/analytics` with `YYYY-MM-DD` validation (`422`) and `USTEC`↔`NAS100` alias support.

**Files:**
- Modify: `src/api/routes.py` (immediately after `get_daily_stats_today`)
- Modify: `tests/test_cockpit_analytics.py`

**Step 1: Add failing API test to `tests/test_cockpit_analytics.py`**

```python
def test_cockpit_analytics_api_bounds_alias_and_validation(ap, monkeypatch):
    import src.api.routes as routes
    from src.api.main import create_app

    engine, db, _, _ = ap
    engine.circuit_cfg = engine.circuit_cfg.model_copy(update={"day_boundary": "tsi"})
    monkeypatch.setattr(routes, "db", db)
    monkeypatch.setattr(routes, "autopilot_engine", engine)

    d = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)
    _closed(db, 150.0, d, symbol="NAS100", entry=21000.0, sl=20950.0, tp=21100.0, lot=1.0)

    client = TestClient(create_app())
    r = client.get("/api/v1/cockpit/analytics", params={"day": "2026-11-29", "symbol": "USTEC"})
    assert r.status_code == 200
    assert r.json()["symbol"] == "NAS100"
    assert r.json()["day_autopsy"]["symbol_summary"]["realized_net"] == pytest.approx(150.0)
    assert r.json()["can_go_next"] is True

    r_today = client.get("/api/v1/cockpit/analytics", params={"symbol": "EURUSD"})
    assert r_today.status_code == 200
    assert r_today.json()["can_go_next"] is False
    assert r_today.json()["next_day"] is None

    assert client.get("/api/v1/cockpit/analytics", params={"day": "not-a-date"}).status_code == 422
```

**Step 2: Run test to verify failure**
```bash
PYTHONPATH=. .venv/bin/pytest tests/test_cockpit_analytics.py::test_cockpit_analytics_api_bounds_alias_and_validation -v
```
Expected: `FAIL` (`404 Not Found`).

**Step 3: Add route to `src/api/routes.py`** (right below `@router.get("/daily-stats/today")`):

```python
@router.get("/cockpit/analytics")
def get_cockpit_analytics(
    day: Optional[str] = Query(None, description="YYYY-MM-DD"),
    symbol: Optional[str] = Query(None, description="Seçili parite (ör. EURUSD)"),
):
    """Canlı Kokpit › Analizler sekmesi için strateji, likidite, dönem ve gün otopsisi."""
    from datetime import date as _date
    from fastapi import HTTPException
    from src.execution.cockpit_analytics import build_cockpit_analytics

    if day is not None:
        try:
            _date.fromisoformat(day)
        except ValueError:
            raise HTTPException(status_code=422, detail="Geçersiz tarih formatı (YYYY-MM-DD bekleniyor).")
    target_sym = symbol or live_engine.primary_symbol
    return build_cockpit_analytics(autopilot_engine, day=day, symbol=target_sym)
```

**Step 4: Run test to verify pass & commit backend**
```bash
PYTHONPATH=. .venv/bin/pytest tests/test_cockpit_analytics.py tests/test_daily_pnl.py -v
```
Expected: `13 passed`.

---

### Task 4: Create `ui/cockpit_analytics.js` Frontend Controller

**Objective:** Implement the standalone JS module for subtab switching (`Canlı Durum` ↔ `Analizler`), calendar/arrow navigation, and XSS-safe rendering of diagnosis, market character, expectancy, and day autopsy.

**Files:**
- Create: `ui/cockpit_analytics.js`

**Step 1: Write `ui/cockpit_analytics.js`**

```javascript
// ui/cockpit_analytics.js — Canlı Kokpit › "Canlı Durum" / "Analizler" alt sekme denetleyicisi
(function () {
  window.activeCockpitSubtab = window.activeCockpitSubtab || 'live';
  let selectedAnalyticsDay = null;
  let lastAnalyticsToday = null;

  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const fmtUsd = (v) => {
    const n = Number(v || 0);
    return `${n > 0 ? '+' : (n < 0 ? '-' : '')}$${Math.abs(n).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  };
  const pnlCls = (v) => (Number(v || 0) > 0 ? 'text-emerald-400' : (Number(v || 0) < 0 ? 'text-red-400' : 'text-gray-300'));

  function switchCockpitSubtab(subtab) {
    const target = subtab === 'analytics' ? 'analytics' : 'live';
    window.activeCockpitSubtab = target;

    const livePane = $('cockpit-subtab-live');
    const anPane = $('cockpit-subtab-analytics');
    const btnLive = $('ck-subtab-btn-live');
    const btnAn = $('ck-subtab-btn-analytics');

    if (livePane) livePane.classList.toggle('hidden', target !== 'live');
    if (anPane) anPane.classList.toggle('hidden', target !== 'analytics');

    if (btnLive) {
      btnLive.className = target === 'live'
        ? 'px-3 py-1.5 rounded text-xs font-bold bg-blue-600 text-white transition'
        : 'px-3 py-1.5 rounded text-xs font-semibold text-gray-400 hover:text-white transition';
    }
    if (btnAn) {
      btnAn.className = target === 'analytics'
        ? 'px-3 py-1.5 rounded text-xs font-bold bg-blue-600 text-white transition'
        : 'px-3 py-1.5 rounded text-xs font-semibold text-gray-400 hover:text-white transition';
    }

    if (target === 'live' && typeof chart !== 'undefined' && chart) {
      const container = $('chart-container');
      if (container && container.clientWidth > 0) {
        chart.applyOptions({ width: container.clientWidth });
      }
    } else if (target === 'analytics') {
      loadCockpitAnalytics();
    }
  }

  function renderDiagnosis(d) {
    const diag = d.signal_diagnosis || {};
    const el = $('ck-an-diagnosis-body');
    if (!el) return;

    const badge = diag.shield_block
      ? `<span class="text-[10px] font-bold px-1.5 py-0.5 rounded bg-amber-950 text-amber-300 border border-amber-800">${esc(diag.shield_block.code)}</span>`
      : `<span class="text-[10px] font-bold px-1.5 py-0.5 rounded bg-blue-950 text-blue-300 border border-blue-800">${esc(diag.stage_code || '--')}</span>`;

    const stepsHtml = (diag.steps || []).map((st) => `
      <div class="flex items-start gap-2 bg-dark-950 border ${st.ok ? 'border-emerald-800/70' : 'border-gray-800'} rounded p-2">
        <span class="text-xs font-bold ${st.ok ? 'text-emerald-400' : 'text-gray-500'} mt-0.5">${st.ok ? '✓' : '○'}</span>
        <div class="min-w-0 flex-1">
          <div class="text-[11px] font-bold text-gray-200">${esc(st.title)}</div>
          <div class="text-[10px] text-gray-400">${esc(st.detail)}</div>
        </div>
      </div>
    `).join('');

    const bsl = diag.nearest_bsl;
    const ssl = diag.nearest_ssl;
    const liqHtml = `
      <div class="grid grid-cols-2 gap-2 text-[11px] font-num">
        <div class="bg-dark-950 border border-gray-800 rounded p-2">
          <div class="text-[9px] text-gray-500 uppercase">En Yakın Tepe (BSL)</div>
          <div class="font-bold text-emerald-400 mt-0.5">${bsl ? esc(bsl.price) : '--'}</div>
          <div class="text-[10px] text-gray-400">${bsl ? `+${esc(bsl.distance)} (+${esc(bsl.distance_atr)} ATR)` : 'Yok'}</div>
        </div>
        <div class="bg-dark-950 border border-gray-800 rounded p-2">
          <div class="text-[9px] text-gray-500 uppercase">En Yakın Dip (SSL)</div>
          <div class="font-bold text-red-400 mt-0.5">${ssl ? esc(ssl.price) : '--'}</div>
          <div class="text-[10px] text-gray-400">${ssl ? `-${esc(ssl.distance)} (-${esc(ssl.distance_atr)} ATR)` : 'Yok'}</div>
        </div>
      </div>
    `;

    el.innerHTML = `
      <div class="flex items-center justify-between gap-2 pb-2 border-b border-gray-800/80">
        <span class="text-[11px] text-gray-300 font-semibold">${esc(diag.stage_label || 'Durum analiz ediliyor')}</span>
        ${badge}
      </div>
      <div class="text-[11px] text-blue-300 bg-blue-950/30 border border-blue-900/60 rounded p-2">${esc(diag.trigger_note || '')}</div>
      ${liqHtml}
      <div class="space-y-1.5">${stepsHtml || '<div class="text-[11px] text-gray-500">H1 bar verisi bekleniyor...</div>'}</div>
      <div class="pt-1.5 border-t border-gray-800/70 flex items-center justify-between text-[10px] text-gray-400 font-num">
        <span>Kapanmış H1 akışı</span>
        <span>Sonraki H1 kapanışı: <strong class="text-gray-200">${esc(diag.next_h1_close_min ?? '--')} dk</strong></span>
      </div>
    `;
  }

  function renderMarket(d) {
    const m = d.market_character || {};
    const el = $('ck-an-market-body');
    if (!el) return;
    if (!m.has_data) {
      el.innerHTML = '<div class="text-xs text-gray-500 py-4 text-center">Piyasa röntgeni için H1 barları bekleniyor...</div>';
      return;
    }
    const newsHtml = (m.upcoming_news || []).length
      ? (m.upcoming_news || []).map((n) => `
          <div class="flex items-center justify-between text-[10px] bg-dark-950 border border-gray-800 rounded px-2 py-1">
            <span class="text-gray-200 truncate">${esc(n.currency)} · ${esc(n.title)}</span>
            <span class="font-num text-amber-300 shrink-0 ml-2">${esc(n.impact || '')} · ${esc(n.minutes_remaining ?? '--')} dk</span>
          </div>`).join('')
      : '<div class="text-[10px] text-gray-500">Önümüzdeki 24 saatte kayıtlı kritik haber yok.</div>';

    el.innerHTML = `
      <div class="grid grid-cols-2 gap-2 text-[11px]">
        <div class="bg-dark-950 border border-gray-800 rounded p-2">
          <div class="text-[9px] text-gray-500 uppercase">Volatilite (ATR Oranı)</div>
          <div class="font-bold text-gray-100 mt-0.5">${esc(m.volatility_label)}</div>
          <div class="text-[10px] text-gray-400 font-num">${esc(m.atr_ratio)}x medyan · ATR14: ${esc(m.atr14)}</div>
        </div>
        <div class="bg-dark-950 border border-gray-800 rounded p-2">
          <div class="text-[9px] text-gray-500 uppercase">Yön Verimliliği (24s)</div>
          <div class="font-bold text-gray-100 mt-0.5">${esc(m.trend_label)}</div>
          <div class="text-[10px] text-gray-400 font-num">ER: ${esc(m.efficiency_24h)} · RSI: ${esc(m.rsi14 ?? '--')}</div>
        </div>
      </div>
      <div class="bg-dark-950 border border-gray-800 rounded p-2.5 space-y-1.5">
        <div class="flex items-center justify-between text-[10px] text-gray-400 font-num">
          <span>Son ${esc(m.bars_count)} H1 Bant Konumu</span>
          <span class="text-gray-200 font-bold">%${esc(m.range_pos_pct)}</span>
        </div>
        <div class="w-full h-1.5 bg-gray-800 rounded overflow-hidden">
          <div class="h-1.5 bg-blue-500 rounded" style="width:${Math.max(0, Math.min(100, Number(m.range_pos_pct || 0)))}%"></div>
        </div>
        <div class="flex justify-between text-[10px] text-gray-500 font-num">
          <span>Dip: ${esc(m.range_low)}</span>
          <span>${m.hmm_regime ? `HMM: ${esc(m.hmm_regime)}` : ''}</span>
          <span>Tepe: ${esc(m.range_high)}</span>
        </div>
      </div>
      <div class="space-y-1">
        <div class="text-[10px] text-gray-400 font-bold uppercase">Yaklaşan 24s Takvim</div>
        ${newsHtml}
      </div>
    `;
  }

  function renderExpectancy(d) {
    const ex = d.expectancy_profile || {};
    const base = ex.baseline_run35 || {};
    const lAll = ex.live_30d_all || {};
    const lSym = ex.live_30d_symbol || {};
    const openSym = ex.open_positions_symbol || [];
    const el = $('ck-an-expectancy-body');
    if (!el) return;

    const openHtml = openSym.length
      ? openSym.map((p) => `
          <div class="flex items-center justify-between text-[10px] bg-blue-950/30 border border-blue-900/60 rounded px-2 py-1.5 font-num">
            <span>Açık #${esc(p.id)} (${esc(p.direction)}) · ${esc(p.holding_hours)}s</span>
            <span class="${pnlCls(p.pnl)} font-bold">${fmtUsd(p.pnl)}</span>
          </div>`).join('')
      : '<div class="text-[10px] text-gray-500">Bu paritede şu an açık pozisyon yok.</div>';

    el.innerHTML = `
      <div class="grid grid-cols-2 gap-2 text-[11px] font-num">
        <div class="bg-dark-950 border border-gray-800 rounded p-2">
          <div class="text-[9px] text-gray-500 uppercase">1R Risk (%${esc(ex.risk_pct)})</div>
          <div class="text-sm font-black text-red-400 mt-0.5">-${fmtUsd(ex.risk_1r_usd).replace('+', '')}</div>
          <div class="text-[10px] text-gray-500">SL gerçekleşirse</div>
        </div>
        <div class="bg-dark-950 border border-gray-800 rounded p-2">
          <div class="text-[9px] text-gray-500 uppercase">2R Hedef (TP1)</div>
          <div class="text-sm font-black text-emerald-400 mt-0.5">${fmtUsd(ex.target_2r_usd)}</div>
          <div class="text-[10px] text-gray-500">1:2.0R tam kapanış</div>
        </div>
      </div>
      <div class="bg-dark-950 border border-gray-800 rounded p-2.5 text-[11px] space-y-1.5">
        <div class="flex items-center justify-between text-[10px] text-blue-300 font-bold">
          <span>${esc(base.label || 'Run 35 Referans')}</span>
          <span class="font-num">${esc(base.trades_count)} işlem</span>
        </div>
        <div class="grid grid-cols-3 gap-1.5 text-center font-num text-[10px]">
          <div class="bg-dark-900 rounded p-1.5 border border-gray-800/70"><div class="text-gray-500">Kazanma</div><div class="font-bold text-gray-100">%${esc(base.win_rate_pct)}</div></div>
          <div class="bg-dark-900 rounded p-1.5 border border-gray-800/70"><div class="text-gray-500">Ort. E[R]</div><div class="font-bold text-emerald-400">+${esc(base.expected_r)}R</div></div>
          <div class="bg-dark-900 rounded p-1.5 border border-gray-800/70"><div class="text-gray-500">Medyan Süre</div><div class="font-bold text-gray-100">${esc(base.median_hold_hours)}s</div></div>
        </div>
        <div class="text-[10px] text-gray-400">Beklenen sıklık: Sepet ~${esc(base.freq_basket_per_month)}/ay · Parite ~${esc(base.freq_symbol_per_month)}/ay</div>
      </div>
      <div class="bg-dark-950 border border-gray-800 rounded p-2 text-[10px] space-y-1 font-num">
        <div class="flex justify-between text-gray-300">
          <span>Canlı Son 30g (Tümü):</span>
          <span>${esc(lAll.trades_count)} işlem · WR ${lAll.win_rate_pct !== null ? '%' + esc(lAll.win_rate_pct) : '--'} · ${fmtUsd(lAll.total_pnl)}</span>
        </div>
        <div class="flex justify-between text-gray-400">
          <span>Canlı Son 30g (${esc(d.symbol)}):</span>
          <span>${esc(lSym.trades_count)} işlem · ${lSym.avg_r !== null ? esc(lSym.avg_r) + 'R' : '--'} · ${lSym.median_hold_hours !== null ? esc(lSym.median_hold_hours) + 's' : '--'}</span>
        </div>
      </div>
      ${openHtml}
    `;
  }

  function renderAutopsy(d) {
    const aut = d.day_autopsy || {};
    const ov = aut.overall || {};
    const ss = aut.symbol_summary || {};
    const trades = aut.trades || [];
    const el = $('ck-an-autopsy-body');
    if (!el) return;

    const expReasons = Object.entries(ss.signal_expire_reasons || {})
      .map(([k, v]) => `${esc(k)}: ${esc(v)}`)
      .join(' · ');

    const rowsHtml = trades.length
      ? trades.map((t) => `
          <tr class="border-t border-gray-800/70 font-num text-[11px]">
            <td class="py-1.5 pr-2 font-bold text-gray-100">${esc(t.symbol)}</td>
            <td class="py-1.5 pr-2 ${t.direction === 'BUY' ? 'text-emerald-400' : 'text-red-400'} font-bold">${esc(t.direction)}</td>
            <td class="py-1.5 pr-2 text-gray-300">${esc(t.lot_size)}</td>
            <td class="py-1.5 pr-2 text-gray-300">${t.hold_hours !== null ? esc(t.hold_hours) + 's' : 'Açık'}</td>
            <td class="py-1.5 pr-2 ${pnlCls(t.r_multiple)}">${t.r_multiple !== null ? (t.r_multiple >= 0 ? '+' : '') + esc(t.r_multiple) + 'R' : '--'}</td>
            <td class="py-1.5 pr-2 font-bold ${pnlCls(t.pnl)}">${t.pnl !== null ? fmtUsd(t.pnl) : '--'}</td>
            <td class="py-1.5 text-gray-400">${esc(t.exit_reason || t.status)}</td>
          </tr>`).join('')
      : `<tr><td colspan="7" class="py-4 text-center text-xs text-gray-500">${esc(d.day)} gününde açılan veya kapanan işlem yok.</td></tr>`;

    el.innerHTML = `
      <div class="grid grid-cols-1 md:grid-cols-2 gap-3 mb-3">
        <div class="bg-dark-950 border border-gray-800 rounded p-2.5 flex items-center justify-between text-xs">
          <div>
            <div class="text-[10px] text-gray-500 uppercase">Genel Gün (${esc(d.day)} · ${esc((d.day_boundary || '').toUpperCase())})</div>
            <div class="font-num font-bold text-gray-200 mt-0.5">${esc(ov.trades_closed)} kapandı (${esc(ov.win_count)}K/${esc(ov.loss_count)}Z) · ${esc(ov.signals_total)} sinyal</div>
          </div>
          <div class="text-base font-black font-num ${pnlCls(ov.realized_net)}">${fmtUsd(ov.realized_net)}</div>
        </div>
        <div class="bg-dark-950 border border-gray-800 rounded p-2.5 flex items-center justify-between text-xs">
          <div>
            <div class="text-[10px] text-gray-500 uppercase">${esc(ss.symbol)} Özeti</div>
            <div class="font-num font-bold text-gray-200 mt-0.5">${esc(ss.trades_closed)} kapandı · ${esc(ss.signals_total)} sinyal${expReasons ? ' · ' + expReasons : ''}</div>
          </div>
          <div class="text-base font-black font-num ${pnlCls(ss.realized_net)}">${fmtUsd(ss.realized_net)}</div>
        </div>
      </div>
      <div class="overflow-x-auto">
        <table class="w-full text-left border-collapse">
          <thead>
            <tr class="text-[10px] uppercase text-gray-500 border-b border-gray-800">
              <th class="py-1.5 pr-2">Parite</th><th class="py-1.5 pr-2">Yön</th><th class="py-1.5 pr-2">Lot</th>
              <th class="py-1.5 pr-2">Süre</th><th class="py-1.5 pr-2">R</th><th class="py-1.5 pr-2">PnL</th><th class="py-1.5">Çıkış</th>
            </tr>
          </thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </div>
    `;
  }

  async function loadCockpitAnalytics(dayOverride) {
    const sym = typeof currentSymbol !== 'undefined' && currentSymbol ? currentSymbol : 'EURUSD';
    const dayToUse = dayOverride !== undefined ? dayOverride : selectedAnalyticsDay;
    const qs = new URLSearchParams({ symbol: sym });
    if (dayToUse) qs.set('day', dayToUse);

    try {
      const res = await fetch(`/api/v1/cockpit/analytics?${qs.toString()}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const d = await res.json();
      lastAnalyticsToday = d.today;
      selectedAnalyticsDay = d.is_today ? null : d.day;

      const symEl = $('ck-an-symbol');
      if (symEl) symEl.innerText = d.symbol;

      const dp = $('ck-an-date-picker');
      if (dp) {
        dp.max = d.today;
        dp.value = d.day;
      }
      const nextBtn = $('ck-an-next-btn');
      if (nextBtn) {
        nextBtn.disabled = !d.can_go_next;
        nextBtn.classList.toggle('opacity-40', !d.can_go_next);
        nextBtn.classList.toggle('cursor-not-allowed', !d.can_go_next);
      }
      const todayBtn = $('ck-an-today-btn');
      if (todayBtn) todayBtn.classList.toggle('hidden', !!d.is_today);

      renderDiagnosis(d);
      renderMarket(d);
      renderExpectancy(d);
      renderAutopsy(d);
    } catch (e) {
      console.error('Cockpit analytics error:', e);
    }
  }

  function shiftCockpitAnalyticsDay(deltaDays) {
    const dp = $('ck-an-date-picker');
    const base = (dp && dp.value) || selectedAnalyticsDay || lastAnalyticsToday;
    if (!base) return;
    const dt = new Date(`${base}T00:00:00Z`);
    dt.setUTCDate(dt.getUTCDate() + deltaDays);
    const nextStr = dt.toISOString().slice(0, 10);
    if (lastAnalyticsToday && nextStr > lastAnalyticsToday) return;
    selectedAnalyticsDay = nextStr === lastAnalyticsToday ? null : nextStr;
    loadCockpitAnalytics(nextStr);
  }

  function onCockpitAnalyticsDateChange(val) {
    if (!val) return;
    if (lastAnalyticsToday && val > lastAnalyticsToday) val = lastAnalyticsToday;
    selectedAnalyticsDay = val === lastAnalyticsToday ? null : val;
    loadCockpitAnalytics(val);
  }

  function resetCockpitAnalyticsToday() {
    selectedAnalyticsDay = null;
    loadCockpitAnalytics(null);
  }

  window.switchCockpitSubtab = switchCockpitSubtab;
  window.loadCockpitAnalytics = loadCockpitAnalytics;
  window.shiftCockpitAnalyticsDay = shiftCockpitAnalyticsDay;
  window.onCockpitAnalyticsDateChange = onCockpitAnalyticsDateChange;
  window.resetCockpitAnalyticsToday = resetCockpitAnalyticsToday;
  window.isCockpitAnalyticsViewingToday = () => selectedAnalyticsDay === null;
})();
```

---

### Task 5: Wire Subtabs & Script into `ui/index.html` + UI Contract Tests

**Objective:** Add the `"Canlı Durum"` / `"Analizler"` subtab bar below `<!-- Metric Cards -->`, wrap `<!-- Kokpit Ana Grid ... -->` inside `#cockpit-subtab-live`, add `#cockpit-subtab-analytics`, protect chart resizing when hidden, and verify with automated DOM tests.

**Files:**
- Modify: `ui/index.html` (anchors below)
- Modify: `tests/test_cockpit_analytics.py`

**Step 1: Add failing UI contract test to `tests/test_cockpit_analytics.py`**

```python
def test_cockpit_subtabs_preserve_metric_cards_and_chart_resize():
    html = Path("ui/index.html").read_text(encoding="utf-8")
    js = Path("ui/cockpit_analytics.js").read_text(encoding="utf-8")

    # Metric Cards untouched (still 4 cards in lg:grid-cols-4)
    mc_block = html.split("<!-- Metric Cards -->", 1)[1].split("<!-- Kokpit Alt Sekmeleri -->", 1)[0]
    assert 'grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3' in mc_block
    for req_id in ("card-symbol", "score-badge", "smt-badge", "calendar-guard"):
        assert f'id="{req_id}"' in mc_block

    # Subtab wrappers & Analizler controls
    for req_id in (
        "cockpit-subtabs",
        "ck-subtab-btn-live",
        "ck-subtab-btn-analytics",
        "cockpit-subtab-live",
        "cockpit-subtab-analytics",
        "ck-an-symbol",
        "ck-an-prev-btn",
        "ck-an-date-picker",
        "ck-an-next-btn",
        "ck-an-today-btn",
        "ck-an-diagnosis-body",
        "ck-an-market-body",
        "ck-an-expectancy-body",
        "ck-an-autopsy-body",
    ):
        assert f'id="{req_id}"' in html, req_id

    assert "Canlı Durum" in html and "Analizler" in html
    assert '<script src="/static/cockpit_analytics.js"></script>' in html
    assert "activeCockpitSubtab === 'live'" in html
    assert "function switchCockpitSubtab" in js
    assert "/api/v1/cockpit/analytics" in js
    assert html.count("<div") == html.count("</div>")
```

**Step 2: Run test to verify failure**
```bash
PYTHONPATH=. .venv/bin/pytest tests/test_cockpit_analytics.py::test_cockpit_subtabs_preserve_metric_cards_and_chart_resize -v
```
Expected: `FAIL`.

**Step 3: Apply anchor-based edits to `ui/index.html`**

1. **Anchor A — right before `<!-- Kokpit Ana Grid: Sol 2 Kolon` (`ui/index.html:193`):**
   Insert the subtab bar and open `#cockpit-subtab-live`:

```html
    <!-- Kokpit Alt Sekmeleri -->
    <div id="cockpit-subtabs" class="flex flex-wrap items-center justify-between gap-2 bg-dark-900 border border-gray-800 rounded p-1.5 shadow">
      <div class="flex items-center gap-1">
        <button id="ck-subtab-btn-live" type="button" onclick="switchCockpitSubtab('live')" class="px-3 py-1.5 rounded text-xs font-bold bg-blue-600 text-white transition">Canlı Durum</button>
        <button id="ck-subtab-btn-analytics" type="button" onclick="switchCockpitSubtab('analytics')" class="px-3 py-1.5 rounded text-xs font-semibold text-gray-400 hover:text-white transition">Analizler</button>
      </div>
      <span class="text-[11px] text-gray-400 px-2 hidden sm:inline">Canlı grafik &amp; emirler / Strateji &amp; piyasa öngörüsü</span>
    </div>

    <div id="cockpit-subtab-live">
```

2. **Anchor B — closing `</div>` of `#cockpit-positions-panel` grid (`ui/index.html:389-390`, right before `<!-- SEKME 1.5: İŞLEMLER & SİNYALLER MASASI`):**
   Close `#cockpit-subtab-live` and add `#cockpit-subtab-analytics`:

```html
    </div>
    </div><!-- /#cockpit-subtab-live -->

    <div id="cockpit-subtab-analytics" class="hidden space-y-4">
      <div class="bg-dark-900 border border-gray-800 rounded p-3 flex flex-wrap items-center justify-between gap-3 shadow-xl">
        <div class="flex items-center gap-2">
          <span class="text-xs font-bold text-gray-200 uppercase tracking-wider">Strateji &amp; Piyasa Analizi</span>
          <span id="ck-an-symbol" class="text-xs font-black text-blue-400 bg-blue-950 border border-blue-800 px-2 py-0.5 rounded font-num">EURUSD</span>
        </div>
        <div class="flex flex-wrap items-center gap-1.5 text-xs">
          <button id="ck-an-prev-btn" type="button" onclick="shiftCockpitAnalyticsDay(-1)" class="px-2 py-1 rounded bg-dark-950 hover:bg-gray-800 border border-gray-800 text-gray-200 font-bold" title="Önceki gün">◀</button>
          <input id="ck-an-date-picker" type="date" onchange="onCockpitAnalyticsDateChange(this.value)" style="color-scheme: dark;" class="bg-dark-950 border border-gray-800 rounded px-2 py-1 text-gray-200 font-num text-xs" />
          <button id="ck-an-next-btn" type="button" onclick="shiftCockpitAnalyticsDay(1)" class="px-2 py-1 rounded bg-dark-950 hover:bg-gray-800 border border-gray-800 text-gray-200 font-bold" title="Sonraki gün">▶</button>
          <button id="ck-an-today-btn" type="button" onclick="resetCockpitAnalyticsToday()" class="hidden px-2 py-1 rounded bg-blue-950 hover:bg-blue-900 border border-blue-800 text-blue-300 font-bold">Bugün</button>
          <button id="ck-an-refresh-btn" type="button" onclick="loadCockpitAnalytics()" class="px-2.5 py-1 rounded bg-dark-950 hover:bg-gray-800 border border-gray-800 text-gray-300">Yenile</button>
        </div>
      </div>

      <div class="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div class="bg-dark-900 border border-gray-800 rounded p-3 shadow-xl space-y-2.5">
          <div class="text-xs font-bold text-gray-200 border-b border-gray-800 pb-2">🎯 Sinyal &amp; Tetik Teşhisi</div>
          <div id="ck-an-diagnosis-body" class="space-y-2 text-xs">Yükleniyor...</div>
        </div>
        <div class="bg-dark-900 border border-gray-800 rounded p-3 shadow-xl space-y-2.5">
          <div class="text-xs font-bold text-gray-200 border-b border-gray-800 pb-2">🌡️ Dönem &amp; Piyasa Karakteri</div>
          <div id="ck-an-market-body" class="space-y-2 text-xs">Yükleniyor...</div>
        </div>
        <div class="bg-dark-900 border border-gray-800 rounded p-3 shadow-xl space-y-2.5">
          <div class="text-xs font-bold text-gray-200 border-b border-gray-800 pb-2">⚖️ Risk, Getiri &amp; Süre Profili</div>
          <div id="ck-an-expectancy-body" class="space-y-2 text-xs">Yükleniyor...</div>
        </div>
      </div>

      <div class="bg-dark-900 border border-gray-800 rounded p-3 shadow-xl space-y-2.5">
        <div class="text-xs font-bold text-gray-200 border-b border-gray-800 pb-2">📅 Seçili Günün Otopsisi</div>
        <div id="ck-an-autopsy-body" class="text-xs">Yükleniyor...</div>
      </div>
    </div>
```

3. **Anchor C — JS resize guard (`switchTab` & `initChart`):**
   - In `switchTab(tab)`: change `if (tab === 'cockpit' && chart)` → `if (tab === 'cockpit' && chart && window.activeCockpitSubtab === 'live')`
   - In `window.addEventListener('resize', ...)`: change `if (chart && activeTab === 'cockpit')` → `if (chart && activeTab === 'cockpit' && window.activeCockpitSubtab === 'live')`

4. **Anchor D — Symbol switch, WS `signals_tick`, `startApp()`, and script tag:**
   - In `selectSymbol(sym)`: add `if (window.loadCockpitAnalytics && window.activeCockpitSubtab === 'analytics') loadCockpitAnalytics();`
   - In `signals_tick`: add `if (activeTab === 'cockpit' && window.activeCockpitSubtab === 'analytics' && window.isCockpitAnalyticsViewingToday && window.isCockpitAnalyticsViewingToday() && window.loadCockpitAnalytics) loadCockpitAnalytics();`
   - In `startApp()`: add `if (window.loadCockpitAnalytics) loadCockpitAnalytics();` and refresh every 15s when `activeTab === 'cockpit' && window.activeCockpitSubtab === 'analytics' && window.isCockpitAnalyticsViewingToday()`
   - Before `</body>`: add `<script src="/static/cockpit_analytics.js"></script>` right after `<script src="/static/bt.js"></script>`.

**Step 4: Run all UI & analytics tests**
```bash
PYTHONPATH=. .venv/bin/pytest tests/test_cockpit_analytics.py tests/test_ui_sidebar.py tests/test_ui_strategy_page.py tests/test_ui_strategy_accordion.py tests/test_ui_audit_panel.py tests/test_market_calendar_api.py -v
```
Expected: All pass, `<div` count equals `</div>` count.

---

### Task 6: Full Suite, Live Server + Headless Chromium Verification & Vault Sync

**Step 1: Full pytest suite**
```bash
PYTHONPATH=. .venv/bin/pytest tests/ --ignore=tests/backtest -q
```
Expected: `408 passed` (404 baseline + 4 new tests).

**Step 2: Restart uvicorn and probe live API + Chromium DOM**
```bash
ps aux | grep [u]vicorn   # kill PID; run_server.sh respawns in ~3s
curl -s "http://127.0.0.1:8000/api/v1/cockpit/analytics?day=2026-11-30&symbol=XAUUSD" | head -c 500
/opt/data/bin/chromium --headless=new --no-sandbox --disable-gpu --virtual-time-budget=3000 --dump-dom http://127.0.0.1:8000/ | grep -c 'cockpit-subtab-analytics'
```
Also verify via CDP script at `1440px` desktop and `390px` mobile:
- Clicking `#ck-subtab-btn-analytics` renders diagnosis, market character, expectancy, and day autopsy with `scrollWidth <= clientWidth`.
- Clicking `#ck-subtab-btn-live` restores `#chart-container` canvas width `> 0`.

**Step 3: Sync Obsidian Vault**
- Create `vault/04_Gelisme_ve_Hafiza/Kokpit_Analizler_Sekmesi_2026-12-01.md`
- Add wikilink to `vault/00_Index.md`
- Update `vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md` (`toplam_test` + table row)

---

## 4. Risks, Tradeoffs & Decisions

| Konu | Seçenekler | Önerilen Varsayılan | Risk / Not |
|---|---|---|---|
| **1. Chart gizliyken resize** | (A) Korumasız `applyOptions` / (B) `activeCockpitSubtab === 'live'` koruması + dönüşte resize | **(B) Korumalı resize** | Gizli sekmede `clientWidth=0` grafiği çökertir; korumayla tamamen önlenir. |
| **2. Geçmiş gün piyasa barları** | (A) Tarihsel günde canlı bar kullanmak / (B) Tarihsel günde yalnızca `day_autopsy` (gerçekleşen işlemler & sinyaller) tarihli, teşhis kartının güncel H1 durumu göstermesi (net etiketli) | **(B) Etiketli ayrım** | Biquote H1 penceresi ~7 gün olduğu için 2 hafta önceki barları gösteremez; net ayrım yanıltmayı önler. |
| **3. JS modül ayrımı** | (A) `ui/index.html` içine gömme / (B) `ui/cockpit_analytics.js` | **(B) `ui/cockpit_analytics.js`** | `ui/index.html` başka oturum tarafından da düzenleniyor; ayrı dosya çakışma riskini azaltır. |
