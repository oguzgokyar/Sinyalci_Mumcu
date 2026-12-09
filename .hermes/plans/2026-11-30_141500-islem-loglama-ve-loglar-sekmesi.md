# Plan: İşlem Loglama Mimarisi, "Üretilen Sinyaller → Loglar" Sekmesi ve Ayar Temizliği

> **Rev 2 (30.11.2026):** İlk analiz planının (`2026-11-30_140000-islem-loglama-mimarisi-ve-ayar-temizligi.md`) üzerine kullanıcının *"logları ekranda da görelim. 'Üretilen Sinyaller' bölümüne loglar sekmesi ekle"* talebini karşılayan, eksiksiz uygulanabilir kod ve TDD testleri içeren tam plandır.

## Goal
Taramalar, sinyaller, açık/kapalı işlemler ve kalkan/sistem olaylarını kalıcı bir SQLite `audit_events` akışında toplayıp WebSocket + REST API üzerinden `"Üretilen Sinyaller"` bölümündeki yeni **Loglar** sekmesinde ve Kokpit olay kartında canlı izlenebilir hale getirmek, ayrıca `Şimdi Tara` ve `Uygulama & API Ayarları` kopukluklarını gidermek.

## Current Context / Assumptions
- **Çalışma dizini & servis:** `/opt/data/Sinyalci_Mumcu`, FastAPI `:8000` (`src.api.main:app`, `run_server.sh`). Test paketi şu an `533 passed`.
- **Doğrulama notu:** `plan code: 4 passed in scratch` (Task 1 & Task 2 `DatabaseManager` `audit_events` + `AuditLogger` + `ScanDiffTracker` kod blokları `/opt/data/cache/scratch` altında izole çalıştırılarak doğrulandı; diğer task kodları entegrasyon sonrası TDD ile koşulacaktır).
- **Mevcut UI (`ui/index.html:489-509`):** `"📢 Üretilen Sinyaller"` kartında yalnızca `Etkin Sinyaller` (`#op-sigtab-active`) ve `Kapanan / Geçmiş` (`#op-sigtab-closed`) sekmeleri var (`switchOpSignalsTab('active' | 'closed')`).
- **Mevcut Loglama Boşluğu:**
  - `JournalWriter` (`src/backtest/recorder.py:95`) yalnızca 18 sn `run_cycle()` ham verisini `data/journal/YYYY-MM-DD.jsonl.gz` içine yazar; sorgulanamaz ve 2 sn'lik `manage_positions` kapanışlarını, manuel kapatmaları, panic close'u, sinyal TTL düşüşlerini ve ayar/otopilot/kasa değişikliklerini kaydetmez.
  - `#event-logs` (`ui/index.html:1300`) yalnızca tarayıcı belleğinde son 20 satırı tutar; sayfa yenilenince silinir.
- **Şimdi Tara & Ayarlar Bulguları:**
  - `triggerOpScanNow()` (`ui/index.html:2598`) `status === 'busy'` veya devre kesici dönüşlerinde `undefined parite tarandı` loglayabiliyor.
  - `loadSettingsForForm()` / `saveAllSettings()` (`ui/index.html:1811-1867`) `set-twelvedata-key`, `set-finnhub-key` ve `set-tg-chat` alanlarını eksik bağlıyor; `SettingsManager.test_connection()` (`src/common/settings_manager.py:85-118`) `llm`/`telegram`/`broker` için gerçek kontrol yapmadan sabit `CONNECTED` dönüyor.

## Architecture / Proposed Approach
1. **Tek Kalıcı Olay Deposu (`audit_events`):** `DatabaseManager` içine indeksli `audit_events` tablosu (`SCAN`, `SIGNAL`, `TRADE`, `RISK`, `SYSTEM`) ve `AuditLogger` + `ScanDiffTracker` eklenir. Her sinyal/işlem/risk/sistem olayı anında yazılır; otomatik 18 sn taramaları gürültüyü önlemek için yalnız durum/skor değişimi, blokaj/sinyal veya saat başı özette, manuel `"Şimdi Tara"` ise her çağrıda kaydedilir.
2. **Thread-Safe Canlı Yayın & Sorgu API'si:** `AutopilotEngine` worker thread'den (`asyncio.to_thread(manage_positions)`) de çağrıldığı için `main.py` event loop'u üzerinden `ws_hub.broadcast("audit_event", row)` thread-safe tetiklenir. `GET /api/v1/logs`, `GET /api/v1/logs/timeline/{signal_uid}` ve `GET /api/v1/logs/export` uçları filtrelenebilir sorgu ve CSV/JSON indirme sağlar. BacktestRunner'da `audit_logger.enabled = False` tutulur.
3. **UI Entegrasyonu:** `"Üretilen Sinyaller"` başlık çubuğuna `Loglar` sekmesi (`#op-sigtab-logs`) ve kategori/sembol/arama filtre çubuğu (`#op-logs-toolbar`) eklenir; Kokpit'teki `#event-logs` açılışta `/api/v1/logs?limit=25` yükler ve `audit_event` WS yayınıyla güncellenir.

## Decisions

| Karar | Seçenekler | Önerilen Varsayılan |
|---|---|---|
| Tarama (`SCAN`) kayıt yoğunluğu | **(A)** Akıllı hibrit: manuel tarama (`MANUAL_SCAN`) + skor/kod değişimi (`SCAN_STATE_CHANGE`) + blokaj (`SHIELD_BLOCKED`) + saatlik özet (`SCAN_HOURLY_SUMMARY`)<br>(B) Her 18 sn döngüsünü koşulsuz DB'ye yazmak | **(A) Akıllı hibrit:** Günlük ~4.800 boş döngünün DB'yi şişirmesini önlerken tüm karar değişimlerini ve saatlik nabzı korur. |
| `"Üretilen Sinyaller"` içi Loglar konumu | **(A)** Mevcut sekme çubuğuna 3. buton (`op-sigtab-logs`) + üst filtre barı ekleyip `#op-signals-container` içinde göstermek<br>(B) Sayfanın altına ayrı büyük tablo koymak | **(A) 3. sekme:** Kullanıcının istediği yerde sinyallerle aynı kartta bağlam kaybetmeden takip sağlar. |
| `Uygulama & API Ayarları` ölü alanları | **(A)** Pasif rozetlerle dürüst işaretlemek + eksik JS alanlarını bağlamak + `test_connection` doğrulamalarını gerçek yapmak<br>(B) Kullanılmayan panelleri tamamen silmek | **(A) Dürüst işaretleme + gerçek testler:** Mevcut şemayı kırmadan yanıltıcı test/durumları düzeltir. |

---

## Step-by-Step Tasks

### Task 1: `DatabaseManager` içinde `audit_events` tablosu ve sorgu/temizlik metotları (TDD)
**Hedef dosyalar:** `tests/test_audit_logging.py` (yeni), `src/storage/db_manager.py`

