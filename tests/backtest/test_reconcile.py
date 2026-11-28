"""BT4 — V4 mutabakat yapı taşları: geçmiş haber, başlangıç durumu, canlı↔backtest eşleştirme."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from src.backtest.market import HistoricalMarket
from src.backtest.runner import BacktestRunner, RunConfig

from test_runner import T0, const_path, flat_m1, scripted_scorer

UTC = timezone.utc


def test_historical_news_blackout_same_rule_as_live(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_NEWS_ARCHIVE_DIR", str(tmp_path))
    ev = [{"title": "CPI m/m", "country": "USD", "date": "2026-03-02T08:30:00-05:00", "impact": "High"},
          {"title": "Low", "country": "USD", "date": "2026-03-02T10:00:00-05:00", "impact": "Low"}]
    (tmp_path / "2026-W10.json").write_text(json.dumps({"events": ev}))
    from src.backtest.news import HistoricalNews, load_events
    n = HistoricalNews(load_events())
    assert n.blocks_new_trade("EURUSD", datetime(2026, 3, 2, 13, 0, tzinfo=UTC)) == "NEWS_BLACKOUT"  # 45 dk önce
    assert n.blocks_new_trade("EURUSD", datetime(2026, 3, 2, 13, 50, tzinfo=UTC)) is None
    assert n.covered(datetime(2026, 3, 4, tzinfo=UTC)) and not n.covered(datetime(2026, 3, 20, tzinfo=UTC))


def test_news_blocks_in_replay(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_NEWS_ARCHIVE_DIR", str(tmp_path))
    from src.backtest.news import HistoricalNews
    news = HistoricalNews([{"title": "NFP", "country": "USD", "date": "2026-03-02T04:30:00-05:00", "impact": "High"}])
    market = HistoricalMarket({"EURUSD": flat_m1(const_path(120))})
    cfg = RunConfig(symbols=["EURUSD"], start=T0 + timedelta(minutes=60), end=T0 + timedelta(minutes=120), news=news)
    res = BacktestRunner(market, cfg, scorer=scripted_scorer({("EURUSD", 60, 70): ("BUY", 80, {})})).run()
    assert not res.trades and res.blocked[0]["reason"] == "NEWS_BLACKOUT"


def test_initial_state_hook_seeds_open_trade_and_cooldown():
    market = HistoricalMarket({"EURUSD": flat_m1(const_path(120))})

    def seed(db):
        db.set_kv("symbol_cooldowns", json.dumps({"EURUSD": (T0 + timedelta(minutes=90)).isoformat()}))

    cfg = RunConfig(symbols=["EURUSD"], start=T0 + timedelta(minutes=60), end=T0 + timedelta(minutes=120),
                    initial_state=seed)
    res = BacktestRunner(market, cfg, scorer=scripted_scorer({("EURUSD", 60, 120): ("BUY", 80, {})})).run()
    assert res.trades and res.trades[0]["entry_time"] >= (T0 + timedelta(minutes=90)).isoformat()


def test_reconcile_matching_rules():
    from src.backtest.reconcile import reconcile
    t = lambda sym, d, mins, reason: {"symbol": sym, "direction": d, "entry_time": (T0 + timedelta(minutes=mins)).isoformat(),
                                      "exit_reason": reason, "id": mins}
    live = [t("EURUSD", "BUY", 0, "SL_HIT"), t("XAUUSD", "SELL", 100, "TP1_HIT"), t("NAS100", "BUY", 300, "SL_HIT")]
    bt = [t("EURUSD", "BUY", 15, "SL_HIT"), t("XAUUSD", "SELL", 130, "TP1_HIT"), t("GBPUSD", "BUY", 50, "SL_HIT")]
    r = reconcile(live, bt, tol_min=20)
    assert r["entry_match_rate"] == pytest.approx(1 / 3) and r["exit_match_rate"] == pytest.approx(1.0)
    assert {x["symbol"] for x in r["live_only"]} == {"XAUUSD", "NAS100"} and r["bt_only"][0]["symbol"] in ("GBPUSD", "XAUUSD")
    assert r["passed"] is False


def test_reconcile_exit_ignores_trades_closing_after_window():
    from src.backtest.reconcile import reconcile
    until = T0 + timedelta(hours=10)
    live = [{"symbol": "EURUSD", "direction": "BUY", "entry_time": T0.isoformat(), "id": 1, "exit_reason": "SL_HIT",
             "exit_time": (until + timedelta(hours=5)).isoformat()}]
    bt = [{"symbol": "EURUSD", "direction": "BUY", "entry_time": T0.isoformat(), "exit_reason": None, "exit_time": None}]
    r = reconcile(live, bt, tol_min=20, until=until)
    assert r["exit_match_rate"] == 1.0 and r["pairs"][0]["exit_same"] is True


def test_seed_from_live_reconstructs_state_at_since(tmp_path):
    from src.backtest.reconcile import live_state_at
    from src.storage.db_manager import DatabaseManager
    from src.common.clock import SimClock
    since = T0 + timedelta(hours=2)
    clk = SimClock(T0)
    live = DatabaseManager(sqlite_path=str(tmp_path / "live.db"), duckdb_path=str(tmp_path / "l.duckdb"), clock=clk)
    a = live.record_trade("USDJPY", "SELL", 150.0, 150.5, 149.0, 1.0)            # since'te açık, sonra kapanır
    clk.set(T0 + timedelta(minutes=100))
    b = live.record_trade("EURUSD", "BUY", 1.1, 1.098, 1.104, 1.0)
    clk.set(T0 + timedelta(minutes=110))
    live.close_trade(b, 1.098, -200.0, "SL_HIT")                                   # cooldown 110+15 = 125 > 120
    clk.set(since + timedelta(hours=3))
    live.close_trade(a, 150.5, -220.0, "SL_HIT")
    live.set_kv("traded_zones", json.dumps({"EURUSD|BUY|z1": (T0 + timedelta(minutes=100)).isoformat(),
                                            "XAUUSD|BUY|z2": (since + timedelta(minutes=5)).isoformat()}))
    st = live_state_at(str(tmp_path / "live.db"), since, cooldown_min=15.0)
    assert [t["symbol"] for t in st["open_trades"]] == ["USDJPY"]
    assert st["cooldowns"] == {"EURUSD": (T0 + timedelta(minutes=125)).isoformat()}
    assert list(st["traded_zones"]) == ["EURUSD|BUY|z1"]
    sim = DatabaseManager(sqlite_path=str(tmp_path / "sim.db"), duckdb_path=str(tmp_path / "s.duckdb"), clock=SimClock(since))
    st["apply"](sim)
    o = sim.get_open_trades()
    assert len(o) == 1 and o[0]["entry_time"] == T0.isoformat() and o[0]["symbol"] == "USDJPY"
    assert json.loads(sim.get_kv("symbol_cooldowns"))["EURUSD"].startswith("2026-03-02T10:05")


def test_reconcile_cli_kv_overrides_restore_window_config():
    """V4: canlı KV bugünkünü verir; pencerede geçerli ayar --kv KEY=JSON ile geri yüklenir."""
    from scripts.bt_reconcile import apply_kv_overrides
    kv = {"market_calendar_guard": '{"enabled": true}', "reentry_cooldown_min": "15"}
    out = apply_kv_overrides(kv, ['market_calendar_guard={"enabled": false}'])
    assert out["market_calendar_guard"] == '{"enabled": false}' and out["reentry_cooldown_min"] == "15"
    assert kv["market_calendar_guard"] == '{"enabled": true}'            # girdi değişmez
    import pytest
    with pytest.raises(SystemExit):
        apply_kv_overrides(kv, ["bozuk"])
