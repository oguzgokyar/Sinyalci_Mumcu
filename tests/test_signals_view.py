"""Sinyaller sayfası backend modülleri ve API uç noktaları için TDD testleri."""
from datetime import datetime, timedelta, timezone
from typing import Optional

import pytest

from src.common.types import OHLCVBar, TimeFrame
from src.smc import sweep_reversal as sr


def _make_sweep_bars(symbol: str = "EURUSD", base_ts: Optional[datetime] = None):
    """Kapanmış H1 mumlarında geçerli bir BULL Sweep+CHoCH+FVG kurulumu üretir."""
    t0 = base_ts or datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
    bars = []
    for i in range(36):
        ts = t0 + timedelta(hours=i)
        o = h = l = c = 1.1000
        if i < 18:
            o, h, l, c = 1.1010, 1.1020, 1.1000, 1.1010
        elif i == 18:
            o, h, l, c = 1.1010, 1.1020, 1.0990, 1.1000
        elif i == 19:
            o, h, l, c = 1.1000, 1.1015, 1.0985, 1.0995  # Swing L candidate @ 1.0985
        elif i in (20, 21):
            o, h, l, c = 1.0995, 1.1025, 1.0990, 1.1020
        elif i == 25:
            o, h, l, c = 1.1015, 1.1040, 1.1010, 1.1020  # Swing H @ 1.1040 (CHoCH hedefi)
        elif 26 <= i < 32:
            o, h, l, c = 1.1015, 1.1025, 1.1000, 1.1005
        elif i == 32:
            # Sweep of 1.0985: fitil 1.0970, kapanış 1.0992 (> 1.0985)
            o, h, l, c = 1.1000, 1.1005, 1.0970, 1.0992
        elif i == 33:
            # FVG mum 1 (high=1.1005)
            o, h, l, c = 1.0992, 1.1005, 1.0990, 1.1002
        elif i == 34:
            # FVG mum 2 (güçlü yükseliş gövdesi)
            o, h, l, c = 1.1002, 1.1038, 1.1000, 1.1035
        elif i == 35:
            # FVG mum 3 & CHoCH kapanışı (> 1.1040), low=1.1025 > bar[33].high=1.1005
            o, h, l, c = 1.1035, 1.1055, 1.1025, 1.1050
        bars.append(
            OHLCVBar(
                symbol=symbol,
                timeframe=TimeFrame.H1,
                timestamp=ts,
                open=o,
                high=h,
                low=l,
                close=c,
                volume=100.0,
                is_open=False,
            )
        )
    prefix = [
        OHLCVBar(
            symbol=symbol,
            timeframe=TimeFrame.H1,
            timestamp=t0 - timedelta(hours=8 - j),
            open=1.1010,
            high=1.1020,
            low=1.1000,
            close=1.1010,
            volume=100.0,
            is_open=False,
        )
        for j in range(8)
    ]
    return prefix + bars


def test_sweep_anatomy_reconstructs_exact_coordinates_without_modifying_core():
    from src.smc import sweep_anatomy as sa
    bars = _make_sweep_bars("EURUSD")
    p = sr.Params(r_min_atr=1.0, r_max_atr=6.0)
    setup = sr.find_setup(bars, p)
    assert setup is not None

    geom = sa.extract_sweep_geometry(bars, params=p, entry_mode="confirm", live_price=1.1050, symbol="EURUSD")
    assert geom is not None
    assert geom["strategy_core"] == "sweep_reversal"
    assert geom["direction"] == "BUY"
    assert geom["swept_level"] == pytest.approx(1.0985)
    assert geom["sweep_extreme"] == pytest.approx(1.0970)
    assert geom["choch_level"] == pytest.approx(1.1040)
    assert geom["fvg_bottom"] == pytest.approx(1.1005)
    assert geom["fvg_top"] == pytest.approx(1.1025)
    assert geom["swept_swing_time"] is not None
    assert geom["choch_ref_time"] is not None
    assert geom["choch_time"] is not None
    assert geom["fvg_start_time"] is not None
    assert geom["fvg_end_time"] is not None
    assert geom["structural_sl"] == pytest.approx(round(setup.sl, 5))


def test_diagnostics_detects_mfe_mae_retest_and_liquidity_barrier():
    from src.smc import sweep_anatomy as sa
    t0 = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
    bars_after = [
        OHLCVBar(symbol="EURUSD", timeframe=TimeFrame.H1, timestamp=t0 + timedelta(hours=1),
                 open=1.1050, high=1.1085, low=1.1020, close=1.1070, volume=100.0),
        OHLCVBar(symbol="EURUSD", timeframe=TimeFrame.H1, timestamp=t0 + timedelta(hours=2),
                 open=1.1070, high=1.1072, low=1.1025, close=1.1028, volume=100.0),
    ]
    diag = sa.evaluate_signal_diagnostics(
        bars_after,
        direction="BUY",
        entry_price=1.1050,
        sl=1.1030,
        tp1=1.1090,
        atr14=0.0018,
        geometry={"fvg_bottom": 1.1005, "fvg_top": 1.1025},
        barrier={"kind": "BSL", "price": 1.1076},
        signal_status="EXECUTED",
        trade_status="CLOSED",
        pnl=-500.0,
    )
    assert diag["mfe_r"] == pytest.approx(1.75)
    assert diag["mae_r"] == pytest.approx(1.5)
    assert diag["fvg_retested"] is True
    assert diag["barrier_r"] == pytest.approx(1.3)
    codes = {t["code"] for t in diag["tags"]}
    assert "LIQUIDITY_BARRIER" in codes
    assert "MFE_REVERSAL" in codes


def test_live_radar_inspects_bsl_ssl_and_pending_sweep():
    from src.smc import sweep_anatomy as sa
    bars = _make_sweep_bars("EURUSD")
    pre_choch = bars[:-2]
    res = sa.inspect_live_radar_structure(pre_choch, live_price=1.1000, symbol="EURUSD")
    assert res["has_data"] is True
    assert res["nearest_bsl"] is not None
    assert res["pending_sweep"] is not None
    assert res["pending_sweep"]["direction"] == "BUY"
    assert res["pending_sweep"]["needed_choch_level"] == pytest.approx(1.1040)
