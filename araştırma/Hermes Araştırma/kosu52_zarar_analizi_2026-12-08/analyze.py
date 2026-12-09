"""Koşu #52 (E01 kolu B; XAU/GBP/NAS; 2023-01 -> 2026-08; holdout kilitli) zararlı işlem analizi.

Salt okunur: kayıtlı işlemler + M1 yolu. Kod/ayar değişmez. Çıktı: out.json + stdout.
Her işlem için M1 yolundan: MFE/MAE (R), +1R görüp görmediği, SL süresi, SL/ATR (H1 ATR14, kapanmış mumlar).
Keşif = 2023-2024, doğrulama = 2025-2026. Bootstrap %95 GA (işlem bazlı).
"""
import json
import sys
from datetime import datetime, timezone

import numpy as np

sys.path.insert(0, "/opt/data/Sinyalci_Mumcu")
from src.backtest.loader import load_mid
from src.backtest.registry import Registry
from src.backtest.market_data.resample import resample

UTC = timezone.utc
RUN = 52
rng = np.random.default_rng(1)


def ms(iso):
    return int(datetime.fromisoformat(iso).timestamp() * 1000)


def boot(x, n=4000):
    x = np.asarray(x, float)
    if len(x) < 5:
        return (float("nan"), float("nan"))
    m = rng.choice(x, (n, len(x))).mean(1)
    return (float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5)))


def main():
    run = Registry().get_run(RUN)
    trades = [t for t in run["trades"] if t.get("status") == "CLOSED"]
    by = {}
    for t in trades:
        by.setdefault(t["symbol"], []).append(t)
    rows = []
    for sym, tl in by.items():
        m1 = load_mid(sym, datetime(2022, 10, 1, tzinfo=UTC), datetime(2026, 8, 10, tzinfo=UTC)).sort("ts")
        ts = m1["ts"].dt.epoch("ms").to_numpy().astype(np.int64)
        h, l, c = (m1[k].to_numpy() for k in ("high", "low", "close"))
        h1 = resample(m1.select("ts", "open", "high", "low", "close", "volume"), 60)
        h1ts = h1["close_ts"].dt.epoch("ms").to_numpy().astype(np.int64)
        H, L, C = (h1[k].to_numpy() for k in ("high", "low", "close"))
        pc = np.concatenate([[C[0]], C[:-1]])
        tr = np.maximum.reduce([H - L, np.abs(H - pc), np.abs(L - pc)])
        atr = np.convolve(tr, np.ones(14) / 14, mode="full")[: len(tr)]
        for t in tl:
            e, x = ms(t["entry_time"]), ms(t["exit_time"])
            buy = t["direction"] == "BUY"
            entry, sl, tp = t["entry_price"], t["stop_loss"], t["take_profit"]
            dist = abs(entry - sl)
            k0 = int(np.searchsorted(ts, e, side="left"))
            k1 = int(np.searchsorted(ts, x, side="right"))
            if k1 <= k0 or dist <= 0:
                continue
            if buy:
                mfe = (h[k0:k1].max() - entry) / dist
                mae = (entry - l[k0:k1].min()) / dist
                run_fav = (h[k0:k1] - entry) / dist
            else:
                mfe = (entry - l[k0:k1].min()) / dist
                mae = (h[k0:k1].max() - entry) / dist
                run_fav = (entry - l[k0:k1]) / dist
            j = int(np.searchsorted(h1ts, e, side="right")) - 1
            a = float(atr[j]) if j >= 14 else float("nan")
            hit1 = np.nonzero(run_fav >= 1.0)[0]
            t1_min = float(hit1[0]) if hit1.size else None
            dt = datetime.fromtimestamp(e / 1000, UTC)
            rows.append({
                "id": t["id"], "sym": sym, "dir": t["direction"], "entry": t["entry_time"], "year": dt.year,
                "hour": dt.hour, "wd": dt.weekday(), "r": t["r_net"], "reason": t["exit_reason"],
                "hold_min": (x - e) / 60000, "mfe": float(mfe), "mae": float(mae), "sl_atr": dist / a if a == a else None,
                "reached_1r": bool(hit1.size), "t1_min": t1_min, "r_random": t.get("r_random"), "r_flip": t.get("r_flip_sim"),
                "spread_r": (t.get("entry_spread") or 0) / dist,
            })
    json.dump(rows, open("/opt/data/cache/scratch/kosu52_rows.json", "w"))
    rep(rows)


def stat(rs):
    rs = np.asarray(rs, float)
    if len(rs) == 0:
        return "n=0"
    lo, hi = boot(rs)
    return f"n={len(rs):3d} E[R]={rs.mean():+.3f} [{lo:+.2f};{hi:+.2f}] top={rs.sum():+.1f}"


