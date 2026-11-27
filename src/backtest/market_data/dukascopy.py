"""Dukascopy M1 mum dosyaları (BID/ASK) için çözücü ve yavaşlatmalı indirici.

Dosya: https://datafeed.dukascopy.com/datafeed/{SYM}/{YYYY}/{MM0}/{DD}/{SIDE}_candles_min_1.bi5
- Ay 0 tabanlıdır (Ocak = 00).
- Gövde LZMA; her kayıt 24 bayt `>5if`: saniye (gün başından), open, CLOSE, LOW, HIGH, hacim.
- Fiyatlar tam sayı noktadır: FX 1e5, JPY/XAU/NAS 1e3.
- Sunucu sık sık 503/429 veya 200 ile HTML hata gövdesi döner; üstel bekleme ile yeniden denenir.
"""
import lzma
import struct
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Optional

import polars as pl

BASE_URL = "https://datafeed.dukascopy.com/datafeed"
POINT = {"EURUSD": 1e5, "GBPUSD": 1e5, "USDJPY": 1e3, "XAUUSD": 1e3, "NAS100": 1e3}
DUKA_SYMBOL = {"NAS100": "USATECHIDXUSD"}
COLUMNS = ("ts", "open", "high", "low", "close", "volume")
BACKOFF = (2, 4, 8, 16)  # 5 deneme arasındaki beklemeler (sn)
RETRY_CODES = {429, 500, 502, 503, 504}


class DataUnavailable(Exception):
    """Veri şu an alınamıyor (yavaşlatma, HTML hata gövdesi veya bozuk dosya)."""


def day_url(symbol: str, day: date, side: str = "BID") -> str:
    sym = DUKA_SYMBOL.get(symbol.upper(), symbol.upper())
    return f"{BASE_URL}/{sym}/{day.year:04d}/{day.month - 1:02d}/{day.day:02d}/{side.upper()}_candles_min_1.bi5"


def empty_frame() -> pl.DataFrame:
    return pl.DataFrame(
        {"ts": [], "open": [], "high": [], "low": [], "close": [], "volume": []},
        schema={"ts": pl.Datetime("ms", "UTC"), "open": pl.Float64, "high": pl.Float64,
                "low": pl.Float64, "close": pl.Float64, "volume": pl.Float64},
    )


def _looks_like_html(raw: bytes) -> bool:
    return raw[:64].lstrip().startswith(b"<")


def decode_day(raw: bytes, symbol: str, day: date) -> pl.DataFrame:
    if not raw:
        return empty_frame()
    if _looks_like_html(raw):
        raise DataUnavailable("HTML hata gövdesi")
    try:
        data = lzma.decompress(raw)
    except lzma.LZMAError as e:
        raise DataUnavailable(f"LZMA çözülemedi: {e}") from e
    if len(data) % 24:
        raise DataUnavailable("kayıt boyu 24 baytın katı değil")
    point = POINT[symbol.upper()]
    base_ms = int(datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp() * 1000)
    rows = list(struct.iter_unpack(">5if", data))
    df = pl.DataFrame({
        "ts": [base_ms + r[0] * 1000 for r in rows],
        "open": [r[1] / point for r in rows],
        "high": [r[4] / point for r in rows],
        "low": [r[3] / point for r in rows],
        "close": [r[2] / point for r in rows],
        "volume": [float(r[5]) for r in rows],
    })
    return df.with_columns(pl.col("ts").cast(pl.Datetime("ms", "UTC")))


def fetch_day(symbol: str, day: date, side: str = "BID", opener: Optional[Callable] = None,
              sleep: Callable[[float], None] = time.sleep, timeout: float = 30.0,
              attempts: int = len(BACKOFF) + 1) -> bytes:
    """Gün dosyasını indirir. 404 → b"" (veri yok). Yavaşlatmada 5 denemeden sonra DataUnavailable."""
    opener = opener or urllib.request.urlopen
    req = urllib.request.Request(day_url(symbol, day, side), headers={"User-Agent": "Mozilla/5.0 SinyalciBT/1.0"})
    last = "bilinmiyor"
    for attempt in range(attempts):
        try:
            with opener(req, timeout=timeout) as resp:
                body = resp.read()
            if not _looks_like_html(body):
                return body
            last = "HTML gövde"
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return b""
            if e.code not in RETRY_CODES:
                raise DataUnavailable(f"HTTP {e.code}") from e
            last = f"HTTP {e.code}"
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            last = f"ağ: {e}"
        if attempt < min(len(BACKOFF), attempts - 1):
            sleep(BACKOFF[attempt])
    raise DataUnavailable(f"{symbol} {day} {side}: {last}")
