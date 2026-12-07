"""Lookahead-safe likidite süpürmesi + CHoCH dönüş kurulumu (saf modül; I/O ve saat yok)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import List, Optional, Sequence


@dataclass(frozen=True)
class Params:
    swing_k: int = 2
    sweep_lookback_bars: int = 36
    choch_window_bars: int = 8
    max_setup_age_h1: int = 12
    fvg_min_gap_atr: float = 0.3
    sl_buffer_atr: float = 0.25
    r_min_atr: float = 1.0
    r_max_atr: float = 3.0
    atr_period: int = 14
    min_bars: int = 40
    # E21 (Lab adayı, varsayılan KAPALI = bugünkü canlı davranış): FVG'nin 3. mumu CHoCH mumundan
    # SONRA kapanabilir (ICT: displacement/MSS mumu FVG'nin ORTA mumudur). Giriş tetikleyicisi
    # FVG'yi tamamlayan mumun kapanışıdır; retest modunda "dokunuş" FVG tamamlandıktan sonra aranır.
    fvg_after_choch: bool = False


@dataclass(frozen=True)
class Swing:
    kind: str  # "H" | "L"
    idx: int
    confirmed_idx: int
    price: float
    timestamp: datetime


@dataclass(frozen=True)
class Sweep:
    direction: str  # "BULL" (low swept) | "BEAR" (high swept)
    idx: int
    sw_idx: int
    swept_level: float
    extreme: float
    timestamp: datetime


@dataclass(frozen=True)
class Setup:
    direction: str  # "BULL" | "BEAR"
    sweep_idx: int
    choch_idx: int
    sweep_time: datetime
    sweep_extreme: float
    choch_level: float
    fvg_bottom: float
    fvg_top: float
    atr14: float
    sl: float
    fvg_end_idx: int = -1  # FVG'yi tamamlayan (3.) mumun indeksi; -1 = bilinmiyor


@dataclass(frozen=True)
class EvalResult:
    code: Optional[str]
    direction: Optional[str]
    sl: Optional[float]
    atr14: float
    fvg_bottom: Optional[float]
    fvg_top: Optional[float]
    zone_time: Optional[datetime]
    reason: str


def closed_bars(bars: Sequence, now: datetime, tf_hours: int = 1) -> List:
    dt = timedelta(hours=tf_hours)
    return [b for b in bars if not getattr(b, "is_open", False) and (b.timestamp + dt <= now)]


def atr(bars: Sequence, period: int = 14) -> List[float]:
    n = len(bars)
    if n == 0:
        return []
    tr = []
    for i, b in enumerate(bars):
        if i == 0:
            tr.append(b.high - b.low)
        else:
            pc = bars[i - 1].close
            tr.append(max(b.high - b.low, abs(b.high - pc), abs(b.low - pc)))
    out = []
    for i in range(n):
        lo = max(0, i - period + 1)
        out.append(sum(tr[lo : i + 1]) / (i - lo + 1))
    return out


def swings(bars: Sequence, k: int = 2) -> List[Swing]:
    n = len(bars)
    if n < 2 * k + 1:
        return []
    out: List[Swing] = []
    for i in range(k, n - k):
        hi, lo = bars[i].high, bars[i].low
        is_h = all(hi > bars[i - j].high and hi >= bars[i + j].high for j in range(1, k + 1))
        is_l = all(lo < bars[i - j].low and lo <= bars[i + j].low for j in range(1, k + 1))
        if is_h:
            out.append(Swing("H", i, i + k, hi, bars[i].timestamp))
        if is_l:
            out.append(Swing("L", i, i + k, lo, bars[i].timestamp))
    return out


def detect_sweeps(bars: Sequence, sw_list: Sequence[Swing], max_lookback: int = 36) -> List[Sweep]:
    """Kronolojik tek geçişte önek-eşdeğer süpürme tespiti (geleceğe bakmaz)."""
    by_conf = {}
    for s in sw_list:
        by_conf.setdefault(s.confirmed_idx, []).append(s)

    intact_h: List[Swing] = []
    intact_l: List[Swing] = []
    out: List[Sweep] = []

    for i, b in enumerate(bars):
        for s in by_conf.get(i - 1, []):
            (intact_h if s.kind == "H" else intact_l).append(s)

        keep_h = []
        for sh in intact_h:
            if b.close > sh.price:
                continue
            if b.high > sh.price and b.close < sh.price and (i - sh.idx) <= max_lookback:
                out.append(Sweep("BEAR", i, sh.idx, sh.price, b.high, b.timestamp))
                continue
            keep_h.append(sh)
        intact_h = keep_h

        keep_l = []
        for sl in intact_l:
            if b.close < sl.price:
                continue
            if b.low < sl.price and b.close > sl.price and (i - sl.idx) <= max_lookback:
                out.append(Sweep("BULL", i, sl.idx, sl.price, b.low, b.timestamp))
                continue
            keep_l.append(sl)
        intact_l = keep_l

    return out


def _find_leg_fvg_k(bars: Sequence, atrs: Sequence[float], start_idx: int, end_idx: int,
                    direction: str, min_gap_atr: float) -> Optional[tuple]:
    """(alt, üst, k) — k FVG'yi tamamlayan 3. mumun indeksi."""
    lo_i = max(2, start_idx + 2)
    for k in range(end_idx, lo_i - 1, -1):
        a = atrs[k] or (bars[k].high - bars[k].low)
        if direction == "BULL":
            if bars[k].low > bars[k - 2].high and bars[k - 1].close > bars[k - 2].high:
                gap = bars[k].low - bars[k - 2].high
                if gap >= min_gap_atr * a:
                    return (bars[k - 2].high, bars[k].low, k)
        else:
            if bars[k].high < bars[k - 2].low and bars[k - 1].close < bars[k - 2].low:
                gap = bars[k - 2].low - bars[k].high
                if gap >= min_gap_atr * a:
                    return (bars[k].high, bars[k - 2].low, k)
    return None


