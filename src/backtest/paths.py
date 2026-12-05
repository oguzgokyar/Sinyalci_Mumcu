"""Backtest ve canlı kayıt dosyalarının yolları. Testlerde conftest bunları tmp'ye yönlendirir."""
import os
from pathlib import Path


def market_dir() -> Path:
    return Path(os.environ.get("SINYALCI_MARKET_DIR", "data/market"))


def bt_duckdb_path() -> Path:
    return Path(os.environ.get("SINYALCI_BT_DUCKDB", "data/backtest.duckdb"))


def journal_dir() -> Path:
    return Path(os.environ.get("SINYALCI_JOURNAL_DIR", "data/journal"))


def news_archive_dir() -> Path:
    return Path(os.environ.get("SINYALCI_NEWS_ARCHIVE_DIR", "data/cache/news_archive"))


def experiments_dir() -> Path:
    return Path(os.environ.get("SINYALCI_BT_EXPERIMENTS_DIR", "bt/experiments"))


def jobs_dir() -> Path:
    return Path(os.environ.get("SINYALCI_BT_JOBS_DIR", "data/bt_jobs"))


def calendar_history_dir() -> Path:
    return Path(os.environ.get("SINYALCI_CALENDAR_HISTORY_DIR", "data/calendar_history"))
