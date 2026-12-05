"""Salt-okunur backtest haber (±15 dk) ve seans bağlamı servisi + talep-üzerine özet işçisi.

Kurallar:
- Açılışta/importta 4 yıllık olay verisini RAM'e YÜKLEMEZ.
- Yalnızca aktif katman veya kullanıcı tarafından tetiklenen analizde diskten `mode=ro` SQLite okur.
- `data/backtest.duckdb` ve `data/sinyalci.db` dosyalarına ASLA yazmaz; toplu analiz çıktısını
  `calendar_history_dir() / "summaries"` altına sürümlü yan dosya olarak atomik yazar.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from src.backtest.event_context.attribution import (
    NEWS_AFTER_SEC,
    NEWS_BEFORE_SEC,
    attribute_trade,
)
from src.backtest.event_context.coverage import coverage_for
from src.backtest.event_context.sessions import run_policy_context, session_intervals
from src.backtest.event_context.store import active_dataset_version, events_for
from src.backtest.paths import calendar_history_dir
from src.backtest.registry import Registry

SESSION_VERSION = "market_calendar_v1"
MAX_VIEWPORT_SPAN_SEC = 45 * 86400
_TF_MINUTES = {"M15": 15, "H1": 60, "H4": 240}


def _parse_dt(val: Any) -> datetime:
    if isinstance(val, datetime):
        return val.astimezone(timezone.utc) if val.tzinfo else val.replace(tzinfo=timezone.utc)
    s = str(val).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _extract_rollover_mode(run: Dict[str, Any]) -> str:
    spec = run.get("spec") or {}
    extra = run.get("extra") or {}
    kv = {**(extra.get("kv") or {}), **(spec.get("kv") or {})}
    raw_cfg = kv.get("market_calendar_guard")
    if raw_cfg:
        try:
            obj = json.loads(raw_cfg) if isinstance(raw_cfg, str) else raw_cfg
            mode = str((obj or {}).get("rollover_mode") or "utc_fixed")
            if mode in ("utc_fixed", "ny"):
                return mode
        except Exception:
            pass
    return "utc_fixed"


def _run_end_dt(run: Dict[str, Any]) -> Optional[datetime]:
    spec = run.get("spec") or {}
    raw_end = spec.get("end")
    if not raw_end:
        return None
    s = str(raw_end).strip()
    if len(s) == 10:
        # Tarih-only bitiş: gün sonu (23:59:59Z) ya da ertesi gün 00:00Z
        return datetime.fromisoformat(s).replace(tzinfo=timezone.utc) + timedelta(days=1)
    return _parse_dt(s)


def build_trade_market_context(
    run: Dict[str, Any],
    trade: Dict[str, Any],
    *,
    start_dt: datetime,
    end_dt: datetime,
    candle_times_utc: Optional[Sequence[int]] = None,
    tf_sec: int = 3600,
    include_low_news: bool = False,
    dataset_version: Optional[str] = None,
) -> Dict[str, Any]:
    """Tek işlem ve görünür pencere için salt-okunur haber ±15dk + seans bağlamını üretir."""
    sym = str(trade["symbol"]).upper()
    ver = dataset_version or active_dataset_version()
    impacts = ("HIGH", "MEDIUM", "LOW") if include_low_news else ("HIGH", "MEDIUM")
    rollover_mode = _extract_rollover_mode(run)

    et = _parse_dt(trade["entry_time"])
    is_open = str(trade.get("status") or "").upper() != "CLOSED" or not trade.get("exit_time")
    run_end = _run_end_dt(run)
    xt = _parse_dt(trade["exit_time"]) if (not is_open and trade.get("exit_time")) else (run_end or et)

    q_start = min(start_dt, et) - timedelta(seconds=NEWS_BEFORE_SEC)
    q_end = max(end_dt, xt) + timedelta(seconds=NEWS_AFTER_SEC)

    cov_window = coverage_for(sym, q_start, q_end, dataset_version=ver)
    cov_entry = coverage_for(
        sym, et - timedelta(seconds=NEWS_BEFORE_SEC), et + timedelta(seconds=NEWS_AFTER_SEC), dataset_version=ver
    )
    cov_exit = (
        coverage_for(
            sym, xt - timedelta(seconds=NEWS_BEFORE_SEC), xt + timedelta(seconds=NEWS_AFTER_SEC), dataset_version=ver
        )
        if not is_open
        else {"status": "OPEN", "reason": "OPEN_TRADE", "dataset_version": ver}
    )
    cov_hold = coverage_for(
        sym, et - timedelta(seconds=NEWS_BEFORE_SEC), xt + timedelta(seconds=NEWS_AFTER_SEC), dataset_version=ver
    )

    ev_list = events_for(
        sym,
        q_start,
        q_end,
        dataset_version=ver,
        impacts=impacts,
        limit=2000,
    ) if ver else []

    exposure = attribute_trade(
        trade,
        events=ev_list,
        run_end_dt=run_end,
        coverage_entry=cov_entry,
        coverage_exit=cov_exit,
        coverage_hold=cov_hold,
        rollover_mode=rollover_mode,
        impacts=impacts,
    )

    s_ts = int(start_dt.timestamp())
    e_ts = int(end_dt.timestamp())
    entry_ids = set(exposure["entry_event_ids"])
    exit_ids = set(exposure["exit_event_ids"])
    hold_ids = set(exposure["hold_event_ids"])

    ev_payload: List[Dict[str, Any]] = []
    for ev in ev_list:
        if ev.scheduled_ts is None:
            continue
        w_start = ev.scheduled_ts - NEWS_BEFORE_SEC
        w_end = ev.scheduled_ts + NEWS_AFTER_SEC
        if w_end < s_ts or w_start > e_ts:
            continue
        ev_payload.append({
            "event_id": ev.event_id,
            "title": ev.event_name,
            "currency": ev.currency,
            "country": ev.country,
            "impact": ev.impact_normalized,
            "event_ts": ev.scheduled_ts,
            "start_ts": w_start,
            "end_ts": w_end,
            "event_utc": ev.scheduled_at_utc,
            "time_precision": ev.time_precision,
            "source_name": ev.source_name,
            "reference_period": ev.reference_period,
            "overlaps_entry": ev.event_id in entry_ids,
            "overlaps_exit": ev.event_id in exit_ids,
            "overlaps_hold": ev.event_id in hold_ids,
        })

    intervals = session_intervals(
        sym,
        start_dt,
        end_dt,
        rollover_mode=rollover_mode,
        candle_times_utc=candle_times_utc,
        tf_sec=tf_sec,
    )
    policy_iv = run_policy_context(run, sym, start_dt, end_dt)
    all_intervals = sorted([*intervals, *policy_iv], key=lambda x: (x["start_ts"], x["code"]))

    warnings: List[str] = []
    if cov_window["status"] != "COMPLETE":
        warnings.append(f"Takvim kapsaması {cov_window['status']} ({cov_window['reason']}) — eksik aralıklar UNKNOWN olarak işaretlendi.")
    if any(iv["code"] == "SESSION_UNKNOWN" for iv in all_intervals):
        warnings.append(f"{sym} için doğrulanmış seans takvimi tanımlı değil.")
    if exposure["exit_touch_overlap"] == "POSSIBLE":
        warnings.append("M1 çıkış dakikası ±15 dk haber penceresi sınırını kesiyor (olası temas).")

    return {
        "dataset_version": ver,
        "session_version": SESSION_VERSION,
        "annotation_policy": {"before_min": 15, "after_min": 15, "impacts": list(impacts)},
        "coverage": cov_window,
        "events": ev_payload,
        "intervals": all_intervals,
        "trade_exposure": exposure,
        "warnings": warnings,
    }


def build_context_for_trade_id(
    registry: Registry,
    run_id: int,
    trade_id: int,
    *,
    start_ts: Optional[int] = None,
    end_ts: Optional[int] = None,
    tf: str = "H1",
    include_low_news: bool = False,
) -> Optional[Dict[str, Any]]:
    """Kayıtlı herhangi bir koşu+işlem (Sinyaller BT veya Lab replay) için sınırlı context döner."""
    tf_u = (tf or "H1").upper()
    if tf_u not in _TF_MINUTES:
        raise ValueError(f"Desteklenmeyen zaman dilimi: {tf}")
    tf_min = _TF_MINUTES[tf_u]

    run = registry.get_run(run_id, with_trades=True)
    if run is None:
        return None
    trade = next((t for t in (run.get("trades") or []) if int(t["id"]) == int(trade_id)), None)
    if trade is None:
        return None

    et = _parse_dt(trade["entry_time"])
    is_open = str(trade.get("status") or "").upper() != "CLOSED" or not trade.get("exit_time")
    run_end = _run_end_dt(run)
    xt = _parse_dt(trade["exit_time"]) if (not is_open and trade.get("exit_time")) else (run_end or (et + timedelta(hours=24)))

    default_start = et - timedelta(minutes=tf_min * 85)
    default_end = xt + timedelta(minutes=tf_min * 12)

    if start_ts is not None and end_ts is not None:
        if end_ts <= start_ts:
            raise ValueError("Bitiş zamanı başlangıçtan büyük olmalıdır.")
        if (end_ts - start_ts) > MAX_VIEWPORT_SPAN_SEC:
            raise ValueError("Sorgu aralığı en fazla 45 gün ile sınırlıdır.")
        # İşlemin kendi çevresi dışında keyfi dönem taramasına izin verme
        min_allowed = int((et - timedelta(days=45)).timestamp())
        max_allowed = int((xt + timedelta(days=20)).timestamp())
        if start_ts < min_allowed or end_ts > max_allowed:
            raise ValueError("Sorgu aralığı seçili işlemin sınırları dışındadır.")
        s_dt = datetime.fromtimestamp(start_ts, tz=timezone.utc)
        e_dt = datetime.fromtimestamp(end_ts, tz=timezone.utc)
    else:
        s_dt, e_dt = default_start, default_end

    ctx = build_trade_market_context(
        run,
        trade,
        start_dt=s_dt,
        end_dt=e_dt,
        tf_sec=tf_min * 60,
        include_low_news=include_low_news,
    )
    return {
        "run_id": run_id,
        "trade_id": int(trade_id),
        "symbol": str(trade["symbol"]).upper(),
        "window": {
            "start_ts": int(s_dt.timestamp()),
            "end_ts": int(e_dt.timestamp()),
        },
        **ctx,
    }


# ------------------------------------------------------------------
# Toplu Koşu Analizi & Yan Dosya Özeti (Sıfır otomatik yük)
# ------------------------------------------------------------------


def summaries_dir(base_dir: Optional[Path] = None) -> Path:
    return (base_dir or calendar_history_dir()) / "summaries"


def bulk_job_lock_path(base_dir: Optional[Path] = None) -> Path:
    return summaries_dir(base_dir) / ".bulk_analyze.lock"


def _policy_key(include_low_news: bool) -> str:
    return "15m_15m_all" if include_low_news else "15m_15m_hm"


def summary_file_path(
    run_id: int,
    *,
    dataset_version: Optional[str],
    include_low_news: bool = False,
    base_dir: Optional[Path] = None,
) -> Path:
    ver = dataset_version or "none"
    pkey = _policy_key(include_low_news)
    return summaries_dir(base_dir) / f"run_{int(run_id)}__{ver}__{SESSION_VERSION}__{pkey}.json"


def _is_bulk_job_active(base_dir: Optional[Path] = None) -> bool:
    lp = bulk_job_lock_path(base_dir)
    if not lp.exists():
        return False
    try:
        info = json.loads(lp.read_text(encoding="utf-8"))
        pid = int(info.get("pid") or 0)
        if pid <= 0:
            return False
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        lp.unlink(missing_ok=True)
        return False
    except PermissionError:
        return True
    except Exception:
        return False


def _bucket_stats(rows: Sequence[Tuple[Dict[str, Any], Dict[str, Any]]]) -> Dict[str, Any]:
    n = len(rows)
    closed_rows = [(t, ex) for t, ex in rows if str(t.get("status") or "").upper() == "CLOSED"]
    open_n = n - len(closed_rows)
    win_n = 0
    loss_n = 0
    be_n = 0
    r_vals: List[float] = []
    pnl_sum = 0.0
    verified_n = 0

    for t, ex in rows:
        if ex.get("entry_news_state") in ("YES", "NO") and ex.get("hold_news_state") in ("YES", "NO"):
            verified_n += 1

    for t, _ in closed_rows:
        r_net = t.get("r_net")
        if r_net is not None:
            rv = float(r_net)
            r_vals.append(rv)
            if rv > 0:
                win_n += 1
            elif rv < 0:
                loss_n += 1
            else:
                be_n += 1
        if t.get("pnl") is not None:
            pnl_sum += float(t["pnl"])

    closed_n = len(closed_rows)
    decided_n = win_n + loss_n + be_n
    win_rate = round((win_n / closed_n) * 100.0, 2) if closed_n > 0 else None
    avg_r = round(sum(r_vals) / len(r_vals), 3) if r_vals else None
    total_r = round(sum(r_vals), 2) if r_vals else None
    return {
        "n": n,
        "closed_n": closed_n,
        "open_n": open_n,
        "win_n": win_n,
        "loss_n": loss_n,
        "breakeven_n": be_n,
        "decided_n": decided_n,
        "win_rate": win_rate,
        "avg_r": avg_r,
        "total_r": total_r,
        "pnl_usd": round(pnl_sum, 2),
        "verified_coverage_n": verified_n,
        "small_sample_warning": closed_n < 10,
    }


def compute_axes_from_items(
    items: Sequence[Tuple[Dict[str, Any], Dict[str, Any]]],
) -> Dict[str, List[Dict[str, Any]]]:
    """Önceden hesaplanmış trade+exposure çiftlerinden eksen kırılımlarını üretir."""
    def _group(buckets_order: Sequence[str], fn) -> List[Dict[str, Any]]:
        buckets: Dict[str, List[Tuple[Dict[str, Any], Dict[str, Any]]]] = {b: [] for b in buckets_order}
        for t, ex in items:
            keys = fn(t, ex)
            for k in set(keys):
                buckets.setdefault(k, []).append((t, ex))
        out = []
        for b in buckets_order:
            st = _bucket_stats(buckets.get(b, []))
            out.append({"bucket": b, **st})
        return out

    entry_rows = _group(
        ("IN_NEWS", "OUTSIDE_NEWS", "UNKNOWN"),
        lambda t, ex: [
            "IN_NEWS" if ex["entry_news_state"] == "YES"
            else ("OUTSIDE_NEWS" if ex["entry_news_state"] == "NO" else "UNKNOWN")
        ],
    )
    exit_rows = _group(
        ("IN_NEWS", "POSSIBLE_M1", "OUTSIDE_NEWS", "OPEN", "UNKNOWN"),
        lambda t, ex: [
            "OPEN" if ex["exit_news_state"] == "OPEN"
            else ("IN_NEWS" if ex["exit_news_state"] == "YES"
                  else ("POSSIBLE_M1" if ex.get("exit_touch_overlap") == "POSSIBLE"
                        else ("OUTSIDE_NEWS" if ex["exit_news_state"] == "NO" else "UNKNOWN")))
        ],
    )
    hold_rows = _group(
        ("EXPOSED", "CLEAN", "UNKNOWN"),
        lambda t, ex: [
            "EXPOSED" if ex["hold_news_state"] == "YES"
            else ("CLEAN" if ex["hold_news_state"] == "NO" else "UNKNOWN")
        ],
    )
    sess_rows = _group(
        ("INSTRUMENT_CLOSED", "CASH_SESSION_CLOSED", "BANK_HOLIDAY", "ROLLOVER", "NORMAL", "SESSION_UNKNOWN"),
        lambda t, ex: ex.get("entry_session_tags") or ["NORMAL"],
    )
    return {
        "entry": entry_rows,
        "exit": exit_rows,
        "hold": hold_rows,
        "session_entry": sess_rows,
    }


def _matches_context_filter(ex: Dict[str, Any], context_filter: str) -> bool:
    f = (context_filter or "").strip().lower()
    if not f or f == "all":
        return True
    if f == "entry_news":
        return ex.get("entry_news_state") == "YES"
    if f == "exit_news":
        return ex.get("exit_news_state") == "YES" or ex.get("exit_touch_overlap") == "POSSIBLE"
    if f == "hold_news":
        return ex.get("hold_news_state") == "YES"
    if f == "outside_news":
        return ex.get("entry_news_state") == "NO" and ex.get("hold_news_state") == "NO"
    if f == "session_closed":
        return "INSTRUMENT_CLOSED" in (ex.get("entry_session_tags") or [])
    if f == "cash_closed":
        return "CASH_SESSION_CLOSED" in (ex.get("entry_session_tags") or [])
    if f == "bank_holiday":
        return "BANK_HOLIDAY" in (ex.get("entry_session_tags") or []) or bool(ex.get("held_through_holiday"))
    if f == "rollover":
        return "ROLLOVER" in (ex.get("entry_session_tags") or []) or bool(ex.get("held_through_rollover"))
    if f == "weekend_hold":
        return bool(ex.get("held_over_weekend"))
    if f == "unknown":
        return (
            ex.get("entry_news_state") == "UNKNOWN"
            or ex.get("hold_news_state") == "UNKNOWN"
            or "SESSION_UNKNOWN" in (ex.get("entry_session_tags") or [])
        )
    raise ValueError(f"Geçersiz bağlam filtresi: {context_filter}")


def run_bulk_context_analysis(
    registry: Registry,
    run_id: int,
    *,
    include_low_news: bool = False,
    dataset_version: Optional[str] = None,
    base_dir: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """Tek koşunun tüm işlemlerini bağlamla eşleştirip yan dosyaya atomik yazar (DuckDB'ye yazmaz)."""
    run = registry.get_run(run_id, with_trades=True)
    if run is None:
        return None

    ver = dataset_version or active_dataset_version(base_dir)
    impacts = ("HIGH", "MEDIUM", "LOW") if include_low_news else ("HIGH", "MEDIUM")
    rollover_mode = _extract_rollover_mode(run)
    run_end = _run_end_dt(run)

    trades = list(run.get("trades") or [])
    by_trade_id: Dict[int, Dict[str, Any]] = {}
    items_for_axes: List[Tuple[Dict[str, Any], Dict[str, Any]]] = []

    # Sembollere göre pencere kapsaması ve olay sorgusu (M1 geometrisi YÜKLENMEZ)
    cov_cache: Dict[Tuple[str, int, int], Dict[str, Any]] = {}

    def _cov(sym: str, a: datetime, b: datetime) -> Dict[str, Any]:
        key = (sym, int(a.timestamp()), int(b.timestamp()))
        if key not in cov_cache:
            cov_cache[key] = coverage_for(sym, a, b, dataset_version=ver, base_dir=base_dir)
        return cov_cache[key]

    for tr in trades:
        sym = str(tr["symbol"]).upper()
        et = _parse_dt(tr["entry_time"])
        is_open = str(tr.get("status") or "").upper() != "CLOSED" or not tr.get("exit_time")
        xt = _parse_dt(tr["exit_time"]) if (not is_open and tr.get("exit_time")) else (run_end or et)

        q_s = et - timedelta(seconds=NEWS_BEFORE_SEC)
        q_e = xt + timedelta(seconds=NEWS_AFTER_SEC)
        evs = events_for(sym, q_s, q_e, dataset_version=ver, impacts=impacts, limit=2000, base_dir=base_dir) if ver else []

        cov_e = _cov(sym, et - timedelta(seconds=NEWS_BEFORE_SEC), et + timedelta(seconds=NEWS_AFTER_SEC))
        cov_x = _cov(sym, xt - timedelta(seconds=NEWS_BEFORE_SEC), xt + timedelta(seconds=NEWS_AFTER_SEC)) if not is_open else {"status": "OPEN"}
        cov_h = _cov(sym, q_s, q_e)

        ex = attribute_trade(
            tr,
            events=evs,
            run_end_dt=run_end,
            coverage_entry=cov_e,
            coverage_exit=cov_x,
            coverage_hold=cov_h,
            rollover_mode=rollover_mode,
            impacts=impacts,
        )
        tid = int(tr["id"])
        by_trade_id[tid] = ex
        items_for_axes.append((tr, ex))

    axes = compute_axes_from_items(items_for_axes)
    out = {
        "analyzed": True,
        "run_id": int(run_id),
        "dataset_version": ver,
        "active_dataset_version": ver,
        "session_version": SESSION_VERSION,
        "annotation_policy": {"before_min": 15, "after_min": 15, "impacts": list(impacts)},
        "generated_at_utc": datetime.now(timezone.utc).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "total_trades": len(trades),
        "axes": axes,
        "session_overlap_note": "Seans etiketleri (ör. BANK_HOLIDAY ve CASH_SESSION_CLOSED) eşzamanlı olabilir; satır toplamları genel toplamdan büyük olabilir.",
        "causal_note": "Bu tablo istatistiksel ilişki gösterir; tek başına strateji iyileştirmesi veya neden-sonuç kanıtı değildir.",
        "trade_exposures": by_trade_id,
    }

    target = summary_file_path(run_id, dataset_version=ver, include_low_news=include_low_news, base_dir=base_dir)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f".{target.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, target)
    return out


def load_cached_run_summary(
    run_id: int,
    *,
    include_low_news: bool = False,
    base_dir: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    ver = active_dataset_version(base_dir)
    path = summary_file_path(run_id, dataset_version=ver, include_low_news=include_low_news, base_dir=base_dir)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("dataset_version") != ver:
            return None
        return data
    except (ValueError, OSError):
        return None


def get_run_context_summary(
    registry: Registry,
    run_id: int,
    *,
    symbol: str = "ALL",
    outcome: str = "all",
    include_low_news: bool = False,
    base_dir: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """Hazır yan dosyadan filtrelenmiş özet döner; dosya yoksa toplu analiz BAŞLATMAZ."""
    run = registry.get_run(run_id, with_trades=True)
    if run is None:
        return None
    ver = active_dataset_version(base_dir)
    cached = load_cached_run_summary(run_id, include_low_news=include_low_news, base_dir=base_dir)
    if cached is None:
        return {
            "analyzed": False,
            "run_id": int(run_id),
            "dataset_version": None,
            "active_dataset_version": ver,
            "job_running": _is_bulk_job_active(base_dir),
            "total_trades": len(run.get("trades") or []),
            "axes": None,
        }

    sym_u = (symbol or "ALL").strip().upper()
    out_u = (outcome or "all").strip().lower()
    exp_map = cached.get("trade_exposures") or {}
    filtered_items: List[Tuple[Dict[str, Any], Dict[str, Any]]] = []

    for tr in (run.get("trades") or []):
        if sym_u != "ALL" and str(tr.get("symbol") or "").upper() != sym_u:
            continue
        st = str(tr.get("status") or "").upper()
        r_net = tr.get("r_net")
        bucket = "open" if st != "CLOSED" else ("win" if (r_net is not None and float(r_net) > 0) else "loss")
        if out_u != "all" and bucket != out_u:
            continue
        ex = exp_map.get(str(tr["id"])) or exp_map.get(int(tr["id"]))  # type: ignore[arg-type]
        if ex is None:
            continue
        filtered_items.append((tr, ex))

    axes = compute_axes_from_items(filtered_items)
    return {
        "analyzed": True,
        "run_id": int(run_id),
        "dataset_version": cached.get("dataset_version"),
        "active_dataset_version": ver,
        "session_version": cached.get("session_version"),
        "annotation_policy": cached.get("annotation_policy"),
        "generated_at_utc": cached.get("generated_at_utc"),
        "total_trades": len(filtered_items),
        "filters": {"symbol": sym_u, "outcome": out_u, "include_low_news": include_low_news},
        "axes": axes,
        "session_overlap_note": cached.get("session_overlap_note"),
        "causal_note": cached.get("causal_note"),
    }


def start_bulk_context_job(
    run_id: int,
    *,
    include_low_news: bool = False,
    sync: bool = False,
    registry: Optional[Registry] = None,
    base_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Tekil arka plan işçi subprocess'i başlatır (sync=True yalnız test/CLI için senkron çalışır)."""
    if _is_bulk_job_active(base_dir):
        raise RuntimeError("Zaten aktif bir toplu bağlam analizi çalışıyor.")

    if sync:
        reg = registry or Registry()
        res = run_bulk_context_analysis(reg, run_id, include_low_news=include_low_news, base_dir=base_dir)
        if res is None:
            raise LookupError(f"Koşu #{run_id} bulunamadı.")
        res_public = {k: v for k, v in res.items() if k != "trade_exposures"}
        return res_public

    lp = bulk_job_lock_path(base_dir)
    lp.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable,
        "-m",
        "src.execution.backtest_context_service",
        "--run-id",
        str(int(run_id)),
    ]
    if include_low_news:
        cmd.append("--include-low")

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    lp.write_text(json.dumps({"run_id": int(run_id), "pid": proc.pid}), encoding="utf-8")
    return {"started": True, "run_id": int(run_id), "pid": proc.pid}


def filter_trades_by_context(
    run_id: int,
    trades: Sequence[Dict[str, Any]],
    context_filter: str,
    *,
    include_low_news: bool = False,
    base_dir: Optional[Path] = None,
) -> Tuple[List[Dict[str, Any]], bool]:
    """Önceden hesaplanmış yan dosyaya göre işlemleri filtreler (otomatik hesap başlatmaz)."""
    cached = load_cached_run_summary(run_id, include_low_news=include_low_news, base_dir=base_dir)
    if cached is None:
        return [], False
    exp_map = cached.get("trade_exposures") or {}
    out: List[Dict[str, Any]] = []
    for t in trades:
        tid = t.get("trade_id") or t.get("id")
        ex = exp_map.get(str(tid)) or exp_map.get(tid)
        if ex is None:
            continue
        if _matches_context_filter(ex, context_filter):
            t_copy = dict(t)
            t_copy["context_badges"] = {
                "entry_news": ex.get("entry_news_state"),
                "exit_news": ex.get("exit_news_state"),
                "hold_news": ex.get("hold_news_state"),
                "exit_touch_overlap": ex.get("exit_touch_overlap"),
                "entry_session_tags": ex.get("entry_session_tags"),
                "held_over_weekend": ex.get("held_over_weekend"),
            }
            out.append(t_copy)
    return out, True


def attach_cached_context_badges(
    run_id: int,
    trades: Sequence[Dict[str, Any]],
    *,
    include_low_news: bool = False,
    base_dir: Optional[Path] = None,
) -> Tuple[List[Dict[str, Any]], bool]:
    """Hazır summary dosyası varsa sayfadaki işlemlere salt-okunur rozet ekler (hesap yapmaz)."""
    cached = load_cached_run_summary(run_id, include_low_news=include_low_news, base_dir=base_dir)
    if cached is None:
        return list(trades), False
    exp_map = cached.get("trade_exposures") or {}
    out: List[Dict[str, Any]] = []
    for t in trades:
        tid = t.get("trade_id") or t.get("id")
        ex = exp_map.get(str(tid)) or exp_map.get(tid)
        t_copy = dict(t)
        if ex is not None:
            t_copy["context_badges"] = {
                "entry_news": ex.get("entry_news_state"),
                "exit_news": ex.get("exit_news_state"),
                "hold_news": ex.get("hold_news_state"),
                "exit_touch_overlap": ex.get("exit_touch_overlap"),
                "entry_session_tags": ex.get("entry_session_tags"),
                "held_over_weekend": ex.get("held_over_weekend"),
            }
        out.append(t_copy)
    return out, True


def _cli() -> None:
    ap = argparse.ArgumentParser(description="Backtest koşusu toplu haber/seans bağlamı işçisi")
    ap.add_argument("--run-id", type=int, required=True)
    ap.add_argument("--include-low", action="store_true")
    args = ap.parse_args()

    lp = bulk_job_lock_path()
    try:
        lp.parent.mkdir(parents=True, exist_ok=True)
        lp.write_text(json.dumps({"run_id": args.run_id, "pid": os.getpid()}), encoding="utf-8")
        reg = Registry()
        res = run_bulk_context_analysis(reg, args.run_id, include_low_news=args.include_low)
        if res is None:
            raise SystemExit(2)
        public = {k: v for k, v in res.items() if k != "trade_exposures"}
        print(json.dumps(public, ensure_ascii=False))
    finally:
        lp.unlink(missing_ok=True)


if __name__ == "__main__":
    _cli()
