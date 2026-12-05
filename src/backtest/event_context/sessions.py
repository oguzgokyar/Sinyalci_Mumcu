"""Seans, nakit borsa saati, banka tatili, rollover ve koşu kuralı bağlamı.

Mevcut `src/common/market_calendar.py` kurallarını tek kaynak olarak okur;
kopya takvim mantığı üretmez ve işlem yapılabilir/yapılamaz durumları ayrıştırır.
"""
from __future__ import annotations

import json
from datetime import datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from src.common import market_calendar as mc
from src.common.settings_schema import MarketCalendarGuardConfig
from src.ml.news_guard import symbol_currencies

_KNOWN_FX_CCYS = frozenset({"USD", "EUR", "GBP", "JPY", "CHF", "CAD", "AUD", "NZD"})

_NY_TRANSITIONS: Tuple[time, ...] = (
    time(0, 0),
    time(9, 30),
    time(13, 0),
    time(16, 0),
    time(16, 15),
    time(16, 50),
    time(17, 0),
    time(17, 15),
    time(18, 0),
    time(19, 0),
)
_UTC_TRANSITIONS: Tuple[time, ...] = (
    time(0, 0),
    time(20, 50),
    time(21, 16),
)


def _dt_utc(dt: datetime) -> datetime:
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _iso_utc(ts: int) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def is_known_calendar_symbol(symbol: str) -> bool:
    sym = (symbol or "").strip().upper()
    if not sym:
        return False
    if mc._is_cme(sym):
        return True
    ccys = symbol_currencies(sym)
    return len(ccys) == 2 and all(c in _KNOWN_FX_CCYS for c in ccys)


def _transition_points(s_ts: int, e_ts: int) -> List[int]:
    pts: Set[int] = {s_ts, e_ts}
    s_dt = datetime.fromtimestamp(s_ts, tz=timezone.utc)
    e_dt = datetime.fromtimestamp(e_ts, tz=timezone.utc)

    d_utc = s_dt.date() - timedelta(days=1)
    end_utc_d = e_dt.date() + timedelta(days=1)
    while d_utc <= end_utc_d:
        for t_obj in _UTC_TRANSITIONS:
            ts = int(datetime.combine(d_utc, t_obj, tzinfo=timezone.utc).timestamp())
            if s_ts < ts < e_ts:
                pts.add(ts)
        d_utc += timedelta(days=1)

    d_ny = (s_dt.astimezone(mc.NY)).date() - timedelta(days=1)
    end_ny_d = (e_dt.astimezone(mc.NY)).date() + timedelta(days=1)
    while d_ny <= end_ny_d:
        for t_obj in _NY_TRANSITIONS:
            ts = int(datetime.combine(d_ny, t_obj, tzinfo=mc.NY).timestamp())
            if s_ts < ts < e_ts:
                pts.add(ts)
        d_ny += timedelta(days=1)

    return sorted(pts)


def _is_nasdaq_cash_closed(dt: datetime) -> bool:
    t_ny = dt.astimezone(mc.NY)
    if t_ny.weekday() >= 5:
        return True
    if t_ny.date() in mc.holidays("USD", t_ny.year):
        return True
    hm = t_ny.time()
    return not (time(9, 30) <= hm < time(16, 0))


