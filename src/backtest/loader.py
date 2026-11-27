"""Depodan geçmiş piyasayı yükler: BID M1 + (varsa) ASK M1 → mid ve dakika spread'i.

BID kaynağı ay bazında seçilir (bir ay içinde kaynaklar karışmaz):
  1. Dukascopy BID ayı tamamlanmışsa (.done) → Dukascopy
  2. Değilse HistData ayı varsa (side=HDBID) → HistData
  3. Değilse → Dukascopy'nin inmiş günleri (kısmi)
ASK (gerçek spread) yalnızca Dukascopy BID ile eşlenir; HistData aylarında saatlik spread modeli kullanılır.
Spread modeli Dukascopy BID + ASK örnek günlerinden kurulur (aynı kaynak).
"""
import calendar
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Tuple

import polars as pl

from src.backtest.market import HistoricalMarket
from src.backtest.market_data import histdata as hd
from src.backtest.market_data import resample, store


def _all_ask(symbol: str) -> pl.DataFrame:
    """Spread modeli için depodaki bütün ASK günleri (örnek günler)."""
    frames = [pl.read_parquet(p) for p in sorted(store.side_dir(symbol, "ASK").glob("**/*.parquet"))]
    frames = [f for f in frames if f.height]
    return pl.concat(frames).with_columns(pl.col("ts").cast(pl.Datetime("ms", "UTC"))) if frames else pl.DataFrame()


def bid_source(symbol: str, year: int, month: int) -> str:
    if store.is_month_done(symbol, "BID", year, month):
        return "dukascopy"
    if store.is_month_done(symbol, hd.SIDE, year, month):
        return "histdata"
    return "dukascopy"


def _month_windows(start: datetime, end: datetime) -> List[Tuple[int, int, datetime, datetime]]:
    out = []
    for y, m in store.months_between(start.date(), (end - timedelta(microseconds=1)).date()):
        ms = datetime(y, m, 1, tzinfo=timezone.utc)
        me = ms + timedelta(days=calendar.monthrange(y, m)[1])
        out.append((y, m, max(ms, start), min(me, end)))
    return out


def load_bid(symbol: str, start: datetime, end: datetime) -> Tuple[pl.DataFrame, List[Tuple[datetime, datetime]]]:
    """(BID M1, Dukascopy kaynaklı zaman pencereleri)."""
    frames, duka = [], []
    for y, m, lo, hi in _month_windows(start, end):
        src = bid_source(symbol, y, m)
        df = store.load_m1(symbol, "BID" if src == "dukascopy" else hd.SIDE, lo, hi)
        if src == "dukascopy":
            duka.append((lo, hi))
        if df.height:
            frames.append(df)
    bid = pl.concat(frames).sort("ts") if frames else store.load_m1(symbol, "BID", start, start)
    return bid, duka


def load_mid(symbol: str, start: datetime, end: datetime) -> pl.DataFrame:
    bid, duka_windows = load_bid(symbol, start, end)
    if bid.is_empty():
        return bid
    ask = store.load_m1(symbol, "ASK", start, end)
    if not ask.is_empty():
        keep = pl.lit(False)
        for lo, hi in duka_windows:
            keep = keep | ((pl.col("ts") >= lo) & (pl.col("ts") < hi))
        ask = ask.filter(keep)
    all_ask = _all_ask(symbol)
    model = None
    if not all_ask.is_empty():
        lo, hi = all_ask["ts"].min(), all_ask["ts"].max()
        bid_for_model = store.load_m1(symbol, "BID", lo, hi + timedelta(minutes=1))  # yalnızca Dukascopy BID
        model = resample.spread_model(bid_for_model, all_ask, symbol)
    return resample.to_mid(bid, ask if not ask.is_empty() else None, symbol, spread_by_hour=model)


def load_market(symbols: List[str], start: datetime, end: datetime, warmup_days: int = 7) -> HistoricalMarket:
    """warmup: ilk kararda 50 H1 mum hazır olsun diye başlangıçtan önceki günler de yüklenir."""
    frames: Dict[str, pl.DataFrame] = {}
    for s in symbols:
        frames[s] = load_mid(s, start - timedelta(days=warmup_days), end)
    return HistoricalMarket(frames)
