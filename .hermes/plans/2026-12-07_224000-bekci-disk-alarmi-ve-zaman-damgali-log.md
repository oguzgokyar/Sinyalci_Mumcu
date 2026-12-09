# Bekçi (watchdog), Disk Alarmı ve Zaman Damgalı Loglama — Uygulama Planı

> **Durum:** YALNIZCA PLAN. Kod, KV, vault ve canlı süreç değiştirilmedi. Onay olmadan uygulanmaz.
> **Uygulayıcı için:** Görevleri sırayla, her görevde önce başarısız test, sonra kod, sonra test, sonra commit. Canlıya alma (Faz D) ayrı onay ister.

**Amaç:** 5-6 Aralık'ta olduğu gibi tarama döngüsü sessizce ölürse (a) 2 dakika içinde fark edilsin, (b) otomatik toparlansın, (c) diskin dolması önceden uyarılsın, (d) her log satırı UTC zaman damgası taşısın.

**Mimari:** Ayrı, küçük bir bekçi görevi (`watchdog`) ticker'dan bağımsız çalışır; ticker'ın kalp atışını, görev durumunu ve disk doluluğunu izler; durum DEĞİŞTİĞİNDE mevcut `audit_events` + WS hattına olay yazar. Loglama `print` yerine `logging` ile yapılır (logging, disk dolu olsa bile istisna fırlatmaz).

**Teknoloji:** Python 3.11, FastAPI/uvicorn, mevcut `AuditLogger`, `shutil.disk_usage`, `logging`. Yeni bağımlılık YOK.

---

## 1. Plan neyi doğuruyor — kanıtlı olay zaman çizelgesi

| Zaman (UTC) | Olay | Kanıt |
|---|---|---|
| 5 Ara 21:55:35 | Sunucu başladı (uvicorn PID 45039; `run_server.sh` PID 45037) | `server.log:11572-11573` |
| 5 Ara 22:09:54 | Karar günlüğünün SON kaydı | `data/journal/2026-12-05.jsonl.gz`: son kayıt 22:09:54 ve gzip üyesi KESİK (`EOFError`) |
| aynı an | `Karar günlüğü yazılamadı: [Errno 28] No space left on device`, ardından 3× `Error in background market ticker: disk I/O error`, `/news/status` 500 | `server.log:11791-11797` |
| aynı an | **4. hata işlenirken `except` bloğundaki `print()` kendisi `OSError: ENOSPC` fırlattı → `background_market_ticker` görevi ÖLDÜ** | `server.log:14311-14345` (kapanışta görev istisnası yeniden fırlatıldı; `main.py` `print(f"Error in background market ticker…")`) |
| 5 Ara 22:10 → 6 Ara 14:33 | Sunucu HTTP isteklerine `200 OK` vermeye devam etti, **tarama döngüsü ve 2 sn'lik ticker yoktu: 16 sa 23 dk** (SL/TP'nin WS tick yolu için aşağıdaki not) | `server.log:11797-14308` yalnız erişim satırları; journal boşluğu 16:23:26; `audit_events` bu aralıkta 0 satır |
| 6 Ara 14:33:12 | Elle yeniden başlatma (`exit code 143`) | `server.log:14350` |

**Zarar:** Bu aralıkta açık işlem YOKTU (`trades` tablosunda 4 Ara 22:00 – 7 Ara 00:00 arası açık/oluşan işlem = 0). Yani gerçek bir pozisyon korumasız kalmadı.

**SL/TP için doğrulanmış durum (kodda okundu):** pozisyon kapatma iki yolda yapılır: (a) 2 sn'lik ticker `manage_positions` (`main.py:218`) ve (b) WS tick `manage_symbol_on_tick` (`autopilot_engine.py:1333`). İkisi de `_try_close_trade_at_price` → `db.close_trade` (`db_manager.py:245`) üzerinden SQLite'a `UPDATE trades` yazar. Ticker öldüğünde (a) durur; (b) ayrı bir yoldur ve ticker'dan bağımsız çalışmaya devam edebilir. **Ama** disk doluyken her iki yolun kapanışı diske kaydetmesi GARANTİ DEĞİL: 5 Ara olayında bir `SELECT` bile `disk I/O error` verdi (`server.log:14316-14320`, `get_kv`). Yani 'WS yolu sağ kaldı' demek, 'SL/TP çalıştı' demek değildir. Bu olayda açık işlem olmadığı için pratikte denenmedi. **Sonuç:** disk alarmının asıl işi ticker'ı kurtarmak değil, diski KRİTİK olmadan ÖNCE haber vermek (UYARI eşiği %88 bu yüzden önemli).

**Kök neden zinciri:** disk doldu → SQLite/gzip yazımı patladı → `except` içindeki `print` stdout (`server.log`) dosyasına yazamadı → istisna `except`'ten kaçtı → `asyncio` görevi sessizce bitti → süreç yaşıyor, `/health` hâlâ `ok` → hiçbir uyarı.

