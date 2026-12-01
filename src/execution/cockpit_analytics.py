"""Kokpit Analizler sekmesi için deterministik strateji, likidite ve dönem özeti."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from statistics import median
from typing import Any, Dict, List, Optional, Tuple, TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover
    from src.execution.autopilot_engine import AutopilotEngine

_SYM_ALIASES = {"USTEC": "NAS100", "US100": "NAS100", "NDX": "NAS100"}

# Doğrulanmış Run 35 (P3A_WIDER_5M, 2023-01 -> 2026-07, n=424) referans değerleri
RUN35_BASELINE: Dict[str, Any] = {
    "label": "Run 35 (P3A_WIDER_5M · 43 ay OOS)",
    "trades_count": 424,
    "win_rate_pct": 36.1,
    "expected_r": 0.061,
    "total_r": 25.85,
    "max_dd_r": 20.0,
    "median_hold_hours": 38.3,
    "freq_basket_per_month": 9.9,
    "freq_symbol_per_month": 2.0,
}


def normalize_symbol(symbol: Optional[str]) -> str:
    s = (symbol or "EURUSD").strip().upper()
    return _SYM_ALIASES.get(s, s)


def _symbol_match(a: Optional[str], b: Optional[str]) -> bool:
    return normalize_symbol(a) == normalize_symbol(b)


def _price_decimals(symbol: str) -> int:
    s = normalize_symbol(symbol)
    if "XAU" in s or "NAS" in s or "US30" in s or "SPX" in s:
        return 2
    if "JPY" in s:
        return 3
    return 5


def day_window_utc(day_str: str, boundary: str = "utc") -> Tuple[datetime, datetime]:
    from src.execution.autopilot_engine import DAY_START_HOUR_UTC

    d = date.fromisoformat(day_str)
    hour = DAY_START_HOUR_UTC.get(boundary, 0)
    shift = timedelta(hours=(24 - hour) % 24)
    start_utc = datetime(d.year, d.month, d.day, 0, 0, tzinfo=timezone.utc) - shift
    return start_utc, start_utc + timedelta(days=1)


def _trade_r_and_hold(t: Dict[str, Any]) -> Tuple[Optional[float], Optional[float]]:
    from src.execution.autopilot_engine import calculate_trade_metrics

    r_mult: Optional[float] = None
    try:
        _, _, sl_risk, _, _, _ = calculate_trade_metrics(
            t["symbol"], t["direction"], float(t["entry_price"]),
            float(t["stop_loss"]), float(t["stop_loss"]), float(t["take_profit"]), float(t["lot_size"]),
        )
        if sl_risk > 0 and t.get("pnl") is not None:
            r_mult = round(float(t["pnl"]) / sl_risk, 2)
    except Exception:
        r_mult = None

    hold_h: Optional[float] = None
    if t.get("entry_time") and t.get("exit_time"):
        try:
            et = datetime.fromisoformat(t["entry_time"])
            xt = datetime.fromisoformat(t["exit_time"])
            hold_h = round(max(0.0, (xt - et).total_seconds() / 3600.0), 2)
        except Exception:
            hold_h = None
    return r_mult, hold_h


def _get_h1_bars(engine: "AutopilotEngine", symbol: str) -> List[Any]:
    sc = getattr(engine, "screener", None)
    last_bars = getattr(sc, "last_bars", None) or {}
    for key in (symbol, symbol.upper(), "USTEC" if symbol == "NAS100" else symbol):
        bars = last_bars.get(key)
        if bars:
            return list(bars)
    le = getattr(engine, "live_engine", None)
    if le is not None and _symbol_match(getattr(le, "primary_symbol", None), symbol):
        from src.common.types import TimeFrame
        cb = getattr(le, "cached_bars", {}) or {}
        if cb.get(TimeFrame.H1):
            return list(cb[TimeFrame.H1])
    return []


def _diagnose_sweep_and_market(
    engine: "AutopilotEngine",
    symbol: str,
    now_dt: datetime,
    is_today: bool,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    from src.smc import sweep_reversal as sr
    from src.execution import decision_chain as chain
    from src.execution.screener_engine import calculate_technicals

    dec = _price_decimals(symbol)
    exp_cfg = getattr(engine, "exp_cfg", None)
    r_min = exp_cfg.r_min_atr if exp_cfg else 1.0
    r_max = exp_cfg.r_max_atr if exp_cfg else 4.5
    entry_mode = exp_cfg.entry_mode if exp_cfg else "confirm"

    raw_bars = _get_h1_bars(engine, symbol)
    c_bars = sr.closed_bars(raw_bars, now_dt) if raw_bars else []
    live_px = engine.get_realtime_price(symbol, fallback_price=None, allow_cache=True)
    if (not live_px or live_px <= 0) and c_bars:
        live_px = float(c_bars[-1].close)

    next_hour = now_dt.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    next_h1_min = max(0, int((next_hour - now_dt).total_seconds() // 60))

    shield_block = engine.entry_shield_block(symbol, now_dt) if is_today else None
    snap = engine.pipeline_snapshot() if is_today else {"symbols": [], "funnel": {}}
    sym_pipe = next((s for s in (snap.get("symbols") or []) if _symbol_match(s.get("symbol"), symbol)), None)

    if len(c_bars) < 20 or not live_px or live_px <= 0:
        diag = {
            "has_data": False,
            "live_price": live_px,
            "next_h1_close_min": next_h1_min,
            "stage_code": sym_pipe.get("code") if sym_pipe else "NO_DATA",
            "stage_label": sym_pipe.get("label") if sym_pipe else "Yeterli kapalı H1 mumu bekleniyor",
            "shield_block": {"code": shield_block[0], "detail": shield_block[1]} if shield_block else None,
            "steps": [],
            "nearest_bsl": None,
            "nearest_ssl": None,
            "trigger_note": "İlk tarama döngüsüyle H1 mumları dolduğunda likidite seviyeleri hesaplanır.",
        }
        market = {
            "has_data": False,
            "volatility_label": "Veri bekleniyor",
            "atr_ratio": None,
            "atr14": None,
            "trend_label": "Veri bekleniyor",
            "efficiency_24h": None,
            "range_pos_pct": None,
            "rsi14": None,
            "hmm_regime": None,
            "upcoming_news": [],
        }
        return diag, market

    atrs = sr.atr(c_bars, 14)
    atr_now = float(atrs[-1]) if atrs else 0.0
    sw_list = sr.swings(c_bars, k=2)

    n = len(c_bars)
    intact_highs = []
    intact_lows = []
    for sw in sw_list:
        after = c_bars[sw.idx + 1 :]
        if sw.kind == "H" and sw.price > live_px:
            if not any(b.high > sw.price for b in after):
                intact_highs.append(sw)
        elif sw.kind == "L" and sw.price < live_px:
            if not any(b.low < sw.price for b in after):
                intact_lows.append(sw)

    nearest_bsl = None
    if intact_highs:
        top_sw = min(intact_highs, key=lambda s: s.price - live_px)
        dist = top_sw.price - live_px
        nearest_bsl = {
            "price": round(top_sw.price, dec),
            "distance": round(dist, dec),
            "distance_atr": round(dist / atr_now, 2) if atr_now > 0 else None,
            "bars_ago": n - 1 - top_sw.idx,
        }

    nearest_ssl = None
    if intact_lows:
        bot_sw = max(intact_lows, key=lambda s: s.price)
        dist = live_px - bot_sw.price
        nearest_ssl = {
            "price": round(bot_sw.price, dec),
            "distance": round(dist, dec),
            "distance_atr": round(dist / atr_now, 2) if atr_now > 0 else None,
            "bars_ago": n - 1 - bot_sw.idx,
        }

    params = sr.Params(r_min_atr=r_min, r_max_atr=r_max)
    sweeps = sr.detect_sweeps(c_bars, sw_list, params.sweep_lookback_bars)
    recent_sweeps = [s for s in sweeps if (n - 1 - s.idx) <= params.max_setup_age_h1]
    latest_sweep = recent_sweeps[-1] if recent_sweeps else None
    setup = sr.find_setup(c_bars, params)
    ev = sr.evaluate(c_bars, live_px, params=params, entry_mode=entry_mode)

    step_sweep_ok = latest_sweep is not None
    step_choch_ok = setup is not None
    step_fvg_ok = setup is not None
    step_confirm_ok = ev.code in (None, "R_BAND")
    step_rband_ok = ev.code is None

    steps = [
        {
            "id": "sweep",
            "title": "1. Likidite Süpürme (Sweep)",
            "ok": step_sweep_ok,
            "detail": (
                f"{'Boğa (dip süpürme)' if latest_sweep.direction == 'BULL' else 'Ayı (tepe süpürme)'} · "
                f"{n - 1 - latest_sweep.idx} mum önce @ {round(latest_sweep.swept_level, dec)}"
                if latest_sweep
                else "Son 12 kapalı H1 mumunda kırılmamış swing süpürmesi yok"
            ),
        },
        {
            "id": "choch_fvg",
            "title": "2. CHoCH + Bacak FVG (≥0.3 ATR)",
            "ok": step_choch_ok and step_fvg_ok,
            "detail": (
                f"CHoCH @ {round(setup.choch_level, dec)} · FVG {round(setup.fvg_bottom, dec)}–{round(setup.fvg_top, dec)}"
                if setup
                else ("Sweep sonrası ters yapı kırılımı veya FVG bekleniyor" if step_sweep_ok else "Önce Sweep bekleniyor")
            ),
        },
        {
            "id": "confirm",
            "title": "3. Giriş Teyidi",
            "ok": step_confirm_ok,
            "detail": "Teyit mumu kapandı / hazır" if step_confirm_ok else ev.reason,
        },
        {
            "id": "r_band",
            "title": f"4. Yapısal SL & R Bandı ({r_min:g}–{r_max:g} ATR)",
            "ok": step_rband_ok,
            "detail": (
                f"SL {round(ev.sl, dec)} ({round(abs(live_px - ev.sl) / atr_now, 2)}x ATR)"
                if (ev.sl is not None and atr_now > 0)
                else "Aktif kurulum oluştuğunda kontrol edilir"
            ),
        },
    ]

    if ev.code is None and ev.direction:
        trigger_note = f"Kurulum hazır ({ev.direction}) — kalkanlar açıksa bir sonraki döngüde işleme dönebilir."
    elif nearest_bsl and nearest_ssl:
        trigger_note = (
            f"Yukarıda BSL {nearest_bsl['price']} (+{nearest_bsl['distance_atr']} ATR), "
            f"aşağıda SSL {nearest_ssl['price']} (-{nearest_ssl['distance_atr']} ATR) süpürmesi izleniyor."
        )
    elif nearest_bsl:
        trigger_note = f"En yakın tepe likiditesi BSL {nearest_bsl['price']} (+{nearest_bsl['distance_atr']} ATR)."
    elif nearest_ssl:
        trigger_note = f"En yakın dip likiditesi SSL {nearest_ssl['price']} (-{nearest_ssl['distance_atr']} ATR)."
    else:
        trigger_note = "Yeni swing yüksek/düşük seviyelerinin oluşması bekleniyor."

    code = (sym_pipe.get("code") if sym_pipe else None) or (ev.code or "READY")
    diag = {
        "has_data": True,
        "live_price": round(live_px, dec),
        "next_h1_close_min": next_h1_min,
        "stage_code": code,
        "stage_label": chain.label(code) if code != "READY" else "Kurulum hazır (85/100)",
        "shield_block": {"code": shield_block[0], "detail": shield_block[1]} if shield_block else None,
        "steps": steps,
        "nearest_bsl": nearest_bsl,
        "nearest_ssl": nearest_ssl,
        "trigger_note": trigger_note,
    }

    atr_window = [a for a in atrs[-100:] if a > 0]
    med_atr = float(median(atr_window)) if atr_window else atr_now
    atr_ratio = round(atr_now / med_atr, 2) if med_atr > 0 else 1.0
    if atr_ratio < 0.80:
        vol_label = "Düşük Volatilite / Sıkışma"
    elif atr_ratio > 1.25:
        vol_label = "Yüksek Volatilite / Geniş Bant"
    else:
        vol_label = "Normal Volatilite"

    k_eff = min(24, len(c_bars) - 1)
    closes = [float(b.close) for b in c_bars]
    net_move = abs(closes[-1] - closes[-1 - k_eff])
    path_move = sum(abs(closes[i] - closes[i - 1]) for i in range(len(closes) - k_eff, len(closes)))
    eff = round(net_move / path_move, 2) if path_move > 0 else 0.0
    net_dir = "Yukarı" if closes[-1] > closes[-1 - k_eff] else ("Aşağı" if closes[-1] < closes[-1 - k_eff] else "Yatay")
    if eff >= 0.35:
        trend_label = f"Temiz {net_dir} Trend"
    elif eff >= 0.18:
        trend_label = f"Dalgalı / Geçiş ({net_dir})"
    else:
        trend_label = "Yatay Testere / Menzil"

    hi_w = max(float(b.high) for b in c_bars[-100:])
    lo_w = min(float(b.low) for b in c_bars[-100:])
    range_pos = round(((live_px - lo_w) / (hi_w - lo_w)) * 100.0, 1) if hi_w > lo_w else 50.0
    techs = calculate_technicals(closes)

    news_svc = getattr(engine, "news_service", None)
    upcoming_news: List[Dict[str, Any]] = []
    if news_svc is not None and hasattr(news_svc, "guard"):
        try:
            upcoming_news = news_svc.guard.get_upcoming_events(symbol=symbol, hours_ahead=24)[:4]
        except Exception:
            upcoming_news = []

    regime_val = None
    le = getattr(engine, "live_engine", None)
    if le is not None and _symbol_match(getattr(le, "primary_symbol", None), symbol):
        reg = getattr(le, "latest_regime", None)
        regime_val = reg.value if reg is not None else None

    market = {
        "has_data": True,
        "bars_count": len(c_bars),
        "volatility_label": vol_label,
        "atr_ratio": atr_ratio,
        "atr14": round(atr_now, dec),
        "trend_label": trend_label,
        "efficiency_24h": eff,
        "range_pos_pct": range_pos,
        "range_high": round(hi_w, dec),
        "range_low": round(lo_w, dec),
        "rsi14": techs.get("rsi"),
        "hmm_regime": regime_val,
        "upcoming_news": upcoming_news,
    }
    return diag, market


def build_cockpit_analytics(
    engine: "AutopilotEngine",
    day: Optional[str] = None,
    symbol: Optional[str] = None,
) -> Dict[str, Any]:
    """Kokpit Analizler sekmesi için birleşik günlük + parite + strateji röntgeni."""
    from src.execution.autopilot_engine import compute_day_start, day_label
    from src.execution.signal_lifecycle import REASON_LABELS_TR

    boundary = engine.circuit_cfg.day_boundary
    now_dt = engine.clock.now().astimezone(timezone.utc)
    today_str = day_label(compute_day_start(now_dt, boundary), boundary)
    target_day = day or today_str
    target_date = date.fromisoformat(target_day)
    today_date = date.fromisoformat(today_str)
    is_today = target_day == today_str
    req_sym = normalize_symbol(symbol)

    archived = engine.db.get_daily_row(target_day)
    if archived and archived.get("day_start_utc") and archived.get("day_end_utc"):
        win_start = datetime.fromisoformat(archived["day_start_utc"])
        win_end = datetime.fromisoformat(archived["day_end_utc"])
        eff_boundary = archived.get("day_boundary") or boundary
    else:
        win_start, win_end = day_window_utc(target_day, boundary)
        eff_boundary = boundary

    start_iso, end_iso = win_start.isoformat(), win_end.isoformat()
    closed_trades = engine.db.get_closed_trades_between(start_iso, end_iso)
    opened_trades = engine.db.get_trades_opened_between(start_iso, end_iso)
    day_signals = engine.db.get_signals_between(start_iso, end_iso)

    seen_ids = set()
    all_day_trades: List[Dict[str, Any]] = []
    for t in closed_trades + opened_trades:
        if t["id"] in seen_ids:
            continue
        seen_ids.add(t["id"])
        r_mult, hold_h = _trade_r_and_hold(t)
        all_day_trades.append({
            "id": t["id"],
            "symbol": normalize_symbol(t["symbol"]),
            "direction": t["direction"],
            "status": t["status"],
            "entry_price": t["entry_price"],
            "exit_price": t.get("exit_price"),
            "lot_size": t["lot_size"],
            "pnl": round(float(t["pnl"]), 2) if t.get("pnl") is not None else None,
            "r_multiple": r_mult,
            "hold_hours": hold_h,
            "exit_reason": t.get("exit_reason"),
            "entry_time": t.get("entry_time"),
            "exit_time": t.get("exit_time"),
        })

    sym_closed = [t for t in closed_trades if _symbol_match(t["symbol"], req_sym)]
    sym_opened = [t for t in opened_trades if _symbol_match(t["symbol"], req_sym)]
    sym_signals = [s for s in day_signals if _symbol_match(s["symbol"], req_sym)]

    overall_profit = round(sum(float(t["pnl"]) for t in closed_trades if (t.get("pnl") or 0) > 0), 2)
    overall_loss = round(sum(float(t["pnl"]) for t in closed_trades if (t.get("pnl") or 0) < 0), 2)
    overall_net = round(overall_profit + overall_loss, 2)
    overall_wins = sum(1 for t in closed_trades if (t.get("pnl") or 0) > 0)
    overall_losses = sum(1 for t in closed_trades if (t.get("pnl") or 0) < 0)

    sym_net = round(sum(float(t.get("pnl") or 0.0) for t in sym_closed), 2)
    sym_wins = sum(1 for t in sym_closed if (t.get("pnl") or 0) > 0)
    sym_losses = sum(1 for t in sym_closed if (t.get("pnl") or 0) < 0)

    sig_reasons: Dict[str, int] = {}
    sig_status = {"ACTIVE": 0, "EXECUTED": 0, "EXPIRED": 0, "CANCELLED": 0}
    for s in sym_signals:
        st = (s.get("status") or "").upper()
        if st in sig_status:
            sig_status[st] += 1
        if st == "EXPIRED":
            rk = s.get("invalidation_reason") or "TTL_EXPIRED"
            lbl = REASON_LABELS_TR.get(rk, rk)
            sig_reasons[lbl] = sig_reasons.get(lbl, 0) + 1

    live_pos_sym: List[Dict[str, Any]] = []
    unrealized_total = 0.0
    sym_unrealized = 0.0
    if is_today:
        for p in engine.get_live_positions():
            unrealized_total += float(p.pnl or 0.0)
            if _symbol_match(p.symbol, req_sym):
                sym_unrealized += float(p.pnl or 0.0)
                live_pos_sym.append({
                    "id": p.id,
                    "direction": p.direction,
                    "pnl": round(float(p.pnl or 0.0), 2),
                    "holding_hours": round((p.holding_minutes or 0) / 60.0, 1),
                    "distance_to_tp_pips": p.distance_to_tp_pips,
                    "distance_to_sl_pips": p.distance_to_sl_pips,
                })

    since_30d = (now_dt - timedelta(days=30)).isoformat()
    recent_30d = engine.db.get_closed_trades_between(since_30d, (now_dt + timedelta(minutes=1)).isoformat())
    recent_sym = [t for t in recent_30d if _symbol_match(t["symbol"], req_sym)]

    def _summarize_live(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
        rs: List[float] = []
        holds: List[float] = []
        w = 0
        tot_pnl = 0.0
        for r in rows:
            p = float(r.get("pnl") or 0.0)
            tot_pnl += p
            if p > 0:
                w += 1
            rm, hh = _trade_r_and_hold(r)
            if rm is not None:
                rs.append(rm)
            if hh is not None:
                holds.append(hh)
        cnt = len(rows)
        return {
            "trades_count": cnt,
            "win_rate_pct": round(w / cnt * 100.0, 1) if cnt > 0 else None,
            "total_pnl": round(tot_pnl, 2),
            "avg_r": round(sum(rs) / len(rs), 2) if rs else None,
            "median_hold_hours": round(float(median(holds)), 1) if holds else None,
        }

    stats = engine.db.get_closed_trade_stats()
    cur_balance = round(engine.initial_balance + stats["pnl"], 2)
    risk_1r = round(cur_balance * (engine.risk_pct / 100.0), 2)
    target_2r = round(risk_1r * 2.0, 2)

    diag, market = _diagnose_sweep_and_market(engine, req_sym, now_dt, is_today)

    prev_day = (target_date - timedelta(days=1)).isoformat()
    next_day = (target_date + timedelta(days=1)).isoformat() if target_date < today_date else None

    return {
        "day": target_day,
        "today": today_str,
        "is_today": is_today,
        "prev_day": prev_day,
        "next_day": next_day,
        "can_go_next": next_day is not None,
        "day_boundary": eff_boundary,
        "symbol": req_sym,
        "signal_diagnosis": diag,
        "market_character": market,
        "expectancy_profile": {
            "balance_usd": cur_balance,
            "risk_pct": engine.risk_pct,
            "risk_1r_usd": risk_1r,
            "target_2r_usd": target_2r,
            "baseline_run35": RUN35_BASELINE,
            "live_30d_all": _summarize_live(recent_30d),
            "live_30d_symbol": _summarize_live(recent_sym),
            "open_positions_symbol": live_pos_sym,
        },
        "day_autopsy": {
            "overall": {
                "realized_net": overall_net,
                "realized_profit": overall_profit,
                "realized_loss": overall_loss,
                "unrealized_pnl": round(unrealized_total, 2),
                "trades_closed": len(closed_trades),
                "trades_opened": len(opened_trades),
                "win_count": overall_wins,
                "loss_count": overall_losses,
                "signals_total": len(day_signals),
                "breaker_triggered": bool(archived and archived.get("breaker_triggered")),
            },
            "symbol_summary": {
                "symbol": req_sym,
                "realized_net": sym_net,
                "unrealized_pnl": round(sym_unrealized, 2),
                "trades_closed": len(sym_closed),
                "trades_opened": len(sym_opened),
                "win_count": sym_wins,
                "loss_count": sym_losses,
                "signals_total": len(sym_signals),
                "signals_by_status": sig_status,
                "signal_expire_reasons": sig_reasons,
            },
            "trades": all_day_trades,
        },
    }
