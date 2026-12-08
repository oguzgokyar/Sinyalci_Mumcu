"""TDD tests for src/backtest/result_view.py."""
import copy
from datetime import datetime, timezone

import pytest


def _make_trade(
    symbol: str,
    entry_time: str,
    exit_time: str,
    r_net: float,
    r_gross: float,
    pnl: float,
    direction: str = "BUY",
    status: str = "CLOSED",
    exit_reason: str = "TP",
    r_random=None,
):
    t = {
        "symbol": symbol,
        "direction": direction,
        "status": status,
        "entry_time": entry_time,
        "exit_time": exit_time,
        "r_net": r_net,
        "r_gross": r_gross,
        "pnl": pnl,
        "exit_reason": exit_reason,
    }
    if r_random is not None:
        t["r_random"] = r_random
    return t


def _sample_run(cost_mult: float = 1.0):
    trades = [
        _make_trade("XAUUSD", "2025-01-02T10:00:00+00:00", "2025-01-02T12:00:00+00:00", 2.0, 2.1, 200.0, r_random=0.1),
        _make_trade("EURUSD", "2025-01-03T10:00:00+00:00", "2025-01-03T12:00:00+00:00", -1.0, -0.95, -100.0, r_random=-0.2),
        _make_trade("GBPUSD", "2025-01-04T10:00:00+00:00", "2025-01-04T12:00:00+00:00", 10.0, 10.1, 1000.0, r_random=0.5),
    ]
    blocked = [
        {"reason": "ZONE_USED", "time": "2025-01-02T14:00:00+00:00", "symbol": "XAUUSD"},
        {"reason": "MAX_POS", "time": "2025-01-04T14:00:00+00:00", "symbol": "GBPUSD"},
    ]
    return {
        "id": 42,
        "experiment": "BASE",
        "arm": "A",
        "spec_hash": "hash42",
        "created_at": "2025-02-01T00:00:00+00:00",
        "spec": {
            "name": "BASE",
            "arm": "A",
            "symbols": ["XAUUSD", "EURUSD", "GBPUSD"],
            "start": "2025-01-01",
            "end": "2025-02-01",
            "cost_mult": cost_mult,
        },
        "metrics": {
            "net": {"n": 3, "total_r": 11.0, "expectancy_r": 3.6667},
            "accounting": {"ok": True, "sum_trade_pnl": 1100.0},
            "blocked_counts": {"ZONE_USED": 1, "MAX_POS": 1},
        },
        "trades": trades,
        "blocked": blocked,
    }


def test_build_run_result_view_filters_symbols_and_computes_metrics_without_mutating_source():
    from src.backtest.result_view import build_run_result_view

    run = _sample_run()
    snapshot = copy.deepcopy(run)

    view = build_run_result_view(run, symbols=["XAUUSD", "EURUSD"])

    assert view["kind"] == "run"
    assert view['test_info']['arms'][0]['run_id'] == run['id']
    assert view["selection"]["mode"] == "filtered"
    assert view["selection"]["is_filtered"] is True
    assert view["selection"]["selected_symbols"] == ["XAUUSD", "EURUSD"]
    assert view["selection"]["available_symbols"] == ["XAUUSD", "EURUSD", "GBPUSD"]

    arm = view["arms"]["A"]
    assert arm["run_id"] == 42
    net = arm["summary"]["net"]
    assert net["n"] == 2
    assert net["total_r"] == 1.0
    assert net["expectancy_r"] == 0.5
    assert net["win_rate"] == 50.0
    assert net["profit_factor"] == 2.0
    assert net["max_dd_r"] == 1.0
    assert set(net["by_symbol"]) == {"XAUUSD", "EURUSD"}
    assert set(net["by_year"]) == {"2025"}

    assert arm["summary"]["accounting"] is None
    assert arm["summary"]["selected_pnl_usd"] == 100.0
    assert view["availability"]["accounting_is_global"] is False

    assert arm["summary"]["blocked_counts"] == {"ZONE_USED": 1}
    assert len(arm["trades"]) == 2
    assert {t["symbol"] for t in arm["trades"]} == {"XAUUSD", "EURUSD"}
    assert all(t["run_id"] == 42 and t["arm"] == "A" for t in arm["trades"])

    assert [p["r"] for p in arm["equity"]] == [2.0, 1.0]
    assert run == snapshot


def test_equity_orders_milliseconds_before_collapsing_seconds():
    from src.backtest.result_view import _build_equity
    trades = [
        {"status": "CLOSED", "exit_time": "2025-01-02T12:00:00.900Z", "r_net": 2.0},
        {"status": "CLOSED", "exit_time": "2025-01-02T12:00:00.100Z", "r_net": -1.0},
    ]
    result = _build_equity(trades)
    assert result == [{"time": "2025-01-02T12:00:00.900Z", "r": 1.0}]


