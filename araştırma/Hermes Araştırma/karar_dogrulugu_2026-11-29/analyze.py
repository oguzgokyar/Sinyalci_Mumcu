"""Karar doğruluğu analizi: keşif (2023–24) → doğrulama (2025–2026.07), takvim günü blok bootstrap."""
import json
from collections import defaultdict
from datetime import datetime

import numpy as np

rows = [json.loads(l) for l in open("/opt/data/cache/scratch/acc/trades_feat.jsonl")]
rows.sort(key=lambda r: r["entry_time"])
rng = np.random.default_rng(7)


def boot(vals, days, n=2000):
    vals, days = np.asarray(vals, float), np.asarray(days)
    if len(vals) < 5:
        return (float("nan"),) * 3
    ud, inv = np.unique(days, return_inverse=True)
    s = np.bincount(inv, vals); c = np.bincount(inv)
    m = []
    for _ in range(n):
        k = rng.integers(0, len(ud), len(ud))
        m.append(s[k].sum() / c[k].sum())
    return float(vals.mean()), float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def f(x):
    return f"{x[0]:+.3f} [{x[1]:+.3f}; {x[2]:+.3f}]"


day = lambda r: r["entry_time"][:10]
D = [r for r in rows if r["entry_time"] < "2025-01-01"]
V = [r for r in rows if r["entry_time"] >= "2025-01-01"]
print(f"işlem: toplam {len(rows)}, keşif {len(D)}, doğrulama {len(V)}")

# 0. simülatör doğrulaması
ag = np.mean([abs(r["alt"]["same"] - r["r_net"]) < 0.05 for r in rows])
print(f"simülatör uyumu (aynı yön yeniden simülasyon = gerçek sonuç): %{100 * ag:.1f}")

# 1. yön isabeti (çıkıştan bağımsız)
print("\n## 1. Yön isabeti — girişten sonra yönlü getiri (ATR), işlem yönünde")
for h in ("1h", "4h", "24h"):
    v = [r["fwd"][h] for r in rows]
    print(f"  {h}: ort {f(boot(v, [day(r) for r in rows]))} | doğru yönde % {100 * np.mean(np.array(v) > 0):.1f}")

# 2. geometri
sl = np.array([r["sl_atr"] for r in rows])
print("\n## 2. Stop geometrisi: SL / H1 ATR14  medyan %.2f  (p10 %.2f, p90 %.2f)" % tuple(np.percentile(sl, [50, 10, 90])))
mfe = np.array([r["mfe"] for r in rows]); rn = np.array([r["r_net"] for r in rows])
los = rn < 0
print(f"  kaybedenlerin %{100 * np.mean(mfe[los] >= 1):.1f}'i 24 saat içinde önce +1R görmüştü; %{100 * np.mean(mfe[los] < 0.3):.1f}'i +0,3R bile görmeden durdu")
hold = np.array([(datetime.fromisoformat(r["exit_time"]) - datetime.fromisoformat(r["entry_time"])).total_seconds() / 60 for r in rows])
print(f"  SL ile kapananların medyan süresi {np.median(hold[los]):.0f} dk; ilk 30 dk'da durdurulan kaybedenler %{100 * np.mean(hold[los] <= 30):.1f}")


def table(title, keyf, groups=None, min_n=60):
    print(f"\n## {title}")
    print(f"  {'grup':<22}{'keşif n':>8}  {'keşif net R':<28}{'doğr. n':>8}  doğr. net R")
    keys = groups or sorted({keyf(r) for r in rows if keyf(r) is not None})
    out = {}
    for k in keys:
        d = [r for r in D if keyf(r) == k]; v = [r for r in V if keyf(r) == k]
        if len(d) < min_n and len(v) < min_n:
            continue
        bd = boot([r["r_net"] for r in d], [day(r) for r in d]); bv = boot([r["r_net"] for r in v], [day(r) for r in v])
        out[k] = (len(d), bd, len(v), bv)
        print(f"  {str(k):<22}{len(d):>8}  {f(bd):<28}{len(v):>8}  {f(bv)}")
    return out


