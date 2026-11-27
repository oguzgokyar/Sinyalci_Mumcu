# Zaman ve Takvim Kurallarının Tekilleştirilmesi — Geliştirme Planı (rev2)

> **rev2 (27.11 22:30):** Kullanıcı "diğer geliştirmelere devam et" dedi; D1–D6 önerilen varsayılanlarla uygulanıyor (hiçbiri işlem açma davranışını değiştirmiyor). C1 öncülü **yanlıştı**: `config/config.yaml` canlıda okunuyor (`routes.py:30` `load_app_config()` → DB yolları `storage.*` ve `/api/v1/strategy` `guards`). Önceki arama yanlış adla (`load_config(`) yapılmıştı. T5 revize edildi: dosya silinmez, yalnızca `GuardsConfig` içindeki ölü zaman alanları temizlenir ve `/strategy` `guards` canlı değerlerden üretilir. Haber dakikaları da iki yerde duruyor (`GuardsConfig` + `ShieldsConfig`); kaynak Ayarlar sayfasının yazdığı `ShieldsConfig` olur.
> Durum: **tamamlandı** (27.11 22:45): T1–T7 commit'lendi (`bb03089` → `d6e8fef` + vault), 418 test, eski/yeni kod parite koşusu eşit, canlıya alındı. Not: Kasım için HistData yok; Dukascopy yalnızca `--start 2026-11` (Kasım + son 9 gün) ile çalışıyor.
> Esas: çalışan kaynak kod (27.11.2026 22:10 UTC, canlı uvicorn pid 2589069, HEAD `cf657e2`). Commit mesajları ve vault notları yalnızca ipucu olarak kullanıldı; her öncül aşağıda **[kod]** etiketiyle doğrulandı.
> Önceki plan: `2026-11-27_200000-tatil-kalkani.md` (rev2). Bu plan onun T1–T5 çıktısını korur ve mükerrer kuralları temizler.

**Hedef:** "Ne zaman yeni işlem açılmaz?" sorusunun cevabı tek modülde, tek ayar deposunda ve tek ekranda olsun. Canlı motor, kokpit rozeti, backtest ve Bilgi Bankası aynı fonksiyondan beslensin. Hiçbir ayar "görünüp de çalışmayan" durumda kalmasın.

**Mimari:** Saf modül `src/common/market_calendar.py` tek kaynak olur. Ayarlar tek depoda tutulur: `MarketCalendarGuardConfig` → KV `market_calendar_guard`, yükleyici `AutopilotEngine._load_config`, yazıcı `save_market_calendar_config`. Projedeki canlı ayar kalıbı budur. Eski ve bağlanmamış alanlar kaldırılır ya da bu modele taşınır.

---

## 0. Yapıldı (27.11 22:05 UTC): kalkan canlıda aktif

`PUT /api/v1/operations/market-calendar` ile şu ayar yazıldı:

```json
{"enabled":true,"block_holidays":true,"block_closed_sessions":true,"rollover_ny_time":false,
 "block_early_close":false,"block_year_end":false,"block_weekly_open":false,"use_ff_holidays":true}
```

Doğrulama:
- KV satırı `data/sinyalci.db` içinde salt okunur sorguyla görüldü.
- `/bt/live-flags` → `enabled: true`.
- `/operations/market-calendar` → 5 sembol `MARKET_CLOSED · Hafta sonu` (Cuma 17:00 NY sonrası, doğru).
- `/knowledge` içinde `market_calendar` bölümü görünüyor (sunucu yeniden başlatıldı).

Mükerrerlik bilerek önlendi: `rollover_ny_time=false`. Canlıda çalışan tek rollover kuralı eski UTC penceresi olarak kaldı (`autopilot_engine.py:808`).

Sıradaki tatiller: 25.12 (tümü), 28.12 GBP, 31.12 JPY, 01.01 (tümü).

---

## 1. Mevcut durum: koddan doğrulanan envanter

