# Sanal Kasa Zarar Sıfırlama ve İşlem Arşivleme Mimarisi Implementation Plan

> **For Hermes:** Use `subagent-driven-development` or step-by-step TDD execution to implement this plan task-by-task.

**Goal:** Sanal kasadaki birikmiş -$1,526.79 gerçekleşen zararı ve 54 kapanan işlemi, sistem mimarisini ve geçmiş işlem denetim izini (audit trail) bozmadan güvenle sıfırlamak, aktif operasyonel defteri $50,000.00 bakiye ve $0.00 gerçekleşen kâr/zarara çekmek ve kilitlenen günlük devre kesiciyi (circuit breaker) otomatik açmak.

**Architecture:**
- **Zero-Data-Loss Arşivleme Mimarisi:** SQLite veritabanına `trades_archive` tablosu eklenir. `trades` tablosundaki kapanmış (`status = 'CLOSED'`) 54 işlem silinip yok edilmek yerine, atomik bir SQL transaction ile `trades_archive` tablosuna aktarılır ve aktif `trades` tablosu sıfırlanır. Böylece `signals` bağlantıları (`signal_uid`) ve geçmiş performans verisi korunur.
- **Motor ve Devre Kesici Senkronizasyonu:** `AutopilotEngine.reset_wallet(initial_balance, archive_history=True)` metodu aktif defteri arşivleyip temizler. `get_operations_summary()` çağrısı doğrudan `realized_pnl = 0.0`, `total_trades_count = 0`, `current_balance = initial_balance ($50,000.00)` ve `daily_circuit_breaker_active = False` üretir; kilitlenen otopilot yeniden aktifleşir.
- **UI & API Bütünlüğü:** `POST /api/v1/operations/wallet/reset` endpoint'i `archive_history` desteği kazanır. Geçmiş kayıtları incelemek için `GET /api/v1/operations/history/archive` endpoint'i açılır. `ui/index.html` dosyasındaki "Sıfırla" butonu ve onay diyaloğu, zararı sıfırlayıp arşive aktaracak şekilde güncellenir. Mevcut tüm DOM ID'leri ve TDD testleri eksiksiz korunur.

**Tech Stack:** Python 3.11, SQLite 3 (WAL mode), FastAPI, Vanilla JS (ES6+), Tailwind CSS, Pytest.

---

## Mevcut Durum Analizi ve Doğrulanan Bulgular (Codebase Verification)

| Durum / Varsayım | Doğrulama Durumu | Gerçek Kod / DB Kanıtı |
|---|---|---|
| Kapanan işlem sayısı ve zarar | **Verified in code & DB** | `data/sinyalci.db`: `SELECT count(*), sum(pnl) FROM trades WHERE status='CLOSED'` $\rightarrow$ **(54, -$1526.79)** |
| Açık pozisyon durumu | **Verified in code & DB** | `data/sinyalci.db`: `SELECT count(*) FROM trades WHERE status='OPEN'` $\rightarrow$ **0 açık işlem** |
| Günlük Devre Kesici Durumu | **Verified in code** | $50,000 sermaye ve %3 DD limiti (-$1,500.00). -$1,526.79 zarar nedeniyle `daily_circuit_breaker_active = True` (otopilot kilitli!) |
| Mevcut `reset_wallet` davranışı | **Verified in code** | `src/execution/autopilot_engine.py:232`: Yalnızca açık işlemleri kapatıyor, `trades` tablosundaki kapanmış işlemleri silmiyor/arşivlemiyor; bu nedenle zarar hiç sıfırlanmıyor |
| KPI Hesaplama Mantığı | **Verified in code** | `src/execution/autopilot_engine.py:381-395`: `get_operations_summary` fonksiyonu `db.get_closed_trades(limit=200)` ile tüm geçmişi topluyor |
| UI Kasa & Sıfırlama Alanı | **Verified in code** | `ui/index.html:478` (`resetWalletBalance()`) $\rightarrow$ `POST /api/v1/operations/wallet/reset` çağırıyor |
| TDD Test Paketi Durumu | **Verified in code** | `PYTHONPATH=. .venv/bin/python -m pytest` $\rightarrow$ **103 passed** |

