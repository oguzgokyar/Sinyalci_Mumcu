"""Piyasa takvimi: kural tabanlı tatiller (US/UK/TARGET2/JP), seans kapanışları, NY saatli rollover."""
from datetime import date, datetime, timezone

import pytest

from src.common import market_calendar as mc

UTC = timezone.utc

NYSE = {  # NYSE resmi tam tatil listesi
    2023: ["2023-01-02", "2023-01-16", "2023-02-20", "2023-04-07", "2023-05-29", "2023-06-19", "2023-07-04",
           "2023-09-04", "2023-11-23", "2023-12-25"],
    2024: ["2024-01-01", "2024-01-15", "2024-02-19", "2024-03-29", "2024-05-27", "2024-06-19", "2024-07-04",
           "2024-09-02", "2024-11-28", "2024-12-25"],
    2025: ["2025-01-01", "2025-01-09", "2025-01-20", "2025-02-17", "2025-04-18", "2025-05-26", "2025-06-19",
           "2025-07-04", "2025-09-01", "2025-11-27", "2025-12-25"],
    2026: ["2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19", "2026-07-03",
           "2026-09-07", "2026-11-26", "2026-12-25"],
}


@pytest.mark.parametrize("year", sorted(NYSE))
def test_us_holidays_match_nyse(year):
    got = sorted(d.isoformat() for d in mc.holidays("USD", year))
    assert got == NYSE[year]


def test_us_new_year_on_saturday_not_observed_on_friday():
    assert date(2021, 12, 31) not in mc.holidays("USD", 2021) and date(2022, 1, 1) not in mc.holidays("USD", 2022)


def test_us_early_closes():
    assert sorted(d.isoformat() for d in mc.early_closes("USD", 2025)) == ["2025-07-03", "2025-11-28", "2025-12-24"]
    assert sorted(d.isoformat() for d in mc.early_closes("USD", 2026)) == ["2026-11-27", "2026-12-24"]  # 3 Tem tatil


UK = {  # gov.uk İngiltere ve Galler resmi tatilleri
    2023: ["2023-01-02", "2023-04-07", "2023-04-10", "2023-05-01", "2023-05-08", "2023-05-29", "2023-08-28",
           "2023-12-25", "2023-12-26"],
    2024: ["2024-01-01", "2024-03-29", "2024-04-01", "2024-05-06", "2024-05-27", "2024-08-26", "2024-12-25", "2024-12-26"],
    2025: ["2025-01-01", "2025-04-18", "2025-04-21", "2025-05-05", "2025-05-26", "2025-08-25", "2025-12-25", "2025-12-26"],
    2026: ["2026-01-01", "2026-04-03", "2026-04-06", "2026-05-04", "2026-05-25", "2026-08-31", "2026-12-25", "2026-12-28"],
}


@pytest.mark.parametrize("year", sorted(UK))
def test_uk_bank_holidays(year):
    assert sorted(d.isoformat() for d in mc.holidays("GBP", year)) == UK[year]


def test_target2_closing_days_weekdays_only():
    assert sorted(d.isoformat() for d in mc.holidays("EUR", 2025)) == [
        "2025-01-01", "2025-04-18", "2025-04-21", "2025-05-01", "2025-12-25", "2025-12-26"]
    assert date(2026, 12, 26) not in mc.holidays("EUR", 2026)  # Cumartesi


JP = {  # Cabinet Office (内閣府) ulusal tatiller + banka tatilleri (1-3 Oca, 31 Ara), hafta içi olanlar
    2024: ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-08", "2024-02-12", "2024-02-23", "2024-03-20",
           "2024-04-29", "2024-05-03", "2024-05-06", "2024-07-15", "2024-08-12", "2024-09-16", "2024-09-23",
           "2024-10-14", "2024-11-04", "2024-12-31"],
    2025: ["2025-01-01", "2025-01-02", "2025-01-03", "2025-01-13", "2025-02-11", "2025-02-24", "2025-03-20",
           "2025-04-29", "2025-05-05", "2025-05-06", "2025-07-21", "2025-08-11", "2025-09-15", "2025-09-23",
           "2025-10-13", "2025-11-03", "2025-11-24", "2025-12-31"],
    2026: ["2026-01-01", "2026-01-02", "2026-01-12", "2026-02-11", "2026-02-23", "2026-03-20", "2026-04-29",
           "2026-05-04", "2026-05-05", "2026-05-06", "2026-07-20", "2026-08-11", "2026-09-21", "2026-09-22",
           "2026-09-23", "2026-10-12", "2026-11-03", "2026-11-23", "2026-12-31"],
}


