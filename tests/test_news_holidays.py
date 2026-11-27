"""T2 — ForexFactory 'Holiday' olayları LOW'a düşürülmez; tatil sözlüğü olarak takvim kapısına verilir."""
from datetime import date

from src.ml.news_guard import NewsGuard

EVENTS = [
    {"title": "Bank Holiday", "country": "USD", "date": "2026-11-26T00:00:00-05:00", "impact": "Holiday"},
    {"title": "Bank Holiday", "country": "JPY", "date": "2026-11-23T00:00:00-05:00", "impact": "Holiday"},
    {"title": "CPI m/m", "country": "USD", "date": "2026-11-24T08:30:00-05:00", "impact": "High"},
]


def test_holiday_impact_kept_separately_not_as_low_news():
    g = NewsGuard()
    g.load_from_calendar_events(EVENTS)
    assert all(e.title != "Bank Holiday" for e in g.events)          # haber listesine LOW olarak girmez
    assert g.holidays == {("USD", date(2026, 11, 26)): "FF: Bank Holiday", ("JPY", date(2026, 11, 23)): "FF: Bank Holiday"}


def test_holiday_date_is_ff_local_day_not_utc_shift():
    g = NewsGuard()
    g.load_from_calendar_events([{"title": "Bank Holiday", "country": "GBP", "date": "2026-08-31T00:00:00-04:00",
                                  "impact": "Holiday"}])
    assert ("GBP", date(2026, 8, 31)) in g.holidays


def test_news_service_exposes_holidays(tmp_path):
    from src.ml.news_service import NewsService

    class W:
        cached_events = EVENTS
        on_events = None
        sync_interval = None
        last_sync_time = None
    svc = NewsService(worker=W())
    assert svc.holidays()[("USD", date(2026, 11, 26))] == "FF: Bank Holiday"
