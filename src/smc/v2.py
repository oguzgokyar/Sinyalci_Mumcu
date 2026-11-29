"""SMC v2 — tek karar zincirinin kurulum katmanı (INVARIANT 8).

Saf fonksiyonlar; ağ, DB ve saat erişimi yok. Girdi her zaman KAPANMIŞ mumlardır (`closed_bars`).
Kurulum: H4 yapı yönü → H1'de o yönde yapı kırılımı → kırılım bacağının başındaki Order Block
→ bacağın OB'ye en yakın FVG'si → fiyat FVG içine ilk kez döndüğünde giriş, SL OB uzak kenarının ötesinde.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import List, Optional, Sequence


@dataclass(frozen=True)
class Params:
    swing_k_h4: int = 2
    swing_k_h1: int = 2
    fvg_min_gap_atr: float = 0.3
    ob_lookback: int = 3
    max_setup_age_h1: int = 48
    sl_buffer_atr: float = 0.1
    r_min_atr: float = 0.5
    r_max_atr: float = 3.0
    tp_r: float = 2.0
    atr_period: int = 14
    min_h1_bars: int = 60
    min_h4_bars: int = 30


DEFAULT = Params()


@dataclass(frozen=True)
class Swing:
    kind: str          # "H" | "L"
    idx: int
    price: float
    confirmed_idx: int


@dataclass(frozen=True)
class Break:
    direction: str     # "BULL" | "BEAR"
    idx: int
    level: float
    swing_idx: int
    kind: str          # "BOS" | "CHoCH"


@dataclass(frozen=True)
class Gap:
    direction: str
    top: float
    bottom: float
    idx: int           # 3. mum (onay)


@dataclass(frozen=True)
class Setup:
    direction: str
    ob_top: float
    ob_bottom: float
    ob_idx: int
    ob_time: datetime
    fvg_top: float
    fvg_bottom: float
    fvg_idx: int
    break_idx: int
    break_kind: str
    sl: float


@dataclass(frozen=True)
class Decision:
    code: Optional[str]          # None = giriş koşulları tamam
    bias: Optional[str]
    setup: Optional[Setup]
    atr: float
    score: int                   # yalnızca gösterim: yön 25 + bölge 50 + giriş 25
    reasons: List[str]


def closed_bars(bars: Sequence, now: datetime, hours: int) -> list:
    """Kapanmış mumlar (açılış + süre <= now). Oluşan mum karar yapısına asla girmez (INVARIANT 1)."""
    span = timedelta(hours=hours)
    return [b for b in bars if b.timestamp + span <= now]


def atr(bars: Sequence, period: int = 14) -> List[float]:
    out: List[float] = []
    trs: List[float] = []
    for i, b in enumerate(bars):
        tr = b.high - b.low if i == 0 else max(b.high - b.low, abs(b.high - bars[i - 1].close),
                                               abs(b.low - bars[i - 1].close))
        trs.append(tr)
        w = trs[-period:]
        out.append(sum(w) / len(w))
    return out


def swings(bars: Sequence, k: int) -> List[Swing]:
    """Fraktal swing: solda k mumdan kesin büyük, sağda k mumdan büyük-eşit (eşitlikte ilk mum). Onay idx + k."""
    out: List[Swing] = []
    for i in range(k, len(bars) - k):
        h, lo = bars[i].high, bars[i].low
        left, right = bars[i - k:i], bars[i + 1:i + k + 1]
        if all(h > x.high for x in left) and all(h >= x.high for x in right):
            out.append(Swing("H", i, h, i + k))
        if all(lo < x.low for x in left) and all(lo <= x.low for x in right):
            out.append(Swing("L", i, lo, i + k))
    return out


def structure(bars: Sequence, k: int) -> List[Break]:
    """Gövde kapanışıyla kırılım. Her seviye bir kez; mum başına tek kırılım; ilk kırılım BOS, ters yön CHoCH."""
    by_conf: dict = {}
    for s in swings(bars, k):
        by_conf.setdefault(s.confirmed_idx, []).append(s)
    last_h: Optional[Swing] = None
    last_l: Optional[Swing] = None
    trend: Optional[str] = None
    out: List[Break] = []
    for i, b in enumerate(bars):
        for s in by_conf.get(i, []):
            if s.kind == "H":
                last_h = s
            else:
                last_l = s
        if last_h is not None and b.close > last_h.price:
            out.append(Break("BULL", i, last_h.price, last_h.idx, "CHoCH" if trend == "BEAR" else "BOS"))
            trend, last_h = "BULL", None
        elif last_l is not None and b.close < last_l.price:
            out.append(Break("BEAR", i, last_l.price, last_l.idx, "CHoCH" if trend == "BULL" else "BOS"))
            trend, last_l = "BEAR", None
    return out


def bias(h4: Sequence, p: Params = DEFAULT) -> Optional[str]:
    brs = structure(h4, p.swing_k_h4)
    return brs[-1].direction if brs else None


def fvgs(bars: Sequence, atrs: Sequence[float], min_gap_atr: float) -> List[Gap]:
    out: List[Gap] = []
    for i in range(2, len(bars)):
        a, c = bars[i - 2], bars[i]
        if c.low > a.high and c.low - a.high >= min_gap_atr * atrs[i]:
            out.append(Gap("BULL", c.low, a.high, i))
        elif c.high < a.low and a.low - c.high >= min_gap_atr * atrs[i]:
            out.append(Gap("BEAR", a.low, c.high, i))
    return out


def find_setup(h1: Sequence, direction: str, p: Params = DEFAULT) -> Optional[Setup]:
    """`direction` yönündeki EN SON H1 kırılımının OB + FVG kurulumu; taze değilse None (eski kırılıma dönülmez)."""
    n = len(h1)
    atrs = atr(h1, p.atr_period)
    brs = [b for b in structure(h1, p.swing_k_h1) if b.direction == direction]
    if not brs:
        return None
    br = brs[-1]
    if n - 1 - br.idx > p.max_setup_age_h1:
        return None
    bull = direction == "BULL"
    seg = range(br.swing_idx, br.idx + 1)
    ext = min(seg, key=lambda j: h1[j].low) if bull else max(seg, key=lambda j: h1[j].high)
    opposite = (lambda x: x.close < x.open) if bull else (lambda x: x.close > x.open)
    ob_idx = next((j for j in range(ext, max(ext - p.ob_lookback, 0) - 1, -1) if opposite(h1[j])), ext)
    ob = h1[ob_idx]
    leg = [g for g in fvgs(h1, atrs, p.fvg_min_gap_atr) if g.direction == direction and ob_idx < g.idx <= br.idx]
    if not leg:
        return None
    g = leg[0]
    for j in range(g.idx + 1, n):           # tazelik: yalnızca kapanmış mumlar
        x = h1[j]
        if bull and (x.close < ob.low or x.low <= g.top):
            return None
        if not bull and (x.close > ob.high or x.high >= g.bottom):
            return None
    buf = p.sl_buffer_atr * atrs[-1]
    sl = ob.low - buf if bull else ob.high + buf
    return Setup(direction, ob.high, ob.low, ob_idx, ob.timestamp, g.top, g.bottom, g.idx, br.idx, br.kind, sl)


def in_entry(setup: Setup, price: float) -> bool:
    return setup.fvg_bottom <= price <= setup.fvg_top


def r_ok(setup: Setup, entry: float, atr_now: float, p: Params = DEFAULT) -> bool:
    r = abs(entry - setup.sl)
    return atr_now > 0 and p.r_min_atr * atr_now <= r <= p.r_max_atr * atr_now


def evaluate(h1_closed: Sequence, h4_closed: Sequence, price: float, p: Params = DEFAULT) -> Decision:
    if len(h1_closed) < p.min_h1_bars or len(h4_closed) < p.min_h4_bars or not price or price <= 0:
        return Decision("NO_DATA", None, None, 0.0, 0,
                        [f"Yetersiz kapanmış mum (H1 ≥ {p.min_h1_bars}, H4 ≥ {p.min_h4_bars})"])
    d = bias(h4_closed, p)
    s = find_setup(h1_closed, d, p) if d else None
    return evaluate_with(d, s, atr(h1_closed, p.atr_period)[-1], price, p)


def evaluate_with(d: Optional[str], s: Optional[Setup], a: float, price: float, p: Params = DEFAULT) -> Decision:
    """Yapı (yön, kurulum, ATR) hazırken yalnızca fiyata bağlı adımlar: giriş bölgesi ve R bandı."""
    if d is None:
        return Decision("NO_BIAS", None, None, a, 0, ["H4'te henüz yapı kırılımı yok"])
    reasons = [f"H4 yön: {'Boğa' if d == 'BULL' else 'Ayı'}"]
    if s is None:
        return Decision("NO_ZONE", d, None, a, 25, reasons + ["H1'de bu yönde taze Order Block + FVG yok"])
    reasons += [f"H1 Order Block {s.ob_bottom:.5g}–{s.ob_top:.5g} ({s.break_kind})",
                f"FVG {s.fvg_bottom:.5g}–{s.fvg_top:.5g}"]
    if not in_entry(s, price):
        return Decision("WAIT_ZONE", d, s, a, 75, reasons + ["Fiyat FVG'ye dönmedi"])
    reasons.append("Fiyat FVG içinde")
    if not r_ok(s, price, a, p):
        return Decision("R_BAND", d, s, a, 75,
                        reasons + [f"Stop mesafesi {abs(price - s.sl) / a:.2f} ATR (bant {p.r_min_atr}–{p.r_max_atr})"])
    reasons.append(f"SL OB ötesi {s.sl:.5g} ({abs(price - s.sl) / a:.2f} ATR)")
    return Decision(None, d, s, a, 100, reasons)