def _merge_tagged_intervals(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not items:
        return []
    grouped: Dict[Tuple[str, str, str, str], List[Dict[str, Any]]] = {}
    for it in items:
        key = (it["code"], it["detail"], it["basis"], str(it.get("rule_code") or ""))
        grouped.setdefault(key, []).append(it)

    merged_all: List[Dict[str, Any]] = []
    for sub in grouped.values():
        sub.sort(key=lambda x: (x["start_ts"], x["end_ts"]))
        cur = dict(sub[0])
        for nxt in sub[1:]:
            if nxt["start_ts"] <= cur["end_ts"]:
                cur["end_ts"] = max(cur["end_ts"], nxt["end_ts"])
                cur["end_utc"] = _iso_utc(cur["end_ts"])
            else:
                merged_all.append(cur)
                cur = dict(nxt)
        merged_all.append(cur)

    merged_all.sort(key=lambda x: (x["start_ts"], x["code"], x["detail"]))
    return merged_all


def session_intervals(
    symbol: str,
    start_dt: datetime,
    end_dt: datetime,
    *,
    rollover_mode: str = "utc_fixed",
    extra_holidays: Optional[Dict[Tuple[Any, Any], str]] = None,
    candle_times_utc: Optional[Sequence[int]] = None,
    tf_sec: int = 3600,
) -> List[Dict[str, Any]]:
    """Sembol için piyasa kapanışı, nakit seansı, banka tatili ve rollover aralıklarını döner."""
    sym = (symbol or "").strip().upper()
    s_ts = int(_dt_utc(start_dt).timestamp())
    e_ts = int(_dt_utc(end_dt).timestamp())
    if e_ts <= s_ts:
        return []

    if not is_known_calendar_symbol(sym):
        return [{
            "code": "SESSION_UNKNOWN",
            "detail": f"{sym} için doğrulanmış seans takvimi tanımlı değil",
            "basis": "UNKNOWN",
            "confidence": "UNKNOWN",
            "start_ts": s_ts,
            "end_ts": e_ts,
            "start_utc": _iso_utc(s_ts),
            "end_utc": _iso_utc(e_ts),
            "has_candles": None,
        }]

    pts = _transition_points(s_ts, e_ts)
    raw: List[Dict[str, Any]] = []
    is_idx = mc._is_index(sym)

    for a, b in zip(pts, pts[1:]):
        if b <= a:
            continue
        dt_probe = datetime.fromtimestamp(a, tz=timezone.utc)

        closed_reason = mc.market_closed(sym, dt_probe)
        if closed_reason:
            generalized = "CME erken durdu" in closed_reason
            raw.append({
                "code": "INSTRUMENT_CLOSED",
                "detail": closed_reason,
                "basis": "GENERALIZED" if generalized else "OFFICIAL_EXCHANGE",
                "confidence": "MEDIUM" if generalized else "HIGH",
                "start_ts": a,
                "end_ts": b,
                "start_utc": _iso_utc(a),
                "end_utc": _iso_utc(b),
            })

        if is_idx and _is_nasdaq_cash_closed(dt_probe):
            raw.append({
                "code": "CASH_SESSION_CLOSED",
                "detail": "Nasdaq nakit seansı kapalı (CFD/vadeli açık olabilir)",
                "basis": "OFFICIAL_EXCHANGE",
                "confidence": "HIGH",
                "start_ts": a,
                "end_ts": b,
                "start_utc": _iso_utc(a),
                "end_utc": _iso_utc(b),
            })

        hinfo = mc.holiday_info(sym, dt_probe, extra=extra_holidays)
        if hinfo and hinfo.kind == "closed":
            raw.append({
                "code": "BANK_HOLIDAY",
                "detail": f"{hinfo.ccy} {hinfo.name}",
                "basis": "OFFICIAL_EXCHANGE",
                "confidence": "HIGH",
                "start_ts": a,
                "end_ts": b,
                "start_utc": _iso_utc(a),
                "end_utc": _iso_utc(b),
            })

        if mc.in_rollover(dt_probe, rollover_mode):
            raw.append({
                "code": "ROLLOVER",
                "detail": f"Rollover ({mc.ROLLOVER_LABEL.get(rollover_mode, rollover_mode)})",
                "basis": "RUN_RULE",
                "confidence": "HIGH",
                "start_ts": a,
                "end_ts": b,
                "start_utc": _iso_utc(a),
                "end_utc": _iso_utc(b),
            })

    merged = _merge_tagged_intervals(raw)

    if candle_times_utc is not None:
        c_list = list(candle_times_utc)
        for iv in merged:
            iv_s, iv_e = iv["start_ts"], iv["end_ts"]
            iv["has_candles"] = any((c < iv_e and (c + tf_sec) > iv_s) for c in c_list)
    else:
        for iv in merged:
            iv["has_candles"] = None

    return merged


def run_policy_context(
    run: Dict[str, Any],
    symbol: str,
    start_dt: datetime,
    end_dt: datetime,
    *,
    extra_holidays: Optional[Dict[Tuple[Any, Any], str]] = None,
) -> List[Dict[str, Any]]:
    """Koşunun KENDİ `spec.kv`/`extra.kv` takvim kalkanı kuralına göre `RULE_BLOCK` aralıklarını döner."""
    sym = (symbol or "").strip().upper()
    s_ts = int(_dt_utc(start_dt).timestamp())
    e_ts = int(_dt_utc(end_dt).timestamp())
    if e_ts <= s_ts:
        return []

    spec = run.get("spec") or {}
    extra = run.get("extra") or {}
    kv = {**(extra.get("kv") or {}), **(spec.get("kv") or {})}

    cfg = MarketCalendarGuardConfig()
    raw_cfg = kv.get("market_calendar_guard")
    if raw_cfg:
        try:
            cfg = MarketCalendarGuardConfig.model_validate(
                json.loads(raw_cfg) if isinstance(raw_cfg, str) else raw_cfg
            )
        except Exception:
            cfg = MarketCalendarGuardConfig()

    if not cfg.enabled:
        return []

    pts = _transition_points(s_ts, e_ts)
    raw: List[Dict[str, Any]] = []
    for a, b in zip(pts, pts[1:]):
        if b <= a:
            continue
        dt_probe = datetime.fromtimestamp(a, tz=timezone.utc)
        blk = mc.evaluate(sym, dt_probe, cfg, extra=extra_holidays)
        if blk is not None:
            raw.append({
                "code": "RULE_BLOCK",
                "rule_code": blk.code,
                "detail": f"Koşu kuralı engeli ({blk.code}): {blk.detail}",
                "basis": "RUN_RULE",
                "confidence": "HIGH",
                "start_ts": a,
                "end_ts": b,
                "start_utc": _iso_utc(a),
                "end_utc": _iso_utc(b),
                "has_candles": None,
            })
    return _merge_tagged_intervals(raw)