---

## Sistem Mimarisi İhlal Edilmeme Garantisi (Invariants)

1. **Denetim İzi (Audit Trail) Korunumu:** Hiçbir işlem verisi kalıcı olarak yok edilmez. 54 işlem tüm detaylarıyla (`signal_uid`, `entry_price`, `exit_price`, `pnl`, `exit_reason`) yeni `trades_archive` tablosuna taşınır.
2. **Sinyal Bütünlüğü:** `signals` tablosu (`14` adet sinyal kaydı) hiçbir şekilde bozulmaz. `signal_uid` ilişkileri arşivde de korunur.
3. **Canlı Akış & WebSocket Önceliği:** Biquote WebSocket kotasyonları ve canlı fiyat beslemeleri (`get_realtime_price`) sıfırlama işleminden etkilenmez.
4. **Devre Kesici Ayrımı:** Sıfırlama sonrası `realized_pnl` $0.00 olacağından devre kesici bayrağı derhal `False` değerine döner ve otopilot yeni işlemlere açılır.
5. **UI DOM ID Garantisi:** `wallet-balance-input`, `wallet-risk-pct`, `wallet-dd-limit`, `wallet-cooldown-min`, `strat-acc-wallet` gibi 22 adet ID kesinlikle korunur (`test_ui_strategy_accordion.py` yeşil kalır).

---

## Adım Adım Uygulama Görevleri (Tasks)

### Task 1: `DatabaseManager` İçinde `trades_archive` Tablosu ve Arşivleme Metotları (TDD)

**Objective:** SQLite veritabanına `trades_archive` tablosunu eklemek, kapanan işlemleri güvenle arşivleyip aktif tablodan temizleyen `archive_and_reset_trades` ve arşivi sorgulayan `get_archived_trades` fonksiyonlarını TDD ile geliştirmek.

**Files:**
- Modify: `src/storage/db_manager.py:56-115, 195-200`
- Modify: `tests/test_storage.py`

**Step 1: Write failing test**
`tests/test_storage.py` sonuna arşivleme ve sıfırlama testini ekle:

```python
def test_archive_and_reset_trades(tmp_path):
    sqlite_file = str(tmp_path / "test_sinyalci_archive.db")
    duckdb_file = str(tmp_path / "test_analytics_archive.duckdb")
    db = DatabaseManager(sqlite_path=sqlite_file, duckdb_path=duckdb_file)

    # 1 açık, 2 kapanmış işlem ekle
    t1 = db.record_trade("EURUSD", "BUY", 1.0500, 1.0480, 1.0550, 1.0, signal_uid="#SIG-EUR-1")
    t2 = db.record_trade("GBPUSD", "BUY", 1.3100, 1.3080, 1.3140, 1.0, signal_uid="#SIG-GBP-2")
    t3 = db.record_trade("XAUUSD", "SELL", 2650.0, 2660.0, 2630.0, 0.5, signal_uid="#SIG-XAU-3")

    db.close_trade(t1, exit_price=1.0480, pnl=-200.0, exit_reason="SL_HIT")
    db.close_trade(t2, exit_price=1.3140, pnl=400.0, exit_reason="TP1_HIT")
    # t3 açık bırakıldı

    assert len(db.get_closed_trades()) == 2
    assert len(db.get_open_trades()) == 1

    # Arşivle ve sıfırla (açık işlemleri de WALLET_RESET ile kapat)
    summary = db.archive_and_reset_trades(close_open_trades=True, reset_reason="WALLET_RESET")

    assert summary["archived_count"] == 3  # 2 eski kapanan + 1 kapatılan açık
    assert summary["archived_pnl"] == 200.0
    assert len(db.get_closed_trades()) == 0
    assert len(db.get_open_trades()) == 0

    # Arşiv tablosunu doğrula
    archived = db.get_archived_trades()
    assert len(archived) == 3
    assert any(a["symbol"] == "EURUSD" and a["pnl"] == -200.0 for a in archived)
    assert any(a["symbol"] == "GBPUSD" and a["pnl"] == 400.0 for a in archived)
    assert any(a["symbol"] == "XAUUSD" and a["exit_reason"] == "WALLET_RESET" for a in archived)
```

