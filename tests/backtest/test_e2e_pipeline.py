"""Uçtan uca: sentetik piyasa + senaryolu puanlayıcı ile run_spec → kayıt → rapor."""
from datetime import datetime, timedelta, timezone

import pytest

from src.backtest.market import HistoricalMarket
from src.backtest.spec import RunSpec

from test_runner import flat_m1, const_path, scripted_scorer, T0


def test_run_spec_end_to_end(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_BT_DUCKDB", str(tmp_path / "bt.duckdb"))
    from src.backtest.pipeline import run_spec
    from src.backtest.registry import Registry
    from src.backtest.report import run_report
    path = const_path(65) + [(1.1000, 1.1001, 1.0975, 1.0978)] + const_path(120, 1.0978)
    market = HistoricalMarket({"EURUSD": flat_m1(path)})
    spec = RunSpec(name="T", symbols=["EURUSD"], start=(T0 + timedelta(minutes=60)).isoformat()[:19],
                   end=(T0 + timedelta(minutes=180)).isoformat()[:19])
    out = run_spec(spec, market=market, kv_base={"reentry_cooldown_min": "15.0"},
                   scorer=scripted_scorer({("EURUSD", 60, 185): ("BUY", 80, {})}))
    got = Registry().get_run(out["run_id"])
    assert got["metrics"]["net"]["n"] >= 1 and len(got["trades"]) == len(out["trades"])
    assert got["metrics"]["sim_check"]["sim_agreement"] == 1.0
    md = run_report("Test", got["spec"], got["metrics"], out["run_id"])
    assert "Rastgele yön tabanı" in md and "haber_filtresi:: yok" in md


def test_run_spec_respects_holdout(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_BT_DUCKDB", str(tmp_path / "bt.duckdb"))
    from src.backtest.pipeline import run_spec
    from src.backtest.spec import HoldoutLocked
    with pytest.raises(HoldoutLocked):
        run_spec(RunSpec(name="T", symbols=["EURUSD"], start="2026-07-01", end="2026-10-01"),
                 market=HistoricalMarket({}), kv_base={})
