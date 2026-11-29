"""Tek karar zinciri (INVARIANT 8): sabitler, iz satırları, huni ve endpoint."""
import asyncio
import gzip as _gz
import json as _json
from datetime import datetime, timezone

from src.common.clock import SimClock
from src.execution import decision_chain as chain
from src.execution.autopilot_engine import AutopilotEngine
from src.storage.db_manager import DatabaseManager

from helpers_ap import FakeScreener, cand, open_trade

NOW = datetime(2026, 11, 25, 10, 5, tzinfo=timezone.utc)   # Çarşamba, piyasa açık
PX = {"GBPUSD": 1.31, "EURUSD": 1.10, "XAUUSD": 3500.0, "USDJPY": 150.0, "NAS100": 20000.0, "AUDUSD": 0.65}


class _News:
    guard = None

    def __init__(self):
        self.block = None

    def blocks_new_trade(self, symbol, now=None):
        return self.block

    def is_stale(self, now=None):
        return False

    def holidays(self):
        return {}


def make(tmp_path):
    clock = SimClock(NOW)
    db = DatabaseManager(sqlite_path=str(tmp_path / "s.db"), duckdb_path=str(tmp_path / "a.duckdb"), clock=clock)
    eng = AutopilotEngine(db=db, screener=FakeScreener(), news_service=_News(), clock=clock,
                          price_source=lambda s: PX.get(s.upper()), rollover_fn=lambda dt: False)
    return eng, db


def c(sym="GBPUSD", **kw):
    p = PX[sym]
    kw.setdefault("atr14", p * 0.002)
    return cand(sym, price=p, bar_time=NOW.replace(minute=0).isoformat(), updated_at=NOW.isoformat(), **kw)


def run(eng, cands):
    eng.screener.next_candidates = cands
    return asyncio.run(eng.run_cycle())


# ---------- sabitler ----------

def test_stage_order_and_reason_map():
    assert [s["id"] for s in chain.STAGES] == ["data", "bias", "zone", "entry", "shields", "signal", "risk", "order"]
    for code, (stage, lbl) in chain.REASONS.items():
        assert stage in chain.STAGE_INDEX and lbl, code
    assert chain.stage_of("BILINMEYEN_KOD") == "shields" and chain.label("BILINMEYEN_KOD") == "BILINMEYEN_KOD"


def test_base_code_and_qualifies():
    assert chain.base_code(cand(price=0.0)) == "NO_DATA"
    assert chain.base_code(cand(setup="NONE", block="NO_BIAS")) == "NO_BIAS"
    assert chain.base_code(cand(block="WAIT_ZONE")) == "WAIT_ZONE"
    assert chain.qualifies(cand()) and not chain.qualifies(cand(block="WAIT_ZONE"))
    assert not chain.qualifies(cand(sl=None))


def test_entry_zone_and_r_band():
    from src.smc import v2 as smc
    x = cand(price=1.31, fvg_bottom=1.3090, fvg_top=1.3110, sl=1.3080, atr14=0.0010)
    assert chain.in_entry_zone(x, 1.3100) and not chain.in_entry_zone(x, 1.3111)
    assert chain.r_in_band(x, 1.3100, smc.DEFAULT)                        # R = 2 ATR
    assert not chain.r_in_band(x.model_copy(update={"sl": 1.3050}), 1.3100, smc.DEFAULT)   # 5 ATR
    assert chain.lot_size("XAUUSD") == 0.50 and chain.lot_size("GBPUSD") == 1.0


def test_trace_row_shape():
    row = chain.trace_row(cand(score=80, reason="A; B", bar_time="2026-11-27T10:00:00+00:00"), "ZONE_USED")
    assert row == {"symbol": "GBPUSD", "bar_time": "2026-11-27T10:00:00+00:00", "score": 80, "setup": "BUY",
                   "stage": "shields", "code": "ZONE_USED", "reasons": ["A", "B"]}
    assert chain.trace_row(cand(), "HOLIDAY", "ABD Şükran")["detail"] == "ABD Şükran"


# ---------- ortak kalkan / kilit ----------

def test_entry_shield_block_codes(tmp_path):
    eng, _ = make(tmp_path)
    assert eng.entry_shield_block("GBPUSD", NOW) is None
    eng.news_service.block = "NEWS_BLACKOUT"
    assert eng.entry_shield_block("GBPUSD", NOW) == ("NEWS_BLACKOUT", None)
    eng.news_service.block = None
    eng.set_symbol_cooldown("GBPUSD", 30)
    assert eng.entry_shield_block("GBPUSD", NOW) == ("COOLDOWN", None)


def test_risk_lock_block_order(tmp_path):
    eng, _ = make(tmp_path)
    assert eng.risk_lock_block("GBPUSD", set(), 0, False) is None
    assert eng.risk_lock_block("GBPUSD", {"GBPUSD"}, 1, True) == "SYMBOL_OPEN"
    assert eng.risk_lock_block("GBPUSD", set(), 0, True) == "CIRCUIT"
    assert eng.risk_lock_block("GBPUSD", set(), 5, False) == "MAX_POSITIONS"
    eng.toggle_autopilot(False)
    assert eng.risk_lock_block("GBPUSD", set(), 0, False) == "AUTOPILOT_OFF"
    assert eng.risk_lock_block("GBPUSD", set(), 0, False, manual=True) is None