**Step 2: Run test to verify failure**
Run: `PYTHONPATH=. .venv/bin/python -m pytest tests/test_storage.py -k test_archive_and_reset_trades -v`
Expected: FAIL — `AttributeError: 'DatabaseManager' object has no attribute 'archive_and_reset_trades'`

**Step 3: Implement minimal code in `src/storage/db_manager.py`**
1. `_init_sqlite` içinde `trades_archive` tablosunu ve indekslerini oluştur:
```python
conn.execute("""
    CREATE TABLE IF NOT EXISTS trades_archive (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        original_trade_id INTEGER,
        signal_uid TEXT,
        symbol TEXT NOT NULL,
        direction TEXT NOT NULL,
        entry_price REAL NOT NULL,
        stop_loss REAL NOT NULL,
        take_profit REAL NOT NULL,
        lot_size REAL NOT NULL,
        status TEXT NOT NULL DEFAULT 'CLOSED',
        fsm_state TEXT NOT NULL,
        entry_time TEXT NOT NULL,
        exit_price REAL,
        exit_time TEXT,
        pnl REAL,
        exit_reason TEXT,
        archived_at TEXT NOT NULL
    );
""")
conn.execute("CREATE INDEX IF NOT EXISTS idx_archive_symbol ON trades_archive(symbol);")
conn.execute("CREATE INDEX IF NOT EXISTS idx_archive_uid ON trades_archive(signal_uid);")
```

2. `DatabaseManager` sınıfına şu metotları ekle:
```python
    def archive_and_reset_trades(self, close_open_trades: bool = True, reset_reason: str = "WALLET_RESET") -> Dict[str, Any]:
        """
        Atomically archives all closed trades into trades_archive and wipes them from trades.
        Optionally closes open trades with pnl=0.0 before archiving.
        """
        now_str = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.sqlite_path) as conn:
            cursor = conn.cursor()

            # 1. Açık işlemleri kapat
            if close_open_trades:
                cursor.execute("SELECT id, entry_price FROM trades WHERE status = 'OPEN'")
                open_rows = cursor.fetchall()
                for tid, entry_p in open_rows:
                    cursor.execute("""
                        UPDATE trades
                        SET status = 'CLOSED', exit_price = ?, exit_time = ?, pnl = 0.0, exit_reason = ?
                        WHERE id = ?
                    """, (entry_p, now_str, reset_reason, tid))

            # 2. Arşivlenecek toplam işlem ve PnL bilgisi
            cursor.execute("SELECT COUNT(*), COALESCE(SUM(pnl), 0.0) FROM trades WHERE status = 'CLOSED'")
            count, total_pnl = cursor.fetchone()

            # 3. Kapanan işlemleri trades_archive tablosuna kopyala
            cursor.execute("""
                INSERT INTO trades_archive (
                    original_trade_id, signal_uid, symbol, direction,
                    entry_price, stop_loss, take_profit, lot_size,
                    status, fsm_state, entry_time, exit_price,
                    exit_time, pnl, exit_reason, archived_at
                )
                SELECT 
                    id, signal_uid, symbol, direction,
                    entry_price, stop_loss, take_profit, lot_size,
                    status, fsm_state, entry_time, exit_price,
                    exit_time, pnl, exit_reason, ?
                FROM trades
                WHERE status = 'CLOSED'
            """, (now_str,))

            # 4. Aktif trades tablosundan kapanmış olanları sil
            cursor.execute("DELETE FROM trades WHERE status = 'CLOSED'")
            conn.commit()

        # Sistem durumuna arşivlenme zamanını kaydet
        self.set_kv("paper_wallet_reset_at", now_str)

        return {
            "archived_count": count,
            "archived_pnl": round(float(total_pnl), 2),
            "reset_at": now_str
        }

    def get_archived_trades(self, limit: int = 50, offset: int = 0) -> List[Dict[str, Any]]:
        """Returns paginated historical archived trades."""
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM trades_archive
                ORDER BY id DESC
                LIMIT ? OFFSET ?
            """, (limit, offset))
            return [dict(row) for row in cursor.fetchall()]
```

