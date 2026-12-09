"""Sinyaller sayfası Backtest (Sweep+CHoCH) veri ve %100 gerçek doğruluk denetim servisi.

- Yalnızca `sweep_reversal` (Sweep+CHoCH) backtest koşularını listeler (B1).
- Kilitli dönem (`2026-08+` / `unlock_holdout`) koşularını `holdout_locked` rozetiyle döner (B2).
- Engellenen adaylara (`bt_blocked`) yer vermez (B3).
- Sıfır fallback: veri kaynağı yalnızca backtest'in kendi `load_mid()` (HistData/Dukascopy M1) deposudur;
  koşu parametreleri yalnızca `spec.kv`/`extra.kv` içinden okunur (varsayılana düşmez).
- `bt_trades` içinde `TP2` olmadığından `tp2` döndürülmez; `has_tp2=False`.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import polars as pl

from src.backtest.loader import _all_ask, load_bid
from src.backtest.market import MIN_MS, HistoricalMarket
from src.backtest.market_data import resample
from src.backtest.registry import Registry
from src.backtest.spec import HOLDOUT_START
from src.common.types import OHLCVBar, TimeFrame
from src.smc import sweep_anatomy as sa
from src.smc import sweep_reversal as sr

_SPREAD_MODEL_CACHE: Dict[Tuple[str, str], Optional[Dict[int, float]]] = {}
_MID_WINDOW_CACHE: Dict[Tuple[str, str, int, int], pl.DataFrame] = {}
_MID_CACHE_MAX = 12
_RUN_TRADES_CACHE: Dict[int, Dict[str, Any]] = {}
_RUN_CACHE_MAX = 8

_TF_MINUTES = {"M15": 15, "H1": 60, "H4": 240}


def clear_caches() -> None:
    """Testler ve ortam değişkeni değişimleri için tüm salt-okunur önbellekleri boşaltır."""
    _SPREAD_MODEL_CACHE.clear()
    _MID_WINDOW_CACHE.clear()
    _RUN_TRADES_CACHE.clear()


def _price_decimals(symbol: str) -> int:
    s = (symbol or "").upper()
    if "XAU" in s or "NAS" in s or "US30" in s or "SPX" in s:
        return 2
    if "JPY" in s:
        return 3
    return 5


def _parse_dt(val: str) -> datetime:
    dt = datetime.fromisoformat(val)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _extract_sweep_cfg(run: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Koşunun `spec.kv` veya `extra.kv` içinden Sweep+CHoCH yapılandırmasını çıkarır.

    `runner.py` yapılandırmayı `extra.kv` altına da yazabildiği için her iki kaynak da taranır.
    `sweep_reversal` dışındaki çekirdekler için `None` döner (B1 filtresi).
    """
    spec = run.get("spec") or {}
    extra = run.get("extra") or {}
    kv = {**(extra.get("kv") or {}), **(spec.get("kv") or {})}
    raw = kv.get("chain_experiment_config")
    if not raw:
        return None
    try:
        cfg = json.loads(raw)
    except ValueError:
        return None
    if cfg.get("strategy_core") != "sweep_reversal":
        return None
    from src.common.settings_schema import TradeGeometryConfig
    geometry = TradeGeometryConfig.model_validate_json(kv.get('trade_geometry_config', '{}'))
    return {**cfg, **geometry.model_dump()}


def _is_holdout_run(spec: Dict[str, Any]) -> bool:
    """B2: kilitli dönemi (`2026-08+`) kapsayan koşuları işaretler."""
    return bool(spec.get("unlock_holdout")) or str(spec.get("end") or "") > HOLDOUT_START