# ---------- döngü izi ----------

def test_trace_no_zone_and_opened(tmp_path):
    eng, db = make(tmp_path)
    res = run(eng, [c("GBPUSD", setup="NONE", block="NO_ZONE", score=25), c("EURUSD")])
    codes = {r["symbol"]: (r["stage"], r["code"]) for r in res["trace"]}
    assert codes == {"GBPUSD": ("zone", "NO_ZONE"), "EURUSD": ("order", "OPENED")}
    assert res["trades_opened"] == 1 and res["blocked"] == []


def test_live_price_outside_fvg_waits(tmp_path):
    eng, db = make(tmp_path)
    res = run(eng, [c("GBPUSD", fvg_bottom=1.3200, fvg_top=1.3210)])          # canlı 1.31 FVG dışında
    assert res["trace"][0]["code"] == "WAIT_ZONE" and res["signals_created"] == 0 and res["blocked"] == []


def test_r_band_with_live_price(tmp_path):
    eng, db = make(tmp_path)
    res = run(eng, [c("GBPUSD", sl=1.2900, atr14=0.0010)])                    # R = 20 ATR
    assert res["trace"][0]["code"] == "R_BAND" and res["signals_created"] == 0


def test_structural_sl_and_2r_tp(tmp_path):
    eng, db = make(tmp_path)
    run(eng, [c("GBPUSD", sl=1.3050, atr14=0.0030)])
    t = db.get_open_trades()[0]
    assert abs(t["stop_loss"] - 1.3050) < 1e-9 and abs(t["take_profit"] - (1.31 + 2 * 0.005)) < 1e-9
    assert t["lot_size"] == 1.0


def test_trace_silent_blocks_now_named_but_blocked_list_unchanged(tmp_path):
    eng, db = make(tmp_path)
    open_trade(db, symbol="GBPUSD")
    eng.set_symbol_cooldown("EURUSD", 30)
    res = run(eng, [c("GBPUSD"), c("EURUSD")])
    codes = {r["symbol"]: r["code"] for r in res["trace"]}
    assert codes == {"GBPUSD": "SYMBOL_OPEN", "EURUSD": "COOLDOWN"}
    assert res["blocked"] == []          # eski davranış: bu ikisi blocked listesine yazılmazdı


def test_trace_autopilot_off_records_signal(tmp_path):
    eng, db = make(tmp_path)
    eng.toggle_autopilot(False)
    res = run(eng, [c("GBPUSD")])
    assert res["trace"][0]["code"] == "AUTOPILOT_OFF" and res["signals_created"] == 1
    assert db.get_open_trades() == []


def test_trace_circuit_locked_early_return(tmp_path, monkeypatch):
    eng, db = make(tmp_path)
    from src.common.settings_schema import CircuitBreakerConfig
    eng.circuit_cfg = CircuitBreakerConfig(generate_signals_when_locked=False)
    real = eng.get_operations_summary

    def locked_summary():
        s = real()
        s.daily_circuit_breaker_active = True
        return s
    monkeypatch.setattr(eng, "get_operations_summary", locked_summary)
    res = run(eng, [c("GBPUSD"), c("EURUSD", score=0, setup="NONE", block="NO_BIAS")])
    assert res["status"] == "circuit_breaker_active"
    assert [r["code"] for r in res["trace"]] == ["CIRCUIT_LOCKED", "NO_BIAS"]


def test_trade_links_to_existing_signal_uid(tmp_path):
    eng, db = make(tmp_path)
    eng.toggle_autopilot(False)
    run(eng, [c("GBPUSD")])                       # sinyal ACTIVE kalır
    eng.toggle_autopilot(True)
    run(eng, [c("GBPUSD")])                       # record_signal aynı ACTIVE sinyali döndürür
    sig = db.get_signals(limit=5)[0]
    trade = db.get_open_trades()[0]
    assert trade["signal_uid"] == sig["signal_uid"] and sig["status"] == "EXECUTED"


def test_max_positions_counts_trades_opened_in_same_cycle(tmp_path):
    eng, db = make(tmp_path)
    for s in ("USDJPY", "NAS100", "XAUUSD", "AUDUSD"):   # SL/TP canlı fiyattan uzak: kapanmazlar
        p = PX[s]
        open_trade(db, symbol=s, entry=p, sl=round(p * 0.9, 5), tp=round(p * 1.1, 5))
    res = run(eng, [c("GBPUSD"), c("EURUSD")])
    assert res["trades_opened"] == 1
    assert [r["code"] for r in res["trace"]] == ["OPENED", "MAX_POSITIONS"]


def test_cycle_feeds_pipeline_stats(tmp_path):
    eng, db = make(tmp_path)
    run(eng, [c("GBPUSD", setup="NONE", block="NO_ZONE", score=25), c("EURUSD")])
    snap = eng.pipeline_snapshot()
    assert snap["funnel"]["bars"] == 2
    assert {r["symbol"]: r["code"] for r in snap["symbols"]} == {"GBPUSD": "NO_ZONE", "EURUSD": "OPENED"}


