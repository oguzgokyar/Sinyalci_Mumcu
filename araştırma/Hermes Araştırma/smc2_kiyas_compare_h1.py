"""Kaba kıyas: bugünkü zincir (score_bars ≥75, sabit SL, 2R) vs SMC v2 taslağı — aynı saatlik simülatör.
Karar: her H1 kapanışında yalnızca kapanmış mumlarla. Giriş/çıkış: M1 yolu. Maliyet: girişteki spread / R.
Sembol başına tek açık işlem. Lab değildir (5 dk kadans, kalkanlar, haber, cooldown yok)."""
import json, random, sys, time
from datetime import datetime, timedelta, timezone

import polars as pl

sys.path.insert(0, "/opt/data/Sinyalci_Mumcu")
from src.backtest.loader import load_mid
from src.common.types import OHLCVBar, TimeFrame
from src.execution.screener_engine import score_bars
from src.execution.decision_chain import fixed_sl_distance
import importlib.util
spec = importlib.util.spec_from_file_location("v2", "/opt/data/cache/scratch/smc2_draft/pkg/src/smc/v2.py")
v2 = importlib.util.module_from_spec(spec); sys.modules["v2"] = v2; spec.loader.exec_module(v2)

UTC = timezone.utc
import os
START = datetime.fromisoformat(os.environ.get("CMP_START", "2023-01-01")).replace(tzinfo=UTC)
END = datetime.fromisoformat(os.environ.get("CMP_END", "2026-08-01")).replace(tzinfo=UTC)
SYMS = sys.argv[1].split(",") if len(sys.argv) > 1 else ["XAUUSD", "EURUSD", "GBPUSD", "USDJPY", "NAS100"]
OUT = os.environ.get("CMP_OUT", "/opt/data/cache/scratch/smc2_draft/compare_out.jsonl")


def bars_from(df, sym, tf):
    return [OHLCVBar.model_construct(symbol=sym, timeframe=tf, timestamp=r[0], open=r[1], high=r[2], low=r[3],
                                     close=r[4], volume=1.0) for r in df.select("ts", "open", "high", "low", "close").iter_rows()]


def agg(m1, every):
    return (m1.sort("ts").group_by_dynamic("ts", every=every, closed="left", label="left")
            .agg(pl.col("open").first(), pl.col("high").max(), pl.col("low").min(), pl.col("close").last()))


def simulate(ts, o, h, l, sp, k0, side, entry, sl, tp):
    """M1 yolu; aynı dakikada SL ve TP → SL (muhafazakâr). Döner (çıkış idx, r_gross, cost_r)."""
    R = abs(entry - sl)
    sign = 1 if side == "BUY" else -1
    cost = sp[k0] / R
    for k in range(k0, min(len(ts), k0 + 60 * 24 * 30)):
        if (side == "BUY" and l[k] <= sl) or (side == "SELL" and h[k] >= sl):
            return k, -1.0, cost
        if (side == "BUY" and h[k] >= tp) or (side == "SELL" and l[k] <= tp):
            return k, (tp - entry) * sign / R, cost
    k = min(len(ts), k0 + 60 * 24 * 30) - 1
    return k, (o[k] - entry) * sign / R, cost


def run(sym):
    t0 = time.time()
    m1 = load_mid(sym, START - timedelta(days=40), END)
    m1 = m1.filter(pl.col("ts") < END)
    ts = m1["ts"].to_list(); o = m1["open"].to_list(); h = m1["high"].to_list(); l = m1["low"].to_list()
    sp = m1["spread"].fill_null(0.0).to_list()
    idx_of = {t: k for k, t in enumerate(ts)}
    H1 = bars_from(agg(m1, "1h"), sym, TimeFrame.H1)
    H4 = bars_from(agg(m1, "4h"), sym, TimeFrame.H4)
    h4_close = [b.timestamp + timedelta(hours=4) for b in H4]
    import bisect
    first_k = lambda t: bisect.bisect_left(ts, t)
    res = {"A": [], "B": []}
    busy = {"A": START, "B": START}
    used = set()
    codes = {}
    j4 = 0
    for i, bar in enumerate(H1):
        T = bar.timestamp + timedelta(hours=1)
        if T < START or i < 170:
            continue
        k0 = first_k(T)
        if k0 >= len(ts) or ts[k0] >= T + timedelta(hours=1):
            continue                      # bu saatte işlem yok (hafta sonu)
        win = H1[i - 169:i + 1]
        # A — bugünkü zincir (score_bars, son 50 kapanmış mum)
        if T >= busy["A"]:
            c = score_bars(sym, H1[i - 49:i + 1], TimeFrame.H1, T)
            if c.setup in ("BUY", "SELL") and c.score >= 75:
                e = o[k0]; d = fixed_sl_distance(sym); s = 1 if c.setup == "BUY" else -1
                k, r, cost = simulate(ts, o, h, l, sp, k0, c.setup, e, e - s * d, e + s * 2 * d)
                res["A"].append({"t": T.isoformat(), "side": c.setup, "r": r, "cost": cost, "ob": "Order Block" in c.reason})
                busy["A"] = ts[k] + timedelta(minutes=1)
        # B — SMC v2
        while j4 < len(H4) and h4_close[j4] <= T:
            j4 += 1
        h4w = H4[max(0, j4 - 120):j4]
        if T >= busy["B"] and len(h4w) >= 30:
            d = v2.bias(h4w)
            if d is None:
                codes["NO_BIAS"] = codes.get("NO_BIAS", 0) + 1; continue
            st = v2.find_setup(win, d)
            if st is None:
                codes["NO_ZONE"] = codes.get("NO_ZONE", 0) + 1; continue
            key = (d, st.ob_time, st.ob_top, st.ob_bottom)
            if key in used:
                codes["ZONE_USED"] = codes.get("ZONE_USED", 0) + 1; continue
            a = v2.atr(win)[-1]
            side = "BUY" if d == "BULL" else "SELL"
            entered = False
            for k in range(k0, len(ts)):
                if ts[k] >= T + timedelta(hours=1):
                    break
                if side == "BUY":
                    if o[k] > st.fvg_top and l[k] <= st.fvg_top: e = st.fvg_top
                    elif st.fvg_bottom <= o[k] <= st.fvg_top: e = o[k]
                    else: continue
                    if l[k] < st.ob_bottom and e == st.fvg_top and l[k] <= st.sl:
                        pass
                else:
                    if o[k] < st.fvg_bottom and h[k] >= st.fvg_bottom: e = st.fvg_bottom
                    elif st.fvg_bottom <= o[k] <= st.fvg_top: e = o[k]
                    else: continue
                used.add(key)
                if not v2.r_ok(st, e, a):
                    codes["R_BAND"] = codes.get("R_BAND", 0) + 1; entered = True; break
                R = abs(e - st.sl); s = 1 if side == "BUY" else -1
                kk, r, cost = simulate(ts, o, h, l, sp, k, side, e, st.sl, e + s * 2 * R)
                res["B"].append({"t": T.isoformat(), "side": side, "r": r, "cost": cost, "r_atr": R / a, "kind": st.break_kind})
                busy["B"] = ts[kk] + timedelta(minutes=1)
                entered = True
                break
            if not entered:
                codes["WAIT_ZONE"] = codes.get("WAIT_ZONE", 0) + 1
    with open(OUT, "a") as f:
        f.write(json.dumps({"sym": sym, "secs": round(time.time() - t0), "codes": codes, **res}) + "\n")
    print(sym, "A", len(res["A"]), "B", len(res["B"]), round(time.time() - t0), "s", flush=True)


if __name__ == "__main__":
    for s in SYMS:
        run(s)
