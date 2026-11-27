"""Backtest CLI.

  PYTHONPATH=. .venv/bin/python scripts/bt.py status
  PYTHONPATH=. .venv/bin/python scripts/bt.py run bt/experiments/BASE.yaml --report
  PYTHONPATH=. .venv/bin/python scripts/bt.py compare bt/experiments/BASE.yaml bt/experiments/E01.yaml \
      --code E01 --kind correctness --report
  PYTHONPATH=. .venv/bin/python scripts/bt.py holdout E01 --note "son kontrol"   # karar başına bir kez

Deney dosyaları koşudan ÖNCE commit edilmelidir (ön kayıt); aksi halde uyarı verilir.
"""
import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.backtest.spec import RunSpec  # noqa: E402

VAULT = ROOT / "vault" / "04_Gelisme_ve_Hafiza"


def _warn_uncommitted(path: str):
    out = subprocess.run(["git", "status", "--porcelain", path], cwd=ROOT, capture_output=True, text=True).stdout
    if out.strip():
        print(f"UYARI: {path} commit edilmemiş — ön kayıt eksik (sonuç görülmeden önce commit edin).", flush=True)


def _write_vault(name: str, text: str) -> Path:
    p = VAULT / name
    p.write_text(text, encoding="utf-8")
    print(f"Rapor: {p}")
    return p


def cmd_status(_):
    from src.backtest.market_data import store
    from src.backtest.paths import market_dir
    st = market_dir() / "fetch_status.json"
    print(json.dumps({"fetch": json.loads(st.read_text()) if st.exists() else None,
                      "coverage": store.coverage()}, ensure_ascii=False, indent=1))


def cmd_run(a):
    from src.backtest.pipeline import run_spec
    from src.backtest.report import run_report
    _warn_uncommitted(a.spec)
    spec = RunSpec.from_yaml(a.spec)
    out = run_spec(spec, progress=lambda m: print(f"… {m}", flush=True))
    s = out["summary"]
    print(json.dumps({"run_id": out["run_id"], "net": {k: s["net"][k] for k in ("n", "expectancy_r", "ci_lo", "ci_hi",
                                                                               "total_r", "max_dd_r") if k in s["net"]},
                      "vs_random": s.get("vs_random")}, ensure_ascii=False, indent=1))
    if a.report:
        _write_vault(f"BT_Kosu_{spec.name}_{spec.arm}_{datetime.now(timezone.utc).date()}.md",
                     run_report(f"Backtest koşusu {spec.name}/{spec.arm}", spec.model_dump(), s, out["run_id"]))


def cmd_compare(a):
    from src.backtest import catalog
    from src.backtest.pipeline import compare_trades, run_spec
    from src.backtest.registry import Registry
    from src.backtest.report import compare_report
    _warn_uncommitted(a.a)
    _warn_uncommitted(a.b)
    sa, sb = RunSpec.from_yaml(a.a), RunSpec.from_yaml(a.b)
    reg = Registry()
    title = (catalog.get(a.code) or {}).get("title", a.code)
    reg.upsert_experiment(a.code, title, "çalışıyor")
    ra = run_spec(sa, registry=reg, progress=lambda m: print(f"A … {m}", flush=True))
    rb = run_spec(sb, registry=reg, progress=lambda m: print(f"B … {m}", flush=True))
    kind = "risk" if a.kind == "risk" else "performance"
    cmp = compare_trades(ra["trades"], rb["trades"], sa.start_dt(), sa.end_dt(), kind=kind)
    trials = reg.trial_count(sb.name)
    verdict = cmp["verdict"]["verdict"]
    reg.upsert_experiment(a.code, title, f"{verdict} önerisi", verdict,
                          {**cmp, "run_a": ra["run_id"], "run_b": rb["run_id"], "trials": trials,
                           "holdout": sb.unlock_holdout})
    print(json.dumps({"delta": cmp["delta"], "verdict": cmp["verdict"], "wf_positive_frac": cmp["wf_positive_frac"]},
                     ensure_ascii=False, indent=1))
    if a.report:
        _write_vault(f"BT_{a.code}_{datetime.now(timezone.utc).date()}.md",
                     compare_report(a.code, title, cmp, ra["run_id"], rb["run_id"], trials))


def cmd_holdout(a):
    from src.backtest.registry import Registry
    Registry().unlock_holdout(a.code, note=a.note)
    print(f"{a.code}: kilitli dönem açıldı ve kayda geçti. Spec'te unlock_holdout: true ve end: bugün kullanın.")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    r = sub.add_parser("run")
    r.add_argument("spec")
    r.add_argument("--report", action="store_true")
    c = sub.add_parser("compare")
    c.add_argument("a")
    c.add_argument("b")
    c.add_argument("--code", required=True)
    c.add_argument("--kind", default="performance", choices=["performance", "correctness", "risk"])
    c.add_argument("--report", action="store_true")
    h = sub.add_parser("holdout")
    h.add_argument("code")
    h.add_argument("--note", default="")
    a = ap.parse_args()
    try:
        os.nice(10)
    except OSError:
        pass
    {"status": cmd_status, "run": cmd_run, "compare": cmd_compare, "holdout": cmd_holdout}[a.cmd](a)


if __name__ == "__main__":
    main()
