# Sinyal Yaşam Süresi (TTL) ve Geçersizleşme — Uygulama Planı (Rev. 2)

> **Geçersiz kıldığı plan:** `2026-11-24_213000-sinyal-yasam-suresi-ttl.md` (Rev. 1)
> **Rev. 2 ile eklenenler:** Strateji sekmesinde ayarlanabilir "Sinyal Yaşam Döngüsü" bölümü, Bilgi Bankası'nda canlı ayar değerleriyle açıklama bölümü, her fazda Obsidian güncelleme tablosu, `PUT /settings` hot-reload düzeltmesi, son 7 günün istatistik uç noktası.
>
> **Hermes için:** Görev görev TDD ile uygula (`test-driven-development`). Her faz sonunda `PYTHONPATH=. .venv/bin/pytest tests -q` yeşil olmalı ve o fazın Obsidian adımı (Faz 6 tablosu) işlenmeli.
> **Test komutu notu:** Hermes ortamı `PYTHONPATH`'i py3.14 site-packages'a ayarlıyor; `PYTHONPATH=.` verilmezse 20 toplama hatası olur. Baz çizgi: **44 passed**.

**Hedef:** Üretilen her sinyal zaman, fiyat ve yapı bazlı bir yaşam döngüsüne sahip olsun. Süresi dolan veya fiyatı kayan sinyal otomatik `EXPIRED` olsun, asla bayat fiyatla işleme dönüşmesin. Tüm parametreler **Strateji sekmesinden** talebe göre ayarlanabilsin ve **Bilgi Bankası** bunu güncel değerlerle açıklasın.

**Mimari:** Saf `signal_lifecycle.py` politika modülü → `AutopilotEngine.run_cycle` her 18 sn'de aktif sinyalleri canlı tick ile süpürür → SQLite `expires_at` / `invalidation_reason` → DB KV `signal_lifecycle_config` (anında uygulanır) → Strateji sekmesinde ayar paneli + Bilgi Bankası'nda dinamik bölüm.

**Teknoloji:** Python 3.11, Pydantic v2, SQLite (`data/sinyalci.db`), FastAPI, vanilla JS + Tailwind (`ui/index.html`).

> **Rev. 2.1 — Kod ile kasanın karşılaştırılması:** Plan kod okunarak doğrulandı. Kasadaki `Dinamik_Konfigurasyon_ve_HotReload.md` notunda anlatılan Observer kaydı, Fernet şifreleme ve SQLite↔YAML çift yönlü senkron **kodda yok**. Gerçekte `SettingsManager`, `config/app_settings.json` dosyasını okuyup yazan basit bir sınıf; o dosyayı `GET /settings` dışında okuyan hiçbir motor yok. Çalışan motora gerçekten uygulanan tek ayar yolu `POST /operations/wallet/config` (DB KV + motor alanına doğrudan atama). Bu yüzden yaşam döngüsü ayarları `AppSettings` yerine bu çalışan yola taşındı (bkz. Görev 1.1, 2.2, D9).

**Dayanak ölçüm (24.11.2026, Biquote H1/M15; ±0.25R bandında kalma ve SL/TP mesafesine değmeme):**

| Sembol | Sabit SL | SL/ATR(H1) | 15 dk | 1 s | 2 s |
|---|---|---|---|---|---|
| XAUUSD | 6 $ | 0.32 | %12 | %3 | %0 |
| NAS100 | 50 puan | 0.22 | %8 | %2 | %0 |
| GBPUSD | 20 pip | 1.32 | %80 | %48 | %31-39 |
| EURUSD | 20 pip | 1.51 | %81 | %52 | %36-43 |
| USDJPY | 35 pip | 1.87 | %85 | %65 | %44-48 |

---

## 0. Kapsam

**DAHİL**
- Otomatik `EXPIRED` (süre, fiyat kayması, SL/TP teması, kurulum bozulması)
- Faz 0 doğruluk hataları (mükerrer kontrolü, otopilot EXECUTED, manuel execute bayat fiyat)
- **Strateji sekmesi → "Sinyal Yaşam Döngüsü" ayar bölümü** (talebe göre ayarlanabilir tüm alanlar)
- **Bilgi Bankası → "Sinyal Yaşam Döngüsü (TTL)" bölümü** (güncel ayar değerleriyle)
- Yaşam döngüsü ayarları için çalışan motora anında uygulanan ayrı uç nokta (`/signals/lifecycle/config`). Genel `PUT /settings` hot-reload boşluğu bulgu olarak kasaya yazılır, bu planda düzeltilmez.
- Sinyal kartında geri sayım, kayma rozeti ve düşme nedeni etiketi
- Obsidian hafızasının her fazda güncellenmesi

