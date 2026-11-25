import pytest
from src.execution.autopilot_engine import calculate_trade_metrics


def test_forex_pnl_calculation():
    # 1.0 standard lot of GBPUSD
    # Entry: 1.31164, Current: 1.31184 (+2 pips)
    # SL: 1.30964 (20 pips risk), TP1: 1.31564 (40 pips target)
    pnl, tp_val, sl_risk, dist_tp, dist_sl, pip_size = calculate_trade_metrics(
        symbol="GBPUSD",
        direction="BUY",
        entry=1.31164,
        curr_price=1.31184,
        sl=1.30964,
        tp=1.31564,
        lot=1.0
    )
    # 2 pips = 0.00020 * 100,000 = $20.00
    assert pnl == 20.0
    # 40 pips target = 0.00400 * 100,000 = $400.00
    assert tp_val == 400.0
    # 20 pips risk = 0.00200 * 100,000 = $200.00
    assert sl_risk == 200.0
    assert dist_tp == 38.0
    assert dist_sl == 22.0
    assert pip_size == 0.0001


def test_gold_pnl_calculation():
    # 0.5 lot of XAUUSD (Gold: 1 lot = 100 oz -> 0.5 lot = 50 oz)
    # SELL Entry: 3560.00, Current: 3557.00 ($3.00 profit)
    # SL: 3566.00 ($6.00 risk), TP: 3548.00 ($12.00 target)
    pnl, tp_val, sl_risk, dist_tp, dist_sl, pip_size = calculate_trade_metrics(
        symbol="XAUUSD",
        direction="SELL",
        entry=3560.00,
        curr_price=3557.00,
        sl=3566.00,
        tp=3548.00,
        lot=0.5
    )
    # $3.00 * 50 oz = $150.00
    assert pnl == 150.0
    # $12.00 * 50 oz = $600.00
    assert tp_val == 600.0
    # $6.00 * 50 oz = $300.00
    assert sl_risk == 300.0
    assert dist_tp == 90.0
    assert dist_sl == 90.0
    assert pip_size == 0.1


def test_nas100_pnl_calculation():
    # 1.0 lot of NAS100 (Index CFD: 1 point = $1 per lot)
    # SELL Entry: 26220.00, Current: 26270.00 (-50 points loss)
    # SL: 26270.00, TP: 26120.00
    pnl, tp_val, sl_risk, dist_tp, dist_sl, pip_size = calculate_trade_metrics(
        symbol="NAS100",
        direction="SELL",
        entry=26220.00,
        curr_price=26270.00,
        sl=26270.00,
        tp=26120.00,
        lot=1.0
    )
    # -50 points * 1.0 = -$50.00 (NOT -$5,000!)
    assert pnl == -50.0
    assert tp_val == 100.0
    assert sl_risk == 50.0
    assert dist_tp == 150.0
    assert dist_sl == 0.0
    assert pip_size == 1.0
