"""Koşu #53 (E19/A, canlı motor kontrolü; XAU/GBP/NAS; 2023-01 -> 2026-08) — işlem başına özellik çıkarımı.

Salt okunur. Her işlem için:
  * GİRİŞ ANINDA bilinen özellikler (lookahead yok): kurulum geometrisi find_setup ile yeniden üretilir
    (kapanmış H1, close_ts <= giriş), SL eşleşmesi kontrol edilir.
  * İŞLEM SONRASI yol (M1): MFE/MAE, +1R zamanı, SL anına yakın HIGH haber, hafta sonu boşluğu.
Çıktı: /opt/data/cache/scratch/kosu53_feat.json
"""
import json
import os
import sys
from collections import namedtuple
from datetime import datetime, timedelta, timezone

import numpy as np

ROOT = "/opt/data/Sinyalci_Mumcu"
sys.path.insert(0, ROOT)
from src.backtest.loader import load_mid  # noqa: E402
from src.backtest.registry import Registry  # noqa: E402
from src.backtest.market_data.resample import resample  # noqa: E402
from src.backtest.event_context.store import events_for  # noqa: E402
from src.smc import sweep_reversal as sr  # noqa: E402
from src.smc import sweep_anatomy as sa  # noqa: E402

UTC = timezone.utc
RUN = int(os.environ.get("RUN", 53))
OUT = f"/opt/data/cache/scratch/kosu{RUN}_feat.json"
Bar = namedtuple("Bar", "timestamp open high low close")


def ms(iso):
    return int(datetime.fromisoformat(iso).timestamp() * 1000)


