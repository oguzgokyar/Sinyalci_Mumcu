"""Sinyaller sayfası veri ve grafik servisi (mevcut motorlardan izole, sıfır ek döngü).

Sol sidebar listesi (/feed), tekil sinyal grafik detayı (/signal/{id}),
açık/kapalı işlem grafik detayı (/trade/{id}) ve canlı parite yapısı (/live/{symbol})
tek yerden ve RAM/parquet LRU önbelleğiyle sunulur.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import polars as pl

from src.backtest.paths import market_dir
from src.common.types import OHLCVBar, TimeFrame
from src.execution.signal_lifecycle import REASON_LABELS_TR
from src.ingestion.live_feed import SYMBOL_ALIAS_MAP, fetch_biquote_bars
from src.smc import sweep_anatomy as sa
from src.smc import sweep_reversal as sr


_BIQUOTE_DF_CACHE: Dict[Tuple[str, str, str, float], pl.DataFrame] = {}
_BIQUOTE_CACHE_MAX = 16

_TF_ENUM = {"M15": TimeFrame.M15, "H1": TimeFrame.H1, "H4": TimeFrame.H4}
_TF_SECONDS = {"M15": 900, "H1": 3600, "H4": 14400}


def normalize_symbol(symbol: Optional[str]) -> str:
    s = (symbol or "").strip().upper()
    if s in ("USTEC", "US100", "NDX"):
        return "NAS100"
    return s


def _symbol_match(a: Optional[str], b: Optional[str]) -> bool:
    return normalize_symbol(a) == normalize_symbol(b)


def _parse_dt(val: Optional[str]) -> Optional[datetime]:
    if not val:
        return None
    dt = datetime.fromisoformat(val)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _is_smc_signal(sig: Dict[str, Any]) -> bool:
    reason = str(sig.get("reason") or "")
    return reason.startswith("Sweep+CHoCH") or bool(sig.get("zone_key"))


def _price_decimals(symbol: str) -> int:
    s = normalize_symbol(symbol)
    if "XAU" in s or "NAS" in s or "US30" in s or "SPX" in s:
        return 2
    if "JPY" in s:
        return 3
    return 5


def _load_parquet_series(symbol: str, src_iv: str) -> pl.DataFrame:
    bdir = market_dir() / "biquote"
    if not bdir.exists():
        return pl.DataFrame()
    sym_u = normalize_symbol(symbol)
    candidates = [sym_u]
    alias = SYMBOL_ALIAS_MAP.get(sym_u)
    if alias and alias not in candidates:
        candidates.append(alias)

    files = []
    for c in candidates:
        iv_dir = bdir / c / src_iv
        if iv_dir.exists():
            files = sorted(iv_dir.glob("*.parquet"))
            if files:
                break
    if not files:
        return pl.DataFrame()

    max_mtime = max(f.stat().st_mtime for f in files)
    cache_key = (str(bdir), sym_u, src_iv, max_mtime)
    cached = _BIQUOTE_DF_CACHE.get(cache_key)
    if cached is not None:
        return cached

    df = pl.concat([pl.read_parquet(f) for f in files]).unique(subset="ts", keep="last").sort("ts")
    if len(_BIQUOTE_DF_CACHE) >= _BIQUOTE_CACHE_MAX:
        _BIQUOTE_DF_CACHE.pop(next(iter(_BIQUOTE_DF_CACHE)))
    _BIQUOTE_DF_CACHE[cache_key] = df
    return df


def _df_to_bars(df: pl.DataFrame, symbol: str, tf: TimeFrame) -> List[OHLCVBar]:
    if df.is_empty():
        return []
    out: List[OHLCVBar] = []
    for r in df.iter_rows(named=True):
        ts = r["ts"]
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        else:
            ts = ts.astimezone(timezone.utc)
        out.append(
            OHLCVBar(
                symbol=symbol,
                timeframe=tf,
                timestamp=ts,
                open=float(r["open"]),
                high=float(r["high"]),
                low=float(r["low"]),
                close=float(r["close"]),
                volume=float(r.get("volume") or 100.0),
                is_open=False,
            )
        )
    return out


def load_biquote_window_bars(
    symbol: str,
    tf_str: str,
    start_dt: datetime,
    end_dt: datetime,
    *,
    now_dt: Optional[datetime] = None,
    live_bars: Optional[List[OHLCVBar]] = None,
) -> Tuple[List[OHLCVBar], str]:
    """Biquote arşivinden (ve çok tazeyse Biquote canlısından) belirtilen penceredeki mumları döner.

    Dukascopy/Yahoo verisi ASLA karıştırılmaz. Arşiv pencereyi kapsamıyorsa dürüstçe boş döner.
    """
    tf = _TF_ENUM.get(tf_str.upper(), TimeFrame.H1)
    src_iv = "5m" if tf == TimeFrame.M15 else "1h"
    df = _load_parquet_series(symbol, src_iv)
    if df.is_empty() and tf != TimeFrame.M15:
        df = _load_parquet_series(symbol, "5m")
        src_iv = "5m"

    bars_map: Dict[datetime, OHLCVBar] = {}
    if not df.is_empty():
        target_iv = "15m" if tf == TimeFrame.M15 else ("4h" if tf == TimeFrame.H4 else "1h")
        if src_iv != target_iv:
            df = (
                df.sort("ts")
                .group_by(pl.col("ts").dt.truncate(target_iv).alias("ts"), maintain_order=True)
                .agg([
                    pl.col("open").first().alias("open"),
                    pl.col("high").max().alias("high"),
                    pl.col("low").min().alias("low"),
                    pl.col("close").last().alias("close"),
                    pl.col("volume").sum().alias("volume"),
                ])
                .sort("ts")
            )
        sub = df.filter((pl.col("ts") >= start_dt) & (pl.col("ts") <= end_dt))
        for b in _df_to_bars(sub, normalize_symbol(symbol), tf):
            bars_map[b.timestamp] = b

    ref_now = now_dt or datetime.now(timezone.utc)
    if end_dt >= ref_now - timedelta(days=7):
        extra = live_bars
        if extra is None and not bars_map:
            extra = fetch_biquote_bars(normalize_symbol(symbol), tf, limit=200)
        elif extra is None and bars_map:
            newest = max(bars_map.keys())
            if end_dt - newest > timedelta(seconds=_TF_SECONDS.get(tf.value, 3600)):
                extra = fetch_biquote_bars(normalize_symbol(symbol), tf, limit=200)
        for b in extra or []:
            ts = b.timestamp if b.timestamp.tzinfo else b.timestamp.replace(tzinfo=timezone.utc)
            ts = ts.astimezone(timezone.utc)
            if start_dt <= ts <= end_dt:
                bars_map[ts] = b

    if not bars_map:
        return [], "no_biquote_archive"

    ordered = [bars_map[k] for k in sorted(bars_map.keys())]
    return ordered, "biquote"


def _candles_payload(bars: List[OHLCVBar]) -> List[Dict[str, Any]]:
    return [
        {
            "time": int(b.timestamp.timestamp()),
            "open": b.open,
            "high": b.high,
            "low": b.low,
            "close": b.close,
            "volume": b.volume,
        }
        for b in bars
    ]


def _trade_r(trade: Optional[Dict[str, Any]]) -> Optional[float]:
    if not trade or trade.get("pnl") is None:
        return None
    from src.execution.autopilot_engine import calculate_trade_metrics
    try:
        _, _, risk_usd, _, _, _ = calculate_trade_metrics(
            trade["symbol"],
            trade["direction"],
            float(trade["entry_price"]),
            float(trade["stop_loss"]),
            float(trade["stop_loss"]),
            float(trade["take_profit"]),
            float(trade["lot_size"]),
        )
        if risk_usd > 0:
            return round(float(trade["pnl"]) / risk_usd, 2)
    except Exception:
        return None
    return None


def _all_trades_by_uid(db: Any) -> Dict[str, Dict[str, Any]]:
    by_uid: Dict[str, Dict[str, Any]] = {}
    for t in db.get_closed_trades(limit=500):
        uid = t.get("signal_uid")
        if uid and uid not in by_uid:
            by_uid[uid] = t
    for t in db.get_open_trades():
        uid = t.get("signal_uid")
        if uid:
            by_uid[uid] = t
    return by_uid


def build_signals_feed(
    db: Any,
    autopilot: Any,
    *,
    filter_mode: str = "meaningful",
    symbol: str = "ALL",
    limit: int = 120,
) -> Dict[str, Any]:
    """Sol sidebar için Canlı (Açık Emirler + Aktif Sinyaller + Radar) ve Geçmiş listesi."""
    sym_filter = normalize_symbol(symbol) if symbol and symbol.upper() != "ALL" else "ALL"
    all_sigs = db.get_signals(limit=2000)
    trades_by_uid = _all_trades_by_uid(db)
    sig_by_uid = {s["signal_uid"]: s for s in all_sigs if s.get("signal_uid")}

    live_positions = autopilot.get_live_positions()
    open_orders: List[Dict[str, Any]] = []
    open_uids = set()
    for p in live_positions:
        sym_u = normalize_symbol(p.symbol)
        if sym_filter != "ALL" and sym_u != sym_filter:
            continue
        linked_sig = sig_by_uid.get(p.signal_uid) if p.signal_uid else None
        if p.signal_uid:
            open_uids.add(p.signal_uid)
        r_live = round(float(p.pnl) / float(p.max_risk_usd), 2) if p.max_risk_usd > 0 else 0.0
        open_orders.append({
            "kind": "open_order",
            "trade_id": p.id,
            "signal_id": linked_sig["id"] if linked_sig else None,
            "signal_uid": p.signal_uid,
            "symbol": sym_u,
            "direction": p.direction,
            "status": "OPEN",
            "fsm_state": p.fsm_state,
            "strategy_core": "sweep_reversal" if (linked_sig and _is_smc_signal(linked_sig)) else "legacy",
            "entry_price": p.entry_price,
            "current_price": p.current_price,
            "sl": p.sl,
            "tp1": p.tp1,
            "tp2": p.tp2,
            "lot_size": p.lot_size,
            "pnl": p.pnl,
            "pnl_pct": p.pnl_pct,
            "r_live": r_live,
            "holding_minutes": p.holding_minutes,
            "distance_to_sl_pips": p.distance_to_sl_pips,
            "distance_to_tp_pips": p.distance_to_tp_pips,
            "created_at": p.entry_time,
        })

    active_signals: List[Dict[str, Any]] = []
    history_all: List[Dict[str, Any]] = []
    counts = {
        "open_orders": len(open_orders),
        "active_signals": 0,
        "meaningful_history": 0,
        "smc_total": 0,
        "legacy_executed": 0,
        "all_history": 0,
    }

    price_cache: Dict[str, Optional[float]] = {}
    for s in all_sigs:
        sym_u = normalize_symbol(s["symbol"])
        uid = s.get("signal_uid")
        is_smc = _is_smc_signal(s)
        st = (s.get("status") or "").upper()
        linked_trade = trades_by_uid.get(uid) if uid else None

        if st == "ACTIVE":
            if uid and uid in open_uids:
                continue
            if sym_filter != "ALL" and sym_u != sym_filter:
                continue
            if sym_u not in price_cache:
                p_val = autopilot.get_realtime_price(sym_u, fallback_price=None, allow_cache=False)
                price_cache[sym_u] = p_val if p_val and p_val > 0 else None
            verdict, live_px = autopilot.evaluate_signal_now(s, live_price=price_cache[sym_u])
            active_signals.append({
                "kind": "active_signal",
                "signal_id": s["id"],
                "signal_uid": uid,
                "symbol": sym_u,
                "direction": s["direction"],
                "status": "ACTIVE",
                "score": s["score"],
                "strategy_core": "sweep_reversal" if is_smc else "legacy",
                "entry_price": s["entry_price"],
                "sl": s["stop_loss"],
                "tp1": s["take_profit_1"],
                "tp2": s["take_profit_2"],
                "created_at": s["created_at"],
                "expires_at": s.get("expires_at"),
                "valid": verdict.valid,
                "remaining_sec": verdict.remaining_sec,
                "drift_r": verdict.drift_r,
                "live_price": live_px,
                "pending_label": REASON_LABELS_TR.get(verdict.reason) if verdict.reason else None,
            })
            continue

        if linked_trade and linked_trade.get("status") == "OPEN":
            continue
        if sym_filter != "ALL" and sym_u != sym_filter:
            continue

        counts["all_history"] += 1
        if is_smc:
            counts["smc_total"] += 1
        elif st == "EXECUTED":
            counts["legacy_executed"] += 1

        is_meaningful = is_smc or (st == "EXECUTED")
        if is_meaningful:
            counts["meaningful_history"] += 1

        if filter_mode == "smc" and not is_smc:
            continue
        if filter_mode == "meaningful" and not is_meaningful:
            continue

        inv_reason = s.get("invalidation_reason")
        history_all.append({
            "kind": "history_signal",
            "signal_id": s["id"],
            "signal_uid": uid,
            "symbol": sym_u,
            "direction": s["direction"],
            "status": st,
            "score": s["score"],
            "strategy_core": "sweep_reversal" if is_smc else "legacy",
            "entry_price": s["entry_price"],
            "sl": s["stop_loss"],
            "tp1": s["take_profit_1"],
            "tp2": s["take_profit_2"],
            "created_at": s["created_at"],
            "closed_at": s.get("closed_at"),
            "invalidation_reason": inv_reason,
            "invalidation_label": REASON_LABELS_TR.get(inv_reason, inv_reason) if inv_reason else None,
            "trade": None
            if not linked_trade
            else {
                "id": linked_trade["id"],
                "status": linked_trade["status"],
                "entry_price": linked_trade["entry_price"],
                "exit_price": linked_trade.get("exit_price"),
                "pnl": linked_trade.get("pnl"),
                "r_multiple": _trade_r(linked_trade),
                "exit_reason": linked_trade.get("exit_reason"),
                "exit_time": linked_trade.get("exit_time"),
                "lot_size": linked_trade.get("lot_size"),
            },
        })

    counts["active_signals"] = len(active_signals)
    counts["live_total"] = counts["open_orders"] + counts["active_signals"]

    cached_radar = getattr(getattr(autopilot, "screener", None), "cached_radar", {}) or {}
    open_syms = {o["symbol"] for o in open_orders}
    radar_pairs: List[Dict[str, Any]] = []
    for raw_sym in autopilot.get_watchlist():
        sym_u = normalize_symbol(raw_sym)
        if sym_filter != "ALL" and sym_u != sym_filter:
            continue
        cand = cached_radar.get(sym_u) or cached_radar.get(SYMBOL_ALIAS_MAP.get(sym_u, sym_u))
        live_px = autopilot.get_realtime_price(sym_u, fallback_price=(cand.price if cand else None), allow_cache=True)
        radar_pairs.append({
            "kind": "live_radar",
            "symbol": sym_u,
            "price": round(float(live_px), _price_decimals(sym_u)) if live_px else None,
            "setup": cand.setup if cand else "NONE",
            "score": cand.score if cand else 0,
            "reason": cand.reason if cand else "Tarama bekleniyor",
            "strategy_core": cand.strategy_core if cand else getattr(autopilot.exp_cfg, "strategy_core", "sweep_reversal"),
            "has_open_position": sym_u in open_syms,
        })

    return {
        "counts": counts,
        "open_orders": open_orders,
        "active_signals": active_signals,
        "history_signals": history_all[: max(1, min(limit, 300))],
        "radar_pairs": radar_pairs,
        "filter_mode": filter_mode,
        "symbol": sym_filter,
    }


def _reconstruct_signal_view(
    db: Any,
    autopilot: Any,
    live_engine: Any,
    sig: Dict[str, Any],
    trade: Optional[Dict[str, Any]],
    tf: str = "H1",
) -> Dict[str, Any]:
    sym_u = normalize_symbol(sig["symbol"])
    tf_u = tf.upper()
    if tf_u not in _TF_ENUM:
        raise ValueError(f"Desteklenmeyen zaman dilimi: {tf}")

    now_dt = autopilot.clock.now().astimezone(timezone.utc)
    created_dt = _parse_dt(sig["created_at"]) or now_dt
    exit_dt = _parse_dt(trade.get("exit_time")) if (trade and trade.get("exit_time")) else None
    is_open_trade = bool(trade and trade.get("status") == "OPEN")
    is_live_item = (sig.get("status") == "ACTIVE") or is_open_trade

    tf_sec = _TF_SECONDS[tf_u]
    start_dt = created_dt - timedelta(seconds=tf_sec * 85)
    if is_live_item:
        end_dt = now_dt + timedelta(hours=1)
    elif exit_dt is not None:
        end_dt = exit_dt + timedelta(seconds=tf_sec * 12)
    else:
        end_dt = min(now_dt + timedelta(hours=1), created_dt + timedelta(hours=48))

    mem_bars = None
    if is_live_item and live_engine is not None and _symbol_match(getattr(live_engine, "primary_symbol", None), sym_u):
        mem_bars = (getattr(live_engine, "cached_bars", {}) or {}).get(_TF_ENUM[tf_u])
    if mem_bars is None and is_live_item and tf_u == "H1":
        sc = getattr(autopilot, "screener", None)
        last_bars = getattr(sc, "last_bars", {}) or {}
        mem_bars = last_bars.get(sym_u) or last_bars.get(SYMBOL_ALIAS_MAP.get(sym_u, sym_u))

    display_bars, source_lbl = load_biquote_window_bars(
        sym_u, tf_u, start_dt, end_dt, now_dt=now_dt, live_bars=mem_bars
    )

    # Yapısal anatomi her zaman H1 kapalı mumları üzerinden çıkarılır
    h1_bars_all = display_bars
    if tf_u != "H1":
        h1_mem = None
        sc = getattr(autopilot, "screener", None)
        if is_live_item and sc is not None:
            last_bars = getattr(sc, "last_bars", {}) or {}
            h1_mem = last_bars.get(sym_u) or last_bars.get(SYMBOL_ALIAS_MAP.get(sym_u, sym_u))
        h1_bars_all, _ = load_biquote_window_bars(
            sym_u, "H1", created_dt - timedelta(hours=110), end_dt, now_dt=now_dt, live_bars=h1_mem
        )

    is_smc = _is_smc_signal(sig)
    entry_ref = float((trade or {}).get("entry_price") or sig["entry_price"])
    sl_ref = float((trade or {}).get("stop_loss") or sig["stop_loss"])
    tp1_ref = float((trade or {}).get("take_profit") or sig["take_profit_1"])
    tp2_ref = float(sig.get("take_profit_2") or (entry_ref + 2 * (tp1_ref - entry_ref)))

    geometry: Optional[Dict[str, Any]] = None
    barrier: Optional[Dict[str, Any]] = None
    atr14 = 0.0

    h1_until_signal = sr.closed_bars(h1_bars_all, created_dt, tf_hours=1) if h1_bars_all else []
    if is_smc and len(h1_until_signal) >= 40:
        exp = getattr(autopilot, "exp_cfg", None)
        r_min = exp.r_min_atr if exp else 1.0
        r_max = max(exp.r_max_atr if exp else 4.5, 4.5)
        params = sr.Params(r_min_atr=r_min, r_max_atr=r_max)
        geometry = sa.extract_sweep_geometry(
            h1_until_signal[-100:],
            params=params,
            entry_mode=exp.entry_mode if exp else "confirm",
            live_price=entry_ref,
            symbol=sym_u,
        )
        if geometry:
            atr14 = float(geometry.get("atr14") or 0.0)
            barrier = geometry.get("barrier")
    elif not is_smc:
        geometry = sa.parse_legacy_reason_zones(str(sig.get("reason") or ""))
        if len(h1_until_signal) >= 15:
            atr_vals = sr.atr(h1_until_signal, 14)
            atr14 = float(atr_vals[-1]) if atr_vals else 0.0
            barrier = sa.nearest_opposing_liquidity(h1_until_signal, sig["direction"], entry_ref, atr14, symbol=sym_u)

    # Sinyal sonrası excursion (MFE/MAE/retest/counterfactual) mümkünse 5m/M15 arşivinden, yoksa H1 ile ölçülür (ek REST çağrısı yapmaz)
    eval_end = exit_dt or min(now_dt, created_dt + timedelta(hours=48))
    bars_after_5m, _ = load_biquote_window_bars(sym_u, "M15", created_dt, eval_end, now_dt=now_dt, live_bars=[])
    bars_after = bars_after_5m or [
        b for b in (h1_bars_all or display_bars)
        if b.timestamp >= created_dt.replace(minute=0, second=0, microsecond=0) and b.timestamp <= eval_end
    ]

    diagnostics = sa.evaluate_signal_diagnostics(
        bars_after,
        direction=sig["direction"],
        entry_price=entry_ref,
        sl=sl_ref,
        tp1=tp1_ref,
        atr14=atr14,
        geometry=geometry,
        barrier=barrier,
        signal_status=sig.get("status") or "ACTIVE",
        trade_status=trade.get("status") if trade else None,
        pnl=trade.get("pnl") if trade else None,
    )

    live_pos_dump = None
    if is_open_trade and trade:
        live_match = next((p for p in autopilot.get_live_positions() if p.id == trade["id"]), None)
        if live_match:
            live_pos_dump = live_match.model_dump()

    sig_out = dict(sig)
    sig_out["symbol"] = sym_u
    sig_out["strategy_core"] = "sweep_reversal" if is_smc else "legacy"
    sig_out["invalidation_label"] = (
        REASON_LABELS_TR.get(sig.get("invalidation_reason"), sig.get("invalidation_reason"))
        if sig.get("invalidation_reason")
        else None
    )
    if sig.get("status") == "ACTIVE":
        verdict, live_px = autopilot.evaluate_signal_now(sig)
        sig_out["valid"] = verdict.valid
        sig_out["remaining_sec"] = verdict.remaining_sec
        sig_out["drift_r"] = verdict.drift_r
        sig_out["live_price"] = live_px
        sig_out["pending_label"] = REASON_LABELS_TR.get(verdict.reason) if verdict.reason else None

    timeline = db.get_signal_timeline(sig["signal_uid"]) if sig.get("signal_uid") else []
    trade_out = None
    if trade:
        trade_out = dict(trade)
        trade_out["r_multiple"] = _trade_r(trade)
        if live_pos_dump:
            trade_out["live"] = live_pos_dump

    notice = None
    if not display_bars:
        notice = "Bu kayıt Biquote arşiv başlangıcından (25.11.2026) öncesine ait olduğu için mum grafiği bulunamadı."

    return {
        "kind": "open_order" if is_open_trade else ("active_signal" if sig.get("status") == "ACTIVE" else "history_signal"),
        "symbol": sym_u,
        "timeframe": tf_u,
        "is_live": is_live_item,
        "has_candles": len(display_bars) > 0,
        "candle_source": source_lbl,
        "candle_notice": notice,
        "candles": _candles_payload(display_bars),
        "signal": sig_out,
        "trade": trade_out,
        "structure": geometry,
        "barrier": barrier,
        "diagnostics": diagnostics,
        "timeline": timeline[-12:],
        "levels": {
            "entry": entry_ref,
            "sl": sl_ref,
            "tp1": tp1_ref,
            "tp2": tp2_ref,
            "decimals": _price_decimals(sym_u),
        },
    }


def build_signal_chart_detail(
    db: Any,
    autopilot: Any,
    live_engine: Any,
    signal_id: int,
    tf: str = "H1",
) -> Optional[Dict[str, Any]]:
    sig = db.get_signal(signal_id)
    if not sig:
        return None
    trades_by_uid = _all_trades_by_uid(db)
    trade = trades_by_uid.get(sig.get("signal_uid")) if sig.get("signal_uid") else None
    return _reconstruct_signal_view(db, autopilot, live_engine, sig, trade, tf=tf)


def build_trade_chart_detail(
    db: Any,
    autopilot: Any,
    live_engine: Any,
    trade_id: int,
    tf: str = "H1",
) -> Optional[Dict[str, Any]]:
    all_trades = db.get_open_trades() + db.get_closed_trades(limit=500)
    trade = next((t for t in all_trades if t["id"] == trade_id), None)
    if not trade:
        return None
    sig = None
    if trade.get("signal_uid"):
        sig = next((s for s in db.get_signals(limit=2000) if s.get("signal_uid") == trade["signal_uid"]), None)
    if sig is not None:
        return _reconstruct_signal_view(db, autopilot, live_engine, sig, trade, tf=tf)
    synth_sig = {
        "id": None,
        "signal_uid": trade.get("signal_uid"),
        "symbol": trade["symbol"],
        "timeframe": "H1",
        "direction": trade["direction"],
        "entry_price": trade["entry_price"],
        "stop_loss": trade["stop_loss"],
        "take_profit_1": trade["take_profit"],
        "take_profit_2": trade["entry_price"] + 2.0 * (trade["take_profit"] - trade["entry_price"]),
        "score": 85,
        "reason": "Açık / Kayıtlı İşlem",
        "status": "EXECUTED",
        "created_at": trade["entry_time"],
        "closed_at": trade.get("exit_time"),
    }
    return _reconstruct_signal_view(db, autopilot, live_engine, synth_sig, trade, tf=tf)


def build_live_symbol_chart_detail(
    db: Any,
    autopilot: Any,
    live_engine: Any,
    symbol: str,
    tf: str = "H1",
) -> Dict[str, Any]:
    sym_u = normalize_symbol(symbol)
    tf_u = tf.upper()
    if tf_u not in _TF_ENUM:
        raise ValueError(f"Desteklenmeyen zaman dilimi: {tf}")
    tf_enum = _TF_ENUM[tf_u]
    now_dt = autopilot.clock.now().astimezone(timezone.utc)

    open_match = next((t for t in db.get_open_trades() if _symbol_match(t["symbol"], sym_u)), None)
    if open_match:
        res = build_trade_chart_detail(db, autopilot, live_engine, open_match["id"], tf=tf_u)
        if res is not None:
            return res

    active_match = next((s for s in db.get_signals(status="ACTIVE", limit=50) if _symbol_match(s["symbol"], sym_u)), None)
    if active_match:
        res = build_signal_chart_detail(db, autopilot, live_engine, active_match["id"], tf=tf_u)
        if res is not None:
            return res

    display_bars: List[OHLCVBar] = []
    if live_engine is not None and _symbol_match(getattr(live_engine, "primary_symbol", None), sym_u):
        display_bars = list((getattr(live_engine, "cached_bars", {}) or {}).get(tf_enum) or [])

    sc = getattr(autopilot, "screener", None)
    h1_bars: List[OHLCVBar] = []
    if sc is not None:
        last_bars = getattr(sc, "last_bars", {}) or {}
        h1_bars = list(last_bars.get(sym_u) or last_bars.get(SYMBOL_ALIAS_MAP.get(sym_u, sym_u)) or [])
    if tf_u == "H1" and not display_bars and h1_bars:
        display_bars = list(h1_bars)

    if not display_bars:
        start_dt = now_dt - timedelta(seconds=_TF_SECONDS[tf_u] * 120)
        display_bars, _ = load_biquote_window_bars(sym_u, tf_u, start_dt, now_dt + timedelta(hours=1), now_dt=now_dt)
    if not h1_bars:
        if tf_u == "H1":
            h1_bars = list(display_bars)
        else:
            h1_bars, _ = load_biquote_window_bars(
                sym_u, "H1", now_dt - timedelta(hours=120), now_dt + timedelta(hours=1), now_dt=now_dt
            )

    live_px = autopilot.get_realtime_price(sym_u, fallback_price=(display_bars[-1].close if display_bars else None), allow_cache=True)
    closed_h1 = sr.closed_bars(h1_bars, now_dt, tf_hours=1) if h1_bars else []
    exp = getattr(autopilot, "exp_cfg", None)
    params = sr.Params(
        r_min_atr=exp.r_min_atr if exp else 1.0,
        r_max_atr=exp.r_max_atr if exp else 4.5,
    )
    radar = sa.inspect_live_radar_structure(
        closed_h1[-100:],
        live_price=float(live_px or 0.0),
        params=params,
        entry_mode=exp.entry_mode if exp else "confirm",
        symbol=sym_u,
    )

    return {
        "kind": "live_radar",
        "symbol": sym_u,
        "timeframe": tf_u,
        "is_live": True,
        "has_candles": len(display_bars) > 0,
        "candle_source": "memory_or_biquote",
        "candle_notice": None if display_bars else "Bu parite için mum verisi bekleniyor.",
        "candles": _candles_payload(display_bars),
        "live_price": round(float(live_px), _price_decimals(sym_u)) if live_px else None,
        "signal": None,
        "trade": None,
        "structure": radar.get("geometry"),
        "radar": radar,
        "barrier": (radar.get("geometry") or {}).get("barrier"),
        "diagnostics": None,
        "timeline": [],
        "levels": {"decimals": _price_decimals(sym_u)},
    }
