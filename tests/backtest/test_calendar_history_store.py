"""Task 2 TDD: Sürümlü tarihsel takvim deposu & kapsam testleri."""
import json
from datetime import datetime, timedelta, timezone

import pytest


def _sample_events(dataset_version: str = "v1"):
    from src.backtest.event_context.models import NormalizedEvent

    return [
        NormalizedEvent(
            event_id="tradingview:1",
            provider_event_id="1",
            dataset_version=dataset_version,
            provider="tradingview",
            source_url="",
            event_name="Non Farm Payrolls",
            currency="USD",
            country="US",
            impact_raw="1",
            impact_normalized="HIGH",
            scheduled_at_utc="2024-03-08T13:30:00Z",
            scheduled_ts=int(datetime(2024, 3, 8, 13, 30, tzinfo=timezone.utc).timestamp()),
            released_at_utc=None,
            time_precision="EXACT",
            timing_basis="PROVIDER_OFFSET",
            raw_date_text="2024-03-08T13:30:00.000Z",
            retrieved_at_utc="2026-12-05T00:00:00Z",
        ),
        NormalizedEvent(
            event_id="tradingview:2",
            provider_event_id="2",
            dataset_version=dataset_version,
            provider="tradingview",
            source_url="",
            event_name="ECB Press Conference",
            currency="EUR",
            country="EU",
            impact_raw="1",
            impact_normalized="HIGH",
            scheduled_at_utc="2024-03-07T13:45:00Z",
            scheduled_ts=int(datetime(2024, 3, 7, 13, 45, tzinfo=timezone.utc).timestamp()),
            released_at_utc=None,
            time_precision="EXACT",
            timing_basis="PROVIDER_OFFSET",
            raw_date_text="2024-03-07T13:45:00.000Z",
            retrieved_at_utc="2026-12-05T00:00:00Z",
        ),
    ]


