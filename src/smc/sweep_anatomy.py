"""Saf Sweep+CHoCH grafik anatomisi ve strateji değerlendirme/hata teşhisi modülü.

Mevcut karar motorunu (src/smc/sweep_reversal.py) DEĞİŞTİRMEZ; yalnızca
primitiflerini okuyarak grafik koordinatları, ön likidite engelleri ve
işlem sonrası MFE/MAE/Retest teşhislerini üretir (I/O ve saat yok).
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence

from src.smc import sweep_reversal as sr


def _iso(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _price_decimals(symbol: str) -> int:
    s = (symbol or "").upper()
    if "XAU" in s or "NAS" in s or "TEC" in s or "US30" in s or "SPX" in s:
        return 2
    if "JPY" in s:
        return 3
    return 5


def _find_leg_fvg_indices(
    bars: Sequence,
    atrs: Sequence[float],
    start_idx: int,
    end_idx: int,
    direction: str,
    min_gap_atr: float,
) -> Optional[tuple]:
    """sweep_reversal._find_leg_fvg ile birebir aynı mantık; ek olarak k indeksini döner."""
    lo_i = max(2, start_idx + 2)
    for k in range(end_idx, lo_i - 1, -1):
        a = atrs[k] or (bars[k].high - bars[k].low)
        if direction == "BULL":
            if bars[k].low > bars[k - 2].high and bars[k - 1].close > bars[k - 2].high:
                gap = bars[k].low - bars[k - 2].high
                if gap >= min_gap_atr * a:
                    return (k - 2, k, bars[k - 2].high, bars[k].low, gap)
        else:
            if bars[k].high < bars[k - 2].low and bars[k - 1].close < bars[k - 2].low:
                gap = bars[k - 2].low - bars[k].high
                if gap >= min_gap_atr * a:
                    return (k - 2, k, bars[k].high, bars[k - 2].low, gap)
    return None


def intact_swings(bars: Sequence, sw_list: Sequence[sr.Swing], ref_price: float) -> Dict[str, List[sr.Swing]]:
    """Verilen son bar dizisinde henüz kırılmamış tepe (BSL) ve dip (SSL) swing'leri döner."""
    highs: List[sr.Swing] = []
    lows: List[sr.Swing] = []
    for sw in sw_list:
        after = bars[sw.idx + 1 :]
        if sw.kind == "H" and sw.price > ref_price:
            if not any(b.high > sw.price for b in after):
                highs.append(sw)
        elif sw.kind == "L" and sw.price < ref_price:
            if not any(b.low < sw.price for b in after):
                lows.append(sw)
    return {"BSL": highs, "SSL": lows}


def nearest_opposing_liquidity(
    bars: Sequence,
    direction: str,
    ref_price: float,
    atr_now: float,
    symbol: str = "",
) -> Optional[Dict[str, Any]]:
    """Giriş yönünün önündeki en yakın kırılmamış karşıt likiditeyi (BSL/SSL) bulur."""
    if not bars or ref_price <= 0:
        return None
    dec = _price_decimals(symbol)
    sw_list = sr.swings(bars, k=2)
    pools = intact_swings(bars, sw_list, ref_price)
    want_buy = direction.upper() in ("BUY", "BULL", "BULLISH")
    cands = pools["BSL"] if want_buy else pools["SSL"]
    if not cands:
        return None
    target = min(cands, key=lambda s: s.price - ref_price) if want_buy else max(cands, key=lambda s: s.price)
    dist = abs(target.price - ref_price)
    return {
        "kind": "BSL" if want_buy else "SSL",
        "price": round(float(target.price), dec),
        "timestamp": _iso(target.timestamp),
        "distance": round(dist, dec),
        "distance_atr": round(dist / atr_now, 2) if atr_now > 0 else None,
        "bars_ago": len(bars) - 1 - target.idx,
    }