def _find_leg_fvg(bars: Sequence, atrs: Sequence[float], start_idx: int, end_idx: int,
                  direction: str, min_gap_atr: float) -> Optional[tuple]:
    r = _find_leg_fvg_k(bars, atrs, start_idx, end_idx, direction, min_gap_atr)
    return (r[0], r[1]) if r else None


def _is_swing_broken_before(bars: Sequence, sw: Swing, before_idx: int, want: str) -> bool:
    for m in range(sw.idx + 1, before_idx):
        if want == "BULL" and bars[m].close > sw.price:
            return True
        if want == "BEAR" and bars[m].close < sw.price:
            return True
    return False


def find_setup(bars: Sequence, params: Params = Params()) -> Optional[Setup]:
    n = len(bars)
    if n < params.min_bars:
        return None
    atrs = atr(bars, params.atr_period)
    sw_list = swings(bars, params.swing_k)
    sweeps = detect_sweeps(bars, sw_list, params.sweep_lookback_bars)
    if not sweeps:
        return None

    for swp in reversed(sweeps):
        if (n - 1 - swp.idx) > params.max_setup_age_h1:
            break
        want = swp.direction
        opp_kind = "H" if want == "BULL" else "L"
        max_b = min(n - 1, swp.idx + params.choch_window_bars)
        choch_idx = None
        choch_level = None

        for b_idx in range(swp.idx, max_b + 1):
            cands = [
                s for s in sw_list
                if s.kind == opp_kind
                and s.confirmed_idx < b_idx
                and swp.sw_idx < s.idx < swp.idx
                and not _is_swing_broken_before(bars, s, b_idx, want)
            ]
            if not cands:
                continue
            ref = cands[-1]
            if (want == "BULL" and bars[b_idx].close > ref.price) or (
                want == "BEAR" and bars[b_idx].close < ref.price
            ):
                choch_idx = b_idx
                choch_level = ref.price
                break
        if choch_idx is None or choch_level is None:
            continue

        fvg = _find_leg_fvg_k(bars, atrs, swp.idx, choch_idx, want, params.fvg_min_gap_atr)
        if fvg is None and params.fvg_after_choch and choch_idx + 1 <= n - 1:
            # Önce eski kural (üstteki çağrı) denenir; yalnız o başarısızsa CHoCH'ten sonraki
            # TEK mum (3. mum = choch_idx+1, kapanmış) kabul edilir → eski kurulumlar değişmez.
            fvg = _find_leg_fvg_k(bars, atrs, swp.idx, choch_idx + 1, want, params.fvg_min_gap_atr)
        if fvg is None:
            continue

        sweep_ext = (
            min(bars[j].low for j in range(swp.idx, choch_idx + 1))
            if want == "BULL"
            else max(bars[j].high for j in range(swp.idx, choch_idx + 1))
        )
        invalid = any(
            (bars[j].close < sweep_ext) if want == "BULL" else (bars[j].close > sweep_ext)
            for j in range(choch_idx + 1, n)
        )
        if invalid:
            continue

        atr_now = float(atrs[-1])
        sl = (sweep_ext - params.sl_buffer_atr * atr_now) if want == "BULL" else (sweep_ext + params.sl_buffer_atr * atr_now)
        return Setup(
            direction=want,
            sweep_idx=swp.idx,
            choch_idx=choch_idx,
            sweep_time=swp.timestamp,
            sweep_extreme=sweep_ext,
            choch_level=choch_level,
            fvg_bottom=fvg[0],
            fvg_top=fvg[1],
            atr14=atr_now,
            sl=sl,
            fvg_end_idx=fvg[2],
        )
    return None