@pytest.mark.parametrize("year", sorted(JP))
def test_japan_holidays_weekdays(year):
    assert sorted(d.isoformat() for d in mc.holidays("JPY", year)) == JP[year]


def _u(s):
    return datetime.fromisoformat(s).replace(tzinfo=UTC)


def test_holiday_info_maps_symbol_to_markets_utc_day():
    assert mc.holiday_info("XAUUSD", _u("2026-11-26T02:21")).name == "Şükran Günü"
    assert mc.holiday_info("NAS100", _u("2026-11-26T23:59")).ccy == "USD"
    assert mc.holiday_info("EURUSD", _u("2026-11-25T23:59")) is None
    assert mc.holiday_info("GBPUSD", _u("2026-08-31T10:00")).ccy == "GBP"      # yalnız İngiltere tatili
    assert mc.holiday_info("EURUSD", _u("2026-08-31T10:00")) is None
    assert mc.holiday_info("USDJPY", _u("2026-09-22T03:00")).ccy == "JPY"
    early = mc.holiday_info("NAS100", _u("2026-11-27T15:00"))
    assert early.kind == "early" and early.name == "Kara Cuma"
    assert mc.holiday_info("EURUSD", _u("2026-12-29T10:00")).kind == "year_end"


def test_extra_ff_holidays_are_added():
    extra = {("USD", date(2026, 3, 11)): "FF: Bank Holiday"}
    assert mc.holiday_info("EURUSD", _u("2026-03-11T10:00"), extra=extra).name == "FF: Bank Holiday"


@pytest.mark.parametrize("sym,ts,closed", [
    ("EURUSD", "2026-11-28T12:00", True),      # Cumartesi
    ("EURUSD", "2026-11-29T21:59", True),      # Pazar 16:59 NY (kış) — açılmadı
    ("EURUSD", "2026-11-29T22:01", False),     # Pazar 17:01 NY — FX açık
    ("XAUUSD", "2026-11-29T22:30", True),      # CME Pazar 18:00 NY'de açılır
    ("XAUUSD", "2026-11-29T23:01", False),
    ("XAUUSD", "2026-12-01T22:30", True),      # Salı CME günlük arası 17:00–18:00 NY (kış 22–23 UTC)
    ("XAUUSD", "2026-07-01T21:30", True),      # yaz: 21–22 UTC
    ("NAS100", "2026-12-01T21:20", True),      # endeks: 16:15–18:00 NY ara
    ("EURUSD", "2026-12-01T22:30", False),     # FX'te günlük ara yok
    ("EURUSD", "2026-11-27T21:59", False),     # Cuma 16:59 NY açık
    ("EURUSD", "2026-11-27T22:01", True),      # Cuma 17:00 NY sonrası kapalı
    ("XAUUSD", "2026-04-03T12:00", True),      # Kutsal Cuma CME kapalı
    ("EURUSD", "2026-12-25T12:00", True),      # Noel: FX fiilen kapalı
    ("EURUSD", "2026-12-24T22:30", True),      # 24.12 17:30 NY: 25.12 seansı başladı → kapalı
    ("EURUSD", "2026-12-24T21:30", False),     # 24.12 16:30 NY: açık (erken kapanış ayrı kural)
    ("EURUSD", "2026-12-31T22:30", True),      # 31.12 17:30 NY: Yılbaşı seansı → kapalı
    ("XAUUSD", "2025-12-25T23:30", False),     # 25.12.2025 Perş 18:30 NY: CME 26.12 seansı açık
    ("NAS100", "2025-07-03T18:00", True),      # ABD erken kapanış (3 Tem) 14:00 NY: CME durdu (veride 12:58 NY'de bitiyor)
    ("NAS100", "2025-07-03T16:30", False),     # 12:30 NY açık
    ("EURUSD", "2025-07-03T18:00", False),     # FX erken kapanışta durmaz
    ("XAUUSD", "2026-11-27T19:00", True),      # Kara Cuma 14:00 NY: CME durdu
    ("NAS100", "2026-11-26T19:00", True),      # Şükran: CME 13:00 NY'de durur
    ("NAS100", "2026-11-26T17:00", False),     # 12:00 NY açık
])
def test_market_closed_sessions(sym, ts, closed):
    assert (mc.market_closed(sym, _u(ts)) is not None) is closed