1. **Önce başarısız testi yaz (`tests/test_audit_logging.py` — Bölüm 1):**
```python
import sqlite3
from datetime import datetime, timedelta, timezone
from src.storage.db_manager import DatabaseManager


def test_audit_events_table_and_indexes_created(tmp_path):
    db = DatabaseManager(sqlite_path=str(tmp_path / "t.db"), duckdb_path=str(tmp_path / "a.duckdb"))
    with sqlite3.connect(db.sqlite_path) as conn:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(audit_events)").fetchall()}
        idxs = {r[1] for r in conn.execute("PRAGMA index_list(audit_events)").fetchall()}
    assert {"id", "ts", "category", "event_type", "severity", "symbol", "signal_uid", "trade_id", "source", "summary", "details_json"} <= cols
    assert {"idx_audit_ts", "idx_audit_cat_ts", "idx_audit_symbol", "idx_audit_uid", "idx_audit_trade"} <= idxs


def test_insert_query_timeline_and_prune(tmp_path):
    from src.common.clock import SimClock

    t0 = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)
    clock = SimClock(t0)
    db = DatabaseManager(sqlite_path=str(tmp_path / "t.db"), duckdb_path=str(tmp_path / "a.duckdb"), clock=clock)

    eid1 = db.insert_audit_event(
        category="SIGNAL",
        event_type="SIGNAL_CREATED",
        summary="XAUUSD BUY sinyali üretildi (85/100)",
        symbol="xauusd",
        signal_uid="#SIG-XAU-2611-AA11",
        details={"score": 85},
    )
    clock.set(clock.now() + timedelta(minutes=5))
    eid2 = db.insert_audit_event(
        category="TRADE",
        event_type="TRADE_OPENED",
        summary="XAUUSD BUY açıldı",
        symbol="XAUUSD",
        signal_uid="#SIG-XAU-2611-AA11",
        trade_id=7,
        details={"lot": 0.4},
    )
    clock.set(clock.now() + timedelta(days=40))
    db.insert_audit_event(
        category="SCAN",
        event_type="MANUAL_SCAN",
        summary="Manuel tarama tamamlandı",
        symbol="EURUSD",
    )
    # 40 gün önceki eski SCAN satırı oluştur
    old_ts = (clock.now() - timedelta(days=35)).isoformat()
    with sqlite3.connect(db.sqlite_path) as conn:
        conn.execute(
            "INSERT INTO audit_events (ts, category, event_type, severity, summary) VALUES (?, 'SCAN', 'SCAN_HOURLY_SUMMARY', 'INFO', 'eski')",
            (old_ts,),
        )
        conn.commit()

    assert eid1 > 0 and eid2 > eid1

    res = db.query_audit_events(category="TRADE", symbol="XAUUSD", limit=10)
    assert res["total"] == 1
    assert res["items"][0]["trade_id"] == 7
    assert res["items"][0]["details"]["lot"] == 0.4

    tl = db.get_signal_timeline("#SIG-XAU-2611-AA11")
    assert [r["event_type"] for r in tl] == ["SIGNAL_CREATED", "TRADE_OPENED"]

    pruned = db.prune_audit_events(scan_days=30, default_days=180)
    assert pruned == 1
    assert db.query_audit_events(category="SCAN")["total"] == 1
```

2. **Testin başarısız olduğunu doğrula:**
   `PYTHONPATH=. .venv/bin/pytest tests/test_audit_logging.py -v` → `AttributeError: 'DatabaseManager' object has no attribute 'insert_audit_event'`.

3. **Uygula (`src/storage/db_manager.py`):**
   - `_init_sqlite()` içine `audit_events` tablosu ve 5 indeks ekle:
```sql
CREATE TABLE IF NOT EXISTS audit_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    category TEXT NOT NULL,
    event_type TEXT NOT NULL,
    severity TEXT NOT NULL DEFAULT 'INFO',
    symbol TEXT,
    signal_uid TEXT,
    trade_id INTEGER,
    source TEXT NOT NULL DEFAULT 'autopilot',
    summary TEXT NOT NULL,
    details_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit_events(ts DESC);
CREATE INDEX IF NOT EXISTS idx_audit_cat_ts ON audit_events(category, ts DESC);
CREATE INDEX IF NOT EXISTS idx_audit_symbol ON audit_events(symbol);
CREATE INDEX IF NOT EXISTS idx_audit_uid ON audit_events(signal_uid);
CREATE INDEX IF NOT EXISTS idx_audit_trade ON audit_events(trade_id);
```
   - `DatabaseManager` sınıfına şu 4 metodu ekle (`# ====== Audit / İşlem Loglama ======` bölümü):
```python
    def insert_audit_event(
        self,
        category: str,
        event_type: str,
        summary: str,
        *,
        severity: str = "INFO",
        symbol: Optional[str] = None,
        signal_uid: Optional[str] = None,
        trade_id: Optional[int] = None,
        source: str = "autopilot",
        details: Optional[Dict[str, Any]] = None,
        ts: Optional[str] = None,
    ) -> int:
        ts_val = ts or self.clock.now().isoformat()
        sym_val = symbol.strip().upper() if symbol else None
        payload = json.dumps(details, ensure_ascii=False, default=str) if details is not None else None
        with sqlite3.connect(self.sqlite_path) as conn:
            cur = conn.execute(
                """
                INSERT INTO audit_events (
                    ts, category, event_type, severity, symbol, signal_uid, trade_id, source, summary, details_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (ts_val, category.upper(), event_type.upper(), severity.upper(),
                 sym_val, signal_uid, trade_id, source, summary, payload),
            )
            conn.commit()
            return cur.lastrowid or 0

    @staticmethod
    def _decode_audit_row(row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        raw = d.pop("details_json", None)
        try:
            d["details"] = json.loads(raw) if raw else {}
        except Exception:
            d["details"] = {}
        return d

    def query_audit_events(
        self,
        *,
        category: Optional[str] = None,
        symbol: Optional[str] = None,
        event_type: Optional[str] = None,
        severity: Optional[str] = None,
        signal_uid: Optional[str] = None,
        trade_id: Optional[int] = None,
        q: Optional[str] = None,
        since: Optional[str] = None,
        until: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Dict[str, Any]:
        where = ["1=1"]
        args: List[Any] = []
        if category and category.upper() != "ALL":
            where.append("category = ?")
            args.append(category.upper())
        if symbol and symbol.upper() != "ALL":
            where.append("symbol = ?")
            args.append(symbol.strip().upper())
        if event_type:
            where.append("event_type = ?")
            args.append(event_type.strip().upper())
        if severity:
            where.append("severity = ?")
            args.append(severity.strip().upper())
        if signal_uid:
            where.append("signal_uid = ?")
            args.append(signal_uid.strip())
        if trade_id is not None:
            where.append("trade_id = ?")
            args.append(int(trade_id))
        if since:
            where.append("ts >= ?")
            args.append(since)
        if until:
            where.append("ts <= ?")
            args.append(until)
        if q:
            like = f"%{q.strip()}%"
            where.append("(summary LIKE ? OR COALESCE(symbol,'') LIKE ? OR COALESCE(signal_uid,'') LIKE ? OR event_type LIKE ?)")
            args.extend([like, like, like, like])

        where_sql = " AND ".join(where)
        lim = max(1, min(int(limit), 500))
        off = max(0, int(offset))
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.row_factory = sqlite3.Row
            total = int(conn.execute(f"SELECT COUNT(*) FROM audit_events WHERE {where_sql}", args).fetchone()[0])
            rows = conn.execute(
                f"SELECT * FROM audit_events WHERE {where_sql} ORDER BY id DESC LIMIT ? OFFSET ?",
                (*args, lim, off),
            ).fetchall()
        return {"total": total, "items": [self._decode_audit_row(r) for r in rows]}

    def get_signal_timeline(self, signal_uid: str) -> List[Dict[str, Any]]:
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM audit_events WHERE signal_uid = ? ORDER BY id ASC",
                (signal_uid.strip(),),
            ).fetchall()
        return [self._decode_audit_row(r) for r in rows]

    def prune_audit_events(self, scan_days: int = 30, default_days: int = 180) -> int:
        now = self.clock.now()
        scan_cut = (now - timedelta(days=scan_days)).isoformat()
        def_cut = (now - timedelta(days=default_days)).isoformat()
        with sqlite3.connect(self.sqlite_path) as conn:
            cur1 = conn.execute("DELETE FROM audit_events WHERE category = 'SCAN' AND ts < ?", (scan_cut,))
            cur2 = conn.execute("DELETE FROM audit_events WHERE category != 'SCAN' AND ts < ?", (def_cut,))
            conn.commit()
            return int((cur1.rowcount or 0) + (cur2.rowcount or 0))
```

