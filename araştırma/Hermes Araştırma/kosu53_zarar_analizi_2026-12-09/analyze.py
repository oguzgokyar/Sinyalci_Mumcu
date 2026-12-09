"""Koşu #53 zarar analizi — raporlama.

1) Kayıp arketipleri (yol tabanlı; her kayıp TEK bir sınıfa düşer, öncelik sırasıyla)
2) Giriş-anı özellikleri: tercile dilimleri, keşif (2023-24) vs doğrulama (2025-26), gün-blok bootstrap
3) Çıkış varyantları: eşleştirilmiş Δ, gün-blok GA, iki yarı
4) Risk skoru yöntemi: keşifte seç (yalnız iki yarıda aynı işaret), doğrulamada sına
Bakılan hücre sayısı en sonda yazılır.
"""
import json
from collections import defaultdict
from datetime import datetime

import numpy as np

RUN = 53
rows = json.load(open(f"/opt/data/cache/scratch/kosu{RUN}_feat.json"))
ex = json.load(open(f"/opt/data/cache/scratch/kosu{RUN}_exitsim.json"))
rng = np.random.default_rng(11)
CELLS = 0


def day(r):
    return r["entry"][:10]


def block_ci(vals, days, n=3000):
    vals = np.asarray(vals, float)
    if len(vals) < 5:
        return float("nan"), float("nan")
    g = defaultdict(list)
    for v, d in zip(vals, days):
        g[d].append(v)
    keys = list(g)
    sums = np.array([sum(g[k]) for k in keys]); cnts = np.array([len(g[k]) for k in keys])
    idx = rng.integers(0, len(keys), (n, len(keys)))
    m = sums[idx].sum(1) / cnts[idx].sum(1)
    return float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def st(rs, label=""):
    if not rs:
        return f"{label:22s} n=  0"
    v = [r["r"] for r in rs]
    lo, hi = block_ci(v, [day(r) for r in rs])
    wr = 100 * np.mean([x > 0 for x in v])
    return f"{label:22s} n={len(v):3d} WR={wr:4.1f}% E[R]={np.mean(v):+.3f} [{lo:+.2f};{hi:+.2f}] Σ={sum(v):+6.1f}"


A = [r for r in rows if r["year"] <= 2024]
B = [r for r in rows if r["year"] >= 2025]
L = [r for r in rows if r["r"] < 0]
W = [r for r in rows if r["r"] > 0]
print("=" * 100)
print(f"KOŞU #{RUN}  n={len(rows)}  kayıp={len(L)}  kazanç={len(W)}  net={sum(r['r'] for r in rows):+.2f}R")
print(st(rows, "TÜMÜ"))
print(st(A, "keşif 2023-24")); print(st(B, "doğrulama 2025-26"))
print(f"rastgele yön farkı: {np.mean([r['r'] - r['r_random'] for r in rows]):+.3f}R | ters yön E[R]: {np.mean([r['r_flip'] for r in rows]):+.3f}R")
print(f"kayıpların toplamı: {sum(r['r'] for r in L):+.1f}R, ort {np.mean([r['r'] for r in L]):+.3f}R, en kötü {min(r['r'] for r in L):+.2f}R; "
      f"<-1.1R: {sum(1 for r in L if r['r'] < -1.1)} (gap/spread)")

# ---------------------------------------------------------------- 1) arketipler
print("\n== 1) KAYIP ARKETİPLERİ (yol tabanlı teşhis, filtre değil) ==")


def arche(r):
    if r["gap_exit"]:
        return "A0 Boşlukla SL (hafta sonu/seans)"
    if r["news_at_exit"]:
        return "A1 Haber anında SL (±30dk HIGH)"
    if r["mfe"] >= 1.0:
        return "A2 Hedefe yürüdü, döndü (MFE≥1R)"
    if r["mfe"] < 0.25 and r["hold_h"] <= 6:
        return "A3 Anında red (MFE<0.25R, ≤6s)"
    if r["mfe"] < 0.25:
        return "A4 Hiç gitmedi, yavaş eridi (MFE<0.25R)"
    return "A5 Yarım deneme (0.25≤MFE<1R)"


groups = defaultdict(list)
for r in L:
    groups[arche(r)].append(r)