| # | Kural | Tanım yeri [kod] | Okuyan [kod] | Durum |
|---|---|---|---|---|
| R1 | Rollover 20:50–21:15 UTC | `src/ingestion/live_feed.py:31` `is_in_rollover_window` | `autopilot_engine.py:240,808` (giriş), `live_feed.py:337,382` (kokpit rozeti `guards.swap_rollover`), `backtest/runner.py:153` | **çalışıyor**. Engel kaydı yok (sessiz `continue`), yaz saatinden habersiz |
| R2 | Rollover 20:45–22:15 UTC | `src/execution/risk_manager.py:60` `RiskManager.is_rollover_window` | yalnızca testler | ölü kod |
| R3 | Rollover 20:45 / 22:15 ayarı | `settings_schema.py:97-98` `ShieldsConfig.rollover_*_utc`, `config/app_settings.json` | **hiçbir kod okumuyor** | ölü ayar |
| R4 | Rollover 16:50–17:15 NY | `market_calendar.py` `in_rollover_ny` + `rollover_ny_time` | `market_calendar.evaluate` | kapalı (E18 belirsiz) |
| R5 | Metin "Rollover 20:45–22:15 UTC" | `routes.py:706-708` (Bilgi Bankası), `ui/index.html:149` ("Sonraki Rollover: 20:45 UTC", sabit) | — | kodla uyuşmuyor |
| F1 | Cuma 20:00 UTC hafta sonu kesimi | `risk_manager.py:92` `is_friday_weekend_close`, `ShieldsConfig.friday_close_hour_utc`, `config.yaml:25` | hiçbir kod | ölü. Ayarlar sayfasında **yok**, yalnızca dosya ve şemada |
| F2 | Hafta sonu kapalı (Cuma 17:00 NY →) | `market_calendar.market_closed` | `evaluate` | **çalışıyor** (§0) |
| W1 | Çarşamba ≥17:00 UTC XAU long yok | `risk_manager.py:71`, `ShieldsConfig.wednesday_gold_long_cutoff_hour_utc` | hiçbir kod | ölü. Bilgi Bankası (`routes.py:708`) ve vault `Haber_Kalkani_ve_Swap_Yonetimi.md §3` uygulanıyor diyor → **yanlış bilgi** |
| N1 | Haber karartması 45/15 dk | `NewsGuard.__init__` varsayılanları (`news_guard.py:50`), `NewsService` içinde `NewsGuard()` | canlı | çalışıyor, ama **ayardan okumuyor** |
| N2 | Haber karartması dakika ayarı | `ShieldsConfig.news_blackout_*`, Ayarlar sayfası `set-news-before/after` (`index.html:1875,1909`) | hiçbir kod | ölü ayar, **ekranda düzenlenebilir görünüyor** |
| C1 | `AppConfig` / `config/config.yaml` `guards` | `src/common/config.py:25-31` `GuardsConfig` | `routes.py:30,63` `/api/v1/strategy` (yalnızca gösterim) | dosya **canlı** (DB yolları); `guards` zaman alanları yanlış değer yayınlıyor, haber dakikaları `ShieldsConfig` ile mükerrer |
| K1 | Killzone | `live_feed.check_ict_killzone` | yalnızca olasılık bonusu (`setup_scorer.py:51`) | giriş kapısı değil, kapsam dışı |

