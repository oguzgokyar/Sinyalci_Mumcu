"""Tabanlar, veri yükleyici, spec/hash, kayıt (DuckDB) ve koşu hattı."""
import json
from datetime import datetime, timedelta, timezone

import polars as pl
import pytest

from src.backtest.market import HistoricalMarket
from src.backtest.eval.baselines import bracket_outcome, attach_baselines

UTC = timezone.utc
T0 = datetime(2026, 3, 2, 8, 0, tzinfo=UTC)


def m1(path):
    ts = [T0 + timedelta(minutes=i) for i in range(len(path))]
    o, h, l, c = zip(*path)
    return pl.DataFrame({"ts": ts, "open": o, "high": h, "low": l, "close": c, "volume": [1.0] * len(path)}
                        ).with_columns(pl.col("ts").dt.cast_time_unit("ms"))


def test_bracket_both_directions_and_random():
    p = 1.1
    path = [(p, p, p, p)] * 5 + [(p, 1.1045, 1.0999, 1.104)] + [(1.104,) * 4] * 5
    m = HistoricalMarket({"EURUSD": m1(path)})
    et = T0 + timedelta(minutes=5)
    assert bracket_outcome(m, "EURUSD", et, p, "BUY", 0.002, 0.004) == pytest.approx(2.0)
    assert bracket_outcome(m, "EURUSD", et, p, "SELL", 0.002, 0.004) == pytest.approx(-1.0)
    tr = [{"status": "CLOSED", "entry_time": et.isoformat(), "symbol": "EURUSD", "direction": "BUY",
           "entry_price": p, "stop_loss": p - 0.002, "take_profit": p + 0.004, "r_gross": 2.0}]
    info = attach_baselines(m, tr)
    assert tr[0]["r_random"] == pytest.approx(0.5) and info["sim_agreement"] == 1.0


def test_spec_hash_stable_and_sensitive():
    from src.backtest.spec import RunSpec
    a = RunSpec(name="base", symbols=["EURUSD"], start="2025-01-01", end="2025-02-01")
    b = RunSpec(name="base", symbols=["EURUSD"], start="2025-01-01", end="2025-02-01")
    c = RunSpec(name="base", symbols=["EURUSD"], start="2025-01-01", end="2025-02-01", cadence_min=1)
    assert a.spec_hash() == b.spec_hash() != c.spec_hash()


def test_holdout_refused_by_default():
    from src.backtest.spec import RunSpec, HoldoutLocked, HOLDOUT_START
    s = RunSpec(name="x", symbols=["EURUSD"], start="2026-07-01", end="2026-09-01")
    with pytest.raises(HoldoutLocked):
        s.check_holdout()
    RunSpec(name="x", symbols=["EURUSD"], start="2026-01-01", end=HOLDOUT_START).check_holdout()  # sınır serbest


def test_registry_persists_runs_and_counts_trials(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_BT_DUCKDB", str(tmp_path / "bt.duckdb"))
    from src.backtest.registry import Registry
    from src.backtest.spec import RunSpec
    reg = Registry()
    s = RunSpec(name="E02", symbols=["EURUSD"], start="2025-01-01", end="2025-02-01")
    rid = reg.save_run(s, {"n": 3, "expectancy_r": 0.1}, [{"symbol": "EURUSD", "r_net": 0.5}], [], git_commit="abc", data_hash="d")
    got = reg.get_run(rid)
    assert got["metrics"]["n"] == 3 and got["git_commit"] == "abc" and len(got["trades"]) == 1
    reg.save_run(s, {"n": 1}, [], [], git_commit="abc", data_hash="d")
    assert reg.trial_count("E02") == 2


def test_registry_retries_when_file_locked_by_other_process(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_BT_DUCKDB", str(tmp_path / "bt.duckdb"))
    import subprocess, sys, time
    from src.backtest.registry import Registry
    Registry()
    holder = subprocess.Popen([sys.executable, "-c",
                               f"import duckdb,time; c=duckdb.connect({str(tmp_path / 'bt.duckdb')!r}); time.sleep(2.5)"])
    time.sleep(1.0)
    t = time.time()
    assert Registry().experiments() == []  # kilit kalkana kadar bekler, hata vermez
    holder.wait()
    assert time.time() - t >= 0.5


def test_holdout_unlock_logged_once(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_BT_DUCKDB", str(tmp_path / "bt.duckdb"))
    from src.backtest.registry import Registry, HoldoutAlreadyUsed
    reg = Registry()
    reg.unlock_holdout("E02", note="son kontrol")
    with pytest.raises(HoldoutAlreadyUsed):
        reg.unlock_holdout("E02", note="tekrar")
    assert reg.holdout_log()[0]["experiment"] == "E02"


def test_load_market_with_spread_model(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_MARKET_DIR", str(tmp_path))
    from src.backtest.market_data import store
    from src.backtest.loader import load_market
    d = datetime(2026, 3, 3, 10, tzinfo=UTC)
    bid = pl.DataFrame({"ts": [d + timedelta(minutes=i) for i in range(60)], "open": [1.1] * 60, "high": [1.1001] * 60,
                        "low": [1.0999] * 60, "close": [1.1] * 60, "volume": [1.0] * 60}).with_columns(pl.col("ts").dt.cast_time_unit("ms"))
    ask = bid.with_columns([(pl.col(c) + 0.0002) for c in ("open", "high", "low", "close")])
    for side, df in (("BID", bid), ("ASK", ask)):
        p = store.day_path("EURUSD", side, d.date())
        p.parent.mkdir(parents=True, exist_ok=True)
        df.write_parquet(p)
    mk = load_market(["EURUSD"], d, d + timedelta(hours=1), warmup_days=0)
    assert mk.price("EURUSD", d + timedelta(minutes=10)) == pytest.approx(1.1001)
    assert mk.spread("EURUSD", d + timedelta(minutes=10)) == pytest.approx(0.0002)


def test_global_trial_counter(tmp_path, monkeypatch):
    """P0.5: tamamlanmış A/B karşılaştırmalarının toplamı (geçersizler hariç) — çoklu karşılaştırma uyarısı için."""
    monkeypatch.setenv("SINYALCI_BT_DUCKDB", str(tmp_path / "bt.duckdb"))
    from src.backtest.registry import Registry
    reg = Registry()
    reg.upsert_experiment("E01", "a", "red önerisi", "red", {"oos_result": {"delta": {}}})
    reg.upsert_experiment("E02", "b", "taslak", None, {})
    reg.upsert_experiment("E03", "c", "belirsiz önerisi", "belirsiz", {"oos_result": {}, "holdout_result": {}})
    reg.upsert_experiment("E04", "d", "red önerisi", "red", {"oos_result": {}})
    reg.invalidate_experiment("E04", "test")
    assert reg.trial_count_total() == 3          # E01 (1) + E03 (OOS + kilitli dönem = 2); taslak ve geçersiz sayılmaz
