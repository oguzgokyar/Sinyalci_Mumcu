import pytest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from fastapi.testclient import TestClient
import polars as pl

from src.api.main import app
from src.common.types import Direction, TimeFrame, OHLCVBar
from src.ingestion.biquote_ws import calculate_spread_pips, BiquoteWebSocketClient
from src.ml.news_guard import NewsGuard, ImpactLevel, EconomicEvent
from src.ml.calendar_sync import CalendarSyncWorker
from src.smc.smt_engine import detect_smt_divergence


@pytest.fixture
def client():
    return TestClient(app)


def test_spread_pips_calculation():
    # Forex 5-digit: 0.00006 = 0.6 pips
    eur_spread = calculate_spread_pips("EURUSD", 0.00006)
    assert eur_spread == 0.6

    # Gold: $0.155 = 1.55 pips (with $0.10 divisor)
    xau_spread = calculate_spread_pips("XAUUSD", 0.155)
    assert xau_spread == 1.55

    # JPY: 0.015 = 1.5 pips
    jpy_spread = calculate_spread_pips("USDJPY", 0.015)
    assert jpy_spread == 1.5


def test_biquote_ws_tick_parsing():
    received_ticks = []

    def on_tick(t):
        received_ticks.append(t)

    client = BiquoteWebSocketClient(symbols=["EURUSD"], on_tick=on_tick)

    raw_sample = {
        "symbol": "EURUSD",
        "bid": 1.09689,
        "ask": 1.09695,
        "spread": 0.00006,
        "timestamp": "2026-11-24T18:49:15Z",
        "high": 1.0980,
        "low": 1.0895,
        "source": "MetaTrader 5 (Broker 1)"
    }

    client._handle_tick(raw_sample)

    assert len(received_ticks) == 1
    t = received_ticks[0]
    assert t["symbol"] == "EURUSD"
    assert t["bid"] == 1.09689
    assert t["ask"] == 1.09695
    assert t["spread_pips"] == 0.6
    assert t["source"] == "MetaTrader 5 (Broker 1)"
    assert client.get_latest_tick("EURUSD") is not None


def test_news_guard_calendar_ingestion_and_blackout():
    ng = NewsGuard(blackout_before_min=45, blackout_after_min=15)

    now = datetime.now(timezone.utc)
    # Event happening 20 minutes in the future
    event_time = now + timedelta(minutes=20)

    raw_events = [
        {
            "title": "US CPI m/m",
            "country": "USD",
            "date": event_time.isoformat(),
            "impact": "High",
            "forecast": "0.3%",
            "previous": "0.2%"
        },
        {
            "title": "German ZEW Economic Sentiment",
            "country": "EUR",
            "date": (now + timedelta(hours=3)).isoformat(),
            "impact": "Medium"
        }
    ]

    ng.load_from_calendar_events(raw_events)
    assert len(ng.events) >= 2

    # Since event is 20 mins ahead, and blackout window is 45 mins before, trading must be BLACKED OUT
    assert ng.is_in_blackout("EURUSD", current_time=now) is True

    # For an unrelated currency pair (e.g. AUDJPY), USD event should not trigger blackout
    assert ng.is_in_blackout("AUDJPY", current_time=now) is False

    # Check upcoming events listing
    upcoming = ng.get_upcoming_events(symbol="EURUSD", hours_ahead=12, current_time=now)
    assert len(upcoming) >= 1
    assert upcoming[0]["is_blackout_active"] is True
    assert upcoming[0]["currency"] == "USD"


def test_calendar_sync_worker_cache_fallback(tmp_path: Path):
    cache_file = tmp_path / "test_calendar.json"
    worker = CalendarSyncWorker(cache_path=cache_file)

    sample_events = [
        {"title": "FOMC Statement", "country": "USD", "date": "2026-11-25T19:00:00Z", "impact": "High"}
    ]
    worker._save_cache_to_disk(sample_events)

    assert cache_file.exists()
    loaded = worker.load_cache_from_disk()
    assert len(loaded) == 1
    assert loaded[0]["title"] == "FOMC Statement"


def test_smt_direct_and_inverse_divergence():
    # Direct correlation (e.g. Gold vs Silver):
    # Benchmark (Silver) makes Lower Low, but Primary (Gold) holds Higher Low -> Bullish SMT!
    primary_gold = pl.DataFrame({
        "high": [2660.0, 2655.0],
        "low": [2640.0, 2642.0]  # Higher Low
    })
    benchmark_silver = pl.DataFrame({
        "high": [31.50, 31.20],
        "low": [30.80, 30.50]   # Lower Low
    })

    smt_res = detect_smt_divergence(
        primary_df=primary_gold,
        benchmark_df=benchmark_silver,
        primary_symbol="XAUUSD",
        benchmark_symbol="XAGUSD",
        is_inverse=False
    )
    assert smt_res is not None
    assert smt_res["has_divergence"] is True
    assert smt_res["direction"] == Direction.BULLISH
    assert smt_res["correlation_type"] == "DIRECT"


def test_api_feed_and_calendar_endpoints(client: TestClient):
    # 1. /feed/status
    res_feed = client.get("/api/v1/feed/status")
    assert res_feed.status_code == 200
    feed_data = res_feed.json()
    assert "is_ws_connected" in feed_data
    assert "spreads_pips" in feed_data
    assert "active_feed_source" in feed_data

    # 2. /news/calendar
    res_news = client.get("/api/v1/news/calendar?symbol=EURUSD")
    assert res_news.status_code == 200
    news_data = res_news.json()
    assert "is_in_blackout" in news_data
    assert "events" in news_data
    assert "total_tracked_events" in news_data

    # 3. /smt/matrix
    res_smt = client.get("/api/v1/smt/matrix")
    assert res_smt.status_code == 200
    smt_data = res_smt.json()
    assert "pairs_monitored" in smt_data
    assert len(smt_data["pairs_monitored"]) == 4
