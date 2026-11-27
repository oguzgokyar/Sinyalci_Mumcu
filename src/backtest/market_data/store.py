"""Aylık parquet deposu.

Yerleşim (market_dir()/m1/{SYM}/{SIDE}/):
- {YYYY-MM}.parquet + {YYYY-MM}.done : tamamlanmış ay (gün dosyaları birleştirilmiş)
- days/{YYYY-MM-DD}.parquet           : inen her gün hemen yazılır (yavaşlatmada ilerleme kaybolmaz)

Yükleme, ay dosyası ile henüz birleştirilmemiş gün dosyalarını birlikte okur.
"""
import calendar
import hashlib
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Iterable, List, Optional, Tuple

import polars as pl

from src.backtest.paths import market_dir
from src.backtest.market_data import dukascopy as dk


def side_dir(symbol: str, side: str) -> Path:
    return market_dir() / "m1" / symbol.upper() / side.upper()


def month_path(symbol: str, side: str, year: int, month: int) -> Path:
    return side_dir(symbol, side) / f"{year:04d}-{month:02d}.parquet"


def day_path(symbol: str, side: str, day: date) -> Path:
    return side_dir(symbol, side) / "days" / f"{day.isoformat()}.parquet"


def months_between(start: date, end: date) -> List[Tuple[int, int]]:
    out, y, m = [], start.year, start.month
    while (y, m) <= (end.year, end.month):
        out.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def trading_days(year: int, month: int, today: Optional[date] = None) -> List[date]:
    """Ayın istenecek günleri: Cumartesi hariç (piyasa kapalı), bugün ve sonrası hariç (dosya tamamlanmadı)."""
    today = today or datetime.now(timezone.utc).date()
    last = calendar.monthrange(year, month)[1]
    return [d for d in (date(year, month, i) for i in range(1, last + 1)) if d < today and d.weekday() != 5]


def sample_days(year: int, month: int, today: Optional[date] = None, per_month: int = 2) -> List[date]:
    """Spread modeli için örnek günler: ayın Salı ve Çarşamba günlerinden eşit aralıklı seçim."""
    cands = [d for d in trading_days(year, month, today) if d.weekday() in (1, 2)]
    if len(cands) <= per_month:
        return cands
    step = len(cands) / per_month
    return [cands[int(i * step + step / 2)] for i in range(per_month)]


def is_month_done(symbol: str, side: str, year: int, month: int) -> bool:
    return month_path(symbol, side, year, month).with_suffix(".done").exists()


def _write_atomic(df: pl.DataFrame, p: Path) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    df.write_parquet(tmp)
    tmp.replace(p)


def write_month(symbol: str, side: str, year: int, month: int, df: pl.DataFrame,
                merge: bool = False, mark_done: bool = True) -> int:
    """Bir ayı tek seferde yazar (ör. HistData arşivinden).

    merge=True: mevcut ay dosyasıyla birleştirir (aynı dakika → mevcut kalır).
    mark_done=False: ayı tamamlanmış saymaz (ör. önceki arşivden taşan birkaç saat). Zaten .done olan
    bir ay işaretli kalır, sayısı güncellenir.
    """
    p = month_path(symbol, side, year, month)
    df = df.with_columns(pl.col("ts").cast(pl.Datetime("ms", "UTC")))
    if merge and p.exists():
        old = pl.read_parquet(p).with_columns(pl.col("ts").cast(pl.Datetime("ms", "UTC")))
        df = pl.concat([old, df.select(old.columns)])
    df = df.unique(subset="ts", keep="first").sort("ts")
    _write_atomic(df, p)
    done = p.with_suffix(".done")
    if mark_done or done.exists():
        done.write_text(str(df.height))
    return df.height


def download_day(symbol: str, side: str, day: date, fetcher: Callable = dk.fetch_day) -> Optional[int]:
    """Günü indirip hemen yazar. Zaten varsa None (istek atılmaz). Boş gün de (0 satır) yazılır."""
    p = day_path(symbol, side, day)
    if p.exists():
        return None
    df = dk.decode_day(fetcher(symbol, day, side), symbol, day)
    _write_atomic(df, p)
    return df.height