for k in sorted(groups):
    g = groups[k]
    print(f"  {k:40s} n={len(g):3d} (%{100*len(g)/len(L):4.1f})  ΣR={sum(r['r'] for r in g):+6.1f}  "
          f"medyan süre={np.median([r['hold_h'] for r in g]):5.1f}s  keşif/doğ={sum(r['year']<=2024 for r in g)}/{sum(r['year']>=2025 for r in g)}")
print(f"  Rastgele yürüyüş referansı: kayıpların %25'i önce +1R görür → gözlenen %{100*sum(r['mfe']>=1 for r in L)/len(L):.0f}")
print(f"  Kayıp MFE medyanı {np.median([r['mfe'] for r in L]):.2f}R, kazanç MAE medyanı {np.median([r['mae'] for r in W]):.2f}R, "
      f"kazançların %{100*np.mean([r['mae']>=0.5 for r in W]):.0f}'i önce −0.5R gördü")
print(f"  İlk 3 saat: kayıplarda MAE3 medyan {np.median([r['mae3'] for r in L]):.2f}R vs kazançlarda {np.median([r['mae3'] for r in W]):.2f}R; "
      f"MFE3 kayıp {np.median([r['mfe3'] for r in L]):.2f} vs kazanç {np.median([r['mfe3'] for r in W]):.2f}")

# ---------------------------------------------------------------- 2) giriş özellikleri
print("\n== 2) GİRİŞ ANINDA BİLİNEN ÖZELLİKLER — tercile dilimleri (tüm | keşif | doğrulama) ==")
FEATS = ["sl_atr", "atr_regime", "trend_h1", "trend_h4", "slope24", "pos24_dir", "er24", "chase_atr",
         "fvg_gap_atr", "sweep_depth_atr", "bars_to_choch", "choch_body_atr", "acceptance", "barrier_r",
         "news_next4", "news_pre2", "open_n", "same_usd_open", "h_since_prev_sym", "spread_r"]
consistent = []
for f in FEATS:
    vals = np.array([r[f] for r in rows if r[f] is not None], float)
    if len(vals) < 30:
        continue
    q1, q2 = np.percentile(vals, [33.33, 66.67])
    if q1 == q2:
        cuts = [("=0", lambda v: v == 0), (">0", lambda v: v > 0)] if vals.min() == 0 else []
    else:
        cuts = [(f"≤{q1:.2f}", lambda v, q1=q1: v <= q1), (f"{q1:.2f}–{q2:.2f}", lambda v, q1=q1, q2=q2: q1 < v <= q2),
                (f">{q2:.2f}", lambda v, q2=q2: v > q2)]
    print(f" {f}")
    for name, fn in cuts:
        CELLS += 1
        g = [r for r in rows if r[f] is not None and fn(r[f])]
        a = [r for r in g if r["year"] <= 2024]; b = [r for r in g if r["year"] >= 2025]
        ma = np.mean([r["r"] for r in a]) if a else np.nan; mb = np.mean([r["r"] for r in b]) if b else np.nan
        flag = ""
        if len(a) >= 15 and len(b) >= 10 and ma < -0.05 and mb < -0.05:
            flag = "  ◀ İKİ YARIDA NEGATİF"
            consistent.append((f, name, len(g), np.mean([r['r'] for r in g]), ma, mb))
        print(f"   {name:14s} tüm n={len(g):3d} E={np.mean([r['r'] for r in g]):+.3f} | keşif n={len(a):3d} E={ma:+.3f} | doğ n={len(b):3d} E={mb:+.3f}{flag}")

# saat / gün / sembol / yön (koşu #52 bulgusunu tekrar sına)
print("\n Takvim/sembol dilimleri")
for name, fn in [("06-11 UTC", lambda r: 6 <= r["hour"] < 11), ("00-06 UTC", lambda r: r["hour"] < 6),
                 ("11-16 UTC", lambda r: 11 <= r["hour"] < 16), ("16-24 UTC", lambda r: r["hour"] >= 16),
                 ("Cuma", lambda r: r["wd"] == 4), ("saat içi giriş (dk>0)", lambda r: r["minute"] > 0),
                 ("H1 kapanışı giriş (dk=0)", lambda r: r["minute"] == 0),
                 ("hafta sonu taşıyan", lambda r: r["weekend"]), ("önceki aynı sembol kayıp", lambda r: r["prev_sym_loss"] is True)]:
    CELLS += 1
    g = [r for r in rows if fn(r)]
    a = [r["r"] for r in g if r["year"] <= 2024]; b = [r["r"] for r in g if r["year"] >= 2025]
    flag = "  ◀ İKİ YARIDA NEGATİF" if (len(a) >= 10 and len(b) >= 10 and np.mean(a) < -0.05 and np.mean(b) < -0.05) else ""
    if flag:
        consistent.append((name, "", len(g), np.mean([r['r'] for r in g]), np.mean(a), np.mean(b)))
    print(f"   {st(g, name)} | keşif {np.mean(a) if a else float('nan'):+.3f} (n={len(a)}) | doğ {np.mean(b) if b else float('nan'):+.3f} (n={len(b)}){flag}")

