"""Koşu #52 ek kontroller: (1) BE@+1R yol simülasyonu, (2) 06-11 UTC için EUR/JPY (run #47) yarı bağımsız sınama,
(3) rastgele yürüyüş beklentisi, (4) SL/ATR bandı ve en kötü kayıplar sağlaması."""
import json
import sys
from datetime import datetime, timezone

import numpy as np

sys.path.insert(0, "/opt/data/Sinyalci_Mumcu")
from src.backtest.loader import load_mid
from src.backtest.registry import Registry

UTC = timezone.utc
rng = np.random.default_rng(7)


def ms(iso):
    return int(datetime.fromisoformat(iso).timestamp() * 1000)


def ci(x, n=4000):
    x = np.asarray(x, float)
    m = rng.choice(x, (n, len(x))).mean(1)
    return np.percentile(m, 2.5), np.percentile(m, 97.5)


rows = json.load(open("/opt/data/cache/scratch/kosu52_rows.json"))
print("== (4) Sağlama ==")
sa = [r["sl_atr"] for r in rows if r["sl_atr"] is not None]
print(f"SL/ATR min={min(sa):.2f} medyan={np.median(sa):.2f} max={max(sa):.2f}; >4.5: {sum(1 for v in sa if v > 4.5)} (band 1.0-4.5)")
rs = np.array([r["r"] for r in rows])
print(f"En kötü 5 kayıp R: {np.sort(rs)[:5].round(2)}; r<-1.1 adet: {(rs < -1.1).sum()}; en iyi 5: {np.sort(rs)[-5:].round(2)}")
print(f"Kazanç/kayıp: {int((rs>0).sum())}/{int((rs<0).sum())}; win%={(rs>0).mean()*100:.1f}; 2R TP başabaş %33.3")

print("\n== (3) Rastgele yürüyüş beklentisi (SL -1R, TP +2R) ==")
print("P(kayıp)=2/3; P(kayıp ve önce +1R)=1/2*1/3=1/6 -> kayıplar içinde %25")
L = [r for r in rows if r["r"] < 0]
print(f"Gözlenen: {sum(1 for r in L if r['reached_1r'])}/{len(L)} = %{100*sum(1 for r in L if r['reached_1r'])/len(L):.1f}")

print("\n== (1) BE@+1R yol simülasyonu (M1, aynı dakikada SL/BE -> kötü sonuç) ==")
run = Registry().get_run(52)
assert run is not None
trades = [t for t in run["trades"] if t.get("status") == "CLOSED"]
by = {}
for t in trades:
    by.setdefault(t["symbol"], []).append(t)
base, be_r = [], []
for sym, tl in by.items():
    m1 = load_mid(sym, datetime(2022, 10, 1, tzinfo=UTC), datetime(2026, 8, 10, tzinfo=UTC)).sort("ts")
    ts = m1["ts"].dt.epoch("ms").to_numpy().astype(np.int64)
    h, l = m1["high"].to_numpy(), m1["low"].to_numpy()
    for t in tl:
        e, x = ms(t["entry_time"]), ms(t["exit_time"])
        buy = t["direction"] == "BUY"
        entry, sl = t["entry_price"], t["stop_loss"]
        d = abs(entry - sl)
        k0 = int(np.searchsorted(ts, e)); k1 = int(np.searchsorted(ts, x, side="right"))
        if k1 <= k0:
            continue
        fav = ((h[k0:k1] - entry) if buy else (entry - l[k0:k1])) / d
        adv = ((entry - l[k0:k1]) if buy else (h[k0:k1] - entry)) / d
        hit = np.nonzero(fav >= 1.0)[0]
        r0 = t["r_net"]
        cost = r0 - (2.0 if t["exit_reason"] == "TP1_HIT" else -1.0)  # maliyet payı (negatif)
        r_be = r0
        if hit.size:
            # +1R görüldükten SONRAKİ dakikalarda fiyat girişe döndü mü? (adv>=0: giriş seviyesine dokunuş)
            # Aynı dakikada hem +1R hem giriş belirsiz -> sonraki dakikadan başla (BE lehine hafif iyimser).
            after = adv[hit[0] + 1:]
            if after.size and (after >= 0).any():
                r_be = 0.0 + cost
        base.append(r0); be_r.append(r_be)
base, be_r = np.array(base), np.array(be_r)
print(f"n={len(base)} TABAN E[R]={base.mean():+.3f} toplam={base.sum():+.1f} | BE@+1R E[R]={be_r.mean():+.3f} toplam={be_r.sum():+.1f} | fark={be_r.sum()-base.sum():+.1f}R")
print(f"BE ile 0R'a dönen işlem: {(np.abs(be_r - base) > 1e-9).sum()}; bunlardan eskiden TP olanlar: {((np.abs(be_r-base)>1e-9)&(base>0)).sum()}, eskiden SL olanlar: {((np.abs(be_r-base)>1e-9)&(base<0)).sum()}")

print("\n== (2) 06-11 UTC: koşuda olmayan EUR/JPY (run #47, E20, aynı dönem) ==")
r47 = Registry().get_run(47)
assert r47 is not None
for sym in ("EURUSD", "USDJPY", "XAUUSD", "GBPUSD", "NAS100"):
    for name, f in (("06-11", lambda h: 6 <= h < 11), ("diğer", lambda h: not (6 <= h < 11))):
        xs = [t["r_net"] for t in r47["trades"] if t.get("status") == "CLOSED" and t["symbol"] == sym
              and f(datetime.fromisoformat(t["entry_time"]).hour)]
        if len(xs) >= 3:
            lo, hi = ci(xs)
            print(f"  {sym} {name:6s} n={len(xs):3d} E[R]={np.mean(xs):+.3f} [{lo:+.2f};{hi:+.2f}]")
ej = [t["r_net"] for t in r47["trades"] if t.get("status") == "CLOSED" and t["symbol"] in ("EURUSD", "USDJPY")
      and 6 <= datetime.fromisoformat(t["entry_time"]).hour < 11]
ej_o = [t["r_net"] for t in r47["trades"] if t.get("status") == "CLOSED" and t["symbol"] in ("EURUSD", "USDJPY")
        and not (6 <= datetime.fromisoformat(t["entry_time"]).hour < 11)]
print(f"EUR+JPY 06-11: n={len(ej)} E[R]={np.mean(ej):+.3f} {ci(ej)} | EUR+JPY diğer saatler: n={len(ej_o)} E[R]={np.mean(ej_o):+.3f} {ci(ej_o)}")
