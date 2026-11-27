"""HistData.com M1 BID arşivlerini indirir ve depoya (side=HDBID) aylık yazar.

Geçmiş yıllar tek yıllık dosya, içinde bulunulan yıl tamamlanmış aylar aylık dosya olarak iner.
Tamamlanmış ay (.done) atlanır; kaldığı yerden devam eder. Dosyalar arasında nazik bekleme vardır.

  PYTHONPATH=. .venv/bin/python -u scripts/bt_fetch_histdata.py --start 2023-01
  PYTHONPATH=. .venv/bin/python -u scripts/bt_fetch_histdata.py --parity-only   # Dukascopy BID ile karşılaştırma
"""
import argparse
import json
import os
import sys
import time
from datetime import date, datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.backtest.market_data import histdata as hd  # noqa: E402
from src.backtest.market_data import store  # noqa: E402
from src.backtest.paths import market_dir  # noqa: E402

SYMBOLS = "EURUSD,GBPUSD,USDJPY,XAUUSD,NAS100"


def plan_archives(symbols, start: date, today: date, done):
    """[(symbol, year, month|None)] — month None = yıllık arşiv. done(sym, y, m) → ay zaten var mı."""
    plan = []
    for s in symbols:
        for y in range(start.year, today.year):
            months = [m for m in range(1, 13) if (y, m) >= (start.year, start.month)]
            if not all(done(s, y, m) for m in months):
                plan.append((s, y, None))
        if today.year >= start.year:
            first = start.month if start.year == today.year else 1
            for m in range(first, today.month):
                if not done(s, today.year, m):
                    plan.append((s, today.year, m))
    return plan


def ingest(symbol: str, csv: bytes, start: date, main_months) -> dict:
    """CSV'yi aylara böler, start ayından itibaren mevcut ay dosyalarıyla birleştirerek yazar.

    main_months: arşivin asıl ayları (yıllık arşivde 12 ay, aylık arşivde 1 ay). Yalnızca bunlar
    'tamamlandı' işaretlenir; EST→UTC dönüşümüyle komşu aya taşan saatler eklenir ama o ay
    kendi arşivi gelene kadar tamamlanmış sayılmaz. {(y, m): yazılan mum sayısı (bu arşivden)}
    """
    written = {}
    for (y, m), part in sorted(hd.split_months(hd.parse_csv(csv)).items()):
        if (y, m) < (start.year, start.month):
            continue
        store.write_month(symbol, hd.SIDE, y, m, part, merge=True, mark_done=(y, m) in main_months)
        written[(y, m)] = part.height
    return written


def main_months_of(year: int, month) -> set:
    return {(year, month)} if month else {(year, m) for m in range(1, 13)}


def parity_report(symbols) -> dict:
    """Dukascopy BID'in bulunduğu dakikalarda HistData ile kapanış farkı ve saat kayması."""
    out = {}
    for s in symbols:
        duka_files = sorted(store.side_dir(s, "BID").glob("**/*.parquet"))
        if not duka_files:
            out[s] = {"n": 0, "note": "Dukascopy BID yok"}
            continue
        import polars as pl
        ref = pl.concat([pl.read_parquet(p) for p in duka_files if pl.read_parquet(p).height]) \
            .with_columns(pl.col("ts").cast(pl.Datetime("ms", "UTC")))
        lo, hi = ref["ts"].min(), ref["ts"].max()
        hdf = store.load_m1(s, hd.SIDE, lo, hi)
        r = hd.parity(hdf, ref)
        out[s] = {k: (round(v, 6) if isinstance(v, float) else v) for k, v in r.items()}
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbols", default=SYMBOLS)
    ap.add_argument("--start", default="2023-01")
    ap.add_argument("--pause", type=float, default=4.0, help="arşivler arası bekleme (sn)")
    ap.add_argument("--parity-only", action="store_true")
    args = ap.parse_args()
    symbols = args.symbols.split(",")
    y, m = args.start.split("-")[:2]
    start = date(int(y), int(m), 1)
    today = datetime.now(timezone.utc).date()
    status_path = market_dir() / "histdata_status.json"
    status_path.parent.mkdir(parents=True, exist_ok=True)

    log = {"started_at": datetime.now(timezone.utc).isoformat(), "archives": [], "errors": []}
    if not args.parity_only:
        plan = plan_archives(symbols, start, today, done=lambda s, yy, mm: store.is_month_done(s, hd.SIDE, yy, mm))
        print(f"İndirilecek arşiv: {len(plan)}", flush=True)
        for i, (s, yy, mm) in enumerate(plan, 1):
            label = f"{s} {yy}" + (f"-{mm:02d}" if mm else "")
            t = time.time()
            try:
                csv = hd.fetch_archive(s, yy, mm, today=today)
                w = ingest(s, csv, start, main_months_of(yy, mm))
                n = sum(w.values())
                log["archives"].append({"archive": label, "months": len(w), "bars": n, "sec": round(time.time() - t, 1)})
                print(f"[{i}/{len(plan)}] {label}: {len(w)} ay, {n:,} mum, {time.time() - t:.1f} sn", flush=True)
            except hd.DataUnavailable as e:
                log["errors"].append({"archive": label, "error": str(e)})
                print(f"[{i}/{len(plan)}] {label}: ALINAMADI — {e}", flush=True)
            status_path.write_text(json.dumps(log, ensure_ascii=False, indent=1))
            time.sleep(args.pause)
    log["parity"] = parity_report(symbols)
    log["finished_at"] = datetime.now(timezone.utc).isoformat()
    status_path.write_text(json.dumps(log, ensure_ascii=False, indent=1))
    print(json.dumps(log["parity"], ensure_ascii=False, indent=1), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