4. **Doğrula:**
   `PYTHONPATH=. .venv/bin/pytest tests/test_audit_logging.py -v` → `2 passed`.

---

### Task 2: `AuditLogger` ve `ScanDiffTracker` (`src/storage/event_logger.py`) (TDD)
**Hedef dosyalar:** `src/storage/event_logger.py` (yeni), `tests/test_audit_logging.py`

1. **Testleri ekle (`tests/test_audit_logging.py` — Bölüm 2):**
```python
def test_audit_logger_emits_callback_and_respects_disabled(tmp_path):
    from src.common.clock import SimClock
    from src.storage.event_logger import AuditLogger

    t0 = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)
    db = DatabaseManager(sqlite_path=str(tmp_path / "t.db"), duckdb_path=str(tmp_path / "a.duckdb"), clock=SimClock(t0))
    seen = []
    al = AuditLogger(db=db, on_event=seen.append)
    eid = al.log("SIGNAL", "SIGNAL_CREATED", "test sinyal", symbol="EURUSD", signal_uid="#SIG-1")
    assert eid is not None
    assert len(seen) == 1
    assert seen[0]["event_type"] == "SIGNAL_CREATED"

    al.enabled = False
    assert al.log("SIGNAL", "SIGNAL_CREATED", "yoksayılmalı") is None
    assert db.query_audit_events()["total"] == 1


def test_scan_diff_tracker_logs_only_changes_hourly_and_manual(tmp_path):
    from types import SimpleNamespace
    from src.common.clock import SimClock
    from src.storage.event_logger import AuditLogger, ScanDiffTracker

    t0 = datetime(2026, 11, 30, 12, 5, tzinfo=timezone.utc)
    clock = SimClock(t0)
    db = DatabaseManager(sqlite_path=str(tmp_path / "t.db"), duckdb_path=str(tmp_path / "a.duckdb"), clock=clock)
    al = AuditLogger(db=db, clock=clock)
    tracker = ScanDiffTracker()

    cand = SimpleNamespace(ticker="XAUUSD", setup="NONE", score=20, reason="NO_ZONE")
    res1 = {"status": "success", "candidates_scanned": 1, "signals_created": 0, "trades_opened": 0,
            "trades_blocked": 0, "blocked": [], "trace": [{"symbol": "XAUUSD", "code": "NO_DIRECTION", "score": 20, "setup": "NONE"}]}

    # 1. İlk otomatik tarama: başlangıç/durum değişikliği + saatlik özet yazar
    tracker.record_cycle(al, [cand], res1, clock.now(), manual=False)
    assert db.query_audit_events(category="SCAN")["total"] == 2

    # 2. Aynı saatte değişmeyen 2. otomatik tarama: yeni SCAN satırı yazmaz
    clock.set(clock.now() + timedelta(seconds=18))
    tracker.record_cycle(al, [cand], res1, clock.now(), manual=False)
    assert db.query_audit_events(category="SCAN")["total"] == 2

    # 3. Skor değiştiğinde SCAN_STATE_CHANGE yazar
    clock.set(clock.now() + timedelta(seconds=18))
    cand2 = SimpleNamespace(ticker="XAUUSD", setup="NONE", score=40, reason="WAIT_ZONE")
    res2 = {**res1, "trace": [{"symbol": "XAUUSD", "code": "LOW_SCORE", "score": 40, "setup": "NONE"}]}
    tracker.record_cycle(al, [cand2], res2, clock.now(), manual=False)
    assert db.query_audit_events(event_type="SCAN_STATE_CHANGE")["total"] == 2

    # 4. Manuel tarama her zaman MANUAL_SCAN yazar
    tracker.record_cycle(al, [cand2], res2, clock.now(), manual=True)
    assert db.query_audit_events(event_type="MANUAL_SCAN")["total"] == 1
```

