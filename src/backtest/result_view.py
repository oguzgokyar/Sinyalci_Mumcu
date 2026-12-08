"""Read-only multi-symbol result view service for Backtest Lab.

Reuses existing pipeline/metrics/stats functions without mutating stored runs,
trades, blocked records, or experiment verdicts.
"""
from __future__ import annotations

import copy
import math
import threading
import time
from collections import OrderedDict
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

from src.backtest.eval import metrics
from src.backtest.test_info import build_test_info
from src.backtest.pipeline import apply_cost_mult, compare_trades, summarize_run

RESULT_VIEW_VERSION = 2
_CACHE_MAX_SIZE = 16
_CACHE_TTL_SEC = 60.0


class ResultViewError(ValueError):
    """Base error for result view validation."""


class UnknownSymbolError(ResultViewError):
    """Raised when one or more requested symbols are outside the run/experiment universe."""

    def __init__(self, unknown: Sequence[str], available: Sequence[str]):
        self.unknown = list(unknown)
        self.available = list(available)
        super().__init__(f"Bilinmeyen parite: {', '.join(self.unknown)}")


class EmptySelectionError(ResultViewError):
    """Raised when an explicit symbol filter resolves to zero symbols."""


class _TTLCache:
    def __init__(self, maxsize: int = _CACHE_MAX_SIZE, ttl: float = _CACHE_TTL_SEC):
        self.maxsize = maxsize
        self.ttl = ttl
        self._lock = threading.Lock()
        self._data: OrderedDict[Tuple[Any, ...], Tuple[float, Dict[str, Any]]] = OrderedDict()

    def get(self, key: Tuple[Any, ...]) -> Optional[Dict[str, Any]]:
        now = time.monotonic()
        with self._lock:
            item = self._data.get(key)
            if item is None:
                return None
            ts, val = item
            if now - ts > self.ttl:
                del self._data[key]
                return None
            self._data.move_to_end(key)
            return copy.deepcopy(val)

    def set(self, key: Tuple[Any, ...], val: Dict[str, Any]) -> None:
        now = time.monotonic()
        with self._lock:
            self._data[key] = (now, copy.deepcopy(val))
            self._data.move_to_end(key)
            while len(self._data) > self.maxsize:
                self._data.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()


_VIEW_CACHE = _TTLCache()


def clear_result_view_cache() -> None:
    _VIEW_CACHE.clear()


