"""HistData.com M1 (BID) arşivleri: indirme, çözme, aylara bölme.

- Geçmiş yıllar tek yıllık dosya: /ascii/1-minute-bar-quotes/{pair}/{YYYY}
- İçinde bulunulan yıl aylık dosyalar: /ascii/1-minute-bar-quotes/{pair}/{YYYY}/{M}
- İndirme: sayfadaki gizli form alanları (tk = indirme anahtarı) get.php'ye POST edilir; yanıt ZIP.
- CSV: "YYYYMMDD HHMMSS;open;high;low;close;volume". Saat **New York duvar saati (yaz saati dahil)**.
  HistData belgesi "EST, yaz saati yok" der, ama veri bununla çelişiyor (27.11.2026 doğrulaması):
  haftalık FX açılışı ham veride kışın da yazın da Pazar 17:00; Dukascopy BID ile Temmuz 2026
  paritesinde sabit +5 saat dönüşümü 60 dk kayıyor, NY saat dilimiyle fark ~0. Hacim her zaman 0.
- Fiyat BID'dir (Dukascopy BID ile parite raporu: scripts/bt_fetch_histdata.py --parity).
"""
import io
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import date, datetime, timezone
from http.cookiejar import CookieJar
from typing import Callable, Dict, Optional, Tuple

import polars as pl

BASE = "https://www.histdata.com"
PAGE_PATH = "/download-free-forex-historical-data/?/ascii/1-minute-bar-quotes"
HD_SYMBOL = {"NAS100": "NSXUSD"}
SIDE = "HDBID"  # depoda Dukascopy BID'den ayrı tutulur (kaynaklar karışmasın)
NY_TZ = "America/New_York"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36 SinyalciBT/1.0"
BACKOFF = (5, 15, 45)


class DataUnavailable(Exception):
    """Arşiv şu an alınamıyor (anahtar yok, ZIP değil, ağ hatası)."""


def hd_symbol(symbol: str) -> str:
    return HD_SYMBOL.get(symbol.upper(), symbol.upper())


def page_url(symbol: str, year: int, month: Optional[int] = None, today: Optional[date] = None) -> str:
    today = today or datetime.now(timezone.utc).date()
    base = f"{BASE}{PAGE_PATH}/{hd_symbol(symbol).lower()}/{year}"
    if year < today.year:
        return base
    if month is None:
        raise ValueError("İçinde bulunulan yıl için ay gerekli (HistData aylık dosya verir)")
    return f"{base}/{month}"


def parse_form(html: str) -> Dict[str, str]:
    fields = dict(re.findall(r'<input type="hidden" name="(\w+)" id="\w+" value="([^"]*)"', html))
    if not fields.get("tk"):
        raise DataUnavailable("indirme anahtarı (tk) boş: dosya bu adreste yok")
    return fields


def extract_csv(zbytes: bytes) -> bytes:
    try:
        with zipfile.ZipFile(io.BytesIO(zbytes)) as z:
            name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
            return z.read(name)
    except (zipfile.BadZipFile, StopIteration) as e:
        raise DataUnavailable(f"ZIP değil ya da CSV yok ({len(zbytes)} bayt)") from e


def parse_csv(raw: bytes) -> pl.DataFrame:
    df = pl.read_csv(io.BytesIO(raw), separator=";", has_header=False,
                     new_columns=["t", "open", "high", "low", "close", "volume"],
                     schema_overrides={"t": pl.Utf8, "open": pl.Float64, "high": pl.Float64,
                                       "low": pl.Float64, "close": pl.Float64, "volume": pl.Float64})
    # New York duvar saati → UTC. DST geçiş saatleri (Pazar 01-03) piyasa kapalıyken olur; belirsiz
    # saatte ilk eşleşme alınır, var olmayan saat düşürülür.
    ts = (pl.col("t").str.strptime(pl.Datetime("ms"), "%Y%m%d %H%M%S")
            .dt.replace_time_zone(NY_TZ, ambiguous="earliest", non_existent="null")
            .dt.convert_time_zone("UTC"))
    return (df.with_columns(ts.alias("ts")).drop_nulls("ts")
              .select("ts", "open", "high", "low", "close", "volume")
              .unique(subset="ts", keep="first").sort("ts"))


def split_months(df: pl.DataFrame) -> Dict[Tuple[int, int], pl.DataFrame]:
    out = {}
    keyed = df.with_columns(pl.col("ts").dt.year().alias("_y"), pl.col("ts").dt.month().alias("_m"))
    for (y, m), part in keyed.group_by(["_y", "_m"]):
        out[(int(y), int(m))] = part.drop("_y", "_m").sort("ts")
    return out


def parity(hd_df: pl.DataFrame, ref_df: pl.DataFrame, shifts_min=(-180, -120, -60, 0, 60, 120, 180)) -> dict:
    """HistData M1 kapanışlarını referansla (Dukascopy BID) karşılaştırır.

    Her saat kaymasında (HistData ts + kayma) ortak dakikalardaki ortalama mutlak kapanış farkı ölçülür.
    best_shift_min = 0 olmalı; değilse saat dönüşümü yanlıştır. mean_diff işaretli farktır (HD − ref).
    """
    ref = ref_df.select("ts", pl.col("close").alias("r"))
    res = {}
    for s in shifts_min:
        j = hd_df.select((pl.col("ts") + pl.duration(minutes=s)).alias("ts"), pl.col("close").alias("h")).join(ref, on="ts")
        if j.height:
            res[s] = (float((j["h"] - j["r"]).abs().mean()), float((j["h"] - j["r"]).mean()), j.height)
    if not res:
        return {"n": 0, "best_shift_min": None, "by_shift": {}}
    best = min(res, key=lambda s: res[s][0])
    return {"n": res[best][2], "best_shift_min": best, "mean_abs": res[best][0], "mean_diff": res[best][1],
            "by_shift": {s: round(v[0], 6) for s, v in res.items()}}


def fetch_archive(symbol: str, year: int, month: Optional[int] = None, opener: Optional[Callable] = None,
                  today: Optional[date] = None, sleep: Callable[[float], None] = time.sleep,
                  timeout: float = 120.0) -> bytes:
    """Sayfayı açar, form alanlarını okur, ZIP'i POST ile indirir ve içindeki CSV'yi döner."""
    if opener is None:
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar())).open
    url = page_url(symbol, year, month, today)
    last = "bilinmiyor"
    for attempt in range(len(BACKOFF) + 1):
        try:
            with opener(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=timeout) as r:
                fields = parse_form(r.read().decode("utf-8", "ignore"))
            post = urllib.request.Request(
                f"{BASE}/get.php", data=urllib.parse.urlencode(fields).encode(),
                headers={"User-Agent": UA, "Referer": url, "Origin": BASE,
                         "Content-Type": "application/x-www-form-urlencoded"})
            with opener(post, timeout=timeout) as r:
                return extract_csv(r.read())
        except DataUnavailable as e:
            if "tk" in str(e):
                raise  # dosya yok: yeniden denemek anlamsız
            last = str(e)
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            last = f"ağ: {e}"
        if attempt < len(BACKOFF):
            sleep(BACKOFF[attempt])
    raise DataUnavailable(f"{symbol} {year}-{month or ''}: {last}")
