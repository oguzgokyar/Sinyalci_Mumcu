"""T3 — Piyasa takvimi kapısı otopilotta: yalnızca yeni işlem engellenir, yönetim sürer; varsayılan kapalı."""
import json
from datetime import datetime, timezone

import pytest

from src.common.clock import SimClock
from src.common.settings_schema import MarketCalendarGuardConfig
from src.execution.autopilot_engine import AutopilotEngine, MARKET_CALENDAR_KV_KEY
from src.storage.db_manager import DatabaseManager

from helpers_ap import FakeScreener, cand

UTC = timezone.utc
THANKSGIVING = datetime(2026, 11, 26, 10, 0, tzinfo=UTC)   # 05:00 NY, CME açık, ABD tatili
UK_HOLIDAY = datetime(2026, 8, 31, 10, 0, tzinfo=UTC)      # İngiltere Yaz tatili


class _News:
    def __init__(self, holidays=None):
        self._h = holidays or {}
        self.guard = None

    def blocks_new_trade(self, symbol, now=None):
        return None

    def is_stale(self, now=None):
        return False

    def holidays(self):
        return dict(self._h)


def make(tmp_path, now, cfg=None, holidays=None, prices=None):
    clock = SimClock(now)
    db = DatabaseManager(sqlite_path=str(tmp_path / "s.db"), duckdb_path=str(tmp_path / "a.duckdb"), clock=clock)
    if cfg is not None:
        db.set_kv(MARKET_CALENDAR_KV_KEY, cfg.model_dump_json())
    px = prices if prices is not None else {"GBPUSD": 1.31, "EURUSD": 1.10, "XAUUSD": 3500.0}
    eng = AutopilotEngine(db=db, screener=FakeScreener(), news_service=_News(holidays), clock=clock,
                          price_source=lambda s: px.get(s.upper()), rollover_fn=lambda dt: False)
    return eng, db, clock, px


def c(sym, price, now):
    return cand(sym, price=price, atr14=price * 0.002, bar_time=now.replace(minute=0).isoformat(), updated_at=now.isoformat())


def _cycle(eng, cands):
    import asyncio
    eng.screener.next_candidates = cands
    return asyncio.run(eng.run_cycle())


def test_disabled_by_default_behaviour_unchanged(tmp_path):
    eng, db, _, _ = make(tmp_path, THANKSGIVING)
    assert eng.calendar_cfg.enabled is False
    res = _cycle(eng, [c("XAUUSD", 3500.0, THANKSGIVING)])
    assert res["trades_opened"] == 1


def test_blocks_new_entry_on_holiday(tmp_path):
    eng, db, _, _ = make(tmp_path, THANKSGIVING, MarketCalendarGuardConfig(enabled=True))
    res = _cycle(eng, [c("XAUUSD", 3500.0, THANKSGIVING)])
    assert res["trades_opened"] == 0 and not db.get_open_trades()
    b = res["blocked"][0]
    assert b["reason"] == "HOLIDAY" and "Şükran" in b["detail"] and b["symbol"] == "XAUUSD"
    assert db.get_signals(limit=10) == []          # haber karartması gibi: sinyal de üretilmez


def test_only_affected_symbols_blocked(tmp_path):
    eng, db, _, _ = make(tmp_path, UK_HOLIDAY, MarketCalendarGuardConfig(enabled=True))
    res = _cycle(eng, [c("GBPUSD", 1.31, UK_HOLIDAY), c("EURUSD", 1.10, UK_HOLIDAY)])
    assert [t["symbol"] for t in db.get_open_trades()] == ["EURUSD"]
    assert [(b["symbol"], b["reason"]) for b in res["blocked"]] == [("GBPUSD", "HOLIDAY")]


def test_open_positions_still_managed_on_holiday(tmp_path):
    from helpers_ap import open_trade
    eng, db, clock, px = make(tmp_path, THANKSGIVING, MarketCalendarGuardConfig(enabled=True))
    open_trade(db, symbol="GBPUSD", entry=1.3100, sl=1.3080, tp=1.3140)
    px["GBPUSD"] = 1.3075
    closed = eng.manage_positions()
    assert closed and db.get_open_trades() == []


def test_market_closed_and_ny_rollover(tmp_path):
    cme_break = datetime(2026, 12, 1, 22, 30, tzinfo=UTC)   # Salı 17:30 NY
    eng, db, _, _ = make(tmp_path, cme_break, MarketCalendarGuardConfig(enabled=True))
    res = _cycle(eng, [c("XAUUSD", 3500.0, cme_break), c("EURUSD", 1.10, cme_break)])
    assert ("XAUUSD", "MARKET_CLOSED") in [(b["symbol"], b["reason"]) for b in res["blocked"]]
    assert [t["symbol"] for t in db.get_open_trades()] == ["EURUSD"]   # FX açık, rollover bitti (17:15 NY)
    roll = datetime(2026, 12, 2, 21, 55, tzinfo=UTC)          # 16:55 NY (kış)
    eng2, db2, _, _ = make(tmp_path / "r", roll, MarketCalendarGuardConfig(enabled=True, rollover_mode="ny"))
    res2 = _cycle(eng2, [c("GBPUSD", 1.31, roll)])
    assert res2["blocked"][0]["reason"] == "ROLLOVER" and not db2.get_open_trades()


def test_ny_rollover_replaces_fixed_utc_window(tmp_path):
    winter_old_window = datetime(2026, 12, 2, 20, 55, tzinfo=UTC)   # kışın eski UTC kuralı normal saati engellerdi
    eng, db, _, _ = make(tmp_path, winter_old_window, MarketCalendarGuardConfig(enabled=True, rollover_mode="ny"))
    eng.rollover_fn = lambda dt: True                                 # eski kural "rollover" diyor
    res = _cycle(eng, [c("GBPUSD", 1.31, winter_old_window)])
    assert res["trades_opened"] == 1


def test_rollover_block_is_reported_with_guard_disabled(tmp_path):
    roll = datetime(2026, 12, 2, 20, 55, tzinfo=UTC)
    eng, db, _, _ = make(tmp_path, roll)
    eng.rollover_fn = lambda dt: True
    res = _cycle(eng, [c("GBPUSD", 1.31, roll)])
    assert res["trades_opened"] == 0 and res["blocked"] == [{"symbol": "GBPUSD", "reason": "ROLLOVER", "detail": "20:50–21:15 UTC"}]


def test_ff_holiday_used_live(tmp_path):
    day = datetime(2026, 3, 11, 10, 0, tzinfo=UTC)
    from datetime import date
    eng, db, _, _ = make(tmp_path, day, MarketCalendarGuardConfig(enabled=True),
                         holidays={("USD", date(2026, 3, 11)): "FF: Bank Holiday"})
    res = _cycle(eng, [c("EURUSD", 1.10, day)])
    assert res["blocked"][0]["reason"] == "HOLIDAY" and "FF" in res["blocked"][0]["detail"]


def test_corrupt_kv_falls_back_and_save_applies(tmp_path):
    eng, db, _, _ = make(tmp_path, THANKSGIVING)
    db.set_kv(MARKET_CALENDAR_KV_KEY, "{bozuk")
    eng._load_config()
    assert eng.calendar_cfg == MarketCalendarGuardConfig()
    saved = eng.save_market_calendar_config(MarketCalendarGuardConfig(enabled=True, block_year_end=True))
    assert eng.calendar_cfg.enabled and json.loads(db.get_kv(MARKET_CALENDAR_KV_KEY))["block_year_end"] is True
    assert saved.enabled
