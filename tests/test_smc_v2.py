"""SMC v2 kurulum katmanı: swing, yapı, FVG, OB+FVG kurulumu, giriş, R bandı, lookahead yokluğu."""
import random
from datetime import datetime, timedelta, timezone

import pytest

from src.common.types import OHLCVBar, TimeFrame
from src.smc import v2

T0 = datetime(2026, 3, 2, 0, tzinfo=timezone.utc)
# Boğa kurulumu: 2'de swing high (1.010) → 3–5 geri çekilme, 5 ters renkli OB (0.990–1.000)
# → 7 displacement: 1.010 üstünde kapanış (BOS) ve FVG (bar5.high 1.000 – bar7.low 1.004) → 8–9 FVG'ye girilmedi
BULL = [(1.000, 1.002, 0.998, 1.001), (1.001, 1.004, 1.000, 1.003), (1.003, 1.010, 1.002, 1.008),
        (1.008, 1.009, 1.003, 1.004), (1.004, 1.006, 0.998, 0.999), (0.999, 1.000, 0.990, 0.992),
        (0.992, 1.003, 0.991, 1.002), (1.002, 1.016, 1.004, 1.015), (1.015, 1.020, 1.012, 1.018),
        (1.018, 1.019, 1.010, 1.011)]
P = v2.Params(min_h1_bars=5, min_h4_bars=5)


def mk(rows, hours=1):
    return [OHLCVBar.model_construct(symbol="X", timeframe=TimeFrame.H1, timestamp=T0 + timedelta(hours=hours * i),
                                     open=o, high=h, low=l, close=c, volume=1.0) for i, (o, h, l, c) in enumerate(rows)]


def mirror(rows):
    return [(2 - o, 2 - l, 2 - h, 2 - c) for o, h, l, c in rows]


def walk(n=300, seed=7):
    random.seed(seed)
    rows, p = [], 1.1
    for _ in range(n):
        o, c = p, p + random.gauss(0, 0.002)
        rows.append((o, max(o, c) + abs(random.gauss(0, 0.001)), min(o, c) - abs(random.gauss(0, 0.001)), c))
        p = c
    return mk(rows)


def test_swings_confirmed_k_later_and_tie_keeps_first():
    sw = v2.swings(mk(BULL), 2)
    assert [(s.kind, s.idx, s.confirmed_idx) for s in sw] == [("H", 2, 4), ("L", 5, 7)]
    tie = mk([(1, 1.0, 0.9, 1), (1, 1.1, 0.9, 1), (1, 1.2, 0.9, 1), (1, 1.2, 0.9, 1), (1, 1.1, 0.9, 1), (1, 1.0, 0.9, 1)])
    assert [s.idx for s in v2.swings(tie, 2) if s.kind == "H"] == [2]


def test_structure_body_close_and_first_break_is_bos():
    brs = v2.structure(mk(BULL), 2)
    assert [(b.direction, b.idx, b.kind, b.level) for b in brs] == [("BULL", 7, "BOS", 1.010)]
    wick_only = BULL[:7] + [(1.002, 1.016, 1.004, 1.009)]          # fitil 1.010 üstünde, kapanış altında
    assert v2.structure(mk(wick_only), 2) == []


def test_choch_on_reversal():
    rows = BULL + [(1.011, 1.012, 1.000, 1.001), (1.001, 1.002, 0.980, 0.985)]   # 0.990 swing low altında kapanış
    brs = v2.structure(mk(rows), 2)
    assert brs[-1].direction == "BEAR" and brs[-1].kind == "CHoCH"


def test_bull_setup_ob_fvg_and_structural_sl():
    s = v2.find_setup(mk(BULL), "BULL", P)
    assert (s.ob_idx, s.ob_top, s.ob_bottom) == (5, 1.000, 0.990)
    assert (s.fvg_bottom, s.fvg_top, s.break_kind) == (1.000, 1.004, "BOS")
    assert s.sl < s.ob_bottom


def test_bear_setup_is_mirror():
    s = v2.find_setup(mk(mirror(BULL)), "BEAR", P)
    assert (s.ob_top, s.ob_bottom) == pytest.approx((1.010, 1.000)) and s.sl > s.ob_top
    assert (s.fvg_bottom, s.fvg_top) == pytest.approx((0.996, 1.000))


def test_setup_requires_fvg_in_leg():
    no_gap = BULL[:7] + [(1.002, 1.016, 0.999, 1.015)] + BULL[8:]   # bar7.low 0.999 < bar5.high → boşluk yok
    assert v2.find_setup(mk(no_gap), "BULL", P) is None


def test_setup_not_fresh_after_closed_touch_or_ob_break():
    touched = BULL + [(1.011, 1.012, 1.003, 1.006)]                 # kapanmış mum FVG'ye girdi
    assert v2.find_setup(mk(touched), "BULL", P) is None
    broken = BULL + [(1.011, 1.012, 1.005, 1.006), (1.006, 1.007, 0.985, 0.986)]
    assert v2.find_setup(mk(broken), "BULL", P) is None


def test_setup_too_old():
    old = BULL + [(1.018, 1.020, 1.012, 1.016)] * 49
    assert v2.find_setup(mk(old), "BULL", P) is None


def test_evaluate_codes():
    b = mk(BULL)
    assert v2.evaluate(b, b, 1.003, P).code is None
    assert v2.evaluate(b, b, 1.003, P).score == 100
    assert v2.evaluate(b, b, 1.008, P).code == "WAIT_ZONE"
    assert v2.evaluate(b[:3], b, 1.003, P).code == "NO_DATA"
    flat = mk([(1, 1.001, 0.999, 1)] * 12)
    assert v2.evaluate(b, flat, 1.003, P).code == "NO_BIAS"
    assert v2.evaluate(b, mk(mirror(BULL)), 1.003, P).code == "NO_ZONE"      # H4 ayı, H1'de ayı kurulumu yok
    tight = v2.Params(min_h1_bars=5, min_h4_bars=5, r_min_atr=2.5)
    assert v2.evaluate(b, b, 1.003, tight).code == "R_BAND"


def test_closed_bars_drops_forming():
    b = mk(BULL)
    assert len(v2.closed_bars(b, T0 + timedelta(hours=9, minutes=30), 1)) == 9


@pytest.mark.parametrize("t", list(range(30, 300, 9)))
def test_no_lookahead_prefix_equivalence(t):
    """INVARIANT 1: t anına kadar onaylanmış her nesne, yalnızca t'ye kadarki mumlarla da aynı çıkar."""
    full = walk()
    pre = full[: t + 1]
    assert [x for x in v2.structure(full, 2) if x.idx <= t] == v2.structure(pre, 2)
    assert [x for x in v2.swings(full, 2) if x.confirmed_idx <= t] == [x for x in v2.swings(pre, 2) if x.confirmed_idx <= t]
    assert [x for x in v2.fvgs(full, v2.atr(full), 0.3) if x.idx <= t] == v2.fvgs(pre, v2.atr(pre), 0.3)
    assert v2.find_setup(pre, "BULL", v2.DEFAULT) == v2.find_setup(full[: t + 1], "BULL", v2.DEFAULT)