def test_rollover_follows_new_york_time():
    assert mc.in_rollover(_u("2026-07-01T20:55"), "ny") and not mc.in_rollover(_u("2026-07-01T21:20"), "ny")
    assert mc.in_rollover(_u("2026-12-01T21:55"), "ny") and not mc.in_rollover(_u("2026-12-01T20:55"), "ny")


@pytest.mark.parametrize("ts,hit", [("20:49:59", False), ("20:50:00", True), ("21:00:00", True),
                                    ("21:15:59", True), ("21:16:00", False), ("14:30:00", False)])
def test_rollover_utc_fixed_matches_legacy_live_window(ts, hit):
    """Tek tanım: canlıdaki live_feed.is_in_rollover_window ile birebir aynı sınırlar."""
    from src.ingestion.live_feed import is_in_rollover_window
    dt = _u(f"2026-12-01T{ts}")
    assert mc.in_rollover(dt, "utc_fixed") is hit
    assert is_in_rollover_window(dt) is hit


def test_rollover_applies_even_when_guard_disabled():
    from src.common.settings_schema import MarketCalendarGuardConfig as C
    off = C()
    assert off.rollover_mode == "utc_fixed"
    assert mc.evaluate("EURUSD", _u("2026-12-01T20:55"), off).code == "ROLLOVER"
    assert mc.evaluate("XAUUSD", _u("2026-11-26T10:00"), off) is None             # tatil kalkanı kapalı
    assert mc.evaluate("EURUSD", _u("2026-12-01T20:55"), off, rollover_fn=lambda dt: False) is None


def test_legacy_rollover_ny_time_key_migrates():
    from src.common.settings_schema import MarketCalendarGuardConfig as C
    assert C.model_validate({"rollover_ny_time": True}).rollover_mode == "ny"
    assert C.model_validate({"rollover_ny_time": False}).rollover_mode == "utc_fixed"
    assert "rollover_ny_time" not in C().model_dump()


def test_weekly_open_window():
    assert mc.in_weekly_open(_u("2026-11-29T23:30")) and not mc.in_weekly_open(_u("2026-11-30T00:30"))


def test_evaluate_respects_flags_and_order():
    from src.common.settings_schema import MarketCalendarGuardConfig as C
    off = C()
    assert off.enabled is False and mc.evaluate("XAUUSD", _u("2026-11-26T10:00"), off) is None
    on = C(enabled=True)
    assert mc.evaluate("XAUUSD", _u("2026-11-26T10:00"), on).code == "HOLIDAY"
    assert mc.evaluate("XAUUSD", _u("2026-12-01T22:30"), on).code == "MARKET_CLOSED"
    assert mc.evaluate("EURUSD", _u("2026-12-01T20:55"), on).code == "ROLLOVER"          # varsayılan utc_fixed
    assert mc.evaluate("EURUSD", _u("2026-12-01T21:55"), C(enabled=True, rollover_mode="ny")).code == "ROLLOVER"
    assert mc.evaluate("EURUSD", _u("2026-11-29T23:30"), on) is None                 # haftalık açılış varsayılan kapalı
    assert mc.evaluate("EURUSD", _u("2026-11-29T23:30"), C(enabled=True, block_weekly_open=True)).code == "WEEKLY_OPEN"
    assert mc.evaluate("NAS100", _u("2026-11-27T15:00"), on) is None                 # erken kapanış varsayılan serbest
    assert mc.evaluate("NAS100", _u("2026-11-27T15:00"), C(enabled=True, block_early_close=True)).code == "HOLIDAY_EARLY"
    assert mc.evaluate("XAUUSD", _u("2026-11-26T10:00"), C(enabled=True, block_holidays=False)) is None
