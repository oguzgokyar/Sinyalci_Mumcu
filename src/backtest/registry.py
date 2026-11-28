"""Koşu ve deney kaydı (DuckDB, data/backtest.duckdb — canlı analytics.duckdb'den ayrı)."""
import json
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import duckdb

from src.backtest.paths import bt_duckdb_path

_LOCK = threading.Lock()


class HoldoutAlreadyUsed(Exception):
    pass


class Registry:
    def __init__(self):
        self.path = bt_duckdb_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            c.execute("""CREATE SEQUENCE IF NOT EXISTS bt_run_seq START 1""")
            c.execute("""CREATE TABLE IF NOT EXISTS bt_runs (
                id BIGINT PRIMARY KEY, experiment VARCHAR, arm VARCHAR, spec_hash VARCHAR, spec JSON,
                git_commit VARCHAR, data_hash VARCHAR, created_at VARCHAR, metrics JSON, extra JSON)""")
            c.execute("""CREATE TABLE IF NOT EXISTS bt_trades (run_id BIGINT, trade JSON)""")
            c.execute("""CREATE TABLE IF NOT EXISTS bt_blocked (run_id BIGINT, item JSON)""")
            c.execute("""CREATE TABLE IF NOT EXISTS bt_experiments (
                experiment VARCHAR PRIMARY KEY, title VARCHAR, status VARCHAR, verdict VARCHAR,
                result JSON, created_at VARCHAR, updated_at VARCHAR)""")
            c.execute("""CREATE TABLE IF NOT EXISTS bt_holdout_log (experiment VARCHAR, unlocked_at VARCHAR, note VARCHAR)""")

    def _conn(self):
        import time as _time

        class _C:
            def __enter__(s):
                _LOCK.acquire()
                deadline = _time.time() + 30.0
                while True:  # başka süreç (API ↔ koşu işi) dosyayı kısa süre kilitleyebilir
                    try:
                        s.c = duckdb.connect(str(self.path))
                        return s.c
                    except duckdb.IOException as e:
                        if "lock" not in str(e).lower() or _time.time() > deadline:
                            _LOCK.release()
                            raise
                        _time.sleep(0.2)

            def __exit__(s, *a):
                s.c.close()
                _LOCK.release()
        return _C()

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def save_run(self, spec, metrics: Dict[str, Any], trades: List[Dict[str, Any]], blocked: List[Dict[str, Any]],
                 git_commit: str, data_hash: str, extra: Optional[Dict[str, Any]] = None) -> int:
        with self._conn() as c:
            rid = c.execute("SELECT nextval('bt_run_seq')").fetchone()[0]
            c.execute("INSERT INTO bt_runs VALUES (?,?,?,?,?,?,?,?,?,?)",
                      [rid, spec.name, spec.arm, spec.spec_hash(), spec.model_dump_json(), git_commit, data_hash,
                       self._now(), json.dumps(metrics, default=str), json.dumps(extra or {}, default=str)])
            if trades:
                c.executemany("INSERT INTO bt_trades VALUES (?, ?)", [[rid, json.dumps(t, default=str)] for t in trades])
            if blocked:
                c.executemany("INSERT INTO bt_blocked VALUES (?, ?)", [[rid, json.dumps(b, default=str)] for b in blocked])
        return int(rid)

    def get_run(self, rid: int, with_trades: bool = True) -> Optional[Dict[str, Any]]:
        with self._conn() as c:
            r = c.execute("SELECT id, experiment, arm, spec_hash, spec, git_commit, data_hash, created_at, metrics, extra "
                          "FROM bt_runs WHERE id = ?", [rid]).fetchone()
            if not r:
                return None
            out = {"id": r[0], "experiment": r[1], "arm": r[2], "spec_hash": r[3], "spec": json.loads(r[4]),
                   "git_commit": r[5], "data_hash": r[6], "created_at": r[7], "metrics": json.loads(r[8]),
                   "extra": json.loads(r[9])}
            if with_trades:
                out["trades"] = [json.loads(x[0]) for x in c.execute("SELECT trade FROM bt_trades WHERE run_id = ?", [rid]).fetchall()]
                out["blocked"] = [json.loads(x[0]) for x in c.execute("SELECT item FROM bt_blocked WHERE run_id = ?", [rid]).fetchall()]
            return out

    def list_runs(self, experiment: Optional[str] = None) -> List[Dict[str, Any]]:
        q = "SELECT id, experiment, arm, created_at, metrics, git_commit FROM bt_runs"
        args: list = []
        if experiment:
            q += " WHERE experiment = ?"
            args.append(experiment)
        with self._conn() as c:
            rows = c.execute(q + " ORDER BY id DESC", args).fetchall()
        return [{"id": r[0], "experiment": r[1], "arm": r[2], "created_at": r[3], "metrics": json.loads(r[4]),
                 "git_commit": r[5]} for r in rows]

    def trial_count(self, experiment: str) -> int:
        with self._conn() as c:
            return int(c.execute("SELECT count(*) FROM bt_runs WHERE experiment = ?", [experiment]).fetchone()[0])

    def upsert_experiment(self, experiment: str, title: str, status: str, verdict: Optional[str] = None,
                          result: Optional[Dict[str, Any]] = None) -> None:
        now = self._now()
        with self._conn() as c:
            ex = c.execute("SELECT created_at FROM bt_experiments WHERE experiment = ?", [experiment]).fetchone()
            if ex:
                c.execute("UPDATE bt_experiments SET title=?, status=?, verdict=?, result=?, updated_at=? WHERE experiment=?",
                          [title, status, verdict, json.dumps(result or {}, default=str), now, experiment])
            else:
                c.execute("INSERT INTO bt_experiments VALUES (?,?,?,?,?,?,?)",
                          [experiment, title, status, verdict, json.dumps(result or {}, default=str), now, now])

    def trial_count_total(self) -> int:
        """Tamamlanmış A/B karşılaştırma sayısı (OOS + kilitli dönem; taslak ve geçersiz hariç)."""
        n = 0
        for e in self.experiments():
            if e["status"] == "geçersiz":
                continue
            n += sum(1 for k in ("oos_result", "holdout_result") if k in (e["result"] or {}))
        return n

    def invalidate_experiment(self, experiment: str, reason: str) -> None:
        """Ön kaydı hatalı deneyi 'geçersiz' yapar: karar (verdict) silinir, ölçüm sonucu kanıt olarak kalır."""
        ex = next((e for e in self.experiments() if e["experiment"] == experiment), None)
        if ex is None:
            raise KeyError(experiment)
        result = {**(ex["result"] or {}), "invalid_reason": reason, "previous_verdict": ex["verdict"],
                  "invalidated_at": self._now()}
        self.upsert_experiment(experiment, ex["title"], "geçersiz", None, result)

    def experiments(self) -> List[Dict[str, Any]]:
        with self._conn() as c:
            rows = c.execute("SELECT experiment, title, status, verdict, result, created_at, updated_at "
                             "FROM bt_experiments ORDER BY experiment").fetchall()
        return [{"experiment": r[0], "title": r[1], "status": r[2], "verdict": r[3], "result": json.loads(r[4] or "{}"),
                 "created_at": r[5], "updated_at": r[6]} for r in rows]

    def unlock_holdout(self, experiment: str, note: str = "") -> None:
        with self._conn() as c:
            if c.execute("SELECT 1 FROM bt_holdout_log WHERE experiment = ?", [experiment]).fetchone():
                raise HoldoutAlreadyUsed(f"{experiment} için kilitli dönem zaten bir kez açıldı")
            c.execute("INSERT INTO bt_holdout_log VALUES (?,?,?)", [experiment, self._now(), note])

    def holdout_log(self) -> List[Dict[str, Any]]:
        with self._conn() as c:
            rows = c.execute("SELECT experiment, unlocked_at, note FROM bt_holdout_log ORDER BY unlocked_at").fetchall()
        return [{"experiment": r[0], "at": r[1], "note": r[2]} for r in rows]