Swap maliyeti `calculate_trade_metrics` ve backtestte modellenmiyor [kod: `grep swap src/execution` yalnızca `risk_manager` docstring'ini buluyor]. Bu yüzden W1'in faydası bugün ölçülemez.

Kalkanın engelleri `run_cycle` sonucundaki `blocked[]` alanında dönüyor ve karar günlüğüne yazılıyor (`autopilot_engine.py:716`). Kokpitte ise yalnızca haber karartması gösteriliyor (`index.html:3175`); takvim engeli görünmüyor.

---

## 2. Hedef yapı

- **Tek fonksiyon:** `market_calendar.evaluate(symbol, dt, cfg, extra, direction=None) -> Block|None`. Bütün zaman kuralları burada:
  - `MARKET_CLOSED`
  - `HOLIDAY*`
  - `ROLLOVER` (tek tanım, mod: `utc_fixed` | `ny`)
  - `WEEKLY_OPEN`
  - (karara bağlı) `PRE_WEEKEND`, `WED_XAU_LONG`
- **Rollover her zaman açık.** Bugünkü davranış korunur: kalkan kapalıyken de rollover engeli çalışır. Engel artık `blocked[]` içine `ROLLOVER` nedeniyle yazılır.
- **Tek ayar deposu:** KV `market_calendar_guard`. `ShieldsConfig` içinde yalnızca haber dakikaları ve Telegram kalır.
- **Tek ekran:**
  - Strateji sekmesi "6. Piyasa Takvimi Kalkanı" kuralları yönetir.
  - Kokpitteki "Piyasa Kalkanları" kartı aynı API'den okur (rollover rozeti, takvim rozeti, gerçek "sonraki rollover" saati).
  - Yeni kart eklenmez.
- **Tek metin kaynağı:** Bilgi Bankası maddeleri koddan üretilir (`build_knowledge_section`). Elle yazılmış rollover ve Çarşamba maddesi kaldırılır.

---

## 3. Görevler (TDD; her görev ayrı commit)

### T1: Rollover tek tanım
- **Test** (`tests/test_market_calendar.py`):
  - `test_rollover_utc_fixed_matches_legacy_window`: 20:49 → yok, 20:50 → var, 21:15 → var, 21:16 → yok. Bu, `live_feed.py:31` ile birebir aynı sınırlar.
  - `test_rollover_mode_ny`: yaz 20:55 UTC var, kış 21:55 UTC var.
  - `test_evaluate_rollover_active_even_when_guard_disabled`: `enabled=False` iken 20:55 UTC → `ROLLOVER`. Diğer kurallar None.
- **Kod:**
  - `market_calendar.in_rollover(dt, mode)` eklenir.
  - `live_feed.is_in_rollover_window` buna delege eder. İmza korunur, çünkü testler `ape.is_in_rollover_window`'u monkeypatch ediyor (`tests/conftest.py:58`).
  - `MarketCalendarGuardConfig.rollover_ny_time: bool` yerine `rollover_mode: Literal["utc_fixed","ny"] = "utc_fixed"` gelir. KV göçü: eski `rollover_ny_time=true` → `"ny"`.
- **Silinecekler:** `RiskManager.is_rollover_window` (R2) ve `ShieldsConfig.rollover_*_utc` (R3). Eski JSON anahtarları pydantic tarafından yok sayılır; `test_settings_*` ile doğrulanacak.

### T2: Otopilotta tek kapı
- **Test** (`tests/test_market_calendar_guard.py`):
  - `test_rollover_block_is_reported`: `blocked[0].reason == "ROLLOVER"`.
  - `test_guard_disabled_only_rollover_applies`
- **Kod:**
  - `autopilot_engine.py:796-809` arasındaki iki adım (calendar + legacy rollover) tek `calendar_block` çağrısına iner.
  - `rollover_fn` enjeksiyonu test ve backtest uyumu için kalır; `evaluate` onu kullanır.
  - Backtest `runner.py:153` aynı yolu kullanır.
- **Kabul:** kalkan kapalıyken eski testlerin tamamı değişmeden geçer (403). E18 yeniden koşulduğunda A kolu bugünkü koşuyla aynı işlem kümesini üretir (`trades_hash` eşit).

### T3: Eski Cuma / Çarşamba kuralları (karar D2/D3'e göre)
- **Öneri (D2 = kaldır):** `is_friday_weekend_close` ve `friday_close_hour_utc` silinir. Hafta sonu kesimini `MARKET_CLOSED` karşılıyor. "Cuma ≥15:00 NY" penceresi taramada nötr çıktı (n=65, +0,003R, p=0,78).
- **Öneri (D3 = kaldır + metni düzelt):** `is_wednesday_gold_blocked` ve `wednesday_gold_long_cutoff_hour_utc` silinir. Swap modellenmediği için fayda ölçülemiyor. Backlog: "swap maliyet modeli → sonra W1'i E-kodu ile ölç".
- **Alternatif (D3 = taşı):** `evaluate(..., direction)` içinde `block_wed_xau_long` bayrağı (varsayılan kapalı) + katalog E19. Ölçüm, swap modeli gelene kadar anlamsız.
- **Test:**
  - `tests/test_risk_manager.py` güncellenir: silinen metotların testleri kaldırılır, `calculate_lot_size` testleri kalır.
  - `test_settings_schema_has_no_dead_time_fields`: `ShieldsConfig` alanları yalnızca haber + Telegram.

### T4: Haber dakikaları gerçekten uygulansın (N1/N2)
- **Test** (`tests/test_news_service.py`): `test_blackout_minutes_from_settings`. Ayarda before=60 → olaydan 50 dk önce karartma aktif.
- **Kod:**
  - `NewsService` kurulurken `SettingsManager` içindeki `shields.news_blackout_*` değerlerini `NewsGuard(...)` içine verir.
  - `PUT /settings` sonrası `news_service.guard.blackout_before/after` güncellenir.
  - Backtest `HistoricalNews` RunSpec'teki değeri kullanır (varsayılan 45/15, bugünkü davranış).

### T5: `config.yaml` guards mükerrerliği (C1, rev2)
- `GuardsConfig` ve `config.yaml` `guards:` bölümü kaldırılır. `storage`, `risk` ve `instruments` kalır.
- `/api/v1/strategy` `guards` alanı canlı kaynaklardan üretilir: haber dakikaları (`ShieldsConfig`) + `market_calendar_guard`.
- `tests/test_config.py` haber dakikası beklentileri `/strategy` testine taşınır.

### T6: Kokpit ve Bilgi Bankası tek kaynaktan
- **Test** (`tests/test_market_calendar_api.py`, `tests/test_ui_*`):
  - `/operations/market-calendar` yanıtına `next_rollover_utc` eklenir.
  - `index.html:149` sabit "20:45 UTC" yerine `id="next-rollover"` gelir; UI testi id'yi sabitler.
  - Bilgi Bankası `risk_discipline` içinden elle yazılmış "Gece Rollover & Çarşamba 3x Swap Kalkanı" maddesi (`routes.py:705-709`) kaldırılır. Rollover maddesi `market_calendar` bölümünde koddan üretilir.
  - Test: `/knowledge` çıktısında "20:45" ve "Çarşamba 17:00" geçmez.
- **Kokpit:** "Piyasa Kalkanları" kartına üçüncü rozet eklenir: `Takvim: Açık | Tatil | Kapalı seans` (birincil sembol). Kaynak `/operations/market-calendar.now`. Yeni kart açılmaz.

### T7: Kayıtlar (kod bittikten sonra)
- `vault/03_AI_ve_Filtreler/Haber_Kalkani_ve_Swap_Yonetimi.md`: rollover ve Çarşamba bölümleri koda göre yeniden yazılır.
- `vault/01_Mimari/Ayarlar_ve_Entegrasyonlar_Mimarisi.md:115,439`: Cuma ayarı satırları kaldırılır.
- `vault/02_Cekirdek_Moduller/Risk_ve_Yurutme_Motoru.md` §6: "aktif" durumu ve envanter tablosu güncellenir.
- `Uygulama_Fazi_ve_Test_Raporu.md`: test sayısı güncellenir.
- Skill `sinyalci-mumcu-workflow`: Triage bölümündeki rollover satırı güncellenir.

---

## 4. Doğrulama
1. `PYTHONPATH=. .venv/bin/pytest tests -q`: tümü yeşil (başlangıç 403).
2. E18 yeniden koşulur (hızlı mod). A kolunun `trades_hash` değeri run 8 ile eşit olmalı; bu, davranışın korunduğunun kanıtı.
3. Sunucu PID ile yeniden başlatılır. Kontroller:
   - `GET /operations/market-calendar`: `config.rollover_mode == "utc_fixed"`, `enabled == true` (KV göçü sonrası §0 ayarı korunmuş).
   - `POST /autopilot/scan-now`: hata yok.
   - `grep id="next-rollover"` servis edilen HTML'de var.
4. Pazar 22:00 UTC (FX açılışı) sonrası ilk taramalarda `blocked[]` içinde `MARKET_CLOSED` beklenmez; XAU/NAS için 23:00 UTC'ye kadar beklenir. Karar günlüğünden kontrol edilir.

## 5. Kararlar

| # | Karar | Öneri | Gerekçe |
|---|---|---|---|
| D1 | Rollover modu | **`utc_fixed`** (bugünkü pencere) | E18 NY penceresini desteklemedi (Δ −0,003R, düşüş kötüleşti) |
| D2 | Cuma 20:00 UTC kesimi | **kaldır** | `MARKET_CLOSED` karşılıyor; Cuma geç saat penceresi nötr |
| D3 | Çarşamba XAU long yasağı | **kaldır + Bilgi Bankası/vault düzelt**; swap modeli backlog'a | Swap modellenmeden ölçülemez; şu an yanlış bilgi veriyor |
| D4 | Haber dakika ayarları | **bağla** (T4) | Ekranda düzenlenebilir ama etkisiz; değerler varsayılanla aynı olduğu için davranış değişmez |
| D5 | `config.yaml` `guards` | **guards bölümünü kaldır**, dosya kalır (rev2) | Dosya DB yolu için canlı; guards bölümü yanlış/mükerrer |
| D6 | Kokpit | **mevcut karta rozet ekle** | Yeni kart = yeni mükerrer görünüm |

**Süre:** ≈ 3–4 saat (T1–T7). Canlı davranış değişikliği yalnızca T4'te (ayar uygulanması) ve T2'deki engel raporlamasında; işlem açma kuralları değişmez.

## Sonraki fazlar (kapsam dışı)
- Swap maliyet modeli (backtest + paper PnL) → W1 ölçümü.
- Gözlem modu: kalkan "engellerdim" kaydı. 25.12 / 01.01 / 19.01 sonrası gerçek veriyle E14 tekrar değerlendirmesi.
- Hafta sonu pozisyon taşıma politikası (açık pozisyonları Cuma kapatma): ayrı karar ve ölçüm.
