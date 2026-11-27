"""Depodan geçmiş piyasayı yükler: BID M1 + (varsa) ASK M1 → mid ve dakika spread'i."""
from datetime import datetime, timedelta
from typing import Dict, List

import polars as pl

from src.backtest.market import HistoricalMarket
from src.backtest.market_data import resample, store


def _all_ask(symbol: str) -> pl.DataFrame:
    """Spread modeli için depodaki bütün ASK günleri (örnek günler)."""
    frames = [pl.read_parquet(p) for p in sorted(store.side_dir(symbol, "ASK").glob("**/*.parquet"))]
    frames = [f for f in frames if f.height]
    return pl.concat(frames).with_columns(pl.col("ts").cast(pl.Datetime("ms", "UTC"))) if frames else pl.DataFrame()


def load_mid(symbol: str, start: datetime, end: datetime) -> pl.DataFrame:
    bid = store.load_m1(symbol, "BID", start, end)
    if bid.is_empty():
        return bid
    ask = store.load_m1(symbol, "ASK", start, end)
    all_ask = _all_ask(symbol)
    model = None
    if not all_ask.is_empty():
        lo, hi = all_ask["ts"].min(), all_ask["ts"].max()
        bid_for_model = store.load_m1(symbol, "BID", lo, hi + timedelta(minutes=1))
        model = resample.spread_model(bid_for_model, all_ask, symbol)
    return resample.to_mid(bid, ask if not ask.is_empty() else None, symbol, spread_by_hour=model)


def load_market(symbols: List[str], start: datetime, end: datetime, warmup_days: int = 7) -> HistoricalMarket:
    """warmup: ilk kararda 50 H1 mum hazır olsun diye başlangıçtan önceki günler de yüklenir."""
    frames: Dict[str, pl.DataFrame] = {}
    for s in symbols:
        frames[s] = load_mid(s, start - timedelta(days=warmup_days), end)
    return HistoricalMarket(frames)