def rep(rows):
    L = [r for r in rows if r["r"] < 0]
    W = [r for r in rows if r["r"] > 0]
    print(f"TOPLAM n={len(rows)} kayıp={len(L)} kazanç={len(W)} net={sum(r['r'] for r in rows):+.2f}R")
    print("Yarılar: keşif(2023-24)", stat([r["r"] for r in rows if r["year"] <= 2024]),
          "| doğrulama(2025-26)", stat([r["r"] for r in rows if r["year"] >= 2025]))
    rr = [r["r"] - r["r_random"] for r in rows if r["r_random"] is not None]
    print("Rastgele yöne göre fark:", stat(rr))
    print("Ters yön (flip) E[R]:", stat([r["r_flip"] for r in rows if r["r_flip"] is not None]))
    print("\n== KAYIPLARIN ANATOMİSİ ==")
    print("Ortalama kayıp R:", np.mean([r["r"] for r in L]).round(3), "| Ortalama kazanç R:", np.mean([r["r"] for r in W]).round(3))
    r1 = [r for r in L if r["reached_1r"]]
    print(f"Kaybedenlerin +1R görenleri: {len(r1)}/{len(L)} (%{100*len(r1)/len(L):.0f}); +1.5R+ görenler:",
          sum(1 for r in L if r['mfe'] >= 1.5))
    for lo_, hi_ in [(0, .25), (.25, .5), (.5, 1), (1, 99)]:
        s = [r for r in L if lo_ <= r["mfe"] < hi_]
        print(f"  Kayıp, MFE [{lo_},{hi_}) R: {len(s)}")
    hm = np.array([r["hold_min"] for r in L])
    print("Kayıp süresi dk: medyan", np.median(hm).round(0), "p25", np.percentile(hm, 25).round(0), "p75", np.percentile(hm, 75).round(0),
          "| <=60dk:", int((hm <= 60).sum()), "| >1 gün:", int((hm > 1440).sum()))
    print("Kazanç süresi dk: medyan", np.median([r["hold_min"] for r in W]).round(0))
    print("MAE>1 (SL fitil sonrası) / kazançların MAE medyanı:", np.median([r["mae"] for r in W]).round(2),
          "| kazançların %MAE>=0.5R:", round(100 * np.mean([r["mae"] >= 0.5 for r in W]), 0))
    print("\n== DİLİMLER (net R; keşif | doğrulama) ==")

    def sl_(name, key, groups):
        print(name)
        for g, f in groups:
            a = [r["r"] for r in rows if f(r) and r["year"] <= 2024]
            b = [r["r"] for r in rows if f(r) and r["year"] >= 2025]
            allr = [r["r"] for r in rows if f(r)]
            print(f"  {g:14s} ALL {stat(allr)}\n  {'':14s} keşif {stat(a)}\n  {'':14s} doğ.  {stat(b)}")

    sl_("Sembol", "sym", [(s, (lambda r, s=s: r["sym"] == s)) for s in ("XAUUSD", "GBPUSD", "NAS100")])
    sl_("Yön", "dir", [(d, (lambda r, d=d: r["dir"] == d)) for d in ("BUY", "SELL")])
    sl_("SL/ATR", "sl_atr", [("<1.5", lambda r: r["sl_atr"] is not None and r["sl_atr"] < 1.5),
                              ("1.5-2.5", lambda r: r["sl_atr"] is not None and 1.5 <= r["sl_atr"] < 2.5),
                              ("2.5-3.5", lambda r: r["sl_atr"] is not None and 2.5 <= r["sl_atr"] < 3.5),
                              (">=3.5", lambda r: r["sl_atr"] is not None and r["sl_atr"] >= 3.5)])
    sl_("Saat bloğu UTC", "hour", [("00-06", lambda r: r["hour"] < 6), ("06-11", lambda r: 6 <= r["hour"] < 11),
                                    ("11-16", lambda r: 11 <= r["hour"] < 16), ("16-24", lambda r: r["hour"] >= 16)])
    sl_("Gün", "wd", [("Pzt-Sal", lambda r: r["wd"] in (0, 1)), ("Çar-Per", lambda r: r["wd"] in (2, 3)), ("Cuma", lambda r: r["wd"] == 4)])
    sl_("Yıl", "year", [(str(y), (lambda r, y=y: r["year"] == y)) for y in (2023, 2024, 2025, 2026)])
    print("\nİşlem içi: 'Önce +1R sonra SL' grubunun maliyeti:", sum(r["r"] for r in r1).__round__(2), "R;",
          "hepsi -1R olduğundan (SL), BE'ye çekilseydi kayıp -1R yerine ~0 olurdu — fakat kazançları da keser (bkz. 07.12 BE/kısmi TP testi: beklentiyi düşürdü).")
    # BE simülasyonu: +1R'de SL girişe taşınır
    be = 0.0
    for r in rows:
        if r["reached_1r"] and r["reason"] == "SL_HIT":
            be += 1.0  # -1R yerine 0
        elif r["reached_1r"] and r["reason"] == "TP1_HIT":
            pass
    print(f"Kaba BE@+1R varsayımı: SL'li işlemlerde +{be:.1f}R kurtarma (üst sınır; geri dönüp BE'de stop olan kazançlar hesaba katılmadı):")
    wr = [r for r in W if r["mae"] >= 1.0]
    print("Kazanç iken önce -1R'e dokunan işlem yok (SL tetikler); kazançların MAE>=0.8R:", sum(1 for r in W if r["mae"] >= 0.8))
    print("Spread/R medyan:", np.median([r["spread_r"] for r in rows]).round(3))


if __name__ == "__main__":
    main()