# ---------- günlük huni ----------

def _row(sym, bar, code):
    return {"symbol": sym, "bar_time": bar, "score": 80, "setup": "BUY", "stage": chain.stage_of(code),
            "code": code, "reasons": []}


def test_funnel_keeps_furthest_stage_per_bar():
    st = chain.PipelineStats()
    st.add([_row("GBPUSD", "b1", "NO_ZONE"), _row("EURUSD", "b1", "ZONE_USED")], NOW, "2026-11-25")
    st.add([_row("GBPUSD", "b1", "OPENED"), _row("EURUSD", "b1", "NO_ZONE")], NOW, "2026-11-25")
    f = st.funnel()
    assert f["bars"] == 2
    by = {s["id"]: s for s in f["stages"]}
    assert by["data"]["entered"] == 2 and by["shields"]["entered"] == 2
    assert by["shields"]["stopped"] == 1 and by["shields"]["reasons"][0]["code"] == "ZONE_USED"
    assert by["order"]["entered"] == 1 and by["order"]["stopped"] == 0
    assert {r["symbol"]: r["code"] for r in st.symbols()} == {"GBPUSD": "OPENED", "EURUSD": "NO_ZONE"}


def test_funnel_resets_on_new_day():
    st = chain.PipelineStats()
    st.add([_row("GBPUSD", "b1", "NO_ZONE")], NOW, "2026-11-25")
    st.add([_row("GBPUSD", "b2", "NO_ZONE")], NOW, "2026-11-26")
    assert st.funnel()["bars"] == 1 and st.funnel()["day"] == "2026-11-26"


def test_load_from_journal_filters_day_and_tolerates_truncation(tmp_path):
    p = tmp_path / "2026-11-25.jsonl.gz"
    with _gz.open(p, "wt", encoding="utf-8") as f:
        f.write(_json.dumps({"ts": "2026-11-24T20:00:00+00:00", "result": {"trace": [_row("GBPUSD", "old", "OPENED")]}}) + "\n")
        f.write(_json.dumps({"ts": "2026-11-25T10:00:00+00:00", "result": {"trace": [_row("GBPUSD", "b1", "OPENED")]}}) + "\n")
        f.write(_json.dumps({"ts": "2026-11-25T10:01:00+00:00", "result": {"status": "busy"}}) + "\n")
    with open(p, "ab") as f:
        f.write(b"\x1f\x8b\x08\x00yarim")          # yarım yazılmış gzip üyesi
    st = chain.PipelineStats()
    st.load_from_journal(datetime(2026, 11, 24, 21, 0, tzinfo=timezone.utc), "2026-11-25", tmp_path)
    assert st.loaded and st.funnel()["bars"] == 1


# ---------- sayfa verisi ----------

def test_changelog_valid_and_sorted():
    items = chain.load_changelog()
    assert items, "strategy_changelog.json boş olamaz"
    for it in items:
        assert all(it.get(k) for k in chain.REQUIRED_CHANGE_KEYS), it
    assert [i["date"] for i in items] == sorted([i["date"] for i in items], reverse=True)


def test_stages_with_rules_reflect_code(tmp_path):
    eng, _ = make(tmp_path)
    st = chain.stages_with_rules(eng.chain_params())
    assert [s["id"] for s in st] == [s["id"] for s in chain.STAGES]
    rule = {s["id"]: s["rule"] for s in st}
    assert "Order Block zorunlu" in rule["zone"] and "FVG ≥ 0.3 ATR" in rule["zone"] and "48 H1" in rule["zone"]
    assert "SL: OB uzak kenarı ± 0.1 ATR" in rule["entry"] and "0.5–3 ATR" in rule["entry"]
    assert "Hedef 2R" in rule["signal"] and "swing 2+2" in rule["bias"]


def test_recent_decisions_joins_trade_by_uid():
    sigs = [{"created_at": "t", "symbol": "GBPUSD", "direction": "BUY", "score": 80, "reason": "A; B",
             "entry_price": 1.31, "stop_loss": 1.308, "take_profit_1": 1.314, "status": "EXPIRED",
             "invalidation_reason": "TTL_EXPIRED", "signal_uid": "#U1"},
            {"created_at": "t", "symbol": "EURUSD", "direction": "SELL", "score": 76, "reason": "",
             "entry_price": 1.1, "stop_loss": 1.102, "take_profit_1": 1.096, "status": "EXECUTED",
             "invalidation_reason": None, "signal_uid": "#U2"}]
    trades = [{"id": 7, "signal_uid": "#U2", "status": "CLOSED", "exit_reason": "TP", "pnl": 400.0}]
    out = chain.recent_decisions(sigs, trades, {"TTL_EXPIRED": "Süre doldu"})
    assert out[0]["invalidation_label"] == "Süre doldu" and out[0]["trade"] is None
    assert out[0]["reasons"] == ["A", "B"]
    assert out[1]["trade"] == {"id": 7, "status": "CLOSED", "exit_reason": "TP", "pnl": 400.0}
