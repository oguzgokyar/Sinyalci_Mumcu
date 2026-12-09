"""Karar doğruluğu otopsisi — BASE koşu 18 (mevcut zincir, 2023-01 → 2026-07, 8346 işlem).

Her işlem için M1 yolundan (salt okuma, lookahead yok: girişte yalnızca kapanmış H1/H4 mumları kullanılır):
- atr: girişteki H1 ATR14 (kapanmış mumlar), sl_atr = stop mesafesi / ATR
- fwd_1h/4h/24h: yönlü getiri (ATR cinsinden) — çıkış geometrisinden bağımsız yön isabeti
- mfe/mae_24h: 24 saatte lehte/aleyhte en uç (R cinsinden)
- alternatif yön kararları aynı giriş anı + aynı SL/TP mesafesiyle M1'de simüle edilir:
  same (doğrulama), tsmom20 (20 gün momentum yönü), tsmom5, h4 (H4 yapı yönü, SMC v2 bias tanımı)
Çıktı: /opt/data/cache/scratch/acc/trades_feat.jsonl
"""
import importlib.util
import json
import sys
from bisect import bisect_right
from datetime import datetime, timedelta, timezone

import numpy as np

sys.path.insert(0, "/opt/data/Sinyalci_Mumcu")
from src.backtest.loader import load_mid
from src.backtest.registry import Registry
from src.common.types import OHLCVBar, TimeFrame

spec = importlib.util.spec_from_file_location("v2", "/opt/data/Sinyalci_Mumcu_smc2/src/smc/v2.py")
v2 = importlib.util.module_from_spec(spec); sys.modules["v2"] = v2; spec.loader.exec_module(v2)

UTC = timezone.utc
HOUR = 3_600_000
OUT = "/opt/data/cache/scratch/acc/trades_feat.jsonl"
MAX_HOLD_MIN = 60 * 24 * 30


def ms(iso):
    return int(datetime.fromisoformat(iso).timestamp() * 1000)


def sim(ts, h, l, c, k0, side, entry, dist):
    """İlk dokunuş: SL (önce) / TP 2R. Döner r_gross."""
    k1 = min(len(ts), k0 + MAX_HOLD_MIN)
    if side == "BUY":
        sl, tp = entry - dist, entry + 2 * dist
        hit_sl = np.nonzero(l[k0:k1] <= sl)[0]; hit_tp = np.nonzero(h[k0:k1] >= tp)[0]
    else:
        sl, tp = entry + dist, entry - 2 * dist
        hit_sl = np.nonzero(h[k0:k1] >= sl)[0]; hit_tp = np.nonzero(l[k0:k1] <= tp)[0]
    a = hit_sl[0] if hit_sl.size else None
    b = hit_tp[0] if hit_tp.size else None
    if a is None and b is None:
        sign = 1 if side == "BUY" else -1
        return (c[k1 - 1] - entry) * sign / dist
    if b is None or (a is not None and a <= b):
        return -1.0
    return 2.0


