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
