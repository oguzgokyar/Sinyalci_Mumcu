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
    import re
    _warn_uncommitted(a.spec)
    spec = RunSpec.from_yaml(a.spec)
    job = Job(a.job)
    job.update(status="running", step="başladı", progress=0.01)

    def prog(m):
        print(f"… {m}", flush=True)
        g = re.search(r"(\d+)/(\d+)", m)
        frac = int(g.group(1)) / int(g.group(2)) if g else (1.0 if m == "bitti" else 0.0)
        job.update(status="running", step=m, progress=round(max(0.01, frac * 0.95), 4))
    try:
        out = run_spec(spec, progress=prog)
    except Exception as e:
        job.update(status="failed", step=f"hata: {e}", progress=1.0)
        raise
    s = out["summary"]
    job.update(status="done", step="bitti", progress=1.0, run_id=out["run_id"],
               expectancy_r=s["net"].get("expectancy_r"), n=s["net"].get("n"))
    print(json.dumps({"run_id": out["run_id"], "net": {k: s["net"][k] for k in ("n", "expectancy_r", "ci_lo", "ci_hi",
                                                                               "total_r", "max_dd_r") if k in s["net"]},
                      "vs_random": s.get("vs_random")}, ensure_ascii=False, indent=1))
    if a.report:
        _write_vault(f"BT_Kosu_{spec.name}_{spec.arm}_{datetime.now(timezone.utc).date()}.md",
                     run_report(f"Backtest koşusu {spec.name}/{spec.arm}", spec.model_dump(), s, out["run_id"]))


class Job:
    """data/bt_jobs/<id>.json ilerleme dosyası (API okur, WS ile yayınlar)."""

    def __init__(self, job_id):
        from src.backtest.paths import jobs_dir
        self.path = jobs_dir() / f"{job_id}.json" if job_id else None
        self.started = datetime.now(timezone.utc)

    def update(self, **kw):
        if not self.path:
            return
        try:
            cur = json.loads(self.path.read_text()) if self.path.exists() else {}
        except ValueError:
            cur = {}
        cur.update(kw)
        cur["updated_at"] = datetime.now(timezone.utc).isoformat()
        p = cur.get("progress") or 0.0
        if 0.02 < p < 1.0:
            el = (datetime.now(timezone.utc) - self.started).total_seconds()
            cur["eta_sec"] = int(el / p * (1 - p))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(cur, ensure_ascii=False, default=str))


def _progress(job, arm, base):
    import re

    def f(msg):
        print(f"{arm} … {msg}", flush=True)
        m = re.search(r"(\d+)/(\d+)", msg)
        frac = (int(m.group(1)) / int(m.group(2))) if m else (1.0 if msg == "bitti" else 0.0)
        job.update(status="running", step=f"{arm}: {msg}", progress=round(base + 0.5 * frac * 0.95, 4))
    return f


def _holdout_spec(spec):
    from src.backtest.spec import HOLDOUT_START
    return spec.model_copy(update={"start": HOLDOUT_START, "unlock_holdout": True,
                                   "end": datetime.now(timezone.utc).date().isoformat()})


def cmd_compare(a):
    from src.backtest import catalog
    from src.backtest.pipeline import compare_trades, run_spec
    from src.backtest.registry import Registry
    from src.backtest.report import compare_report
    job = Job(a.job)
    _warn_uncommitted(a.a)
    _warn_uncommitted(a.b)
    sa, sb = RunSpec.from_yaml(a.a), RunSpec.from_yaml(a.b)
    reg = Registry()
    if a.holdout:
        if not any(h["experiment"] == a.code for h in reg.holdout_log()):
            raise SystemExit("kilitli dönem bu deney için açılmamış (API/CLI holdout onayı gerekir)")
        sa, sb = _holdout_spec(sa), _holdout_spec(sb)
    title = (catalog.get(a.code) or {}).get("title", a.code)
    prev = next((e for e in reg.experiments() if e["experiment"] == a.code), None)
    prev_res = (prev or {}).get("result") or {}
    reg.upsert_experiment(a.code, title, "çalışıyor", (prev or {}).get("verdict"), prev_res)
    job.update(status="running", step="başladı", progress=0.01)
    try:
        ra = run_spec(sa, registry=reg, progress=_progress(job, "A", 0.0))
        rb = run_spec(sb, registry=reg, progress=_progress(job, "B", 0.5))
    except Exception as e:
        job.update(status="failed", step=f"hata: {e}", progress=1.0)
        reg.upsert_experiment(a.code, title, "hata", None, {**prev_res, "error": str(e)})
        raise
    kind = "risk" if a.kind == "risk" else "performance"
    cmp = compare_trades(ra["trades"], rb["trades"], sa.start_dt(), sa.end_dt(), kind=kind)
    trials = reg.trial_count(sb.name)
    verdict = cmp["verdict"]["verdict"]
    result = {**prev_res, "kind": a.kind}
    key = "holdout_result" if a.holdout else "oos_result"
    trials_total = reg.trial_count_total() + 1   # bu karşılaştırma dahil (P0.5)
    result[key] = {**cmp, "run_a": ra["run_id"], "run_b": rb["run_id"], "trials": trials, "trials_total": trials_total,
                   "summary_a": ra["summary"], "summary_b": rb["summary"]}
    result["holdout_used"] = bool(a.holdout or prev_res.get("holdout_used"))
    status = f"{verdict} önerisi" + (" (kilitli dönem)" if a.holdout else "")
    reg.upsert_experiment(a.code, title, status, verdict, result)
    job.update(status="done", step="bitti", progress=1.0, run_a=ra["run_id"], run_b=rb["run_id"], verdict=verdict)
    print(json.dumps({"delta": cmp["delta"], "verdict": cmp["verdict"], "wf_positive_frac": cmp["wf_positive_frac"]},
                     ensure_ascii=False, indent=1))
    if a.report:
        _write_vault(f"BT_{a.code}{'_Kilitli' if a.holdout else ''}_{datetime.now(timezone.utc).date()}.md",
                     compare_report(a.code, title, cmp, ra["run_id"], rb["run_id"], trials, trials_total))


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
    r.add_argument("--job", default=None)
    c = sub.add_parser("compare")
    c.add_argument("a")
    c.add_argument("b")
    c.add_argument("--code", required=True)
    c.add_argument("--kind", default="performance", choices=["performance", "correctness", "risk"])
    c.add_argument("--report", action="store_true")
    c.add_argument("--job", default=None)
    c.add_argument("--holdout", action="store_true")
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