def _sanitize_finite(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _sanitize_finite(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_finite(v) for v in obj]
    if isinstance(obj, (np.bool_, bool)):
        return bool(obj)
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        f = float(obj)
        return f if math.isfinite(f) else None
    return obj


def _ordered_unique(items: Iterable[str]) -> List[str]:
    seen = set()
    out: List[str] = []
    for raw in items:
        s = str(raw or "").strip().upper()
        if s and s not in seen:
            seen.add(s)
            out.append(s)
    return out


def _collect_universe(runs: Sequence[Dict[str, Any]]) -> List[str]:
    spec_syms: List[str] = []
    data_syms: List[str] = []
    for r in runs:
        spec = r.get("spec") or {}
        spec_syms.extend(spec.get("symbols") or [])
        for t in r.get("trades") or []:
            if t.get("symbol"):
                data_syms.append(t["symbol"])
        for b in r.get("blocked") or []:
            if b.get("symbol"):
                data_syms.append(b["symbol"])
    return _ordered_unique(spec_syms + sorted(_ordered_unique(data_syms)))


def _resolve_selection(
    symbols: Optional[Sequence[str]],
    universe: List[str],
) -> Dict[str, Any]:
    if symbols is None:
        return {
            "mode": "all",
            "is_filtered": False,
            "requested_symbols": [],
            "selected_symbols": list(universe),
            "available_symbols": list(universe),
            "label": "Tümü",
        }

    flat: List[str] = []
    for item in symbols:
        if item is None:
            continue
        for part in str(item).split(","):
            s = part.strip().upper()
            if s:
                flat.append(s)
    requested = _ordered_unique(flat)
    if not requested:
        raise EmptySelectionError("En az bir parite seçin")

    universe_set = set(universe)
    unknown = [s for s in requested if s not in universe_set]
    if unknown:
        raise UnknownSymbolError(unknown, universe)

    if set(requested) == universe_set:
        return {
            "mode": "all",
            "is_filtered": False,
            "requested_symbols": requested,
            "selected_symbols": list(universe),
            "available_symbols": list(universe),
            "label": "Tümü",
        }

    ordered_selected = [s for s in universe if s in set(requested)]
    return {
        "mode": "filtered",
        "is_filtered": True,
        "requested_symbols": requested,
        "selected_symbols": ordered_selected,
        "available_symbols": list(universe),
        "label": " + ".join(ordered_selected),
    }


def _parse_iso_dt(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _build_equity(trades: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    closed: List[Tuple[float, int, str, float]] = []
    for idx, t in enumerate(trades):
        if t.get("status") != "CLOSED" or t.get("r_net") is None:
            continue
        exit_time = t.get("exit_time")
        if not exit_time:
            continue
        try:
            dt = _parse_iso_dt(exit_time)
            if dt is None:
                continue
            ts_sec = int(dt.timestamp())
            r_val = float(t["r_net"])
        except Exception:
            continue
        if not math.isfinite(r_val):
            continue
        closed.append((dt.timestamp(), idx, exit_time, r_val))

    closed.sort(key=lambda item: (item[0], item[1]))
    out: List[Dict[str, Any]] = []
    last_sec: Optional[int] = None
    cum = 0.0
    for timestamp, _idx, exit_time, r_val in closed:
        ts_sec = int(timestamp)
        cum += r_val
        pt = {"time": exit_time, "r": round(cum, 4)}
        if last_sec is not None and ts_sec == last_sec and out:
            out[-1] = pt
        else:
            out.append(pt)
            last_sec = ts_sec
    return out


def _filter_blocked(
    blocked: List[Dict[str, Any]],
    selected_set: set,
    is_filtered: bool,
) -> Tuple[Dict[str, int], int, int, str]:
    counts: Dict[str, int] = {}
    total_matched = 0
    unattributed = 0
    for b in blocked:
        reason = b.get("reason") or "?"
        sym = str(b.get("symbol") or "").strip().upper()
        if not sym:
            unattributed += 1
            if not is_filtered:
                counts[reason] = counts.get(reason, 0) + 1
                total_matched += 1
            continue
        if not is_filtered or sym in selected_set:
            counts[reason] = counts.get(reason, 0) + 1
            total_matched += 1

    if not blocked or unattributed == 0:
        coverage = "complete"
    elif unattributed == len(blocked):
        coverage = "none"
    else:
        coverage = "partial"
    return counts, total_matched, unattributed, coverage


def _build_arm_payload(
    run: Dict[str, Any],
    arm_label: str,
    selected_set: set,
    is_filtered: bool,
) -> Tuple[Dict[str, Any], List[Dict[str, Any]], str]:
    rid = int(run["id"])
    spec = run.get("spec") or {}
    cost_mult = float(spec.get("cost_mult", 1.0) or 1.0)
    raw_trades = run.get("trades") or []
    raw_blocked = run.get("blocked") or []

    if is_filtered:
        filtered_raw = [copy.deepcopy(t) for t in raw_trades if str(t.get("symbol") or "").strip().upper() in selected_set]
    else:
        filtered_raw = copy.deepcopy(raw_trades)

    effective_trades = apply_cost_mult(filtered_raw, cost_mult) if cost_mult != 1.0 else copy.deepcopy(filtered_raw)

    if is_filtered:
        summary = summarize_run(filtered_raw, cost_mult=cost_mult)
        summary["accounting"] = None
    else:
        stored_metrics = copy.deepcopy(run.get("metrics") or {})
        computed = summarize_run(filtered_raw, cost_mult=cost_mult)
        summary = {**computed, **stored_metrics}
        if isinstance(stored_metrics.get("net"), dict):
            summary["net"] = {**computed["net"], **stored_metrics["net"]}
        if isinstance(stored_metrics.get("gross"), dict):
            summary["gross"] = {**computed["gross"], **stored_metrics["gross"]}
        if "accounting" not in summary:
            summary["accounting"] = None

    blocked_counts, blocked_total, blocked_unattributed, coverage = _filter_blocked(
        raw_blocked, selected_set, is_filtered
    )
    if is_filtered or "blocked_counts" not in summary:
        summary["blocked_counts"] = blocked_counts

    closed_pnl = round(
        float(sum(t.get("pnl") or 0.0 for t in effective_trades if t.get("status") == "CLOSED")),
        2,
    )
    summary["selected_pnl_usd"] = closed_pnl

    equity = _build_equity(effective_trades)
    replay_trades = [{**t, "run_id": rid, "arm": arm_label} for t in effective_trades]

    payload = {
        "run_id": rid,
        "arm": arm_label,
        "cost_mult": cost_mult,
        "summary": summary,
        "equity": equity,
        "trades": replay_trades,
        "blocked_total": blocked_total,
        "blocked_unattributed": blocked_unattributed,
    }
    return payload, effective_trades, coverage


def build_run_result_view(run: Dict[str, Any], symbols: Optional[Sequence[str]] = None) -> Dict[str, Any]:
    universe = _collect_universe([run])
    selection = _resolve_selection(symbols, universe)
    rid = int(run["id"])
    cache_key = (
        "run",
        rid,
        run.get("spec_hash"),
        run.get("created_at"),
        selection["mode"],
        tuple(selection["selected_symbols"]),
        RESULT_VIEW_VERSION,
    )
    cached = _VIEW_CACHE.get(cache_key)
    if cached is not None:
        return cached

    is_filtered = selection["is_filtered"]
    selected_set = set(selection["selected_symbols"])
    arm_a, effective_a, coverage = _build_arm_payload(run, run.get("arm") or "A", selected_set, is_filtered)

    warnings: List[str] = []
    if is_filtered:
        warnings.append(
            "Kayıtlı koşunun seçili parite alt kümesi: bağımsız yeniden backtest değildir; "
            "V3 muhasebe onayı yalnızca tüm koşuya aittir."
        )
        if arm_a["blocked_unattributed"] > 0:
            warnings.append(
                f"Sembol bilgisi olmayan {arm_a['blocked_unattributed']} engelleme kaydı alt küme sayımına dahil edilmedi."
            )

    spec = run.get("spec") or {}
    closed_a = [t for t in effective_a if t.get("status") == "CLOSED" and t.get("r_net") is not None]
    result = _sanitize_finite(
        {
            "kind": "run",
            "test_info": build_test_info(run),
            "version": RESULT_VIEW_VERSION,
            "selection": selection,
            "source": {
                "run_id": rid,
                "experiment": run.get("experiment"),
                "arm": run.get("arm") or "A",
                "period": "run",
                "start": spec.get("start"),
                "end": spec.get("end"),
                "run_a_id": None,
                "run_b_id": None,
                "run_ids": [rid],
                "created_at": run.get("created_at"),
                "spec_hash": run.get("spec_hash"),
            },
            "arms": {"A": arm_a},
            "comparison": None,
            "formal_verdict": None,
            "availability": {
                "has_trades_a": len(closed_a) > 0,
                "has_trades_b": None,
                "has_vs_random_a": arm_a["summary"].get("vs_random") is not None,
                "has_vs_random_b": None,
                "has_comparison": False,
                "accounting_is_global": not is_filtered,
                "blocked_symbol_coverage": coverage,
            },
            "warnings": warnings,
        }
    )
    _VIEW_CACHE.set(cache_key, result)
    return copy.deepcopy(result)


def _combine_coverage(cov_a: str, cov_b: str) -> str:
    if cov_a == "complete" and cov_b == "complete":
        return "complete"
    if cov_a == "none" and cov_b == "none":
        return "none"
    return "partial"


def build_experiment_result_view(
    run_a: Dict[str, Any],
    run_b: Dict[str, Any],
    experiment: Dict[str, Any],
    symbols: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    res = experiment.get("result") or {}
    period_key = "holdout_result" if "holdout_result" in res else ("oos_result" if "oos_result" in res else None)
    period_name = "holdout" if period_key == "holdout_result" else "oos"
    stored_cmp = (res.get(period_key) or {}) if period_key else {}

    universe = _collect_universe([run_a, run_b])
    selection = _resolve_selection(symbols, universe)
    rid_a, rid_b = int(run_a["id"]), int(run_b["id"])
    cache_key = (
        "exp",
        experiment.get("experiment"),
        period_name,
        rid_a,
        run_a.get("spec_hash"),
        run_a.get("created_at"),
        rid_b,
        run_b.get("spec_hash"),
        run_b.get("created_at"),
        experiment.get("updated_at"),
        selection["mode"],
        tuple(selection["selected_symbols"]),
        RESULT_VIEW_VERSION,
    )
    cached = _VIEW_CACHE.get(cache_key)
    if cached is not None:
        return cached

    is_filtered = selection["is_filtered"]
    selected_set = set(selection["selected_symbols"])
    arm_a, effective_a, cov_a = _build_arm_payload(run_a, "A", selected_set, is_filtered)
    arm_b, effective_b, cov_b = _build_arm_payload(run_b, "B", selected_set, is_filtered)

    closed_a = [t for t in effective_a if t.get("status") == "CLOSED" and t.get("r_net") is not None]
    closed_b = [t for t in effective_b if t.get("status") == "CLOSED" and t.get("r_net") is not None]

    cmp_kind = stored_cmp.get("kind") or res.get("kind") or "performance"
    eval_kind = "risk" if cmp_kind == "risk" else "performance"

    if not is_filtered and "delta" in stored_cmp and "verdict" in stored_cmp:
        comparison: Dict[str, Any] = {
            "kind": eval_kind,
            "status": "ok",
            "is_exploratory": False,
            "label": "Özgün deney karşılaştırması",
            "delta": copy.deepcopy(stored_cmp.get("delta")),
            "walkforward": copy.deepcopy(stored_cmp.get("walkforward") or []),
            "wf_positive_frac": stored_cmp.get("wf_positive_frac"),
            "max_dd_a": stored_cmp.get("max_dd_a"),
            "max_dd_b": stored_cmp.get("max_dd_b"),
            "verdict": copy.deepcopy(stored_cmp.get("verdict")),
        }
    elif not closed_a or not closed_b:
        va = np.array([t["r_net"] for t in closed_a], float)
        vb = np.array([t["r_net"] for t in closed_b], float)
        comparison = {
            "kind": eval_kind,
            "status": "insufficient_data",
            "is_exploratory": is_filtered,
            "label": "Keşif amaçlı alt küme değerlendirmesi" if is_filtered else "Özgün deney karşılaştırması",
            "delta": None,
            "walkforward": [],
            "wf_positive_frac": None,
            "max_dd_a": round(metrics.max_drawdown(va), 3) if closed_a else None,
            "max_dd_b": round(metrics.max_drawdown(vb), 3) if closed_b else None,
            "verdict": {
                "verdict": "yetersiz_veri",
                "reasons": ["Karşılaştırma için en az bir kolda kapalı işlem yok"],
            },
        }
    else:
        spec_a = run_a.get("spec") or {}
        start_dt = _parse_iso_dt(spec_a.get("start"))
        end_dt = _parse_iso_dt(spec_a.get("end"))
        if start_dt is None or end_dt is None:
            all_times = sorted(t["entry_time"] for t in (closed_a + closed_b) if t.get("entry_time"))
            start_dt = _parse_iso_dt(all_times[0]) if all_times else None
            end_dt = _parse_iso_dt(all_times[-1]) if all_times else None
        if start_dt is None:
            start_dt = datetime.now(timezone.utc)
        if end_dt is None:
            end_dt = datetime.now(timezone.utc)
        cmp = compare_trades(effective_a, effective_b, start_dt, end_dt, kind=eval_kind)
        comparison = {
            **cmp,
            "status": "ok",
            "is_exploratory": is_filtered,
            "label": "Keşif amaçlı alt küme değerlendirmesi" if is_filtered else "Özgün deney karşılaştırması",
        }

    warnings: List[str] = []
    if is_filtered:
        warnings.append(
            "Kayıtlı deneyin seçili parite alt kümesi: keşif amaçlıdır; "
            "resmi deney kararı ve V3 muhasebe onayı yalnızca tüm koşuya aittir."
        )
        unattrib = arm_a["blocked_unattributed"] + arm_b["blocked_unattributed"]
        if unattrib > 0:
            warnings.append(
                f"Sembol bilgisi olmayan {unattrib} engelleme kaydı alt küme sayımına dahil edilmedi."
            )
    if comparison["status"] == "insufficient_data":
        warnings.append("Seçili paritelerde en az bir kolda kapalı işlem olmadığı için A/B karşılaştırması üretilemedi.")

    spec_a = run_a.get("spec") or {}
    formal_verdict = {
        "experiment": experiment.get("experiment"),
        "status": experiment.get("status"),
        "verdict": experiment.get("verdict"),
        "reasons": (stored_cmp.get("verdict") or {}).get("reasons") or [],
        "trials": stored_cmp.get("trials"),
        "trials_total": stored_cmp.get("trials_total"),
        "holdout_used": bool(res.get("holdout_used")),
        "period": period_name,
    }

    result = _sanitize_finite(
        {
            "kind": "experiment",
            "test_info": build_test_info(run_a, run_b),
            "version": RESULT_VIEW_VERSION,
            "selection": selection,
            "source": {
                "run_id": None,
                "experiment": experiment.get("experiment"),
                "arm": None,
                "period": period_name,
                "start": spec_a.get("start"),
                "end": spec_a.get("end"),
                "run_a_id": rid_a,
                "run_b_id": rid_b,
                "run_ids": [rid_a, rid_b],
                "created_at": run_b.get("created_at") or run_a.get("created_at"),
                "spec_hash": f"{run_a.get('spec_hash') or ''}:{run_b.get('spec_hash') or ''}",
            },
            "arms": {"A": arm_a, "B": arm_b},
            "comparison": comparison,
            "formal_verdict": formal_verdict,
            "availability": {
                "has_trades_a": len(closed_a) > 0,
                "has_trades_b": len(closed_b) > 0,
                "has_vs_random_a": arm_a["summary"].get("vs_random") is not None,
                "has_vs_random_b": arm_b["summary"].get("vs_random") is not None,
                "has_comparison": comparison["status"] == "ok",
                "accounting_is_global": not is_filtered,
                "blocked_symbol_coverage": _combine_coverage(cov_a, cov_b),
            },
            "warnings": warnings,
        }
    )
    _VIEW_CACHE.set(cache_key, result)
    return copy.deepcopy(result)
