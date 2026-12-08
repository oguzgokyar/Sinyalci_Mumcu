"""Koşu hattı ve A/B karşılaştırma.

K8 kabul kuralı (kullanıcı onaylı plan):
- performans/doğruluk: OOS eşleştirilmiş Δ beklenti (R/işlem) %95 GA alt sınırı > 0 VE
  walk-forward pencerelerinin ≥ %60'ında Δ > 0
- risk: Δ GA alt sınırı > −0,03R VE en büyük düşüş (R) iyileşir
"""
import copy
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional

import numpy as np

from src.backtest.eval import metrics, stats
from src.backtest.eval.baselines import attach_baselines

RISK_TOLERANCE_R = -0.03
WF_MIN_POSITIVE = 0.60


def apply_cost_mult(trades: List[Dict[str, Any]], mult: float) -> List[Dict[str, Any]]:
    out = copy.deepcopy(trades)
    for t in out:
        if t.get("r_gross") is not None and t.get("r_net") is not None:
            t["r_net"] = t["r_gross"] - (t["r_gross"] - t["r_net"]) * mult
    return out


def _vals(trades, key):
    closed = [t for t in trades if t.get("status") == "CLOSED" and t.get(key) is not None]
    return np.array([t[key] for t in closed], float), metrics.day_index(closed), closed


def summarize_run(trades: List[Dict[str, Any]], cost_mult: float = 1.0) -> Dict[str, Any]:
    tr = apply_cost_mult(trades, cost_mult) if cost_mult != 1.0 else trades
    net, gross = metrics.summarize(tr, "r_net"), metrics.summarize(tr, "r_gross")
    v, d, closed = _vals(tr, "r_net")
    out: Dict[str, Any] = {"net": net, "gross": gross}
    if v.size:
        lo, hi = stats.bootstrap_mean_ci(v, d, n_boot=2000, seed=1)
        out["net"]["ci_lo"], out["net"]["ci_hi"] = round(lo, 4), round(hi, 4)
    # P0.2: rastgele taban aynı giriş/çıkış anında aynı maliyeti öder → net↔net, brüt↔brüt karşılaştır
    rnd = [t for t in closed if t.get("r_random") is not None and t.get("r_gross") is not None]
    if rnd:
        dd = metrics.day_index(rnd)
        cost = np.array([t["r_gross"] - t["r_net"] for t in rnd], float)
        for key, strat, base in (("vs_random", np.array([t["r_net"] for t in rnd], float),
                                  np.array([t["r_random"] for t in rnd], float) - cost),
                                 ("vs_random_gross", np.array([t["r_gross"] for t in rnd], float),
                                  np.array([t["r_random"] for t in rnd], float))):
            res = stats.paired_day_delta(base, dd, strat, dd, n_boot=2000, seed=2)
            out[key] = {"delta": round(res["delta"], 4), "ci_lo": round(res["ci_lo"], 4),
                        "ci_hi": round(res["ci_hi"], 4), "random_expectancy": round(float(base.mean()), 4),
                        "basis": "net" if key == "vs_random" else "gross"}
    out["cost_sensitivity"] = {
        str(m): metrics.summarize(apply_cost_mult(trades, m), "r_net")["expectancy_r"] for m in (1.0, 1.5, 2.0)}
    return out


