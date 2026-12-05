"""Son 4 yılın tarihsel ekonomik takvim verisini (TradingView ücretsiz ucu) tek seferlik çeker."""
from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List

from src.backtest.event_context.providers import TradingViewCalendarProvider
from src.backtest.event_context.store import run_import


def _read_watchlist_symbols() -> List[str]:
    db_path = Path("data/sinyalci.db")
    if db_path.exists():
        try:
            conn = sqlite3.connect(f"file:{db_path.resolve()}?mode=ro", uri=True)
            row = conn.execute("SELECT val FROM system_kv WHERE key='watchlist_symbols'").fetchone()
            conn.close()
            if row and row[0]:
                syms = json.loads(row[0])
                if isinstance(syms, list) and syms:
                    return [str(s).upper() for s in syms]
        except Exception:
            pass
    return ["XAUUSD", "EURUSD", "GBPUSD", "USDJPY", "NAS100"]


def main() -> None:
    now_utc = datetime.now(timezone.utc).replace(microsecond=0)
    default_start = (now_utc - timedelta(days=365 * 4 + 1)).strftime("%Y-%m-%dT00:00:00Z")
    default_end = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")

    ap = argparse.ArgumentParser(description="Tarihsel ekonomik takvim import aracı (ücretsiz TradingView)")
    ap.add_argument("--start", default=default_start, help="UTC başlangıç (ISO)")
    ap.add_argument("--end", default=default_end, help="UTC bitiş (ISO)")
    ap.add_argument("--version", default=None, help="Veri seti sürüm kimliği (resume için tekrar verilebilir)")
    ap.add_argument("--chunk-days", type=int, default=7, help="Parça gün genişliği (varsayılan 7)")
    ap.add_argument("--pause", type=float, default=0.15, help="İstekler arası bekleme (sn)")
    ap.add_argument("--allow-partial", action="store_true", help="Kısmi hata olsa da yayınla")
    ap.add_argument("--symbols", default=None, help="Virgüllü sembol listesi (varsayılan watchlist)")
    args = ap.parse_args()

    s_dt = datetime.fromisoformat(args.start.replace("Z", "+00:00")).astimezone(timezone.utc)
    e_dt = datetime.fromisoformat(args.end.replace("Z", "+00:00")).astimezone(timezone.utc)
    symbols = [x.strip().upper() for x in args.symbols.split(",") if x.strip()] if args.symbols else _read_watchlist_symbols()

    prov = TradingViewCalendarProvider(rate_limit_pause_sec=args.pause)
    res = run_import(
        provider=prov,
        start_dt=s_dt,
        end_dt=e_dt,
        symbols=symbols,
        dataset_version=args.version,
        chunk_days=args.chunk_days,
        allow_partial=args.allow_partial,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