**HARİÇ (ayrı karar — D2)**
- SL mesafesinin ATR'ye bağlanması (strateji değişikliği)
- Tasarım FSM'indeki limit emir / PENDING_ACTIVE 6 s / IN_POSITION 72 s süreleri

---

## Ayarlanabilir Alanlar (tek kaynak: DB KV `signal_lifecycle_config` → `autopilot_engine.signal_cfg`)

| Alan | Tip / Sınır | Varsayılan | UI kontrolü | Etkisi |
|---|---|---|---|---|
| `enabled` | bool | `true` | Anahtar | Kapalıysa eski davranış (sinyal elle kapanana kadar ACTIVE) |
| `default_ttl_min` | int 5–480 | 60 | Sayı | Tabloda olmayan / yeni eklenen semboller |
| `ttl_min_by_symbol` | {sembol: int 5–480} | XAU 15 · NAS100/USTEC 15 · GBP 60 · EUR 60 · JPY 90 | Watchlist'ten üretilen tablo; satır başına sayı + "varsayılan" rozeti | Sembol bazlı ömür |
| `cap_at_next_h1_close` | bool | `true` | Anahtar | Ömür en geç "sinyal mumu + 1 H1 mumu" kapanışında biter |
| `max_drift_r` | float 0.05–1.0 | 0.25 | Kaydırıcı + sayı; altında canlı R:R önizlemesi | Fiyat girişten bu kadar R kayarsa sinyal düşer |
| `drift_mode` | `"both"` / `"favorable_only"` | `both` | Seçim | Kayma iki yönde mi, sadece TP yönünde mi ölçülsün |
| `invalidate_on_setup_loss` | bool | `true` | Anahtar | Tarayıcı aynı yönü ve eşiği üretmezse düşür |
| `setup_loss_min_score` | int 0–100 | 60 | Sayı | Kurulumun korunuyor sayılması için en düşük skor |
| `setup_loss_grace_scans` | int 1–20 | 3 | Sayı (yanında "≈ N×18 sn") | Art arda kaç kayıp taramaya tolerans gösterilsin |
| `manual_execute_policy` | `"reject"` / `"warn"` | `reject` | Seçim | Geçersiz sinyal elle uygulanırsa davranış |

**Hazır profiller (UI butonları; sadece formu doldurur, kaydetmez):**
- *Ölçüme Dayalı (Önerilen)* → yukarıdaki varsayılanlar
- *Sabit 60 dk* → tüm semboller 60 dk, H1 tavanı açık
- *Swing 4 saat (tasarım)* → tüm semboller 240 dk, H1 tavanı kapalı, kayma 0.5R

---

## Faz 0 — Acil Doğruluk Hataları

### Görev 0.1: Otopilotun açtığı işlem sinyali EXECUTED yapmalı
- **Dosya:** `src/execution/autopilot_engine.py:500-514`
- **Test:** `tests/test_signal_lifecycle.py::test_autopilot_marks_signal_executed` — sahte screener (skor 80, BUY) + `tmp_path` DB → `run_cycle()` → `EXECUTED`=1, `ACTIVE`=0.
- **Uygulama:** `record_trade` sonrasına `self.db.update_signal_status(sig_id, "EXECUTED")`.

### Görev 0.2: Mükerrer kontrolü süreyi dikkate alsın
- **Dosya:** `src/storage/db_manager.py:186-220`
- **Sorun:** Yorumda "son 1 saat" yazıyor ama sorguda zaman koşulu yok. Eski ACTIVE sinyal yenisini yutup eski `entry_price` değerini döndürüyor.
- **Uygulama:** Sorguya `AND (expires_at IS NULL OR expires_at > :now)` eklenir. Süresi geçmiş kayıt varsa önce `EXPIRED / TTL_EXPIRED` yapılır, sonra yeni kayıt eklenir.
- **Test:** `tests/test_storage.py::test_record_signal_dedupe_respects_expiry` (süre geçmişse → yeni id ve eski kayıt EXPIRED; süre dolmamışsa → aynı id).