2. **Modülü oluştur (`src/storage/event_logger.py`):**
```python
"""Merkezi işlem, sinyal ve tarama olay günlükçüsü."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from src.storage.db_manager import DatabaseManager


class AuditLogger:
    """SQLite `audit_events` tablosuna yazar ve canlı yayın geri çağrısını (varsa) tetikler."""

    def __init__(
        self,
        db: DatabaseManager,
        clock: Optional[Any] = None,
        on_event: Optional[Callable[[Dict[str, Any]], None]] = None,
        enabled: bool = True,
    ):
        self.db = db
        self.clock = clock or db.clock
        self.on_event = on_event
        self.enabled = enabled

    def log(
        self,
        category: str,
        event_type: str,
        summary: str,
        *,
        severity: str = "INFO",
        symbol: Optional[str] = None,
        signal_uid: Optional[str] = None,
        trade_id: Optional[int] = None,
        source: str = "autopilot",
        details: Optional[Dict[str, Any]] = None,
    ) -> Optional[int]:
        if not self.enabled:
            return None
        try:
            ts_str = self.clock.now().isoformat()
            eid = self.db.insert_audit_event(
                category,
                event_type,
                summary,
                severity=severity,
                symbol=symbol,
                signal_uid=signal_uid,
                trade_id=trade_id,
                source=source,
                details=details,
                ts=ts_str,
            )
            if self.on_event and eid:
                event_row = {
                    "id": eid,
                    "ts": ts_str,
                    "category": category.upper(),
                    "event_type": event_type.upper(),
                    "severity": severity.upper(),
                    "symbol": symbol.strip().upper() if symbol else None,
                    "signal_uid": signal_uid,
                    "trade_id": trade_id,
                    "source": source,
                    "summary": summary,
                    "details": details or {},
                }
                self.on_event(event_row)
            return eid
        except Exception as exc:
            print(f"Audit log yazılamadı: {exc}")
            return None


class ScanDiffTracker:
    """18 sn tarama döngüsünde DB şişmesini önleyen akıllı fark & saatlik özet izleyici."""

    def __init__(self):
        self._last_state: Dict[str, Tuple[str, str, int]] = {}
        self._last_hour_key: Optional[str] = None

    def record_cycle(
        self,
        logger: AuditLogger,
        candidates: Iterable[Any],
        result: Dict[str, Any],
        now_dt: datetime,
        *,
        manual: bool = False,
    ) -> None:
        if not logger.enabled:
            return
        cand_list = list(candidates or [])
        trace = result.get("trace") or []
        by_sym = {t.get("symbol"): t for t in trace if t.get("symbol")}
        snapshots = [
            {
                "symbol": c.ticker,
                "setup": c.setup,
                "score": int(c.score),
                "code": (by_sym.get(c.ticker) or {}).get("code"),
                "reason": c.reason,
            }
            for c in cand_list
        ]

        if manual:
            n_cand = result.get("candidates_scanned", len(cand_list))
            n_sig = result.get("signals_created", 0)
            n_tr = result.get("trades_opened", 0)
            status = result.get("status", "success")
            logger.log(
                "SCAN",
                "MANUAL_SCAN",
                f"Şimdi Tara ({status}): {n_cand} parite tarandı, {n_sig} sinyal, {n_tr} işlem",
                source="manual",
                details={"status": status, "candidates": snapshots, "blocked": result.get("blocked", [])},
            )

        for snap in snapshots:
            sym = snap["symbol"]
            cur = (str(snap.get("code") or ""), str(snap.get("setup") or "NONE"), int(snap.get("score") or 0))
            prev = self._last_state.get(sym)
            if prev != cur:
                self._last_state[sym] = cur
                logger.log(
                    "SCAN",
                    "SCAN_STATE_CHANGE",
                    f"{sym} tarama durumu: {cur[1]} · {cur[2]}/100 ({cur[0] or 'OK'})",
                    symbol=sym,
                    source="manual" if manual else "autopilot",
                    details={"prev": prev, "current": snap},
                )

        for blk in result.get("blocked") or []:
            sym = blk.get("symbol")
            reason = blk.get("reason", "")
            detail = blk.get("detail")
            logger.log(
                "RISK",
                "SHIELD_BLOCKED",
                f"{sym} giriş engellendi: {reason}" + (f" ({detail})" if detail else ""),
                severity="WARN",
                symbol=sym,
                signal_uid=blk.get("signal_uid"),
                source="manual" if manual else "autopilot",
                details=blk,
            )

        hour_key = now_dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H")
        if self._last_hour_key != hour_key:
            self._last_hour_key = hour_key
            logger.log(
                "SCAN",
                "SCAN_HOURLY_SUMMARY",
                f"Saatlik tarama özeti ({len(snapshots)} parite): "
                + ", ".join(f"{s['symbol']}={s['score']}" for s in snapshots),
                source="autopilot",
                details={"hour_utc": hour_key, "candidates": snapshots},
            )
```

3. **Doğrula:**
   `PYTHONPATH=. .venv/bin/pytest tests/test_audit_logging.py -v` → `4 passed`.

---

### Task 3: `AutopilotEngine` ve `BacktestRunner` Entegrasyonu (TDD)
**Hedef dosyalar:** `src/execution/autopilot_engine.py`, `src/backtest/runner.py`, `tests/test_audit_logging.py`

1. **Test ekle (`tests/test_audit_logging.py` — Bölüm 3):**
```python
import asyncio
from tests.helpers_ap import cand


def test_autopilot_logs_signal_trade_open_and_sl_close(ap, monkeypatch):
    import src.execution.autopilot_engine as ape

    engine, db, screener, prices = ap
    t0 = datetime(2026, 11, 30, 12, 5, tzinfo=timezone.utc)
    monkeypatch.setattr(ape, "_utcnow", lambda: t0)
    screener.items = [cand("GBPUSD", setup="BUY", score=85, price=1.3100, bar_time=t0.isoformat())]
    prices["GBPUSD"] = 1.3100

    res = asyncio.run(engine.run_cycle(manual=True))
    assert res["trades_opened"] == 1

    sig_events = db.query_audit_events(category="SIGNAL")["items"]
    tr_open_events = db.query_audit_events(event_type="TRADE_OPENED")["items"]
    assert any(e["event_type"] == "SIGNAL_CREATED" for e in sig_events)
    assert len(tr_open_events) == 1
    assert tr_open_events[0]["symbol"] == "GBPUSD"

    # SL tetikle (2 sn yönetim döngüsü)
    prices["GBPUSD"] = 1.3000
    closed = engine.manage_positions()
    assert len(closed) == 1
    tr_close_events = db.query_audit_events(event_type="TRADE_CLOSED")["items"]
    assert len(tr_close_events) == 1
    assert tr_close_events[0]["details"]["reason"] == "SL_HIT"


def test_backtest_runner_disables_audit_logger(tmp_path):
    from src.backtest.runner import BacktestRunner, RunConfig

    cfg = RunConfig(
        symbols=["EURUSD"],
        start=datetime(2026, 11, 27, 10, 0, tzinfo=timezone.utc),
        end=datetime(2026, 11, 27, 11, 0, tzinfo=timezone.utc),
    )
    runner = BacktestRunner(market=None, cfg=cfg, workdir=tmp_path)
    runner._build_engine()
    assert runner.engine.audit_logger.enabled is False
```

2. **`src/execution/autopilot_engine.py` değişiklikleri:**
   - Import ekle: `from src.storage.event_logger import AuditLogger, ScanDiffTracker`
   - `AutopilotEngine.__init__` sonuna (`self.pipeline_stats` yanına):
```python
        self.audit_logger = AuditLogger(db=self.db, clock=self.clock)
        self._scan_tracker = ScanDiffTracker()
        self._last_locked_state: Optional[bool] = None
```
   - `reset_wallet`, `close_all`, `toggle_autopilot`, `close_single_position`, `open_paper_trade`:
     - `open_paper_trade(..., source: str = "autopilot")` parametresi ekle ve `record_trade` sonrası:
