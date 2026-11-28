"""Koşu hattı: spec → piyasa → runner → tabanlar → metrik → kayıt; A/B karşılaştırma ve K8 karar kuralı."""
from datetime import datetime, timedelta, timezone

import numpy as np
import polars as pl
import pytest

UTC = timezone.utc


def _trades(rs, start_day=2, per_day=2, sym="EURUSD"):
    out = []
    for i, r in enumerate(rs):
        et = datetime(2025, 3, 1, tzinfo=UTC) + timedelta(days=start_day + i // per_day, hours=10 + i % per_day)
        out.append({"symbol": sym, "direction": "BUY", "entry_time": et.isoformat(),
                    "exit_time": (et + timedelta(hours=1)).isoformat(), "status": "CLOSED",
                    "r_gross": r, "r_net": r, "r_random": 0.0, "pnl": r * 100, "exit_reason": "X"})
    return out


def test_verdict_performance_rule():
    from src.backtest.pipeline import verdict
    assert verdict({"ci_lo": 0.02, "ci_hi": 0.2, "delta": 0.1}, wf_positive_frac=0.7, kind="performance")["verdict"] == "kabul"
    v = verdict({"ci_lo": -0.05, "ci_hi": 0.2, "delta": 0.07}, wf_positive_frac=0.7, kind="performance")
    assert v["verdict"] == "belirsiz" and any("sıfır" in r for r in v["reasons"])
    assert verdict({"ci_lo": -0.3, "ci_hi": -0.1, "delta": -0.2}, 0.1, "performance")["verdict"] == "red"
    assert verdict({"ci_lo": 0.01, "ci_hi": 0.2, "delta": 0.1}, wf_positive_frac=0.4, kind="performance")["verdict"] == "belirsiz"


def test_verdict_risk_rule():
    from src.backtest.pipeline import verdict
    ok = verdict({"ci_lo": -0.02, "ci_hi": 0.05, "delta": 0.01}, 0.5, "risk", dd_a=20.0, dd_b=12.0)
    assert ok["verdict"] == "kabul"
    bad = verdict({"ci_lo": -0.08, "ci_hi": 0.02, "delta": -0.03}, 0.5, "risk", dd_a=20.0, dd_b=12.0)
    assert bad["verdict"] in ("red", "belirsiz")
    no_dd = verdict({"ci_lo": -0.01, "ci_hi": 0.05, "delta": 0.01}, 0.5, "risk", dd_a=10.0, dd_b=12.0)
    assert no_dd["verdict"] != "kabul"


def test_compare_trades_paired_and_walkforward():
    from src.backtest.pipeline import compare_trades
    rng = np.random.default_rng(1)
    a = _trades(rng.normal(0, 1.4, 600).tolist())
    b = _trades((rng.normal(0, 1.4, 600) + 0.4).tolist())
    res = compare_trades(a, b, start=datetime(2025, 3, 1, tzinfo=UTC), end=datetime(2026, 3, 1, tzinfo=UTC),
                         kind="performance", wf_months=3)
    assert res["delta"]["ci_lo"] > 0 and res["verdict"]["verdict"] in ("kabul", "belirsiz")
    assert len(res["walkforward"]) == 4


def test_vs_random_in_summary():
    from src.backtest.pipeline import summarize_run
    s = summarize_run(_trades([1.0, -1.0, 2.0, -1.0]), cost_mult=1.0)
    assert s["net"]["n"] == 4 and "vs_random" in s and s["vs_random"]["delta"] == pytest.approx(0.25)


def test_cost_multiplier_rescales_net():
    from src.backtest.pipeline import apply_cost_mult
    t = [{"status": "CLOSED", "r_gross": 1.0, "r_net": 0.9}]
    out = apply_cost_mult(t, 2.0)
    assert out[0]["r_net"] == pytest.approx(0.8)


def test_month_chunks_cover_range_without_overlap():
    from src.backtest.pipeline import month_chunks
    ch = month_chunks(datetime(2025, 1, 15, tzinfo=UTC), datetime(2025, 4, 1, tzinfo=UTC))
    assert ch[0] == (datetime(2025, 1, 15, tzinfo=UTC), datetime(2025, 2, 1, tzinfo=UTC))
    assert ch[-1][1] == datetime(2025, 4, 1, tzinfo=UTC) and len(ch) == 3
    assert all(a[1] == b[0] for a, b in zip(ch, ch[1:]))


def test_catalog_lists_candidates_without_decisions():
    from src.backtest.catalog import CATALOG
    codes = [c["code"] for c in CATALOG]
    assert codes[:3] == ["E01", "E02", "E03"] and "E16" in codes
    assert all(c["kind"] in ("performance", "risk", "correctness") for c in CATALOG)
    assert all("decision" not in c for c in CATALOG)


def test_vs_random_uses_same_cost_basis():
    """P0.2: rastgele taban da aynı maliyeti öder; net strateji net tabanla, brüt brütle karşılaştırılır."""
    from src.backtest.pipeline import summarize_run
    tr = _trades([1.0, -1.0, 2.0, -1.0])
    for t in tr:
        t["r_net"] = t["r_gross"] - 0.1          # işlem başı maliyet 0,1R
    s = summarize_run(tr, cost_mult=1.0)
    assert s["vs_random"]["delta"] == pytest.approx(0.25)            # (0,25−0,1) − (0−0,1)
    assert s["vs_random"]["random_expectancy"] == pytest.approx(-0.1)
    assert s["vs_random"]["basis"] == "net"
    assert s["vs_random_gross"]["delta"] == pytest.approx(0.25)
    s2 = summarize_run(tr, cost_mult=2.0)                             # maliyet çarpanı tabana da uygulanır
    assert s2["vs_random"]["random_expectancy"] == pytest.approx(-0.2)
