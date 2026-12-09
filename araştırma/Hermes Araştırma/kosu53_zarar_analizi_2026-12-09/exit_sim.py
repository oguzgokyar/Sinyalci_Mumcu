"""Koşu #53 — çıkış yönetimi karşı-olgusal simülasyonu (M1 yolu, aynı girişler, aynı SL/TP).

Varyantlar (hepsi yalnızca GİRİŞTEN SONRA bilinen bilgiyle karar verir; lookahead yok):
  BASE      : kayıttaki SL / TP1(2R) — kayıtla eşleşme kontrolü
  TS{h}_{m} : h saat sonunda MFE < m R ise piyasa fiyatından kapat (zaman stopu)
  CHF       : CHoCH başarısız — giriş sonrası ilk H1 kapanışı CHoCH seviyesinin gerisinde -> o kapanışta çık
  FVGF      : FVG geçersiz — ilk H1 kapanışı FVG dış kenarının (BUY: alt, SELL: üst) gerisinde -> çık
  BE15      : +1.5R görülünce SL girişe (aynı dakikada belirsiz -> kötü sonuç)
Maliyet: her işlemin kayıttaki (r_gross - r_net) maliyeti aynen düşülür.
Çıktı: kosu53_exitsim.json (id -> {varyant: r})
"""
import json
import os
import sys
from collections import namedtuple
from datetime import datetime, timezone

import numpy as np

sys.path.insert(0, "/opt/data/Sinyalci_Mumcu")
from src.backtest.loader import load_mid  # noqa: E402
from src.backtest.registry import Registry  # noqa: E402
from src.backtest.market_data.resample import resample  # noqa: E402
from src.smc import sweep_reversal as sr  # noqa: E402

UTC = timezone.utc
RUN = int(os.environ.get("RUN", 53))
Bar = namedtuple("Bar", "timestamp open high low close")
TS_GRID = [(h, m) for h in (4, 8, 12, 24, 48) for m in (0.25, 0.5)]


def ms(iso):
    return int(datetime.fromisoformat(iso).timestamp() * 1000)


def bracket(fav_hi, adv_lo, start, sl_r=-1.0, tp_r=2.0):
    """start indeksinden itibaren ilk SL/TP; aynı dakikada ikisi -> SL. (idx, r) ya da (None, None)."""
    hit_sl = np.nonzero(adv_lo[start:] <= sl_r)[0]
    hit_tp = np.nonzero(fav_hi[start:] >= tp_r)[0]
    i_sl = hit_sl[0] + start if hit_sl.size else None
    i_tp = hit_tp[0] + start if hit_tp.size else None
    if i_sl is None and i_tp is None:
        return None, None
    if i_tp is None or (i_sl is not None and i_sl <= i_tp):
        return i_sl, sl_r
    return i_tp, tp_r


def main():
    run = Registry().get_run(RUN)
    kv = {**(run.get("extra") or {}).get("kv", {}), **(run["spec"].get("kv") or {})}
    cfg = json.loads(kv["chain_experiment_config"])
    P = sr.Params(r_min_atr=cfg["r_min_atr"], r_max_atr=cfg["r_max_atr"])
    trades = [t for t in run["trades"] if t.get("status") == "CLOSED"]
    by = {}
    for t in trades:
        by.setdefault(t["symbol"], []).append(t)
    out = {}
    match = 0
    for sym, tl in by.items():
        m1 = load_mid(sym, datetime(2022, 10, 1, tzinfo=UTC), datetime(2026, 8, 31, tzinfo=UTC)).sort("ts")
        ts = m1["ts"].dt.epoch("ms").to_numpy().astype(np.int64)
        H, L, C = (m1[k].to_numpy() for k in ("high", "low", "close"))
        h1 = resample(m1.select("ts", "open", "high", "low", "close", "volume"), 60)
        Hts = h1["ts"].to_list()
        Hcl = h1["close_ts"].dt.epoch("ms").to_numpy().astype(np.int64)
        Ho, Hh, Hl, Hc = (h1[k].to_numpy() for k in ("open", "high", "low", "close"))
        bars = [Bar(Hts[i], float(Ho[i]), float(Hh[i]), float(Hl[i]), float(Hc[i])) for i in range(len(Hts))]
        for t in tl:
            e = ms(t["entry_time"])
            buy = t["direction"] == "BUY"
            s = 1 if buy else -1
            entry, sl = t["entry_price"], t["stop_loss"]
            d = abs(entry - sl)
            cost = t["r_gross"] - t["r_net"]
            k0 = int(np.searchsorted(ts, e, side="left"))
            k_end = min(len(ts), k0 + 60 * 24 * 60)  # en çok 60 gün
            fav_hi = s * ((H if buy else L)[k0:k_end] - entry) / d
            adv_lo = s * ((L if buy else H)[k0:k_end] - entry) / d  # negatif = aleyhte
            cl = s * (C[k0:k_end] - entry) / d
            tsl = ts[k0:k_end]
            res: dict = {}
            i_b, r_b = bracket(fav_hi, adv_lo, 0)
            assert i_b is not None and r_b is not None, t["id"]
            res["BASE"] = r_b - cost
            if (r_b > 0) == (t["r_net"] > 0):
                match += 1
            runmax = np.maximum.accumulate(fav_hi)
            # zaman stopu
            for hh, mm in TS_GRID:
                j = int(np.searchsorted(tsl, e + hh * 3600_000, side="left"))
                if j >= len(tsl) or j >= i_b:
                    res[f"TS{hh}_{mm}"] = res["BASE"]
                elif runmax[j - 1] < mm:
                    res[f"TS{hh}_{mm}"] = float(cl[j - 1]) - cost
                else:
                    res[f"TS{hh}_{mm}"] = res["BASE"]
            # yapısal geçersizlik çıkışları: giriş anındaki kurulum
            nclosed = int(np.searchsorted(Hcl, e, side="right"))
            win = bars[max(0, nclosed - 100):nclosed]
            st = sr.find_setup(win, P)
            lv = {}
            if st is not None:
                lv["CHF"] = st.choch_level
                lv["FVGF"] = st.fvg_bottom if buy else st.fvg_top
            for name in ("CHF", "FVGF"):
                if name not in lv:
                    res[name] = res["BASE"]
                    continue
                level = lv[name]
                # giriş sonrası kapanan H1'ler
                j0 = int(np.searchsorted(Hcl, e, side="right"))
                ex = None
                for jj in range(j0, min(len(Hcl), j0 + 24 * 60)):
                    close_ms = Hcl[jj]
                    kk = int(np.searchsorted(tsl, close_ms, side="left"))  # bu H1 kapanışındaki M1 indeksi
                    if kk > i_b:
                        break
                    if (Hc[jj] < level) if buy else (Hc[jj] > level):
                        ex = (kk, s * (Hc[jj] - entry) / d)
                        break
                res[name] = (ex[1] - cost) if ex else res["BASE"]
            # BE @ +1.5R
            hit = np.nonzero(fav_hi >= 1.5)[0]
            if hit.size and hit[0] < i_b:
                j = hit[0] + 1
                i2, r2 = bracket(fav_hi, adv_lo, j, sl_r=0.0)
                res["BE15"] = (r2 if r2 is not None else 0.0) - cost
            else:
                res["BE15"] = res["BASE"]
            out[t["id"]] = res
        print(sym, "ok", flush=True)
    print("BASE yön eşleşmesi:", match, "/", len(trades))
    json.dump(out, open(f"/opt/data/cache/scratch/kosu{RUN}_exitsim.json", "w"))


if __name__ == "__main__":
    main()
