from datetime import datetime, timezone, timedelta
import pytest
from src.ml.news_guard import NewsGuard, EconomicEvent, ImpactLevel


def test_news_blackout_window():
    guard = NewsGuard(blackout_before_min=45, blackout_after_min=15)
    event_time = datetime(2026, 11, 24, 13, 30, tzinfo=timezone.utc)  # e.g., US CPI at 13:30 UTC

    guard.add_event(EconomicEvent(
        title="US CPI YoY",
        currency="USD",
        impact=ImpactLevel.HIGH,
        timestamp=event_time
    ))

    # 50 minutes before (12:40): Not in blackout
    t1 = event_time - timedelta(minutes=50)
    assert guard.is_in_blackout(symbol="EURUSD", current_time=t1) is False

    # 30 minutes before (13:00): IN BLACKOUT!
    t2 = event_time - timedelta(minutes=30)
    assert guard.is_in_blackout(symbol="EURUSD", current_time=t2) is True

    # Exactly at event time (13:30): IN BLACKOUT!
    assert guard.is_in_blackout(symbol="EURUSD", current_time=event_time) is True

    # 10 minutes after (13:40): IN BLACKOUT!
    t3 = event_time + timedelta(minutes=10)
    assert guard.is_in_blackout(symbol="EURUSD", current_time=t3) is True

    # 20 minutes after (13:50): OUT OF BLACKOUT!
    t4 = event_time + timedelta(minutes=20)
    assert guard.is_in_blackout(symbol="EURUSD", current_time=t4) is False
