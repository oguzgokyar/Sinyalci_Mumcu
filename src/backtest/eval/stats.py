"""İstatistik: takvim günü bloklu bootstrap, eşleştirilmiş A/B, walk-forward pencereleri, BH, DSR, PBO/CSCV."""
import math
from datetime import datetime
from itertools import combinations
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from scipy import stats as sst


def bootstrap_mean_ci(values, days, n_boot: int = 2000, seed: int = 0, alpha: float = 0.05) -> Tuple[float, float]:
    """İşlem başı ortalama için %95 GA; yeniden örnekleme birimi takvim günüdür (kümelenmeye dayanıklı)."""
    v, d = np.asarray(values, float), np.asarray(days)
    if v.size == 0:
        return (float("nan"), float("nan"))
    uniq, inv = np.unique(d, return_inverse=True)
    sums = np.bincount(inv, weights=v, minlength=uniq.size)
    cnts = np.bincount(inv, minlength=uniq.size).astype(float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, uniq.size, size=(n_boot, uniq.size))
    means = sums[idx].sum(1) / np.maximum(cnts[idx].sum(1), 1)
    return float(np.quantile(means, alpha / 2)), float(np.quantile(means, 1 - alpha / 2))


def paired_day_delta(a_vals, a_days, b_vals, b_days, n_boot: int = 2000, seed: int = 0,
                     alpha: float = 0.05) -> Dict[str, float]:
    """Δ = beklenti(B) − beklenti(A); iki kol aynı takvim günü örneklemiyle yeniden örneklenir."""
    a, ad, b, bd = (np.asarray(x) for x in (a_vals, a_days, b_vals, b_days))
    uniq = np.unique(np.concatenate([ad, bd]))
    pos = {d: i for i, d in enumerate(uniq)}
    ai, bi = np.array([pos[x] for x in ad], int), np.array([pos[x] for x in bd], int)
    k = uniq.size
    a_s, a_c = np.bincount(ai, weights=a.astype(float), minlength=k), np.bincount(ai, minlength=k).astype(float)
    b_s, b_c = np.bincount(bi, weights=b.astype(float), minlength=k), np.bincount(bi, minlength=k).astype(float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, k, size=(n_boot, k))
    da = a_s[idx].sum(1) / np.maximum(a_c[idx].sum(1), 1)
    db = b_s[idx].sum(1) / np.maximum(b_c[idx].sum(1), 1)
    deltas = db - da
    delta = (b.mean() if b.size else 0.0) - (a.mean() if a.size else 0.0)
    # günlük toplam R farkı (filtre işlem sayısını azalttığında toplam etkiyi de göster)
    daily_total_delta = float((b_s.sum() - a_s.sum()) / k) if k else 0.0
    return {"delta": float(delta), "ci_lo": float(np.quantile(deltas, alpha / 2)),
            "ci_hi": float(np.quantile(deltas, 1 - alpha / 2)), "days": int(k), "n_a": int(a.size), "n_b": int(b.size),
            "daily_total_delta_r": round(daily_total_delta, 5),
            "p_le_zero": float((deltas <= 0).mean())}


def windows(start: datetime, end: datetime, months: int = 6) -> List[Tuple[datetime, datetime]]:
    out, cur = [], start
    while cur < end:
        y, m = cur.year, cur.month + months
        y, m = y + (m - 1) // 12, (m - 1) % 12 + 1
        nxt = min(cur.replace(year=y, month=m), end)
        out.append((cur, nxt))
        cur = nxt
    return out


def benjamini_hochberg(pvals: Sequence[float], alpha: float = 0.05) -> List[bool]:
    p = np.asarray(pvals, float)
    m = p.size
    order = np.argsort(p)
    thresh = alpha * (np.arange(1, m + 1) / m)
    passed = p[order] <= thresh
    kmax = np.max(np.nonzero(passed)[0]) + 1 if passed.any() else 0
    rej = np.zeros(m, bool)
    rej[order[:kmax]] = True
    return rej.tolist()


def deflated_sharpe(returns, n_trials: int, sr_var: float) -> float:
    """Bailey & López de Prado (2014) DSR: denenen varyant sayısı ve dağılım şekline göre düzeltilmiş olasılık."""
    r = np.asarray(returns, float)
    n = r.size
    if n < 3 or r.std(ddof=1) == 0:
        return float("nan")
    sr = r.mean() / r.std(ddof=1)
    skew, kurt = float(sst.skew(r)), float(sst.kurtosis(r, fisher=False))
    emc = 0.5772156649
    if n_trials > 1:
        z1, z2 = sst.norm.ppf(1 - 1 / n_trials), sst.norm.ppf(1 - 1 / (n_trials * math.e))
        sr0 = math.sqrt(sr_var) * ((1 - emc) * z1 + emc * z2)
    else:
        sr0 = 0.0
    denom = math.sqrt(max(1e-12, 1 - skew * sr + (kurt - 1) / 4 * sr ** 2))
    return float(sst.norm.cdf((sr - sr0) * math.sqrt(n - 1) / denom))


def pbo_cscv(perf: np.ndarray, n_splits: int = 16) -> float:
    """CSCV ile aşırı uydurma olasılığı. perf: (T zaman bloğu × N konfig) performans matrisi."""
    T, N = perf.shape
    s = min(n_splits, T - T % 2)
    blocks = np.array_split(np.arange(T), s)
    logits = []
    for comb in combinations(range(s), s // 2):
        is_idx = np.concatenate([blocks[i] for i in comb])
        oos_idx = np.concatenate([blocks[i] for i in range(s) if i not in comb])
        is_perf, oos_perf = perf[is_idx].mean(0), perf[oos_idx].mean(0)
        best = int(np.argmax(is_perf))
        rank = (sst.rankdata(oos_perf)[best]) / (N + 1)
        logits.append(math.log(rank / (1 - rank)))
    return float(np.mean(np.array(logits) <= 0))
