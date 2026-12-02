"""Merkezi işlem, sinyal ve tarama olay günlükçüsü."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable, Dict, Iterable, Optional, Tuple

from src.storage.db_manager import DatabaseManager


class AuditLogger:
    """SQLite `audit_events` tablosuna yazar ve canlı yayın geri çağrısını (varsa) tetikler."""

    def __init__(
        self,
        db: DatabaseManager,
        clock: Optional[Any] = None,
        on_event: Optional[Callable[[Dict[str, Any]], None]] = None,
        enabled: bool = True,
    ):
        self.db = db
        self.clock = clock or db.clock
        self.on_event = on_event
        self.enabled = enabled

    def log(
        self,
        category: str,
        event_type: str,
        summary: str,
        *,
        severity: str = "INFO",
        symbol: Optional[str] = None,
        signal_uid: Optional[str] = None,
        trade_id: Optional[int] = None,
        source: str = "autopilot",
        details: Optional[Dict[str, Any]] = None,
    ) -> Optional[int]:
        if not self.enabled:
            return None
        try:
            ts_str = self.clock.now().isoformat()
            eid = self.db.insert_audit_event(
                category,
                event_type,
                summary,
                severity=severity,
                symbol=symbol,
                signal_uid=signal_uid,
                trade_id=trade_id,
                source=source,
                details=details,
                ts=ts_str,
            )
            if self.on_event and eid:
                event_row = {
                    "id": eid,
                    "ts": ts_str,
                    "category": category.upper(),
                    "event_type": event_type.upper(),
                    "severity": severity.upper(),
                    "symbol": symbol.strip().upper() if symbol else None,
                    "signal_uid": signal_uid,
                    "trade_id": trade_id,
                    "source": source,
                    "summary": summary,
                    "details": details or {},
                }
                self.on_event(event_row)
            return eid
        except Exception as exc:
            print(f"Audit log yazılamadı: {exc}")
            return None


class ScanDiffTracker:
    """18 sn tarama döngüsünde DB şişmesini önleyen akıllı fark & saatlik özet izleyici."""

    def __init__(self):
        self._last_state: Dict[str, Tuple[str, str, int]] = {}
        self._last_hour_key: Optional[str] = None

    def record_cycle(
        self,
        logger: AuditLogger,
        candidates: Iterable[Any],
        result: Dict[str, Any],
        now_dt: datetime,
        *,
        manual: bool = False,
    ) -> None:
        if not logger.enabled:
            return
        cand_list = list(candidates or [])
        trace = result.get("trace") or []
        by_sym = {t.get("symbol"): t for t in trace if t.get("symbol")}
        snapshots = [
            {
                "symbol": c.ticker,
                "setup": c.setup,
                "score": int(c.score),
                "code": (by_sym.get(c.ticker) or {}).get("code"),
                "reason": c.reason,
            }
            for c in cand_list
        ]

        if manual:
            n_cand = result.get("candidates_scanned", len(cand_list))
            n_sig = result.get("signals_created", 0)
            n_tr = result.get("trades_opened", 0)
            status = result.get("status", "success")
            logger.log(
                "SCAN",
                "MANUAL_SCAN",
                f"Şimdi Tara ({status}): {n_cand} parite tarandı, {n_sig} sinyal, {n_tr} işlem",
                source="manual",
                details={"status": status, "candidates": snapshots, "blocked": result.get("blocked", [])},
            )

        for snap in snapshots:
            sym = snap["symbol"]
            cur = (str(snap.get("code") or ""), str(snap.get("setup") or "NONE"), int(snap.get("score") or 0))
            prev = self._last_state.get(sym)
            if prev != cur:
                self._last_state[sym] = cur
                logger.log(
                    "SCAN",
                    "SCAN_STATE_CHANGE",
                    f"{sym} tarama durumu: {cur[1]} · {cur[2]}/100 ({cur[0] or 'OK'})",
                    symbol=sym,
                    source="manual" if manual else "autopilot",
                    details={"prev": prev, "current": snap},
                )

        for blk in result.get("blocked") or []:
            sym = blk.get("symbol")
            reason = blk.get("reason", "")
            detail = blk.get("detail")
            logger.log(
                "RISK",
                "SHIELD_BLOCKED",
                f"{sym} giriş engellendi: {reason}" + (f" ({detail})" if detail else ""),
                severity="WARN",
                symbol=sym,
                signal_uid=blk.get("signal_uid"),
                source="manual" if manual else "autopilot",
                details=blk,
            )

        hour_key = now_dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H")
        if self._last_hour_key != hour_key:
            self._last_hour_key = hour_key
            logger.log(
                "SCAN",
                "SCAN_HOURLY_SUMMARY",
                f"Saatlik tarama özeti ({len(snapshots)} parite): "
                + ", ".join(f"{s['symbol']}={s['score']}" for s in snapshots),
                source="autopilot",
                details={"hour_utc": hour_key, "candidates": snapshots},
            )
