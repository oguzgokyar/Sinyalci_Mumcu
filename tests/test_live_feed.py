import pytest
from datetime import datetime, timezone
import polars as pl
from src.common.types import OHLCVBar, TimeFrame
from src.ingestion.live_feed import check_ict_killzone, LiveMarketEngine


def test_check_ict_killzone():
    # 08:30 UTC -> London Open Killzone (True)
    dt_london = datetime(2026, 11, 24, 8, 30, tzinfo=timezone.utc)
    assert check_ict_killzone(dt_london) is True

    # 13:15 UTC -> NY Open Killzone (True)
    dt_ny = datetime(2026, 11, 24, 13, 15, tzinfo=timezone.utc)
    assert check_ict_killzone(dt_ny) is True

    # 16:00 UTC -> London Close Killzone (True)
    dt_lc = datetime(2026, 11, 24, 16, 0, tzinfo=timezone.utc)
    assert check_ict_killzone(dt_lc) is True

    # 22:00 UTC -> Asian session / No killzone (False)
    dt_off = datetime(2026, 11, 24, 22, 0, tzinfo=timezone.utc)
    assert check_ict_killzone(dt_off) is False


def test_live_market_engine_lazy_hmm_fit():
    engine = LiveMarketEngine(primary_symbol="EURUSD", benchmark_symbol="DXY")
    assert engine.is_hmm_fitted is False
    assert engine.last_hmm_fit_bar_time is None

    # Dummy H1 bars
    bars = []
    base_time = datetime(2026, 11, 24, 10, 0, tzinfo=timezone.utc)
    for i in range(25):
        t = datetime.fromtimestamp(base_time.timestamp() + i * 3600, tz=timezone.utc)
        p = 1.0800 + i * 0.0005
        bars.append(OHLCVBar(
            symbol="EURUSD",
            timeframe=TimeFrame.H1,
            timestamp=t,
            open=p,
            high=p + 0.0010,
            low=p - 0.0005,
            close=p + 0.0005,
            volume=100.0
        ))

    engine.cached_bars[TimeFrame.H1] = bars

    # Run state calculation
    state = engine.get_market_state(TimeFrame.H1)
    assert state["symbol"] == "EURUSD"
    assert len(state["candles"]) == 25
    assert state["current_price"] > 0
    assert "guards" in state
    assert "news_blackout" in state["guards"]
    assert "swap_rollover" in state["guards"]
    assert "trading_allowed" in state["guards"]


def test_rollover_window_detection():
    from src.ingestion.live_feed import is_in_rollover_window

    # 21:05 UTC -> Rollover blackout
    dt_roll = datetime(2026, 11, 24, 21, 5, tzinfo=timezone.utc)
    assert is_in_rollover_window(dt_roll) is True

    # 20:55 UTC -> Rollover blackout
    dt_roll2 = datetime(2026, 11, 24, 20, 55, tzinfo=timezone.utc)
    assert is_in_rollover_window(dt_roll2) is True

    # 14:30 UTC -> Normal trading time
    dt_normal = datetime(2026, 11, 24, 14, 30, tzinfo=timezone.utc)
    assert is_in_rollover_window(dt_normal) is False



def test_cockpit_guards_use_same_calendar_source_as_autopilot():
    """Kokpit 'Piyasa Kalkanları' kartı otopilotla aynı takvim kararını gösterir (tek kaynak)."""
    from datetime import datetime, timezone, timedelta
    from types import SimpleNamespace
    from src.common.market_calendar import Block
    from src.common.settings_schema import MarketCalendarGuardConfig
    engine = LiveMarketEngine(primary_symbol="EURUSD")
    t0 = datetime.now(timezone.utc) - timedelta(hours=30)
    engine.cached_bars[TimeFrame.H1] = [OHLCVBar(symbol="EURUSD", timeframe=TimeFrame.H1, timestamp=t0 + timedelta(hours=i),
                                                 open=1.1, high=1.101, low=1.099, close=1.1, volume=1.0) for i in range(25)]
    engine.calendar_source = SimpleNamespace(calendar_cfg=MarketCalendarGuardConfig(enabled=True),
                                             calendar_block=lambda s, now: Block("HOLIDAY", "USD Noel"))
    g = engine.get_market_state(TimeFrame.H1)["guards"]
    assert g["calendar_block"] == {"code": "HOLIDAY", "detail": "USD Noel"}
    assert g["trading_allowed"] is False
    assert g["next_rollover_utc"].endswith("20:50:00+00:00")