# 3. aynı giriş anlarında farklı yön kararları
print("\n## 3. Aynı giriş anı + aynı SL/TP, farklı yön kuralı (net R)")
for name, g in (("bugünkü (SMA50 puanı)", lambda r: r["alt"]["same"]), ("ters yön", lambda r: r["r_flip"] - r["cost"]),
                ("rastgele", lambda r: r["r_random"] - r["cost"]), ("20 gün momentum", lambda r: r["alt"]["tsmom20"]),
                ("5 gün momentum", lambda r: r["alt"]["tsmom5"]), ("H4 yapı yönü", lambda r: r["alt"]["h4"])):
    for lab, S in (("keşif", D), ("doğr.", V)):
        s = [r for r in S if g(r) is not None]
        print(f"  {name:<24}{lab}: n={len(s):5d}  {f(boot([g(r) for r in s], [day(r) for r in s]))}")

# 4. koşullu dilimler
table("4a. Stop / ATR", lambda r: "<0.5" if r["sl_atr"] < 0.5 else "0.5–1" if r["sl_atr"] < 1 else "1–2" if r["sl_atr"] < 2 else "≥2",
      ["<0.5", "0.5–1", "1–2", "≥2"])
table("4b. Seans (giriş UTC saati)", lambda r: (lambda h: "Asya 00–07" if h < 7 else "Londra 07–12" if h < 12
                                                 else "NY örtüşme 12–16" if h < 16 else "NY öğleden sonra 16–21" if h < 21 else "Geç 21–24")(int(r["entry_time"][11:13])),
      ["Asya 00–07", "Londra 07–12", "NY örtüşme 12–16", "NY öğleden sonra 16–21", "Geç 21–24"])
table("4c. H4 yapı yönüyle uyum", lambda r: None if r["h4"] is None else ("uyumlu" if r["h4"] == r["dir"] else "ters"))
table("4d. 20 gün momentumla uyum", lambda r: "uyumlu" if r["tsmom20"] == r["dir"] else "ters")
table("4e. H4 + 20g momentum ikisi de uyumlu", lambda r: None if r["h4"] is None else
      ("ikisi uyumlu" if r["h4"] == r["dir"] == r["tsmom20"] else "değil"))
table("4f. Volatilite rejimi (ATR'nin son ~3 ay yüzdeliği)", lambda r: "düşük <%33" if r["atr_pct"] < 0.33 else "orta" if r["atr_pct"] < 0.67 else "yüksek >%67",
      ["düşük <%33", "orta", "yüksek >%67"])
table("4g. Haftanın günü", lambda r: ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"][datetime.fromisoformat(r["entry_time"]).weekday()],
      ["Pzt", "Sal", "Çar", "Per", "Cum"])
table("4h. Sembol", lambda r: r["symbol"])

# yeniden giriş aralığı (aynı sembolde önceki çıkıştan dakika)
last_exit = {}
for r in rows:
    pe = last_exit.get(r["symbol"])
    r["gap"] = None if pe is None else (datetime.fromisoformat(r["entry_time"]) - datetime.fromisoformat(pe)).total_seconds() / 60
    last_exit[r["symbol"]] = r["exit_time"]
table("4i. Aynı sembolde önceki çıkıştan sonra", lambda r: None if r["gap"] is None else ("≤60 dk" if r["gap"] <= 60 else "1–6 sa" if r["gap"] <= 360 else ">6 sa"),
      ["≤60 dk", "1–6 sa", ">6 sa"])
# günün kaçıncı işlemi (sembol)
cnt = defaultdict(int)
for r in rows:
    k = (r["symbol"], r["entry_time"][:10]); cnt[k] += 1; r["nth"] = cnt[k]
table("4j. Sembolün o günkü kaçıncı işlemi", lambda r: "1." if r["nth"] == 1 else "2." if r["nth"] == 2 else "3.+", ["1.", "2.", "3.+"])
json.dump([{k: r[k] for k in ("entry_time", "symbol", "dir", "r_net", "sl_atr", "gap", "nth", "h4", "tsmom20", "atr_pct")} for r in rows],
          open("/opt/data/cache/scratch/acc/rows_min.json", "w"))