print("\n İki yarıda da negatif kalan dilimler (aday 'zarar nedeni'):")
for c in consistent:
    print(f"   {c[0]} {c[1]}: n={c[2]} E={c[3]:+.3f} (keşif {c[4]:+.3f} / doğ {c[5]:+.3f})")

# ---------------------------------------------------------------- 3) çıkış varyantları
print("\n== 3) ÇIKIŞ YÖNETİMİ — aynı girişler, M1 yolu (Δ = varyant − taban, gün-blok %95 GA) ==")
ids = [r["id"] for r in rows]
rid = {r["id"]: r for r in rows}
base = np.array([ex[str(i)]["BASE"] for i in ids])
print(f" BASE sim toplam {base.sum():+.2f}R vs kayıt {sum(r['r'] for r in rows):+.2f}R")
variants = [k for k in ex[str(ids[0])] if k != "BASE"]
for v in variants:
    CELLS += 1
    arr = np.array([ex[str(i)][v] for i in ids])
    dlt = arr - base
    lo, hi = block_ci(dlt, [day(rid[i]) for i in ids])
    da = dlt[[rid[i]["year"] <= 2024 for i in ids]].mean(); db = dlt[[rid[i]["year"] >= 2025 for i in ids]].mean()
    # max DD
    def dd(x):
        c = np.cumsum(x); return float((np.maximum.accumulate(c) - c).max())
    order = np.argsort([rid[i]["entry"] for i in ids])
    changed = int((np.abs(dlt) > 1e-9).sum())
    print(f"  {v:10s} E[R]={arr.mean():+.3f} Δ={dlt.mean():+.3f} [{lo:+.3f};{hi:+.3f}] keşif {da:+.3f} doğ {db:+.3f} "
          f"DD {dd(base[order]):.1f}→{dd(arr[order]):.1f}R  değişen={changed}")

# ---------------------------------------------------------------- 4) risk skoru (keşifte kur, doğrulamada sına)
print("\n== 4) RİSK SKORU YÖNTEMİ — keşifte seçilen kurallar, doğrulamada sınanır ==")
# Keşif yarısında her özellik için en kötü tercile'i bul; yalnız keşifte E<-0.15 ve n>=15 olanlar puan alır.
rules = []
for f in FEATS:
    va = np.array([r[f] for r in A if r[f] is not None], float)
    if len(va) < 30 or np.percentile(va, 33.33) == np.percentile(va, 66.67):
        continue
    q1, q2 = np.percentile(va, [33.33, 66.67])
    for name, lo_, hi_ in [("low", -np.inf, q1), ("mid", q1, q2), ("high", q2, np.inf)]:
        g = [r["r"] for r in A if r[f] is not None and lo_ < r[f] <= hi_]
        if len(g) >= 15 and np.mean(g) < -0.15:
            rules.append((f, name, lo_, hi_, np.mean(g), len(g)))
print(f" Keşiften seçilen {len(rules)} kural:")
for f, name, lo_, hi_, m, n in rules:
    print(f"   {f} {name} ({lo_:.2f},{hi_:.2f}] keşif E={m:+.3f} n={n}")


def score(r):
    return sum(1 for f, _, lo_, hi_, _, _ in rules if r[f] is not None and lo_ < r[f] <= hi_)


for half, data in (("keşif (in-sample)", A), ("doğrulama (OOS)", B)):
    print(f"  {half}:")
    for sc in range(0, 4):
        g = [r for r in data if (score(r) == sc if sc < 3 else score(r) >= 3)]
        print("    " + st(g, f"skor {'≥3' if sc == 3 else sc}"))
print(f"\nBakılan hücre sayısı (bu rapordaki dilim+varyant): {CELLS}. %95 GA ile ~{CELLS*0.05:.0f} sahte 'anlamlı' hücre beklenir.")
