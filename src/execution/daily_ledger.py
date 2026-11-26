"""Günlük kâr/zarar arşivi (A8).

- Günlük kartlar ve devre kesici `trades` tablosundan gün başına göre hesaplanmaya devam eder
  (tek gerçek kaynak). Bu modül her günü `daily_pnl` tablosuna kalıcı olarak yazar.
- Bugünün satırı canlı güncellenir (gün içi en kötü/en iyi net, devre kesici saati, yüzen PnL).
- Gün değişince önceki gün `trades` tablosundan yeniden hesaplanıp kesinleşir (finalized=1).
- Satırı olmayan geçmiş günler `trades` tablosundan doldurulur (backfilled=1).
"""
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover
    from src.execution.autopilot_engine import AutopilotEngine

LIVE_TOLERANCE = timedelta(minutes=5)


def realized_for_window(db, start: datetime, end: datetime) -> Dict[str, Any]:
    trades = db.get_closed_trades_between(start.isoformat(), end.isoformat())
    profit = loss = 0.0
    wins = losses = zeros = 0
    by_symbol: Dict[str, Dict[str, Any]] = {}
    by_reason: Dict[str, Dict[str, Any]] = {}
    for t in trades:
        p = float(t.get("pnl") or 0.0)
        if p > 0:
            profit += p
            wins += 1
        elif p < 0:
            loss += p
            losses += 1
        else:
            zeros += 1
        s = by_symbol.setdefault(t["symbol"], {"n": 0, "pnl": 0.0, "wins": 0, "losses": 0})
        s["n"] += 1
        s["pnl"] = round(s["pnl"] + p, 2)
        s["wins"] += 1 if p > 0 else 0
        s["losses"] += 1 if p < 0 else 0
        reason = t.get("exit_reason") or "UNKNOWN"
        rr = by_reason.setdefault(reason, {"n": 0, "pnl": 0.0})
        rr["n"] += 1
        rr["pnl"] = round(rr["pnl"] + p, 2)
    return {
        "realized_profit": round(profit, 2),
        "realized_loss": round(loss, 2),
        "realized_net": round(profit + loss, 2),
        "win_count": wins,
        "loss_count": losses,
        "zero_count": zeros,
        "trades_closed": len(trades),
        "trades_opened": db.count_trades_opened_between(start.isoformat(), end.isoformat()),
        "by_symbol": by_symbol,
        "by_exit_reason": by_reason,
    }


class DailyLedger:
    def __init__(self, engine: "AutopilotEngine"):
        self.engine = engine
        self.db = engine.db

    def _base_row(self, day_start: datetime, boundary: str) -> Dict[str, Any]:
        from src.execution.autopilot_engine import day_label
        day_end = day_start + timedelta(days=1)
        row: Dict[str, Any] = {
            "day": day_label(day_start, boundary),
            "day_boundary": boundary,
            "day_start_utc": day_start.isoformat(),
            "day_end_utc": day_end.isoformat(),
        }
        row.update(realized_for_window(self.db, day_start, day_end))
        start_balance = self.engine.initial_balance + self.db.sum_closed_pnl_before(day_start.isoformat())
        row["start_balance"] = round(start_balance, 2)
        row["end_balance"] = round(start_balance + row["realized_net"], 2)
        return row

    def _finalize_stale(self, current_key: str) -> None:
        for old in self.db.get_unfinalized_daily_rows():
            if old["day"] == current_key:
                continue
            start = datetime.fromisoformat(old["day_start_utc"])
            row = self._base_row(start, old["day_boundary"])
            row["finalized"] = 1
            self.db.upsert_daily_row(row)  # gün içi alanlar (min/max, breaker, yüzen) korunur

    def _backfill(self, current_start: datetime, boundary: str) -> None:
        from src.execution.autopilot_engine import compute_day_start, day_label
        starts = {}
        for ts in self.db.get_closed_exit_times_before(current_start.isoformat()):
            try:
                ds = compute_day_start(datetime.fromisoformat(ts), boundary)
            except ValueError:
                continue
            starts[day_label(ds, boundary)] = ds
        for key, ds in starts.items():
            if self.db.get_daily_row(key) is None:
                row = self._base_row(ds, boundary)
                row.update({"finalized": 1, "backfilled": 1})
                self.db.upsert_daily_row(row)

    def update(self, now: Optional[datetime] = None) -> Optional[Dict[str, Any]]:
        from src.execution.autopilot_engine import compute_day_start
        real_now = datetime.now(timezone.utc)
        now = (now or real_now).astimezone(timezone.utc)
        is_live = abs(now - real_now) <= LIVE_TOLERANCE
        boundary = self.engine.circuit_cfg.day_boundary
        start = compute_day_start(now, boundary)

        row = self._base_row(start, boundary)
        key = row["day"]
        self._finalize_stale(key)
        self._backfill(start, boundary)

        existing = self.db.get_daily_row(key) or {}
        row["finalized"] = 0
        if is_live:
            s = self.engine.get_operations_summary()
            net = round(row["realized_net"] + s.unrealized_pnl, 2)
            prev_min = existing.get("intraday_min_net")
            prev_max = existing.get("intraday_max_net")
            row["intraday_min_net"] = net if prev_min is None else min(prev_min, net)
            row["intraday_max_net"] = net if prev_max is None else max(prev_max, net)
            row["unrealized_at_close"] = round(s.unrealized_pnl, 2)
            row["equity_at_close"] = round(row["end_balance"] + s.unrealized_pnl, 2)
            row["open_positions_at_close"] = s.open_positions_count
            row["loss_limit_usd"] = s.daily_loss_limit_usd
            if existing.get("breaker_triggered"):
                row["breaker_triggered"] = 1
                row["breaker_triggered_at"] = existing.get("breaker_triggered_at")
            elif s.circuit_limit_exceeded:
                row["breaker_triggered"] = 1
                row["breaker_triggered_at"] = now.isoformat()
        self.db.upsert_daily_row(row)
        return self.db.get_daily_row(key)
