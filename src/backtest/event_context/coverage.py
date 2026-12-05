"""Tarihsel takvim kapsaması: eksik/hatalı aralık asla COMPLETE/yok sayılmaz."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from src.backtest.event_context.store import (
    active_dataset_version,
    event_currencies_for,
    open_readonly_sqlite,
    read_manifest,
)


def _to_ts(dt: datetime) -> int:
    return int((dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).timestamp())


def _merge_intervals(intervals: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
    if not intervals:
        return []
    ordered = sorted(intervals)
    merged = [ordered[0]]
    for s, e in ordered[1:]:
        ps, pe = merged[-1]
        if s <= pe:
            merged[-1] = (ps, max(pe, e))
        else:
            merged.append((s, e))
    return merged


def _covers_interval(merged: List[Tuple[int, int]], start_ts: int, end_ts: int) -> bool:
    for s, e in merged:
        if s <= start_ts and e >= end_ts:
            return True
    return False


def coverage_for(
    symbol_or_currencies: Union[str, Sequence[str]],
    start_dt: datetime,
    end_dt: datetime,
    *,
    dataset_version: Optional[str] = None,
    base_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """İstenen sembol/para birimleri ve UTC aralığı için takvim kapsamını döner."""
    ccys = (
        event_currencies_for(symbol_or_currencies)
        if isinstance(symbol_or_currencies, str)
        else list(dict.fromkeys(str(c).upper() for c in symbol_or_currencies))
    )
    ver = dataset_version or active_dataset_version(base_dir)
    if not ver:
        return {
            "status": "UNKNOWN",
            "reason": "NO_DATASET",
            "dataset_version": None,
            "currencies": ccys,
            "missing_currencies": ccys,
            "covered_ratio": 0.0,
        }

    manifest = read_manifest(ver, base_dir)
    if not manifest:
        return {
            "status": "UNKNOWN",
            "reason": "NO_MANIFEST",
            "dataset_version": ver,
            "currencies": ccys,
            "missing_currencies": ccys,
            "covered_ratio": 0.0,
        }

    snap_ccys = {str(c).upper() for c in (manifest.get("currencies_snapshot") or [])}
    missing_ccys = [c for c in ccys if c not in snap_ccys]
    if missing_ccys:
        return {
            "status": "UNKNOWN",
            "reason": "CURRENCY_NOT_IN_SCOPE",
            "dataset_version": ver,
            "currencies": ccys,
            "missing_currencies": missing_ccys,
            "covered_ratio": 0.0,
        }

    s_ts, e_ts = _to_ts(start_dt), _to_ts(end_dt)
    if e_ts <= s_ts:
        e_ts = s_ts + 1

    conn = open_readonly_sqlite(ver, base_dir)
    if conn is None:
        return {
            "status": "UNKNOWN",
            "reason": "NO_SQLITE",
            "dataset_version": ver,
            "currencies": ccys,
            "missing_currencies": [],
            "covered_ratio": 0.0,
        }

    try:
        rows = conn.execute(
            "SELECT chunk_id, start_ts, end_ts, status, event_count, truncation_suspected "
            "FROM coverage WHERE end_ts > ? AND start_ts < ? ORDER BY start_ts ASC",
            (s_ts, e_ts),
        ).fetchall()
    finally:
        conn.close()

    if not rows:
        return {
            "status": "UNKNOWN",
            "reason": "NO_CHUNKS_FOR_RANGE",
            "dataset_version": ver,
            "currencies": ccys,
            "missing_currencies": [],
            "covered_ratio": 0.0,
        }

    complete_iv: List[Tuple[int, int]] = []
    partial_iv: List[Tuple[int, int]] = []
    failed_chunks: List[str] = []
    for r in rows:
        cs = max(s_ts, int(r["start_ts"]))
        ce = min(e_ts, int(r["end_ts"]))
        if ce <= cs:
            continue
        st = str(r["status"]).upper()
        if st == "COMPLETE" and not r["truncation_suspected"]:
            complete_iv.append((cs, ce))
        elif st in ("COMPLETE", "PARTIAL"):
            partial_iv.append((cs, ce))
        else:
            failed_chunks.append(str(r["chunk_id"]))

    merged_complete = _merge_intervals(complete_iv)
    covered_sec = sum(e - s for s, e in merged_complete)
    total_sec = max(1, e_ts - s_ts)
    ratio = round(min(1.0, covered_sec / total_sec), 4)

    if _covers_interval(merged_complete, s_ts, e_ts) and not failed_chunks and not partial_iv:
        status = "COMPLETE"
        reason = "OK"
    elif covered_sec > 0 or partial_iv:
        status = "PARTIAL"
        reason = "INCOMPLETE_OR_GAP"
    else:
        status = "UNKNOWN"
        reason = "FAILED_OR_MISSING_CHUNKS"

    return {
        "status": status,
        "reason": reason,
        "dataset_version": ver,
        "currencies": ccys,
        "missing_currencies": [],
        "covered_ratio": ratio,
        "failed_chunks": failed_chunks,
    }


def coverage_summary(
    *,
    dataset_version: Optional[str] = None,
    base_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Mevcut veri setinin aylık × para birimi kapsama tablosunu döner."""
    ver = dataset_version or active_dataset_version(base_dir)
    if not ver:
        return {"dataset_version": None, "status": "UNKNOWN", "manifest": None, "months": []}

    manifest = read_manifest(ver, base_dir)
    conn = open_readonly_sqlite(ver, base_dir)
    if conn is None or manifest is None:
        return {"dataset_version": ver, "status": "UNKNOWN", "manifest": manifest, "months": []}

    try:
        chunks = conn.execute(
            "SELECT chunk_id, start_utc, end_utc, status, event_count, truncation_suspected "
            "FROM coverage ORDER BY start_ts ASC"
        ).fetchall()
        ev_counts = conn.execute(
            "SELECT substr(scheduled_at_utc, 1, 7) AS ym, currency, count(*) AS cnt "
            "FROM events WHERE scheduled_at_utc IS NOT NULL "
            "GROUP BY ym, currency ORDER BY ym ASC"
        ).fetchall()
    finally:
        conn.close()

    by_month_ccy: Dict[str, Dict[str, int]] = defaultdict(dict)
    for row in ev_counts:
        if row["ym"]:
            by_month_ccy[row["ym"]][row["currency"]] = int(row["cnt"])

    month_status: Dict[str, List[str]] = defaultdict(list)
    for ch in chunks:
        ym = str(ch["start_utc"])[:7]
        month_status[ym].append(str(ch["status"]))

    months = []
    for ym in sorted(set(by_month_ccy.keys()) | set(month_status.keys())):
        sts = set(month_status.get(ym, []))
        st = "COMPLETE" if sts == {"COMPLETE"} else ("PARTIAL" if "COMPLETE" in sts or "PARTIAL" in sts else "UNKNOWN")
        months.append({
            "month": ym,
            "status": st,
            "by_currency": by_month_ccy.get(ym, {}),
        })

    return {
        "dataset_version": ver,
        "status": manifest.get("status", "UNKNOWN"),
        "manifest": manifest,
        "months": months,
    }
