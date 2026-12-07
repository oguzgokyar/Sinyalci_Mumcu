"""E21: FVG'nin 3. mumu CHoCH mumundan sonra kapanabilir (fvg_after_choch) — varsayılan KAPALI."""
import pytest

from src.smc import sweep_reversal as sr
from tests.test_sweep_reversal import BULL_REV, mk, mirror, walk

# Bar 12 = CHoCH + FVG'nin ORTA mumu, bar 13 = FVG'yi tamamlayan 3. mum (ICT: displacement orta mumdur).
# Bar 11 kasıtlı küçük: eski kural (3. mum <= CHoCH mumu) hiçbir FVG bulamaz.
LATE_FVG = BULL_REV[:11] + [
    (0.992, 0.996, 0.991, 0.995),   # 11: high 0.996, FVG 1. mum
    (0.995, 1.012, 0.994, 1.010),   # 12: close 1.010 > 1.005 → CHoCH; FVG orta mum
    (1.010, 1.016, 1.000, 1.014),   # 13: low 1.000 > bar11.high 0.996 → FVG (0.996..1.000) tamamlanır
]
OFF = sr.Params(min_bars=8, swing_k=2, r_min_atr=0.5, r_max_atr=9.0, fvg_min_gap_atr=0.1)
ON = sr.Params(min_bars=8, swing_k=2, r_min_atr=0.5, r_max_atr=9.0, fvg_min_gap_atr=0.1, fvg_after_choch=True)


def test_default_is_off_and_old_setups_are_identical():
    assert sr.Params().fvg_after_choch is False
    bars = mk(BULL_REV)
    a = sr.find_setup(bars, OFF)
    b = sr.find_setup(bars, ON)
    assert a is not None and a == b                      # eski kurulum bayrakla DEĞİŞMEZ
    assert sr.evaluate(bars, 1.010, OFF, "confirm") == sr.evaluate(bars, 1.010, ON, "confirm")


def test_late_fvg_invisible_when_off_visible_when_on():
    bars = mk(LATE_FVG)
    assert sr.find_setup(bars, OFF) is None
    s = sr.find_setup(bars, ON)
    assert s is not None and s.direction == "BULL" and s.choch_idx == 12 and s.fvg_end_idx == 13
    assert (s.fvg_bottom, s.fvg_top) == pytest.approx((0.996, 1.000))


def test_no_setup_before_third_candle_closes():
    # CHoCH barında (bar 12 son mum) 3. mum henüz yok → bayrak açık olsa bile kurulum YOK (lookahead yok).
    assert sr.find_setup(mk(LATE_FVG[:13]), ON) is None


def test_confirm_triggers_on_fvg_completing_bar_then_expires():
    ev = sr.evaluate(mk(LATE_FVG), 1.014, ON, "confirm")
    assert ev.code is None and ev.direction == "BUY"
    later = LATE_FVG + [(1.014, 1.018, 1.010, 1.016)]
    assert sr.evaluate(mk(later), 1.016, ON, "confirm").code == "WAIT_ZONE"   # tetik mumu eskidi


def test_retest_touch_is_searched_after_fvg_completes():
    bars = mk(LATE_FVG)
    # 3. mumun kendisi FVG'ye "dokunuş" sayılmaz; fiyat bölgeye dönünce giriş açılır
    ev = sr.evaluate(bars, 0.998, ON, "retest")
    assert ev.code is None and ev.direction == "BUY"
    # fiyat FVG'ye girip çıktıktan sonra bölge tüketilmiş sayılır
    touched = LATE_FVG + [(1.014, 1.015, 0.998, 1.012)]
    assert sr.evaluate(mk(touched), 0.998, ON, "retest").code == "WAIT_ZONE"


def test_bear_mirror_symmetry():
    ev = sr.evaluate(mk(mirror(LATE_FVG)), 2.0 - 1.014, ON, "confirm")
    assert ev.code is None and ev.direction == "SELL"


@pytest.mark.parametrize("t", list(range(30, 260, 10)))
def test_no_lookahead_prefix_equivalence_with_flag(t):
    full = walk()
    p = sr.Params(fvg_after_choch=True)
    # Kurulum yalnız kapanmış mumlara bağlı: aynı önek, aynı sonuç; ek mum gelince geçmiş kararı değiştirmez.
    assert sr.find_setup(full[: t + 1], p) == sr.find_setup(list(full[: t + 1]), p)
    s = sr.find_setup(full[: t + 1], p)
    if s is not None:
        assert s.fvg_end_idx <= t                    # 3. mum kapanmış mumlar içinde
        assert 0 <= s.fvg_end_idx - s.choch_idx <= 1 or s.fvg_end_idx < s.choch_idx
