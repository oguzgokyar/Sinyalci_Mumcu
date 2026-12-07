"""Lookahead-safe likidite süpürmesi + CHoCH dönüş kurulumu testleri."""
import random
from datetime import datetime, timedelta, timezone

import pytest

from src.common.types import OHLCVBar, TimeFrame
from src.smc import sweep_reversal as sr

T0 = datetime(2026, 3, 2, 0, tzinfo=timezone.utc)


def mk(rows):
    return [
        OHLCVBar.model_construct(
            symbol="EURUSD", timeframe=TimeFrame.H1, timestamp=T0 + timedelta(hours=i),
            open=o, high=h, low=l, close=c, volume=100.0,
        )
        for i, (o, h, l, c) in enumerate(rows)
    ]


def mirror(rows):
    return [(2.0 - o, 2.0 - l, 2.0 - h, 2.0 - c) for o, h, l, c in rows]


BULL_REV = [
    (1.000, 1.003, 0.999, 1.002),  # 0
    (1.002, 1.006, 1.001, 1.005),  # 1
    (1.005, 1.010, 1.004, 1.006),  # 2: Swing High 1.010
    (1.006, 1.007, 1.000, 1.001),  # 3
    (1.001, 1.002, 0.995, 0.996),  # 4
    (0.996, 0.998, 0.992, 0.993),  # 5
    (0.993, 0.995, 0.990, 0.994),  # 6: Swing Low 0.990 (onay index 8)
    (0.994, 1.005, 0.993, 1.004),  # 7: internal high 1.005 (onay index 9)
    (1.004, 1.004, 0.996, 0.997),  # 8
    (0.997, 0.998, 0.992, 0.993),  # 9
    (0.993, 0.995, 0.985, 0.992),  # 10: 0.990 altı fitil (0.985), kapanış 0.992 -> BULL SWEEP
    (0.992, 1.0045, 0.991, 1.004), # 11: güçlü boğa gövdesi (FVG orta mumu, close > bar10.high 0.995; 1.005 henüz kırılmadı)
    (1.004, 1.012, 1.000, 1.010),  # 12: close 1.010 > 1.005 (CHoCH) + FVG (0.995..1.000) tamamlanır
]
P = sr.Params(min_bars=8, swing_k=2, r_min_atr=0.5, r_max_atr=5.0, fvg_min_gap_atr=0.1)


def walk(n=260, seed=19):
    random.seed(seed)
    rows, p = [], 1.10
    for _ in range(n):
        o, c = p, p + random.gauss(0, 0.002)
        h = max(o, c) + abs(random.gauss(0, 0.0015))
        l = min(o, c) - abs(random.gauss(0, 0.0015))
        rows.append((o, h, l, c))
        p = c
    return mk(rows)


def test_sweep_requires_wick_pierce_and_body_close_inside():
    bars = mk(BULL_REV)
    sw = sr.swings(bars, k=2)
    sweeps = sr.detect_sweeps(bars, sw, max_lookback=36)
    assert len(sweeps) == 1
    assert sweeps[0].direction == "BULL" and sweeps[0].idx == 10 and sweeps[0].extreme == pytest.approx(0.985)

    broken = list(BULL_REV)
    broken[10] = (0.993, 0.995, 0.985, 0.987)
    assert sr.detect_sweeps(mk(broken), sr.swings(mk(broken), k=2), max_lookback=36) == []


def test_bull_and_bear_mirror_symmetry():
    ev_bull = sr.evaluate(mk(BULL_REV), live_price=1.010, params=P, entry_mode="confirm")
    assert ev_bull.code is None and ev_bull.direction == "BUY"
    assert ev_bull.sl < 0.985 and ev_bull.fvg_bottom == pytest.approx(0.995) and ev_bull.fvg_top == pytest.approx(1.000)

    ev_bear = sr.evaluate(mk(mirror(BULL_REV)), live_price=0.990, params=P, entry_mode="confirm")
    assert ev_bear.code is None and ev_bear.direction == "SELL"
    assert ev_bear.sl > 1.015


def test_retest_mode_waits_until_price_enters_fvg():
    bars = mk(BULL_REV)
    assert sr.evaluate(bars, live_price=1.010, params=P, entry_mode="retest").code == "WAIT_ZONE"
    ev = sr.evaluate(bars, live_price=0.998, params=P, entry_mode="retest")
    assert ev.code is None and ev.direction == "BUY"


def test_r_band_rejects_oversized_and_tight_stops():
    tight = sr.Params(min_bars=8, swing_k=2, r_min_atr=10.0, r_max_atr=20.0, fvg_min_gap_atr=0.1)
    assert sr.evaluate(mk(BULL_REV), live_price=1.010, params=tight, entry_mode="confirm").code == "R_BAND"