```python
        self.audit_logger.log(
            "TRADE", "TRADE_OPENED",
            f"{symbol} {direction} {lot} lot açıldı @ {price}",
            symbol=symbol, signal_uid=signal_uid, trade_id=trade_id, source=source,
            details={"direction": direction, "entry": price, "sl": sl, "tp": tp, "lot": lot},
        )
```
     - `close_single_position`: `close_trade` `True` dönerse `TRADE_CLOSED` (`source="manual"`) logla (`pnl`, `exit_price`, `reason="MANUAL_CLOSE"`).
     - `close_all(reason)`: kapanan her işlem için `TRADE_CLOSED` + özet `SYSTEM` (`PANIC_CLOSE` veya `WALLET_RESET`) logla.
     - `toggle_autopilot(enabled)`: `AUTOPILOT_TOGGLED` (`category="SYSTEM"`, `source="api"`) logla.
     - `_manage_open_trades`: `close_trade` başarılı olunca `TRADE_CLOSED` (`source="position_mgr"`, `details={"reason": reason, "exit_price": exit_price, "pnl": round(pnl, 2)}`) logla.
     - `_sweep_active_signals`: `expire_signal` sonrası `SIGNAL_EXPIRED` (`symbol=sym`, `signal_uid=sig.get("signal_uid")`, `details={"reason": verdict.reason}`) logla.
   - `run_cycle(self, manual: bool = False)`:
     - `_cycle_lock.locked()` iken `manual=True` ise `MANUAL_SCAN` (`severity="WARN"`, `status="busy"`) loglayıp dön.
     - `_run_cycle_impl` içinde `record_signal` çağrısından önce o sembol/yönde süresi dolmamış ACTIVE sinyal var mı kontrol et (veya `sig_row["created_at"]` ile karşılaştır); gerçekten yeni sinyal açıldıysa `SIGNAL_CREATED` logla.
     - `locked` değişiminde `CIRCUIT_LOCKED` (`severity="WARN"`) veya `CIRCUIT_CLEARED` logla.
     - `_run_cycle_impl` çıktısı sonrasında `self._scan_tracker.record_cycle(self.audit_logger, self._cycle_ctx.get("candidates", []), result, self.clock.now(), manual=manual)` çağır.
3. **`src/backtest/runner.py` değişikliği (satır 168 arkası):**
```python
        eng.journal = _NullJournal()
        eng.audit_logger.enabled = False
```

4. **Doğrula:**
   `PYTHONPATH=. .venv/bin/pytest tests/test_audit_logging.py tests/backtest/test_runner.py -q` → tümü yeşil.

---

### Task 4: API Endpoint'leri, WS Yayını ve Günlük Temizlik (`src/api/routes.py`, `src/api/main.py`) (TDD)
**Hedef dosyalar:** `src/api/routes.py`, `src/api/main.py`, `tests/test_audit_api.py` (yeni)

1. **Test yaz (`tests/test_audit_api.py`):**
```python
import pytest
from fastapi.testclient import TestClient
import src.api.routes as routes
import src.ingestion.live_feed as live_feed
from src.api.main import create_app
from src.execution.autopilot_engine import AutopilotEngine
from src.storage.db_manager import DatabaseManager
from tests.helpers_ap import FakeScreener, cand


@pytest.fixture
def audit_api(tmp_path, monkeypatch):
    prices = {"GBPUSD": 1.3100}
    monkeypatch.setattr(live_feed, "fetch_biquote_quote", lambda s: prices.get(s.upper()))
    db = DatabaseManager(sqlite_path=str(tmp_path / "s.db"), duckdb_path=str(tmp_path / "a.duckdb"))
    screener = FakeScreener([cand("GBPUSD", setup="BUY", score=85, price=1.3100)])
    engine = AutopilotEngine(db=db, screener=screener)
    engine.live_engine = None
    monkeypatch.setattr(engine.news_service, "blocks_new_trade", lambda s, now=None: None)
    monkeypatch.setattr(routes, "db", db)
    monkeypatch.setattr(routes, "autopilot_engine", engine)
    monkeypatch.setattr(routes, "screener_engine", screener)
    return TestClient(create_app()), db, engine, prices


def test_scan_now_and_logs_api_endpoints(audit_api):
    client, db, engine, prices = audit_api
    r = client.post("/api/v1/autopilot/scan-now").json()
    assert r["status"] == "success"

    logs = client.get("/api/v1/logs?category=SCAN&limit=20").json()
    assert logs["total"] >= 1
    assert any(x["event_type"] == "MANUAL_SCAN" for x in logs["items"])

    csv_resp = client.get("/api/v1/logs/export?format=csv")
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    assert "MANUAL_SCAN" in csv_resp.text


def test_signal_timeline_endpoint(audit_api):
    client, db, engine, prices = audit_api
    sid = db.record_signal("GBPUSD", "BUY", 1.3100, 1.3080, 1.3140, 1.3180, 85, "test", signal_uid="#SIG-GBP-TL1")
    db.insert_audit_event("SIGNAL", "SIGNAL_CREATED", "Oluştu", symbol="GBPUSD", signal_uid="#SIG-GBP-TL1")
    r = client.post(f"/api/v1/signals/{sid}/execute").json()
    assert r["status"] == "ok"

    tl = client.get("/api/v1/logs/timeline/%23SIG-GBP-TL1").json()
    types = [x["event_type"] for x in tl["items"]]
    assert "SIGNAL_CREATED" in types
    assert "SIGNAL_EXECUTED" in types
    assert "TRADE_OPENED" in types
```

2. **`src/api/routes.py` eklemeleri:**
   - `POST /autopilot/scan-now` → `await autopilot_engine.run_cycle(manual=True)`
   - `POST /signals/{signal_id}/execute` → `open_paper_trade(..., source="manual")` ve:
```python
    autopilot_engine.audit_logger.log(
        "SIGNAL", "SIGNAL_EXECUTED",
        f"{target['symbol']} sinyali elle işleme dönüştürüldü (Trade #{trade_id})",
        symbol=target["symbol"], signal_uid=sig_uid, trade_id=trade_id, source="manual",
        details={"entry_price": live},
    )
```
     (reddedilen `SIGNAL_INVALID` durumda da `SIGNAL_REJECTED` logla).
   - `POST /signals/{signal_id}/dismiss` → `SIGNAL_CANCELLED` logla.
   - `PUT /settings`, `POST /strategy/watchlist*`, `PUT /operations/circuit-breaker`, `PUT /operations/market-calendar`, `PUT /signals/lifecycle/config` → `SYSTEM` logları.
   - Yeni endpointler (`GET /logs`, `GET /logs/timeline/{signal_uid}`, `GET /logs/export`):
