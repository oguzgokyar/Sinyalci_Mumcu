"""Yeni bir Lab koşusunu kayıtlı BASE koşusu (varsayılan Run 18) ile yeniden koşmadan kıyaslar."""
import argparse
import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.backtest.pipeline import compare_trades, summarize_run  # noqa: E402
from src.backtest.registry import Registry  # noqa: E402


def _brk(tr, key_fn):
    g = defaultdict(list)
    for t in tr:
        if t.get("status") == "CLOSED" and t.get("r_net") is not None:
            g[key_fn(t)].append(t["r_net"])
    return {k: {"n": len(v), "exp": round(float(np.mean(v)), 4), "tot": round(float(sum(v)), 2)}
            for k, v in sorted(g.items())}


def compare_against_base(b_run_id: int, base_run_id: int = 18, kind: str = "performance",
                         code: str = "", save: bool = False):
    reg = Registry()
    ra = reg.get_run(base_run_id)
    rb = reg.get_run(b_run_id)
    if ra is None or rb is None:
        raise SystemExit(f"koşu bulunamadı: A={base_run_id} B={b_run_id}")

    sb_spec = rb["spec"]
    s_dt = datetime.fromisoformat(sb_spec["start"]).replace(tzinfo=timezone.utc)
    e_dt = datetime.fromisoformat(sb_spec["end"]).replace(tzinfo=timezone.utc)
    syms = {s.upper() for s in sb_spec.get("symbols") or []}

    a_trades = [
        t for t in ra["trades"]
        if s_dt.isoformat() <= t["entry_time"] < e_dt.isoformat()
        and (not syms or t["symbol"].upper() in syms)
    ]
    b_trades = rb["trades"]
    cmp = compare_trades(a_trades, b_trades, s_dt, e_dt, kind=kind)
    sa = summarize_run(a_trades, cost_mult=float(sb_spec.get("cost_mult", 1.0)))
    sb = rb["metrics"]

    vs_rnd = sb.get("vs_random") or {}
    cost2 = (sb.get("cost_sensitivity") or {}).get("2.0")
    k8_ok = cmp["verdict"]["verdict"] == "kabul"
    g2_ok = bool(vs_rnd.get("ci_lo") is not None and vs_rnd["ci_lo"] > 0 and cost2 is not None and cost2 > 0)

    out = {
        "code": code or sb_spec["name"],
        "window": [sb_spec["start"], sb_spec["end"]],
        "cadence_min": sb_spec.get("cadence_min"),
        "base_run_id": base_run_id,
        "b_run_id": b_run_id,
        "A": {
            "n": sa["net"]["n"],
            "expectancy_r": sa["net"]["expectancy_r"],
            "ci": [sa["net"].get("ci_lo"), sa["net"].get("ci_hi")],
            "total_r": sa["net"]["total_r"],
            "max_dd_r": sa["net"]["max_dd_r"],
            "win_rate": sa["net"]["win_rate"],
            "vs_random": sa.get("vs_random"),
        },
        "B": {
            "n": sb["net"]["n"],
            "expectancy_r": sb["net"]["expectancy_r"],
            "ci": [sb["net"].get("ci_lo"), sb["net"].get("ci_hi")],
            "total_r": sb["net"]["total_r"],
            "max_dd_r": sb["net"]["max_dd_r"],
            "win_rate": sb["net"]["win_rate"],
            "pnl_usd": sb["net"].get("pnl_usd"),
            "vs_random": vs_rnd,
            "cost_sensitivity": sb.get("cost_sensitivity"),
            "accounting_ok": (sb.get("accounting") or {}).get("ok"),
            "sim_check": sb.get("sim_check"),
            "blocked_counts": sb.get("blocked_counts"),
            "by_symbol": _brk(b_trades, lambda t: t["symbol"]),
            "by_year": _brk(b_trades, lambda t: t["entry_time"][:4]),
        },
        "cmp": cmp,
        "gates": {"K8_vs_base": k8_ok, "G2_vs_random_and_cost2x": g2_ok, "PASS": bool(k8_ok and g2_ok)},
    }
    if save and code:
        trials_total = reg.trial_count_total() + 1
        reg.upsert_experiment(
            code,
            sb_spec.get("description") or code,
            f"{cmp['verdict']['verdict']} önerisi",
            cmp["verdict"]["verdict"],
            {
                "kind": kind,
                "oos_result": {
                    **cmp,
                    "run_a": base_run_id,
                    "run_b": b_run_id,
                    "trials": reg.trial_count(sb_spec["name"]),
                    "trials_total": trials_total,
                    "summary_a": sa,
                    "summary_b": sb,
                },
            },
        )
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("b_run_id", type=int)
    ap.add_argument("--base", type=int, default=18)
    ap.add_argument("--kind", default="performance", choices=["performance", "correctness", "risk"])
    ap.add_argument("--code", default="")
    ap.add_argument("--save", action="store_true")
    a = ap.parse_args()
    print(json.dumps(compare_against_base(a.b_run_id, a.base, a.kind, a.code, a.save), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
