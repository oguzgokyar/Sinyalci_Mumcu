"""İşlem zamanı ile ekonomik olay (±15 dk) ve seans aralıklarının kesin UTC ilişkilendirmesi."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

from src.backtest.event_context.models import NormalizedEvent
from src.backtest.event_context.sessions import session_intervals

NEWS_BEFORE_SEC = 15 * 60
NEWS_AFTER_SEC = 15 * 60


def _parse_dt(val: Any) -> datetime:
    if isinstance(val, datetime):
        return val.astimezone(timezone.utc) if val.tzinfo else val.replace(tzinfo=timezone.utc)
    s = str(val).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _iso_utc(ts: int) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _merge_ts_intervals(intervals: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
    if not intervals:
        return []
    ordered = sorted(intervals)
    out = [ordered[0]]
    for s, e in ordered[1:]:
        ps, pe = out[-1]
        if s <= pe:
            out[-1] = (ps, max(pe, e))
        else:
            out.append((s, e))
    return out


def _classify_instant(
    instant_ts: int,
    usable_events: Sequence[NormalizedEvent],
    *,
    before_sec: int,
    after_sec: int,
) -> Tuple[List[NormalizedEvent], Optional[str], Optional[float]]:
    matched: List[NormalizedEvent] = []
    best_delta_min: Optional[float] = None
    best_phase: Optional[str] = None

    for ev in usable_events:
        ev_ts = ev.scheduled_ts
        if ev_ts is None:
            continue
        if (ev_ts - before_sec) <= instant_ts <= (ev_ts + after_sec):
            matched.append(ev)
            delta_min = round((instant_ts - ev_ts) / 60.0, 2)
            if instant_ts == ev_ts:
                phase = "EVENT"
            elif instant_ts < ev_ts:
                phase = "PRE"
            else:
                phase = "POST"
            if best_delta_min is None or abs(delta_min) < abs(best_delta_min):
                best_delta_min = delta_min
                best_phase = phase

    return matched, best_phase, best_delta_min


def _m1_exit_touch_overlap(
    exit_ts: int,
    usable_events: Sequence[NormalizedEvent],
    *,
    before_sec: int,
    after_sec: int,
    coverage_status: str,
) -> str:
    """Runner çıkışları M1 kapanışında kaydedilir → [exit_ts - 60, exit_ts] aralığını sınar."""
    bar_s = exit_ts - 60
    bar_e = exit_ts
    inside_all = False
    touches_any = False

    for ev in usable_events:
        ev_ts = ev.scheduled_ts
        if ev_ts is None:
            continue
        ws, we = ev_ts - before_sec, ev_ts + after_sec
        ov_s = max(bar_s, ws)
        ov_e = min(bar_e, we)
        if ov_e >= ov_s:
            # Sınır teması veya kısmi kesişim → olası temas (tam saniye uydurulmaz)
            if ws <= bar_s and bar_e <= we:
                inside_all = True
            else:
                touches_any = True

    if inside_all:
        return "YES"
    if touches_any:
        return "POSSIBLE"
    if coverage_status != "COMPLETE":
        return "UNKNOWN"
    return "NO"


def attribute_trade(
    trade: Dict[str, Any],
    *,
    events: Sequence[NormalizedEvent],
    run_end_dt: Optional[datetime] = None,
    coverage_entry: Optional[Dict[str, Any]] = None,
    coverage_exit: Optional[Dict[str, Any]] = None,
    coverage_hold: Optional[Dict[str, Any]] = None,
    before_sec: int = NEWS_BEFORE_SEC,
    after_sec: int = NEWS_AFTER_SEC,
    rollover_mode: str = "utc_fixed",
    impacts: Optional[Sequence[str]] = ("HIGH", "MEDIUM"),
) -> Dict[str, Any]:
    """Tek işlemin haber ±15 dk ve seans maruziyetini kesin UTC saatleriyle hesaplar."""
    sym = str(trade["symbol"]).upper()
    entry_dt = _parse_dt(trade["entry_time"])
    entry_ts = int(entry_dt.timestamp())

    is_open = str(trade.get("status") or "").upper() != "CLOSED" or not trade.get("exit_time")
    if not is_open and trade.get("exit_time"):
        exit_dt = _parse_dt(trade["exit_time"])
        exit_ts: Optional[int] = int(exit_dt.timestamp())
        effective_end_ts = exit_ts
    else:
        exit_ts = None
        if run_end_dt is not None:
            effective_end_ts = max(entry_ts, int(_parse_dt(run_end_dt).timestamp()))
        else:
            effective_end_ts = entry_ts

    impact_set = {i.upper() for i in impacts} if impacts else None
    usable = [
        ev for ev in events
        if ev.scheduled_ts is not None
        and ev.time_precision in ("EXACT", "ESTIMATED")
        and (impact_set is None or ev.impact_normalized.upper() in impact_set)
    ]

    cov_e_st = str((coverage_entry or {}).get("status") or "UNKNOWN").upper()
    cov_x_st = str((coverage_exit or {}).get("status") or "UNKNOWN").upper()
    cov_h_st = str((coverage_hold or {}).get("status") or "UNKNOWN").upper()

    # 1. Giriş anı kontrolü
    entry_matches, entry_phase, entry_delta = _classify_instant(
        entry_ts, usable, before_sec=before_sec, after_sec=after_sec
    )
    if entry_matches:
        entry_in_news: Optional[bool] = True
        entry_news_state = "YES"
    elif cov_e_st == "COMPLETE":
        entry_in_news = False
        entry_news_state = "NO"
    else:
        entry_in_news = None
        entry_news_state = "UNKNOWN"

    # 2. Çıkış anı ve M1 temas aralığı
    if exit_ts is None:
        exit_matches: List[NormalizedEvent] = []
        exit_phase = None
        exit_delta = None
        exit_in_news: Optional[bool] = None
        exit_news_state = "OPEN"
        exit_touch_overlap = "OPEN"
    else:
        exit_matches, exit_phase, exit_delta = _classify_instant(
            exit_ts, usable, before_sec=before_sec, after_sec=after_sec
        )
        if exit_matches:
            exit_in_news = True
            exit_news_state = "YES"
        elif cov_x_st == "COMPLETE":
            exit_in_news = False
            exit_news_state = "NO"
        else:
            exit_in_news = None
            exit_news_state = "UNKNOWN"

        exit_touch_overlap = _m1_exit_touch_overlap(
            exit_ts,
            usable,
            before_sec=before_sec,
            after_sec=after_sec,
            coverage_status=cov_x_st,
        )

    # 3. Pozisyon açıkken maruziyet (union üzerinden, sıfır uç süresi hariç)
    overlaps: List[Tuple[int, int]] = []
    hold_events: List[NormalizedEvent] = []
    event_during_hold_hit = False

    for ev in usable:
        ev_ts = ev.scheduled_ts
        assert ev_ts is not None
        ws, we = ev_ts - before_sec, ev_ts + after_sec
        ov_s = max(entry_ts, ws)
        ov_e = min(effective_end_ts, we)
        if ov_e > ov_s:
            overlaps.append((ov_s, ov_e))
            hold_events.append(ev)
        if entry_ts <= ev_ts <= effective_end_ts:
            event_during_hold_hit = True

    merged_ov = _merge_ts_intervals(overlaps)
    exposure_seconds = sum(e - s for s, e in merged_ov)

    if overlaps:
        held_through: Optional[bool] = True
        hold_news_state = "YES"
    elif cov_h_st == "COMPLETE":
        held_through = False
        hold_news_state = "NO"
    else:
        held_through = None
        hold_news_state = "UNKNOWN"

    if event_during_hold_hit:
        event_during_hold: Optional[bool] = True
    elif cov_h_st == "COMPLETE":
        event_during_hold = False
    else:
        event_during_hold = None

    # 4. Seans maruziyeti
    eff_end_dt = datetime.fromtimestamp(max(entry_ts + 1, effective_end_ts), tz=timezone.utc)
    sess_iv = session_intervals(sym, entry_dt, eff_end_dt, rollover_mode=rollover_mode)

    def _tags_at(ts: int) -> List[str]:
        found = [iv["code"] for iv in sess_iv if iv["start_ts"] <= ts < iv["end_ts"]]
        return sorted(set(found)) if found else ["NORMAL"]

    entry_sess_tags = _tags_at(entry_ts)
    exit_sess_tags = _tags_at(exit_ts) if exit_ts is not None else ["OPEN"]
    held_over_weekend = any(
        iv["code"] == "INSTRUMENT_CLOSED"
        and "Hafta sonu" in iv["detail"]
        and iv["start_ts"] < effective_end_ts
        and iv["end_ts"] > entry_ts
        for iv in sess_iv
    )
    held_through_rollover = any(
        iv["code"] == "ROLLOVER" and iv["start_ts"] < effective_end_ts and iv["end_ts"] > entry_ts
        for iv in sess_iv
    )
    held_through_holiday = any(
        iv["code"] == "BANK_HOLIDAY" and iv["start_ts"] < effective_end_ts and iv["end_ts"] > entry_ts
        for iv in sess_iv
    )
    held_through_cash_close = any(
        iv["code"] == "CASH_SESSION_CLOSED" and iv["start_ts"] < effective_end_ts and iv["end_ts"] > entry_ts
        for iv in sess_iv
    )

    return {
        "entry_utc": _iso_utc(entry_ts),
        "exit_utc": _iso_utc(exit_ts) if exit_ts is not None else None,
        "effective_end_utc": _iso_utc(effective_end_ts),
        "entry_in_news_window": entry_in_news,
        "entry_news_state": entry_news_state,
        "entry_phase": entry_phase,
        "entry_delta_minutes": entry_delta,
        "entry_event_ids": [ev.event_id for ev in entry_matches],
        "exit_recorded_in_news_window": exit_in_news,
        "exit_news_state": exit_news_state,
        "exit_phase": exit_phase,
        "exit_delta_minutes": exit_delta,
        "exit_event_ids": [ev.event_id for ev in exit_matches],
        "exit_touch_overlap": exit_touch_overlap,
        "held_through_news_window": held_through,
        "hold_news_state": hold_news_state,
        "event_during_hold": event_during_hold,
        "exposure_seconds": exposure_seconds,
        "hold_event_ids": [ev.event_id for ev in hold_events],
        "entry_session_tags": entry_sess_tags,
        "exit_session_tags": exit_sess_tags,
        "held_over_weekend": held_over_weekend,
        "held_through_rollover": held_through_rollover,
        "held_through_holiday": held_through_holiday,
        "held_through_cash_close": held_through_cash_close,
    }