```python
@router.get("/logs")
def get_audit_logs(
    category: Optional[str] = Query(None),
    symbol: Optional[str] = Query(None),
    event_type: Optional[str] = Query(None),
    severity: Optional[str] = Query(None),
    signal_uid: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    since: Optional[str] = Query(None),
    until: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    return autopilot_engine.db.query_audit_events(
        category=category, symbol=symbol, event_type=event_type, severity=severity,
        signal_uid=signal_uid, q=q, since=since, until=until, limit=limit, offset=offset,
    )


@router.get("/logs/timeline/{signal_uid}")
def get_audit_signal_timeline(signal_uid: str):
    return {"signal_uid": signal_uid, "items": autopilot_engine.db.get_signal_timeline(signal_uid)}


@router.get("/logs/export")
def export_audit_logs(
    format: str = Query("csv"),
    category: Optional[str] = Query(None),
    symbol: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    limit: int = Query(500, ge=1, le=500),
):
    import csv, io, json as _json
    from fastapi.responses import Response
    data = autopilot_engine.db.query_audit_events(category=category, symbol=symbol, q=q, limit=limit)
    items = data["items"]
    if format.lower() == "json":
        return Response(content=_json.dumps(items, ensure_ascii=False, indent=2), media_type="application/json")
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "ts", "category", "event_type", "severity", "symbol", "signal_uid", "trade_id", "source", "summary"])
    for r in items:
        writer.writerow([r["id"], r["ts"], r["category"], r["event_type"], r["severity"],
                         r.get("symbol") or "", r.get("signal_uid") or "", r.get("trade_id") or "",
                         r.get("source") or "", r["summary"]])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="sinyalci_logs.csv"'},
    )
```

3. **`src/api/main.py` güncellemeleri:**
   - `lifespan` içinde çalışan event loop'u yakalayıp thread-safe broadcaster bağla:
```python
    loop = asyncio.get_running_loop()
    def _emit_audit_ws(row: dict):
        try:
            loop.call_soon_threadsafe(lambda: asyncio.create_task(ws_hub.broadcast("audit_event", row)))
        except RuntimeError:
            pass
    autopilot_engine.audit_logger.on_event = _emit_audit_ws
```
   - `background_market_ticker` günlük ledger bloğunda (`tick_count % 30 == 1`): `await asyncio.to_thread(autopilot_engine.db.prune_audit_events)` çağır.

4. **Doğrula:**
   `PYTHONPATH=. .venv/bin/pytest tests/test_audit_api.py tests/test_signal_api.py -q` → tümü yeşil.

---

### Task 5: UI — `"Üretilen Sinyaller"` Bölümüne `Loglar` Sekmesi + Kokpit Kalıcı Loglar + `Şimdi Tara` Düzeltmesi (`ui/index.html`) (TDD)
**Hedef dosyalar:** `ui/index.html`, `tests/test_ui_audit_panel.py` (yeni)

1. **Test yaz (`tests/test_ui_audit_panel.py`):**
```python
from pathlib import Path
import re

UI_INDEX_PATH = Path("ui/index.html")


def test_operations_signals_card_has_logs_tab_and_toolbar():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")
    op_match = re.search(r'<div\s+id="tab-operations"[^>]*>(.*?)<div\s+id="tab-strategy"', content, re.DOTALL)
    assert op_match is not None
    op = op_match.group(1)

    for elem_id in (
        "op-sigtab-active",
        "op-sigtab-closed",
        "op-sigtab-logs",
        "op-sig-logs-count",
        "op-logs-toolbar",
        "op-logs-cat",
        "op-logs-sym",
        "op-logs-search",
        "op-signals-container",
    ):
        assert f'id="{elem_id}"' in op, f"#{elem_id} #tab-operations içinde olmalıdır"

    assert "function loadOperationLogs" in content
    assert "function showSignalTimeline" in content
    assert "audit_event" in content
    assert "d.status === 'busy'" in content


def test_settings_form_binds_all_inputs_and_shows_status_badges():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")
    for elem_id in ("set-twelvedata-key", "set-finnhub-key", "set-tg-chat", "set-tg-token"):
        assert f"getElementById('{elem_id}')" in content
```

2. **`ui/index.html` HTML değişiklikleri (`📢 Üretilen Sinyaller` bloğu, anchor: `id="op-sigtab-closed"`):**
   - Sekme butonlarına 3. butonu ekle:
```html
              <button id="op-sigtab-logs" onclick="switchOpSignalsTab('logs')" class="px-2 py-0.5 rounded text-gray-400 hover:text-white">Loglar (<span id="op-sig-logs-count">0</span>)</button>
```
   - `#op-signals-container` hemen üstüne filtre çubuğunu (`hidden` başlar, `logs` sekmesinde açılır) ekle:
```html
        <div id="op-logs-toolbar" class="hidden flex flex-wrap items-center gap-1.5 pb-2 mb-2 border-b border-gray-800/80 text-[11px]">
          <select id="op-logs-cat" onchange="loadOperationLogs()" class="bg-dark-950 border border-gray-800 rounded px-2 py-1 text-gray-200">
            <option value="ALL">Tüm Kategoriler</option>
            <option value="SCAN">Taramalar</option>
            <option value="SIGNAL">Sinyaller</option>
            <option value="TRADE">İşlemler</option>
            <option value="RISK">Risk &amp; Kalkan</option>
            <option value="SYSTEM">Sistem</option>
          </select>
          <select id="op-logs-sym" onchange="loadOperationLogs()" class="bg-dark-950 border border-gray-800 rounded px-2 py-1 text-gray-200">
            <option value="ALL">Tüm Pariteler</option>
          </select>
          <input id="op-logs-search" type="text" placeholder="Ara (sembol, UID, neden)..." oninput="debouncedLoadOpLogs()" class="flex-1 min-w-[140px] bg-dark-950 border border-gray-800 rounded px-2 py-1 text-gray-200" />
          <button type="button" onclick="loadOperationLogs()" class="px-2 py-1 rounded bg-dark-950 hover:bg-gray-800 border border-gray-800 text-gray-300">Yenile</button>
          <a href="/api/v1/logs/export?format=csv" target="_blank" class="px-2 py-1 rounded bg-dark-950 hover:bg-gray-800 border border-gray-800 text-blue-400">CSV İndir</a>
        </div>
```