### Görev 0.3: Elle uygulamada canlı fiyat ve geçerlilik kontrolü (Görev 1.2'ye bağlı)
- **Dosya:** `src/api/routes.py:151-171`
- **Testler:** `::test_manual_execute_uses_live_price`, `::test_manual_execute_rejects_invalid`, `::test_manual_execute_warn_policy`
- **Uygulama:**
  1. `status != 'ACTIVE'` → `{"status":"error","code":"SIGNAL_NOT_ACTIVE"}`
  2. `live = get_realtime_price(sym, fallback_price=None, allow_cache=False)`; canlı fiyat yoksa `NO_LIVE_PRICE` hatası (invariant #1 — önbellek veya giriş fiyatına geri dönüş yok)
  3. `evaluate_signal` geçersiz derse: `reject` politikasında sinyal `EXPIRED` yapılır ve hata döner; `warn` politikasında `{"status":"confirm_required","reason":...}` döner, kullanıcı onaylarsa UI `?force=true` ile tekrar çağırır
  4. Geçerliyse işlem `entry_price=live` ile açılır; sinyaldeki mutlak SL/TP seviyeleri korunur (D5).

---

## Faz 1 — Politika Modülü, Ayarlar, Veritabanı

### Görev 1.1: Ayar modeli ve kalıcılık (Rev. 2.1)
- **Model:** `src/common/settings_schema.py` içinde `SignalLifecycleConfig` (yukarıdaki tablo). `ttl_min_by_symbol` için `field_validator`: anahtarlar `upper()`, değerler 5–480 (dışındaysa `ValueError`). Bu model `AppSettings`'e **eklenmez**.
- **Kalıcılık:** DB KV anahtarı `signal_lifecycle_config` (JSON). Bu, otopilotun gerçekten kullandığı ayar yoludur (`paper_risk_pct`, `reentry_cooldown_min` ile aynı).
- **Neden `/settings` değil (koddan doğrulandı):**
  1. `PUT /settings` motora hiçbir şey aktarmıyor.
  2. UI, maskeli `GET /settings` yanıtını geri `PUT` ediyor. `save_settings` sadece broker şifresi, LLM anahtarı ve Telegram token'ının maskesini geri çözüyor; TwelveData, Finnhub, Discord ve takvim anahtarlarını `"••••abcd"` olarak dosyaya yazar. Yaşam döngüsü kaydını buradan geçirmek bu sırları bozma riski taşır.
  3. `SETTINGS_FILE` göreli yol (`config/app_settings.json`); test sırasında gerçek dosyanın üzerine yazılabilir.
- **Testler:** `tests/test_config.py::test_signal_ttl_validator_rejects_out_of_range`, `tests/test_storage.py::test_signal_lifecycle_config_roundtrip_kv`.

### Görev 1.2: Saf değerlendirme modülü
- **Oluştur:** `src/execution/signal_lifecycle.py`

```python
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

TTL_EXPIRED = "TTL_EXPIRED"
PRICE_DRIFT = "PRICE_DRIFT"
SL_TOUCHED = "SL_TOUCHED"
TP_TOUCHED = "TP_TOUCHED"
SETUP_INVALIDATED = "SETUP_INVALIDATED"

REASON_LABELS_TR = {
    TTL_EXPIRED: "Süre doldu",
    PRICE_DRIFT: "Fiyat kaçtı",
    SL_TOUCHED: "Stop seviyesine değdi",
    TP_TOUCHED: "Hedefe girişsiz ulaşıldı",
    SETUP_INVALIDATED: "Kurulum bozuldu",
}

@dataclass(frozen=True)
class SignalVerdict:
    valid: bool
    reason: Optional[str]
    drift_r: float
    remaining_sec: int

def ttl_minutes(symbol: str, cfg) -> int:
    return cfg.ttl_min_by_symbol.get(symbol.upper(), cfg.default_ttl_min)

def compute_expires_at(created_at: datetime, symbol: str, cfg) -> datetime:
    exp = created_at + timedelta(minutes=ttl_minutes(symbol, cfg))
    if cfg.cap_at_next_h1_close:
        h1_open = created_at.replace(minute=0, second=0, microsecond=0)
        exp = min(exp, h1_open + timedelta(hours=2))
    return exp

def evaluate_signal(*, direction, entry, sl, tp1, expires_at, now,
                    live_price: Optional[float], cfg, setup_lost: bool = False) -> SignalVerdict:
    remaining = max(0, int((expires_at - now).total_seconds()))
    risk = abs(entry - sl)
    if not live_price or live_price <= 0 or risk <= 0:
        return SignalVerdict(remaining > 0, None if remaining > 0 else TTL_EXPIRED, 0.0, remaining)
    is_buy = direction in ("BUY", "BULLISH")
    drift_r = round(((live_price - entry) if is_buy else (entry - live_price)) / risk, 3)
    if (is_buy and live_price <= sl) or (not is_buy and live_price >= sl):
        return SignalVerdict(False, SL_TOUCHED, drift_r, remaining)
    if (is_buy and live_price >= tp1) or (not is_buy and live_price <= tp1):
        return SignalVerdict(False, TP_TOUCHED, drift_r, remaining)
    measured = drift_r if cfg.drift_mode == "favorable_only" else abs(drift_r)
    if measured > cfg.max_drift_r:
        return SignalVerdict(False, PRICE_DRIFT, drift_r, remaining)
    if remaining <= 0:
        return SignalVerdict(False, TTL_EXPIRED, drift_r, remaining)
    if setup_lost:
        return SignalVerdict(False, SETUP_INVALIDATED, drift_r, remaining)
    return SignalVerdict(True, None, drift_r, remaining)
```
- **Öncelik sırası:** SL/TP teması > kayma > süre > kurulum (en sert piyasa gerçeği kaydedilir).
- **Testler** (`tests/test_signal_lifecycle.py`):
  `test_ttl_per_symbol`, `test_unknown_symbol_uses_default`, `test_ttl_capped_at_next_h1_close` (10:50 EURUSD → 11:50; 10:05 USDJPY → 11:35; 10:59 USDJPY → 12:00), `test_cap_disabled_uses_full_ttl`, `test_drift_beyond_limit_invalidates`, `test_adverse_drift_both_mode`, `test_adverse_drift_ignored_in_favorable_only`, `test_sl_touch_precedence`, `test_sell_side_mirror`, `test_no_live_price_does_not_kill_signal`.
- `tests/test_pnl_and_positions.py` (Forex 100.000 / Altın 100 oz / Endeks 1 kontrat) **değişmeden** geçmeli.

### Görev 1.3: Veritabanı şeması
- **Dosya:** `src/storage/db_manager.py`
  - Migration (mevcut try/except ALTER kalıbıyla): `expires_at TEXT`, `invalidation_reason TEXT`, `setup_miss_count INTEGER NOT NULL DEFAULT 0`.
  - `record_signal(..., expires_at=None)`, `expire_signal(id, reason)`, `bump_setup_miss(id) -> int`, `reset_setup_miss(id)`, `get_signal_lifecycle_stats(days=7) -> {reason: count, avg_life_sec}`.
  - **Geriye dönük doldurma:** `status='ACTIVE' AND expires_at IS NULL` olan kayıtlara `created_at + default_ttl_min` yazılır.
- **Testler:** `test_signal_expiry_columns_migrate`, `test_expire_signal_sets_reason`, `test_lifecycle_stats_groups_by_reason`.

---

## Faz 2 — Döngü Entegrasyonu ve Hot-Reload

### Görev 2.1: Aktif sinyal süpürücüsü
- **Dosya:** `src/execution/autopilot_engine.py` — `_sweep_active_signals(candidates, now)`.
  - `get_realtime_price`'a `allow_cache: bool = True` parametresi eklenir; süpürmede `allow_cache=False, fallback_price=None` kullanılır (radar önbelleği ve giriş fiyatına geri dönüş devre dışı).
  - Kurulum takibi: aday `setup != direction or score < setup_loss_min_score` ise `bump_setup_miss`, değilse `reset_setup_miss`; `miss >= setup_loss_grace_scans` olunca `setup_lost=True` (yalnızca `invalidate_on_setup_loss` açıksa).
  - Geçersiz → `expire_signal(id, reason)`.
- **Çağrı yeri:** `run_cycle` içinde `_manage_open_trades()`'den hemen sonra, **devre kesici kontrolünden önce** (invariant #2).
- `record_signal`'a `expires_at=compute_expires_at(now, ticker, cfg)` verilir (yalnızca `enabled` ise).
- Sonuç sözlüğüne `"signals_expired": n` eklenir; WebSocket'e `signals_tick` olayı yayınlanır (`src/api/main.py`, 18 sn bloğu) → UI kartları anında düşer.
- **Testler:** `test_sweep_expires_old_signal`, `test_sweep_runs_during_circuit_breaker`, `test_setup_loss_needs_grace_scans`, `test_sweep_skips_when_no_live_price`, `test_disabled_lifecycle_is_noop`.

### Görev 2.2: Ayar uç noktası ve anında uygulama (Rev. 2.1)
- **Kalıp:** Çalışan `POST /operations/wallet/config` (`routes.py:106-123`) yolu birebir izlenir.
- `AutopilotEngine._load_config()` içinde KV'den `signal_lifecycle_config` okunur → `self.signal_cfg = SignalLifecycleConfig.model_validate_json(...)`; kayıt yoksa ya da bozuksa varsayılan kullanılır.
- `GET /api/v1/signals/lifecycle/config` → `autopilot_engine.signal_cfg.model_dump()`.
- `PUT /api/v1/signals/lifecycle/config` (gövde: `SignalLifecycleConfig`, Pydantic doğrulamasıyla 422) → KV'ye yazılır + `autopilot_engine.signal_cfg = cfg` (sonraki 18 sn'lik döngüde etkin).
- Genel `PUT /settings` hot-reload boşluğu bu planın kapsamı dışında; bulgu olarak kasaya yazılır.
- **Testler:** `test_lifecycle_config_put_applies_immediately` (PUT XAU=30 → `signal_cfg.ttl_min_by_symbol["XAUUSD"] == 30` ve yeni sinyalin `expires_at` değeri buna göre), `test_lifecycle_config_rejects_invalid` (TTL=1 → 422).

