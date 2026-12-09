"""Saatlik / seans / gün kırılımları ve zarar-saati blok taraması (src/backtest/eval/hourly.py)."""
import math

import pytest

from src.backtest.eval import hourly


def _t(entry, r, status="CLOSED", sym="XAUUSD", r_random=None, r_gross=None):
    return {"entry_time": entry, "exit_time": entry, "status": status, "r_net": r, "symbol": sym,
            "r_gross": r if r_gross is None else r_gross, "r_random": r_random, "direction": "BUY"}


def test_hour_of_utc_and_tsi_offset():
    t = _t("2024-03-05T22:15:00+00:00", 1.0)
    assert hourly.hour_of(t, "utc") == 22
    assert hourly.hour_of(t, "tsi") == 1  # +3 saat, gece yarısını geçer


def test_hour_of_rejects_unknown_tz():
    with pytest.raises(ValueError):
        hourly.hour_of(_t("2024-03-05T22:15:00+00:00", 1.0), "est")


def test_hourly_table_counts_closed_only():
    trades = [_t("2024-01-02T07:00:00+00:00", -1.0), _t("2024-01-03T07:30:00+00:00", 2.0),
              _t("2024-01-04T07:00:00+00:00", None), _t("2024-01-05T07:00:00+00:00", 2.0, status="OPEN")]
    tab = hourly.hourly_table(trades)
    assert tab["hours"]["07"]["n"] == 2
    assert tab["hours"]["07"]["expectancy_r"] == pytest.approx(0.5)
    assert tab["hours"]["07"]["win_rate"] == pytest.approx(50.0)
    assert tab["hours"]["08"]["n"] == 0
    assert len(tab["hours"]) == 24
    assert tab["n_total"] == 2


def test_hourly_table_split_halves():
    trades = [_t("2024-06-03T09:00:00+00:00", -1.0), _t("2024-06-04T09:00:00+00:00", -1.0),
              _t("2025-02-03T09:00:00+00:00", 2.0)]
    h = hourly.hourly_table(trades, split="2025-01-01")["hours"]["09"]
    assert h["n_discovery"] == 2 and h["e_discovery"] == pytest.approx(-1.0)
    assert h["n_validation"] == 1 and h["e_validation"] == pytest.approx(2.0)


def test_hourly_ci_uses_day_blocks():
    # aynı gün 3 aynı-değerli işlem + başka gün 1 işlem → yalnız 2 blok; GA iki blok ortalaması arasında kalır
    trades = [_t("2024-01-02T10:00:00+00:00", -1.0), _t("2024-01-02T10:20:00+00:00", -1.0),
              _t("2024-01-02T10:40:00+00:00", -1.0), _t("2024-01-09T10:00:00+00:00", 2.0)]
    h = hourly.hourly_table(trades)["hours"]["10"]
    assert h["ci_lo"] >= -1.0 - 1e-9 and h["ci_hi"] <= 2.0 + 1e-9
    assert h["days"] == 2


def test_vs_random_net_of_cost():
    t = _t("2024-01-02T10:00:00+00:00", 0.9, r_random=0.0, r_gross=1.0)  # maliyet 0.1R
    h = hourly.hourly_table([t])["hours"]["10"]
    assert h["vs_random"] == pytest.approx(0.9 - (0.0 - 0.1))


def test_session_and_weekday_buckets():
    trades = [_t("2024-01-01T03:00:00+00:00", 1.0),   # Pzt Asya
              _t("2024-01-02T08:00:00+00:00", -1.0),  # Sal Londra
              _t("2024-01-03T12:00:00+00:00", 2.0),   # Çar Londra-NY
              _t("2024-01-05T20:00:00+00:00", -1.0)]  # Cum Geç
    s = hourly.session_table(trades)
    assert [k for k in s] == ["Asya 00–06", "Londra 06–11", "Londra-NY 11–16", "Geç 16–24"]
    assert s["Londra 06–11"]["n"] == 1 and s["Londra 06–11"]["expectancy_r"] == pytest.approx(-1.0)
    w = hourly.weekday_table(trades)
    assert w["Pzt"]["n"] == 1 and w["Cum"]["n"] == 1 and w["Per"]["n"] == 0
    assert "Cmt" not in w or w["Cmt"]["n"] == 0