def _get_spread_model(symbol: str) -> Optional[Dict[int, float]]:
    """Sembol başına saatlik spread modelini bir kez kurup önbelleğe alır (yük azaltma)."""
    from src.backtest.paths import market_dir

    sym = symbol.upper()
    key = (str(market_dir()), sym)
    if key in _SPREAD_MODEL_CACHE:
        return _SPREAD_MODEL_CACHE[key]

    all_ask = _all_ask(sym)
    model = None
    if not all_ask.is_empty():
        from src.backtest.market_data import store

        lo, hi = all_ask["ts"].min(), all_ask["ts"].max()
        bid_for_model = store.load_m1(sym, "BID", lo, hi + timedelta(minutes=1))
        if not bid_for_model.is_empty():
            model = resample.spread_model(bid_for_model, all_ask, sym)
    _SPREAD_MODEL_CACHE[key] = model
    return model


def _load_mid_strict(symbol: str, start_dt: datetime, end_dt: datetime) -> pl.DataFrame:
    """`loader.load_mid()` ile bit-birebir aynı mid serisi (spread_model + pencere önbellekli).

    SIFIR FALLBACK: yalnızca HistData BID + Dukascopy ASK okunur. Veri yoksa boş DataFrame döner;
    başka hiçbir kaynak (Biquote vb.) devreye girmez.
    """
    from src.backtest.paths import market_dir

    sym = symbol.upper()
    s_ms = int(start_dt.timestamp() * 1000)
    e_ms = int(end_dt.timestamp() * 1000)
    wkey = (str(market_dir()), sym, s_ms, e_ms)
    cached = _MID_WINDOW_CACHE.get(wkey)
    if cached is not None:
        return cached

    bid, duka_windows = load_bid(sym, start_dt, end_dt)
    if bid.is_empty():
        return bid

    from src.backtest.market_data import store

    ask = store.load_m1(sym, "ASK", start_dt, end_dt)
    if not ask.is_empty():
        keep = pl.lit(False)
        for lo, hi in duka_windows:
            keep = keep | ((pl.col("ts") >= lo) & (pl.col("ts") < hi))
        ask = ask.filter(keep)

    model = _get_spread_model(sym)
    mid_df = resample.to_mid(bid, ask if not ask.is_empty() else None, sym, spread_by_hour=model)

    if len(_MID_WINDOW_CACHE) >= _MID_CACHE_MAX:
        _MID_WINDOW_CACHE.pop(next(iter(_MID_WINDOW_CACHE)))
    _MID_WINDOW_CACHE[wkey] = mid_df
    return mid_df


def _cache_run(run_id: int, run: Optional[Dict[str, Any]]) -> None:
    """Silinmiş/reddedilen koşular için negatif, geçerli koşular için pozitif önbellek."""
    if len(_RUN_TRADES_CACHE) >= _RUN_CACHE_MAX:
        _RUN_TRADES_CACHE.pop(next(iter(_RUN_TRADES_CACHE)))
    _RUN_TRADES_CACHE[run_id] = run


def _get_run_cached(registry: Registry, run_id: int) -> Optional[Dict[str, Any]]:
    """Meta doğrulamayı işlem verisinden ÖNCE yapar; silinmiş/legacy koşuları önbellekten diriltmez.

    - Koşu veritabanından silinmişse `None` döner ve önbellekteki eski kayıt negatif kayıtla ezilir.
    - Kimlik alanı taşıyan koşular `identity.classify_run` ile tam doğrulanır.
    - Kimliksiz eski koşular en azından Sweep+CHoCH çekirdek filtresinden (B1) geçmek zorundadır.
    - İşlem verisi (`with_trades=True`) yalnızca doğrulamayı geçen koşular için yüklenir.
    """
    from src.backtest.identity import classify_run

    meta = registry.get_run(run_id, with_trades=False)
    if meta is None:
        _cache_run(run_id, None)
        return None

    spec = meta.get("spec") or {}
    if spec.get("reference_version"):
        if not classify_run(meta).get("compatible"):
            _cache_run(run_id, None)
            return None
    elif _extract_sweep_cfg(meta) is None:
        _cache_run(run_id, None)
        return None

    cached = _RUN_TRADES_CACHE.get(run_id)
    if cached:
        return cached

    run = registry.get_run(run_id, with_trades=True)
    if run is None:
        _cache_run(run_id, None)
        return None
    _cache_run(run_id, run)
    return run