def verdict(delta: Dict[str, float], wf_positive_frac: Optional[float], kind: str,
            dd_a: Optional[float] = None, dd_b: Optional[float] = None) -> Dict[str, Any]:
    reasons: List[str] = []
    if kind == "risk":
        ok_exp = delta["ci_lo"] > RISK_TOLERANCE_R
        ok_dd = dd_a is not None and dd_b is not None and dd_b < dd_a
        if not ok_exp:
            reasons.append(f"beklenti anlamlı kötüleşiyor (GA alt {delta['ci_lo']:+.3f}R < {RISK_TOLERANCE_R}R)")
        if not ok_dd:
            reasons.append(f"en büyük düşüş iyileşmiyor ({dd_a} → {dd_b} R)")
        if ok_exp and ok_dd:
            return {"verdict": "kabul", "reasons": ["beklenti korunuyor, düşüş azalıyor"]}
        return {"verdict": "red" if delta["ci_hi"] < 0 else "belirsiz", "reasons": reasons}
    if delta["ci_hi"] < 0:
        return {"verdict": "red", "reasons": [f"GA tamamen sıfırın altında ({delta['ci_lo']:+.3f} … {delta['ci_hi']:+.3f}R)"]}
    if delta["ci_lo"] <= 0:
        reasons.append(f"GA sıfırı kesiyor ({delta['ci_lo']:+.3f} … {delta['ci_hi']:+.3f}R)")
    if wf_positive_frac is not None and wf_positive_frac < WF_MIN_POSITIVE:
        reasons.append(f"walk-forward pencerelerinin yalnızca %{100 * wf_positive_frac:.0f}'ında Δ > 0 (eşik %60)")
    if reasons:
        return {"verdict": "belirsiz", "reasons": reasons}
    return {"verdict": "kabul", "reasons": ["GA sıfırın üstünde ve dönemler arasında tutarlı"]}


def compare_trades(a: List[Dict[str, Any]], b: List[Dict[str, Any]], start: datetime, end: datetime,
                   kind: str = "performance", wf_months: int = 6) -> Dict[str, Any]:
    va, da, ca = _vals(a, "r_net")
    vb, db, cb = _vals(b, "r_net")
    delta = stats.paired_day_delta(va, da, vb, db, n_boot=2000, seed=11)
    wf = []
    for w0, w1 in stats.windows(start, end, months=wf_months):
        sel = lambda c: [t["r_net"] for t in c if w0.isoformat() <= t["entry_time"] < w1.isoformat()]
        ra, rb = sel(ca), sel(cb)
        d = (np.mean(rb) if rb else 0.0) - (np.mean(ra) if ra else 0.0)
        wf.append({"from": w0.date().isoformat(), "to": w1.date().isoformat(), "n_a": len(ra), "n_b": len(rb),
                   "delta": round(float(d), 4)})
    filled = [w for w in wf if w["n_a"] or w["n_b"]]
    frac = (sum(1 for w in filled if w["delta"] > 0) / len(filled)) if filled else None
    dd_a, dd_b = metrics.max_drawdown(va), metrics.max_drawdown(vb)
    v = verdict(delta, frac, kind, dd_a=round(dd_a, 3), dd_b=round(dd_b, 3))
    return {"delta": {k: (round(x, 4) if isinstance(x, float) else x) for k, x in delta.items()},
            "walkforward": wf, "wf_positive_frac": frac, "max_dd_a": round(dd_a, 3), "max_dd_b": round(dd_b, 3),
            "verdict": v, "kind": kind}


def trades_hash(trades: List[Dict[str, Any]]) -> str:
    """V8: koşu kimliğinden (id, uid) bağımsız sonuç parmak izi."""
    import hashlib
    import json
    keys = ("symbol", "direction", "entry_time", "entry_price", "stop_loss", "take_profit", "exit_time",
            "exit_price", "exit_reason", "pnl", "lot_size")
    rows = [[t.get(k) for k in keys] for t in sorted(trades, key=lambda t: (t["entry_time"], t["symbol"]))]
    return hashlib.sha256(json.dumps(rows, default=str).encode()).hexdigest()[:16]


def cadence_report(trades_by_cadence: Dict[Any, List[Dict[str, Any]]]) -> Dict[str, Any]:
    """V7: aynı spec farklı karar sıklıklarında; büyük fark = oluşan muma bağımlılık (bulgu)."""
    out = {}
    for cad, tr in trades_by_cadence.items():
        m = metrics.summarize(tr, "r_net")
        out[str(cad)] = {"n": m["n"], "expectancy_r": m["expectancy_r"], "total_r": m["total_r"],
                         "win_rate": m["win_rate"], "hash": trades_hash(tr)}
    return out


