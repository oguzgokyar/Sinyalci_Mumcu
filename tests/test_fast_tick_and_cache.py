# tests/test_fast_tick_and_cache.py
import sqlite3
from src.storage.db_manager import DatabaseManager


def test_db_open_trades_cache_hits_and_invalidates_on_mutations(tmp_path, monkeypatch):
    db = DatabaseManager(
        sqlite_path=str(tmp_path / "t.db"),
        duckdb_path=str(tmp_path / "a.duckdb"),
    )
    assert db.get_open_trades() == []

    real_connect = sqlite3.connect
    connect_calls = []

    def counting_connect(*args, **kwargs):
        connect_calls.append(args[0])
        return real_connect(*args, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", counting_connect)

    # Önbellekten gelmeli: 0 SQLite bağlantısı
    assert db.get_open_trades() == []
    assert db.get_open_trades() == []
    assert len(connect_calls) == 0

    # record_trade önbelleği geçersiz kılar
    tid = db.record_trade(
        symbol="EURUSD", direction="BUY", entry_price=1.1000,
        stop_loss=1.0950, take_profit=1.1100, lot_size=0.1,
    )
    trades = db.get_open_trades()
    assert len(trades) == 1 and trades[0]["id"] == tid
    before = len(connect_calls)
    assert db.get_open_trades()[0]["id"] == tid
    assert len(connect_calls) == before

    # update_trade_fsm ve close_trade önbelleği geçersiz kılar
    db.update_trade_fsm(tid, "RISK_FREE", stop_loss=1.1000)
    assert db.get_open_trades()[0]["fsm_state"] == "RISK_FREE"
    assert db.close_trade(tid, exit_price=1.1100, pnl=100.0, exit_reason="TP1_HIT") is True
    assert db.get_open_trades() == []


def test_autopilot_manage_symbol_on_tick_closes_matching_symbol_immediately(tmp_path):
    from src.execution.autopilot_engine import AutopilotEngine
    from src.execution.screener_engine import ScreenerEngine
    from src.storage.db_manager import DatabaseManager

    db = DatabaseManager(
        sqlite_path=str(tmp_path / "t2.db"),
        duckdb_path=str(tmp_path / "a2.duckdb"),
    )
    eng = AutopilotEngine(db=db, screener=ScreenerEngine())
    tid = db.record_trade(
        symbol="NAS100", direction="BUY", entry_price=27000.0,
        stop_loss=26950.0, take_profit=27100.0, lot_size=1.0,
    )
    assert eng.manage_symbol_on_tick("EURUSD", 1.1000) == []
    assert eng.manage_symbol_on_tick("NAS100", 27050.0) == []
    assert len(db.get_open_trades()) == 1

    closed = eng.manage_symbol_on_tick("USTEC", 27101.0)
    assert len(closed) == 1
    assert closed[0]["id"] == tid
    assert closed[0]["reason"] == "TP1_HIT"
    assert db.get_open_trades() == []

    # Çift kapanış yok
    assert eng.manage_symbol_on_tick("NAS100", 27101.0) == []


def test_ws_hub_broadcast_skips_json_when_no_clients(monkeypatch):
    import asyncio
    import json
    from src.api.websocket_hub import WebSocketHub

    hub = WebSocketHub()
    called = []
    monkeypatch.setattr(json, "dumps", lambda *a, **k: called.append(1) or "{}")
    asyncio.run(hub.broadcast("market_tick", {"symbol": "EURUSD", "current_price": 1.1}))
    assert called == []


def test_prepend_archive_bars_caches_parquet_reads(tmp_path, monkeypatch):
    from datetime import datetime, timezone, timedelta
    import polars as pl
    import src.ingestion.live_feed as lf
    from src.common.types import OHLCVBar, TimeFrame

    bdir = tmp_path / "biquote" / "EURUSD" / "5m"
    bdir.mkdir(parents=True)
    base_ts = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
    df = pl.DataFrame({
        "ts": [base_ts + timedelta(minutes=15 * i) for i in range(20)],
        "open": [1.08] * 20, "high": [1.081] * 20, "low": [1.079] * 20,
        "close": [1.0805] * 20, "volume": [100.0] * 20,
    })
    df.write_parquet(bdir / "2026-12.parquet")
    monkeypatch.setattr("src.backtest.paths.market_dir", lambda: tmp_path)
    lf._ARCHIVE_PREFIX_CACHE.clear()

    live_start = base_ts + timedelta(minutes=15 * 20)
    live_bars = [
        OHLCVBar(
            symbol="EURUSD", timeframe=TimeFrame.M15,
            timestamp=live_start + timedelta(minutes=15 * j),
            open=1.09, high=1.091, low=1.089, close=1.0905, volume=100.0,
        )
        for j in range(10)
    ]

    reads = []
    real_read = pl.read_parquet
    monkeypatch.setattr(pl, "read_parquet", lambda p: reads.append(p) or real_read(p))

    res1 = lf._prepend_biquote_archive_bars("EURUSD", TimeFrame.M15, live_bars, 25)
    res2 = lf._prepend_biquote_archive_bars("EURUSD", TimeFrame.M15, live_bars, 25)
    assert len(res1) == 25 and len(res2) == 25
    assert len(reads) == 1


def test_live_engine_invokes_on_fast_tick_for_all_watchlist_symbols():
    from src.ingestion.live_feed import LiveMarketEngine

    seen = []
    eng = LiveMarketEngine(primary_symbol="EURUSD", on_fast_tick=lambda t: seen.append(t["symbol"]))
    eng.on_ws_tick({"symbol": "USTEC", "mid": 27000.0, "bid": 26999.5, "spread_pips": 0.6, "epoch": 1.0})
    assert seen == ["USTEC"]


def test_screener_reuses_closed_h1_bars_within_same_hour_and_refreshes_on_new_hour(monkeypatch):
    from datetime import datetime, timezone, timedelta
    import src.execution.screener_engine as se
    from src.common.settings_schema import ChainExperimentConfig
    from src.common.types import OHLCVBar, TimeFrame

    class FakeWS:
        def __init__(self, px):
            self.px = px

        def get_latest_tick(self, symbol, max_age_seconds=None):
            return {"symbol": symbol, "mid": self.px, "bid": self.px, "epoch": 9999999999.0}

    class FakeNow:
        def __init__(self, dt):
            self.dt = dt

    fake_now = FakeNow(datetime(2026, 12, 4, 9, 10, tzinfo=timezone.utc))

    class FrozenDT(datetime):
        @classmethod
        def now(cls, tz=None):
            return fake_now.dt

    monkeypatch.setattr(se, "datetime", FrozenDT)

    fetches = []

    def fake_fetch_bars(ticker, tf, limit=100, closed_only=False):
        fetches.append((ticker, limit, closed_only))
        end_closed = fake_now.dt.replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)
        start = end_closed - timedelta(hours=24)
        return [
            OHLCVBar(
                symbol=ticker, timeframe=tf, timestamp=start + timedelta(hours=i),
                open=1.08, high=1.082, low=1.078, close=1.081, volume=100.0, is_open=False,
            )
            for i in range(25)
        ]

    monkeypatch.setattr(se, "fetch_biquote_bars", fake_fetch_bars)
    ws = FakeWS(1.0815)
    eng = se.ScreenerEngine(watchlist=["EURUSD"], ws_client=ws)
    eng.exp_cfg = ChainExperimentConfig(strategy_core="sweep_reversal", closed_only=True)

    c1 = eng.analyze_symbol("EURUSD", TimeFrame.H1)
    ws.px = 1.0830
    c2 = eng.analyze_symbol("EURUSD", TimeFrame.H1)
    assert len(fetches) == 1
    assert c1.price == 1.0815 and c2.price == 1.083
    assert len(eng.last_bars["EURUSD"]) == 25

    fake_now.dt = datetime(2026, 12, 4, 10, 0, 15, tzinfo=timezone.utc)
    eng.analyze_symbol("EURUSD", TimeFrame.H1)
    assert len(fetches) == 2

    # force_refresh=True önbelleği aşar
    eng.analyze_symbol("EURUSD", TimeFrame.H1, force_refresh=True)
    assert len(fetches) == 3


