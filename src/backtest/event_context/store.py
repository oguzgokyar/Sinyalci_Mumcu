"""Sürümlü tarihsel ekonomik takvim deposu (Parquet arşiv + salt-okunur SQLite indeks)."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import polars as pl

from src.backtest.event_context.models import CoverageChunk, NormalizedEvent
from src.backtest.event_context.providers import (
    TV_COUNTRIES_DEFAULT,
    TradingViewCalendarProvider,
)
from src.backtest.paths import calendar_history_dir
from src.ml.news_guard import symbol_currencies

_EVENTS_SCHEMA = {
    "event_id": pl.Utf8,
    "provider_event_id": pl.Utf8,
    "dataset_version": pl.Utf8,
    "provider": pl.Utf8,
    "source_url": pl.Utf8,
    "event_name": pl.Utf8,
    "currency": pl.Utf8,
    "country": pl.Utf8,
    "impact_raw": pl.Utf8,
    "impact_normalized": pl.Utf8,
    "scheduled_at_utc": pl.Utf8,
    "scheduled_ts": pl.Int64,
    "released_at_utc": pl.Utf8,
    "time_precision": pl.Utf8,
    "timing_basis": pl.Utf8,
    "raw_date_text": pl.Utf8,
    "retrieved_at_utc": pl.Utf8,
    "reference_period": pl.Utf8,
    "source_name": pl.Utf8,
    "category": pl.Utf8,
}

_COVERAGE_SCHEMA = {
    "chunk_id": pl.Utf8,
    "currency_scope": pl.Utf8,
    "start_utc": pl.Utf8,
    "end_utc": pl.Utf8,
    "status": pl.Utf8,
    "event_count": pl.Int64,
    "page_requests": pl.Int64,
    "truncation_suspected": pl.Boolean,
    "time_precision_summary": pl.Utf8,
    "error_detail": pl.Utf8,
}


def event_currencies_for(symbol: str) -> List[str]:
    """Ekonomik takvim sorgusu için sembolün para birimleri (XAU/XAG/endeks → USD dahil)."""
    out: List[str] = []
    for c in symbol_currencies(symbol):
        mapped = "USD" if c in ("XAU", "XAG") else c
        if mapped not in out:
            out.append(mapped)
    return out


def currencies_snapshot_for(symbols: Sequence[str]) -> List[str]:
    out: List[str] = []
    for sym in symbols:
        for c in event_currencies_for(sym):
            if c not in out:
                out.append(c)
    return out


def _dt_utc(dt: datetime) -> datetime:
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _iso_utc(dt: datetime) -> str:
    return _dt_utc(dt).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_ts(iso_str: str) -> int:
    s = iso_str[:-1] + "+00:00" if iso_str.endswith("Z") else iso_str
    return int(datetime.fromisoformat(s).astimezone(timezone.utc).timestamp())


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def active_dataset_version(base_dir: Optional[Path] = None) -> Optional[str]:
    root = base_dir or calendar_history_dir()
    ptr = root / "ACTIVE_VERSION"
    if not ptr.exists():
        return None
    ver = ptr.read_text(encoding="utf-8").strip()
    if not ver:
        return None
    norm = root / "normalized" / ver
    if not (norm / "manifest.json").exists() or not (norm / "context.sqlite").exists():
        return None
    return ver


def dataset_dir(dataset_version: Optional[str] = None, base_dir: Optional[Path] = None) -> Optional[Path]:
    root = base_dir or calendar_history_dir()
    ver = dataset_version or active_dataset_version(root)
    if not ver:
        return None
    d = root / "normalized" / ver
    return d if d.exists() else None


def read_manifest(dataset_version: Optional[str] = None, base_dir: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    d = dataset_dir(dataset_version, base_dir)
    if d is None:
        return None
    mf = d / "manifest.json"
    if not mf.exists():
        return None
    return json.loads(mf.read_text(encoding="utf-8"))


def open_readonly_sqlite(
    dataset_version: Optional[str] = None,
    base_dir: Optional[Path] = None,
    *,
    timeout_ms: int = 2000,
) -> Optional[sqlite3.Connection]:
    d = dataset_dir(dataset_version, base_dir)
    if d is None:
        return None
    db_path = (d / "context.sqlite").resolve()
    if not db_path.exists():
        return None
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA cache_size = -2048")  # 2 MB ile sınırlı sayfa önbelleği
    deadline = time.monotonic() + (max(100, timeout_ms) / 1000.0)
    conn.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 5000)
    return conn


def stage_chunk(
    *,
    dataset_version: str,
    provider: str,
    events: Sequence[NormalizedEvent],
    raw_pages: Sequence[Dict[str, Any]],
    coverage: CoverageChunk,
    base_dir: Optional[Path] = None,
) -> Path:
    root = base_dir or calendar_history_dir()
    raw_path = root / "raw" / provider / dataset_version / f"{coverage.chunk_id}.json"
    _atomic_write_text(
        raw_path,
        json.dumps({"chunk_id": coverage.chunk_id, "pages": list(raw_pages)}, ensure_ascii=False),
    )

    chunk_path = root / "staging" / dataset_version / "chunks" / f"{coverage.chunk_id}.json"
    payload = {
        "coverage": coverage.to_dict(),
        "events": [e.to_dict() for e in events],
    }
    _atomic_write_text(chunk_path, json.dumps(payload, ensure_ascii=False))
    return chunk_path


def _load_staged_chunks(dataset_version: str, base_dir: Optional[Path] = None) -> List[Dict[str, Any]]:
    root = base_dir or calendar_history_dir()
    cdir = root / "staging" / dataset_version / "chunks"
    if not cdir.exists():
        return []
    out: List[Dict[str, Any]] = []
    for p in sorted(cdir.glob("*.json")):
        out.append(json.loads(p.read_text(encoding="utf-8")))
    return out


def publish_dataset(
    dataset_version: str,
    *,
    provider: str,
    symbols: Sequence[str],
    start_dt: datetime,
    end_dt: datetime,
    allow_partial: bool = False,
    base_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    root = base_dir or calendar_history_dir()
    chunks = _load_staged_chunks(dataset_version, root)
    if not chunks:
        raise RuntimeError(f"Staging içinde parça yok: {dataset_version}")

    cov_rows: List[Dict[str, Any]] = []
    events_by_id: Dict[str, Dict[str, Any]] = {}
    bad_chunks: List[str] = []

    for ch in chunks:
        cov = dict(ch["coverage"])
        st = str(cov.get("status") or "UNKNOWN")
        if st == "FAILED" or (not allow_partial and st != "COMPLETE"):
            bad_chunks.append(f"{cov.get('chunk_id')}:{st}")
        cov_rows.append(cov)
        for ev in ch.get("events") or []:
            events_by_id[str(ev["event_id"])] = dict(ev)

    if bad_chunks:
        raise RuntimeError(
            f"Tamamlanmamış veya hatalı parçalar nedeniyle '{dataset_version}' yayınlanmadı: {', '.join(bad_chunks)}"
        )

    events_list = sorted(
        events_by_id.values(),
        key=lambda e: (e.get("scheduled_ts") if e.get("scheduled_ts") is not None else -1, e["event_id"]),
    )

    norm_root = root / "normalized"
    norm_root.mkdir(parents=True, exist_ok=True)
    build_dir = norm_root / f".build_{dataset_version}_{os.getpid()}"
    if build_dir.exists():
        shutil.rmtree(build_dir, ignore_errors=True)
    build_dir.mkdir(parents=True, exist_ok=True)

    try:
        ev_rows_norm = [{k: ev.get(k) for k in _EVENTS_SCHEMA} for ev in events_list]
        ev_df = pl.DataFrame(ev_rows_norm, schema=_EVENTS_SCHEMA) if ev_rows_norm else pl.DataFrame(schema=_EVENTS_SCHEMA)
        events_pq = build_dir / "events.parquet"
        ev_df.write_parquet(events_pq)

        cov_rows_norm = [
            {
                "chunk_id": c["chunk_id"],
                "currency_scope": c["currency_scope"],
                "start_utc": c["start_utc"],
                "end_utc": c["end_utc"],
                "status": c["status"],
                "event_count": int(c.get("event_count") or 0),
                "page_requests": int(c.get("page_requests") or 0),
                "truncation_suspected": bool(c.get("truncation_suspected")),
                "time_precision_summary": json.dumps(c.get("time_precision_summary") or {}, sort_keys=True),
                "error_detail": c.get("error_detail"),
            }
            for c in cov_rows
        ]
        cov_df = pl.DataFrame(cov_rows_norm, schema=_COVERAGE_SCHEMA)
        cov_pq = build_dir / "coverage.parquet"
        cov_df.write_parquet(cov_pq)

        db_path = build_dir / "context.sqlite"
        conn = sqlite3.connect(str(db_path))
        try:
            conn.executescript(
                """
                CREATE TABLE events (
                    event_id TEXT PRIMARY KEY,
                    provider_event_id TEXT NOT NULL,
                    dataset_version TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    source_url TEXT,
                    event_name TEXT NOT NULL,
                    currency TEXT NOT NULL,
                    country TEXT,
                    impact_raw TEXT,
                    impact_normalized TEXT NOT NULL,
                    scheduled_at_utc TEXT,
                    scheduled_ts INTEGER,
                    released_at_utc TEXT,
                    time_precision TEXT NOT NULL,
                    timing_basis TEXT NOT NULL,
                    raw_date_text TEXT,
                    retrieved_at_utc TEXT NOT NULL,
                    reference_period TEXT,
                    source_name TEXT,
                    category TEXT
                );
                CREATE INDEX idx_events_currency_time ON events(currency, scheduled_ts);
                CREATE INDEX idx_events_time ON events(scheduled_ts);

                CREATE TABLE coverage (
                    chunk_id TEXT PRIMARY KEY,
                    currency_scope TEXT NOT NULL,
                    start_utc TEXT NOT NULL,
                    end_utc TEXT NOT NULL,
                    start_ts INTEGER NOT NULL,
                    end_ts INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    event_count INTEGER NOT NULL,
                    page_requests INTEGER NOT NULL,
                    truncation_suspected INTEGER NOT NULL,
                    time_precision_summary TEXT,
                    error_detail TEXT
                );
                CREATE INDEX idx_coverage_range ON coverage(start_ts, end_ts);
                """
            )
            if ev_rows_norm:
                cols = list(_EVENTS_SCHEMA.keys())
                conn.executemany(
                    f"INSERT INTO events ({','.join(cols)}) VALUES ({','.join('?' for _ in cols)})",
                    [[row[c] for c in cols] for row in ev_rows_norm],
                )
            conn.executemany(
                """
                INSERT INTO coverage (
                    chunk_id, currency_scope, start_utc, end_utc, start_ts, end_ts,
                    status, event_count, page_requests, truncation_suspected,
                    time_precision_summary, error_detail
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        c["chunk_id"],
                        c["currency_scope"],
                        c["start_utc"],
                        c["end_utc"],
                        _parse_ts(c["start_utc"]),
                        _parse_ts(c["end_utc"]),
                        c["status"],
                        c["event_count"],
                        c["page_requests"],
                        1 if c["truncation_suspected"] else 0,
                        c["time_precision_summary"],
                        c["error_detail"],
                    )
                    for c in cov_rows_norm
                ],
            )
            conn.commit()
        finally:
            conn.close()

        statuses = {c["status"] for c in cov_rows_norm}
        overall_status = "COMPLETE" if statuses == {"COMPLETE"} else "PARTIAL"
        manifest = {
            "dataset_version": dataset_version,
            "provider": provider,
            "status": overall_status,
            "published_at_utc": _iso_utc(datetime.now(timezone.utc)),
            "requested_start_utc": _iso_utc(start_dt),
            "requested_end_utc": _iso_utc(end_dt),
            "symbols_snapshot": [s.upper() for s in symbols],
            "currencies_snapshot": currencies_snapshot_for(symbols),
            "event_count": len(ev_rows_norm),
            "chunk_count": len(cov_rows_norm),
            "events_sha256": _sha256_file(events_pq),
            "coverage_sha256": _sha256_file(cov_pq),
            "sqlite_sha256": _sha256_file(db_path),
            "timing_contract": "UTC epoch seconds; DATE_ONLY/UNKNOWN events excluded from intraday ±15m windows",
        }
        _atomic_write_text(build_dir / "manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))

        target_dir = norm_root / dataset_version
        if target_dir.exists():
            backup_dir = norm_root / f".old_{dataset_version}_{os.getpid()}"
            os.replace(target_dir, backup_dir)
            try:
                os.replace(build_dir, target_dir)
            finally:
                shutil.rmtree(backup_dir, ignore_errors=True)
        else:
            os.replace(build_dir, target_dir)

        _atomic_write_text(root / "ACTIVE_VERSION", f"{dataset_version}\n")
        return manifest
    except Exception:
        shutil.rmtree(build_dir, ignore_errors=True)
        raise


def run_import(
    *,
    provider: Optional[TradingViewCalendarProvider] = None,
    start_dt: datetime,
    end_dt: datetime,
    symbols: Sequence[str],
    dataset_version: Optional[str] = None,
    chunk_days: int = 7,
    countries: Sequence[str] = TV_COUNTRIES_DEFAULT,
    allow_partial: bool = False,
    base_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Parçalı ve devam edilebilir (resume) tarihsel takvim indirmesi yapar."""
    root = base_dir or calendar_history_dir()
    prov = provider or TradingViewCalendarProvider(rate_limit_pause_sec=0.15)
    s_utc = _dt_utc(start_dt)
    e_utc = _dt_utc(end_dt)
    ver = dataset_version or f"tv_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    ccy_scope = ",".join(currencies_snapshot_for(symbols))

    cdir = root / "staging" / ver / "chunks"
    step = timedelta(days=max(1, int(chunk_days)))
    cur = s_utc
    chunk_summaries: List[Dict[str, Any]] = []
    skipped = 0
    fetched = 0
    failed = 0

    while cur < e_utc:
        nxt = min(e_utc, cur + step)
        cid = f"{cur.strftime('%Y%m%d%H')}_{nxt.strftime('%Y%m%d%H')}"
        existing_file = cdir / f"{cid}.json"
        if existing_file.exists():
            try:
                existing = json.loads(existing_file.read_text(encoding="utf-8"))
                if existing.get("coverage", {}).get("status") == "COMPLETE":
                    skipped += 1
                    chunk_summaries.append(existing["coverage"])
                    cur = nxt
                    continue
            except (ValueError, OSError):
                pass

        res = prov.fetch_range(
            cur,
            nxt,
            countries=countries,
            dataset_version=ver,
            chunk_id=cid,
            currency_scope=ccy_scope,
        )
        stage_chunk(
            dataset_version=ver,
            provider=prov.provider_name,
            events=res.events,
            raw_pages=res.raw_pages,
            coverage=res.coverage,
            base_dir=root,
        )
        fetched += 1
        if res.coverage.status == "FAILED":
            failed += 1
        chunk_summaries.append(res.coverage.to_dict())
        cur = nxt

    published = False
    manifest: Optional[Dict[str, Any]] = None
    has_incomplete = any(c.get("status") != "COMPLETE" for c in chunk_summaries)
    if (not has_incomplete) or (allow_partial and any(c.get("status") in ("COMPLETE", "PARTIAL") for c in chunk_summaries)):
        manifest = publish_dataset(
            ver,
            provider=prov.provider_name,
            symbols=symbols,
            start_dt=s_utc,
            end_dt=e_utc,
            allow_partial=allow_partial,
            base_dir=root,
        )
        published = True

    return {
        "dataset_version": ver,
        "published": published,
        "chunks_total": len(chunk_summaries),
        "chunks_fetched": fetched,
        "chunks_resumed": skipped,
        "chunks_failed": failed,
        "manifest": manifest,
    }


def events_for(
    symbol: str,
    start_dt: datetime,
    end_dt: datetime,
    *,
    dataset_version: Optional[str] = None,
    impacts: Optional[Sequence[str]] = None,
    limit: int = 5000,
    base_dir: Optional[Path] = None,
) -> List[NormalizedEvent]:
    """Seçili sembol ve UTC aralığı için SQLite indeksinden olayları okur."""
    conn = open_readonly_sqlite(dataset_version=dataset_version, base_dir=base_dir)
    if conn is None:
        return []
    try:
        ccys = event_currencies_for(symbol)
        if not ccys:
            return []
        s_ts = int(_dt_utc(start_dt).timestamp())
        e_ts = int(_dt_utc(end_dt).timestamp())
        placeholders = ",".join("?" for _ in ccys)
        params: List[Any] = [*ccys, s_ts, e_ts]
        sql = (
            "SELECT event_id, provider_event_id, dataset_version, provider, source_url, "
            "event_name, currency, country, impact_raw, impact_normalized, "
            "scheduled_at_utc, scheduled_ts, released_at_utc, time_precision, timing_basis, "
            "raw_date_text, retrieved_at_utc, reference_period, source_name, category "
            f"FROM events WHERE currency IN ({placeholders}) "
            "AND scheduled_ts IS NOT NULL AND scheduled_ts >= ? AND scheduled_ts <= ? "
        )
        if impacts:
            imp_u = [str(i).upper() for i in impacts]
            imp_ph = ",".join("?" for _ in imp_u)
            sql += f"AND impact_normalized IN ({imp_ph}) "
            params.extend(imp_u)
        sql += "ORDER BY scheduled_ts ASC, event_id ASC LIMIT ?"
        params.append(max(1, min(int(limit), 20000)))
        rows = conn.execute(sql, params).fetchall()
        return [NormalizedEvent(**dict(r)) for r in rows]
    finally:
        conn.close()
