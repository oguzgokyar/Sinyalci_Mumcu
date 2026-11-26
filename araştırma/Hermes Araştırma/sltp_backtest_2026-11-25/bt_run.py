"""Sinyalci skor v1 sinyalleri üzerinde SL/TP/giriş yöntemleri ve filtre karşılaştırması (spike).

- Veri: Yahoo 15m 60 gün -> H1 (kapanmış mumlar). XAU için GC=F (vadeli) vekil.
- Sinyal: projenin kendi ScreenerEngine.analyze_symbol'u (v1) son 50 kapanmış H1 mumuyla.
- Yol: 15m mumlarla; aynı mumda SL ve TP -> SL kabul (muhafazakâr). Maliyet: spread (R'den düşülür).
"""
import pickle, sys, math
from datetime import timedelta
from collections import defaultdict

sys.path.insert(0, "/opt/data/Sinyalci_Mumcu")
import src.execution.screener_engine as se
from src.common.types import OHLCVBar, TimeFrame, Direction
from src.ingestion.live_feed import bars_to_polars
from src.smc.fvg_engine import detect_fvgs, calculate_atr, calculate_displacement
from src.smc.structure_engine import detect_swings, detect_structure_and_obs

D = pickle.load(open("/opt/data/cache/scratch/sin/bt_data.pkl", "rb"))
SPREAD = {"EURUSD": 0.00010, "GBPUSD": 0.00015, "USDJPY": 0.015, "XAUUSD": 0.30}
FIXED = {"EURUSD": 0.0020, "GBPUSD": 0.0020, "USDJPY": 0.35, "XAUUSD": 6.0}
MAX_HOLD = timedelta(hours=72)
LIMIT_TTL = timedelta(hours=12)


def mkbars(sym, rows):
    return [OHLCVBar(symbol=sym, timeframe=TimeFrame.H1, timestamp=r["t"], open=r["o"], high=r["h"],
                     low=r["l"], close=r["c"], volume=100.0) for r in rows]


def build_signals(sym):
    h1 = D[sym]["h1"][:-1]  # son (eksik) mumu at
    eng = se.ScreenerEngine(watchlist=[sym])
    sigs = []
    for i in range(200, len(h1)):
        win = h1[i - 49:i + 1]
        bars = mkbars(sym, win)
        se.fetch_biquote_bars = lambda *a, **k: bars
        cand = eng.analyze_symbol(sym)
        df = bars_to_polars(bars)
        swings = detect_swings(df, symbol=sym, timeframe=TimeFrame.H1, window=1)
        _, obs = detect_structure_and_obs(df, swings, symbol=sym, timeframe=TimeFrame.H1)
        fvgs = [f for f in detect_fvgs(df, symbol=sym, timeframe=TimeFrame.H1) if not f.mitigated]
        atr = calculate_atr(df, period=14).to_list()[-1] or (win[-1]["h"] - win[-1]["l"])
        disp = calculate_displacement(df)
        last3 = disp.tail(3)
        disp_dirs = []
        for r in last3.iter_rows(named=True):
            if r.get("is_displacement"):
                disp_dirs.append("BUY" if r["close"] > r["open"] else "SELL")
        c = win[-1]["c"]
        # v1 bileşenleri (screener ile birebir)
        tech = eng.calculate_technicals([b["c"] for b in win])
        bull = c >= tech["sma50"]
        direction = "BUY" if bull else "SELL"
        ob = obs[-1] if obs else None
        ob_dir_ok = ob is not None and ((ob.direction == Direction.BULLISH) == bull)
        ob_tap = ob_dir_ok and ((win[-1]["l"] <= ob.top and c >= ob.bottom) if bull else (win[-1]["h"] >= ob.bottom and c <= ob.top))
        fvg_ok = bool(fvgs) and ((fvgs[-1].direction == Direction.BULLISH) == bull)
        rsi = tech["rsi"]
        rsi_band = (35 <= rsi <= 60) if bull else (40 <= rsi <= 65)
        rsi_exh = (rsi > 70) if bull else (rsi < 30)
        ema_pct = abs(c - tech["ema10"]) / tech["ema10"] * 100 <= 0.8
        ema_atr = abs(c - tech["ema10"]) <= 0.5 * atr
        v1 = 20 + (15 if ema_pct else 0) + (15 if rsi_band else 0)
        if rsi_exh:
            v1 = min(v1, 45)
        v1 += (25 if ob_tap else 0) + (15 if fvg_ok else 0) + (10 if disp_dirs else 0)
        v1 = min(v1, 100)
        assert v1 == cand.score, (sym, i, v1, cand.score)
        v2 = 20 + (15 if ema_atr else 0) + (15 if rsi_band else 0) + (25 if ob_tap else 0) + (15 if fvg_ok else 0) \
            + (10 if direction in disp_dirs else 0)
        if rsi_exh:
            v2 = min(v2, 60)
        # yardımcı bağlamlar
        sma200 = sum(b["c"] for b in h1[i - 199:i + 1]) / 200
        rng_hi = max(b["h"] for b in win); rng_lo = min(b["l"] for b in win)
        eq = (rng_hi + rng_lo) / 2
        ob_overlap_fvg = False
        if ob is not None and fvgs:
            for f in fvgs:
                if (f.direction == ob.direction) and not (f.top < ob.bottom or f.bottom > ob.top):
                    ob_overlap_fvg = True
        ob_broken = False
        if ob is not None:
            for b in win:
                if b["t"] > ob.created_at:
                    if (bull and b["c"] < ob.bottom) or ((not bull) and b["c"] > ob.top):
                        ob_broken = True
        hi_sw = [s.price for s in swings if s.direction == Direction.BEARISH]
        lo_sw = [s.price for s in swings if s.direction == Direction.BULLISH]
        sigs.append(dict(
            sym=sym, t=win[-1]["t"] + timedelta(hours=1), hour=win[-1]["t"].hour + 1, dir=direction, close=c,
            atr=atr, v1=v1, v2=v2, ob=ob, ob_tap=ob_tap, fvg=fvg_ok,
            htf_ok=(c > sma200) == bull, pd_ok=(c < eq) if bull else (c > eq), ob_fvg=ob_overlap_fvg,
            ob_valid=(ob is not None and not ob_broken), hi_sw=hi_sw, lo_sw=lo_sw,
        ))
    return sigs