3. **`ui/index.html` JS değişiklikleri (`switchOpSignalsTab` anchor'ı: `ui/index.html:2560`, `triggerOpScanNow` anchor'ı: `ui/index.html:2591`, `ws.onmessage` anchor'ı: `ui/index.html:1753`, `startApp` anchor'ı: `ui/index.html:3418`):**
```javascript
    let opLogsTimer = null;

    function debouncedLoadOpLogs() {
      clearTimeout(opLogsTimer);
      opLogsTimer = setTimeout(loadOperationLogs, 250);
    }

    function populateOpLogsSymbols() {
      const sel = document.getElementById('op-logs-sym');
      if (!sel) return;
      const cur = sel.value || 'ALL';
      const syms = Array.isArray(currentWatchlist) ? currentWatchlist : [];
      sel.innerHTML = '<option value="ALL">Tüm Pariteler</option>' +
        syms.map(s => `<option value="${s}">${s}</option>`).join('');
      sel.value = [...sel.options].some(o => o.value === cur) ? cur : 'ALL';
    }

    function fmtLogTsi(iso) {
      if (!iso) return '--';
      return new Date(iso).toLocaleString('tr-TR', {
        timeZone: 'Europe/Istanbul', day: '2-digit', month: '2-digit',
        hour: '2-digit', minute: '2-digit', second: '2-digit'
      });
    }

    function auditBadgeClass(cat, sev) {
      if (sev === 'ERROR') return 'bg-red-950 text-red-300 border-red-800';
      if (sev === 'WARN' || cat === 'RISK') return 'bg-amber-950 text-amber-300 border-amber-800';
      if (cat === 'TRADE') return 'bg-emerald-950 text-emerald-300 border-emerald-800';
      if (cat === 'SIGNAL') return 'bg-purple-950 text-purple-300 border-purple-800';
      if (cat === 'SCAN') return 'bg-blue-950 text-blue-300 border-blue-800';
      return 'bg-gray-900 text-gray-300 border-gray-700';
    }

    function prependAuditLogRow(ev) {
      const logs = document.getElementById('event-logs');
      if (!logs || !ev) return;
      const div = document.createElement('div');
      const sym = ev.symbol ? `[${ev.symbol}] ` : '';
      div.className = ev.severity === 'WARN' ? 'text-amber-300' : (ev.category === 'TRADE' ? 'text-emerald-300' : '');
      div.innerText = `[${fmtLogTsi(ev.ts)}] ${sym}${ev.summary}`;
      logs.prepend(div);
      while (logs.children.length > 30) logs.removeChild(logs.lastChild);
    }

    async function loadInitialCockpitLogs() {
      try {
        const res = await fetch('/api/v1/logs?limit=25');
        const d = await res.json();
        const logs = document.getElementById('event-logs');
        if (!logs || !Array.isArray(d.items)) return;
        if (d.items.length > 0) logs.innerHTML = '';
        [...d.items].reverse().forEach(ev => prependAuditLogRow(ev));
      } catch (e) {}
    }

    async function loadOperationLogs() {
      const container = document.getElementById('op-signals-container');
      if (!container || currentOpSignalTab !== 'logs') return;
      populateOpLogsSymbols();
      const cat = document.getElementById('op-logs-cat')?.value || 'ALL';
      const sym = document.getElementById('op-logs-sym')?.value || 'ALL';
      const q = document.getElementById('op-logs-search')?.value?.trim() || '';
      const params = new URLSearchParams({ limit: '100' });
      if (cat !== 'ALL') params.set('category', cat);
      if (sym !== 'ALL') params.set('symbol', sym);
      if (q) params.set('q', q);

      try {
        const res = await fetch(`/api/v1/logs?${params.toString()}`);
        const d = await res.json();
        const countEl = document.getElementById('op-sig-logs-count');
        if (countEl) countEl.innerText = d.total ?? (d.items || []).length;

        const items = d.items || [];
        if (items.length === 0) {
          container.innerHTML = `<div class="p-6 text-center text-gray-400 bg-dark-950 rounded border border-gray-800/60">Bu filtrede log kaydı bulunamadı.</div>`;
          return;
        }
        container.innerHTML = items.map(ev => {
          const badge = auditBadgeClass(ev.category, ev.severity);
          const uidBtn = ev.signal_uid
            ? `<button type="button" onclick="showSignalTimeline('${ev.signal_uid}')" class="text-[10px] font-mono bg-dark-900 hover:bg-gray-800 text-blue-400 px-1.5 py-0.5 rounded border border-gray-800">${ev.signal_uid}</button>`
            : '';
          const detStr = ev.details && Object.keys(ev.details).length
            ? `<details class="mt-1"><summary class="text-[10px] text-gray-500 cursor-pointer hover:text-gray-300">Detay</summary><pre class="text-[10px] text-gray-400 bg-dark-900 p-1.5 rounded mt-1 overflow-x-auto font-mono">${JSON.stringify(ev.details, null, 2)}</pre></details>`
            : '';
          return `
            <div class="bg-dark-950 border border-gray-800 rounded p-2.5 text-xs space-y-1">
              <div class="flex flex-wrap items-center justify-between gap-1.5">
                <div class="flex items-center gap-1.5 flex-wrap">
                  <span class="text-[10px] font-bold px-1.5 py-0.5 rounded border ${badge}">${ev.category}</span>
                  <span class="text-[10px] font-mono text-gray-400">${ev.event_type}</span>
                  ${ev.symbol ? `<span class="font-bold text-gray-100 font-num">${ev.symbol}</span>` : ''}
                  ${uidBtn}
                </div>
                <span class="text-[10px] text-gray-400 font-num">${fmtLogTsi(ev.ts)} TSİ</span>
              </div>
              <div class="text-gray-200">${ev.summary}</div>
              ${detStr}
            </div>`;
        }).join('');
      } catch (e) {
        console.error('Loglar yüklenemedi:', e);
      }
    }

    async function showSignalTimeline(signalUid) {
      const container = document.getElementById('op-signals-container');
      if (!container) return;
      try {
        const res = await fetch(`/api/v1/logs/timeline/${encodeURIComponent(signalUid)}`);
        const d = await res.json();
        const rows = (d.items || []).map(ev =>
          `<div class="flex justify-between gap-2 text-[11px] py-1 border-b border-gray-800/60">
             <span><strong class="text-blue-300 font-mono">${ev.event_type}</strong> — ${ev.summary}</span>
             <span class="text-gray-400 font-num shrink-0">${fmtLogTsi(ev.ts)}</span>
           </div>`
        ).join('') || '<div class="text-gray-500 text-xs">Zaman çizelgesi kaydı yok.</div>';
        const box = document.createElement('div');
        box.className = 'bg-blue-950/30 border border-blue-800 rounded p-2.5 mb-2 space-y-1';
        box.innerHTML = `<div class="flex justify-between items-center text-xs font-bold text-blue-300">
          <span>Sinyal Yaşam Çizelgesi: ${signalUid}</span>
          <button onclick="this.closest('div').parentElement.remove()" class="text-gray-400 hover:text-white">✕</button>
        </div>${rows}`;
        container.prepend(box);
      } catch (e) {}
    }

    function switchOpSignalsTab(tab) {
      currentOpSignalTab = tab;
      const tabs = {
        active: document.getElementById('op-sigtab-active'),
        closed: document.getElementById('op-sigtab-closed'),
        logs: document.getElementById('op-sigtab-logs'),
      };
      Object.entries(tabs).forEach(([k, el]) => {
        if (!el) return;
        el.className = k === tab
          ? "px-2 py-0.5 rounded font-bold bg-blue-600 text-white"
          : "px-2 py-0.5 rounded text-gray-400 hover:text-white";
      });
      const toolbar = document.getElementById('op-logs-toolbar');
      if (toolbar) toolbar.classList.toggle('hidden', tab !== 'logs');
      if (tab === 'logs') loadOperationLogs();
      else loadSignals(tab);
    }
```
   - `loadOperationsData()` içine: `loadSignals(currentOpSignalTab === 'logs' ? 'active' : currentOpSignalTab)` ve `if (currentOpSignalTab === 'logs') await loadOperationLogs();`
   - `triggerOpScanNow()` düzeltmesi (`ui/index.html:2597-2599`):
