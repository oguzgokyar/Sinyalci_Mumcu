"""SMC uygunluk denetimi: screener'ın OB/FVG/yapı çıktıları ICT/SMC tanımlarına ne kadar uyuyor?"""
import sys, pickle
from collections import Counter
sys.path.insert(0, "/opt/data/cache/scratch/sin")
sys.path.insert(0, "/opt/data/Sinyalci_Mumcu")
import bt_run as B
from src.common.types import TimeFrame, Direction
from src.ingestion.live_feed import bars_to_polars
from src.smc.fvg_engine import detect_fvgs, calculate_atr, calculate_displacement
from src.smc.structure_engine import detect_swings, detect_structure_and_obs

allsig = pickle.load(open("/opt/data/cache/scratch/sin/bt_sigs.pkl", "rb"))
agg = Counter()
ages = []
for sym in B.D:
    h1 = B.D[sym]["h1"][:-1]
    sigs = {s["t"]: s for s in allsig[sym]}
    for i in range(200, len(h1)):
        win = h1[i - 49:i + 1]
        bars = B.mkbars(sym, win)
        df = bars_to_polars(bars)
        sw = detect_swings(df, symbol=sym, timeframe=TimeFrame.H1, window=1)
        ev, obs = detect_structure_and_obs(df, sw, symbol=sym, timeframe=TimeFrame.H1)
        fv = detect_fvgs(df, symbol=sym, timeframe=TimeFrame.H1)
        atr = calculate_atr(df).to_list()
        disp = calculate_displacement(df)["is_displacement"].to_list()
        tidx = {b["t"]: k for k, b in enumerate(win)}
        agg["windows"] += 1
        agg["obs"] += len(obs)
        agg["obs_unique"] += len({(o.created_at, o.direction) for o in obs})
        agg["events"] += len(ev)
        agg["bos"] += sum(e["type"] == "BOS" for e in ev)
        agg["choch"] += sum(e["type"] == "CHoCH" for e in ev)
        # ayni mumda kac kirilim (coklu swing kirilimi)
        per_bar = Counter(e["bar_index"] for e in ev)
        agg["multi_break_bars"] += sum(1 for v in per_bar.values() if v > 1)
        agg["break_bars"] += len(per_bar)
        # tum OB'lerde gecersizlik
        for o in obs:
            k = tidx[o.created_at]
            later = win[k + 1:]
            bull = o.direction == Direction.BULLISH
            if any((b["c"] < o.bottom) if bull else (b["c"] > o.top) for b in later):
                agg["obs_invalid_but_active"] += 1
        sig = sigs.get(win[-1]["t"] + B.timedelta(hours=1))
        if not sig or not sig["ob_tap"]:
            continue
        o = obs[-1]
        k = tidx[o.created_at]
        n = len(win) - 1
        bull = o.direction == Direction.BULLISH
        agg["taps"] += 1
        hi = sig["v1"] >= 75
        agg["taps_ge75"] += hi
        age = n - k
        ages.append(age)
        # renk: boga OB = son dusus mumu
        color_ok = (win[k]["c"] < win[k]["o"]) if bull else (win[k]["c"] > win[k]["o"])
        # OB sonrasi bacakta displacement / FVG
        leg_disp = any(disp[j] for j in range(k + 1, n + 1))
        leg_fvg = any(tidx[f.created_at] in range(k + 1, k + 4) and f.direction == o.direction for f in fv)
        # gecersiz (govde uzak kenar otesinde kapandi) - son mum haric
        broken = any((b["c"] < o.bottom) if bull else (b["c"] > o.top) for b in win[k + 1:n])
        # ilk temas mi?
        touched_before = any((b["l"] <= o.top) if bull else (b["h"] >= o.bottom) for b in win[k + 2:n])
        outlier = (win[k]["h"] - win[k]["l"]) > 2.0 * atr[k]
        # dealing range: son 50 mum; boga OB discount'ta mi
        rh = max(b["h"] for b in win); rl = min(b["l"] for b in win); eq = (rh + rl) / 2
        pd_ok = ((o.top + o.bottom) / 2 < eq) if bull else ((o.top + o.bottom) / 2 > eq)
        conf = color_ok and (leg_disp or leg_fvg) and not broken and not touched_before and not outlier
        for name, v in [("color_ok", color_ok), ("leg_disp", leg_disp), ("leg_fvg", leg_fvg), ("broken", broken),
                        ("touched_before", touched_before), ("outlier", outlier), ("pd_ok", pd_ok), ("conf", conf),
                        ("age_le3", age <= 3)]:
            agg[name] += v
            if hi:
                agg[name + "_ge75"] += v
        sig["conf"] = conf
        sig["conf_pd"] = conf and pd_ok
pickle.dump(allsig, open("/opt/data/cache/scratch/sin/bt_sigs_conf.pkl", "wb"))
for k, v in sorted(agg.items()):
    print(f"{k:28s} {v}")
ages.sort()
print("OB yasi (bar) medyan", ages[len(ages) // 2], "p25", ages[len(ages) // 4], "p75", ages[3 * len(ages) // 4])

# ileri performans: M1 (1 ATR SL, 2R) ve M2 (OB uzak kenar +0.25ATR)
for s in allsig.values():
    for x in s:
        x.setdefault("conf", False); x.setdefault("conf_pd", False)
        x["nconf"] = x["ob_tap"] and not x["conf"]
for meth in ["M1_atr", "M2_ob_piyasa"]:
    for lab, filt in [("v1>=75 hepsi", {}), ("v1>=75 OB tap", {"req": ["ob_tap"]}),
                      ("v1>=75 SMC-uyumlu OB", {"req": ["conf"]}), ("v1>=75 uyumlu+PD", {"req": ["conf_pd"]}),
                      ("v1>=75 uyumsuz OB", {"req": ["nconf"]}),
                      ("min50 SMC-uyumlu OB", {"req": ["conf"], "min": 50})]:
        tr = []
        for sym in B.D:
            tr += B.simulate(sym, allsig[sym], meth, dict(filt))
        print(meth, lab, B.stats(tr))