def evaluate(bars: Sequence, live_price: float, params: Params = Params(), entry_mode: str = "confirm") -> EvalResult:
    if len(bars) < params.min_bars or live_price <= 0:
        return EvalResult("NO_DATA", None, None, 0.0, None, None, None, "Yetersiz veri")
    setup = find_setup(bars, params)
    if setup is None:
        atr_now = float(atr(bars, params.atr_period)[-1])
        return EvalResult("NO_ZONE", None, None, atr_now, None, None, None, "Sweep+CHoCH kurulumu yok")

    n = len(bars)
    # Tetik mumu: eski kurulumlarda CHoCH mumu (fvg_end_idx <= choch_idx); E21'de FVG'yi
    # CHoCH'ten sonra tamamlayan mum. max() eski davranışı birebir korur.
    trigger_idx = max(setup.choch_idx, setup.fvg_end_idx)
    if entry_mode == "confirm":
        if trigger_idx != n - 1:
            return EvalResult("WAIT_ZONE", None, setup.sl, setup.atr14, setup.fvg_bottom, setup.fvg_top, setup.sweep_time,
                              "CHoCH teyit mumu kapandı/eski")
    else:
        touched = any(bars[j].low <= setup.fvg_top and bars[j].high >= setup.fvg_bottom for j in range(trigger_idx + 1, n))
        if touched or not (setup.fvg_bottom <= live_price <= setup.fvg_top):
            return EvalResult("WAIT_ZONE", None, setup.sl, setup.atr14, setup.fvg_bottom, setup.fvg_top, setup.sweep_time,
                              "Dönüş FVG bölgesi bekleniyor")

    r_dist = abs(live_price - setup.sl)
    if setup.atr14 <= 0 or r_dist < params.r_min_atr * setup.atr14 or r_dist > params.r_max_atr * setup.atr14:
        return EvalResult("R_BAND", None, setup.sl, setup.atr14, setup.fvg_bottom, setup.fvg_top, setup.sweep_time,
                          "Stop mesafesi R bandı dışında")

    direction = "BUY" if setup.direction == "BULL" else "SELL"
    return EvalResult(None, direction, setup.sl, setup.atr14, setup.fvg_bottom, setup.fvg_top, setup.sweep_time,
                      f"Sweep+CHoCH {direction} ({entry_mode})")