def main():
    trades = [t for t in Registry().get_run(18)["trades"] if t.get("status") == "CLOSED"]
    by = {}
    for t in trades:
        by.setdefault(t["symbol"], []).append(t)
    f = open(OUT, "w")
    for sym, tl in by.items():
        m1 = load_mid(sym, datetime(2022, 10, 1, tzinfo=UTC), datetime(2026, 8, 10, tzinfo=UTC)).sort("ts")
        ts = m1["ts"].dt.epoch("ms").to_numpy().astype(np.int64)
        o, h, l, c = (m1[k].to_numpy() for k in ("open", "high", "low", "close"))
        hour = (ts // HOUR) * HOUR
        hts, first = np.unique(hour, return_index=True)
        last = np.append(first[1:], len(ts)) - 1
        Ho, Hc = o[first], c[last]
        Hh, Hl = np.maximum.reduceat(h, first), np.minimum.reduceat(l, first)
        prev = np.concatenate([[Hc[0]], Hc[:-1]])
        tr = np.maximum(Hh - Hl, np.maximum(abs(Hh - prev), abs(Hl - prev)))
        atr = np.convolve(tr, np.ones(14) / 14, mode="full")[:len(tr)]
        # H4 (UTC kova) ve yapı kırılımları (önek eşdeğerliği testli → tüm seri bir kez)
        b4 = (hts // (4 * HOUR)) * 4 * HOUR
        k4, f4 = np.unique(b4, return_index=True)
        l4 = np.append(f4[1:], len(hts)) - 1
        H4 = [OHLCVBar.model_construct(symbol=sym, timeframe=TimeFrame.H4,
                                       timestamp=datetime.fromtimestamp(int(k4[j]) / 1000, UTC), open=float(Ho[f4[j]]),
                                       high=float(Hh[f4[j]:l4[j] + 1].max()), low=float(Hl[f4[j]:l4[j] + 1].min()),
                                       close=float(Hc[l4[j]]), volume=0.0) for j in range(len(k4))]
        brk = v2.structure(H4, 2)
        brk_idx = [b.idx for b in brk]
        for t in tl:
            te = ms(t["entry_time"])
            k0 = int(np.searchsorted(ts, te, side="left"))
            if k0 >= len(ts):
                continue
            ni = int(np.searchsorted(hts, te - HOUR, side="right")) - 1     # son kapanmış H1
            if ni < 500:
                continue
            a = float(atr[ni])
            entry, dist = t["entry_price"], abs(t["entry_price"] - t["stop_loss"])
            sign = 1 if t["direction"] == "BUY" else -1
            n4 = int(np.searchsorted(k4, te - 4 * HOUR, side="right"))   # kapanmış H4 sayısı
            j = bisect_right(brk_idx, n4 - 1) - 1
            h4 = None if j < 0 else ("BUY" if brk[j].direction == "BULL" else "SELL")
            mom = lambda n: "BUY" if Hc[ni] >= Hc[ni - n] else "SELL"
            fwd = {}
            for name, mins in (("1h", 60), ("4h", 240), ("24h", 1440)):
                kk = int(np.searchsorted(ts, te + mins * 60_000, side="left"))
                kk = min(kk, len(ts) - 1)
                fwd[name] = (c[kk] - entry) * sign / a
            k24 = int(np.searchsorted(ts, te + 1440 * 60_000, side="left"))
            seg_h, seg_l = h[k0:k24], l[k0:k24]
            mfe = ((seg_h.max() - entry) if sign > 0 else (entry - seg_l.min())) / dist if seg_h.size else 0.0
            mae = ((entry - seg_l.min()) if sign > 0 else (seg_h.max() - entry)) / dist if seg_h.size else 0.0
            cost = t["r_gross"] - t["r_net"]
            alt = {}
            for name, side in (("same", t["direction"]), ("tsmom20", mom(480)), ("tsmom5", mom(120)), ("h4", h4)):
                alt[name] = None if side is None else round(sim(ts, h, l, c, k0, side, entry, dist) - cost, 4)
            row = {"symbol": sym, "entry_time": t["entry_time"], "exit_time": t["exit_time"], "dir": t["direction"],
                   "r_net": t["r_net"], "r_gross": t["r_gross"], "cost": cost, "r_random": t.get("r_random"),
                   "r_flip": t.get("r_flip_sim"), "atr": a, "sl_atr": dist / a, "fwd": fwd, "mfe": mfe, "mae": mae,
                   "h4": h4, "tsmom20": mom(480), "tsmom5": mom(120), "alt": alt,
                   "atr_pct": float((atr[max(0, ni - 2000):ni + 1] < a).mean())}
            f.write(json.dumps(row) + "\n")
        f.flush()
        print(sym, len(tl), flush=True)
        del m1, ts, o, h, l, c


if __name__ == "__main__":
    main()