@pytest.mark.parametrize("t", list(range(30, 260, 10)))
def test_no_lookahead_prefix_equivalence(t):
    full = walk()
    pre = full[: t + 1]
    assert [s for s in sr.swings(full, 2) if s.confirmed_idx <= t] == [
        s for s in sr.swings(pre, 2) if s.confirmed_idx <= t
    ]
    assert [x for x in sr.detect_sweeps(full, sr.swings(full, 2), 36) if x.idx <= t] == sr.detect_sweeps(
        pre, sr.swings(pre, 2), 36
    )
    assert sr.find_setup(pre, sr.Params()) == sr.find_setup(full[: t + 1], sr.Params())


def test_choch_ref_must_be_after_swept_swing():
    # Swept swing (bar 6) öncesi yüksek swing (bar 2: 1.012) CHoCH referansı seçilmemeli.
    rows = [
        (1.000, 1.003, 0.999, 1.002),  # 0
        (1.002, 1.006, 1.001, 1.005),  # 1
        (1.005, 1.012, 1.004, 1.006),  # 2: eski Swing High 1.012 (bar 6'dan önce!)
        (1.006, 1.007, 1.000, 1.001),  # 3
        (1.001, 1.002, 0.995, 0.996),  # 4
        (0.996, 0.998, 0.992, 0.993),  # 5
        (0.993, 0.995, 0.990, 0.994),  # 6: Swing Low 0.990
        (0.994, 1.000, 0.993, 0.996),  # 7: küçük hareket, swing yok
        (0.996, 1.001, 0.994, 0.997),  # 8
        (0.997, 1.002, 0.992, 0.993),  # 9
        (0.993, 0.995, 0.985, 0.992),  # 10: Sweep low 0.985
        (0.992, 1.008, 0.991, 1.007),  # 11
        (1.007, 1.015, 1.003, 1.014),  # 12: eski bar 2'yi kırar ama sw_idx(6) sonrası karşı swing yok -> None
    ]
    assert sr.find_setup(mk(rows), P) is None


def test_choch_ref_must_not_be_already_broken():
    # Bar 7 internal high (1.005), bar 9'da onaylanır.
    # Bar 10 gövdeyle kırar (1.006 > 1.005), bar 11 (1.007) bar 10'u ve bar 12 (1.008) bar 11'i swing olmaktan düşürür.
    # Bar 12 (sweep_idx) 0.990'ı süpürür, FVG bar 13..15'te oluşur, bar 15 bar 7'yi kırar -> bar 7 zaten kırık olduğu için None!
    rows = [
        (1.000, 1.003, 0.999, 1.002),   # 0
        (1.002, 1.006, 1.001, 1.005),   # 1
        (1.005, 1.010, 1.004, 1.006),   # 2
        (1.006, 1.007, 1.000, 1.001),   # 3
        (1.001, 1.002, 0.995, 0.996),   # 4
        (0.996, 0.998, 0.992, 0.993),   # 5
        (0.993, 0.995, 0.990, 0.994),   # 6: Swing Low 0.990
        (0.994, 1.005, 0.993, 1.004),   # 7: internal high 1.005
        (1.004, 1.004, 0.996, 0.997),   # 8
        (0.997, 1.004, 0.995, 1.003),   # 9: bar 7 onaylandı
        (1.003, 1.0065, 1.001, 1.006),  # 10: bar 7 (1.005) gövdeyle kırıldı!
        (1.006, 1.007, 0.993, 0.994),   # 11: high=1.007 > bar10
        (0.994, 1.008, 0.985, 0.992),   # 12: Sweep 0.990, high=1.008 > bar11
        (0.992, 1.000, 0.991, 0.999),   # 13: FVG bar 1 (high=1.000)
        (0.999, 1.004, 0.998, 1.0035),  # 14: FVG bar 2 (close > 1.000)
        (1.0035, 1.009, 1.002, 1.008),  # 15: FVG bar 3 (low=1.002 > 1.000) + bar 7 (1.005) kırılımı
    ]
    assert sr.find_setup(mk(rows), P) is None


def test_leg_fvg_cannot_start_before_sweep_bar():
    # FVG bar 9-10-11 (k=11 -> k-2=9 < sweep_idx=10) kabul edilmemeli; sadece sweep_idx..choch_idx içi sayılmalı.
    rows = [
        (1.000, 1.003, 0.999, 1.002),  # 0
        (1.002, 1.006, 1.001, 1.005),  # 1
        (1.005, 1.010, 1.004, 1.006),  # 2
        (1.006, 1.007, 1.000, 1.001),  # 3
        (1.001, 1.002, 0.995, 0.996),  # 4
        (0.996, 0.998, 0.992, 0.993),  # 5
        (0.993, 0.995, 0.990, 0.994),  # 6: Swing Low 0.990
        (0.994, 1.008, 0.993, 1.007),  # 7: internal high 1.008
        (1.007, 1.007, 0.996, 0.997),  # 8
        (0.997, 0.9975, 0.992, 0.993), # 9: high=0.9975
        (0.993, 0.999, 0.985, 0.998),  # 10: Sweep low 0.985, close=0.998 > 0.9975
        (0.998, 1.011, 0.9985, 1.010), # 11: low=0.9985 > bar9.high(0.9975) -> FVG 9..11 (k=11), CHoCH close 1.010 > 1.008
    ]
    assert sr.find_setup(mk(rows), P) is None