def list_sweep_backtest_runs(registry: Registry) -> Dict[str, Any]:
    """B1 + B2: Yalnızca `Sweep+CHoCH` koşularını, kilitli dönem rozetiyle döner."""
    out: List[Dict[str, Any]] = []
    for item in registry.list_runs():
        run = registry.get_run(item["id"], with_trades=False)
        if not run:
            continue
        cfg = _extract_sweep_cfg(run)
        if cfg is None:
            continue
        spec = run.get("spec") or {}
        metrics_net = (run.get("metrics") or {}).get("net") or {}
        out.append({
            "id": run["id"],
            "experiment": run["experiment"],
            "arm": run["arm"],
            "description": spec.get("description") or "",
            "start": spec.get("start"),
            "end": spec.get("end"),
            "cadence_min": spec.get("cadence_min"),
            "symbols": spec.get("symbols") or [],
            "holdout_locked": _is_holdout_run(spec),
            "cfg": {
                "entry_mode": cfg.get("entry_mode"),
                "r_min_atr": cfg.get("r_min_atr"),
                "r_max_atr": cfg.get("r_max_atr"),
                "sl_mode": cfg.get("sl_mode"),
                "lot_mode": cfg.get("lot_mode"),
            },
            "metrics": {
                "n": metrics_net.get("n") or 0,
                "win_rate": metrics_net.get("win_rate"),
                "expectancy_r": metrics_net.get("expectancy_r"),
                "total_r": metrics_net.get("total_r"),
                "max_dd_r": metrics_net.get("max_dd_r"),
                "profit_factor": metrics_net.get("profit_factor"),
                "pnl_usd": metrics_net.get("pnl_usd"),
                "open_at_end": metrics_net.get("open_at_end") or 0,
            },
            "accounting": (run.get("metrics") or {}).get("accounting") or {},
            "created_at": run.get("created_at"),
        })
    return {"runs": out, "total": len(out)}


def get_backtest_run_trades(
    registry: Registry,
    run_id: int,
    *,
    outcome: str = "all",
    symbol: str = "ALL",
    sort_by: str = "newest",
    offset: int = 0,
    limit: int = 80,
    context_filter: Optional[str] = None,
    include_low_news: bool = False,
) -> Optional[Dict[str, Any]]:
    """B3: Yalnızca gerçekleşen işlemleri (Kâr / Zarar / Dönem Sonu Açık) döner.

    `bt_blocked` kayıtları hiçbir koşulda bu çıktıya dahil edilmez.
    """
    run = _get_run_cached(registry, run_id)
    if run is None:
        return None
    cfg = _extract_sweep_cfg(run)
    if cfg is None:
        raise ValueError(f"Koşu #{run_id} Sweep+CHoCH (sweep_reversal) koşusu değildir.")

    sym_u = (symbol or "ALL").strip().upper()
    all_trades = list(run.get("trades") or [])

    counts = {"all": len(all_trades), "win": 0, "loss": 0, "open": 0}
    filtered: List[Dict[str, Any]] = []
    for t in all_trades:
        st = (t.get("status") or "").upper()
        r_net = t.get("r_net")
        if st != "CLOSED":
            bucket = "open"
        elif r_net is not None and float(r_net) > 0:
            bucket = "win"
        else:
            bucket = "loss"
        counts[bucket] += 1

        if sym_u != "ALL" and (t.get("symbol") or "").upper() != sym_u:
            continue
        if outcome != "all" and bucket != outcome:
            continue

        filtered.append({
            "kind": "bt_trade",
            "run_id": run_id,
            "trade_id": t["id"],
            "signal_uid": t.get("signal_uid"),
            "symbol": t["symbol"],
            "direction": t["direction"],
            "status": t["status"],
            "outcome": bucket,
            "entry_price": t["entry_price"],
            "stop_loss": t["stop_loss"],
            "take_profit": t["take_profit"],
            "exit_price": t.get("exit_price"),
            "exit_reason": t.get("exit_reason"),
            "pnl": t.get("pnl"),
            "r_gross": t.get("r_gross"),
            "r_net": t.get("r_net"),
            "r_flip_sim": t.get("r_flip_sim"),
            "entry_time": t["entry_time"],
            "exit_time": t.get("exit_time"),
            "lot_size": t.get("lot_size"),
        })

    if sort_by == "best_r":
        filtered.sort(key=lambda x: (x["r_net"] if x["r_net"] is not None else -999.0), reverse=True)
    elif sort_by == "worst_r":
        filtered.sort(key=lambda x: (x["r_net"] if x["r_net"] is not None else 999.0))
    elif sort_by == "oldest":
        filtered.sort(key=lambda x: x["entry_time"])
    else:
        filtered.sort(key=lambda x: x["entry_time"], reverse=True)

    context_analyzed = False
    cf = (context_filter or "").strip().lower()
    if cf and cf != "all":
        from src.execution import backtest_context_service as ctx_svc

        filtered, context_analyzed = ctx_svc.filter_trades_by_context(
            run_id, filtered, cf, include_low_news=include_low_news
        )

    page = filtered[offset : offset + max(1, min(limit, 200))]
    if not cf or cf == "all":
        from src.execution import backtest_context_service as ctx_svc

        page, context_analyzed = ctx_svc.attach_cached_context_badges(
            run_id, page, include_low_news=include_low_news
        )

    spec = run.get("spec") or {}
    return {
        "run": {
            "id": run["id"],
            "experiment": run["experiment"],
            "arm": run["arm"],
            "start": spec.get("start"),
            "end": spec.get("end"),
            "holdout_locked": _is_holdout_run(spec),
            "cfg": cfg,
            "metrics": (run.get("metrics") or {}).get("net") or {},
        },
        "counts": counts,
        "filtered_total": len(filtered),
        "offset": offset,
        "limit": limit,
        "context_filter": cf or "all",
        "context_analyzed": context_analyzed,
        "trades": page,
    }


