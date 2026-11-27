"""Dukascopy M1 verisini gün gün indirir; yavaşlatmaya dayanıklı, kaldığı yerden devam eder.

Öncelik sırası:
  1. Mutabakat penceresi (son --recon-days gün): bütün semboller, BID + tam ASK
  2. Araştırma dönemi (kilit başlangıcından geriye, en yeni ay önce): BID + ayda 2 örnek ASK günü
  3. Kilitli dönem (2026-08 → bugün): BID + örnek ASK
  4. --full-ask: kalan bütün ASK günleri
Her başarılı gün hemen diske yazılır. Her iş parçacığı kendi uyarlanabilir beklemesini uygular
(30 sn → 10 dk); hiçbir gün bırakılmaz. İlerleme data/market/fetch_status.json dosyasına yazılır.

  PYTHONPATH=. .venv/bin/python -u scripts/bt_fetch.py --start 2023-01 --workers 3
"""
import argparse
import json
import os
import queue
import sys
import threading
import time
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.backtest.market_data import store  # noqa: E402
from src.backtest.market_data import dukascopy as dk  # noqa: E402
from src.backtest.market_data.histdata import SIDE as HD_SIDE  # noqa: E402
from src.backtest.paths import market_dir  # noqa: E402
from src.backtest.spec import HOLDOUT_START  # noqa: E402


def _ym(s: str) -> date:
    y, m = s.split("-")[:2]
    return date(int(y), int(m), 1)


def build_jobs(symbols, start: date, today: date, recon_days: int, full_ask: bool, hd_done=None):
    """hd_done(sym, y, m) → True ise o ayın BID verisi HistData'dan gelir; Dukascopy'den yalnızca
    spread modeli için örnek günlerin BID'i (ASK ile aynı günler) istenir."""
    hd_done = hd_done or (lambda s, y, m: False)
    hold = date.fromisoformat(HOLDOUT_START)
    jobs = []
    recon = [today - timedelta(days=i) for i in range(1, recon_days + 1)]
    recon = sorted((d for d in recon if d.weekday() != 5), reverse=True)
    for d in recon:
        for s in symbols:
            jobs += [(s, "BID", d), (s, "ASK", d)]
    research = list(reversed(store.months_between(start, hold - timedelta(days=1))))
    locked = list(reversed(store.months_between(hold, today)))
    for months in (research, locked):
        for y, m in months:
            for s in symbols:
                bid_days = store.sample_days(y, m, today) if hd_done(s, y, m) else store.trading_days(y, m, today)
                jobs += [(s, "BID", d) for d in bid_days]
            for s in symbols:
                jobs += [(s, "ASK", d) for d in store.sample_days(y, m, today)]
    if full_ask:
        for y, m in research + locked:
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
    ap.add_argument("--recon-days", type=int, default=9)
    ap.add_argument("--base-pause", type=float, default=2.0)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--full-ask", action="store_true")
    ap.add_argument("--timeout", type=float, default=90.0,
                    help="istek zaman aşımı (sn); sunucu yavaşken başarılı istekler 20-30 sn sürebiliyor")
    ap.add_argument("--ignore-histdata", action="store_true",
                    help="HistData ayları inmiş olsa da Dukascopy BID'in tamamını indir")
    args = ap.parse_args()
    try:
        os.nice(10)
    except OSError:
        pass

    today = datetime.now(timezone.utc).date()
    symbols = args.symbols.split(",")
    hd_done = None if args.ignore_histdata else (lambda s, y, m: store.is_month_done(s, HD_SIDE, y, m))
    jobs = build_jobs(symbols, _ym(args.start), today, args.recon_days, args.full_ask, hd_done=hd_done)
    pending = [j for j in jobs if not store.is_month_done(j[0], j[1], j[2].year, j[2].month)
               and not store.day_path(*j).exists()]
    q: "queue.Queue" = queue.Queue()
    for j in pending:
        q.put(j)
    lock = threading.Lock()
    st = {"ok": 0, "fails": 0, "last_error": None, "started": time.time()}
    status_path = market_dir() / "fetch_status.json"
    status_path.parent.mkdir(parents=True, exist_ok=True)
    print(f"Toplam iş {len(jobs)}, kalan {len(pending)}, iş parçacığı {args.workers}", flush=True)

    def write_status(current=None, finished=False):
        with lock:
            hours = max(1e-6, (time.time() - st["started"]) / 3600)
            rate = st["ok"] / hours
            remaining = len(pending) - st["ok"]
            status_path.write_text(json.dumps({
                "updated_at": datetime.now(timezone.utc).isoformat(), "total": len(jobs), "remaining": remaining,
                "done_this_run": st["ok"], "fails_this_run": st["fails"], "days_per_hour": round(rate, 1),
                "eta_hours": round(remaining / rate, 1) if rate > 0 and st["ok"] >= 5 else None,
                "last_error": st["last_error"], "current": current, "workers": args.workers,
                "finished": finished}, ensure_ascii=False))

    def worker(wid: int):
        pacer = store.Pacer(base=args.base_pause)
        while True:
            try:
                sym, side, day = q.get_nowait()
            except queue.Empty:
                return
            while True:
                try:
                    n = store.download_day(sym, side, day, fetcher=lambda s, d, sd: dk.fetch_day(
                        s, d, sd, attempts=1, timeout=args.timeout))
                    wait = pacer.on_success()
                    with lock:
                        st["ok"] += 1
                        k = st["ok"]
                    if k % 10 == 0:
                        print(f"[{wid}] {k}/{len(pending)} {sym} {side} {day}: {n} mum", flush=True)
                    break
                except dk.DataUnavailable as e:
                    wait = pacer.on_fail()
                    with lock:
                        st["fails"] += 1
                        st["last_error"] = str(e)
                    if pacer.fails in (1, 5) or pacer.fails % 10 == 0:
                        print(f"[{wid}] {sym} {side} {day}: {e} → {wait:.0f} sn (ardışık {pacer.fails})", flush=True)
                    write_status(f"{sym} {side} {day}")
                    time.sleep(wait)
            if side == "BID" or args.full_ask:
                with lock:
                    store.compact_month(sym, side, day.year, day.month, today)
            write_status(f"{sym} {side} {day}")
            time.sleep(wait)

    threads = [threading.Thread(target=worker, args=(i,), daemon=True) for i in range(args.workers)]
    for t in threads:
        t.start()
        time.sleep(1.0)
    for t in threads:
        t.join()
    write_status(finished=True)
    print("Bitti.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
