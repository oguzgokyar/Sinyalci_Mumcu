"""M1 veri kalitesi: hafta içi boşluk, yinelenen damga, uç sıçrama.

Normal kapanışlar boşluk sayılmaz: hafta sonu (Cuma 20:55 → Pazar 22:05 UTC) ve günlük
rollover/bakım arası (20:55–22:05 UTC; XAU ve endekslerde her gün).
"""
from datetime import datetime, time, timedelta

import polars as pl

GAP_MIN = 10


def _in_normal_closure(t: datetime) -> bool:
    wd, tt = t.weekday(), t.time()
    if wd == 5:
        return True
    if wd == 4 and tt >= time(20, 55):
        return True
    if wd == 6 and tt < time(22, 5):
        return True
    return time(20, 55) <= tt < time(22, 5)


def report(df: pl.DataFrame) -> dict:
    if df.is_empty():
        return {"rows": 0, "weekday_gaps": 0, "max_gap_min": 0, "duplicates": 0, "spikes": 0, "gap_list": []}
    dups = df.height - df["ts"].n_unique()
    d = df.unique(subset="ts", keep="first").sort("ts")
    ts = d["ts"].to_list()
    gaps = []
    for a, b in zip(ts, ts[1:]):
        mins = (b - a).total_seconds() / 60
        if mins > GAP_MIN:
            mid = a + (b - a) / 2
            if not (_in_normal_closure(a + timedelta(minutes=1)) and _in_normal_closure(b - timedelta(minutes=1))) \
                    and not _in_normal_closure(mid):
                gaps.append((a.isoformat(), b.isoformat(), int(mins)))
    rets = d["close"].diff().abs().drop_nulls()
    med = float(rets.median() or 0)
    spikes = int((rets > 50 * med).sum()) if med > 0 else 0
    return {"rows": d.height, "weekday_gaps": len(gaps), "max_gap_min": max((g[2] for g in gaps), default=0),
            "duplicates": int(dups), "spikes": spikes, "gap_list": gaps[:50]}