def test_cost_mult_applied_once_and_cost_sensitivity_preserved():
    from src.backtest.result_view import build_run_result_view, clear_result_view_cache

    clear_result_view_cache()
    run = _sample_run(cost_mult=2.0)
    view = build_run_result_view(run, symbols=["XAUUSD", "EURUSD"])
    arm = view["arms"]["A"]

    # XAUUSD raw: r_gross=2.1, r_net=2.0 -> cost=0.1 -> at 2x: 2.1 - 0.2 = 1.9
    # EURUSD raw: r_gross=-0.95, r_net=-1.0 -> cost=0.05 -> at 2x: -0.95 - 0.1 = -1.05
    # total_r = 1.9 - 1.05 = 0.85, expectancy_r = 0.425
    assert arm["summary"]["net"]["total_r"] == pytest.approx(0.85, abs=1e-4)
    assert arm["summary"]["net"]["expectancy_r"] == pytest.approx(0.425, abs=1e-4)
    assert [p["r"] for p in arm["equity"]] == [1.9, 0.85]
    assert arm["trades"][0]["r_net"] == pytest.approx(1.9, abs=1e-4)
    assert arm["trades"][1]["r_net"] == pytest.approx(-1.05, abs=1e-4)
    # cost_sensitivity still evaluates 1.0x, 1.5x, 2.0x from raw_trades
    cs = arm["summary"]["cost_sensitivity"]
    assert cs["1.0"] == pytest.approx(0.5, abs=1e-4)
    assert cs["2.0"] == pytest.approx(0.425, abs=1e-4)


def test_canonical_full_universe_matches_all_mode():
    from src.backtest.result_view import build_run_result_view, clear_result_view_cache

    clear_result_view_cache()
    run = _sample_run()
    v_all = build_run_result_view(run, symbols=None)
    v_explicit = build_run_result_view(run, symbols=["gbpusd", "EURUSD", "XAUUSD", "EURUSD"])

    assert v_all["selection"]["mode"] == "all"
    assert v_explicit["selection"]["mode"] == "all"
    assert v_explicit["selection"]["is_filtered"] is False
    assert v_explicit["arms"]["A"]["summary"]["accounting"] == {"ok": True, "sum_trade_pnl": 1100.0}
    assert v_explicit["arms"] == v_all["arms"]
    assert v_explicit["availability"] == v_all["availability"]


def test_unknown_and_empty_symbol_selection_raise_errors():
    from src.backtest.result_view import (
        EmptySelectionError,
        UnknownSymbolError,
        build_run_result_view,
    )

    run = _sample_run()
    with pytest.raises(UnknownSymbolError):
        build_run_result_view(run, symbols=["XAUUSD", "BTCUSD"])
    with pytest.raises(EmptySelectionError):
        build_run_result_view(run, symbols=["  ", ""])


def test_unattributed_blocked_records_excluded_in_filtered_mode_with_warning():
    from src.backtest.result_view import build_run_result_view, clear_result_view_cache

    clear_result_view_cache()
    run = _sample_run()
    run["blocked"].append({"reason": "NEWS_BLACKOUT", "time": "2025-01-02T15:00:00+00:00"})

    view = build_run_result_view(run, symbols=["XAUUSD"])
    arm = view["arms"]["A"]
    assert arm["summary"]["blocked_counts"] == {"ZONE_USED": 1}
    assert arm["blocked_unattributed"] == 1
    assert view["availability"]["blocked_symbol_coverage"] == "partial"
    assert any("Sembol bilgisi olmayan" in w for w in view["warnings"])


def test_same_second_equity_collapses_and_empty_subset_has_finite_json():
    import json
    from src.backtest.result_view import build_run_result_view, clear_result_view_cache

    clear_result_view_cache()
    run = _sample_run()
    # Two XAUUSD trades closing at the exact same second
    run["trades"] = [
        _make_trade("XAUUSD", "2025-01-02T10:00:00+00:00", "2025-01-02T12:00:00+00:00", 2.0, 2.1, 200.0),
        _make_trade("XAUUSD", "2025-01-02T11:00:00+00:00", "2025-01-02T12:00:00+00:00", -0.5, -0.4, -50.0),
    ]
    run["spec"]["symbols"] = ["XAUUSD", "NAS100"]

    v_xau = build_run_result_view(run, symbols=["XAUUSD"])
    assert len(v_xau["arms"]["A"]["equity"]) == 1
    assert v_xau["arms"]["A"]["equity"][0]["r"] == 1.5

    v_empty = build_run_result_view(run, symbols=["NAS100"])
    assert v_empty["arms"]["A"]["summary"]["net"]["n"] == 0
    assert v_empty["arms"]["A"]["equity"] == []
    # Must serialize cleanly without NaN/Infinity
    dumped = json.dumps(v_empty, allow_nan=False)
    assert "NaN" not in dumped


