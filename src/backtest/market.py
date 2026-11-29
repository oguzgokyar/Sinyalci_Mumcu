"""BT3.1 — Geçmiş piyasa: M1 mid verisinden canlıdaki gibi 'kapanmış H1 + oluşan H1' mumları ve anlık fiyat.

Lookahead kuralı: as_of anında yalnızca KAPANMIŞ M1 mumları (ts + 1 dk <= as_of) görünür.
Oluşan H1 mumu, o saatin as_of'a kadar kapanmış dakikalarından kurulur (Biquote'un canlı mumu gibi).
"""
from bisect import bisect_right
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

import numpy as np
import polars as pl

from src.common.types import OHLCVBar, TimeFrame

MIN_MS = 60_000
MAX_QUOTE_AGE_MIN = 5  # canlı: WS tick 15 sn tazelik + REST; backtestte M1 çözünürlüğünde 5 dk
HOUR_MS = 3_600_000


def _ms(t: datetime) -> int:
    return int(t.timestamp() * 1000)


def _dt(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc)


class _Series:
    def __init__(self, df: pl.DataFrame):
        df = df.sort("ts")
        self.ts = df["ts"].dt.epoch("ms").to_numpy().astype(np.int64)
        self.o = df["open"].to_numpy()
        self.h = df["high"].to_numpy()
        self.l = df["low"].to_numpy()
        self.c = df["close"].to_numpy()
        self.v = df["volume"].to_numpy() if "volume" in df.columns else np.zeros(len(self.ts))
        self.spread = df["spread"].to_numpy() if "spread" in df.columns else np.zeros(len(self.ts))
        # saatlik kovalar: her M1 satırının saat başı
        self.hour = (self.ts // HOUR_MS) * HOUR_MS
        uniq, first = np.unique(self.hour, return_index=True)
        self.h_open_ts = uniq
        self.h_first = first
        self.h_last = np.append(first[1:], len(self.ts)) - 1
        self.H_o = self.o[first]
        self.H_c = self.c[self.h_last]
        self.H_h = np.maximum.reduceat(self.h, first) if len(first) else np.array([])
        self.H_l = np.minimum.reduceat(self.l, first) if len(first) else np.array([])
        self.H_v = np.add.reduceat(self.v, first) if len(first) else np.array([])
        self._tf_cache: Dict[int, tuple] = {}


TF_ENUM_BY_MIN = {
    1: TimeFrame.M1,
    5: TimeFrame.M5,
    15: TimeFrame.M15,
    60: TimeFrame.H1,
    240: TimeFrame.H4,
    1440: TimeFrame.D1,
}


def _build_tf_arrays(series: _Series, tf_minutes: int) -> tuple:
    tf_ms = tf_minutes * MIN_MS
    buckets = (series.ts // tf_ms) * tf_ms
    uniq, first = np.unique(buckets, return_index=True)
    last = np.append(first[1:], len(series.ts)) - 1
    return (
        uniq,
        series.o[first],
        np.maximum.reduceat(series.h, first) if len(first) else np.array([]),
        np.minimum.reduceat(series.l, first) if len(first) else np.array([]),
        series.c[last],
        np.add.reduceat(series.v, first) if len(first) else np.array([]),
    )


def bars_tf_from_market(market: "HistoricalMarket", symbol: str, as_of: datetime, tf_minutes: int = 60,
                       limit: int = 100, include_forming: bool = False) -> List[OHLCVBar]:
    if tf_minutes == 60:
        return market.bars(symbol, as_of, limit=limit, include_forming=include_forming)
    sym = symbol.upper()
    if sym not in market.s:
        return []
    S = market.s[sym]
    if tf_minutes not in S._tf_cache:
        S._tf_cache[tf_minutes] = _build_tf_arrays(S, tf_minutes)
    open_ts, Ao, Ah, Al, Ac, Av = S._tf_cache[tf_minutes]
    tf_ms = tf_minutes * MIN_MS
    a = _ms(as_of)
    n_closed = int(np.searchsorted(open_ts, a - tf_ms, side="right"))
    tf_enum = TF_ENUM_BY_MIN.get(tf_minutes, TimeFrame.H1)
    start = max(0, n_closed - limit)
    out = [
        OHLCVBar.model_construct(
            symbol=sym, timeframe=tf_enum, timestamp=_dt(int(open_ts[i])),
            open=float(Ao[i]), high=float(Ah[i]), low=float(Al[i]), close=float(Ac[i]), volume=float(Av[i]),
        )
        for i in range(start, n_closed)
    ]
    if include_forming:
        cur_bucket = (a // tf_ms) * tf_ms
        k = market._closed_minutes_end(sym, a)
        j0 = int(np.searchsorted(S.ts, cur_bucket, side="left"))
        if k > j0:
            out.append(OHLCVBar.model_construct(
                symbol=sym, timeframe=tf_enum, timestamp=_dt(cur_bucket),
                open=float(S.o[j0]), high=float(S.h[j0:k].max()), low=float(S.l[j0:k].min()),
                close=float(S.c[k - 1]), volume=float(S.v[j0:k].sum()),
            ))
    return out[-limit:]


class HistoricalMarket:
    def __init__(self, m1_by_symbol: Dict[str, pl.DataFrame]):
        self.s = {sym.upper(): _Series(df) for sym, df in m1_by_symbol.items() if df is not None and df.height}

    def symbols(self) -> List[str]:
        return list(self.s)

    def _closed_minutes_end(self, sym: str, as_of_ms: int) -> int:
        """as_of'ta kapanmış son M1 satırının indeksinin bir fazlası (ts + 1 dk <= as_of)."""
        return int(np.searchsorted(self.s[sym].ts, as_of_ms - MIN_MS, side="right"))

    def price(self, symbol: str, as_of: datetime) -> Optional[float]:
        """as_of'ta kapanmış son M1 mid kapanışı. Son mum MAX_QUOTE_AGE_MIN'den eskiyse None (piyasa kapalı /
        veri boşluğu → canlıdaki gibi tick yok; otopilot NO_LIVE_PRICE ile reddeder)."""
        sym = symbol.upper()
        if sym not in self.s:
            return None
        k = self._closed_minutes_end(sym, _ms(as_of))
        if k <= 0:
            return None
        if _ms(as_of) - (int(self.s[sym].ts[k - 1]) + MIN_MS) > MAX_QUOTE_AGE_MIN * MIN_MS:
            return None
        return float(self.s[sym].c[k - 1])

    def last_minute(self, symbol: str, as_of: datetime) -> Optional[int]:
        sym = symbol.upper()
        if sym not in self.s:
            return None
        k = self._closed_minutes_end(sym, _ms(as_of))
        return int(self.s[sym].ts[k - 1]) if k > 0 else None

    def spread(self, symbol: str, as_of: datetime) -> Optional[float]:
        sym = symbol.upper()
        k = self._closed_minutes_end(sym, _ms(as_of)) if sym in self.s else 0
        return float(self.s[sym].spread[k - 1]) if k > 0 else None

    def bars(self, symbol: str, as_of: datetime, limit: int = 50, include_forming: bool = True) -> List[OHLCVBar]:
        sym = symbol.upper()
        if sym not in self.s:
            return []
        S = self.s[sym]
        a = _ms(as_of)
        cur_hour = (a // HOUR_MS) * HOUR_MS
        # kapanmış saatler: açılışı + 1 saat <= as_of
        n_closed = int(np.searchsorted(S.h_open_ts, a - HOUR_MS, side="right"))
        out = []
        start = max(0, n_closed - limit)
        for i in range(start, n_closed):
            out.append(OHLCVBar.model_construct(symbol=sym, timeframe=TimeFrame.H1, timestamp=_dt(int(S.h_open_ts[i])),
                                                open=float(S.H_o[i]), high=float(S.H_h[i]), low=float(S.H_l[i]),
                                                close=float(S.H_c[i]), volume=float(S.H_v[i])))
        if include_forming:
            k = self._closed_minutes_end(sym, a)
            j0 = int(np.searchsorted(S.ts, cur_hour, side="left"))
            if k > j0:
                out.append(OHLCVBar.model_construct(
                    symbol=sym, timeframe=TimeFrame.H1, timestamp=_dt(cur_hour),
                    open=float(S.o[j0]), high=float(S.h[j0:k].max()), low=float(S.l[j0:k].min()),
                    close=float(S.c[k - 1]), volume=float(S.v[j0:k].sum())))
        return out[-limit:]

    def bars_tf(self, symbol: str, as_of: datetime, tf_minutes: int = 60,
                limit: int = 100, include_forming: bool = False) -> List[OHLCVBar]:
        return bars_tf_from_market(self, symbol, as_of, tf_minutes=tf_minutes, limit=limit, include_forming=include_forming)

    def minute_bar(self, symbol: str, minute_ms: int):
        """Tam olarak o dakikanın M1 mumu (yoksa None): (open, high, low, close)."""
        S = self.s.get(symbol.upper())
        if S is None:
            return None
        i = int(np.searchsorted(S.ts, minute_ms, side="left"))
        if i < len(S.ts) and S.ts[i] == minute_ms:
            return float(S.o[i]), float(S.h[i]), float(S.l[i]), float(S.c[i])
        return None

    def all_minutes(self, start: datetime, end: datetime) -> np.ndarray:
        """Herhangi bir sembolde M1 verisi olan dakikalar (sıralı, tekil)."""
        a, b = _ms(start), _ms(end)
        arrs = [S.ts[(S.ts >= a) & (S.ts < b)] for S in self.s.values()]
        return np.unique(np.concatenate(arrs)) if arrs else np.array([], dtype=np.int64)