---

## Faz 3 — API

### Görev 3.1: `GET /api/v1/signals` alanlarını zenginleştirme
- ACTIVE kayıtlar: `remaining_sec`, `drift_r`, `live_price`, `valid`, `ttl_min`; tüm kayıtlar: `expires_at`, `invalidation_reason`, `invalidation_label` (TR).
- `status=CLOSED` → `status != 'ACTIVE'` olarak yorumlanır (UI'daki kapalı sekmesi EXPIRED kayıtları da göstersin). `tests/test_api.py` içindeki mevcut beklentiler kontrol edilir.
- **Test:** `test_signals_expose_lifecycle_fields`.

### Görev 3.2: Yaşam döngüsü istatistik uç noktası
- `GET /api/v1/signals/lifecycle` →
  ```json
  {"config": {...signals...},
   "stats_7d": {"TTL_EXPIRED": 12, "PRICE_DRIFT": 30, "...": 0, "avg_life_sec": 840, "executed": 6},
   "per_symbol": [{"symbol":"XAUUSD","ttl_min":15,"effective_note":"H1 tavanı uygulanır"}]}
  ```
- Strateji panelindeki "son 7 gün düşme nedenleri" şeridini besler; kullanıcı TTL'yi gerçek sonuçlara bakarak ayarlar.
- **Test:** `test_lifecycle_endpoint_returns_config_and_stats`.
- *(Opsiyonel — D7)* `?calibrate=true`: Biquote'tan H1/M15 çekip yukarıdaki ölçüm tablosunu canlı üretir (6 sn timeout, 10 dk önbellek).

---

## Faz 4 — Strateji Sekmesi: "Sinyal Yaşam Döngüsü" Bölümü

### Görev 4.1: HTML bölümü
- **Dosya:** `ui/index.html`, `#tab-strategy` içinde; sol sütundaki "Sanal Kasa & Devre Kesici" bloğundan (`~satır 433-469`) **sonra**, "Radar & Otopilot Pariteleri" bloğundan (`~satır 471`) **önce**; aynı stil (`border-t border-gray-800 pt-3 mt-3 space-y-2.5`).
- İçerik:
  1. "Sinyal Yaşam Döngüsü (TTL)" başlığı + `enabled` anahtarı + ⓘ simgesi (tıklanınca Bilgi Bankası sekmesinde `#kb-signal_lifecycle` bölümüne gider)
  2. Hazır profil butonları: *Ölçüme Dayalı* · *Sabit 60 dk* · *Swing 4 saat*
  3. `default_ttl_min` sayısı + `cap_at_next_h1_close` anahtarı
  4. **Sembol TTL tablosu** (`#sig-ttl-table`): watchlist'teki her sembol bir satır → `Sembol | TTL (dk) girişi | Etkin ömür (H1 tavanı sonrası "≤ X dk") | ölçüm rozeti (2 saatte girilebilirlik %, statik referans)`. Tabloda olmayan sembol "varsayılan" rozetiyle gösterilir; değer girilince o sembole özel değer olur, "↺" ile silinir.
  5. `max_drift_r` kaydırıcı + sayı; altında canlı önizleme: "Kayma 0.25R'de R:R 1:2.0 → 1:1.4" (`(rr−x)/(1+x)` formülü, `settings.risk.tp1_rr_ratio` değerinden)
  6. `drift_mode` seçimi
  7. `invalidate_on_setup_loss` anahtarı + `setup_loss_min_score` + `setup_loss_grace_scans` ("≈ 54 sn")
  8. `manual_execute_policy` seçimi
  9. "Son 7 gün" şeridi: nedene göre sayılar + ortalama ömür (Görev 3.2)
  10. "Yaşam Döngüsü Ayarlarını Kaydet" butonu
  11. TTL > 120 dk girilirse sarı uyarı: "Uzun ömür bayat sinyal riskini artırır; fiyat kayması kontrolü yine de çalışır."

### Görev 4.2: JS
- `loadSignalLifecycleSettings()` — `GET /api/v1/signals/lifecycle/config` + `GET /api/v1/signals/lifecycle` + watchlist ile formu doldurur. TP1 R:R önizlemesi için motorun kullandığı sabit 2.0 kullanılır (`autopilot_engine.py:479`; `settings.risk.tp1_rr_ratio` motor tarafından okunmuyor). Strateji sekmesi açıldığında ve watchlist değiştiğinde (`addNewWatchlistSymbol` / `removeWatchlistSymbol` sonrası) çağrılır.
- `saveSignalLifecycleSettings()` — `PUT /api/v1/signals/lifecycle/config` (`saveWalletConfig` kalıbı; maskeli `/settings` gövdesi **kullanılmaz**). İstemci tarafında aralık doğrulaması (5–480, 0.05–1.0); sunucu 422 dönerse alan bazında hata mesajı.
- `applySignalLifecyclePreset(name)` — sadece formu doldurur.
- `logEvent("Sinyal yaşam döngüsü ayarları güncellendi.")`.

### Görev 4.3: Sinyal kartları (Operasyon sekmesi)
- `loadSignals` (`~1806-1920`): ACTIVE kartında "⏳ Kalan mm:ss" (istemci tarafında saniyelik), `drift_r` rozeti (|d| < 0.6×limit yeşil, < limit sarı). "Uygula" butonu `!valid || remaining<=0` iken devre dışı. Kapalı sekmede `invalidation_label` gösterilir.
- `signals_tick` WS olayında liste yenilenir.

### Doğrulama
- Gerçek tarayıcı ekran görüntüsü (simülasyon değil): Strateji sekmesindeki bölüm, profil değişimi, kaydetme sonrası sayfa yenilendiğinde değerin kalıcılığı, Operasyon sekmesinde geri sayım. `ui/tab_strategy_signal_ttl.png` olarak kaydedilir.

---

## Faz 5 — Bilgi Bankası: "Sinyal Yaşam Döngüsü (TTL)" Bölümü

### Görev 5.1: Endpoint
- **Dosya:** `src/api/routes.py:461` `get_knowledge_base` — `sections` listesine `id: "signal_lifecycle"` bölümü eklenir. Metinler **o anki ayarlardan** üretilir (`autopilot_engine.signal_cfg`); kullanıcı Strateji'den değeri değiştirince açıklama da güncellenir.
- Kartlar (`term / definition / rule`, ayarlanabilir olanlarda `tunable: true`):
  1. **Sinyal Yaşam Süresi (TTL)** — neden gerekli: sinyalin dayandığı OB teması son H1 mumuna, displacement son 3 muma bağlı, yani doğal ömrü kısa. *Kural:* güncel sembol tablosu ("XAUUSD 15 dk, EURUSD 60 dk…").
  2. **H1 Kapanış Tavanı** — sinyal mumu + 1 H1 mumu; açık/kapalı durumu.
  3. **Fiyat Kayması (R)** — `(rr−x)/(1+x)` ile R:R'nin nasıl bozulduğu: "0.25R'de 1:2 → 1:1.4, 0.5R'de 1:1". *Kural:* güncel `max_drift_r` ve `drift_mode`.
  4. **SL / TP Teması** — girişten önce bu seviyelere değen sinyal ölüdür.
  5. **Kurulum Bozulması** — art arda N tarama (≈ N×18 sn) ve en düşük skor.
  6. **Sinyal Durumları** — `ACTIVE → EXECUTED / EXPIRED / CANCELLED` ve neden kodlarının Türkçe karşılıkları.
  7. **Sabit SL ve Ölçüm Gerçeği** — ölçüm tablosunun özeti; altın ve NAS100'de SL bir H1 ATR'den küçük olduğu için ömrün dakikalarla sınırlı olduğu; D2 notu.
  8. **Nasıl Ayarlanır?** — Strateji › Sinyal Yaşam Döngüsü; hazır profiller; "son 7 gün" şeridine bakarak ayar yapma önerisi.
- **Test:** `tests/test_new_endpoints.py::test_get_knowledge_base` beklentisine `"signal_lifecycle" in section_ids` eklenir + `test_knowledge_reflects_current_ttl` (`PUT /signals/lifecycle/config` ile XAU=30 → bilgi bankası metninde "XAUUSD 30 dk").

### Görev 5.2: UI
- `loadKnowledgeBase` (`~2165`): her bölüm kartına `id="kb-${sec.id}"` eklenir (Strateji'deki ⓘ bağlantısı için). `signal_lifecycle` kartlarında rozet "Kural" yerine "Ayarlanabilir" olur (`item.tunable === true`).
- Ekran görüntüsü: `ui/tab_knowledge_signal_ttl.png`.

---

## Faz 6 — Obsidian Hafızası (en sonda değil, her fazın sonunda)

Merkezi kasa `/opt/data/obsidian_vault/sinyalci_mumcu`, proje içindeki `vault/` dizinine **sembolik bağlantıdır** (doğrulandı). Sadece `vault/` güncellenir, ayrı kopya yapılmaz. SCHEMA kuralları: atomik not (<150 satır), `[[wikilink]]`, Dataview alanları kalınsız (`durum:: ...`).

| Faz bitince | Not | İşlem |
|---|---|---|
| 0 | `vault/04_Gelisme_ve_Hafiza/Sinyal_Yasam_Dongusu_Hata_Cozumleri.md` | **Yeni** — bayat ACTIVE mükerrer kontrolü, otopilot EXECUTED eksikliği, elle uygulamada bayat fiyat, `PYTHONPATH=.` test notu, hot-reload boşluğu |
| 1 | `vault/02_Cekirdek_Moduller/Sinyal_Yasam_Dongusu_TTL.md` | **Yeni** — politika, ölçüm tablosu, neden kodları ve öncelik sırası, ayar alanları tablosu; `katman:: cekirdek`, `durum:: uygulandi`, `kaynak:: biquote_olcum_2026-11-24` |
| 2 | `vault/01_Mimari/Durum_Makinesi_FSM.md` | Sinyal katmanında `ACTIVE→EXPIRED` geçişi; tasarım ile uygulama arasındaki fark notu |
| 0 | `vault/01_Mimari/Dinamik_Konfigurasyon_ve_HotReload.md` | **Gerçeğe göre düzeltme** — `durum:: tasarim_uygulanmadi` alanı; "Uygulamadaki Gerçek Durum" başlığı: Observer, Fernet ve YAML senkronu yok; çalışan yol DB KV + motor alanı; maskeli sırların bozulma riski; `PUT /settings` motora aktarmıyor |
| 2 | `vault/01_Mimari/Dinamik_Konfigurasyon_ve_HotReload.md` | `signal_lifecycle_config` KV + `/signals/lifecycle/config` akışı |
| 3 | `vault/01_Mimari/Iletisim_ve_Port_Haritasi.md` | `GET /signals/lifecycle`, `signals_tick` WS olayı, `/signals` yeni alanları |
| 4 | `vault/04_Gelisme_ve_Hafiza/Canli_Kokpit_Islem_Karti_UI_Modernizasyonu.md` | Strateji paneli bölümü + sinyal kartı geri sayımı (ekran görüntüsü yoluyla) |
| 5 | `vault/01_Mimari/Ayarlar_ve_Entegrasyonlar_Mimarisi.md` | Bilgi Bankası'nın ayarlardan beslenen dinamik bölüm kalıbı |
| Her faz | `vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md` | `toplam_test:: N_passed` + modül listesi (`signal_lifecycle`) |
| İlk yeni not | `vault/00_Index.md` | 02 ve 04 bölümlerine wikilink'ler; 04'teki "44/44" metninin güncellenmesi; `updated:` alanı |

Her not "İlgili Notlar" bölümünde çift yönlü bağlanır (`Sinyal_Yasam_Dongusu_TTL` ↔ `Durum_Makinesi_FSM`, `Risk_ve_Yurutme_Motoru`, `CISD_Giris_Tetikleyicisi`).

---

## Faz 7 — Son Doğrulama
1. `PYTHONPATH=. .venv/bin/pytest tests -q` → beklenen ≈ 44 + ~30 yeni ≈ **74 passed** (gerçek sayı rapora yazılır).
2. Canlı duman testi: sunucu yeniden başlatılır → `GET /signals?status=ACTIVE` her kayıtta `expires_at` dolu; 20:29 kökenli eski sinyaller `EXPIRED/TTL_EXPIRED`. Strateji'den XAU TTL değiştirilir → yeni XAU sinyalinin `expires_at` değeri yeni süreye göre; Bilgi Bankası metni yeni değeri gösterir.
3. Ekran görüntüleri (gerçek tarayıcı) teslim edilir.
4. Commit/push **sadece kullanıcı onayıyla**.

---

## Dosya Özeti

| Dosya | İşlem |
|---|---|
| `src/execution/signal_lifecycle.py` | **Yeni** |
| `src/common/settings_schema.py` | `SignalLifecycleConfig` + validator (`AppSettings`'e eklenmez) |
| `src/storage/db_manager.py` | migration, mükerrer kontrolü düzeltmesi, expire/miss/stats |
| `src/execution/autopilot_engine.py` | süpürücü, EXECUTED, `allow_cache`, KV'den `signal_cfg` yükleme |
| `src/api/routes.py` | execute, `/signals` alanları, `/signals/lifecycle`, `/signals/lifecycle/config` GET/PUT, bilgi bankası bölümü |
| `src/api/main.py` | `signals_tick` WS yayını |
| `ui/index.html` | Strateji bölümü, sinyal kartı, bilgi bankası rozeti/bağlantısı |
| `tests/test_signal_lifecycle.py` | **Yeni** |
| `tests/test_storage.py`, `tests/test_new_endpoints.py`, `tests/test_config.py` | ek testler |
| `vault/…` | Faz 6 tablosu |

## Riskler
- **Repaint:** Biquote'un son mumu henüz oluşmakta olan mum. H1 tavanı etkisini sınırlar ama ortadan kaldırmaz (ayrı iş: skoru kapanmış mum üzerinden hesaplamak).
- **XAU/NAS 15 dk:** Sabit SL korundukça "hemen gir" anlamına gelir; elle kullanımda kartlar hızlı düşer. Bilgi Bankası'ndaki 7. kart bunu açıkça anlatır; kök çözüm D2.
- **Kullanıcı süreyi aşırı uzatırsa** (örn. 480 dk) bayat sinyal riski geri döner. Fiyat kayması ve SL/TP kontrolleri süreden bağımsız çalıştığı için güvenlik ağı korunur; UI'da TTL > 120 dk için sarı uyarı gösterilir.
- **Ölçüm örneklemi sınırlı** (H1 ~1 hafta, M15 ~2 gün). Bu yüzden değerler ayarlanabilir; "son 7 gün" şeridi gerçek sonuca göre ayar yapmayı sağlar.
- Canlı tick yokken (hafta sonu/kopukluk) sinyal sadece süreyle düşer — bilinçli tercih.

---

## Karar Tablosu

| # | Karar | Seçenekler | Öneri |
|---|---|---|---|
| D1 | Varsayılan TTL'ler | (a) ölçüme dayalı XAU/NAS 15, GBP/EUR 60, JPY 90 · (b) tek 60 · (c) 240 | **(a)** — Strateji'den değiştirilebilir |
| D2 | SL'yi ATR'ye bağlama | (a) ayrı plan · (b) bu plana dahil | **(a)** |
| D3 | Kayma eşiği ve yönü varsayılanı | 0.25R iki yön · 0.5R · sadece lehe | **0.25R, iki yön** (UI'dan değiştirilebilir) |
| D4 | Kurulum bozulunca düşürme | (a) 3 tarama, skor < 60 · (b) kapalı | **(a)** |
| D5 | Geçerli sinyali elle uygulama | (a) canlı fiyat + mutlak SL/TP · (b) canlı fiyat + SL/TP'yi R ile yeniden kur | **(a)** |
| D6 | Geçersiz sinyali elle uygulama varsayılanı | reject · warn | **reject** (UI'dan `warn` seçilebilir) |
| D7 | Canlı kalibrasyon (`?calibrate=true`) | (a) bu planda · (b) sonraya | **(b)** — önce "son 7 gün" gerçek istatistiği |
| D8 | Strateji bölümünün yeri | (a) sol sütun, Kasa'dan sonra · (b) ayrı tam genişlik kart | **(a)** — mevcut düzene uyumlu |
| D9 | Ayarların saklanacağı yer | (a) DB KV + ayrı uç nokta (çalışan yol) · (b) `AppSettings` / `/settings` | **(a)** — (b) motora aktarılmıyor ve maskeli sırları bozabilir |

## Kod İncelemesinde Görülen, Kapsam Dışı Bulgular (bilgi için; kasaya yazılır)
- `POST /control/pause` yalnızca `routes.is_bot_paused` bayrağını değiştiriyor; `main.py` arka plan döngüsü bu bayrağa bakmıyor → "Duraklat" otopilotu durdurmuyor.
- Strateji sekmesindeki "Strateji Yapılandırması (Canlı Hot-Reload)" formu motora etki etmiyor; `Min. Skor` ve `FVG ATR` alanları kaydedilmiyor bile (`saveStrategySettings`, `~1311`).
- `save_settings` TwelveData, Finnhub, Discord ve takvim anahtarlarının maskesini geri çözmüyor (veri bozulma riski).
- Kasadaki FSM notu 11 aşamalı akışı anlatıyor; `state_machine.py` hiçbir yerden çağrılmıyor.