**Step 4: Run test to verify pass**
Run: `PYTHONPATH=. .venv/bin/python -m pytest tests/test_storage.py -k test_archive_and_reset_trades -v`
Expected: PASS

---

### Task 2: `AutopilotEngine.reset_wallet` Güncellemesi ve Sıfır Zarar Doğrulaması (TDD)

**Objective:** `AutopilotEngine.reset_wallet()` metodunu `archive_history=True` parametresini destekleyecek şekilde güncellemek; sıfırlama sonrası `get_operations_summary()` çıktısının $0.00 kâr/zarar, 0 işlem, temiz bakiye ve deaktif devre kesici döndürdüğünü doğrulamak.

**Files:**
- Modify: `src/execution/autopilot_engine.py:232-245`
- Test: `tests/test_autopilot_lifecycle.py`

**Step 1: Write failing test**
`tests/test_autopilot_lifecycle.py` içine test ekle:

```python
def test_autopilot_wallet_reset_clears_realized_loss_and_circuit_breaker(env):
    engine, db, screener, prices = env
    engine.initial_balance = 50000.0
    engine.daily_drawdown_limit_pct = 3.0  # $1500 limit

    # Simüle edilmiş büyük bir zarar işlemi oluştur
    tid = db.record_trade("NAS100", "SELL", 26000.0, 26100.0, 25800.0, 1.0)
    db.close_trade(tid, exit_price=27600.0, pnl=-1600.0, exit_reason="SL_HIT")

    summary_before = engine.get_operations_summary()
    assert summary_before.realized_pnl == -1600.0
    assert summary_before.total_trades_count == 1
    assert summary_before.daily_circuit_breaker_active is True  # -1600 <= -1500 kilitli!

    # Kasa sıfırlama yap
    res = engine.reset_wallet(initial_balance=50000.0, archive_history=True)
    assert res["archived_count"] == 1
    assert res["archived_pnl"] == -1600.0

    summary_after = engine.get_operations_summary()
    assert summary_after.initial_balance == 50000.0
    assert summary_after.current_balance == 50000.0
    assert summary_after.realized_pnl == 0.0
    assert summary_after.total_trades_count == 0
    assert summary_after.win_rate_pct == 0.0
    assert summary_after.daily_circuit_breaker_active is False  # Kilit açıldı!
```

**Step 2: Run test to verify failure**
Run: `PYTHONPATH=. .venv/bin/python -m pytest tests/test_autopilot_lifecycle.py -k test_autopilot_wallet_reset_clears_realized_loss_and_circuit_breaker -v`
Expected: FAIL (before reset_wallet return signature & archive execution)

**Step 3: Update `src/execution/autopilot_engine.py:232`**
```python
    def reset_wallet(self, initial_balance: float = 50000.0, archive_history: bool = True) -> Dict[str, Any]:
        """Resets paper wallet balance, archives closed trades and resets realized PnL to zero."""
        self.initial_balance = float(initial_balance)
        self.db.set_kv("paper_initial_balance", str(self.initial_balance))

        archive_result = {"archived_count": 0, "archived_pnl": 0.0}
        if archive_history:
            archive_result = self.db.archive_and_reset_trades(close_open_trades=True, reset_reason="WALLET_RESET")
        else:
            open_trades = self.db.get_open_trades()
            for t in open_trades:
                self.db.close_trade(t["id"], exit_price=t["entry_price"], pnl=0.0, exit_reason="WALLET_RESET")

        return {
            "initial_balance": self.initial_balance,
            "archived_count": archive_result.get("archived_count", 0),
            "archived_pnl": archive_result.get("archived_pnl", 0.0),
            "status": "ok"
        }
```

