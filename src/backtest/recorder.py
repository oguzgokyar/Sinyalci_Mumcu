"""BT0 — canlıda veri biriktirme: Biquote mum kaydı, haber arşivi, karar günlüğü.

Üçü de canlı davranışı değiştirmez; yalnızca dosyaya yazar ve hata yutulur (döngü durmaz).
"""
import gzip
import hashlib
import json
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional

import polars as pl

from src.backtest.paths import journal_dir, market_dir, news_archive_dir

JOURNAL_VERSION = 2  # v2: H4 mumları ("<SYM>|H4") da yazılır (SMC v2)
BIQUOTE_ALIAS = {"NAS100": "USTEC", "US100": "USTEC", "NDX": "USTEC"}
_LIMITS = {"1h": 48, "5m": 300}


def _fetch_biquote_raw(symbol: str, interval: str, limit: int) -> List[Dict[str, Any]]:
    sym = BIQUOTE_ALIAS.get(symbol.upper(), symbol.upper())
    url = f"https://biquote.io/api/{sym}/ohlc?interval={interval}&limit={limit}"
    req = urllib.request.Request(url, headers={"User-Agent": "SinyalciMumcu/1.0 recorder"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode())
    return data.get("bars", []) if isinstance(data, dict) else data


def _bars_to_frame(raw: List[Dict[str, Any]]) -> pl.DataFrame:
    closed = [b for b in raw if not b.get("isOpen")]
    if not closed:
        return pl.DataFrame()
    df = pl.DataFrame({
        "ts": [datetime.fromisoformat(b["openTime"].replace("Z", "+00:00")) for b in closed],
        "open": [float(b["open"]) for b in closed],
        "high": [float(b["high"]) for b in closed],
        "low": [float(b["low"]) for b in closed],
        "close": [float(b["close"]) for b in closed],
        "volume": [float(b.get("tickVolume") or b.get("volume") or 0) for b in closed],
    })
    return df.with_columns(pl.col("ts").dt.convert_time_zone("UTC").dt.cast_time_unit("ms")).sort("ts")


def record_biquote(symbols: Iterable[str], intervals=("1h", "5m"),
                   fetch: Optional[Callable] = None) -> int:
    """Kapanmış Biquote mumlarını aylık parquet dosyalarına ekler. Dönen değer: eklenen yeni mum sayısı."""
    fetch = fetch or (lambda s, iv, lim: _fetch_biquote_raw(s, iv, lim))
    added = 0
    for sym in symbols:
        for iv in intervals:
            try:
                df = _bars_to_frame(fetch(sym, iv, _LIMITS.get(iv, 100)))
            except Exception as e:  # ağ hatası kaydı durdurmaz
                print(f"Biquote kaydedici {sym} {iv}: {e}")
                continue
            if df.is_empty():
                continue
            for (ym,), part in df.group_by(pl.col("ts").dt.strftime("%Y-%m"), maintain_order=True):
                p = market_dir() / "biquote" / sym.upper() / iv / f"{ym}.parquet"
                p.parent.mkdir(parents=True, exist_ok=True)
                old = pl.read_parquet(p) if p.exists() else part.clear()
                merged = pl.concat([old, part]).unique(subset="ts", keep="first").sort("ts")
                added += merged.height - old.height
                tmp = p.with_suffix(".tmp")
                merged.write_parquet(tmp)
                tmp.replace(p)
    return added


def archive_news(raw_events: List[Dict[str, Any]], now: Optional[datetime] = None) -> Optional[Path]:
    """Haftalık FF takvimini ISO hafta dosyasına saklar; içerik değişmediyse yazmaz (None döner)."""
    now = now or datetime.now(timezone.utc)
    y, w, _ = now.isocalendar()
    p = news_archive_dir() / f"{y}-W{w:02d}.json"
    body = json.dumps(raw_events, ensure_ascii=False, sort_keys=True)
    digest = hashlib.sha256(body.encode()).hexdigest()
    if p.exists():
        try:
            if json.loads(p.read_text()).get("sha256") == digest:
                return None
        except (ValueError, OSError):
            pass
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"saved_at": now.isoformat(), "sha256": digest, "events": raw_events},
                            ensure_ascii=False, indent=1))
    return p


def _hash_bars(bars: List[Dict[str, Any]]) -> str:
    return hashlib.sha256(json.dumps(bars, sort_keys=True, default=str).encode()).hexdigest()[:16]


class JournalWriter:
    """Karar günlüğü: her otopilot döngüsünün girdileri ve kararı, günlük gzip JSONL dosyasına."""

    def __init__(self, retention_days: int = 30):
        self.retention = timedelta(days=retention_days)
        self._last_closed_hash: Dict[str, str] = {}
        self._rotated_for: Optional[str] = None

    def bars_entry(self, symbol: str, closed: List[Dict[str, Any]], forming: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        """Kapanmış mum kümesi değiştiyse tamamını, değişmediyse yalnızca hash'ini ve oluşan mumu yazar."""
        h = _hash_bars(closed)
        entry: Dict[str, Any] = {"closed_hash": h, "forming": forming}
        if self._last_closed_hash.get(symbol) != h:
            entry["closed"] = closed
            self._last_closed_hash[symbol] = h
        return entry

    def write(self, record: Dict[str, Any], now: Optional[datetime] = None) -> Path:
        now = now or datetime.now(timezone.utc)
        d = journal_dir()
        d.mkdir(parents=True, exist_ok=True)
        day = now.strftime("%Y-%m-%d")
        if self._rotated_for != day:
            self._rotate(now)
            self._rotated_for = day
            self._last_closed_hash.clear()  # her gün dosyası kendi başına okunabilsin
        p = d / f"{day}.jsonl.gz"
        line = json.dumps({"v": JOURNAL_VERSION, **record}, ensure_ascii=False, default=str)
        with gzip.open(p, "at", encoding="utf-8") as f:
            f.write(line + "\n")
        return p

    def _rotate(self, now: datetime):
        cutoff = (now - self.retention).strftime("%Y-%m-%d")
        for p in journal_dir().glob("*.jsonl.gz"):
            if p.name[:10] < cutoff:
                p.unlink(missing_ok=True)