def plan(sig, method):
    """(giriş tipi, giriş, sl, tp) veya None (kurulum geçersiz)."""
    d, c, atr, ob = sig["dir"], sig["close"], sig["atr"], sig["ob"]
    s = 1 if d == "BUY" else -1
    if method == "M0_sabit":
        dist = FIXED[sig["sym"]]
        return ("MKT", None, -s * dist, 2.0)
    if method == "M1_atr":
        return ("MKT", None, -s * 1.0 * atr, 2.0)
    if ob is None:
        return None
    distal = ob.bottom if d == "BUY" else ob.top
    proximal = ob.top if d == "BUY" else ob.bottom
    sl = distal - s * 0.25 * atr
    if method == "M2_ob_piyasa":
        return ("MKT_ABS", None, sl, 2.0)
    if method == "M3_ob_proksimal_limit":
        return ("LMT", proximal, sl, 2.0)
    if method == "M4_ob_mt_limit":
        mt = (ob.open_price + ob.close_price) / 2
        return ("LMT", mt, sl, 2.0)
    if method == "M6_bolge_capali":
        return ("ZONE", proximal, sl, 2.0)
    if method == "M5_ob_piyasa_likTP":
        return ("MKT_LIQ", None, sl, None)
    raise ValueError(method)


def simulate(sym, sigs, method, filt):
    m15 = D[sym]["m15"]
    ts = [b["t"] for b in m15]
    import bisect
    trades = []
    busy_until = None
    for sig in sigs:
        if sig["v1" if not filt.get("v2") else "v2"] < filt.get("min", 75):
            continue
        if filt.get("rand"):
            import random
            sig = dict(sig); sig["dir"] = random.Random(hash((sig["sym"], sig["t"]))).choice(["BUY", "SELL"])
        if any(not sig[k] for k in filt.get("req", [])):
            continue
        if filt.get("kz") and not (7 <= sig["hour"] % 24 <= 10 or 12 <= sig["hour"] % 24 <= 16):
            continue
        if busy_until and sig["t"] < busy_until:
            continue
        p = plan(sig, method)
        if p is None:
            continue
        kind, lvl, sl_x, rr = p
        if method == "M6_bolge_capali":
            key = (sig["ob"].created_at, sig["ob"].top, sig["ob"].bottom)
            used = filt.setdefault("_used", set())
            if key in used:
                continue
        k = bisect.bisect_left(ts, sig["t"])
        if k >= len(m15):
            continue
        d = sig["dir"]; s = 1 if d == "BUY" else -1
        # giriş
        if kind == "ZONE":
            o = m15[k]["o"]; tol = 0.25 * sig["atr"]
            inside = (sl_x < o <= lvl + tol) if d == "BUY" else (lvl - tol <= o < sl_x)
            not_reached = (o > lvl + tol) if d == "BUY" else (o < lvl - tol)
            if inside:
                kind = "MKT_ABS"
            elif not_reached:
                kind = "LMT"
            else:
                continue
        if kind.startswith("MKT"):
            entry = m15[k]["o"]
            if kind == "MKT":
                sl = entry + sl_x
            else:
                sl = sl_x
            fill_k = k
        else:
            sl = sl_x
            fill_k = None
            exp = sig["t"] + LIMIT_TTL
            j = k
            while j < len(m15) and m15[j]["t"] < exp:
                b = m15[j]
                if (d == "BUY" and b["l"] <= sl) or (d == "SELL" and b["h"] >= sl):
                    break  # bölge kırıldı, emir iptal
                if (d == "BUY" and b["l"] <= lvl) or (d == "SELL" and b["h"] >= lvl):
                    fill_k = j
                    break
                j += 1
            if fill_k is None:
                busy_until = m15[min(j, len(m15) - 1)]["t"]
                continue
            entry = lvl if not ((d == "BUY" and m15[fill_k]["o"] < lvl) or (d == "SELL" and m15[fill_k]["o"] > lvl)) else m15[fill_k]["o"]
        R = (entry - sl) * s
        lo_r, hi_r = (0.5, 2.0) if method == "M6_bolge_capali" else (0.3, 3.0)
        if R <= 0 or R < lo_r * sig["atr"] or R > hi_r * sig["atr"]:
            continue
        if kind == "MKT_LIQ":
            cands = [x for x in (sig["hi_sw"] if d == "BUY" else sig["lo_sw"]) if (x - entry) * s > 0]
            if not cands:
                continue
            tp = min(cands, key=lambda x: abs(x - entry))
            if (tp - entry) * s < 1.5 * R:
                continue
        else:
            tp = entry + s * rr * R
        # yol
        res = None
        j = fill_k
        # limit dolduğu mumda: yalnızca SL kontrolü (TP aynı mumda olsa da muhafazakâr)
        while j < len(m15):
            b = m15[j]
            if b["t"] - m15[fill_k]["t"] > MAX_HOLD:
                res = ((b["o"] - entry) * s / R, "TIME", b["t"]); break
            hit_sl = (b["l"] <= sl) if d == "BUY" else (b["h"] >= sl)
            hit_tp = (b["h"] >= tp) if d == "BUY" else (b["l"] <= tp)
            if hit_sl:
                res = (-1.0, "SL", b["t"]); break
            if hit_tp and not (j == fill_k and kind == "LMT"):
                res = ((tp - entry) * s / R, "TP", b["t"]); break
            j += 1
        if res is None:
            continue  # veri sonu, açık
        r, why, t_exit = res
        cost = SPREAD[sym] / R
        if method == "M6_bolge_capali":
            filt["_used"].add(key)
        trades.append(dict(sym=sym, t=sig["t"], r=r - cost, why=why, hold=(t_exit - m15[fill_k]["t"]).total_seconds() / 3600,
                           R_atr=R / sig["atr"]))
        busy_until = t_exit
    return trades


def stats(tr):
    if not tr:
        return dict(n=0)
    rs = [t["r"] for t in tr]
    w = [r for r in rs if r > 0]; l = [r for r in rs if r <= 0]
    eq = 0; peak = 0; dd = 0
    for r in rs:
        eq += r; peak = max(peak, eq); dd = min(dd, eq - peak)
    return dict(n=len(rs), win=round(100 * len(w) / len(rs), 1), expR=round(sum(rs) / len(rs), 3),
                sumR=round(sum(rs), 1), pf=round(sum(w) / abs(sum(l)), 2) if l and sum(l) else float("inf"),
                maxDD=round(dd, 1), hold_h=round(sum(t["hold"] for t in tr) / len(tr), 1),
                R_atr=round(sum(t["R_atr"] for t in tr) / len(tr), 2))


if __name__ == "__main__":
    allsig = {s: build_signals(s) for s in D}
    pickle.dump(allsig, open("/opt/data/cache/scratch/sin/bt_sigs.pkl", "wb"))
    for s, v in allsig.items():
        print(s, "H1 bar", len(v), "v1>=75:", sum(x["v1"] >= 75 for x in v), "v2>=75:", sum(x["v2"] >= 75 for x in v))
