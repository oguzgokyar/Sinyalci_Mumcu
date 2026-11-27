"""V4: canlı işlemler ile aynı pencerenin backtest işlemlerini eşleştirir."""
from datetime import datetime
from typing import Any, Dict, List

ENTRY_THRESHOLD = 0.80
EXIT_THRESHOLD = 0.80


def _t(x: Dict[str, Any]) -> datetime:
    return datetime.fromisoformat(x["entry_time"])


def _exit_in_window(x: Dict[str, Any], until) -> str:
    """Pencere sonuna kadar kapanmadıysa 'OPEN' (pencere dışı çıkış karşılaştırılamaz)."""
    xt = x.get("exit_time")
    if not xt or (until is not None and datetime.fromisoformat(xt) > until):
        return "OPEN"
    return x.get("exit_reason") or "OPEN"


def reconcile(live: List[Dict[str, Any]], bt: List[Dict[str, Any]], tol_min: float = 20.0,
              until=None) -> Dict[str, Any]:
    """Her canlı işlem için aynı sembol + yönde, giriş zamanı ±tol_min içindeki en yakın eşlenmemiş BT işlemi."""
    used, pairs, live_only = set(), [], []
    for lt in sorted(live, key=_t):
        best, best_d = None, None
        for i, b in enumerate(bt):
            if i in used or b["symbol"].upper() != lt["symbol"].upper() or b["direction"] != lt["direction"]:
                continue
            d = abs((_t(b) - _t(lt)).total_seconds()) / 60
            if d <= tol_min and (best_d is None or d < best_d):
                best, best_d = i, d
        if best is None:
            live_only.append(lt)
        else:
            used.add(best)
            pairs.append({"live": lt, "bt": bt[best], "delta_min": round(float(best_d or 0.0), 1),
                          "exit_same": _exit_in_window(lt, until) == _exit_in_window(bt[best], until)})
    bt_only = [b for i, b in enumerate(bt) if i not in used]
    entry_rate = len(pairs) / len(live) if live else None
    exit_rate = (sum(p["exit_same"] for p in pairs) / len(pairs)) if pairs else None
    passed = bool(entry_rate is not None and entry_rate >= ENTRY_THRESHOLD
                  and exit_rate is not None and exit_rate >= EXIT_THRESHOLD)
    return {"pairs": pairs, "live_only": live_only, "bt_only": bt_only, "entry_match_rate": entry_rate,
            "exit_match_rate": exit_rate, "passed": passed, "tol_min": tol_min}


def live_state_at(live_sqlite: str, since: datetime, cooldown_min: float) -> Dict[str, Any]:
    """Canlı DB'den (salt okunur) `since` anındaki motor durumunu yeniden kurar:
    açık işlemler (orijinal giriş zamanıyla), o anda süren cooldown'lar, o ana kadar kullanılmış bölgeler."""
    import json
    import sqlite3
    from datetime import timedelta, timezone

    from src.common.config import assert_not_live_db_under_pytest
    assert_not_live_db_under_pytest(live_sqlite)
    conn = sqlite3.connect(f"file:{live_sqlite}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    s_iso = since.astimezone(timezone.utc).isoformat()
    try:
        open_rows = [dict(r) for r in conn.execute(
            "SELECT * FROM trades WHERE entry_time < ? AND (exit_time IS NULL OR exit_time > ?) ORDER BY id",
            (s_iso, s_iso))]
        closed = conn.execute("SELECT symbol, MAX(exit_time) FROM trades WHERE exit_time IS NOT NULL AND exit_time <= ? "
                              "GROUP BY symbol", (s_iso,)).fetchall()
        kv = conn.execute("SELECT value FROM system_kv WHERE key = 'traded_zones'").fetchone()
    finally:
        conn.close()
    cooldowns = {}
    for sym, xt in closed:
        until = datetime.fromisoformat(xt) + timedelta(minutes=cooldown_min)
        if until > since:
            cooldowns[sym.upper()] = until.isoformat()
    zones = {}
    try:
        zones = {k: v for k, v in json.loads(kv[0]).items() if datetime.fromisoformat(v) < since} if kv else {}
    except (ValueError, TypeError):
        zones = {}

    def apply(db) -> None:
        with sqlite3.connect(db.sqlite_path) as c:
            for t in open_rows:
                c.execute("INSERT INTO trades (symbol, direction, entry_price, stop_loss, take_profit, lot_size, status, "
                          "fsm_state, entry_time, signal_uid) VALUES (?,?,?,?,?,?,'OPEN',?,?,?)",
                          (t["symbol"], t["direction"], t["entry_price"], t["stop_loss"], t["take_profit"],
                           t["lot_size"], t.get("fsm_state") or "IN_POSITION", t["entry_time"],
                           f"SEED-{t['id']}"))
            c.commit()
        db.set_kv("symbol_cooldowns", json.dumps(cooldowns))
        db.set_kv("traded_zones", json.dumps(zones))

    return {"open_trades": open_rows, "cooldowns": cooldowns, "traded_zones": zones, "apply": apply}
