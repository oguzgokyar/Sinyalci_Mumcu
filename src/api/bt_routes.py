"""BT7 — Backtest Lab API (/api/v1/bt).

Ağır hesap API sürecinde YAPILMAZ: her koşu `nice` ile ayrı bir süreçte (scripts/bt.py) çalışır ve ilerlemesini
data/bt_jobs/<id>.json dosyasına yazar. API bu dosyayı okur; ilerleme WS `bt_job_progress` olayıyla yayınlanır.
"""
import json
import os
import subprocess
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import yaml
from fastapi import APIRouter, Body, HTTPException, Query

from src.backtest import catalog
from src.backtest.hourly_view import build_experiment_hourly, build_run_hourly
from src.backtest.paths import experiments_dir, jobs_dir, journal_dir, market_dir
from src.backtest.result_view import (
    ResultViewError,
    build_experiment_result_view,
    build_run_result_view,
)
from src.backtest.spec import HOLDOUT_START, WATCHLIST, RunSpec

ROOT = Path(__file__).resolve().parents[2]
bt_router = APIRouter(prefix="/api/v1/bt", tags=["backtest"])

VALIDATION = [
    ("V1", "Lookahead yok", "tests/backtest/test_market.py, tests/core/test_score_bars.py"),
    ("V2", "Çekirdek = eski kod", "tests/core/test_characterization.py"),
    ("V3", "Muhasebe", "tests/backtest/test_validation.py::test_v3"),
    ("V4", "Canlı işlemlerle mutabakat", "scripts/bt_reconcile.py"),
    ("V5", "İleriye dönük parite (gece)", "scripts/bt_journal_check.py"),
    ("V6", "İstatistik kalibrasyonu", "tests/backtest/test_eval.py"),
    ("V7", "Kadans duyarlılığı", "tests/backtest/test_validation.py::test_v7"),
    ("V8", "Determinizm", "tests/backtest/test_validation.py::test_v8"),
]


def _registry():
    from src.backtest.registry import Registry
    return Registry()


def _spawn(args: List[str], job_id: str) -> None:
    """Koşuyu düşük öncelikli ayrı süreçte başlatır (testlerde değiştirilir)."""
    log = jobs_dir() / f"{job_id}.log"
    env = dict(os.environ, PYTHONPATH=str(ROOT))
    with open(log, "ab") as f:
        subprocess.Popen(["nice", "-n", "15", sys.executable, str(ROOT / "scripts" / "bt.py"), *args],
                         cwd=ROOT, stdout=f, stderr=subprocess.STDOUT, env=env, start_new_session=True)


def _job_path(job_id: str) -> Path:
    return jobs_dir() / f"{job_id}.json"


def _read_job(job_id: str) -> Optional[Dict[str, Any]]:
    p = _job_path(job_id)
    try:
        return json.loads(p.read_text()) if p.exists() else None
    except ValueError:
        return None