def test_build_experiment_result_view_ab_insufficient_data_and_formal_verdict():
    import json
    from src.backtest.result_view import build_experiment_result_view, clear_result_view_cache

    clear_result_view_cache()
    run_a = _sample_run(cost_mult=1.0)
    run_a["id"] = 10
    run_a["experiment"] = "E01"

    run_b = _sample_run(cost_mult=1.0)
    run_b["id"] = 11
    run_b["experiment"] = "E01"
    run_b["arm"] = "B"
    # B has only XAUUSD and GBPUSD (no EURUSD!)
    run_b["trades"] = [
        _make_trade("XAUUSD", "2025-01-02T10:00:00+00:00", "2025-01-02T12:00:00+00:00", 3.0, 3.1, 300.0, r_random=0.1),
        _make_trade("GBPUSD", "2025-01-04T10:00:00+00:00", "2025-01-04T12:00:00+00:00", 5.0, 5.1, 500.0, r_random=0.2),
    ]

    experiment = {
        "experiment": "E01",
        "title": "Test Deneyi",
        "status": "kabul önerisi",
        "verdict": "kabul",
        "updated_at": "2025-02-01T00:00:00+00:00",
        "result": {
            "kind": "performance",
            "holdout_used": False,
            "oos_result": {
                "run_a": 10,
                "run_b": 11,
                "trials": 1,
                "trials_total": 1,
                "kind": "performance",
                "delta": {"delta": 0.5, "ci_lo": 0.1, "ci_hi": 0.9, "days": 2, "n_a": 3, "n_b": 2},
                "walkforward": [],
                "wf_positive_frac": 1.0,
                "max_dd_a": 1.0,
                "max_dd_b": 0.0,
                "verdict": {"verdict": "kabul", "reasons": ["GA sıfırın üstünde"]},
            },
        },
    }

    # Filtered to XAUUSD: both arms have trades -> exploratory comparison
    v_xau = build_experiment_result_view(run_a, run_b, experiment, symbols=["XAUUSD"])
    assert v_xau["kind"] == "experiment"
    assert v_xau["arms"]["A"]["run_id"] == 10
    assert v_xau["arms"]["B"]["run_id"] == 11
    assert v_xau["comparison"]["status"] == "ok"
    assert v_xau["comparison"]["is_exploratory"] is True
    assert "Keşif amaçlı" in v_xau["comparison"]["label"]
    assert v_xau["formal_verdict"]["verdict"] == "kabul"

    # Filtered to EURUSD: B has 0 trades -> insufficient_data, no crash, finite JSON, formal_verdict preserved
    v_eur = build_experiment_result_view(run_a, run_b, experiment, symbols=["EURUSD"])
    assert v_eur["comparison"]["status"] == "insufficient_data"
    assert v_eur["comparison"]["verdict"]["verdict"] == "yetersiz_veri"
    assert v_eur["availability"]["has_trades_a"] is True
    assert v_eur["availability"]["has_trades_b"] is False
    assert v_eur["formal_verdict"]["verdict"] == "kabul"
    json.dumps(v_eur, allow_nan=False)


def test_result_view_cache_invalidates_on_source_identity_and_ttl(monkeypatch):
    from src.backtest import result_view as rv

    rv.clear_result_view_cache()
    calls = []
    orig_summarize = rv.summarize_run

    def spy_summarize(*args, **kwargs):
        calls.append(1)
        return orig_summarize(*args, **kwargs)

    monkeypatch.setattr(rv, "summarize_run", spy_summarize)

    now = [1000.0]
    monkeypatch.setattr(rv.time, "monotonic", lambda: now[0])

    run = _sample_run()
    rv.build_run_result_view(run, symbols=["XAUUSD"])
    rv.build_run_result_view(run, symbols=["XAUUSD"])
    assert len(calls) == 1  # cache hit

    # Source identity change (new spec_hash) -> cache miss
    run2 = copy.deepcopy(run)
    run2["spec_hash"] = "newhash"
    rv.build_run_result_view(run2, symbols=["XAUUSD"])
    assert len(calls) == 2

    # TTL expiry (> 60s) -> cache miss
    now[0] += 61.0
    rv.build_run_result_view(run, symbols=["XAUUSD"])
    assert len(calls) == 3

    # Bounded capacity (max 16)
    rv.clear_result_view_cache()
    for i in range(20):
        r = copy.deepcopy(run)
        r["id"] = 100 + i
        rv.build_run_result_view(r, symbols=["XAUUSD"])
    assert len(rv._VIEW_CACHE._data) == 16