def test_publish_is_atomic(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_CALENDAR_HISTORY_DIR", str(tmp_path / "cal"))
    from src.backtest.event_context.models import CoverageChunk
    from src.backtest.event_context.store import (
        active_dataset_version,
        events_for,
        publish_dataset,
        stage_chunk,
    )

    s = datetime(2024, 3, 1, tzinfo=timezone.utc)
    e = datetime(2024, 4, 1, tzinfo=timezone.utc)
    stage_chunk(
        dataset_version="v1",
        provider="tradingview",
        events=_sample_events("v1"),
        raw_pages=[{"count": 2}],
        coverage=CoverageChunk(
            chunk_id="20240301_20240401",
            currency_scope="USD,EUR,GBP,JPY",
            start_utc="2024-03-01T00:00:00Z",
            end_utc="2024-04-01T00:00:00Z",
            status="COMPLETE",
            event_count=2,
            page_requests=1,
        ),
    )
    publish_dataset("v1", provider="tradingview", symbols=["EURUSD"], start_dt=s, end_dt=e)
    assert active_dataset_version() == "v1"

    # İkinci sürüm staging'de yarıda kalırsa aktif sürüm v1 kalmalı
    stage_chunk(
        dataset_version="v2",
        provider="tradingview",
        events=[],
        raw_pages=[],
        coverage=CoverageChunk(
            chunk_id="20240301_20240401",
            currency_scope="USD,EUR,GBP,JPY",
            start_utc="2024-03-01T00:00:00Z",
            end_utc="2024-04-01T00:00:00Z",
            status="FAILED",
            event_count=0,
            page_requests=1,
            error_detail="boom",
        ),
    )
    with pytest.raises(RuntimeError):
        publish_dataset("v2", provider="tradingview", symbols=["EURUSD"], start_dt=s, end_dt=e)

    assert active_dataset_version() == "v1"
    evs = events_for("EURUSD", s, e)
    assert len(evs) == 2


def test_import_resume_idempotent(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_CALENDAR_HISTORY_DIR", str(tmp_path / "cal"))
    from src.backtest.event_context.providers import ProviderFetchError, TradingViewCalendarProvider
    from src.backtest.event_context.store import active_dataset_version, events_for, run_import

    fail_second = {"fail": True}
    calls = []

    def flaky_fetch(start_dt, end_dt, countries):
        calls.append(start_dt.strftime("%Y-%m-%d"))
        if fail_second["fail"] and start_dt.day >= 8:
            raise ProviderFetchError("HTTP 502 temporary")
        return [
            {
                "id": f"ev-{start_dt.strftime('%Y%m%d')}",
                "title": "CPI Release",
                "country": "US",
                "currency": "USD",
                "importance": 1,
                "date": (start_dt + timedelta(hours=13, minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
        ]

    s = datetime(2024, 3, 1, tzinfo=timezone.utc)
    e = datetime(2024, 3, 15, tzinfo=timezone.utc)
    prov = TradingViewCalendarProvider(fetch_fn=flaky_fetch, max_retries=1)

    res1 = run_import(
        provider=prov,
        start_dt=s,
        end_dt=e,
        symbols=["EURUSD"],
        dataset_version="v-resume",
        chunk_days=7,
    )
    assert res1["published"] is False
    assert active_dataset_version() is None
    assert calls == ["2024-03-01", "2024-03-08"]

    # İkinci çalıştırmada başarılı olan ilk hafta tekrar çekilmez, yalnız kalan hafta çekilir
    fail_second["fail"] = False
    calls.clear()
    res2 = run_import(
        provider=prov,
        start_dt=s,
        end_dt=e,
        symbols=["EURUSD"],
        dataset_version="v-resume",
        chunk_days=7,
    )
    assert res2["published"] is True
    assert calls == ["2024-03-08"]
    assert active_dataset_version() == "v-resume"
    assert len(events_for("EURUSD", s, e)) == 2


def test_manifest_freezes_scope(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_CALENDAR_HISTORY_DIR", str(tmp_path / "cal"))
    from src.backtest.event_context.providers import TradingViewCalendarProvider
    from src.backtest.event_context.store import read_manifest, run_import

    prov = TradingViewCalendarProvider(fetch_fn=lambda s, e, c: [])
    s = datetime(2024, 1, 1, tzinfo=timezone.utc)
    e = datetime(2024, 1, 8, tzinfo=timezone.utc)
    run_import(
        provider=prov,
        start_dt=s,
        end_dt=e,
        symbols=["XAUUSD", "EURUSD"],
        dataset_version="v-scope",
        chunk_days=7,
    )
    m = read_manifest("v-scope")
    assert m["symbols_snapshot"] == ["XAUUSD", "EURUSD"]
    assert m["currencies_snapshot"] == ["USD", "EUR"]
    assert m["provider"] == "tradingview"
    assert "events_sha256" in m


def test_missing_month_unknown(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_CALENDAR_HISTORY_DIR", str(tmp_path / "cal"))
    from src.backtest.event_context.coverage import coverage_for
    from src.backtest.event_context.providers import TradingViewCalendarProvider
    from src.backtest.event_context.store import run_import

    prov = TradingViewCalendarProvider(fetch_fn=lambda s, e, c: [])
    s1 = datetime(2024, 1, 1, tzinfo=timezone.utc)
    e1 = datetime(2024, 1, 8, tzinfo=timezone.utc)
    run_import(provider=prov, start_dt=s1, end_dt=e1, symbols=["EURUSD"], dataset_version="v-cov", chunk_days=7)

    # Kapsanan hafta COMPLETE, kapsanmayan Şubat ayı UNKNOWN dönmeli
    cov_ok = coverage_for("EURUSD", s1, e1)
    assert cov_ok["status"] == "COMPLETE"

    cov_missing = coverage_for(
        "EURUSD",
        datetime(2024, 2, 1, tzinfo=timezone.utc),
        datetime(2024, 2, 8, tzinfo=timezone.utc),
    )
    assert cov_missing["status"] == "UNKNOWN"


def test_zero_events_needs_success_manifest(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_CALENDAR_HISTORY_DIR", str(tmp_path / "cal"))
    from src.backtest.event_context.coverage import coverage_for
    from src.backtest.event_context.models import CoverageChunk
    from src.backtest.event_context.store import publish_dataset, stage_chunk

    s = datetime(2024, 5, 1, tzinfo=timezone.utc)
    e = datetime(2024, 5, 8, tzinfo=timezone.utc)
    # 0 olay ama COMPLETE: tatil/sessiz hafta olabilir
    stage_chunk(
        dataset_version="v-zero",
        provider="tradingview",
        events=[],
        raw_pages=[{"count": 0}],
        coverage=CoverageChunk(
            chunk_id="20240501_20240508",
            currency_scope="USD",
            start_utc="2024-05-01T00:00:00Z",
            end_utc="2024-05-08T00:00:00Z",
            status="COMPLETE",
            event_count=0,
            page_requests=1,
        ),
    )
    publish_dataset("v-zero", provider="tradingview", symbols=["NAS100"], start_dt=s, end_dt=e)
    cov = coverage_for("NAS100", s, e)
    assert cov["status"] == "COMPLETE"

    # Yeterli coverage/manifest olmadan sıfır olay her zaman UNKNOWN
    cov_unscoped = coverage_for("GBPUSD", s, e)
    assert cov_unscoped["status"] == "UNKNOWN"


def test_update_creates_version(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_CALENDAR_HISTORY_DIR", str(tmp_path / "cal"))
    from src.backtest.event_context.providers import TradingViewCalendarProvider
    from src.backtest.event_context.store import active_dataset_version, events_for, run_import

    p1 = TradingViewCalendarProvider(
        fetch_fn=lambda s, e, c: [{
            "id": "e1", "title": "Old Event", "country": "US", "currency": "USD",
            "importance": 1, "date": "2024-06-03T14:00:00Z",
        }]
    )
    p2 = TradingViewCalendarProvider(
        fetch_fn=lambda s, e, c: [{
            "id": "e2", "title": "Updated Event", "country": "US", "currency": "USD",
            "importance": 1, "date": "2024-06-03T14:00:00Z",
        }]
    )
    s = datetime(2024, 6, 1, tzinfo=timezone.utc)
    e = datetime(2024, 6, 8, tzinfo=timezone.utc)

    run_import(provider=p1, start_dt=s, end_dt=e, symbols=["NAS100"], dataset_version="v1", chunk_days=7)
    run_import(provider=p2, start_dt=s, end_dt=e, symbols=["NAS100"], dataset_version="v2", chunk_days=7)

    assert active_dataset_version() == "v2"
    assert [ev.event_name for ev in events_for("NAS100", s, e, dataset_version="v1")] == ["Old Event"]
    assert [ev.event_name for ev in events_for("NAS100", s, e)] == ["Updated Event"]