def extract_sweep_geometry(
    bars: Sequence,
    params: sr.Params = sr.Params(),
    entry_mode: str = "confirm",
    live_price: Optional[float] = None,
    symbol: str = "",
) -> Optional[Dict[str, Any]]:
    """Verilen kapalı H1 mumlarından Sweep+CHoCH kurulumunun tam grafik geometrisini çıkarır."""
    setup = sr.find_setup(bars, params)
    if setup is None:
        return None

    dec = _price_decimals(symbol)
    atrs = sr.atr(bars, params.atr_period)
    sw_list = sr.swings(bars, params.swing_k)
    sweeps = sr.detect_sweeps(bars, sw_list, params.sweep_lookback_bars)
    swp = next((s for s in sweeps if s.idx == setup.sweep_idx), None)
    swept_sw = next((s for s in sw_list if swp is not None and s.idx == swp.sw_idx), None)

    opp_kind = "H" if setup.direction == "BULL" else "L"
    sw_idx = swp.sw_idx if swp is not None else -1
    choch_cands = [
        s for s in sw_list
        if s.kind == opp_kind
        and s.confirmed_idx < setup.choch_idx
        and sw_idx < s.idx < setup.sweep_idx
        and not sr._is_swing_broken_before(bars, s, setup.choch_idx, setup.direction)
    ]
    choch_ref = choch_cands[-1] if choch_cands else None

    fvg_info = _find_leg_fvg_indices(
        bars, atrs, setup.sweep_idx, setup.choch_idx, setup.direction, params.fvg_min_gap_atr
    )
    fvg_start_time = _iso(bars[fvg_info[0]].timestamp) if fvg_info else _iso(setup.sweep_time)
    fvg_end_time = _iso(bars[fvg_info[1]].timestamp) if fvg_info else _iso(bars[setup.choch_idx].timestamp)
    fvg_gap_atr = round(fvg_info[4] / setup.atr14, 2) if (fvg_info and setup.atr14 > 0) else None

    direction = "BUY" if setup.direction == "BULL" else "SELL"
    px = float(live_price) if (live_price is not None and live_price > 0) else float(bars[setup.choch_idx].close)
    sl_dist = abs(px - setup.sl)
    sl_atr_ratio = round(sl_dist / setup.atr14, 2) if setup.atr14 > 0 else None

    swept_level = float(swp.swept_level) if swp else float(setup.sweep_extreme)
    sweep_depth_atr = round(abs(setup.sweep_extreme - swept_level) / setup.atr14, 2) if setup.atr14 > 0 else None

    fvg_ce = round((setup.fvg_bottom + setup.fvg_top) / 2.0, dec)
    chase_atr = 0.0
    if setup.atr14 > 0:
        if direction == "BUY" and px > setup.fvg_top:
            chase_atr = round((px - setup.fvg_top) / setup.atr14, 2)
        elif direction == "SELL" and px < setup.fvg_bottom:
            chase_atr = round((setup.fvg_bottom - px) / setup.atr14, 2)

    barrier = nearest_opposing_liquidity(bars[: setup.choch_idx + 1], direction, px, setup.atr14, symbol=symbol)

    return {
        "strategy_core": "sweep_reversal",
        "entry_mode": entry_mode,
        "direction": direction,
        "swept_level": round(swept_level, dec),
        "swept_swing_time": _iso(swept_sw.timestamp) if swept_sw else _iso(setup.sweep_time),
        "sweep_time": _iso(setup.sweep_time),
        "sweep_extreme": round(float(setup.sweep_extreme), dec),
        "sweep_depth_atr": sweep_depth_atr,
        "choch_level": round(float(setup.choch_level), dec),
        "choch_ref_time": _iso(choch_ref.timestamp) if choch_ref else _iso(setup.sweep_time),
        "choch_time": _iso(bars[setup.choch_idx].timestamp),
        "bars_to_choch": int(setup.choch_idx - setup.sweep_idx),
        "fvg_bottom": round(float(setup.fvg_bottom), dec),
        "fvg_top": round(float(setup.fvg_top), dec),
        "fvg_ce": fvg_ce,
        "fvg_start_time": fvg_start_time,
        "fvg_end_time": fvg_end_time,
        "fvg_gap_atr": fvg_gap_atr,
        "atr14": round(float(setup.atr14), dec),
        "structural_sl": round(float(setup.sl), dec),
        "sl_atr_ratio": sl_atr_ratio,
        "chase_atr": chase_atr,
        "barrier": barrier,
    }


