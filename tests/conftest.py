"""Test oturumu izolasyonu (A1).

Bu modül, test modülleri `src` paketini import etmeden önce yüklenir. Canlı
`data/sinyalci.db`, `config/app_settings.json` ve takvim önbelleği yerine geçici
dizindeki kopyaların kullanılmasını sağlar. Böylece testler canlı açık işlemleri
kapatamaz veya canlı ayarları değiştiremez.
"""
import os
import shutil
import tempfile
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_TMP = Path(tempfile.mkdtemp(prefix="sinyalci_test_"))

os.environ["SINYALCI_TEST_TMP"] = str(_TMP)
os.environ["SINYALCI_SQLITE_PATH"] = str(_TMP / "sinyalci_test.db")
os.environ["SINYALCI_DUCKDB_PATH"] = str(_TMP / "analytics_test.duckdb")

_settings_src = _ROOT / "config" / "app_settings.json"
_settings_tmp = _TMP / "app_settings.json"
if _settings_src.exists():
    shutil.copy(_settings_src, _settings_tmp)
os.environ["SINYALCI_SETTINGS_FILE"] = str(_settings_tmp)

_cal_src = _ROOT / "data" / "cache" / "economic_calendar.json"
_cal_tmp = _TMP / "cache" / "economic_calendar.json"
_cal_tmp.parent.mkdir(parents=True, exist_ok=True)
if _cal_src.exists():
    shutil.copy(_cal_src, _cal_tmp)
os.environ["SINYALCI_CALENDAR_CACHE"] = str(_cal_tmp)


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(_TMP, ignore_errors=True)