**Step 4: Run test to verify pass**
Run: `PYTHONPATH=. .venv/bin/python -m pytest tests/test_autopilot_lifecycle.py -k test_autopilot_wallet_reset_clears_realized_loss_and_circuit_breaker -v`
Expected: PASS

---

### Task 3: API Endpoint'lerinin Güncellenmesi ve Arşiv Sorgulama (TDD)

**Objective:** `POST /api/v1/operations/wallet/reset` endpoint'ine `archive_history: bool = True` desteği eklemek ve geçmişe dönük denetim için `GET /api/v1/operations/history/archive` endpoint'ini devreye almak.

**Files:**
- Modify: `src/api/routes.py:104-110`
- Test: `tests/test_signal_api.py`

**Step 1: Write failing test**
`tests/test_signal_api.py` içine API seviyesi reset ve arşiv okuma testini ekle:

```python
def test_api_wallet_reset_and_archive_history(api):
    client, db, engine, prices = api
    tid = db.record_trade("EURUSD", "BUY", 1.0500, 1.0480, 1.0550, 1.0)
    db.close_trade(tid, exit_price=1.0450, pnl=-500.0, exit_reason="SL_HIT")

    # Reset endpoint çağrısı
    res = client.post("/api/v1/operations/wallet/reset", json={"initial_balance": 50000.0, "archive_history": True})
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["balance"] == 50000.0
    assert data["archived_count"] == 1
    assert data["archived_pnl"] == -500.0

    # Summary üzerinden kârın sıfırlandığını doğrula
    s_res = client.get("/api/v1/operations/summary").json()
    assert s_res["realized_pnl"] == 0.0
    assert s_res["current_balance"] == 50000.0
    assert s_res["total_trades_count"] == 0

    # Arşiv endpoint'inden geçmiş kaydın okunduğunu doğrula
    arc_res = client.get("/api/v1/operations/history/archive").json()
    assert arc_res["count"] == 1
    assert arc_res["trades"][0]["pnl"] == -500.0
```

**Step 2: Run test to verify failure**
Run: `PYTHONPATH=. .venv/bin/python -m pytest tests/test_signal_api.py -k test_api_wallet_reset_and_archive_history -v`
Expected: FAIL

**Step 3: Update `src/api/routes.py`**
```python
@router.post("/operations/wallet/reset")
def reset_wallet(req: Dict[str, Any] = Body(...)):
    """Resets paper wallet balance, archives closed trades and sets realized PnL to $0.00."""
    balance = float(req.get("initial_balance", 50000.0))
    archive_history = bool(req.get("archive_history", True))
    result = autopilot_engine.reset_wallet(balance, archive_history=archive_history)
    arc_count = result.get("archived_count", 0)
    arc_pnl = result.get("archived_pnl", 0.0)

    pnl_str = f"+${arc_pnl:.2f}" if arc_pnl >= 0 else f"-${abs(arc_pnl):.2f}"
    return {
        "status": "ok",
        "balance": balance,
        "archived_count": arc_count,
        "archived_pnl": arc_pnl,
        "message": f"Sanal kasa ${balance:,.2f} olarak sıfırlandı. {arc_count} kapanan işlem ({pnl_str} PnL) arşive aktarıldı."
    }

@router.get("/operations/history/archive")
def get_archived_trade_history(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0)
):
    """Returns paginated trade history from the archive table."""
    archived = db.get_archived_trades(limit=limit, offset=offset)
    return {
        "count": len(archived),
        "limit": limit,
        "offset": offset,
        "trades": archived
    }
```

