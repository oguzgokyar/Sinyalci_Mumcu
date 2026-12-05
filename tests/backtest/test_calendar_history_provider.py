"""Task 1 TDD: Tarihsel ekonomik takvim sağlayıcısı sözleşme testleri."""
from datetime import datetime, timedelta, timezone

import pytest


def test_timezone_contract_required():
    from src.backtest.event_context.providers import normalize_tradingview_event

    # Explicit UTC ('Z') veya offset içeren saatler UTC epoch'a çevrilir
    ev_z = normalize_tradingview_event(
        {
            "id": "101",
            "title": "Non Farm Payrolls",
            "country": "US",
            "currency": "USD",
            "importance": 1,
            "date": "2024-03-08T13:30:00.000Z",
        },
        dataset_version="test-v1",
        retrieved_at_utc="2026-12-05T00:00:00Z",
    )
    assert ev_z.time_precision == "EXACT"
    assert ev_z.scheduled_at_utc == "2024-03-08T13:30:00Z"
    assert ev_z.scheduled_ts == int(datetime(2024, 3, 8, 13, 30, tzinfo=timezone.utc).timestamp())

    # Offset içermeyen tarih ve açık UTC sözleşmesi yoksa yerel timezone varsayılmaz
    ev_naive = normalize_tradingview_event(
        {
            "id": "102",
            "title": "CPI YoY",
            "country": "US",
            "currency": "USD",
            "importance": 1,
            "date": "2024-03-12T08:30:00",
        },
        dataset_version="test-v1",
        retrieved_at_utc="2026-12-05T00:00:00Z",
        assume_utc_if_naive=False,
    )
    assert ev_naive.time_precision == "UNKNOWN"
    assert ev_naive.scheduled_at_utc is None
    assert ev_naive.scheduled_ts is None


def test_tentative_is_not_midnight():
    from src.backtest.event_context.providers import normalize_tradingview_event

    for raw in (
        {
            "id": "201",
            "title": "BOJ Policy Rate (Tentative)",
            "country": "JP",
            "currency": "JPY",
            "importance": 1,
            "date": "2024-04-26",
        },
        {
            "id": "202",
            "title": "Bank Holiday",
            "country": "GB",
            "currency": "GBP",
            "importance": "Holiday",
            "date": "2024-05-06T00:00:00.000Z",
            "time_precision": "DATE_ONLY",
        },
        {
            "id": "203",
            "title": "EU Leaders Summit TBD",
            "country": "EU",
            "currency": "EUR",
            "importance": 0,
            "date": "2024-06-27T00:00:00Z",
            "is_tentative": True,
        },
    ):
        ev = normalize_tradingview_event(
            raw,
            dataset_version="test-v1",
            retrieved_at_utc="2026-12-05T00:00:00Z",
        )
        assert ev.time_precision in ("DATE_ONLY", "UNKNOWN")
        assert ev.scheduled_ts is None
        assert ev.scheduled_at_utc is None