def test_tick_coalescer_skips_when_no_clients_and_dedups_unchanged():
    import asyncio
    from src.api.main import TickStreamCoalescer

    sent = []

    class FakeHub:
        def __init__(self):
            self.active_connections = []

        async def broadcast(self, event_type, data):
            sent.append((event_type, data))

    hub = FakeHub()
    coalescer = TickStreamCoalescer(hub, flush_interval=0.02)

    # Bağlı istemci yok -> kuyruklamaz
    coalescer.enqueue("EURUSD", {"symbol": "EURUSD", "current_price": 1.08, "updated_at": "t1"})
    assert len(coalescer.pending) == 0

    # Bağlı istemci var -> aynı tick tekil kalır, değişen tick yayınlanır
    hub.active_connections = ["client1"]

    async def run():
        task = asyncio.create_task(coalescer.flush_loop())
        coalescer.enqueue("EURUSD", {"symbol": "EURUSD", "current_price": 1.08, "updated_at": "t1"})
        coalescer.enqueue("EURUSD", {"symbol": "EURUSD", "current_price": 1.081, "updated_at": "t2"})
        await asyncio.sleep(0.06)
        # Aynı fiyat+zaman tekrar gönderilmez
        coalescer.enqueue("EURUSD", {"symbol": "EURUSD", "current_price": 1.081, "updated_at": "t2"})
        await asyncio.sleep(0.05)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    asyncio.run(run())
    assert len(sent) == 1
    assert sent[0][0] == "market_tick"
    assert sent[0][1]["current_price"] == 1.081


