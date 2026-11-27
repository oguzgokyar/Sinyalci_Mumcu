"""BT5 — metrikler, tabanlar ve istatistik testleri."""
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from src.backtest.eval import metrics, stats

UTC = timezone.utc


def _t(day, r, sym="EURUSD", hour=10):
    et = datetime(2026, 3, day, hour, tzinfo=UTC)
    return {"symbol": sym, "direction": "BUY", "entry_time": et.isoformat(),
            "exit_time": (et + timedelta(hours=1)).isoformat(), "status": "CLOSED",
            "r_gross": r, "r_net": r - 0.05, "pnl": r * 100, "exit_reason": "TP1_HIT" if r > 0 else "SL_HIT"}


def test_metrics_known_sequence():
    tr = [_t(2, 2.0), _t(2, -1.0), _t(3, -1.0), _t(4, 2.0), _t(5, -1.0)]
    m = metrics.summarize(tr, r_key="r_gross")
    assert m["n"] == 5 and m["win_rate"] == pytest.approx(40.0)
    assert m["expectancy_r"] == pytest.approx(0.2)
    assert m["total_r"] == pytest.approx(1.0)
    assert m["profit_factor"] == pytest.approx(4.0 / 3.0, abs=1e-3)
    assert m["max_dd_r"] == pytest.approx(2.0)  # özkaynak 2 → 1 → 0 → 2 → 1: en derin düşüş 2 → 0
    assert m["by_symbol"]["EURUSD"]["n"] == 5


def test_max_dd_r_path():
    assert metrics.max_drawdown([2, -1, -1, 2, -1]) == pytest.approx(2.0)
    assert metrics.max_drawdown([-1, -1, 3]) == pytest.approx(2.0)


def test_calendar_block_bootstrap_groups_by_day():
    rng = np.random.default_rng(0)
    vals = rng.normal(0.1, 1.4, 400)
    days = np.repeat(np.arange(100), 4)
    lo, hi = stats.bootstrap_mean_ci(vals, days, n_boot=1000, seed=1)
    assert lo < vals.mean() < hi
    lo2, hi2 = stats.bootstrap_mean_ci(np.tile(vals, 4), np.tile(days, 4) * 1000 + np.repeat(np.arange(4), 400), n_boot=1000, seed=1)
    assert (hi2 - lo2) < (hi - lo)  # daha çok veri → dar aralık


def test_paired_delta_ci_detects_shift():
    rng = np.random.default_rng(2)
    days = np.repeat(np.arange(300), 3)
    a = rng.normal(0.0, 1.4, 900)
    b = a + 0.3
    res = stats.paired_day_delta(a, days, b, days, n_boot=1000, seed=3)
    assert res["delta"] == pytest.approx(0.3, abs=1e-9) and res["ci_lo"] > 0


def test_walkforward_windows_non_overlapping():
    w = stats.windows(datetime(2023, 1, 1, tzinfo=UTC), datetime(2026, 8, 1, tzinfo=UTC), months=6)
    assert w[0] == (datetime(2023, 1, 1, tzinfo=UTC), datetime(2023, 7, 1, tzinfo=UTC))
    assert all(a[1] == b[0] for a, b in zip(w, w[1:])) and w[-1][1] == datetime(2026, 8, 1, tzinfo=UTC)


def test_bh_known_vector():
    rej = stats.benjamini_hochberg([0.01, 0.04, 0.03, 0.20], alpha=0.05)
    assert rej == [True, False, False, False]
    assert stats.benjamini_hochberg([0.001, 0.008, 0.039, 0.041, 0.042, 0.06, 0.074, 0.205], 0.05)[:2] == [True, True]


def test_dsr_penalizes_trials():
    r = np.random.default_rng(4).normal(0.1, 1.0, 500)
    one = stats.deflated_sharpe(r, n_trials=1, sr_var=0.01)
    many = stats.deflated_sharpe(r, n_trials=100, sr_var=0.01)
    assert many < one


def test_pbo_cscv_known_cases():
    vals = [stats.pbo_cscv(np.random.default_rng(s).normal(0, 1, (16, 20)), n_splits=16) for s in range(8)]
    assert 0.35 < float(np.mean(vals)) < 0.65  # saf gürültüde PBO ≈ 0,5
    noise = np.random.default_rng(5).normal(0, 1, (16, 20))
    good = noise.copy()
    good[:, 0] += 3.0  # gerçekten üstün tek konfig
    assert stats.pbo_cscv(good, n_splits=16) < 0.1


def test_zero_edge_false_positive_rate():
    """V6 kalibrasyon: sıfır kenarlı 200 sentetik koşuda GA alt sınırı > 0 oranı ≤ %6."""
    rng = np.random.default_rng(6)
    fp = 0
    for k in range(200):
        days = np.repeat(np.arange(150), 4)
        a = rng.normal(0, 1.4, 600)
        b = rng.normal(0, 1.4, 600)
        res = stats.paired_day_delta(a, days, b, days, n_boot=300, seed=k)
        fp += res["ci_lo"] > 0
    assert fp / 200 <= 0.06


def test_known_edge_detected():
    rng = np.random.default_rng(7)
    days = np.repeat(np.arange(400), 3)
    a = rng.normal(0, 1.4, 1200)
    b = rng.normal(0.2, 1.4, 1200)
    assert stats.paired_day_delta(a, days, b, days, n_boot=1000, seed=1)["ci_lo"] > 0
