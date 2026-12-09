"""Saatlik / seans / gün kırılımları ve zarar-saati blok taraması.

Saklı koşu işlemlerinden hesaplanır (motor yeniden çalışmaz). Saat = GİRİŞ (karar) anı.
Motor UTC çalışır; `tz="tsi"` yalnız saat tablosunun etiketini +3 kaydırır (Türkiye yaz saati uygulamaz).
Seans, gün ve blok taraması her zaman UTC'dir.

İstatistik: takvim günü bloklu bootstrap (`stats.bootstrap_mean_ci`), çoklu test için Benjamini–Hochberg.
Sonradan seçilen saat bir hipotezdir; ön kayıtlı deney (E22) ve kilitli dönem olmadan karar değildir.
"""
from collections import defaultdict
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Sequence

import numpy as np

from src.backtest.eval import stats

TZ_OFFSETS = {"utc": 0, "tsi": 3}
DEFAULT_SPLIT = "2025-01-01"
SESSIONS = (("Asya 00–06", 0, 6), ("Londra 06–11", 6, 11), ("Londra-NY 11–16", 11, 16), ("Geç 16–24", 16, 24))
WEEKDAYS = ("Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz")
N_BOOT = 2000


def _entry_dt(t: Dict[str, Any]) -> datetime:
    return datetime.fromisoformat(t["entry_time"])


def hour_of(t: Dict[str, Any], tz: str = "utc") -> int:
    if tz not in TZ_OFFSETS:
        raise ValueError(f"tz: {', '.join(TZ_OFFSETS)}")
    return (_entry_dt(t).hour + TZ_OFFSETS[tz]) % 24


def _closed(trades: Sequence[Dict[str, Any]], cost_mult: float = 1.0) -> List[Dict[str, Any]]:
    out = []
    for t in trades:
        if t.get("status") != "CLOSED" or t.get("r_net") is None or not t.get("entry_time"):
            continue
        r = float(t["r_net"])
        if not np.isfinite(r):
            continue
        cost = (float(t["r_gross"]) - r) if t.get("r_gross") is not None else 0.0
        if cost_mult != 1.0:
            r = r + cost - cost * cost_mult
            cost = cost * cost_mult
        out.append({**t, "_r": r, "_cost": cost})
    return out