def _jobs() -> List[Dict[str, Any]]:
    d = jobs_dir()
    if not d.exists():
        return []
    out = []
    for p in sorted(d.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            out.append(json.loads(p.read_text()))
        except ValueError:
            continue
    return out


def _active_job(code: str) -> Optional[Dict[str, Any]]:
    for j in running_jobs():
        if j.get("code") == code:
            return j
    return None


def running_jobs() -> List[Dict[str, Any]]:
    """Kuyruktaki/çalışan işler; 12 saatten eski ya da 10 dk'dır güncellenmeyen 'running' iş ölü sayılır."""
    now = datetime.now(timezone.utc)
    out = []
    for j in _jobs():
        if j.get("status") not in ("queued", "running"):
            continue
        last = datetime.fromisoformat(j.get("updated_at") or j["created_at"])
        if now - datetime.fromisoformat(j["created_at"]) < timedelta(hours=12) and now - last < timedelta(minutes=10):
            out.append(j)
    return out


def _start_job(code: str, kind: str, holdout: bool = False) -> Dict[str, Any]:
    job_id = f"{code}-{datetime.now(timezone.utc):%Y%m%d%H%M%S}-{uuid.uuid4().hex[:4]}"
    jobs_dir().mkdir(parents=True, exist_ok=True)
    job = {"job_id": job_id, "code": code, "status": "queued", "step": "sırada", "progress": 0.0,
           "created_at": datetime.now(timezone.utc).isoformat(), "holdout": holdout}
    _job_path(job_id).write_text(json.dumps(job, ensure_ascii=False))
    a, b = experiments_dir() / f"{code}_A.yaml", experiments_dir() / f"{code}_B.yaml"
    args = ["compare", str(a), str(b), "--code", code, "--kind", kind, "--report", "--job", job_id]
    if holdout:
        args.append("--holdout")
    _spawn(args, job_id)
    return job


PROC_DIR = Path("/proc")
BASE_SPECS = {"fast": "BASE_FAST.yaml", "5m": "BASE.yaml"}   # hızlı: H1 kapanışında karar · 5m: canlıya yakın


def _external_bt_processes() -> List[str]:
    """İş dosyası olmayan (terminalden başlatılmış) backtest süreçleri: scripts/bt.py run|compare (--job'suz)."""
    out = []
    me = str(os.getpid())
    for d in PROC_DIR.iterdir() if PROC_DIR.exists() else []:
        if not d.name.isdigit() or d.name == me:
            continue
        try:
            args = (d / "cmdline").read_bytes().split(b"\x00")
        except OSError:
            continue
        args = [a.decode(errors="replace") for a in args if a]
        if any(a.endswith("scripts/bt.py") for a in args) and any(a in ("run", "compare") for a in args) \
                and "--job" not in args:   # --job: Lab işi, iş dosyasıyla zaten izleniyor
            out.append(" ".join(args))
    return out


def _git_commit(paths: List[Path], msg: str) -> Optional[str]:
    """Ön kayıt: spec dosyaları yalnızca depo içindeyse commit edilir (yalnız bu dosyalar)."""
    try:
        rel = [str(p.resolve().relative_to(ROOT)) for p in paths]
    except ValueError:
        return None
    subprocess.run(["git", "add", *rel], cwd=ROOT, capture_output=True)
    r = subprocess.run(["git", "commit", "-m", msg, "--", *rel], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        return None
    return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()


# ---------------------------------------------------------------- durum / katalog

def _last_journal_check() -> Optional[Dict[str, Any]]:
    d = journal_dir()
    files = sorted(d.glob("check_*.json")) if d.exists() else []
    if not files:
        return None
    try:
        rep = json.loads(files[-1].read_text())
        return {k: rep.get(k) for k in ("day", "ok", "records", "candidates", "checked_at", "error")} | \
            {"mismatches": len(rep.get("mismatches", []))}
    except ValueError:
        return None


def _last_reconcile() -> Optional[Dict[str, Any]]:
    vd = ROOT / "vault" / "04_Gelisme_ve_Hafiza"
    files = sorted(vd.glob("BT_Mutabakat_*.md"))
    if not files:
        return None
    txt = files[-1].read_text(encoding="utf-8")
    res = next((ln.split("::", 1)[1].strip() for ln in txt.splitlines() if ln.startswith("- sonuc::")), None)
    return {"file": files[-1].name, "result": res}


@bt_router.get("/status")
def bt_status():
    from src.backtest.market_data import store
    st = market_dir() / "fetch_status.json"
    fetch = None
    if st.exists():
        try:
            fetch = json.loads(st.read_text())
        except ValueError:
            fetch = None
    jc, rc = _last_journal_check(), _last_reconcile()
    validation = []
    for code, title, ref in VALIDATION:
        state = "test paketi"
        if code == "V4":
            state = (rc or {}).get("result") or "bekliyor (veri)"
        elif code == "V5":
            state = "bekliyor" if not jc else ("geçti" if jc.get("ok") else "sapma")
        validation.append({"code": code, "title": title, "ref": ref, "state": state})
    reg = _registry()
    return {"coverage": store.coverage(), "fetch": fetch, "journal_check": jc, "reconcile": rc,
            "validation": validation, "symbols": WATCHLIST,
            "holdout": {"start": HOLDOUT_START, "locked": True, "log": reg.holdout_log()},
            "jobs": _jobs()[:10], "external_runs": _external_bt_processes()}


@bt_router.get("/catalog")
def bt_catalog():
    return {"candidates": catalog.CATALOG, "holdout_start": HOLDOUT_START, "symbols": WATCHLIST,
            "params": {"cadence_min": [0, 1, 5], "include_forming": [True, False], "cost_mult": [1.0, 1.5, 2.0]}}


# ---------------------------------------------------------------- deneyler

@bt_router.get("/experiments")
def bt_experiments():
    return _registry().experiments()


@bt_router.get("/experiments/{code}")
def bt_experiment(code: str):
    ex = next((e for e in _registry().experiments() if e["experiment"] == code), None)
    if ex is None:
        raise HTTPException(404, "deney yok")
    specs = {}
    for arm in ("A", "B"):
        p = experiments_dir() / f"{code}_{arm}.yaml"
        specs[arm] = yaml.safe_load(p.read_text()) if p.exists() else None
    return {**ex, "specs": specs, "runs": _registry().list_runs(code)}


def _live_chain_cfg_json() -> str:
    """Canlı `chain_experiment_config` (salt okunur). Yoksa şema varsayılanı."""
    from src.backtest.spec import live_kv_snapshot
    from src.common.config import load_app_config
    return live_kv_snapshot(load_app_config().storage.sqlite_path).get("chain_experiment_config") or "{}"


def _merge_chain_cfg(patch_json: str) -> tuple:
    """(A, B) tam zincir ayarı JSON'u: A = canlı, B = canlı + kısmi yama. Doğrulanmış ve normalleştirilmiş."""
    from src.common.settings_schema import ChainExperimentConfig
    try:
        patch = json.loads(patch_json)
    except json.JSONDecodeError as e:
        raise ValueError(f"JSON değil: {e}")
    if not isinstance(patch, dict):
        raise ValueError("JSON nesnesi gerekli")
    try:
        base = ChainExperimentConfig.model_validate_json(_live_chain_cfg_json())
        cand = ChainExperimentConfig.model_validate({**base.model_dump(), **patch})
    except Exception as e:  # pydantic doğrulama hatası
        raise ValueError(str(e).splitlines()[0] if str(e) else "doğrulanamadı")
    return base.model_dump_json(), cand.model_dump_json()


@bt_router.post("/experiments")
def bt_preregister(body: Dict[str, Any] = Body(...)):
    code = str(body.get("code", "")).upper()
    cand = catalog.get(code)
    if cand and cand['code'] != code:
        raise HTTPException(400, "Yeni deney için katalog aday kodunu kullanın")
    if cand is None:
        raise HTTPException(404, f"katalogda yok: {code}")
    if not cand.get("flag"):
        raise HTTPException(400, f"{code} henüz kodda yok (çekirdekte bayrağı yok); önce kapalı bayrak olarak "
                                 f"eklenmeli, yoksa B kolu bu değişikliği değil başka bir şeyi ölçer")
    common = {"symbols": body.get("symbols") or list(WATCHLIST), "start": body.get("start", "2023-01-01"),
              "end": body.get("end", HOLDOUT_START), "cadence_min": int(body.get("cadence_min", 5)),
              "include_forming": True, "cost_mult": float(body.get("cost_mult", 1.0)), "seed": 1}
    over = dict(body.get("b_overrides") or {})
    kv_b = {str(k): str(v) for k, v in (over.pop("kv", None) or {}).items()}
    if not over and not kv_b and cand.get("b_kv"):
        kv_b = dict(cand["b_kv"])  # adayın hazır B ayarı (tek değişken)
    kv_a: Dict[str, str] = {}
    if cand.get("flag") == "chain_experiment_config" and "chain_experiment_config" in kv_b:
        # Kısmi zincir ayarı canlı zincirin TAM kopyasının üstüne birleşir; A ve B aynı tabana sabitlenir.
        # (kv.update tüm JSON'u değiştirdiğinden kısmi ayar çekirdeği sessizce 'legacy'ye döndürüyordu.)
        try:
            kv_a["chain_experiment_config"], kv_b["chain_experiment_config"] = _merge_chain_cfg(
                kv_b["chain_experiment_config"])
        except ValueError as e:
            raise HTTPException(400, f"zincir ayarı geçersiz: {e}")
    req = cand.get("requires")
    if req:
        merged = json.loads(kv_b.get("chain_experiment_config") or "{}")
        if not merged.get(req):
            raise HTTPException(400, f"{code} için en az bir saat seçin ({req})")
    try:
        frozen = {}
        is_geometry = code == "E08"
        if is_geometry:
            from src.backtest.spec import live_kv_snapshot
            from src.common.config import load_app_config
            from src.common.settings_schema import TradeGeometryConfig
            import math
            frozen = live_kv_snapshot(load_app_config().storage.sqlite_path)
            base_geometry = TradeGeometryConfig.model_validate_json(frozen.get("trade_geometry_config", "{}"))
            frozen["trade_geometry_config"] = base_geometry.model_dump_json()
            frozen.setdefault("paper_risk_pct", "1.0")
            if over or set(kv_b) - {"trade_geometry_config", "paper_risk_pct"}:
                raise ValueError("R testi yalnız SL/TP ve kasa risk farklarını kabul eder")
            candidate_kv = dict(frozen)
            if "trade_geometry_config" in kv_b:
                diff = json.loads(kv_b["trade_geometry_config"])
                if not isinstance(diff, dict):
                    raise ValueError("SL/TP JSON nesnesi gerekli")
                candidate_kv["trade_geometry_config"] = TradeGeometryConfig.model_validate(
                    {**base_geometry.model_dump(), **diff}).model_dump_json()
            if "paper_risk_pct" in kv_b:
                risk = float(kv_b["paper_risk_pct"])
                if not math.isfinite(risk) or not 0.1 <= risk <= 2:
                    raise ValueError("Kasa riski %0,1–2 olmalı")
                candidate_kv["paper_risk_pct"] = str(risk)
            if (candidate_kv["trade_geometry_config"] == frozen["trade_geometry_config"]
                    and float(candidate_kv["paper_risk_pct"]) == float(frozen["paper_risk_pct"])):
                raise ValueError("B kolu A ile aynı: SL, TP veya risk değişmeli")
            kv_b = candidate_kv
            code = f"E08-{uuid.uuid4().hex[:12].upper()}"
        a = RunSpec(name=code, arm="A", description="Kontrol: bugünkü canlı motor", kv=frozen or kv_a,
                    frozen_kv=is_geometry, **common)
        b = RunSpec(name=code, arm="B", description=str(body.get("hypothesis", "")), kv=kv_b,
                    frozen_kv=is_geometry,
                    **{**common, **{k: v for k, v in over.items() if k in RunSpec.model_fields}})
        a.check_holdout()
        b.check_holdout()
    except Exception as e:
        raise HTTPException(400, str(e))
    if b.model_dump(exclude={"arm", "description"}) == a.model_dump(exclude={"arm", "description"}):
        raise HTTPException(400, "B kolu A ile aynı: en az bir fark gerekli")
    da, db_ = a.model_dump(exclude={"arm", "description", "kv"}), b.model_dump(exclude={"arm", "description", "kv"})
    touched = {k for k in da if da[k] != db_[k]} | {k for k, v in b.kv.items() if a.kv.get(k) != v}
    flag_key = str(cand["flag"]).split("=")[0]
    if not is_geometry and flag_key not in touched:
        raise HTTPException(400, f"B kolu adayın bayrağını ({flag_key}) değiştirmiyor; değişen: "
                                 f"{', '.join(sorted(touched)) or 'yok'}. Deney adındaki değişikliği ölçmez.")
    if a.cadence_min == 0 and not b.include_forming and not kv_b and \
            b.model_dump(exclude={"arm", "description", "include_forming"}) == a.model_dump(exclude={"arm", "description", "include_forming"}):
        raise HTTPException(400, "Hızlı modda karar H1 kapanışında verilir; o anda oluşan mum yoktur, A ile B aynı çıkar. "
                                 "Kapanmış mum denemesi için 5 dk ya da 1 dk mod seçin.")
    d = experiments_dir()
    d.mkdir(parents=True, exist_ok=True)
    pa, pb = d / f"{code}_A.yaml", d / f"{code}_B.yaml"
    meta = {"kind": body.get("kind", cand["kind"]), "hypothesis": body.get("hypothesis", ""),
            "registered_at": datetime.now(timezone.utc).isoformat()}
    for p, s in ((pa, a), (pb, b)):
        p.write_text(f"# Ön kayıt {code} ({cand['title']}) — {meta['registered_at']}\n"
                     f"# tür: {meta['kind']} · hipotez: {meta['hypothesis']}\n"
                     + yaml.safe_dump(s.model_dump(), allow_unicode=True, sort_keys=False))
    commit = _git_commit([pa, pb], f"bt(prereg): {code} {cand['title']}")
    _registry().upsert_experiment(code, cand["title"], "taslak", None, {"kind": meta["kind"], "prereg_commit": commit,
                                                                       "hypothesis": meta["hypothesis"]})
    return {"code": code, "specs": [str(pa), str(pb)], "commit": commit}


@bt_router.post("/base-run")
def bt_base_run(body: Dict[str, Any] = Body(default={})):
    """Temel koşu (BASE): bugünkü canlı motor + canlı ayarlar, tek kol. Aynı anda tek backtest (2 çekirdek, canlıyla paylaşımlı)."""
    mode = str(body.get("mode", "fast"))
    if mode not in BASE_SPECS:
        raise HTTPException(400, "mod: fast (hızlı, ~15 dk) ya da 5m (canlıya yakın, 6+ saat)")
    active = running_jobs()
    if active:
        raise HTTPException(409, f"zaten bir koşu çalışıyor: {active[0].get('code')} ({active[0].get('step')})")
    ext = _external_bt_processes()
    if ext:
        raise HTTPException(409, f"terminalden başlatılmış bir koşu çalışıyor: {ext[0][-80:]}")
    job_id = f"BASE-{mode}-{datetime.now(timezone.utc):%Y%m%d%H%M%S}-{uuid.uuid4().hex[:4]}"
    jobs_dir().mkdir(parents=True, exist_ok=True)
    job = {"job_id": job_id, "code": "BASE", "kind": "base", "mode": mode, "status": "queued", "step": "sırada",
           "progress": 0.0, "created_at": datetime.now(timezone.utc).isoformat(), "holdout": False}
    _job_path(job_id).write_text(json.dumps(job, ensure_ascii=False))
    _spawn(["run", str(ROOT / "bt" / "experiments" / BASE_SPECS[mode]), "--report", "--job", job_id], job_id)
    return job


@bt_router.post("/experiments/{code}/run")
def bt_run(code: str):
    code = code.upper()
    ex = next((e for e in _registry().experiments() if e["experiment"] == code), None)
    if ex is None or not (experiments_dir() / f"{code}_B.yaml").exists():
        raise HTTPException(404, "önce ön kayıt yapın")
    if _active_job(code):
        raise HTTPException(409, "bu deney zaten çalışıyor")
    if ex.get("status") == "geçersiz":
        raise HTTPException(409, f"deney geçersiz: {(ex.get('result') or {}).get('invalid_reason', '')}")
    kind = (ex.get("result") or {}).get("kind") or (catalog.get(code) or {}).get("kind", "performance")
    return _start_job(code, kind)


@bt_router.post("/experiments/{code}/holdout")
def bt_holdout(code: str, body: Dict[str, Any] = Body(...)):
    from src.backtest.registry import HoldoutAlreadyUsed
    code = code.upper()
    if str(body.get("confirm", "")).strip().upper() != code:
        raise HTTPException(400, f"onay için deney kodunu ({code}) yazın")
    ex = next((e for e in _registry().experiments() if e["experiment"] == code), None)
    if ex is None:
        raise HTTPException(404, "deney yok")
    try:
        _registry().unlock_holdout(code, note=str(body.get("note", "UI onayı")))
    except HoldoutAlreadyUsed as e:
        raise HTTPException(409, str(e))
    kind = (ex.get("result") or {}).get("kind") or (catalog.get(code) or {}).get("kind", "performance")
    return _start_job(code, kind, holdout=True)


@bt_router.get("/jobs/{job_id}")
def bt_job(job_id: str):
    j = _read_job(job_id)
    if j is None:
        raise HTTPException(404, "iş yok")
    return j


# ---------------------------------------------------------------- koşular

def _run_or_404(rid: int, with_trades=True):
    r = _registry().get_run(rid, with_trades=with_trades)
    if r is None:
        raise HTTPException(404, "koşu yok")
    return r


@bt_router.get("/runs")
def bt_runs(experiment: Optional[str] = None):
    return _registry().list_runs(experiment)


@bt_router.get("/runs/{rid}")
def bt_run_get(rid: int):
    r = _run_or_404(rid, with_trades=False)
    return r


@bt_router.get("/runs/{rid}/trades")
def bt_run_trades(rid: int):
    return _run_or_404(rid)["trades"]


@bt_router.get("/runs/{rid}/blocked")
def bt_run_blocked(rid: int):
    return _run_or_404(rid)["blocked"]


@bt_router.get("/runs/{rid}/equity")
def bt_run_equity(rid: int):
    tr = [t for t in _run_or_404(rid)["trades"] if t.get("status") == "CLOSED" and t.get("r_net") is not None]
    tr.sort(key=lambda t: t.get("exit_time") or "")
    out, cum = [], 0.0
    for t in tr:
        cum += float(t["r_net"])
        out.append({"time": t["exit_time"], "r": round(cum, 4)})
    return out


@bt_router.get("/runs/{rid}/result-view")
def bt_run_result_view(rid: int, symbol: Optional[List[str]] = Query(default=None)):
    run = _run_or_404(rid, with_trades=True)
    try:
        return build_run_result_view(run, symbols=symbol)
    except ResultViewError as e:
        raise HTTPException(422, str(e))


@bt_router.get("/experiments/{code}/result-view")
def bt_experiment_result_view(code: str, symbol: Optional[List[str]] = Query(default=None)):
    reg = _registry()
    code_up = code.upper()
    ex = next((e for e in reg.experiments() if e["experiment"] == code_up), None)
    if ex is None:
        raise HTTPException(404, "deney yok")
    res = ex.get("result") or {}
    period_key = "holdout_result" if "holdout_result" in res else ("oos_result" if "oos_result" in res else None)
    if period_key is None:
        raise HTTPException(409, "deneyin henüz karşılaştırma sonucu yok")
    period_res = res.get(period_key) or {}
    run_a_id, run_b_id = period_res.get("run_a"), period_res.get("run_b")
    if run_a_id is None or run_b_id is None:
        raise HTTPException(409, "deney koşu kimlikleri eksik")
    run_a = reg.get_run(int(run_a_id), with_trades=True)
    run_b = reg.get_run(int(run_b_id), with_trades=True)
    if run_a is None or run_b is None:
        raise HTTPException(409, "deney koşu kayıtları bulunamadı")
    try:
        return build_experiment_result_view(run_a, run_b, ex, symbols=symbol)
    except ResultViewError as e:
        raise HTTPException(422, str(e))


@bt_router.get("/runs/{rid}/hourly")
def bt_run_hourly(rid: int, symbol: Optional[List[str]] = Query(default=None), tz: str = "utc"):
    """Saatlik / seans / gün kırılımı + zarar-saati blok taraması (saklı işlemlerden, salt okunur)."""
    run = _run_or_404(rid, with_trades=True)
    try:
        return build_run_hourly(run, symbols=symbol, tz=tz)
    except ResultViewError as e:
        raise HTTPException(422, str(e))


@bt_router.get("/experiments/{code}/hourly")
def bt_experiment_hourly(code: str, symbol: Optional[List[str]] = Query(default=None), tz: str = "utc"):
    reg = _registry()
    code_up = code.upper()
    ex = next((e for e in reg.experiments() if e["experiment"] == code_up), None)
    if ex is None:
        raise HTTPException(404, "deney yok")
    res = ex.get("result") or {}
    period = res.get("holdout_result") or res.get("oos_result") or {}
    if period.get("run_a") is None or period.get("run_b") is None:
        raise HTTPException(409, "deneyin henüz karşılaştırma sonucu yok")
    run_a = reg.get_run(int(period["run_a"]), with_trades=True)
    run_b = reg.get_run(int(period["run_b"]), with_trades=True)
    if run_a is None or run_b is None:
        raise HTTPException(409, "deney koşu kayıtları bulunamadı")
    try:
        return build_experiment_hourly(run_a, run_b, code_up, symbols=symbol, tz=tz)
    except ResultViewError as e:
        raise HTTPException(422, str(e))


# ---------------------------------------------------------------- canlı bayraklar ve izleme

def _mcal_get() -> bool:
    from src.api.routes import autopilot_engine
    return bool(autopilot_engine.calendar_cfg.enabled)


def _mcal_set(enabled: bool) -> None:
    from src.api.routes import autopilot_engine
    autopilot_engine.save_market_calendar_config(autopilot_engine.calendar_cfg.model_copy(update={"enabled": enabled}))


# Canlı bayraklar: değişiklik çalışan motora ANINDA uygulanır (yalnızca KV yazmak yetmez; motor KV'yi açılışta okur)
LIVE_FLAGS: Dict[str, Dict[str, Any]] = {
    "market_calendar_guard": {"code": "E14/E17/E18", "title": "Piyasa takvimi kalkanı (tatil, kapalı seans, NY rollover)",
                              "get": _mcal_get, "set": _mcal_set},
}


@bt_router.get("/live-flags")
def bt_live_flags():
    return [{"flag": f, "code": m["code"], "title": m["title"], "enabled": m["get"]()} for f, m in LIVE_FLAGS.items()]


@bt_router.put("/live-flags/{flag}")
def bt_live_flag_set(flag: str, body: Dict[str, Any] = Body(...)):
    if flag not in LIVE_FLAGS:
        raise HTTPException(404, "bayrak yok")
    if str(body.get("confirm", "")).strip() != flag:
        raise HTTPException(400, f"onay için bayrak adını ({flag}) yazın")
    LIVE_FLAGS[flag]["set"](bool(body.get("enabled")))
    return {"flag": flag, "enabled": LIVE_FLAGS[flag]["get"]()}


@bt_router.get("/live-monitor")
def bt_live_monitor(days: int = 21):
    """Son N günün canlı paper işlemleri (R) ↔ son BASE koşusunun beklentisi."""
    from src.api.routes import db
    from src.backtest.eval import metrics, stats
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    rows = [t for t in db.get_closed_trades_since(since) if t.get("exit_price") is not None]
    rs = []
    for t in rows:
        risk = abs(t["entry_price"] - t["stop_loss"])
        if risk > 0:
            sign = 1 if t["direction"] in ("BUY", "BULLISH") else -1
            rs.append({**t, "r_net": sign * (t["exit_price"] - t["entry_price"]) / risk, "status": "CLOSED"})
    live: Dict[str, Any] = {"n": len(rs), "days": days}
    if rs:
        v = np.array([t["r_net"] for t in rs])
        lo, hi = stats.bootstrap_mean_ci(v, metrics.day_index(rs), n_boot=1000, seed=1)
        live.update({"expectancy_r": round(float(v.mean()), 4), "ci_lo": round(lo, 4), "ci_hi": round(hi, 4),
                     "total_r": round(float(v.sum()), 3)})
    base = next((r for r in _registry().list_runs("BASE")), None)
    expected = None
    if base:
        n = base["metrics"].get("net", {})
        expected = {"run_id": base["id"], "expectancy_r": n.get("expectancy_r"), "ci_lo": n.get("ci_lo"),
                    "ci_hi": n.get("ci_hi")}
    if not rs or len(rs) < 5 or not expected or expected.get("expectancy_r") is None:
        status = "veri yok"
    else:
        status = "uyarı" if live["ci_hi"] < expected["expectancy_r"] else "uyumlu"
    return {"live": live, "expected": expected, "status": status}


@bt_router.get("/bars")
def bt_bars(symbol: str, start: str, end: str, tf: int = 60):
    """Tekrar oynatma grafiği: depodaki mid mumları (en fazla 14 gün)."""
    from src.backtest.loader import load_mid
    from src.backtest.market_data.resample import resample
    try:
        a, b = datetime.fromisoformat(start), datetime.fromisoformat(end)
    except ValueError:
        raise HTTPException(400, "tarih biçimi")
    if b <= a or b - a > timedelta(days=14) or tf not in (1, 5, 15, 60):
        raise HTTPException(400, "aralık en fazla 14 gün, tf ∈ {1,5,15,60}")
    df = load_mid(symbol.upper(), a, b)
    if df.is_empty():
        return []
    if tf > 1:
        df = resample(df, tf)
    return [{"time": int(r["ts"].timestamp()), "open": r["open"], "high": r["high"], "low": r["low"], "close": r["close"]}
            for r in df.iter_rows(named=True)]