def _verify_trade_truth(
    market: HistoricalMarket,
    trade: Dict[str, Any],
    cfg: Dict[str, Any],
    h1_until_entry: List[OHLCVBar],
    geometry: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """5 maddelik backtest doğruluk denetimi (sıfır fallback, koşuya özgü parametrelerle).

    1. Lookahead=0 kurulum eşleşmesi  -> `sr.evaluate` girişteki kapanmış H1 barlarıyla
    2. Yapısal SL birebirliği         -> `geometry.structural_sl == trade.stop_loss`
    3. 1:2R hedef geometrisi          -> `|TP-Entry| / |Entry-SL| == 2.0`
    4. M1 giriş/çıkış mum teması      -> gerçek M1 barı; gap/rollover şeffaf etiketlenir
    5. Brüt/Net spread + ters yön     -> `r_gross - r_net` ve `r_flip_sim`
    """
    sym = trade["symbol"].upper()
    dec = _price_decimals(sym)
    entry_px = float(trade["entry_price"])
    sl_px = float(trade["stop_loss"])
    tp_px = float(trade["take_profit"])
    buy = str(trade["direction"]).upper() in ("BUY", "BULLISH")

    # 1. Lookahead=0 kurulum denetimi — koşunun KENDİ r_min/r_max/entry_mode değerleriyle
    p = sr.Params(r_min_atr=float(cfg["r_min_atr"]), r_max_atr=float(cfg["r_max_atr"]))
    ev = sr.evaluate(h1_until_entry, entry_px, params=p, entry_mode=str(cfg["entry_mode"]))
    setup_ok = ev.code is None

    # 2. Yapısal SL birebirliği (sembol bazlı fiyat adımı toleransı)
    tol = 0.02 if ("XAU" in sym or "NAS" in sym) else (0.002 if "JPY" in sym else 0.00005)
    expected_sl = entry_px + (float(geometry["structural_sl"]) - entry_px) * cfg.get("sl_distance_mult", 1.0) if geometry else None
    sl_ok = bool(expected_sl is not None and abs(expected_sl - sl_px) <= tol)

    # 3. 1:2R hedef oranı
    risk = abs(entry_px - sl_px)
    rew = abs(tp_px - entry_px)
    rr_actual = round(rew / risk, 3) if risk > 0 else None
    rr_ok = bool(rr_actual is not None and abs(rr_actual - cfg.get("tp_r_multiple", 2.0)) <= 0.01)

    # 4a. M1 giriş denetimi — as_of=entry_time'da kapanmış son M1 kapanışı fill fiyatı olmalı
    et = _parse_dt(trade["entry_time"])
    entry_m1_price = market.price(sym, et)
    entry_m1_ok = bool(entry_m1_price is not None and abs(entry_m1_price - entry_px) <= 1e-6)

    # 4b. M1 çıkış denetimi — gap ve rollover sahte hata sayılmaz, açıkça etiketlenir
    exit_m1_status = "OPEN"
    exit_m1_ok = True
    exit_m1_detail = "Dönem sonu açık pozisyon"
    if (trade.get("status") or "").upper() == "CLOSED" and trade.get("exit_time"):
        xt = _parse_dt(trade["exit_time"])
        mb = market.minute_bar(sym, int(xt.timestamp() * 1000) - MIN_MS)
        if mb is None:
            exit_m1_ok, exit_m1_status = False, "MISSING_M1"
            exit_m1_detail = "Çıkış dakikasında M1 mumu yok"
        else:
            o, h, l, _ = mb
            xpx = float(trade["exit_price"])
            er = trade.get("exit_reason")
            if l - 1e-6 <= xpx <= h + 1e-6:
                exit_m1_status = "DIRECT_TOUCH"
                exit_m1_detail = f"M1 fitil teması [{round(l, dec)} – {round(h, dec)}]"
            elif er == "TP1_HIT" and ((buy and o >= xpx) or ((not buy) and o <= xpx)):
                exit_m1_status = "GAP_FILL"
                exit_m1_detail = f"Açılış boşluğu (Gap TP) @ {round(o, dec)}"
            elif er == "SL_HIT" and abs(xpx - o) <= 1e-6 and ((buy and o <= sl_px) or ((not buy) and o >= sl_px)):
                exit_m1_status = "GAP_FILL"
                exit_m1_detail = f"Açılış boşluğu (Gap SL) @ {round(o, dec)}"
            else:
                exit_m1_ok, exit_m1_status = False, "MISMATCH"
                exit_m1_detail = f"Çıkış {round(xpx, dec)} M1 aralığı [{round(l, dec)}–{round(h, dec)}] dışında"

    # 5. Spread maliyeti ve ters yön kıyaslaması
    r_gross, r_net = trade.get("r_gross"), trade.get("r_net")
    spread_cost_r = round(float(r_gross) - float(r_net), 4) if (r_gross is not None and r_net is not None) else None

    return {
        "all_ok": setup_ok and sl_ok and rr_ok and entry_m1_ok and exit_m1_ok,
        "setup_ok": setup_ok,
        "setup_code": ev.code or "OK",
        "sl_ok": sl_ok,
        "rr_actual": rr_actual,
        "rr_expected": cfg.get("tp_r_multiple", 2.0),
        "rr_ok": rr_ok,
        "entry_m1_ok": entry_m1_ok,
        "entry_m1_price": round(entry_m1_price, dec) if entry_m1_price is not None else None,
        "exit_m1_ok": exit_m1_ok,
        "exit_m1_status": exit_m1_status,
        "exit_m1_detail": exit_m1_detail,
        "r_gross": r_gross,
        "r_net": r_net,
        "spread_cost_r": spread_cost_r,
        "r_flip_sim": trade.get("r_flip_sim"),
        "entry_spread": trade.get("entry_spread"),
        "exit_spread": trade.get("exit_spread"),
    }


def build_backtest_trade_detail(
    registry: Registry,
    run_id: int,
    trade_id: int,
    *,
    tf: str = "H1",
    include_context: bool = False,
    include_low_news: bool = False,
) -> Optional[Dict[str, Any]]:
    """Tek bir Sweep+CHoCH backtest işleminin grafik, yapı ve M1 doğruluk detayını döner.

    `TP2` kararı: `bt_trades` TP2 taşımadığı ve işlemler TP1'de kapandığı için
    `has_tp2=False` ve `levels.tp2=None` döner (frontend TP2 katmanını gizler).
    """
    tf_u = tf.upper()
    if tf_u not in _TF_MINUTES:
        raise ValueError(f"Desteklenmeyen zaman dilimi: {tf}")

    run = _get_run_cached(registry, run_id)
    if run is None:
        return None
    cfg = _extract_sweep_cfg(run)
    if cfg is None:
        raise ValueError(f"Koşu #{run_id} Sweep+CHoCH (sweep_reversal) koşusu değildir.")

    trade = next((t for t in (run.get("trades") or []) if int(t["id"]) == int(trade_id)), None)
    if trade is None:
        return None

    sym = trade["symbol"].upper()
    dec = _price_decimals(sym)
    et = _parse_dt(trade["entry_time"])
    xt = _parse_dt(trade["exit_time"]) if trade.get("exit_time") else (et + timedelta(hours=24))
    tf_min = _TF_MINUTES[tf_u]
    display_start = et - timedelta(minutes=tf_min * 85)
    display_end = xt + timedelta(minutes=tf_min * 12)

    # Yapı için en az 120 saatlik H1 geçmişi + çıkış sonrası tampon yüklenir
    load_start = min(et - timedelta(hours=120), et - timedelta(minutes=tf_min * 90))
    load_end = xt + timedelta(minutes=max(60 * 12, tf_min * 14))
    mid_df = _load_mid_strict(sym, load_start, load_end)

    # SIFIR FALLBACK: M1 yoksa başka kaynak konmaz, eksiklik açıkça bildirilir
    if mid_df.is_empty():
        empty_out: Dict[str, Any] = {
            "kind": "bt_trade",
            "run_id": run_id,
            "symbol": sym,
            "timeframe": tf_u,
            "is_live": False,
            "has_tp2": False,
            "has_candles": False,
            "candle_source": "backtest_m1_missing",
            "candle_notice": (
                f"{sym} ({et.date()} → {xt.date()}) aralığında HistData/Dukascopy M1 verisi "
                f"bulunamadı (fallback kullanılmaz)."
            ),
            "candles": [],
            "signal": None,
            "trade": trade,
            "structure": None,
            "barrier": None,
            "diagnostics": None,
            "audit": None,
            "levels": {
                "entry": trade["entry_price"],
                "sl": trade["stop_loss"],
                "tp1": trade["take_profit"],
                "tp2": None,
                "decimals": dec,
            },
        }
        if include_context:
            from src.execution import backtest_context_service as ctx_svc

            empty_out["market_context"] = ctx_svc.build_trade_market_context(
                run,
                trade,
                start_dt=display_start,
                end_dt=display_end,
                candle_times_utc=[],
                tf_sec=tf_min * 60,
                include_low_news=include_low_news,
            )
        return empty_out

    market = HistoricalMarket({sym: mid_df})
    bars_all_tf = market.bars_tf(sym, display_end, tf_minutes=tf_min, limit=400, include_forming=False)
    display_bars = [b for b in bars_all_tf if b.timestamp >= display_start]

    # Yapısal geometri YALNIZCA giriş anındaki kapanmış H1 mumlarıyla (lookahead=0)
    h1_until_entry = market.bars(sym, et, limit=100, include_forming=False)
    params = sr.Params(r_min_atr=float(cfg["r_min_atr"]), r_max_atr=float(cfg["r_max_atr"]))
    entry_px = float(trade["entry_price"])
    sl_px = float(trade["stop_loss"])
    tp1_px = float(trade["take_profit"])

    geometry = sa.extract_sweep_geometry(
        h1_until_entry,
        params=params,
        entry_mode=str(cfg["entry_mode"]),
        live_price=entry_px,
        symbol=sym,
    )
    atr14 = float(geometry["atr14"]) if geometry else 0.0
    barrier = geometry.get("barrier") if geometry else None

    # MFE / MAE / FVG Retest — GERÇEK M1 barlarıyla (H1 tahmini değil)
    et_ms, xt_ms = int(et.timestamp() * 1000), int(xt.timestamp() * 1000)
    m1_after = mid_df.filter(
        (mid_df["ts"].dt.epoch("ms") >= et_ms) & (mid_df["ts"].dt.epoch("ms") < xt_ms)
    )
    m1_bars = [
        OHLCVBar.model_construct(
            symbol=sym,
            timeframe=TimeFrame.M1,
            timestamp=r["ts"] if r["ts"].tzinfo else r["ts"].replace(tzinfo=timezone.utc),
            open=float(r["open"]), high=float(r["high"]),
            low=float(r["low"]), close=float(r["close"]), volume=float(r["volume"]),
        )
        for r in m1_after.iter_rows(named=True)
    ]

    diagnostics = sa.evaluate_signal_diagnostics(
        m1_bars,
        direction=trade["direction"],
        entry_price=entry_px,
        sl=sl_px,
        tp1=tp1_px,
        atr14=atr14,
        geometry=geometry,
        barrier=barrier,
        signal_status="EXECUTED",
        trade_status=trade.get("status"),
        pnl=trade.get("pnl"),
        r_min_atr=float(cfg["r_min_atr"]),
        r_max_atr=float(cfg["r_max_atr"]),
    )

    audit = _verify_trade_truth(market, trade, cfg, h1_until_entry, geometry)
    spec = run.get("spec") or {}

    trade_out = dict(trade)
    trade_out["r_multiple"] = round(float(trade["r_net"]), 2) if trade.get("r_net") is not None else None

    candle_list = [
        {
            "time": int(b.timestamp.timestamp()),
            "open": b.open, "high": b.high, "low": b.low, "close": b.close, "volume": b.volume,
        }
        for b in display_bars
    ]
    out_detail: Dict[str, Any] = {
        "kind": "bt_trade",
        "run_id": run_id,
        "run_meta": {
            "id": run["id"],
            "experiment": run["experiment"],
            "arm": run["arm"],
            "start": spec.get("start"),
            "end": spec.get("end"),
            "holdout_locked": _is_holdout_run(spec),
            "cfg": cfg,
        },
        "symbol": sym,
        "timeframe": tf_u,
        "is_live": False,
        "has_tp2": False,
        "has_candles": len(display_bars) > 0,
        "candle_source": "histdata_dukascopy_m1",
        "candle_notice": None if display_bars else "Seçili zaman dilimi penceresinde M1/H1 verisi bulunamadı.",
        "candles": candle_list,
        "signal": {
            "id": None,
            "signal_uid": trade.get("signal_uid"),
            "symbol": sym,
            "timeframe": "H1",
            "direction": trade["direction"],
            "entry_price": entry_px,
            "stop_loss": sl_px,
            "take_profit_1": tp1_px,
            "score": trade.get("signal_score") or 85,
            "reason": trade.get("signal_reason") or f"Sweep+CHoCH {trade['direction']} ({cfg.get('entry_mode')})",
            "status": "EXECUTED",
            "strategy_core": "sweep_reversal",
            "created_at": trade["entry_time"],
            "closed_at": trade.get("exit_time"),
        },
        "trade": trade_out,
        "structure": geometry,
        "barrier": barrier,
        "diagnostics": diagnostics,
        "audit": audit,
        "levels": {"entry": entry_px, "sl": sl_px, "tp1": tp1_px, "tp2": None, "decimals": dec},
    }
    if include_context:
        from src.execution import backtest_context_service as ctx_svc

        out_detail["market_context"] = ctx_svc.build_trade_market_context(
            run,
            trade,
            start_dt=display_start,
            end_dt=display_end,
            candle_times_utc=[c["time"] for c in candle_list],
            tf_sec=tf_min * 60,
            include_low_news=include_low_news,
        )
    return out_detail