**Step 4: Run test to verify pass**
Run: `PYTHONPATH=. .venv/bin/python -m pytest tests/test_signal_api.py -k test_api_wallet_reset_and_archive_history -v`
Expected: PASS

---

### Task 4: UI Onay ve Sıfırlama Diyaloğunun Güncellenmesi (`ui/index.html`)

**Objective:** `ui/index.html` dosyasındaki `resetWalletBalance()` fonksiyonunu, kullanıcıya 54 kapanan işlemin ve -$1526.79 zararın arşive aktarılacağını açıkça belirtecek ve onay sonrası KPI barlarını anında tazeleyecek şekilde güncellemek.

**Files:**
- Modify: `ui/index.html:2489-2506`
- Test: `tests/test_ui_strategy_accordion.py`

**Step 1: Check existing DOM ID requirements**
`tests/test_ui_strategy_accordion.py` dosyasını çalıştırarak `wallet-balance-input`, `wallet-risk-pct`, `wallet-dd-limit`, `wallet-cooldown-min` ID'lerinin varlığını doğrula:
Run: `PYTHONPATH=. .venv/bin/python -m pytest tests/test_ui_strategy_accordion.py -v`
Expected: PASS (4 passed)

**Step 2: Update `resetWalletBalance` in `ui/index.html`**
```javascript
    async function resetWalletBalance() {
      const val = parseFloat(document.getElementById('wallet-balance-input').value) || 50000.0;
      if (!confirm(`Sanal kasa $${val.toLocaleString()} olarak sıfırlansın, tüm geçmiş işlemler güvenle arşive aktarılıp gerçekleşen zarar $0.00 yapılsın mı?`)) return;

      try {
        const res = await fetch('/api/v1/operations/wallet/reset', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ initial_balance: val, archive_history: true })
        });
        const d = await res.json();
        alert(d.message);
        logEvent(d.message);
        await loadOperationsSummary();
        await loadOperationsData();
      } catch (e) {
        alert("Kasa sıfırlanamadı: " + e);
      }
    }
```

**Step 3: Run DOM & Accordion regression tests**
Run: `PYTHONPATH=. .venv/bin/python -m pytest tests/test_ui_strategy_accordion.py -v`
Expected: PASS (4 passed - sıfır regresyon)

---

### Task 5: `data/sinyalci.db` Canlı Veritabanında Güvenli Geçişin (Zero-Downtime Migration) İcrası

**Objective:** Canlı `data/sinyalci.db` dosyasında Task 1-3 kodları üzerinden tek seferlik sıfırlama çalıştırmak: Mevcut 54 işlem (-$1526.79) `trades_archive` tablosuna aktarılacak, aktif `trades` tablosu temizlenecek ve bakiye $50,000.00'a çekilecek.

**Files:**
- Execute: Read-only check $\rightarrow$ API/Engine reset $\rightarrow$ Read-only verification

**Step 1: Python CLI ile kontrollü sıfırlama**
```bash
PYTHONPATH=. .venv/bin/python -c '
from src.storage.db_manager import DatabaseManager
from src.execution.autopilot_engine import AutopilotEngine
from src.execution.screener_engine import ScreenerEngine

db = DatabaseManager()
engine = AutopilotEngine(db=db, screener=ScreenerEngine())
res = engine.reset_wallet(initial_balance=50000.0, archive_history=True)
print("Migration Result:", res)

summary = engine.get_operations_summary()
print("Post-Reset Balance:", summary.current_balance)
print("Post-Reset Realized PnL:", summary.realized_pnl)
print("Post-Reset Closed Trades:", summary.total_trades_count)
print("Post-Reset Circuit Breaker Active:", summary.daily_circuit_breaker_active)
'
```

**Expected Output:**
```
Migration Result: {'initial_balance': 50000.0, 'archived_count': 54, 'archived_pnl': -1526.79, 'status': 'ok'}
Post-Reset Balance: 50000.0
Post-Reset Realized PnL: 0.0
Post-Reset Closed Trades: 0
Post-Reset Circuit Breaker Active: False
```