def test_fast_tick_handler_resolves_alias_and_triggers_instant_exit(tmp_path):
    import asyncio
    from src.api.main import TickStreamCoalescer, make_fast_tick_handler
    from src.execution.autopilot_engine import AutopilotEngine
    from src.execution.screener_engine import ScreenerEngine
    from src.ingestion.live_feed import LiveMarketEngine
    from src.storage.db_manager import DatabaseManager

    sent = []

    class FakeHub:
        def __init__(self):
            self.active_connections = ["c1"]

        async def broadcast(self, event_type, data):
            sent.append((event_type, data))

    db = DatabaseManager(sqlite_path=str(tmp_path / "m.db"), duckdb_path=str(tmp_path / "m.duckdb"))
    ap = AutopilotEngine(db=db, screener=ScreenerEngine(watchlist=["NAS100", "EURUSD"]))
    ap.set_watchlist(["NAS100", "EURUSD"])
    db.record_trade(
        symbol="NAS100", direction="BUY", entry_price=27000.0,
        stop_loss=26900.0, take_profit=27100.0, lot_size=1.0,
    )
    le = LiveMarketEngine(primary_symbol="EURUSD")
    hub = FakeHub()
    coalescer = TickStreamCoalescer(hub, flush_interval=0.02)

    async def run():
        handler = make_fast_tick_handler(le, ap, hub, coalescer)
        task = asyncio.create_task(coalescer.flush_loop())
        handler({"symbol": "USTEC", "mid": 27105.0, "bid": 27104.5, "spread_pips": 0.63, "timestamp": "2026-12-04T09:30:00+00:00"})
        await asyncio.sleep(0.06)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    asyncio.run(run())
    assert db.get_open_trades() == []
    events = [ev for ev, _ in sent]
    assert "signals_tick" in events
    assert "positions_tick" in events
    assert "market_tick" in events
    mt_payload = [d for ev, d in sent if ev == "market_tick"][0]
    assert mt_payload["symbol"] == "NAS100"
    assert mt_payload["current_price"] == 27105.0