def test_pagination_splits_full_page():
    from src.backtest.event_context.providers import TradingViewCalendarProvider

    calls = []

    def fake_fetch(start_dt, end_dt, countries):
        calls.append((start_dt, end_dt))
        span_hours = (end_dt - start_dt).total_seconds() / 3600.0
        if span_hours > 100:
            # Sınır dolmuş gibi 3 sahte kayıt döndür (split_threshold=3 ile bölünmeyi tetikle)
            return [
                {
                    "id": f"full-{i}",
                    "title": f"Event {i}",
                    "country": "US",
                    "currency": "USD",
                    "importance": 1,
                    "date": (start_dt + timedelta(hours=i + 1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                }
                for i in range(3)
            ]
        mid_ts = start_dt + timedelta(hours=1)
        tag = start_dt.strftime("%Y%m%d%H")
        return [
            {
                "id": f"leaf-{tag}-a",
                "title": "Sub Event A",
                "country": "US",
                "currency": "USD",
                "importance": 1,
                "date": mid_ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
            {
                "id": f"leaf-{tag}-b",
                "title": "Sub Event B",
                "country": "EU",
                "currency": "EUR",
                "importance": 0,
                "date": (mid_ts + timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
        ]

    provider = TradingViewCalendarProvider(fetch_fn=fake_fetch)
    s = datetime(2024, 1, 1, tzinfo=timezone.utc)
    e = datetime(2024, 1, 8, tzinfo=timezone.utc)  # 168 saat > 100
    result = provider.fetch_range(s, e, split_threshold=3, dataset_version="test-v1")

    assert len(calls) == 3  # 1 kök + 2 alt yarı
    assert result.coverage.status == "COMPLETE"
    assert len(result.events) == 4
    assert result.coverage.page_requests == 3


def test_http_error_not_empty_success():
    from src.backtest.event_context.providers import (
        ProviderFetchError,
        TradingViewCalendarProvider,
    )

    def failing_fetch(start_dt, end_dt, countries):
        raise ProviderFetchError("HTTP 503 Service Unavailable")

    provider = TradingViewCalendarProvider(fetch_fn=failing_fetch, max_retries=1)
    s = datetime(2024, 2, 1, tzinfo=timezone.utc)
    e = datetime(2024, 2, 8, tzinfo=timezone.utc)
    result = provider.fetch_range(s, e, dataset_version="test-v1")

    assert result.coverage.status == "FAILED"
    assert result.events == []
    assert "503" in (result.coverage.error_detail or "")


def test_eur_member_country_mapping():
    from src.backtest.event_context.providers import normalize_tradingview_event

    de_ev = normalize_tradingview_event(
        {
            "id": "301",
            "title": "German Ifo Business Climate",
            "country": "DE",
            "currency": "",  # Boş gelse bile DE açık eşleme ile EUR olmalı
            "importance": 1,
            "date": "2024-03-22T09:00:00Z",
        },
        dataset_version="test-v1",
        retrieved_at_utc="2026-12-05T00:00:00Z",
    )
    assert de_ev.currency == "EUR"

    # '$' veya boş ülke + boş currency otomatik USD sayılmaz
    ambig_ev = normalize_tradingview_event(
        {
            "id": "302",
            "title": "Mystery Release",
            "country": "",
            "currency": "$",
            "importance": 0,
            "date": "2024-03-22T09:00:00Z",
        },
        dataset_version="test-v1",
        retrieved_at_utc="2026-12-05T00:00:00Z",
    )
    assert ambig_ev.currency == "UNKNOWN"


def test_same_time_events_preserved():
    from src.backtest.event_context.providers import TradingViewCalendarProvider

    def same_ts_fetch(start_dt, end_dt, countries):
        return [
            {
                "id": "nfp-1",
                "title": "Non Farm Payrolls",
                "country": "US",
                "currency": "USD",
                "importance": 1,
                "date": "2024-03-08T13:30:00.000Z",
            },
            {
                "id": "unemp-2",
                "title": "Unemployment Rate",
                "country": "US",
                "currency": "USD",
                "importance": 1,
                "date": "2024-03-08T13:30:00.000Z",
            },
            {
                "id": "ahe-3",
                "title": "Average Hourly Earnings MoM",
                "country": "US",
                "currency": "USD",
                "importance": 0,
                "date": "2024-03-08T13:30:00.000Z",
            },
        ]

    provider = TradingViewCalendarProvider(fetch_fn=same_ts_fetch)
    res = provider.fetch_range(
        datetime(2024, 3, 8, tzinfo=timezone.utc),
        datetime(2024, 3, 9, tzinfo=timezone.utc),
        dataset_version="test-v1",
    )
    assert len(res.events) == 3
    assert [e.event_name for e in res.events] == [
        "Non Farm Payrolls",
        "Unemployment Rate",
        "Average Hourly Earnings MoM",
    ]