def main():
    run = Registry().get_run(RUN)
    assert run is not None
    kv = {**(run.get("extra") or {}).get("kv", {}), **(run["spec"].get("kv") or {})}
    cfg = json.loads(kv["chain_experiment_config"])
    P = sr.Params(r_min_atr=cfg["r_min_atr"], r_max_atr=cfg["r_max_atr"])
    trades = sorted([t for t in run["trades"] if t.get("status") == "CLOSED"], key=lambda t: t["entry_time"])
    by = {}
    for t in trades:
        by.setdefault(t["symbol"], []).append(t)

    rows = []
    for sym, tl in by.items():
        m1 = load_mid(sym, datetime(2022, 10, 1, tzinfo=UTC), datetime(2026, 8, 20, tzinfo=UTC)).sort("ts")
        ts = m1["ts"].dt.epoch("ms").to_numpy().astype(np.int64)
        h, l, c = (m1[k].to_numpy() for k in ("high", "low", "close"))
        h1 = resample(m1.select("ts", "open", "high", "low", "close", "volume"), 60)
        H_ts = h1["ts"].to_list()
        H_close_ms = h1["close_ts"].dt.epoch("ms").to_numpy().astype(np.int64)
        Ho, Hh, Hl, Hc = (h1[k].to_numpy() for k in ("open", "high", "low", "close"))
        allbars = [Bar(H_ts[i], float(Ho[i]), float(Hh[i]), float(Hl[i]), float(Hc[i])) for i in range(len(H_ts))]
        # H4 (UTC kovaları) yapı/trend için
        h4 = resample(m1.select("ts", "open", "high", "low", "close", "volume"), 240)
        H4_close_ms = h4["close_ts"].dt.epoch("ms").to_numpy().astype(np.int64)
        H4c = h4["close"].to_numpy()

        for t in tl:
            e, x = ms(t["entry_time"]), ms(t["exit_time"])
            buy = t["direction"] == "BUY"
            s = 1 if buy else -1
            entry, sl, tp = t["entry_price"], t["stop_loss"], t["take_profit"]
            dist = abs(entry - sl)
            # ---- giriş anı: kapanmış H1 mumları
            nclosed = int(np.searchsorted(H_close_ms, e, side="right"))
            win = allbars[max(0, nclosed - 100):nclosed]
            setup = sr.find_setup(win, P)
            geo = sa.extract_sweep_geometry(win, P, "confirm", live_price=entry, symbol=sym) if setup else None
            atrs = sr.atr(win, 14)
            atr_now = atrs[-1]
            atr_med = float(np.median(atrs[-100:]))
            sl_match = bool(setup and abs(setup.sl - sl) <= 0.02 * atr_now and
                            (setup.direction == "BULL") == buy)
            # trend: son 50 H1 kapanış SMA ve eğim; H4 SMA20
            closes = np.array([b.close for b in win])
            sma50 = closes[-50:].mean()
            trend_h1 = s * (entry - sma50) / atr_now
            slope = s * (closes[-1] - closes[-25]) / atr_now  # 24 saatlik yönlü hareket (ATR)
            n4 = int(np.searchsorted(H4_close_ms, e, side="right"))
            sma4 = H4c[max(0, n4 - 20):n4].mean()
            trend_h4 = s * (entry - sma4) / atr_now
            # 24 saat aralık konumu (BUY için dipte olmak iyi mi?)
            hi24 = max(b.high for b in win[-24:]); lo24 = min(b.low for b in win[-24:])
            pos24 = (entry - lo24) / (hi24 - lo24) if hi24 > lo24 else 0.5
            pos24_dir = pos24 if buy else 1 - pos24  # 1 = yön tarafında uca yakın (kovalama)
            # verimlilik oranı (son 24 H1)
            er = abs(closes[-1] - closes[-25]) / max(1e-12, np.abs(np.diff(closes[-25:])).sum())
            # CHoCH mumu gövdesi / ATR (displacement)
            if setup:
                cb = win[setup.choch_idx]
                choch_body = abs(cb.close - cb.open) / atr_now
                acc = sum(1 for j in range(setup.sweep_idx + 1, setup.choch_idx)
                          if (win[j].close < geo["swept_level"] if buy else win[j].close > geo["swept_level"]))
                hours_since_choch = (e - (int(win[setup.choch_idx].timestamp.timestamp() * 1000) + 3600_000)) / 3600_000
            else:
                choch_body = acc = hours_since_choch = None
            barrier = geo.get("barrier") if geo else None
            barrier_r = (barrier["distance"] / dist) if barrier else None
            # haber: girişten önceki 2 saat / sonraki 4 saat / tutma boyunca HIGH
            ev = events_for(sym, datetime.fromtimestamp(e / 1000 - 6 * 3600, UTC),
                            datetime.fromtimestamp(x / 1000 + 3600, UTC), impacts=["HIGH"])
            ev_ts = np.array(sorted({int(v.scheduled_ts) * 1000 for v in ev}), dtype=np.int64)
            news_pre2 = int(((ev_ts >= e - 2 * 3600_000) & (ev_ts < e)).sum())
            news_next4 = int(((ev_ts >= e) & (ev_ts < e + 4 * 3600_000)).sum())
            news_hold = int(((ev_ts >= e) & (ev_ts <= x)).sum())
            news_at_exit = bool(((ev_ts >= x - 30 * 60_000) & (ev_ts <= x + 5 * 60_000)).any())
            # ---- M1 yolu
            k0 = int(np.searchsorted(ts, e, side="left")); k1 = int(np.searchsorted(ts, x, side="right"))
            fav = s * ((h if buy else l)[k0:k1] - entry) / dist
            adv = s * (entry - (l if buy else h)[k0:k1]) / dist
            mfe, mae = float(fav.max()), float(adv.max())
            i1 = np.nonzero(fav >= 1.0)[0]
            ipk = int(fav.argmax())
            # MFE'ye ulaşmadan önceki en derin geri çekilme
            mae_before_peak = float(adv[:ipk + 1].max())
            # tutma süresinde hafta sonu var mı, çıkış gap ile mi (çıkış mumunda açılış SL ötesinde)
            ent_dt = datetime.fromtimestamp(e / 1000, UTC); ex_dt = datetime.fromtimestamp(x / 1000, UTC)
            weekend = any((ent_dt + timedelta(days=d)).weekday() == 5 for d in range((ex_dt - ent_dt).days + 2)
                          if ent_dt + timedelta(days=d) <= ex_dt + timedelta(days=1))
            gap_exit = False
            if t["exit_reason"] == "SL_HIT" and k1 - 1 >= 1:
                prev_gap = (ts[k1 - 1] - ts[k1 - 2]) > 30 * 60_000
                gap_exit = bool(prev_gap)
            # ilk 3 saatte ters gidiş (anında red)
            k3 = int(np.searchsorted(ts, e + 3 * 3600_000, side="right"))
            mae3 = float((s * (entry - (l if buy else h)[k0:max(k0 + 1, min(k3, k1))]) / dist).max())
            mfe3 = float((s * ((h if buy else l)[k0:max(k0 + 1, min(k3, k1))] - entry) / dist).max())
            rows.append({
                "id": t["id"], "uid": t["signal_uid"], "sym": sym, "dir": t["direction"], "entry": t["entry_time"],
                "exit": t["exit_time"], "year": ent_dt.year, "hour": ent_dt.hour, "minute": ent_dt.minute,
                "wd": ent_dt.weekday(), "r": t["r_net"], "reason": t["exit_reason"], "r_random": t.get("r_random"),
                "r_flip": t.get("r_flip_sim"), "hold_h": (x - e) / 3600_000, "sl_match": sl_match,
                # giriş özellikleri
                "sl_atr": dist / atr_now, "atr_regime": atr_now / atr_med, "trend_h1": trend_h1, "trend_h4": trend_h4,
                "slope24": slope, "pos24_dir": pos24_dir, "er24": er,
                "chase_atr": geo["chase_atr"] if geo else None, "fvg_gap_atr": geo["fvg_gap_atr"] if geo else None,
                "sweep_depth_atr": geo["sweep_depth_atr"] if geo else None,
                "bars_to_choch": geo["bars_to_choch"] if geo else None, "choch_body_atr": choch_body,
                "acceptance": acc, "h_since_choch": hours_since_choch, "barrier_r": barrier_r,
                "news_pre2": news_pre2, "news_next4": news_next4,
                "spread_r": (t.get("entry_spread") or 0) / dist,
                # yol özellikleri (yalnız teşhis; filtre olarak KULLANILMAZ)
                "mfe": mfe, "mae": mae, "mae_before_peak": mae_before_peak, "t1_h": float(i1[0]) / 60 if i1.size else None,
                "mfe3": mfe3, "mae3": mae3, "news_hold": news_hold, "news_at_exit": news_at_exit,
                "weekend": weekend, "gap_exit": gap_exit,
            })
        print(sym, len(tl), "ok", flush=True)

    # portföy: girişte açık pozisyon sayısı ve aynı USD yönü
    rows.sort(key=lambda r: r["entry"])
    usd_sign = {"XAUUSD": -1, "GBPUSD": -1, "NAS100": -1}  # BUY = USD short (risk-on/anti-USD)
    for r in rows:
        e = ms(r["entry"])
        op = [q for q in rows if ms(q["entry"]) < e <= ms(q["exit"]) and q["id"] != r["id"]]
        r["open_n"] = len(op)
        my = usd_sign[r["sym"]] * (1 if r["dir"] == "BUY" else -1)
        r["same_usd_open"] = sum(1 for q in op if usd_sign[q["sym"]] * (1 if q["dir"] == "BUY" else -1) == my)
        prev = [q for q in rows if q["sym"] == r["sym"] and ms(q["exit"]) <= e]
        r["prev_sym_loss"] = (prev[-1]["r"] < 0) if prev else None
        r["h_since_prev_sym"] = (e - ms(prev[-1]["exit"])) / 3600_000 if prev else None
    json.dump(rows, open(OUT, "w"), default=str)
    print("yazıldı", OUT, len(rows), "SL eşleşme", sum(r["sl_match"] for r in rows))


if __name__ == "__main__":
    main()
