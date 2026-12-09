"""Backtest Lab saatlik analiz görünümü (salt okunur).

Saklı koşu işlemlerinden `eval.hourly` raporunu üretir; sembol seçimi result-view ile AYNI kuralları kullanır
(`_resolve_selection`), böylece iki ekranın işlem sayıları birebir tutar. Motor yeniden çalışmaz, kayıt yazılmaz.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from src.backtest.eval import hourly
from src.backtest.result_view import ResultViewError, _collect_universe, _resolve_selection, _TTLCache

HOURLY_VIEW_VERSION = 1
_CACHE = _TTLCache(maxsize=16, ttl=300.0)


def clear_hourly_cache() -> None:
    _CACHE.clear()


def _check_tz(tz: str) -> str:
    tz = (tz or "utc").lower()
    if tz not in hourly.TZ_OFFSETS:
        raise ResultViewError(f"Geçersiz saat dilimi: {tz} (utc | tsi)")
    return tz


def _arm_trades(run: Dict[str, Any], selected: Sequence[str]) -> List[Dict[str, Any]]:
    sel = set(selected)
    return [t for t in (run.get("trades") or []) if str(t.get("symbol") or "").strip().upper() in sel]


def _cost_mult(run: Dict[str, Any]) -> float:
    return float((run.get("spec") or {}).get("cost_mult", 1.0) or 1.0)


def build_run_hourly(run: Dict[str, Any], symbols: Optional[Sequence[str]] = None, tz: str = "utc",
                     split: str = hourly.DEFAULT_SPLIT) -> Dict[str, Any]:
    tz = _check_tz(tz)
    sel = _resolve_selection(symbols, _collect_universe([run]))
    key = ("run", int(run["id"]), tuple(sel["selected_symbols"]), tz, split)
    hit = _CACHE.get(key)
    if hit is not None:
        return hit
    rep = hourly.build_report(_arm_trades(run, sel["selected_symbols"]), tz=tz, split=split,
                              cost_mult=_cost_mult(run))
    out = {"version": HOURLY_VIEW_VERSION, "kind": "run", "run_id": int(run["id"]), "tz": tz, "split": split,
           "selection": sel, "arms": {"A": rep}}
    _CACHE.set(key, out)
    return out


def build_experiment_hourly(run_a: Dict[str, Any], run_b: Dict[str, Any], code: str,
                            symbols: Optional[Sequence[str]] = None, tz: str = "utc",
                            split: str = hourly.DEFAULT_SPLIT) -> Dict[str, Any]:
    tz = _check_tz(tz)
    sel = _resolve_selection(symbols, _collect_universe([run_a, run_b]))
    key = ("exp", code, int(run_a["id"]), int(run_b["id"]), tuple(sel["selected_symbols"]), tz, split)
    hit = _CACHE.get(key)
    if hit is not None:
        return hit
    ta, tb = _arm_trades(run_a, sel["selected_symbols"]), _arm_trades(run_b, sel["selected_symbols"])
    ca, cb = _cost_mult(run_a), _cost_mult(run_b)
    out = {"version": HOURLY_VIEW_VERSION, "kind": "experiment", "code": code, "run_a": int(run_a["id"]),
           "run_b": int(run_b["id"]), "tz": tz, "split": split, "selection": sel,
           "arms": {"A": hourly.build_report(ta, tz=tz, split=split, cost_mult=ca),
                    "B": hourly.build_report(tb, tz=tz, split=split, cost_mult=cb)},
           "delta": hourly.hourly_delta(ta, tb, tz=tz, cost_mult_a=ca, cost_mult_b=cb)}
    _CACHE.set(key, out)
    return out