def month_chunks(start: datetime, end: datetime):
    """[start, end) aralığını takvim ayı sınırlarında böler (bellek: bir seferde ~1 ay M1)."""
    out, cur = [], start
    while cur < end:
        y, m = (cur.year + 1, 1) if cur.month == 12 else (cur.year, cur.month + 1)
        nxt = min(datetime(y, m, 1, tzinfo=cur.tzinfo), end)
        out.append((cur, nxt))
        cur = nxt
    return out


BASELINE_LOOKAHEAD_DAYS = 15  # tabanda SL/TP yolu için giriş sonrası yüklenecek veri


def attach_baselines_chunked(trades, symbols, loader) -> Dict[str, Any]:
    """Tabanları ay ay hesaplar: her ayın işlemleri için o ay + 15 gün M1 yüklenir."""
    by_month: Dict[str, list] = {}
    for t in trades:
        if t.get("status") == "CLOSED":
            by_month.setdefault(t["entry_time"][:7], []).append(t)
    agree = total = 0
    for ym, group in sorted(by_month.items()):
        y, m = int(ym[:4]), int(ym[5:7])
        a = datetime(y, m, 1, tzinfo=timezone.utc)
        b = month_chunks(a, a + timedelta(days=32))[0][1] + timedelta(days=BASELINE_LOOKAHEAD_DAYS)
        info = attach_baselines(loader(symbols, a, b, warmup_days=0), group)
        if info["n"]:
            agree += round(info["sim_agreement"] * info["n"])
            total += info["n"]
    return {"sim_agreement": round(agree / total, 4) if total else None, "n": total}


def run_spec(spec, market=None, registry=None, progress: Optional[Callable[[str], None]] = None,
             kv_base: Optional[Dict[str, str]] = None, scorer=None) -> Dict[str, Any]:
    """Tek koşu: kilit kontrolü → veri → canlı motorla geri oynatma → tabanlar → metrik → kayıt."""
    from src.backtest.loader import load_market
    from src.backtest.market_data.store import manifest_hash
    from src.backtest.registry import Registry
    from src.backtest.runner import BacktestRunner, RunConfig
    from src.backtest.spec import git_commit, live_kv_snapshot

    spec.check_holdout()
    say = progress or (lambda m: None)
    kv = {} if spec.frozen_kv else dict(kv_base if kv_base is not None else live_kv_snapshot())
    kv.update(spec.kv)
    cfg = RunConfig(symbols=spec.symbols, start=spec.start_dt(), end=spec.end_dt(), cadence_min=spec.cadence_min,
                    kv=kv, seed=spec.seed, include_forming=spec.include_forming)
    if market is not None:  # testler / küçük pencereler: hazır piyasa
        res = BacktestRunner(market, cfg, scorer=scorer).run()
        say("tabanlar")
        sim = attach_baselines(market, res.trades)
    else:
        chunks = month_chunks(spec.start_dt(), spec.end_dt())
        total = len(chunks)

        def loader_for(i, c0, c1):
            def _load():
                say(f"geri oynatma {i + 1}/{total} ({c0.date()} → {c1.date()})")
                return load_market(spec.symbols, c0, c1)
            return _load

        res = BacktestRunner(None, cfg, scorer=scorer).run(
            chunks=[(loader_for(i, c0, c1), c0, c1) for i, (c0, c1) in enumerate(chunks)])
        say("tabanlar")
        sim = attach_baselines_chunked(res.trades, spec.symbols, load_market)
    summary = summarize_run(res.trades, cost_mult=spec.cost_mult)
    blocked_counts: Dict[str, int] = {}
    for b in res.blocked:
        blocked_counts[b["reason"]] = blocked_counts.get(b["reason"], 0) + 1
    summary.update({"accounting": res.accounting, "trades_hash": trades_hash(res.trades), "cycles": res.cycles, "blocked_counts": blocked_counts, "sim_check": sim,
                    "signals": len(res.signals), "news_filter": res.config.get("news")})
    reg = registry or Registry()
    rid = reg.save_run(spec, summary, res.trades, res.blocked, git_commit=git_commit(),
                       data_hash=manifest_hash(), extra={"kv": kv})
    say("bitti")
    return {"run_id": rid, "summary": summary, "trades": res.trades, "blocked": res.blocked}