def compact_month(symbol: str, side: str, year: int, month: int, today: Optional[date] = None) -> Optional[int]:
    """Ayın bütün günleri inmiş ve ay geçmişte kalmışsa gün dosyalarını tek ay dosyasında birleştirir."""
    today = today or datetime.now(timezone.utc).date()
    last = date(year, month, calendar.monthrange(year, month)[1])
    days = trading_days(year, month, today)
    if last >= today or not all(day_path(symbol, side, d).exists() for d in days):
        return None
    frames = [pl.read_parquet(day_path(symbol, side, d)) for d in days]
    df = pl.concat([f for f in frames if f.height]) if any(f.height for f in frames) else dk.empty_frame()
    p = month_path(symbol, side, year, month)
    _write_atomic(df, p)
    p.with_suffix(".done").write_text(str(df.height))
    for d in days:
        day_path(symbol, side, d).unlink(missing_ok=True)
    return df.height


def download_month(symbol: str, side: str, year: int, month: int,
                   fetcher: Callable = dk.fetch_day, today: Optional[date] = None,
                   pause: Callable[[], None] = lambda: None, days: Optional[List[date]] = None) -> int:
    """Ayın (veya verilen günlerin) eksik günlerini indirir. Tamamlanmış ay atlanır (-1).

    Bir gün başarısız olursa DataUnavailable yükselir; o ana kadar inen günler diskte kalır.
    Dönen değer: aydaki toplam mum sayısı.
    """
    if is_month_done(symbol, side, year, month):
        return -1
    for d in (days if days is not None else trading_days(year, month, today)):
        if download_day(symbol, side, d, fetcher) is not None:
            pause()
    if days is None:
        n = compact_month(symbol, side, year, month, today)
        if n is not None:
            return n
    return sum(pl.read_parquet(p).height for p in _day_files(symbol, side, year, month))


def _day_files(symbol: str, side: str, year: int, month: int) -> List[Path]:
    return sorted((side_dir(symbol, side) / "days").glob(f"{year:04d}-{month:02d}-*.parquet"))


def load_m1(symbol: str, side: str, start: datetime, end: datetime) -> pl.DataFrame:
    """[start, end) aralığındaki M1 mumları; düz ve hacimsiz (işlem görmemiş) mumlar elenir."""
    frames = []
    for y, m in months_between(start.date(), (end - timedelta(microseconds=1)).date()):
        p = month_path(symbol, side, y, m)
        if p.exists():
            frames.append(pl.read_parquet(p))
        frames.extend(pl.read_parquet(f) for f in _day_files(symbol, side, y, m))
    frames = [f for f in frames if f.height]
    if not frames:
        return dk.empty_frame()
    df = pl.concat(frames).with_columns(pl.col("ts").cast(pl.Datetime("ms", "UTC")))
    flat = (pl.col("open") == pl.col("high")) & (pl.col("high") == pl.col("low")) & \
           (pl.col("low") == pl.col("close")) & (pl.col("volume") == 0)
    return (df.filter((pl.col("ts") >= start) & (pl.col("ts") < end) & ~flat)
              .unique(subset="ts", keep="first").sort("ts"))


def coverage() -> dict:
    """{SYM: {SIDE: {"done": [ay...], "days": {ay: gün_sayısı}}}}"""
    out: dict = {}
    root = market_dir() / "m1"
    if not root.exists():
        return out
    for sdir in sorted(root.glob("*/*")):
        sym, side = sdir.parent.name, sdir.name
        rec = {"done": sorted(p.stem for p in sdir.glob("*.done")), "days": {}}
        for p in sorted(sdir.glob("days/*.parquet")):
            rec["days"][p.stem[:7]] = rec["days"].get(p.stem[:7], 0) + 1
        out.setdefault(sym, {})[side] = rec
    return out


def manifest_hash(paths: Optional[Iterable[Path]] = None) -> str:
    """Depodaki tüm parquet dosyalarının içerik hash'i (koşu tekrarlanabilirliği için)."""
    files = sorted(paths) if paths is not None else sorted((market_dir() / "m1").glob("**/*.parquet"))
    h = hashlib.sha256()
    for p in files:
        h.update(str(p.relative_to(market_dir())).encode())
        h.update(hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()


class Pacer:
    """Uyarlanabilir istek hızı: başarıda taban bekleme, ardışık hatada 30 → 60 → 120 … en fazla max_wait sn."""

    def __init__(self, base: float = 3.0, max_wait: float = 600.0):
        self.base, self.max_wait, self.fails = base, max_wait, 0

    def on_success(self) -> float:
        self.fails = 0
        return self.base

    def on_fail(self) -> float:
        self.fails += 1
        return min(self.max_wait, 30.0 * (2 ** (self.fails - 1)))