def _many(hour, r, n, year=2024, day0=1):
    return [_t(f"{year}-0{1 + (i // 28)}-{(i % 28) + 1:02d}T{hour:02d}:10:00+00:00", r) for i in range(n)]


def test_block_scan_reports_cells_tested_and_bh():
    trades = []
    for y in (2024, 2025):
        trades += _many(7, -1.0, 15, year=y)
        trades += _many(8, -1.0, 15, year=y)
        trades += _many(14, 2.0, 15, year=y)
    res = hourly.block_scan(trades, min_len=1, max_len=3, min_n=20)
    assert res["cells_tested"] == 24 * 3
    neg = [b for b in res["blocks"] if b["start"] == 7 and b["length"] == 2]
    assert neg, res["blocks"]
    b = neg[0]
    assert b["end"] == 9 and b["n"] == 60 and b["expectancy_r"] == pytest.approx(-1.0)
    assert b["both_halves_negative"] is True
    assert b["p_neg"] <= 0.05 and isinstance(b["bh_significant"], bool)
    # yalnız iki yarıda da negatif olanlar listelenir, en kötü önce
    assert all(x["both_halves_negative"] for x in res["blocks"])
    assert res["blocks"] == sorted(res["blocks"], key=lambda x: x["expectancy_r"])


def test_block_scan_wraps_midnight():
    trades = []
    for y in (2024, 2025):
        trades += _many(23, -1.0, 15, year=y)
        trades += _many(0, -1.0, 15, year=y)
        trades += _many(12, 2.0, 15, year=y)
    res = hourly.block_scan(trades, min_len=2, max_len=2, min_n=20)
    starts = {(b["start"], b["end"]) for b in res["blocks"]}
    assert (23, 1) in starts


def test_block_scan_min_n_excludes_small():
    trades = _many(7, -1.0, 3, year=2024) + _many(7, -1.0, 3, year=2025)
    res = hourly.block_scan(trades, min_len=1, max_len=1, min_n=20)
    assert res["blocks"] == [] and res["cells_tested"] == 24 and res["cells_eligible"] == 0


def test_hourly_delta_ab():
    a = [_t("2024-01-02T07:00:00+00:00", -1.0), _t("2024-01-02T12:00:00+00:00", 2.0)]
    b = [_t("2024-01-02T12:00:00+00:00", 2.0)]
    d = hourly.hourly_delta(a, b)
    assert d["07"]["n_a"] == 1 and d["07"]["n_b"] == 0 and d["07"]["delta"] is None
    assert d["12"]["delta"] == pytest.approx(0.0)


def test_cost_mult_applied():
    t = _t("2024-01-02T10:00:00+00:00", 0.8, r_gross=1.0)
    h1 = hourly.hourly_table([t])["hours"]["10"]["expectancy_r"]
    h2 = hourly.hourly_table([t], cost_mult=2.0)["hours"]["10"]["expectancy_r"]
    assert h1 == pytest.approx(0.8) and h2 == pytest.approx(0.6)


def test_build_report_shape_and_tsi():
    trades = _many(6, -1.0, 12, year=2024) + _many(6, -1.0, 12, year=2025)
    rep = hourly.build_report(trades, tz="tsi")
    assert rep["tz"] == "tsi" and rep["hours"]["09"]["n"] == 24 and rep["hours"]["06"]["n"] == 0
    assert set(rep) >= {"hours", "sessions", "weekdays", "scan", "n_total", "split"}
    # seans/gün/tarama her zaman UTC'dir (motor UTC)
    assert rep["sessions"]["Londra 06–11"]["n"] == 24
    assert rep["scan"]["tz"] == "utc"
    assert not any(isinstance(v, float) and math.isnan(v) for v in rep["hours"]["06"].values())
