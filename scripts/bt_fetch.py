"""Dukascopy M1 verisini gün gün indirir; yavaşlatmaya dayanıklı, kaldığı yerden devam eder.

Sıra (en yeni ay önce):
  1. Her ay: 5 sembolün BID günleri + spread modeli için ASK örnek günleri (ayda 2 gün)
  2. --full-ask verilirse: bütün ASK günleri (en sona)
Her başarılı gün hemen diske yazılır. 503/zaman aşımında bekleme 30 sn'den 10 dk'ya kadar uzar;
hiçbir gün bırakılmaz. İlerleme data/market/fetch_status.json dosyasına yazılır (UI durum şeridi okur).

  PYTHONPATH=. .venv/bin/python -u scripts/bt_fetch.py --start 2023-01 --end 2026-11
"""
import argparse
import json
import os
import sys
import time
from datetime import date, datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.backtest.market_data import store  # noqa: E402
from src.backtest.market_data import dukascopy as dk  # noqa: E402
from src.backtest.paths import market_dir  # noqa: E402


def _ym(s: str) -> date:
    y, m = s.split("-")
    return date(int(y), int(m), 1)


def build_jobs(symbols, months, today, full_ask):
    jobs = []
    for y, m in months:
        for s in symbols:
            jobs += [(s, "BID", d) for d in store.trading_days(y, m, today)]
        for s in symbols:
            jobs += [(s, "ASK", d) for d in store.sample_days(y, m, today)]
    if full_ask:
        for y, m in months:
            for s in symbols:
                jobs += [(s, "ASK", d) for d in store.trading_days(y, m, today)]
    seen, out = set(), []
    for j in jobs:
        if j not in seen:
            seen.add(j)
            out.append(j)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbols", default="EURUSD,GBPUSD,USDJPY,XAUUSD,NAS100")
    ap.add_argument("--start", default="2023-01")
    ap.add_argument("--end", default=datetime.now(timezone.utc).strftime("%Y-%m"))
    ap.add_argument("--base-pause", type=float, default=3.0)
    ap.add_argument("--full-ask", action="store_true")
    args = ap.parse_args()
    try:
        os.nice(10)
    except OSError:
        pass

    today = datetime.now(timezone.utc).date()
    symbols = args.symbols.split(",")
    months = list(reversed(store.months_between(_ym(args.start), _ym(args.end))))
    jobs = build_jobs(symbols, months, today, args.full_ask)
    pending = [j for j in jobs if not store.is_month_done(j[0], j[1], j[2].year, j[2].month)
               and not store.day_path(*j).exists()]
    pacer = store.Pacer(base=args.base_pause)
    status_path = market_dir() / "fetch_status.json"
    started, ok, fails = time.time(), 0, 0
    print(f"Toplam iş {len(jobs)}, kalan {len(pending)}", flush=True)

    def write_status(extra):
        rate = ok / max(1.0, (time.time() - started) / 3600)
        status_path.write_text(json.dumps({
            "updated_at": datetime.now(timezone.utc).isoformat(), "total": len(jobs),
            "remaining": len(pending) - ok, "done_this_run": ok, "fails_this_run": fails,
            "days_per_hour": round(rate, 1),
            "eta_hours": round((len(pending) - ok) / rate, 1) if rate > 0 else None, **extra}, ensure_ascii=False))

    for i, (sym, side, day) in enumerate(pending, 1):
        while True:
            try:
                n = store.download_day(sym, side, day, fetcher=lambda s, d, sd: dk.fetch_day(s, d, sd, attempts=1))
                ok += 1
                wait = pacer.on_success()
                if i % 10 == 0 or i == len(pending):
                    print(f"{i}/{len(pending)} {sym} {side} {day}: {n} mum", flush=True)
                break
            except dk.DataUnavailable as e:
                fails += 1
                wait = pacer.on_fail()
                write_status({"last_error": str(e), "current": f"{sym} {side} {day}"})
                if pacer.fails in (1, 5) or pacer.fails % 10 == 0:
                    print(f"{sym} {side} {day}: {e} → {wait:.0f} sn bekle (ardışık hata {pacer.fails})", flush=True)
                time.sleep(wait)
        # ay tamamlandıysa birleştir
        store.compact_month(sym, side, day.year, day.month, today) if side == "BID" or args.full_ask else None
        write_status({"current": f"{sym} {side} {day}"})
        time.sleep(wait)
    # örnek ASK ayları tam olmadığı için birleştirilmez; gün dosyaları olarak kalır
    write_status({"current": None, "finished": True})
    print("Bitti.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