def inspect_live_radar_structure(
    bars: Sequence,
    live_price: float,
    params: sr.Params = sr.Params(),
    entry_mode: str = "confirm",
    symbol: str = "",
) -> Dict[str, Any]:
    """Canlı parite grafiği için BSL/SSL likidite havuzunu, aktif kurulumu veya gelişen Sweep'i döner."""
    dec = _price_decimals(symbol)
    if len(bars) < params.min_bars or live_price <= 0:
        return {
            "strategy_core": "sweep_reversal",
            "has_data": False,
            "code": "NO_DATA",
            "nearest_bsl": None,
            "nearest_ssl": None,
            "geometry": None,
            "pending_sweep": None,
        }

    atrs = sr.atr(bars, params.atr_period)
    atr_now = float(atrs[-1]) if atrs else 0.0
    sw_list = sr.swings(bars, params.swing_k)
    pools = intact_swings(bars, sw_list, live_price)

    nearest_bsl = None
    if pools["BSL"]:
        top_sw = min(pools["BSL"], key=lambda s: s.price - live_price)
        dist = top_sw.price - live_price
        nearest_bsl = {
            "kind": "BSL",
            "price": round(float(top_sw.price), dec),
            "timestamp": _iso(top_sw.timestamp),
            "distance": round(dist, dec),
            "distance_atr": round(dist / atr_now, 2) if atr_now > 0 else None,
            "bars_ago": len(bars) - 1 - top_sw.idx,
        }

    nearest_ssl = None
    if pools["SSL"]:
        bot_sw = max(pools["SSL"], key=lambda s: s.price)
        dist = live_price - bot_sw.price
        nearest_ssl = {
            "kind": "SSL",
            "price": round(float(bot_sw.price), dec),
            "timestamp": _iso(bot_sw.timestamp),
            "distance": round(dist, dec),
            "distance_atr": round(dist / atr_now, 2) if atr_now > 0 else None,
            "bars_ago": len(bars) - 1 - bot_sw.idx,
        }

    ev = sr.evaluate(bars, live_price, params=params, entry_mode=entry_mode)
    geom = extract_sweep_geometry(bars, params=params, entry_mode=entry_mode, live_price=live_price, symbol=symbol)

    pending_sweep = None
    if geom is None:
        sweeps = sr.detect_sweeps(bars, sw_list, params.sweep_lookback_bars)
        n = len(bars)
        recent = [s for s in sweeps if (n - 1 - s.idx) <= params.max_setup_age_h1]
        if recent:
            swp = recent[-1]
            swept_sw = next((s for s in sw_list if s.idx == swp.sw_idx), None)
            opp_kind = "H" if swp.direction == "BULL" else "L"
            opp_cands = [s for s in sw_list if s.kind == opp_kind and s.confirmed_idx < n and s.idx < swp.idx]
            opp_ref = opp_cands[-1] if opp_cands else None
            bars_used = (n - 1) - swp.idx
            bars_left = max(0, params.choch_window_bars - bars_used)
            pending_sweep = {
                "direction": "BUY" if swp.direction == "BULL" else "SELL",
                "swept_level": round(float(swp.swept_level), dec),
                "swept_swing_time": _iso(swept_sw.timestamp) if swept_sw else _iso(swp.timestamp),
                "sweep_time": _iso(swp.timestamp),
                "sweep_extreme": round(float(swp.extreme), dec),
                "needed_choch_level": round(float(opp_ref.price), dec) if opp_ref else None,
                "needed_choch_ref_time": _iso(opp_ref.timestamp) if opp_ref else None,
                "bars_left": bars_left,
            }

    return {
        "strategy_core": "sweep_reversal",
        "has_data": True,
        "code": ev.code or "READY",
        "reason": ev.reason,
        "atr14": round(atr_now, dec),
        "nearest_bsl": nearest_bsl,
        "nearest_ssl": nearest_ssl,
        "geometry": geom,
        "pending_sweep": pending_sweep,
    }


