"""Görev 2.2: sweep_reversal entegrasyonu, ZONE_USED kilidi, structural SL ve closed_only kapısı."""
import json
from datetime import datetime, timedelta, timezone

import polars as pl
import pytest

from src.backtest.market import HistoricalMarket
from src.backtest.runner import BacktestRunner, RunConfig
from src.common.settings_schema import ChainExperimentConfig
from src.common.types import OHLCVBar, TimeFrame
from src.execution.screener_engine import score_bars

UTC = timezone.utc
T0 = datetime(2026, 3, 2, 0, tzinfo=UTC)

BULL_REV = [
    (1.000, 1.003, 0.999, 1.002),
    (1.002, 1.006, 1.001, 1.005),
    (1.005, 1.010, 1.004, 1.006),
    (1.006, 1.007, 1.000, 1.001),
    (1.001, 1.002, 0.995, 0.996),
    (0.996, 0.998, 0.992, 0.993),
    (0.993, 0.995, 0.990, 0.994),
    (0.994, 1.005, 0.993, 1.004),
    (1.004, 1.004, 0.996, 0.997),
    (0.997, 0.998, 0.992, 0.993),
    (0.993, 0.995, 0.985, 0.992),
    (0.992, 1.0045, 0.991, 1.004),
    (1.004, 1.012, 1.000, 1.010),
]


def _closed_bars():
    pad = [(1.000, 1.002, 0.999, 1.000)] * 30
    rows = pad + BULL_REV
    return [
        OHLCVBar.model_construct(
            symbol="EURUSD", timeframe=TimeFrame.H1, timestamp=T0 + timedelta(hours=i),
            open=o, high=h, low=l, close=c, volume=100.0,
        )
        for i, (o, h, l, c) in enumerate(rows)
    ]


def test_score_bars_sweep_reversal_maps_zone_and_structural_sl():
    bars = _closed_bars()
    now = bars[-1].timestamp + timedelta(hours=1)
    cfg = ChainExperimentConfig(strategy_core="sweep_reversal", entry_mode="confirm",
                                sl_mode="structural", lot_mode="risk_pct", closed_only=True,
                                r_min_atr=0.5, r_max_atr=5.0)
    cand = score_bars("EURUSD", bars, now=now, exp_cfg=cfg, live_price=1.010)
    assert cand.setup == "BUY" and cand.score >= 75
    assert cand.structural_sl is not None and cand.structural_sl < 0.985
    assert cand.ob_created_at is not None
    assert cand.ob_bottom == pytest.approx(0.995) and cand.ob_top == pytest.approx(1.000)


def test_runner_sweep_reversal_p3a_blocks_same_hour_reentry_and_allows_closed_only():
    bars = _closed_bars()
    m1_rows = []
    for b in bars:
        for m in range(60):
            ts = b.timestamp + timedelta(minutes=m)
            o = b.open if m == 0 else b.close
            h = b.high if m == 30 else max(o, b.close)
            l = b.low if m == 15 else min(o, b.close)
            c = b.close
            m1_rows.append((ts, o, h, l, c, 1.0, 0.00005))
    # CHoCH kapanış saatinden sonra 2 saat: ilk dakikalarda hemen SL vursun, sonra fiyat yatay kalsın
    t_after = bars[-1].timestamp + timedelta(hours=1)
    for m in range(120):
        ts = t_after + timedelta(minutes=m)
        if m == 2:
            m1_rows.append((ts, 1.010, 1.010, 0.970, 0.975, 1.0, 0.00005))  # structural SL altı
        else:
            m1_rows.append((ts, 1.010, 1.011, 1.009, 1.010, 1.0, 0.00005))

    df = pl.DataFrame({
        "ts": [r[0] for r in m1_rows],
        "open": [r[1] for r in m1_rows],
        "high": [r[2] for r in m1_rows],
        "low": [r[3] for r in m1_rows],
        "close": [r[4] for r in m1_rows],
        "volume": [r[5] for r in m1_rows],
        "spread": [r[6] for r in m1_rows],
    }).with_columns(pl.col("ts").dt.cast_time_unit("ms"))

    kv = {
        "reentry_cooldown_min": "1.0",
        "chain_experiment_config": json.dumps({
            "strategy_core": "sweep_reversal",
            "entry_mode": "confirm",
            "sl_mode": "structural",
            "lot_mode": "risk_pct",
            "closed_only": True,
            "r_min_atr": 0.5,
            "r_max_atr": 5.0,
        }),
    }
    cfg = RunConfig(symbols=["EURUSD"], start=t_after, end=t_after + timedelta(minutes=60), cadence_min=5, kv=kv)
    res = BacktestRunner(HistoricalMarket({"EURUSD": df}), cfg).run()
    # İlk 10:00 (t_after) kararında açılır, 10:02'de SL vurur; sonraki 5 dk döngülerinde
    # zone_created_at + fvg_top/bot eşlemesi sayesinde ZONE_USED ile aynı saat tekrar açılmaz!
    assert len(res.trades) == 1
    assert res.trades[0]["stop_loss"] < 0.985
    assert any(b["reason"] == "ZONE_USED" for b in res.blocked)


def test_runner_sweep_reversal_p3b_retest_enters_on_fvg_pullback():
    bars = _closed_bars()
    m1_rows = []
    for b in bars:
        for m in range(60):
            ts = b.timestamp + timedelta(minutes=m)
            o = b.open if m == 0 else b.close
            h = b.high if m == 30 else max(o, b.close)
            l = b.low if m == 15 else min(o, b.close)
            m1_rows.append((ts, o, h, l, b.close, 1.0, 0.00005))
    t_after = bars[-1].timestamp + timedelta(hours=1)
    for m in range(60):
        ts = t_after + timedelta(minutes=m)
        if m < 10:
            px = 1.010
        elif m < 25:
            px = 0.998  # FVG [0.995, 1.000] içine geri çekilme
        else:
            px = 1.004
        m1_rows.append((ts, px, px + 0.0002, px - 0.0002, px, 1.0, 0.00005))

    df = pl.DataFrame({
        "ts": [r[0] for r in m1_rows],
        "open": [r[1] for r in m1_rows],
        "high": [r[2] for r in m1_rows],
        "low": [r[3] for r in m1_rows],
        "close": [r[4] for r in m1_rows],
        "volume": [r[5] for r in m1_rows],
        "spread": [r[6] for r in m1_rows],
    }).with_columns(pl.col("ts").dt.cast_time_unit("ms"))

    kv = {
        "reentry_cooldown_min": "1.0",
        "chain_experiment_config": json.dumps({
            "strategy_core": "sweep_reversal",
            "entry_mode": "retest",
            "sl_mode": "structural",
            "lot_mode": "risk_pct",
            "closed_only": True,
            "r_min_atr": 0.5,
            "r_max_atr": 5.0,
        }),
    }
    cfg = RunConfig(symbols=["EURUSD"], start=t_after, end=t_after + timedelta(minutes=55), cadence_min=5, kv=kv)
    res = BacktestRunner(HistoricalMarket({"EURUSD": df}), cfg).run()
    assert len(res.trades) == 1
    assert 0.995 <= res.trades[0]["entry_price"] <= 1.000
    assert res.trades[0]["entry_time"] == (t_after + timedelta(minutes=15)).isoformat()
    assert any(b["reason"] == "ZONE_USED" for b in res.blocked) or len(res.trades) == 1