```javascript
        const d = await res.json();
        if (d.status === 'busy') {
          logEvent('Şimdi Tara atlandı: arka plan tarama döngüsü şu an çalışıyor.');
        } else if (d.status === 'circuit_breaker_active' && d.signals_created === undefined) {
          logEvent(d.message || 'Günlük devre kesici kilitli; açık işlemler izlenmeye devam ediyor.');
        } else {
          logEvent(`Şimdi Tara tamamlandı: ${d.candidates_scanned ?? 0} parite tarandı, ${d.signals_created ?? 0} sinyal üretildi.`);
        }
        await loadOperationsData();
```
   - `ws.onmessage`: `else if (msg.event === 'audit_event') { prependAuditLogRow(msg.data); if (activeTab === 'operations' && currentOpSignalTab === 'logs') loadOperationLogs(); }`
   - `startApp()`: `await loadInitialCockpitLogs();` eklenir.

---

### Task 6: `Uygulama & API Ayarları` Temizliği ve Gerçek Bağlantı Testleri (`src/common/settings_manager.py`, `ui/index.html`) (TDD)
**Hedef dosyalar:** `src/common/settings_manager.py`, `ui/index.html`, `tests/test_settings_connection.py` (yeni)

1. **Test yaz (`tests/test_settings_connection.py`):**
```python
from src.common.settings_manager import SettingsManager
from src.common.settings_schema import TestConnectionRequest


def test_test_connection_rejects_missing_telegram_or_llm_credentials(tmp_path, monkeypatch):
    monkeypatch.setattr("src.common.settings_manager.SETTINGS_FILE", tmp_path / "missing.json")
    tg = SettingsManager.test_connection(TestConnectionRequest(target="telegram"))
    assert tg.status == "FAILED"
    llm = SettingsManager.test_connection(TestConnectionRequest(target="llm"))
    assert llm.status == "FAILED"


def test_test_connection_broker_paper_and_closed_port(tmp_path, monkeypatch):
    from src.common.settings_schema import AppSettings, BrokerConfig, BrokerType
    sf = tmp_path / "s.json"
    monkeypatch.setattr("src.common.settings_manager.SETTINGS_FILE", sf)
    SettingsManager.save_settings(AppSettings(broker=BrokerConfig(broker_type=BrokerType.PAPER)))
    paper_res = SettingsManager.test_connection(TestConnectionRequest(target="broker"))
    assert paper_res.status == "CONNECTED"
    SettingsManager.save_settings(AppSettings(broker=BrokerConfig(broker_type=BrokerType.MT5, server_host="127.0.0.1", server_port=59999)))
    res = SettingsManager.test_connection(TestConnectionRequest(target="broker"))
    assert res.status == "FAILED"
```

2. **`src/common/settings_manager.py` güncellemesi:**
   - `save_settings`: `twelvedata_api_key` ve `finnhub_api_key` için de `"••••"` maskeli değer gelirse mevcut sırrı koru.
   - `test_connection`:
     - `telegram`: `settings = cls.load_settings()`; token yoksa `FAILED` ("Telegram Bot Token tanımlı değil"); varsa `https://api.telegram.org/bot<token>/getMe` çağrısı ile doğrula.
     - `llm`: `settings.llm.api_key` yoksa `FAILED` ("LLM API anahtarı tanımlı değil"); varsa sağlayıcıya göre HTTP doğrulama veya anahtar varlığı kontrolü.
     - `broker`: `PAPER` ise `CONNECTED` ("Paper Trading modu aktif — harici broker soketi kullanılmıyor"); `MT5`/`CTRADER` ise `socket.create_connection((host, port), timeout=2.0)` ile gerçek TCP erişim testi yap (`FAILED` on `OSError`).
3. **`ui/index.html` Ayarlar sekmesi (`#tab-settings` & `loadSettingsForForm` / `saveAllSettings`):**
   - Akordiyon başlıklarına gerçek durum rozetleri ekle: Broker / LLM için `Pasif (Paper Modu)` rozeti, Shields başlığına `Haber Karartma Aktif` rozeti.
   - `loadSettingsForForm()` içine `set-tg-chat` doldurma ekle; `saveAllSettings()` içine `set-twelvedata-key` ve `set-finnhub-key` okumalarını ekle.

---

### Task 7: Tam Doğrulama, Deploy ve Vault Senkronizasyonu
1. Tüm testleri çalıştır:
   `PYTHONPATH=. .venv/bin/pytest tests -q`
   Beklenen: tüm yeni ve mevcut testler (`533 + yeni testler`) yeşil.
2. HTML etiket dengesi kontrolü:
   `PYTHONPATH=. .venv/bin/python -c "h=open('ui/index.html').read(); print(h.count('<div'), h.count('</div>'))"`
3. Canlı `:8000` yeniden başlatma ve doğrulama:
   - `ps aux | grep [u]vicorn` ile PID al, `kill <pid>` → `run_server.sh` ~3 sn'de ayağa kaldırır.
   - `curl -sf -X POST http://127.0.0.1:8000/api/v1/autopilot/scan-now`
   - `curl -sf 'http://127.0.0.1:8000/api/v1/logs?limit=5'` → `MANUAL_SCAN` kaydı doğrulanır.
   - `/opt/data/bin/chromium --headless=new --no-sandbox --disable-gpu --virtual-time-budget=3000 --dump-dom http://127.0.0.1:8000/` çıktısında `op-sigtab-logs` ve JS hatasız render doğrulanır.
4. `vault/` güncellemesi (`vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md`, `vault/00_Index.md`, yeni mimari not).

## Risks, Tradeoffs, and Open Questions
- **SQLite Eşzamanlılığı:** `manage_positions` (2 sn) ve `run_cycle` (18 sn) arka plan worker'larından `insert_audit_event` çağıracak; SQLite WAL modu açık olsa da yüksek yükte `timeout=10.0` ile `sqlite3.connect(self.sqlite_path, timeout=10.0)` kullanmak kilit hatalarını önler.
- **UI Sekme Tasarımı:** `op-signals-container` içinde sinyaller ile loglar aynı `max-h-[380px]` alanı paylaşır; çok uzun log listesinde rahat okuma için kompakt tek-satır + tıklayınca detay açılan tasarım seçilmiştir.
- **Test İzolasyonu:** `ws_hub.broadcast` loop callback'i `main.py`'deki `lifespan` içinde bağlandığından `TestClient(create_app())` dışında birim testlerde `on_event=None` olarak güvenle çalışır.
