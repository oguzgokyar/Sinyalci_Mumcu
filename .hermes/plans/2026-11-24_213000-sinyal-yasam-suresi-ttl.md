# Sinyal Yaşam Süresi (TTL) ve Geçersizleşme — Uygulama Planı

> ⚠️ **GEÇERSİZ — Rev. 2 geçerli:** `2026-11-24_220000-sinyal-yasam-suresi-ttl-rev2.md`

> **Hermes için:** Görev görev TDD ile uygula (`test-driven-development`). Her görev sonunda `PYTHONPATH=. .venv/bin/pytest tests -q` yeşil olmalı.
> **Not:** Testler `PYTHONPATH=.` olmadan toplanamıyor (Hermes ortamı PYTHONPATH'i py3.14 site-packages'a set ediyor). Baz çizgi: **44 passed**.

**Hedef:** Üretilen her sinyalin zaman + fiyat + yapı bazlı yaşam döngüsü olsun; süresi dolan/kayan sinyal otomatik `EXPIRED` olsun, asla bayat fiyatla işleme dönüşmesin.

**Mimari:** Saf (I/O'suz) bir `signal_lifecycle.py` politika modülü sinyali değerlendirir → `AutopilotEngine.run_cycle` her 18 sn'de aktif sinyalleri canlı tick ile süpürür → DB `expires_at` + `invalidation_reason` tutar → API/UI kalan süreyi ve geçersizlik nedenini gösterir.

**Teknoloji:** Python 3.11, Pydantic v2, SQLite (`data/sinyalci.db`), FastAPI, vanilla JS (`ui/index.html`).

**Dayanak analiz (24.11.2026, Biquote H1/M15):** "Hâlâ girilebilir" (±0.25R bandı, SL/TP mesafesine değmemiş) oranları →
XAU 15dk %12 / 2s %0 · NAS 15dk %8 / 2s %0 · GBPUSD 1s %48 / 2s %31-39 · EURUSD 1s %52 / 2s %36-43 · USDJPY 1s %65 / 2s %44-48.

---

## 0. Kapsam

**DAHİL**
- Sinyal TTL + fiyat kayması + SL/TP teması + kurulum bozulması ile otomatik `EXPIRED`
- Mükerrer kontrolü düzeltmesi (bayat ACTIVE sinyalin yenisini bloklaması)
- Otopilot açtığı işlemde sinyali `EXECUTED` işaretleme
- Manuel `execute` → canlı fiyat + geçerlilik kontrolü
- API alanları (`expires_at`, `remaining_sec`, `invalidation_reason`, `drift_r`) + UI geri sayım
- Ayarlardan yönetilebilir TTL tablosu
- Vault dokümantasyonu

**HARİÇ (ayrı karar — bkz. Karar D2)**
- SL mesafesinin ATR'ye bağlanması (strateji değişikliği; bu planla birlikte *otomatik* yapılmaz)
- Tasarım FSM'indeki limit emir / PENDING_ACTIVE 6s / IN_POSITION 72s süreleri (ayrı plan)

---

## Faz 0 — Acil Doğruluk Hataları (özellikten önce)

Bunlar TTL olmadan da yanlış veri üretiyor; önce kapatılır.

### Görev 0.1: Otopilot işlemi sinyali EXECUTED yapmalı
- **Dosya:** `src/execution/autopilot_engine.py:500-514`
- **Test:** `tests/test_signal_lifecycle.py::test_autopilot_marks_signal_executed`
  - Sahte screener (score 80, BUY) + `tmp_path` DB → `run_cycle()` → `get_signals(status="EXECUTED")` 1 kayıt, `ACTIVE` 0.
- **Uygulama:** `record_trade` sonrasına `self.db.update_signal_status(sig_id, "EXECUTED")`.

### Görev 0.2: Manuel execute bayat fiyat kullanmasın
- **Dosya:** `src/api/routes.py:151-171`
- **Test:** `tests/test_signal_lifecycle.py::test_manual_execute_uses_live_price`, `::test_manual_execute_rejects_expired`
- **Uygulama:**
  1. `status != 'ACTIVE'` → `{"status":"error","code":"SIGNAL_NOT_ACTIVE"}`
  2. `live = autopilot_engine.get_realtime_price(sym, fallback_price=None)`; `live<=0` → `NO_LIVE_PRICE` hatası (fallback'e **izin yok**, invariant #1)
  3. `evaluate_signal(...)` (Faz 1) geçersiz derse → sinyali `EXPIRED` yap, hata dön
  4. Geçerliyse `entry_price=live` ile işlem aç; SL/TP sinyaldeki **mutlak seviyeler** korunur (yapısal seviye), lot değişmez.
- **Not:** Bu adım Faz 1'deki `evaluate_signal`'a bağlı; 0.2'nin kod kısmı Faz 1 Görev 1.2'den sonra yazılır, test önceden yazılabilir.

### Görev 0.3: Mükerrer kontrolü zaman/geçerlilik farkında olsun
- **Dosya:** `src/storage/db_manager.py:186-220` (`record_signal`)
- **Sorun:** Yorum "son 1 saat" diyor, sorguda zaman yok → eski ACTIVE sonsuza kadar yeni sinyali yutuyor ve eski `entry_price` dönüyor.
- **Uygulama:** Dedupe sorgusuna `AND (expires_at IS NULL OR expires_at > ?)` ekle (now). Süresi geçmiş ama henüz süpürülmemiş kayıt varsa önce `EXPIRED / TTL_EXPIRED` olarak kapat, sonra yeni kayıt ekle.
- **Test:** `tests/test_storage.py::test_record_signal_dedupe_respects_expiry`
  - expires_at geçmişte olan ACTIVE sinyal → yeni `record_signal` yeni id döner, eskisi `EXPIRED`.
  - expires_at gelecekte → aynı id döner (mevcut davranış korunur).

---

## Faz 1 — Yaşam Döngüsü Politika Modülü

### Görev 1.1: Ayar şeması
- **Dosya:** `src/common/settings_schema.py` — `AppSettings`'e `signals: SignalLifecycleConfig` ekle.

```python
class SignalLifecycleConfig(BaseModel):
    enabled: bool = Field(default=True, description="Sinyal yaşam döngüsü (TTL) aktif mi?")
    default_ttl_min: int = Field(default=60, ge=5, le=480, description="Tanımsız semboller için TTL (dk)")
    ttl_min_by_symbol: Dict[str, int] = Field(
        default_factory=lambda: {"XAUUSD": 15, "NAS100": 15, "USTEC": 15,
                                 "GBPUSD": 60, "EURUSD": 60, "USDJPY": 90},
        description="Sembol bazlı TTL (dakika) — 24.11.2026 Biquote ölçümüne dayanır")
    max_drift_r: float = Field(default=0.25, ge=0.05, le=1.0,
        description="Girişten izin verilen maksimum kayma (R cinsinden)")
    cap_at_next_h1_close: bool = Field(default=True,
        description="TTL en geç sinyal mumunu izleyen H1 mumunun kapanışında biter")
    invalidate_on_setup_loss: bool = Field(default=True,
        description="Tarayıcı aynı yönü/eşiği üretmezse sinyali düşür")
    setup_loss_grace_scans: int = Field(default=3, ge=1, le=20,
        description="Kurulum kaybı için ardışık tarama toleransı (18sn x N)")
```
- **Test:** `tests/test_new_endpoints.py::test_settings_include_signal_lifecycle` → `GET /api/v1/settings` yanıtında `signals.ttl_min_by_symbol.XAUUSD == 15`.
- **Dikkat:** `config/app_settings.json` mevcut dosyada `signals` anahtarı yok → default_factory ile geriye dönük uyumlu; dosyayı elle düzenleme.

### Görev 1.2: Saf değerlendirme fonksiyonu
- **Oluştur:** `src/execution/signal_lifecycle.py`

```python
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

TTL_EXPIRED = "TTL_EXPIRED"
PRICE_DRIFT = "PRICE_DRIFT"
SL_TOUCHED = "SL_TOUCHED"
TP_TOUCHED = "TP_TOUCHED"
SETUP_INVALIDATED = "SETUP_INVALIDATED"
NO_LIVE_PRICE = "NO_LIVE_PRICE"   # bilgi amaçlı; sinyali öldürmez, sadece execute'u bloklar

@dataclass(frozen=True)
class SignalVerdict:
    valid: bool
    reason: Optional[str]
    drift_r: float
    remaining_sec: int

def compute_expires_at(created_at: datetime, symbol: str, cfg) -> datetime:
    """min(created + ttl(symbol), sinyal mumunu izleyen H1 mumunun kapanışı)."""
    ttl = cfg.ttl_min_by_symbol.get(symbol.upper(), cfg.default_ttl_min)
    exp = created_at + timedelta(minutes=ttl)
    if cfg.cap_at_next_h1_close:
        h1_open = created_at.replace(minute=0, second=0, microsecond=0)
        exp = min(exp, h1_open + timedelta(hours=2))
    return exp

def evaluate_signal(*, direction, entry, sl, tp1, expires_at, now,
                    live_price: Optional[float], max_drift_r: float,
                    setup_lost: bool = False) -> SignalVerdict:
    remaining = max(0, int((expires_at - now).total_seconds()))
    risk = abs(entry - sl)
    if not live_price or live_price <= 0 or risk <= 0:
        return SignalVerdict(remaining > 0, None if remaining > 0 else TTL_EXPIRED, 0.0, remaining)
    is_buy = direction in ("BUY", "BULLISH")
    signed = (live_price - entry) if is_buy else (entry - live_price)   # + = TP yönü
    drift_r = round(signed / risk, 3)
    if (is_buy and live_price <= sl) or (not is_buy and live_price >= sl):
        return SignalVerdict(False, SL_TOUCHED, drift_r, remaining)
    if (is_buy and live_price >= tp1) or (not is_buy and live_price <= tp1):
        return SignalVerdict(False, TP_TOUCHED, drift_r, remaining)
    if abs(drift_r) > max_drift_r:
        return SignalVerdict(False, PRICE_DRIFT, drift_r, remaining)
    if remaining <= 0:
        return SignalVerdict(False, TTL_EXPIRED, drift_r, remaining)
    if setup_lost:
        return SignalVerdict(False, SETUP_INVALIDATED, drift_r, remaining)
    return SignalVerdict(True, None, drift_r, remaining)
```
- **Öncelik sırası (gerekçe):** SL/TP teması > kayma > süre > kurulum. En "sert" piyasa gerçeği nedeni kaydedilir.
- **Testler:** `tests/test_signal_lifecycle.py`
  - `test_ttl_per_symbol` — XAU 15dk, EURUSD 60dk, bilinmeyen sembol default 60.
  - `test_ttl_capped_at_next_h1_close` — 10:50'de EURUSD (60dk) → 11:50; 10:05'te USDJPY (90dk) → 11:35; 10:59'da USDJPY → 12:00 cap.
  - `test_drift_beyond_quarter_r_invalidates` — BUY entry 1.3100, SL 1.3080 (R=20 pip), live 1.3106 (0.30R) → `PRICE_DRIFT`.
  - `test_adverse_drift_also_invalidates` — live 1.3094 (−0.30R) → `PRICE_DRIFT` (aleyhe kayma da R:R/yapıyı bozar).
  - `test_sl_touch_precedence` — live ≤ SL → `SL_TOUCHED` (drift değil).
  - `test_sell_side_mirror` — SELL için simetrik.
  - `test_no_live_price_does_not_kill_signal` — `live_price=None`, süre var → valid.
  - PnL çarpan testleri (`test_pnl_and_positions.py`) **değişmeden** geçmeli.

### Görev 1.3: DB şeması ve yardımcılar
- **Dosya:** `src/storage/db_manager.py`
  - Migration (mevcut try/except ALTER kalıbı, satır ~74-81):
    `ALTER TABLE signals ADD COLUMN expires_at TEXT;`
    `ALTER TABLE signals ADD COLUMN invalidation_reason TEXT;`
    `ALTER TABLE signals ADD COLUMN setup_miss_count INTEGER NOT NULL DEFAULT 0;`
  - `record_signal(..., expires_at: Optional[str] = None)` — parametreyi kaydet (geriye dönük: None kabul).
  - `expire_signal(signal_id, reason)` → `status='EXPIRED', invalidation_reason=?, closed_at=now`.
  - `bump_setup_miss(signal_id) -> int` / `reset_setup_miss(signal_id)`.
  - **Backfill:** migration sonrası `expires_at IS NULL AND status='ACTIVE'` kayıtlar için `expires_at = created_at + 60dk` (mevcut 20:29 sinyalleri ilk süpürmede `TTL_EXPIRED` olur).
- **Testler:** `tests/test_storage.py::test_signal_expiry_columns_migrate`, `::test_expire_signal_sets_reason`.

---

## Faz 2 — Döngüye Entegrasyon

### Görev 2.1: Aktif sinyal süpürücüsü
- **Dosya:** `src/execution/autopilot_engine.py` — yeni `_sweep_active_signals(candidates, now) -> List[dict]`
  - Her `ACTIVE` sinyal için: `live = get_realtime_price(sym, fallback_price=None)` (invariant #1: radar önbelleği/entry fallback'i değerlendirmede kullanılmaz — fonksiyonun 4. ve 5. adımları burada devre dışı kalmalı; `fallback_price=None` + radar adımını atlayan `allow_cache=False` parametresi ekle).
  - `setup_lost`: ilgili `candidates` öğesinde `setup != signal.direction or score < 60` ise `bump_setup_miss`, aksi halde `reset_setup_miss`; `miss >= setup_loss_grace_scans` → True.
  - `evaluate_signal(...)` geçersiz → `expire_signal(id, reason)`.
- **Çağrı yeri:** `run_cycle` içinde `_manage_open_trades()`'den hemen sonra, **devre kesici kontrolünden önce** (invariant #2: devre kesici yalnız yeni işlem açılışını kilitler; süpürme yönetimsel işlemdir ve durmamalı).
- `record_signal` çağrısına `expires_at=compute_expires_at(now, ticker, cfg).isoformat()` ekle.
- Otopilot girişinde de sinyal yeni oluşturulduğu için ek kontrol gerekmez; ancak **mevcut** (dedupe ile dönen) ACTIVE sinyalden işlem açılırken `evaluate_signal` geçerli olmalı ve giriş canlı fiyat olmalı.
- **Testler:**
  - `test_sweep_expires_old_signal` — expires_at geçmiş sinyal → bir `run_cycle` sonrası `EXPIRED/TTL_EXPIRED`.
  - `test_sweep_runs_during_circuit_breaker` — devre kesici aktifken de süpürme çalışır.
  - `test_setup_loss_needs_grace_scans` — 2 kayıp tarama → ACTIVE, 3. → `SETUP_INVALIDATED`.
  - `test_sweep_skips_when_no_live_price` — tick yok → sinyal öldürülmez (yalnız süre dolunca).

### Görev 2.2: Konfig okuma
- `AutopilotEngine.__init__` → `self.signal_cfg = SettingsManager.load_settings().signals`; ayar kaydedildiğinde hot-reload için `routes.py` settings update handler'ında `autopilot_engine.signal_cfg = saved.signals` (mevcut `Dinamik_Konfigurasyon_ve_HotReload.md` kalıbına uy — uygulamadan önce o notu oku).
- `enabled=False` → `expires_at=None`, süpürme no-op (eski davranış).

---

## Faz 3 — API ve UI

### Görev 3.1: `GET /api/v1/signals` zenginleştirme
- **Dosya:** `src/api/routes.py:141-148`
- ACTIVE sinyaller için hesaplanmış alanlar: `remaining_sec`, `drift_r`, `live_price`, `valid`; tüm sinyaller için `expires_at`, `invalidation_reason`.
- `status=CLOSED` filtresi UI'da kullanılıyor (`ui/index.html` ~1808: `status=CLOSED`) → `EXPIRED` de "kapalı" sekmede görünmeli: `get_signals` için `status=CLOSED` → `status != 'ACTIVE'` olarak yorumla (mevcut testleri kontrol et: `tests/test_api.py`).
- **Test:** `tests/test_new_endpoints.py::test_signals_expose_lifecycle_fields`.

### Görev 3.2: UI sinyal kartı
- **Dosya:** `ui/index.html` `loadSignals` (~1806-1920)
  - ACTIVE kartında: "⏳ Kalan: 12:34" geri sayım (istemci tarafı `expires_at`'ten), `drift_r` rozeti (yeşil |d|<0.15, sarı <0.25).
  - Kapalı sekmede `EXPIRED` için neden etiketi (TR): `TTL_EXPIRED→Süre doldu`, `PRICE_DRIFT→Fiyat kaçtı`, `SL_TOUCHED→Stop seviyesine değdi`, `TP_TOUCHED→Hedefe ulaşıldı (girişsiz)`, `SETUP_INVALIDATED→Kurulum bozuldu`.
  - "Uygula" butonu `remaining_sec<=0 || !valid` ise devre dışı.
- **Doğrulama:** gerçek tarayıcı ekran görüntüsü (kullanıcı tercihi: simüle değil) — sunucu ayaktayken `capture_screenshot()` ile.

---

## Faz 4 — Doğrulama ve Hafıza

1. `PYTHONPATH=. .venv/bin/pytest tests -q` → beklenen ≈ **44 + ~18 yeni = ~62 passed** (gerçek sayı yazılır).
2. Canlı duman testi: sunucuyu yeniden başlat → `GET /api/v1/signals?status=ACTIVE` her kayıtta `expires_at` dolu; 20:29 kökenli eski sinyaller `EXPIRED/TTL_EXPIRED`.
3. **Vault güncellemeleri (.hermes.md protokolü):**
   - Yeni: `vault/02_Cekirdek_Moduller/Sinyal_Yasam_Dongusu_TTL.md` (politika, ölçüm tablosu, neden kodları, öncelik sırası)
   - Güncelle: `vault/01_Mimari/Durum_Makinesi_FSM.md` (sinyal katmanı EXPIRED geçişi; tasarım vs uygulama farkı notu)
   - Yeni/güncelle: `vault/04_Gelisme_ve_Hafiza/` altına hata dökümü — bayat ACTIVE dedupe, otopilot EXECUTED eksikliği, manuel execute bayat fiyat, `PYTHONPATH=.` test notu
   - `Uygulama_Fazi_ve_Test_Raporu.md` → `toplam_test:: N_passed`, modül listesine `signal_lifecycle`
   - `vault/00_Index.md` → yeni notun `[[wikilink]]`'i
   - Merkezi kasa `/opt/data/obsidian_vault/sinyalci_mumcu` senkronu
4. Commit/push **yalnız kullanıcı onayıyla**.

---

## Dosya Özeti

| Dosya | İşlem |
|---|---|
| `src/execution/signal_lifecycle.py` | **Yeni** — saf politika |
| `src/common/settings_schema.py` | `SignalLifecycleConfig` + `AppSettings.signals` |
| `src/storage/db_manager.py` | migration, `expires_at`, `expire_signal`, dedupe düzeltmesi, setup-miss sayacı |
| `src/execution/autopilot_engine.py` | `_sweep_active_signals`, EXECUTED işaretleme, `get_realtime_price(allow_cache=False)` |
| `src/api/routes.py` | execute canlı fiyat + geçerlilik, signals alanları, settings hot-reload |
| `ui/index.html` | geri sayım, drift rozeti, neden etiketleri, buton kilidi |
| `tests/test_signal_lifecycle.py` | **Yeni** |
| `tests/test_storage.py`, `tests/test_new_endpoints.py` | ek testler |
| `vault/...` | dokümantasyon |

## Riskler

- **Biquote son mumu oluşmakta olan mum** → TTL'nin H1 kapanış tavanı bu repaint etkisini sınırlar ama ortadan kaldırmaz (ayrı iş: kapanmış mum üzerinden skor).
- **XAU/NAS 15 dk TTL** sabit SL korunduğu sürece neredeyse "anında gir" demektir; manuel kullanımda çoğu sinyal UI'da görünür görünmez düşebilir. Bu bir hata değil, mevcut SL tasarımının sonucu → D2.
- **Ölçüm örneklemi** (H1 ~1 hafta, M15 ~2 gün, koşulsuz) sınırlı → TTL'ler ayarlardan düzenlenebilir bırakıldı; backtest ile kalibrasyon önerilir.
- Tick yokken (hafta sonu/kopukluk) sinyal yalnız süreyle ölür — kasıtlı; bayat önbellekle karar verilmez.

---

## Karar Tablosu (uygulamadan önce yanıt gerekli)

| # | Karar | Seçenekler | Öneri |
|---|---|---|---|
| D1 | TTL değerleri | (a) ölçüme dayalı sembol bazlı: XAU/NAS 15, GBP/EUR 60, JPY 90 dk · (b) herkese tek 60 dk · (c) tasarımdaki 4 saat | **(a)** — ayarlardan değiştirilebilir |
| D2 | SL'yi ATR'ye bağlama (strateji değişikliği) | (a) bu plana dahil etme, ayrı plan · (b) bu planla birlikte yap | **(a)** — önce TTL, sonra ayrı ve onaylı strateji değişikliği |
| D3 | Fiyat kayma eşiği | ±0.25R · ±0.5R · yalnız TP yönünde | **±0.25R, iki yönde** |
| D4 | Kurulum kaybıyla düşürme | (a) 3 ardışık taramada (≈54 sn) · (b) kapalı (yalnız süre/fiyat) | **(a)** |
| D5 | Geçerli bir sinyalin manuel uygulanması | (a) canlı fiyattan gir, SL/TP mutlak seviyeleri koru · (b) canlı fiyattan gir, SL/TP'yi aynı R mesafesiyle yeniden kur | **(a)** — seviyeler yapısal; R:R kayması zaten ≤0.25R ile sınırlı |
| D6 | Geçersiz sinyalin manuel uygulanması | (a) reddet · (b) uyarıyla izin ver | **(a) reddet** |
