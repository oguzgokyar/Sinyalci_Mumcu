"""Task 3 TDD: Seans bağlamı ve piyasa kuralı testleri."""
from datetime import datetime, timezone


def test_ny_dst_winter_and_summer():
    from src.backtest.event_context.sessions import session_intervals

    # Kış (EST = UTC-5): CME 17:00-18:00 NY = 22:00-23:00 UTC
    winter_iv = session_intervals(
        "XAUUSD",
        datetime(2024, 1, 10, 21, 55, tzinfo=timezone.utc),
        datetime(2024, 1, 10, 23, 5, tzinfo=timezone.utc),
    )
    closed_w = [x for x in winter_iv if x["code"] == "INSTRUMENT_CLOSED"]
    assert len(closed_w) == 1
    assert closed_w[0]["start_utc"] == "2024-01-10T22:00:00Z"
    assert closed_w[0]["end_utc"] == "2024-01-10T23:00:00Z"

    # Yaz (EDT = UTC-4): CME 17:00-18:00 NY = 21:00-22:00 UTC
    summer_iv = session_intervals(
        "XAUUSD",
        datetime(2024, 7, 10, 20, 55, tzinfo=timezone.utc),
        datetime(2024, 7, 10, 22, 5, tzinfo=timezone.utc),
    )
    closed_s = [x for x in summer_iv if x["code"] == "INSTRUMENT_CLOSED"]
    assert len(closed_s) == 1
    assert closed_s[0]["start_utc"] == "2024-07-10T21:00:00Z"
    assert closed_s[0]["end_utc"] == "2024-07-10T22:00:00Z"


def test_us_eu_different_dst_weeks():
    from src.backtest.event_context.sessions import session_intervals

    # 2024-03-13: ABD yaz saatine (EDT, UTC-4) geçmiş, Avrupa hâlâ kış saatinde
    # Nasdaq nakit seansı 09:30-16:00 NY = 13:30-20:00 UTC
    iv = session_intervals(
        "NAS100",
        datetime(2024, 3, 13, 13, 0, tzinfo=timezone.utc),
        datetime(2024, 3, 13, 14, 0, tzinfo=timezone.utc),
    )
    cash = [x for x in iv if x["code"] == "CASH_SESSION_CLOSED"]
    assert len(cash) == 1
    assert cash[0]["start_utc"] == "2024-03-13T13:00:00Z"
    assert cash[0]["end_utc"] == "2024-03-13T13:30:00Z"


def test_bank_holiday_not_fx_closed():
    from src.backtest.event_context.sessions import session_intervals

    # 2024-05-06 UK Early May Bank Holiday: GBP banka tatili var ama GBPUSD FX piyasası kapalı değil
    iv = session_intervals(
        "GBPUSD",
        datetime(2024, 5, 6, 8, 0, tzinfo=timezone.utc),
        datetime(2024, 5, 6, 12, 0, tzinfo=timezone.utc),
    )
    codes = {x["code"] for x in iv}
    assert "BANK_HOLIDAY" in codes
    assert "INSTRUMENT_CLOSED" not in codes


def test_nasdaq_cash_closed_not_cfd_closed():
    from src.backtest.event_context.sessions import session_intervals

    # 2024-07-10 08:00-09:00 UTC (04:00-05:00 NY): Nasdaq nakit kapalı, NAS100 CFD/vadeli kapalı değil
    iv = session_intervals(
        "NAS100",
        datetime(2024, 7, 10, 8, 0, tzinfo=timezone.utc),
        datetime(2024, 7, 10, 9, 0, tzinfo=timezone.utc),
    )
    codes = {x["code"] for x in iv}
    assert "CASH_SESSION_CLOSED" in codes
    assert "INSTRUMENT_CLOSED" not in codes


def test_run_policy_uses_run_kv_not_live_kv():
    from src.backtest.event_context.sessions import run_policy_context

    # Run'ın kendi KV'si takvim kalkanı kapalı diyor (sadece rollover açık)
    run_no_guard = {
        "spec": {"kv": {"market_calendar_guard": '{"enabled": false, "rollover_mode": "utc_fixed"}'}},
        "extra": {},
    }
    iv_off = run_policy_context(
        run_no_guard,
        "EURUSD",
        datetime(2024, 7, 4, 10, 0, tzinfo=timezone.utc),  # 4 Temmuz ABD tatili
        datetime(2024, 7, 4, 12, 0, tzinfo=timezone.utc),
    )
    assert [x for x in iv_off if x["code"] == "RULE_BLOCK"] == []

    # Run'ın kendi KV'sinde takvim kalkanı + holiday engeli açıksa RULE_BLOCK üretir
    run_with_guard = {
        "spec": {"kv": {"market_calendar_guard": '{"enabled": true, "block_holidays": true, "rollover_mode": "utc_fixed"}'}},
        "extra": {},
    }
    iv_on = run_policy_context(
        run_with_guard,
        "EURUSD",
        datetime(2024, 7, 4, 10, 0, tzinfo=timezone.utc),
        datetime(2024, 7, 4, 12, 0, tzinfo=timezone.utc),
    )
    assert any(x["code"] == "RULE_BLOCK" and "HOLIDAY" in (x.get("rule_code") or "") for x in iv_on)


def test_unknown_symbol_calendar_returns_unknown():
    from src.backtest.event_context.sessions import session_intervals

    iv = session_intervals(
        "BTCUSDT",
        datetime(2024, 7, 10, 10, 0, tzinfo=timezone.utc),
        datetime(2024, 7, 10, 11, 0, tzinfo=timezone.utc),
    )
    assert any(x["code"] == "SESSION_UNKNOWN" for x in iv)


def test_adhoc_holiday_override():
    from src.backtest.event_context.sessions import session_intervals

    # 2025-01-09 ABD Ulusal Yas (Carter) — market_calendar.AD_HOC
    iv = session_intervals(
        "NAS100",
        datetime(2025, 1, 9, 14, 0, tzinfo=timezone.utc),
        datetime(2025, 1, 9, 16, 0, tzinfo=timezone.utc),
    )
    assert any(x["code"] == "BANK_HOLIDAY" and "Carter" in x["detail"] for x in iv)