**Step 2: SQLite Doğrulama**
```bash
PYTHONPATH=. .venv/bin/python -c '
import sqlite3
conn = sqlite3.connect("data/sinyalci.db")
c = conn.cursor()
c.execute("SELECT count(*), coalesce(sum(pnl), 0) FROM trades")
print("Active trades:", c.fetchone())
c.execute("SELECT count(*), sum(pnl) FROM trades_archive")
print("Archived trades:", c.fetchone())
'
```
**Expected:**
- Active trades: `(0, 0.0)`
- Archived trades: `(54, -1526.79)`

---

### Task 6: Obsidian Hafıza & Dokümantasyon Senkronizasyonu

**Objective:** Yapılan mimari güncellemeyi `.hermes.md` protokolüne uygun olarak Obsidian hafızasına kaydetmek.

**Files:**
- Create: `vault/04_Gelisme_ve_Hafiza/Kasa_Zarar_Sifirlama_ve_Arsiv_Mimarisi.md`
- Modify: `vault/00_Index.md`
- Modify: `vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md`

**Step 1: Create vault note**
- Belge başlığı: `Sanal Kasa Zarar Sıfırlama ve trades_archive Mimarisi`
- Etiketler: `[wallet, pnl, archive, sqlite, circuit_breaker, troubleshooting]`
- Çözülen sorun: Biriken -$1526.79 zararın devre kesiciyi kilitli tutması ve kasa sıfırlama butonunun kapanmış işlemleri temizlememesi problemi.
- Mimari kural: Aktif ledger `trades` vs Tarihsel ledger `trades_archive` ayrımı.

**Step 2: Update index & test report**
- `vault/00_Index.md` içine wikilink ekle.
- `vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md` test sayısını (`106_passed` veya güncel sayı) güncelle.

---

## Kararlar ve Öneriler Tablosu (Decisions Table)

| Karar Konusu | Seçenek A (Önerilen) | Seçenek B (Alternatif) | Gerekçe / Etki |
|---|---|---|---|
| **Eski İşlemlerin Akıbeti** | **`trades_archive` tablosuna taşıma** | Kalıcı olarak silme (`DELETE`) | Denetim izini (audit trail) ve geçmiş analiz yeteneğini korur, sıfır veri kaybı sağlar. |
| **Devre Kesici Etkisi** | **Zarar sıfırlanınca derhal `False` yapma** | Gün sonuna kadar kilitli bırakma | Kullanıcı kasayı $50k ile sıfırlayıp temiz bir sayfa açmak istiyor; kilit kalkmazsa bot işlem açamaz. |
| **Sıfırlama API Tetikleyicisi** | **`POST /operations/wallet/reset` içine parametre (`archive_history: true`)** | Yeni bağımsız endpoint | Mevcut UI butonu ve frontend sözleşmesi değişmeden tek tıkla çalışır. |

---

## Doğrulama ve Kabul Kriterleri (Acceptance Criteria)

1. [ ] `data/sinyalci.db` içindeki 54 işlem ve -$1,526.79 zarar eksiksiz olarak `trades_archive` tablosuna aktarılmış olmalı.
2. [ ] `trades` tablosunda aktif/kapanmış işlem sayısı 0 olmalı.
3. [ ] `GET /api/v1/operations/summary`:
   - `realized_pnl` $0.00 olmalı.
   - `total_trades_count` 0 olmalı.
   - `current_balance` $50,000.00 olmalı.
   - `daily_circuit_breaker_active` `False` olmalı.
4. [ ] `GET /api/v1/operations/history/archive` ile 54 arşivlenmiş işlem listelenebilmeli.
5. [ ] UI'da "Gerçekleşen Kâr" kartı `+$0.00` ve "0 Kapanan İşlem" göstermeli.
6. [ ] Tüm Pytest testleri (`PYTHONPATH=. .venv/bin/python -m pytest`) %100 yeşil (en az 106 test) olmalı.
