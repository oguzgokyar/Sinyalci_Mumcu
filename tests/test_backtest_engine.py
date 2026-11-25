import pytest
from datetime import datetime, timezone, timedelta
from src.common.types import OHLCVBar, TimeFrame
from src.execution.backtest_engine import BacktestEngine, BacktestConfig


def test_backtest_engine_simulation():
    # Generate 100 synthetic trending bars
    bars = []
    base_time = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
    base_price = 1.0800

    for i in range(120):
        # Create subtle wave oscillations with upward drift
        wave = (i % 10) * 0.0006
        p = base_price + (i * 0.0003) + wave
        bars.append(OHLCVBar(
            symbol="EURUSD",
            timeframe=TimeFrame.H1,
            timestamp=base_time + timedelta(hours=i),
            open=p,
            high=p + 0.0012,
            low=p - 0.0004,
            close=p + 0.0008,
            volume=500.0 + (i * 10)
        ))

    engine = BacktestEngine(BacktestConfig(
        symbol="EURUSD",
        initial_balance=10000.0,
        risk_pct_per_trade=0.01,
        tp1_rr_ratio=2.0
    ))

    report = engine.run(bars)
    assert report.symbol == "EURUSD"
    assert report.initial_balance == 10000.0
    assert len(report.equity_curve) > 1
    assert report.profit_factor >= 0.0
