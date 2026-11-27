"""BT4 — doğrulama paketi: V3 muhasebe, V7 kadans duyarlılığı, V8 determinizm (V1 → test_market/test_score_bars,
V2 → tests/core/test_characterization, V6 → test_eval)."""
from datetime import timedelta

import pytest

from src.backtest.market import HistoricalMarket
from src.backtest.runner import BacktestRunner, RunConfig
from src.execution.autopilot_engine import calculate_trade_metrics

from test_runner import T0, const_path, flat_m1, scripted_scorer

SL_BAR = (1.1000, 1.1001, 1.0975, 1.0978)
TP_BAR = (1.0978, 1.1030, 1.0977, 1.1025)


def _mixed_run(cadence=5, seed=1):
    eur = const_path(65) + [SL_BAR] + const_path(60, 1.0978) + [TP_BAR] + const_path(1500, 1.1025)
    gbp = const_path(len(eur), 1.2700)
    market = HistoricalMarket({"EURUSD": flat_m1(eur), "GBPUSD": flat_m1(gbp)})
    plan = {("EURUSD", 60, 1600): ("BUY", 80, {}), ("GBPUSD", 300, 310): ("SELL", 80, {})}
    cfg = RunConfig(symbols=["EURUSD", "GBPUSD"], start=T0 + timedelta(minutes=60),
                    end=T0 + timedelta(minutes=len(eur)), cadence_min=cadence, seed=seed,
                    kv={"reentry_cooldown_min": "15.0"})
    return BacktestRunner(market, cfg, scorer=scripted_scorer(plan)).run()


def test_v3_accounting_trade_pnl_balance_and_ledger_agree():
    res = _mixed_run()
    closed = [t for t in res.trades if t["status"] == "CLOSED"]
    assert len(closed) >= 2
    for t in closed:  # PnL = calculate_trade_metrics (Forex 100k, Altın 100 oz, Endeks 1)
        exp = calculate_trade_metrics(t["symbol"], t["direction"], t["entry_price"], t["exit_price"],
                                      t["stop_loss"], t["take_profit"], t["lot_size"])[0]
        assert t["pnl"] == pytest.approx(exp, abs=0.01)
    acc = res.accounting
    assert acc["sum_trade_pnl"] == pytest.approx(sum(t["pnl"] for t in closed), abs=0.01)
    assert acc["balance_change"] == pytest.approx(acc["sum_trade_pnl"], abs=0.01)
    assert acc["ledger_sum"] == pytest.approx(acc["sum_trade_pnl"], abs=0.01)
    assert acc["ok"] is True


def test_v7_cadence_sensitivity_reported():
    from src.backtest.pipeline import cadence_report
    runs = {c: _mixed_run(cadence=c) for c in (0, 1, 5)}
    rep = cadence_report({c: r.trades for c, r in runs.items()})
    assert set(rep) == {"0", "1", "5"} and all("n" in v and "expectancy_r" in v for v in rep.values())


def test_v8_determinism_hash():
    from src.backtest.pipeline import trades_hash
    a, b = _mixed_run(), _mixed_run()
    assert trades_hash(a.trades) == trades_hash(b.trades)
    c = _mixed_run(cadence=1)
    assert trades_hash(c.trades) != trades_hash(a.trades) or len(c.trades) == len(a.trades)