def _day(t: Dict[str, Any]) -> int:
    return int(_entry_dt(t).timestamp() // 86400)


def _cell(rows: List[Dict[str, Any]], split: str, seed: int = 1) -> Dict[str, Any]:
    n = len(rows)
    if n == 0:
        return {"n": 0, "win_rate": None, "expectancy_r": None, "total_r": 0.0, "ci_lo": None, "ci_hi": None,
                "days": 0, "n_discovery": 0, "e_discovery": None, "n_validation": 0, "e_validation": None,
                "vs_random": None}
    rs = np.array([r["_r"] for r in rows], float)
    days = np.array([_day(r) for r in rows])
    lo, hi = stats.bootstrap_mean_ci(rs, days, n_boot=N_BOOT, seed=seed)
    disc = [r["_r"] for r in rows if r["entry_time"] < split]
    val = [r["_r"] for r in rows if r["entry_time"] >= split]
    rnd = [r["_r"] - (float(r["r_random"]) - r["_cost"]) for r in rows if r.get("r_random") is not None]
    return {"n": n, "win_rate": round(100.0 * float((rs > 0).mean()), 2), "expectancy_r": round(float(rs.mean()), 4),
            "total_r": round(float(rs.sum()), 4), "ci_lo": round(lo, 4), "ci_hi": round(hi, 4),
            "days": int(np.unique(days).size),
            "n_discovery": len(disc), "e_discovery": round(float(np.mean(disc)), 4) if disc else None,
            "n_validation": len(val), "e_validation": round(float(np.mean(val)), 4) if val else None,
            "vs_random": round(float(np.mean(rnd)), 4) if rnd else None}


def _group(rows, keys: Sequence[str], keyf: Callable[[Dict[str, Any]], Optional[str]], split: str):
    g: Dict[str, list] = defaultdict(list)
    for r in rows:
        k = keyf(r)
        if k is not None:
            g[k].append(r)
    return {k: _cell(g.get(k, []), split) for k in keys}


def hourly_table(trades, tz: str = "utc", split: str = DEFAULT_SPLIT, cost_mult: float = 1.0) -> Dict[str, Any]:
    rows = _closed(trades, cost_mult)
    keys = [f"{h:02d}" for h in range(24)]
    return {"tz": tz, "split": split, "n_total": len(rows),
            "hours": _group(rows, keys, lambda r: f"{hour_of(r, tz):02d}", split)}


def _session_of(h: int) -> str:
    return next(name for name, a, b in SESSIONS if a <= h < b)


def session_table(trades, split: str = DEFAULT_SPLIT, cost_mult: float = 1.0) -> Dict[str, Any]:
    rows = _closed(trades, cost_mult)
    return _group(rows, [s[0] for s in SESSIONS], lambda r: _session_of(_entry_dt(r).hour), split)


def weekday_table(trades, split: str = DEFAULT_SPLIT, cost_mult: float = 1.0) -> Dict[str, Any]:
    rows = _closed(trades, cost_mult)
    present = {WEEKDAYS[_entry_dt(r).weekday()] for r in rows}
    keys = [w for w in WEEKDAYS[:5]] + [w for w in WEEKDAYS[5:] if w in present]
    return _group(rows, keys, lambda r: WEEKDAYS[_entry_dt(r).weekday()], split)


def _p_neg(rs: np.ndarray, days: np.ndarray, seed: int) -> float:
    """Tek yönlü bootstrap p: P(ortalama >= 0) — küçükse blok gerçekten negatif."""
    uniq, inv = np.unique(days, return_inverse=True)
    sums = np.bincount(inv, weights=rs, minlength=uniq.size)
    cnts = np.bincount(inv, minlength=uniq.size).astype(float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, uniq.size, size=(N_BOOT, uniq.size))
    means = sums[idx].sum(1) / np.maximum(cnts[idx].sum(1), 1)
    return float((means >= 0).mean())


def block_scan(trades, min_len: int = 1, max_len: int = 6, min_n: int = 20, split: str = DEFAULT_SPLIT,
               cost_mult: float = 1.0, alpha: float = 0.05) -> Dict[str, Any]:
    """Bitişik [start, start+length) UTC saat bloklarını (gece yarısını sarar) tarar.

    Döner: bakılan hücre sayısı, min_n'i geçen hücre sayısı ve yalnız İKİ YARIDA DA negatif olan bloklar
    (en kötü önce). BH düzeltmesi min_n'i geçen tüm hücreler üzerinde yapılır."""
    rows = _closed(trades, cost_mult)
    hours = np.array([_entry_dt(r).hour for r in rows], int)
    rs = np.array([r["_r"] for r in rows], float)
    days = np.array([_day(r) for r in rows])
    disc = np.array([r["entry_time"] < split for r in rows], bool)
    cells = []
    tested = 0
    for length in range(min_len, max_len + 1):
        for start in range(24):
            tested += 1
            hs = [(start + i) % 24 for i in range(length)]
            m = np.isin(hours, hs) if rows else np.zeros(0, bool)
            n = int(m.sum())
            if n < min_n:
                continue
            ed = float(rs[m & disc].mean()) if (m & disc).any() else None
            ev = float(rs[m & ~disc].mean()) if (m & ~disc).any() else None
            cells.append({"start": start, "end": (start + length) % 24, "length": length, "hours": hs, "n": n,
                          "expectancy_r": round(float(rs[m].mean()), 4), "total_r": round(float(rs[m].sum()), 4),
                          "e_discovery": None if ed is None else round(ed, 4),
                          "e_validation": None if ev is None else round(ev, 4),
                          "both_halves_negative": bool(ed is not None and ev is not None and ed < 0 and ev < 0),
                          "p_neg": round(_p_neg(rs[m], days[m], seed=start * 10 + length), 4)})
    if cells:
        rej = stats.benjamini_hochberg([c["p_neg"] for c in cells], alpha=alpha)
        for c, ok in zip(cells, rej):
            c["bh_significant"] = bool(ok)
    blocks = sorted((c for c in cells if c["both_halves_negative"]), key=lambda c: c["expectancy_r"])
    return {"tz": "utc", "split": split, "min_n": min_n, "min_len": min_len, "max_len": max_len,
            "cells_tested": tested, "cells_eligible": len(cells),
            "bh_significant_count": sum(1 for c in cells if c.get("bh_significant")),
            "blocks": blocks}


def hourly_delta(a_trades, b_trades, tz: str = "utc", cost_mult_a: float = 1.0,
                 cost_mult_b: float = 1.0) -> Dict[str, Dict[str, Any]]:
    a, b = _closed(a_trades, cost_mult_a), _closed(b_trades, cost_mult_b)
    out = {}
    for h in range(24):
        ra = [r["_r"] for r in a if hour_of(r, tz) == h]
        rb = [r["_r"] for r in b if hour_of(r, tz) == h]
        ea = float(np.mean(ra)) if ra else None
        eb = float(np.mean(rb)) if rb else None
        out[f"{h:02d}"] = {"n_a": len(ra), "n_b": len(rb),
                           "e_a": None if ea is None else round(ea, 4), "e_b": None if eb is None else round(eb, 4),
                           "total_a": round(float(sum(ra)), 4), "total_b": round(float(sum(rb)), 4),
                           "delta": None if (ea is None or eb is None) else round(eb - ea, 4)}
    return out


def build_report(trades, tz: str = "utc", split: str = DEFAULT_SPLIT, cost_mult: float = 1.0) -> Dict[str, Any]:
    tab = hourly_table(trades, tz=tz, split=split, cost_mult=cost_mult)
    return {**tab,
            "sessions": session_table(trades, split=split, cost_mult=cost_mult),
            "weekdays": weekday_table(trades, split=split, cost_mult=cost_mult),
            "scan": block_scan(trades, split=split, cost_mult=cost_mult)}
