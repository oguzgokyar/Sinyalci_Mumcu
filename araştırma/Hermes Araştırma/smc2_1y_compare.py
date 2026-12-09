"""SMC2_1Y (B) vs BASE koşu 18'in aynı pencereye kırpılmış işlemleri (A). Salt okuma; kayıt defterine deney sonucu yazar."""
import json
import sys
from collections import defaultdict
from datetime import datetime, timezone

import numpy as np

from src.backtest.pipeline import compare_trades, summarize_run
from src.backtest.registry import Registry

S, E = datetime(2025, 8, 1, tzinfo=timezone.utc), datetime(2026, 8, 1, tzinfo=timezone.utc)
reg = Registry()
a_all = reg.get_run(18)["trades"]
rb = reg.get_run(int(sys.argv[1]))
a = [t for t in a_all if S.isoformat() <= t["entry_time"] < E.isoformat()]
b = rb["trades"]
cmp = compare_trades(a, b, S, E, kind="performance")
sa, sb = summarize_run(a), summarize_run(b)
days = sum(1 for d in range(366) if (S.toordinal() + d) < E.toordinal()
           and datetime.fromordinal(S.toordinal() + d).weekday() < 5)


def brk(tr, key):
    g = defaultdict(list)
    for t in tr:
        if t.get("status") == "CLOSED" and t.get("r_net") is not None:
            g[key(t)].append(t["r_net"])
    return {k: (len(v), round(float(np.mean(v)), 3)) for k, v in sorted(g.items())}


def cost(tr):
    c = [t["r_gross"] - t["r_net"] for t in tr if t.get("r_gross") is not None and t.get("r_net") is not None]
    return round(float(np.mean(c)), 4) if c else None


def hold(tr):
    h = [(datetime.fromisoformat(t["exit_time"]) - datetime.fromisoformat(t["entry_time"])).total_seconds() / 60
         for t in tr if t.get("exit_time")]
    return round(float(np.median(h))) if h else None


out = {"window": [S.date().isoformat(), E.date().isoformat()], "trading_days": days,
       "A": {"run": 18, "n": sa["net"]["n"], "per_day": round(sa["net"]["n"] / days, 2), "net": sa["net"],
             "gross_exp": sa["gross"]["expectancy_r"], "cost_r": cost(a), "vs_random": sa.get("vs_random"),
             "hold_med_min": hold(a), "by_symbol": brk(a, lambda t: t["symbol"]),
             "by_month": brk(a, lambda t: t["entry_time"][:7]), "exit": brk(a, lambda t: t.get("exit_reason"))},
       "B": {"run": rb["id"], "commit": rb.get("git_commit"), "n": sb["net"]["n"], "per_day": round(sb["net"]["n"] / days, 2),
             "net": sb["net"], "gross_exp": sb["gross"]["expectancy_r"], "cost_r": cost(b), "vs_random": sb.get("vs_random"),
             "hold_med_min": hold(b), "by_symbol": brk(b, lambda t: t["symbol"]),
             "by_month": brk(b, lambda t: t["entry_time"][:7]), "exit": brk(b, lambda t: t.get("exit_reason")),
             "cost_sens": sb.get("cost_sensitivity")},
       "cmp": cmp}
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
if "--save" in sys.argv:
    trials_total = reg.trial_count_total() + 1
    reg.upsert_experiment("SMC2_1Y", "SMC v2 tek zincir — son 1 yıl (2025-08 → 2026-08)",
                          f"{cmp['verdict']['verdict']} önerisi", cmp["verdict"]["verdict"],
                          {"kind": "performance", "oos_result": {**cmp, "run_a": 18, "run_b": rb["id"], "trials": 1,
                                                                  "trials_total": trials_total,
                                                                  "summary_a": sa, "summary_b": sb,
                                                                  "note": "A = koşu 18 aynı pencereye kırpıldı"}})
    print("kaydedildi: SMC2_1Y, trials_total", trials_total)