**Hâlâ BİLİNMEYEN:** Diski neyin doldurduğu. `df`: 47 GB kullanılmış; okunabilir `du`: yalnız 13,9 GB (29 dizin izin hatası verdi, ör. `chrome_profile_*`). ~33 GB bu kullanıcıyla görülemiyor. Silinmiş-ama-açık dosyalar sadece 13,8 MB (neden değil). Şu an disk %83, 9,9 GB boş.

## 2. Doğrulanmış mevcut durum (koddan)

- `audit_events` tablosu, `AuditLogger.log(category, event_type, summary, severity=, source=, details=)`, WS yayını (`audit_logger.on_event`), `GET /api/v1/logs`, Loglar sekmesi **zaten var** (`src/storage/event_logger.py`, `src/storage/db_manager.py:154-171`, `src/api/main.py` lifespan `_emit_audit_ws`). → Yeni olay sistemi KURULMAZ; `SYSTEM` kategorisi kullanılır.
- Stdout/stderr, `run_server.sh` üzerinden `server.log` dosyasına gider (`/proc/<pid>/fd/1 → server.log`). Uvicorn satırları zaman damgasız.
- `print(` kullanımı (src/, backtest hariç): `main.py:185,247,256,265,287`; `autopilot_engine.py:355,986,999,1107`; `live_feed.py:119,417`; `event_logger.py:71`; `screener_engine.py:399`; `smt_engine.py:139`; `news_service.py:39`; `settings_manager.py:30` = 16 adet. `src/backtest/recorder.py` içinde 1 adet daha var (okunmadı → Görev 3'te kontrol). `backtest_context_service.py:728` bir CLI JSON çıktısı, DOKUNULMAZ.
- `tests/` içinde `capsys`/`capfd` kullanan test YOK (arandı) → `print`→`logger` dönüşümü testleri bozmaz.
- `/health` (`src/api/routes.py:49`): girişsiz isteğe yalnız `{"status":"ok"}`, girişli isteğe ayrıntı döner.
- `JournalWriter.write` (`src/backtest/recorder.py:112-125`) her kaydı `gzip.open(p,"at")` ile ekler; diskte yarım kalan üye dosyayı bozar. Okuyucu `decision_chain.load_from_journal` `EOFError`'u yutuyor; **`journal_check.check_file` yutmuyor** (satır 57, `try` yok).
- Telegram gönderimi `scripts/bt_journal_check.py:24-45` içinde var (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_HOME_CHANNEL`); uvicorn sürecinin bu ortam değişkenlerini görüp görmediği DOĞRULANMADI (Görev 12).
- Test taban çizgisi: master son commit mesajı `720 passed + 53 Node` (bu oturumda master'da yeniden koşulmadı). E21 dalında bu oturumda `749 passed` ölçüldü (= 720 + 29 yeni E21 testi).

## 3. Kararlar (onay gerekir — uygulamadan önce)

| # | Karar | Öneri | Neden |
|---|---|---|---|
| D1 | Bekçi ölen ticker görevini otomatik yeniden başlatsın mı? (en çok 3 kez / 10 dk) | **Evet** | 16 saatlik körlüğü bitirir; sınır, sonsuz döngüyü önler |
| D2 | Disk KRİTİK (≥ %94) iken YENİ işlem açılışı kilitlensin mi? (SL/TP yönetimi ve tarama DEVAM eder — değişmez kural #2) | **Evet, ayrı görev (Görev 9), atlanabilir** | Diske yazılamayan işlem kayıtsız kalır. Karar zincirine yeni red kodu eklendiği için ayrıca onay ister |
| D3 | Anlık Telegram bildirimi (yeni dış çağrı) | **Evet** — yalnız durum değişiminde, aynı tür en çok 30 dk'da 1 | Disk doluyken `audit_events` yazımı da başarısız olur; tek güvenilir kanal dış bildirimdir |
| D4 | Disk eşikleri | UYARI ≥ %88, KRİTİK ≥ %94 (`df` ile aynı hesap; bugün %83) | 59 GB diskte %94 ≈ 3,5 GB boş |
| D5 | `/health` HTTP kodu | Her zaman 200; gövdede `ok` / `degraded` | Traefik/Coolify'ın bu uca sağlık kontrolü bağlayıp bağlamadığı DOĞRULANMADI; 503 döndürmek yanlış yeniden başlatma tetikleyebilir |
| D6 | Canlı yeniden başlatma zamanı (Faz D) | Açık işlem yokken, haber penceresi dışında, Lab koşusu bittikten sonra | Başlatma ~3 sn kesinti; `server.log` içinde 3-7 Aralık arasında 10 kez görüldü (`exited with code 143`), zararsız |

### 1.1 Doğrulanan iki kanıt (bu oturumda koşuldu)

- `/dev/full` ile gerçek `ENOSPC`: **`print()` → `OSError errno=28` fırlattı; `logging` → istisna FIRLATMADI** (`handleError` yuttu). Betik: `/opt/data/cache/scratch/enospc_probe2.py`. Bu, planın çekirdeği: `print`→`logging`.
- Kesik gzip: `data/journal/2026-12-05.jsonl.gz` `EOFError` veriyor (3.863 kayıt okunur, sonrası kesik). `decision_chain.load_from_journal` bunu yutuyor, `journal_check.check_file` (`src/backtest/journal_check.py:57`) yutmuyor.

### 1.2 Önceki raporumdaki düzeltmeler (dürüstlük notu)

- "Disk olayı 19:40'taki yeniden başlatmadan önceki oturumda" demiştim: **YANLIŞ.** Olay 5 Ara 21:55 oturumunda (son kayıt 22:09:54). 19:40 yeniden başlatması 7 Ara'da, ilgisiz.
- "5 Ara 19:59–21:49 boşluğu aynı olay olabilir" demiştim: **YANLIŞ.** O ayrı bir boşluk (110 dk); hemen ardından logda yalnız `Temporary failure in name resolution` satırları var (`server.log:11568-11571`) → ağ/DNS kesintisi olasılığı, **kanıtlanmadı**. Asıl disk olayı gün-arası boşluk (5 Ara 22:09 → 6 Ara 14:33 = 16 sa 23 dk) ve tek tek dosyalara bakınca görünmüyordu.
- Disk olayının saati (22:09:54) journal'ın son kaydından ÇIKARIMDIR; `server.log` satırlarında zaman damgası olmadığı için doğrudan kanıt yok. Planın ana nedenlerinden biri tam olarak bu.

---

## 4. Faz A — Zemin: zaman damgalı loglama (davranış değiştirmez)

### Görev 1: İzole worktree ve taban çizgisi
**Dosyalar:** yok (yalnız git/ortam).
```bash
git -C /opt/data/Sinyalci_Mumcu worktree add -b ops/bekci-log-disk /opt/data/Sinyalci_Mumcu_ops b50033c
cd /opt/data/Sinyalci_Mumcu_ops && ln -s /opt/data/Sinyalci_Mumcu/.venv .venv && ln -s /opt/data/Sinyalci_Mumcu/data data
PYTHONPATH=. nice -n 10 .venv/bin/pytest tests -q -p no:cacheprovider
```
Beklenen: `720 passed` (master commit mesajı; ilk adımda YENİDEN ÖLÇ ve bu sayıyı rapora yaz). Canlı `master` çalışma ağacında 3 başkasının değişikliği var (`tests/ui_chart_stability.test.cjs`, `ui/settings/account_pages.js`, bir vault notu); worktree commit'ten kurulduğu için onlara dokunmaz.

### Görev 2: `src/common/log_setup.py` (UTC zaman damgalı tek biçim)
**Oluştur:** `src/common/log_setup.py` · **Test:** `tests/test_log_setup.py`
```python
"""Tek biçimli, UTC zaman damgalı loglama. print() yerine logging: disk dolunca istisna FIRLATMAZ."""
import logging
import sys
import time

FMT = "%(asctime)sZ %(levelname)s %(name)s: %(message)s"
DATEFMT = "%Y-%m-%dT%H:%M:%S"


class _UtcFormatter(logging.Formatter):
    converter = time.gmtime


def setup_logging(level=logging.INFO, stream=None) -> logging.Logger:
    root = logging.getLogger("sinyalci")
    if getattr(root, "_sinyalci_ready", False):
        return root
    h = logging.StreamHandler(stream or sys.stdout)
    h.setFormatter(_UtcFormatter(FMT, datefmt=DATEFMT))
    root.addHandler(h)
    root.setLevel(level)
    root.propagate = False
    root._sinyalci_ready = True
    return root


def apply_uvicorn_timestamps() -> int:
    """uvicorn'un kendi satırlarına (başlangıç, erişim, hata) UTC zaman damgası ekler; kaç handler değişti döner."""
    n = 0
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        for h in logging.getLogger(name).handlers:
            h.setFormatter(_UtcFormatter("%(asctime)sZ %(levelname)s %(message)s", datefmt=DATEFMT))
            n += 1
    return n
```
**Test (tam):**
```python
import io, logging, re
from src.common import log_setup as ls

def test_line_has_utc_timestamp_and_name():
    buf = io.StringIO()
    lg = logging.getLogger("sinyalci"); lg._sinyalci_ready = False; lg.handlers.clear()
    ls.setup_logging(stream=buf)
    logging.getLogger("sinyalci.test").warning("merhaba %s", "dünya")
    assert re.match(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ WARNING sinyalci\.test: merhaba dünya", buf.getvalue())

def test_logging_does_not_raise_when_stream_fails(capsys):
    class Full(io.StringIO):
        def write(self, s): raise OSError(28, "No space left on device")
    lg = logging.getLogger("sinyalci"); lg._sinyalci_ready = False; lg.handlers.clear()
    ls.setup_logging(stream=Full())
    logging.getLogger("sinyalci.x").error("x")        # istisna fırlatmamalı

def test_uvicorn_handlers_get_timestamp():
    lg = logging.getLogger("uvicorn.access"); h = logging.StreamHandler(io.StringIO()); lg.addHandler(h)
    try:
        assert ls.apply_uvicorn_timestamps() >= 1
        rec = logging.LogRecord("uvicorn.access", 20, "", 0, '%s - "%s %s HTTP/%s" %d', ("1.2.3.4:5", "GET", "/x", "1.1", 200), None)
        assert re.match(r"\d{4}-\d\d-\d\dT.*Z INFO 1\.2\.3\.4:5 - \"GET /x HTTP/1\.1\" 200", h.format(rec))
    finally:
        lg.removeHandler(h)
```
Adım sırası: testi yaz → `pytest tests/test_log_setup.py` **FAIL** (modül yok) → modülü yaz → **3 passed** → commit `feat(log): UTC timestamped logging setup (3 tests)`.

### Görev 3: 17 `print` → `logger` (+ kalıcı koruma testi)
**Değiştir (hepsi `src/`):** önce `grep -rn "print(" src --include=*.py` ile satırları YENİDEN doğrula (satır numaraları kayabilir).

| Dosya:satır (şimdi) | Yeni çağrı (logger adı = `sinyalci.<modül>`) |
|---|---|
| `api/main.py:185` | `log.exception("İlk piyasa verisi alınamadı")` |
| `api/main.py:247` | `log.error("Günlük defter güncelleme hatası: %s", e)` |
| `api/main.py:256` | `log.error("Biquote kaydedici hatası: %s", e)` |
| `api/main.py:265` | `log.error("BT iş yayını hatası: %s", e)` |
| `api/main.py:287` | `log.error("Arka plan piyasa döngüsü hatası: %s", e)` (traceback YOK: 3 sn'de bir tekrarlayabilir) |
| `execution/autopilot_engine.py:355` | `log.warning("UYARI: %s — yeni işlem açılışı kilitlendi", self.exp_cfg_error)` |
| `execution/autopilot_engine.py:986` | `log.error("Karar günlüğü yazılamadı: %s", e)` + `self.journal_ok = False` (başarılı yazımda `True`) |
| `execution/autopilot_engine.py:999` | `log.error("Zincir sayacı güncellenemedi: %s", e)` |
| `execution/autopilot_engine.py:1107` | `log.warning("Otopilot yeni işlem durduruldu: günlük devre kesici AKTİF")` |
| `storage/event_logger.py:71` | `log.error("Audit log yazılamadı: %s", exc)` |
| `ingestion/live_feed.py:119`, `:417` | `log.error(...)` (aynı metin) |
| `execution/screener_engine.py:399` | `log.error("Aday taranamadı: %s", r)` |
| `smc/smt_engine.py:139`, `ml/news_service.py:39`, `common/settings_manager.py:30` | `log.error(...)` (aynı metin) |
| `backtest/recorder.py` (1 adet, satır doğrulanmadı) | `log.error(...)` |
| `execution/backtest_context_service.py:728` | **DOKUNMA** (CLI JSON çıktısı) |

Her dosyanın başına: `import logging` + `log = logging.getLogger("sinyalci.<modül>")`. `src/api/main.py` en üstte `from src.common.log_setup import setup_logging; setup_logging()` çağırır (diğer modüller ondan önce import edilmişse bile `sinyalci` kök logger'ı sonradan yapılandırılır; loglar kaybolmaz).

**Kalıcı koruma testi** `tests/test_no_print_in_src.py`:
```python
import ast, pathlib
ALLOW = {"src/execution/backtest_context_service.py"}      # CLI JSON çıktısı
def test_no_print_calls_in_src():
    bad = []
    for p in pathlib.Path("src").rglob("*.py"):
        if p.as_posix() in ALLOW: continue
        for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "print":
                bad.append(f"{p}:{n.lineno}")
    assert not bad, "print() yasak (disk dolunca istisna fırlatır): " + ", ".join(bad)
```
Sıra: koruma testini yaz → **FAIL** (≈17 satır listeler) → dönüşümleri yap → **PASS** → tam paket (`pytest tests -q`) → commit. `tests/` içinde `capsys/capfd` yok (arandı), yani mevcut testler stdout'a bağımlı değil.

### Görev 4: uvicorn satırlarına zaman damgası
**Değiştir:** `src/api/main.py` `lifespan()` başı (`loop = asyncio.get_running_loop()` satırından hemen sonra): `from src.common.log_setup import apply_uvicorn_timestamps; apply_uvicorn_timestamps()`.
`run_server.sh`'e **DOKUNMA**: çalışan bir bash betiği satır satır okunur, yerinde düzenlemek çalışan döngüyü bozabilir; gerek de yok.
Doğrulama: Görev 2'deki `test_uvicorn_handlers_get_timestamp` birim testi + Faz D'de canlıda `server.log` son satırlarının `…Z` ile başladığını gözle. Not: uvicorn handler'larının lifespan'da hazır olduğu **canlıda doğrulanacak** (birim testi sahte handler kullanıyor).

## 5. Faz B — Bekçi (watchdog): ölü görevi 2 dk içinde yakala ve toparla

**Tasarım:** Ticker her turunda `heartbeat` damgası günceller. Ayrı bir `watchdog_loop` görevi her 10 sn'de bakar: (1) ticker `Task.done()` mu? (2) kalp atışı 60 sn'den eski mi? (3) `journal_ok` False mu? Durum DEĞİŞİNCE `audit_logger.log("SYSTEM", ...)` (WS'e de gider) + Telegram. `/health` ve `/operations/summary` yeni alanı gösterir. Bekçi kendi istisnasını yutar, asla ölmez (`while True` + `try/except Exception` + `log.exception`).

**Önemli kısıt:** `run_cycle` ~18 sn'de bir çalışır ve bir turu 40 sn'ye çıkabildi (bugünkü en yavaş 39,8 sn). Bu yüzden "bayat" eşiği **90 sn** (en yavaş turun 2 katından fazla), uyarı eşiği değil ölüm eşiği.

### Görev 5: `src/execution/watchdog.py` (saf mantık, I/O yok)
**Oluştur:** `src/execution/watchdog.py` · **Test:** `tests/test_watchdog.py`
```python
"""Bekçi: ticker görevinin ve diskin durumunu değerlendirir. Saf mantık; zamanı ve disk bilgisini dışarıdan alır."""
from dataclasses import dataclass
from typing import Optional

STALE_SEC = 90.0          # en yavaş gözlenen döngü 39,8 sn → 2x'ten fazla
DISK_WARN_PCT = 88.0
DISK_CRIT_PCT = 94.0
RESTART_MAX = 3           # 10 dk içinde
RESTART_WINDOW_SEC = 600.0


@dataclass(frozen=True)
class Health:
    state: str                  # "ok" | "degraded" | "critical"
    reasons: tuple              # ör. ("TICKER_DEAD", "DISK_CRIT")
    disk_pct: float
    heartbeat_age_s: Optional[float]


def disk_level(pct: float) -> str:
    return "crit" if pct >= DISK_CRIT_PCT else "warn" if pct >= DISK_WARN_PCT else "ok"


def evaluate(*, now: float, heartbeat: Optional[float], task_done: bool, journal_ok: bool, disk_pct: float) -> Health:
    reasons = []
    age = None if heartbeat is None else max(0.0, now - heartbeat)
    if task_done:
        reasons.append("TICKER_DEAD")
    elif age is not None and age > STALE_SEC:
        reasons.append("TICKER_STALE")
    if not journal_ok:
        reasons.append("JOURNAL_WRITE_FAILED")
    lvl = disk_level(disk_pct)
    if lvl != "ok":
        reasons.append("DISK_CRIT" if lvl == "crit" else "DISK_WARN")
    crit = {"TICKER_DEAD", "TICKER_STALE", "DISK_CRIT"} & set(reasons)
    state = "critical" if crit else ("degraded" if reasons else "ok")
    return Health(state, tuple(reasons), round(disk_pct, 1), None if age is None else round(age, 1))


def may_restart(history: list, now: float) -> bool:
    """Son 10 dk içindeki yeniden başlatma sayısı sınırın altında mı (sonsuz döngü koruması)."""
    return len([t for t in history if now - t < RESTART_WINDOW_SEC]) < RESTART_MAX
```
**Test (tam):**
```python
from src.execution import watchdog as w

def ev(**k):
    base = dict(now=1000.0, heartbeat=990.0, task_done=False, journal_ok=True, disk_pct=83.0)
    base.update(k); return w.evaluate(**base)

def test_ok_today():                      # bugünkü gerçek durum: disk %83, döngü 18 sn
    assert ev().state == "ok" and ev().reasons == ()

def test_dead_task_is_critical():          # 5 Ara olayı: görev öldü, kalp atışı durdu
    h = ev(task_done=True, heartbeat=500.0)
    assert h.state == "critical" and "TICKER_DEAD" in h.reasons

def test_stale_heartbeat_threshold():
    assert ev(heartbeat=1000.0 - 89).state == "ok"
    assert "TICKER_STALE" in ev(heartbeat=1000.0 - 91).reasons

def test_slowest_observed_cycle_is_not_stale():
    assert ev(heartbeat=1000.0 - 39.8).state == "ok"      # bugünkü en yavaş tur

def test_disk_levels():
    assert w.disk_level(83.0) == "ok" and w.disk_level(88.0) == "warn" and w.disk_level(94.0) == "crit"
    assert ev(disk_pct=90.0).state == "degraded" and ev(disk_pct=95.0).state == "critical"

def test_journal_failure_degrades():
    assert ev(journal_ok=False).reasons == ("JOURNAL_WRITE_FAILED",)

def test_restart_budget():
    assert w.may_restart([], 1000.0)
    assert not w.may_restart([900.0, 950.0, 990.0], 1000.0)
    assert w.may_restart([100.0, 200.0, 300.0], 1000.0)   # pencere dışı
```
Sıra: test → **FAIL** → modül → **7 passed** → commit.

### Görev 6: Ticker'a kalp atışı + `journal_ok` + bekçi döngüsü
**Değiştir:** `src/api/main.py`
1. Modül düzeyi: `_hb = {"t": None, "restarts": []}`.
2. `background_market_ticker` içinde `while True:` gövdesinin **en sonuna**, `except` dallarından bağımsız bir `finally`/tur sonu satırı: `_hb["t"] = time.time()`. (Her 2 sn'lik turda güncellenir; bekçi eşiği 90 sn.)
3. `except Exception as e:` bloğundaki `print` zaten Görev 3'te `log.error` olur; bloğun sonundaki `await asyncio.sleep(3)` KALIR.
4. Yeni `async def watchdog_loop(get_task, restart_ticker)` (aşağıda) ve `lifespan()` içinde `wd = asyncio.create_task(watchdog_loop(...))`; kapanışta `wd.cancel()` diğerleriyle birlikte.
```python
async def watchdog_loop(get_task, restart_ticker):
    import shutil, time
    from src.execution import watchdog as w
    last = None; last_notify = {}
    while True:
        try:
            await asyncio.sleep(10)
            du = shutil.disk_usage("/opt/data"); pct = 100.0 * du.used / du.total
            task = get_task()
            h = w.evaluate(now=time.time(), heartbeat=_hb["t"], task_done=bool(task and task.done()),
                           journal_ok=getattr(autopilot_engine, "journal_ok", True), disk_pct=pct)
            _hb["health"] = h
            if h.reasons != (last.reasons if last else ()):
                autopilot_engine.audit_logger.log("SYSTEM", "WATCHDOG", f"Sistem durumu: {h.state} {list(h.reasons)}",
                    severity="WARN" if h.state != "ok" else "INFO", source="watchdog",
                    details={"disk_pct": h.disk_pct, "heartbeat_age_s": h.heartbeat_age_s, "reasons": list(h.reasons)})
                await asyncio.to_thread(notify_telegram, h, last_notify, time.time())
            last = h
            if "TICKER_DEAD" in h.reasons and w.may_restart(_hb["restarts"], time.time()):
                _hb["restarts"].append(time.time()); log.error("Ticker görevi öldü; yeniden başlatılıyor"); restart_ticker()
        except asyncio.CancelledError:
            break
        except Exception:
            log.exception("Bekçi döngüsü hatası (devam ediyor)")
```
`get_task`/`restart_ticker`: `lifespan` içinde `holder = {"task": task}`; `restart_ticker = lambda: holder.__setitem__("task", asyncio.create_task(background_market_ticker()))`. **Dikkat (çift ticker koruması):** yeniden başlatma yalnız `task.done()` iken yapılır (kodda böyle); aynı anda iki ticker çalışması `run_cycle`'ın `_cycle_lock`'u sayesinde zararsız ama `update_daily_ledger` iki kez çalışır → test (Görev 7) bunu kapsar.

**Görev 6 testi** `tests/test_watchdog_loop.py` (asyncio): sahte `task.done()=True` ile `restart_ticker` 1 kez çağrılır; 3 çağrıdan sonra 4. yapılmaz (bütçe); `evaluate` istisna fırlatırsa döngü ölmez. `pytest-asyncio` kurulu mu → **uygulayıcı ilk adımda `.venv/bin/pip list | grep -i asyncio` ile doğrular**; yoksa `asyncio.run()` ile elle sar.

### Görev 7: `JournalWriter` atomik-güvenli yazım + okuyucu sertleştirme
**Değiştir:** `src/backtest/recorder.py:112-125` (`write`), `src/backtest/journal_check.py:57`.
- `write`: `OSError` (ENOSPC dahil) yakalanır, `log.error` yazılır ve **tekrar fırlatılır** (çağıran `_write_journal` zaten yakalayıp `journal_ok=False` yapar). Yazım öncesi `shutil.disk_usage` ile boş alan < 200 MB ise yazma ATLANIR ve aynı `journal_ok=False` yolu kullanılır (kesik gzip üyesi bırakmamak için). Satır tek `write` çağrısıyla yazılır (zaten öyle).
- `journal_check.check_file`: `for line in f:` döngüsünü `try/except (EOFError, json.JSONDecodeError)` ile sar; kesik dosyada `{"truncated": True, "records": n}` alanını sonuca ekle, `ok` değerini bozma. **Bu, bu oturumda 5 Ara dosyasının doğrudan okunamamasının nedeni.**
- Testler (`tests/backtest/test_recorders.py` içine, mevcut `JournalWriter` testlerinin yanına): (a) `gzip` üyesi yarıda kesilmiş dosyada `check_file` `truncated=True` döner ve istisna fırlatmaz; (b) `shutil.disk_usage` monkeypatch ile `free=100MB` iken `write` `OSError` fırlatır ve dosyaya ekleme yapılmaz.

### Görev 8: `/health` ve `/operations/summary` içine durum
**Değiştir:** `src/api/routes.py:49-66` (`get_health`): girişli yanıta `"watchdog": {"state","reasons","disk_pct","heartbeat_age_s"}` ekle; girişsiz yanıt `{"status":"ok"}` AYNEN kalır (`tests/test_auth_access.py:249` bunu sabitliyor). HTTP kodu her zaman 200 (D5). `/operations/summary` rotası (`routes.py:119`) zaten `COMMON_GET`/`operations` sayfasında; yeni uç yok → `test_every_api_get_route_is_classified` etkilenmez.
Test: `tests/test_api.py` içine, girişli istekte `watchdog.state in {"ok","degraded","critical"}`.

### Görev 9 (İSTEĞE BAĞLI — D2 onayı gerekir): Disk KRİTİK iken yeni işlem kilidi
**Değiştir:** `src/execution/decision_chain.py:44` `REASONS`'a `"DISK_FULL": ("shields", "Disk dolu: yeni işlem kapalı (SL/TP yönetimi sürer)")`; `src/execution/autopilot_engine.py:861` `entry_shield_block` başına `if getattr(self, "disk_critical", False): return "DISK_FULL", None` (yalnız **yeni işlem açılışı**; `manage_positions`, tarama ve radar etkilenmez → değişmez kural #2 korunur). `disk_critical` bayrağını bekçi (Görev 6) yazar.
**Çağıranlar doğrulandı:** `entry_shield_block` yalnız `routes.py:363` (elle yürüt) ve `autopilot_engine.py:1131` (otopilot) tarafından çağrılıyor → tek geçit, iki yol da kapsanır.
Testler: `tests/test_decision_chain.py::test_stage_order_and_reason_map` yeni kodu otomatik doğrular (`stage in STAGE_INDEX and lbl`); ek test: `disk_critical=True` iken `entry_shield_block` `("DISK_FULL", None)` döner, `False` iken eski davranış; `manage_positions` çağrısı bayraktan etkilenmez.
**`src/execution/strategy_changelog.json` başına yeni kayıt zorunlu** (proje kuralı; `tests/test_decision_chain.py:228` `REQUIRED_CHANGE_KEYS` = `date, kind, title, what, why` kontrol eder).

### Görev 10: Telegram bildirimi (D3 onayı gerekir)
**Oluştur:** `src/common/notify.py` · **Test:** `tests/test_notify.py`
- `notify_telegram(health, last_notify, now)`: yalnız `reasons` boş değilken VEYA `ok`'a dönüşte gönderir; aynı `reasons` kümesi için 30 dk'da en fazla 1 kez; hata (ağ, 4xx) `log.warning` ile yutulur, istisna fırlatmaz (bekçiyi öldürmesin); `timeout=10`.
- **Gizli bilgi kuralı:** `TELEGRAM_BOT_TOKEN`/`TELEGRAM_HOME_CHANNEL` değerleri ASLA log/yanıt/teste yazılmaz. Okuma yöntemi `scripts/bt_journal_check.py:24-45` ile aynı (`/opt/data/.env`; dosya izni 0600, doğrulandı). **Doğrulandı:** `.env` içinde 4 `TELEGRAM_*` anahtarı var (yalnız anahtar adları okundu). **Doğrulanmadı:** uvicorn sürecinin ortamında yalnız `TELEGRAM_HOME_CHANNEL_THREAD_ID` görünüyor, token yok → bu yüzden `.env` dosyasından okunur, ortam değişkeninden DEĞİL.
- Test: `urllib.request.urlopen` monkeypatch; (a) aynı durum 30 dk içinde 1 çağrı, (b) ağ hatasında istisna yok, (c) mesaj gövdesinde token geçmez, (d) token yoksa sessizce atlar. Gerçek ağ çağrısı testte YOK.

---

## 6. Faz C — Disk kök neden (YALNIZ OKUMA; silme yok)

### Görev 11: Diski neyin doldurduğunu bul
Mevcut kullanıcıyla görülemeyen ~33 GB var (`df` 47 GB, okunabilir `du` 13,9 GB). Salt okunur adımlar:
1. `du -x -d1 /opt/data 2>/dev/null | sort -h | tail -15` ve izin hatası veren 29 dizinin listesi (`du ... 2>&1 >/dev/null | grep Permission`).
2. `sudo` yoksa: bu kullanıcı için görünmeyen alanın başka kullanıcıya (root) ait olup olmadığını `stat -c %U` ile tek tek bak.
3. 5 Aralık 22:09 civarında büyüyen dosya: `find /opt/data -xdev -newermt '2026-12-05 21:30' ! -newermt '2026-12-05 22:15' -size +50M 2>/dev/null` (zaman damgaları hâlâ duruyorsa).
4. `/opt/data/cache/scratch` (330 MB, günlük budama var) ve `/opt/data/cache/spillover` (45 MB) tek başına neden olamaz; ölç, varsayma.
**Çıktı:** tek paragraf bulgu + temizlik ÖNERİSİ listesi. **Hiçbir dosya silinmez**; her silme ayrı onay. Bilinen büyük adaylar (boyut ölçüldü, neden olduğu KANITLANMADI): `sinematik-studio` 1,3 GB, `chrome_profile_tiktok` 661 MB, `yonetici-dashboard` 1,3 GB.

### Görev 12: Bildirim kanalı ön kontrolü
`scripts/bt_journal_check.py --telegram` mantığıyla TEK deneme mesajı göndermek **kullanıcı onayı ister** (dış etkili). Onaysız yalnız `Telegram ayarı var mı` kontrolü yapılır (anahtar adı denetimi, yukarıda yapıldı).

---

## 7. Faz D — Canlıya alma (AYRI ONAY; D6 koşulları)

**Ön koşullar (hepsi sağlanmadan başlama):** (1) Lab koşusu E21 bitmiş (`data/bt_jobs/e21_C.json` `status: done`; şu an A kolu %68,5, C bitimine ≈ 50 dk); (2) açık işlem 0 (`GET /api/v1/positions`); (3) 60 dk içinde `HIGH` haber yok; (4) Faz A-B tam paket yeşil.

**Kritik uyarı — çalışma ağacı çakışması:** Canlı `master` dizininde (`/opt/data/Sinyalci_Mumcu`) bu an **başkasına ait, commit edilmemiş dosya değişiklikleri (plan yazılırken 10, sonra 11'e çıktı: sayı değişiyor, başka bir oturum hâlâ çalışıyor)** var (`src/api/main.py` +2 satır `notes_router`, `src/security/permissions.py`, `tests/conftest.py`, `ui/…`, vault); ve master dizininde ben başlatmadığım bir `pytest tests/ -q` koşuyor (parent: Hermes ana süreci, PID 272; başka bir oturum). `src/api/main.py` benim planımın da değiştireceği dosya. **Bu yüzden:** değişiklikler `ops/bekci-log-disk` dalında yapılır; `master`'a birleştirmeden ÖNCE o değişikliklerin sahibi (başka oturum) commit etmeli veya kullanıcı hangisinin önce gireceğine karar vermeli. **Ben o dosyalara dokunmam, geri almam, birleştirmem.**

**Adımlar:** `git merge --no-ff ops/bekci-log-disk` (kullanıcı onayıyla) → `ps -o lstart` ile eski PID'i not et → `kill -TERM <uvicorn PID>` (run_server.sh 3 sn içinde yeniden başlatır; `server.log` içinde 3-7 Aralık arasında 10 kez görüldü) → doğrulama listesi:
1. `tail -5 server.log` her satır `…Z` ile başlıyor.
2. `GET /api/v1/health` (girişli) `watchdog.state == "ok"`.
3. Bir sonraki 18 sn döngüsü journal'a düştü (`data/journal/<gün>.jsonl.gz` son kayıt < 30 sn).
4. `audit_events`'te `WATCHDOG` olayı YOK (durum değişmedi = sessiz; beklenen).
5. **Bekçi sahte-hata testi (canlıda DEĞİL):** `tests/test_watchdog_loop.py` zaten kapsıyor; canlıda disk doldurma/görev öldürme denemesi YAPILMAZ.
6. Vault: `vault/04_Gelisme_ve_Hafiza/Bekci_ve_Disk_Alarmi_2026-12-07.md` oluştur, `vault/00_Index.md`'e `[[…]]` ekle, `Uygulama_Fazi_ve_Test_Raporu.md` `toplam_test` güncelle (`.hermes.md` zorunlu döngü).

**Geri alma:** `git revert -m 1 <merge>` + `kill -TERM`; veri/şema değişikliği yok, geri dönüş güvenli.

---

## 8. Toplam test beklentisi ve riskler

| Parça | Yeni test | Not |
|---|---|---|
| Görev 2 `log_setup` | 3 | |
| Görev 3 `no_print` koruması | 1 | Başta ≈17 satırla FAIL (kasıtlı RED) |
| Görev 5 `watchdog` | 7 | |
| Görev 6 `watchdog_loop` | ≈3 | `pytest-asyncio` varlığı doğrulanacak |
| Görev 7 journal | 2 | `tests/backtest/test_recorders.py` içine |
| Görev 8 `/health` | 1 | |
| Görev 9 (isteğe bağlı) | ≈3 | + changelog kaydı |
| Görev 10 notify | 4 | |
| **Toplam** | **≈24** | Beklenen: master taban çizgisi + 24 (taban çizgisi Görev 1'de ölçülür). Yukarıdaki sayılar **planlanan**tır, çalıştırılmadı. |

**Riskler:** (1) `print`→`logger` çok dosyaya dokunur; koruma testi regresyonu kalıcı yakalar. (2) Bekçi yeniden başlatması çift ticker üretebilir → yalnız `task.done()` iken + 3/10 dk bütçe. (3) Disk eşiği `df` ile aynı hesapladığı için bu hesap bu kullanıcının görmediği alanı da sayar (iyi), ama eşikleri bu diske göre (59 GB) seçtim. (4) Telegram kanalı dış bağımlılık; başarısızlığı bekçiyi etkilemez. (5) Bekçi yalnız ticker'ı izler; uvicorn sürecinin kendisi ölürse `run_server.sh` zaten yeniden başlatır (10 kez görüldü).

**Kapsam dışı (bilerek):** disk temizliği (Görev 11 yalnız bulgu), strateji kuralı değişikliği (E21 Lab, ayrı), `run_server.sh` düzenlemesi, `server.log` dönüşümlü arşiv (logrotate) → Görev 11 sonucuna göre ayrı küçük plan.

## 9. Onay bekleyen kararlar (özet)

D1 ticker otomatik yeniden başlatma · D2 disk kritikte yeni işlem kilidi (Görev 9) · D3 Telegram bildirimi · D4 eşikler %88/%94 · D5 `/health` her zaman 200 · D6 canlıya alma zamanı · **D7 (yeni): `master` çalışma ağacındaki başka oturumun commit edilmemiş değişiklikleri (sayı değişken) çözülmeden birleştirme yapılmasın.**

