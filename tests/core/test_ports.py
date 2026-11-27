"""BT2.1 — Saat, fiyat kaynağı, UID ve DB saati portları. Canlı varsayılanlar davranışı değiştirmez."""
import ast
import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path

from helpers_ap import cand

from src.common.clock import SimClock

UTC = timezone.utc
ROOT = Path(__file__).resolve().parents[2]


def _wallclock_calls(path: Path, allowed_funcs=()):
    tree = ast.parse(path.read_text())
    bad = []

    class V(ast.NodeVisitor):
        stack = []

        def visit_FunctionDef(self, n):
            self.stack.append(n.name)
            self.generic_visit(n)
            self.stack.pop()

        def visit_Call(self, n):
            f = n.func
            if isinstance(f, ast.Attribute) and f.attr in ("now", "utcnow") and \
                    isinstance(f.value, ast.Name) and f.value.id == "datetime":
                if not (self.stack and self.stack[-1] in allowed_funcs):
                    bad.append((n.lineno, self.stack[-1] if self.stack else "<module>"))
            self.generic_visit(n)

    V().visit(tree)
    return bad


def test_no_wallclock_in_engine_and_db():
    assert _wallclock_calls(ROOT / "src/execution/autopilot_engine.py", allowed_funcs=("_utcnow",)) == []
    assert _wallclock_calls(ROOT / "src/storage/db_manager.py") == []


def _sim_engine(tmp_path, t0, prices):
    from src.execution.autopilot_engine import AutopilotEngine
    from src.storage.db_manager import DatabaseManager
    from helpers_ap import FakeScreener
    clock = SimClock(t0)
    db = DatabaseManager(sqlite_path=str(tmp_path / "s.db"), duckdb_path=str(tmp_path / "a.duckdb"), clock=clock)
    n = {"i": 0}

    def uid(sym):
        n["i"] += 1
        return f"#BT-{sym}-{n['i']}"

    class NoNews:
        guard = None

        def blocks_new_trade(self, symbol, now=None):
            return None

    eng = AutopilotEngine(db=db, screener=FakeScreener(), news_service=NoNews(), clock=clock,
                          price_source=lambda s: prices.get(s.upper()), uid_fn=uid,
                          rollover_fn=lambda dt: False)
    return eng, db, clock


def test_engine_uses_sim_clock_everywhere(tmp_path):
    t0 = datetime(2025, 3, 4, 10, 5, tzinfo=UTC)
    prices = {"EURUSD": 1.08}
    eng, db, clock = _sim_engine(tmp_path, t0, prices)
    eng.toggle_autopilot(True)
    eng.screener.next_candidates = [cand(ticker="EURUSD", price=1.08, score=80, atr14=0.001,
                                         bar_time="2025-03-04T10:00:00+00:00")]
    asyncio.run(eng.run_cycle())
    t = db.get_open_trades()[0]
    assert t["entry_time"].startswith("2025-03-04T10:05")
    assert t["signal_uid"] == "#BT-EURUSD-1"
    clock.set(t0 + timedelta(hours=3))
    prices["EURUSD"] = 1.0770
    closed = eng.manage_positions()
    assert closed[0]["reason"] == "SL_HIT"
    s = eng.get_operations_summary()
    assert s.daily_loss_count == 1  # günlük toplam sim saatine göre
    assert eng.is_in_cooldown("EURUSD")  # sim saatine göre 15 dk
    clock.set(t0 + timedelta(hours=4))
    assert not eng.is_in_cooldown("EURUSD")


def test_price_source_used_for_entry(tmp_path):
    t0 = datetime(2025, 3, 4, 10, 5, tzinfo=UTC)
    eng, db, clock = _sim_engine(tmp_path, t0, {"EURUSD": 1.0812})
    eng.toggle_autopilot(True)
    eng.screener.next_candidates = [cand(ticker="EURUSD", price=1.0812, score=80, atr14=0.001,
                                         bar_time="2025-03-04T10:00:00+00:00")]
    asyncio.run(eng.run_cycle())
    assert db.get_open_trades()[0]["entry_price"] == 1.0812


def test_stale_bar_judged_by_sim_clock(tmp_path):
    t0 = datetime(2025, 3, 4, 10, 30, tzinfo=UTC)
    eng, db, clock = _sim_engine(tmp_path, t0, {"EURUSD": 1.08})
    eng.toggle_autopilot(True)
    eng.screener.next_candidates = [cand(ticker="EURUSD", price=1.08, score=80, atr14=0.001,
                                         bar_time="2025-03-04T08:00:00+00:00")]
    r = asyncio.run(eng.run_cycle())
    assert ("EURUSD", "FEED_STALE") in [(b["symbol"], b["reason"]) for b in r["blocked"]]