def parse_legacy_reason_zones(reason: str) -> Optional[Dict[str, Any]]:
    """Eski legacy sinyallerin metninden Order Block aralığını ayıklar."""
    if not reason:
        return None
    m = re.search(r"(Boğa|Ayı)\s+Order Block\s*\(([0-9.]+)-([0-9.]+)\)", reason)
    if not m:
        return None
    lo, hi = float(m.group(2)), float(m.group(3))
    return {
        "strategy_core": "legacy",
        "direction": "BUY" if m.group(1) == "Boğa" else "SELL",
        "ob_bottom": min(lo, hi),
        "ob_top": max(lo, hi),
        "ob_mt": (lo + hi) / 2.0,
    }


def evaluate_signal_diagnostics(
    bars_after: Sequence,
    *,
    direction: str,
    entry_price: float,
    sl: float,
    tp1: float,
    atr14: float = 0.0,
    geometry: Optional[Dict[str, Any]] = None,
    barrier: Optional[Dict[str, Any]] = None,
    signal_status: str = "ACTIVE",
    trade_status: Optional[str] = None,
    pnl: Optional[float] = None,
    r_min_atr: float = 1.0,
    r_max_atr: float = 4.5,
) -> Dict[str, Any]:
    """Stratejiyi yorumlamak ve hataları görmek için deterministik MFE/MAE/engel teşhisi."""
    is_buy = direction.upper() in ("BUY", "BULL", "BULLISH")
    risk = abs(float(entry_price) - float(sl))
    sl_atr_ratio = round(risk / atr14, 2) if atr14 and atr14 > 0 else (geometry or {}).get("sl_atr_ratio")

    chase_atr = (geometry or {}).get("chase_atr")
    fvg_bottom = (geometry or {}).get("fvg_bottom")
    fvg_top = (geometry or {}).get("fvg_top")
    if chase_atr is None and atr14 and atr14 > 0 and fvg_bottom is not None and fvg_top is not None:
        if is_buy and entry_price > fvg_top:
            chase_atr = round((entry_price - fvg_top) / atr14, 2)
        elif (not is_buy) and entry_price < fvg_bottom:
            chase_atr = round((fvg_bottom - entry_price) / atr14, 2)
        else:
            chase_atr = 0.0

    barrier_r = None
    eff_barrier = barrier or (geometry or {}).get("barrier")
    if eff_barrier and risk > 0:
        bp = float(eff_barrier["price"])
        if is_buy and entry_price < bp < tp1:
            barrier_r = round((bp - entry_price) / risk, 2)
        elif (not is_buy) and tp1 < bp < entry_price:
            barrier_r = round((entry_price - bp) / risk, 2)

    mfe_r = 0.0
    mae_r = 0.0
    fvg_retested = False if (fvg_bottom is not None and fvg_top is not None) else None
    counterfactual: Optional[str] = None

    if bars_after and risk > 0:
        for b in bars_after:
            fav = (b.high - entry_price) if is_buy else (entry_price - b.low)
            adv = (entry_price - b.low) if is_buy else (b.high - entry_price)
            mfe_r = max(mfe_r, fav / risk)
            mae_r = max(mae_r, adv / risk)
            if fvg_bottom is not None and fvg_top is not None:
                if b.low <= fvg_top and b.high >= fvg_bottom:
                    fvg_retested = True
            if counterfactual is None and signal_status in ("EXPIRED", "CANCELLED") and trade_status is None:
                sl_hit = (b.low <= sl) if is_buy else (b.high >= sl)
                tp_hit = (b.high >= tp1) if is_buy else (b.low <= tp1)
                if sl_hit:
                    counterfactual = "SL_WOULD_HIT"
                elif tp_hit:
                    counterfactual = "TP1_WOULD_HIT"
        if counterfactual is None and signal_status in ("EXPIRED", "CANCELLED") and trade_status is None:
            counterfactual = "NO_HIT_IN_WINDOW"

    mfe_r_val = round(mfe_r, 2) if bars_after and risk > 0 else None
    mae_r_val = round(mae_r, 2) if bars_after and risk > 0 else None

    tags: List[Dict[str, str]] = []
    if sl_atr_ratio is not None:
        if sl_atr_ratio >= max(3.5, r_max_atr * 0.78):
            tags.append({
                "tone": "warn",
                "code": "WIDE_SL",
                "text": f"Geniş Stop ({sl_atr_ratio}× ATR)",
                "detail": "Stop mesafesi R bandının üst ucuna yakın; giriş bacağı genişlemiş.",
            })
        elif sl_atr_ratio <= max(1.2, r_min_atr * 1.15):
            tags.append({
                "tone": "warn",
                "code": "TIGHT_SL",
                "text": f"Dar Stop ({sl_atr_ratio}× ATR)",
                "detail": "Yapısal stop normal gürültüye karşı görece dar kalmış.",
            })

    if chase_atr is not None and chase_atr >= 1.0:
        tags.append({
            "tone": "warn",
            "code": "FVG_CHASE",
            "text": f"FVG Dışı Giriş (+{chase_atr}× ATR)",
            "detail": "CHoCH kapanış girişi Bacak FVG bölgesinden uzaklaşmış.",
        })

    if barrier_r is not None and barrier_r < 1.9:
        tags.append({
            "tone": "warn",
            "code": "LIQUIDITY_BARRIER",
            "text": f"TP1 Önünde Likidite ({barrier_r}R)",
            "detail": f"2.0R hedefinden önce {barrier_r}R mesafede kırılmamış karşıt swing mevcut.",
        })

    if mfe_r_val is not None and mfe_r_val >= 1.0 and pnl is not None and pnl < 0:
        tags.insert(0, {
            "tone": "info",
            "code": "MFE_REVERSAL",
            "text": f"+{mfe_r_val}R Gördü → SL",
            "detail": "Fiyat hedef yönünde en az 1R ilerledikten sonra geri dönüp stoba çarptı.",
        })
    elif fvg_retested is True and pnl is not None and pnl > 0:
        tags.insert(0, {
            "tone": "ok",
            "code": "CLEAN_RETEST",
            "text": "Temiz FVG Retest",
            "detail": "Fiyat Bacak FVG bölgesini test edip TP1'e ulaştı.",
        })

    if counterfactual == "TP1_WOULD_HIT":
        tags.insert(0, {
            "tone": "info",
            "code": "MISSED_WINNER",
            "text": "Girseydi +2.0R (TP1)",
            "detail": "İşleme dönüşmedi; ancak sonraki pencerede TP1 seviyesine ulaştı.",
        })
    elif counterfactual == "SL_WOULD_HIT":
        tags.insert(0, {
            "tone": "ok",
            "code": "AVOIDED_LOSS",
            "text": "Korundu (-1.0R Önlenmiş)",
            "detail": "Sinyal kapandı/düştü; sonraki pencerede fiyat SL seviyesini kırdı.",
        })

    return {
        "sl_atr_ratio": sl_atr_ratio,
        "chase_atr": chase_atr,
        "barrier_r": barrier_r,
        "mfe_r": mfe_r_val,
        "mae_r": mae_r_val,
        "fvg_retested": fvg_retested,
        "counterfactual": counterfactual,
        "tags": tags[:4],
    }
