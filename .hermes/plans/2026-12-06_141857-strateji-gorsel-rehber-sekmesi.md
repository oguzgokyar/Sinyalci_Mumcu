# Strateji Sayfası — "Özet" ve "Grafik" Alt Sekmeleri Planı (rev 2)

**Tarih:** 2026-12-06  
**Revizyon:** rev 2 — Kullanıcı kararıyla alt sekme adları **`Özet`** (mevcut Strateji içeriği) ve **`Grafik`** (yeni görsel rehber) olarak kesinleştirildi; sayı kaynağı `/api/v1/strategy/pipeline` (`params`) olarak onaylandı.  
**Durum:** Uygulama onayı bekliyor ("başla" ile uygulanır)  
**Kapsam:** `#tab-strategy` içine **`Özet`** ve **`Grafik`** alt sekmelerinin eklenmesi (`ui/strategy_guide.js` + `AutopilotEngine.chain_params()` ek alanları)

---

## 1. Mevcut Durum ve Doğrulanmış Bağlam

- **Strateji Sekmesi (`ui/index.html:583-947`, `ui/strategy.js`):** Şu anda tek görünümden oluşuyor:
  - Üstte karar zinciri kutuları (`#strat-chain`, `#strat-chain-stages`), altında sembol durumu (`#strat-symbols`), günlük huni (`#strat-funnel`), son kararlar (`#strat-recent`), değişiklik günlüğü (`#strat-changes`) ve en altta 6 adet sıcak ayar akordiyonu (`#strat-acc-wallet` … `#strat-acc-chart`).
  - `switchTab('strategy')` (`ui/index.html:1501-1506`) açılışta `loadStrategyPipeline()` çağırıyor (`GET /api/v1/strategy/pipeline`).
- **Kokpit Alt Sekme Deseni (`ui/index.html:198-206`, `ui/cockpit_analytics.js:16-45`):** Alt sekmeler `#...-subtabs` çubuğu + `switch...Subtab(...)` + `#...-subtab-<ad>` konteynerleri ve `hidden` sınıfı ile yönetiliyor.
- **Karar Parametreleri (`src/execution/autopilot_engine.py:1007-1033`, `src/smc/sweep_reversal.py:10-20`, `src/execution/screener_engine.py:20`):**
  - `AutopilotEngine.chain_params()` hâlihazırda `strategy_core`, `entry_mode`, `sl_mode`, `lot_mode`, `r_min_atr`, `r_max_atr`, `tp_r`, `min_signal_score`, `max_open_positions`, `cooldown_min`, `risk_pct`, `daily_dd_limit_pct` değerlerini döndürüyor.
  - Ancak `swing_k` (`2`), `sweep_lookback_bars` (`36`), `choch_window_bars` (`8`), `max_setup_age_h1` (`12`), `fvg_min_gap_atr` (`0.3`), `sl_buffer_atr` (`0.25`), `SWEEP_WEIGHTS` (`40/20/25`), `MAX_FEED_DRIFT_ATR` (`0.25`), `BAR_GRACE` (`3 dk`), haber karartma dakikaları (`45/15`), rollover etiketi ve aktif izleme listesi `chain_params()` içinde yer almıyor.
- **Açıklanabilir Strateji Sayfası Kuralı (Invariant):** Strateji sayfasında gösterilen tüm kural ve sayılar el yazması sabit metin yerine doğrudan karar kodundan (`GET /api/v1/strategy/pipeline` → `params`) okunmalıdır.
- **Çalışma Ağacı Notu:** `ui/index.html` üzerinde başka bir oturuma ait 8 satırlık `autoScale: true` farkı var; uygulama sırasında `ui/index.html` üzerine kör kopya yapılmayacak, yalnızca hedefli `patch` uygulanacak.

---

## 2. Hedeflenen Tasarım ve Adımlar

### Adım 1 — `AutopilotEngine.chain_params()` Genişletmesi (Salt Eklemeli)
- **Dosya:** `src/execution/autopilot_engine.py` (`chain_params()`, ~satır 1007)
- Mevcut hiçbir anahtarı değiştirmeden veya silmeden 4 yeni alan eklenir:
  - `sweep_params`: `sweep_reversal.Params(r_min_atr=..., r_max_atr=...)` içinden `swing_k`, `sweep_lookback_bars`, `choch_window_bars`, `max_setup_age_h1`, `fvg_min_gap_atr`, `sl_buffer_atr`, `atr_period`, `min_bars`
  - `sweep_weights`: `dict(SWEEP_WEIGHTS)` (`{"sweep_choch": 40, "confirm": 20, "r_band": 25}`)
  - `shields`: `feed_drift_atr` (`MAX_FEED_DRIFT_ATR`), `bar_grace_min` (`int(BAR_GRACE.total_seconds() // 60)`), `news_before_min` / `news_after_min` (`self.news_guard.blackout_before` / `blackout_after`), `rollover_label` (`market_calendar.ROLLOVER_LABEL[self.calendar_cfg.rollover_mode]`), `calendar_enabled`, `block_holidays`, `block_closed_sessions`, `block_weekly_open`, `day_boundary`
  - `watchlist`: `list(self.get_watchlist())`
- `src/api/routes.py` içindeki `/api/v1/strategy/pipeline` bu `params` sözlüğünü doğrudan döndürdüğü için yeni endpoint gerekmez.

### Adım 2 — `#tab-strategy` Alt Sekme Çubuğu (`ui/index.html`)
- `#tab-strategy` içine, en üste `#strategy-subtabs` çubuğu eklenir:
  - `#strat-subtab-btn-summary` (**`Özet`** — varsayılan aktif)
  - `#strat-subtab-btn-guide` (**`Grafik`**)
- Mevcut tüm Strateji içeriği (`#strat-chain`, sembol/huni/son kararlar/günlük ve Zincir Ayarları akordiyonları) `<div id="strat-subtab-summary" class="space-y-4">...</div>` içine alınır; mevcut hiçbir ID (`NEW_IDS`, `REQUIRED_STRATEGY_IDS`, `STRATEGY_ACCORDION_SECTIONS`) değiştirilmez.
- Altına `<div id="strat-subtab-guide" class="hidden space-y-4"></div>` konteyneri eklenir (içeriğini `ui/strategy_guide.js` üretir).
- `<script src="/static/strategy_guide.js"></script>` etiketi `strategy.js` sonrasına eklenir.
- `<div` ve `</div>` sayılarının eşitliği korunur.

### Adım 3 — Modüler Görsel Rehber (`ui/strategy_guide.js`)
- Yeni bağımsız modül: `ui/strategy_guide.js` (IIFE, `window.switchStrategySubtab` ve `window.renderStrategyGuide` dışa aktarır).
- **Alt Sekme Geçişi:** `switchStrategySubtab('summary' | 'guide')` ile **`Özet`** ve **`Grafik`** panelleri arasında geçiş yapılır; `Grafik` seçildiğinde son `/strategy/pipeline` verisiyle (yoksa varsayılan güvenli iskeletle) grafik ve kartlar çizilir.
- **Bileşenler (Uygulamanın `bg-dark-900` / `bg-dark-950` / `border-gray-800` Tailwind koyu temasıyla birebir uyumlu):**
  1. **Üst Özet & Yön Seçici:** Aktif çekirdek (`Sweep+CHoCH`), zaman dilimi (`H1`), izleme listesi pariteleri (`params.watchlist`), giriş eşiği (`params.min_signal_score/100`) ve `Alış (BULL)` / `Satış (BEAR)` geçiş butonları.
  2. **1. Kurulum Anatomisi (Etkileşimli SVG Mum Grafiği):**
     - `Alış (BULL)` ve `Satış (BEAR)` modlarında temiz hizalanmış 15 mumluk SVG diyagramı:
       - Eski `Swing Dip / Tepe` (`≤ swing_lookback_bars` mum)
       - `1. SWEEP` (fitil ile likidite süpürme + içeride kapanış)
       - `2. CHoCH Kapanışı` (`≤ choch_window_bars` mum içinde gövde kırılımı)
       - `3. FVG` (`≥ fvg_min_gap_atr × ATR`)
       - `4. GİRİŞ` (`entry_mode`: Canlı Mid)
       - `SL = Fitil ± sl_buffer_atr × ATR` (`r_min_atr–r_max_atr ATR` bandı, `−1R` bölgesi)
       - `5. TP1 = 1:tp_r R` tam kapanış (`+2R` bölgesi)
  3. **2. Puanlama Modeli Çubuğu:** `params.sweep_weights` (`+40 / +20 / +25 = 85/100`, eşik `≥ 75`) + `EMA(10) / SMA(50) / RSI(14) / HMM` bilgisinin karara katılmadığı notu.
  4. **3. Gösterge & Risk Değerleri** + **4. İşlem Kesen Kalkanlar** (tüm sayılar `params` üzerinden canlı okunur).
  5. **5. 5 Adımlı Emir Açılış Akışı** (18 sn döngü · 2 sn SL/TP yönetimi).

### Adım 4 — `ui/strategy.js` Bağlantısı
- `loadStrategyPipeline()` içinde `renderChanges(d);` sonrasında yalnızca 1 satır kanca eklenir:
  `if (window.renderStrategyGuide) window.renderStrategyGuide(d);`
- Böylece hem Strateji sekmesi açılışında hem de 20 sn'lik yenilemede rehber canlı ayarlarla senkron kalır (ör. R bandı, cooldown veya haber dakikası değiştiğinde rehberdeki rakamlar da güncellenir).

---

## 3. Korumalı Yollar (Dokunulmayacaklar)

- `src/smc/sweep_reversal.py` (yalnızca `Params` salt okunur içe aktarılır)
- `src/execution/screener_engine.py` (yalnızca `SWEEP_WEIGHTS` salt okunur içe aktarılır)
- `AutopilotEngine` tarama, emir açma, SL/TP çıkış ve devre kesici mantığı
- `ui/signals/*`, `ui/cockpit_analytics.js`, `src/backtest/*`

---

## 4. TDD Testleri ve Kabul Kriterleri

### Eklenecek / Güncellenecek Testler
1. **`tests/test_decision_chain.py::test_chain_params_exposes_sweep_guide_fields`**
   - `AutopilotEngine.chain_params()` çıktısında `sweep_params`, `sweep_weights`, `shields`, `watchlist` alanlarının varlığını ve `swing_k=2`, `fvg_min_gap_atr=0.3`, `sweep_weights == {"sweep_choch": 40, "confirm": 20, "r_band": 25}`, `shields["feed_drift_atr"] == 0.25` değerlerini doğrular; mevcut testleri bozmaz.
2. **`tests/test_ui_strategy_page.py::test_strategy_subtabs_and_guide_module`**
   - `ui/index.html` içinde `#strategy-subtabs`, `#strat-subtab-btn-summary` (`Özet`), `#strat-subtab-btn-guide` (`Grafik`), `#strat-subtab-summary`, `#strat-subtab-guide`, `switchStrategySubtab`, `<script src="/static/strategy_guide.js"></script>` varlığını ve `test_div_balance` eşitliğini doğrular.
   - `ui/strategy_guide.js` içinde `switchStrategySubtab`, `renderStrategyGuide`, `esc(` kaçışlaması ve `BULL`/`BEAR` SVG çizim fonksiyonlarını doğrular.
   - `tests/test_ui_strategy_accordion.py` ve `tests/test_ui_sidebar.py` tüm ID ve sınır kontrolleriyle yeşil kalır.

### Doğrulama Kapıları
1. **JS Sözdizimi:** `node --check ui/strategy.js ui/strategy_guide.js` → çıkış kodu `0`.
2. **Pytest Tam Paket:** `env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests -q` → tüm mevcut + yeni testler PASS.
3. **Canlı Doğrulama (Uygulama & Deploy sonrası):**
   - `uvicorn` yeniden başlatılıp `/api/v1/strategy/pipeline` yanıtı curl ile kontrol edilir.
   - Headless Chromium CDP ile masaüstü (`1280×900`) ve mobil (`390×844`) ekranlarda `Strateji` → `Grafik` sekmesine geçilir; `BULL` ve `BEAR` görünümlerinin sıfır JS hatası ve sıfır yatay taşma (`scrollWidth <= clientWidth`) ürettiği `vision_analyze` ile görsel olarak doğrulanır.
4. **Vault Senkronizasyonu:** `vault/02_Cekirdek_Moduller/Karar_Zinciri_ve_Strateji_Sayfasi.md`, `vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md` ve `vault/00_Index.md` güncellenir.

---

## 5. Onaylanan Kararlar Tablosu

| Karar | Seçilen Uygulama | Durum |
|---|---|---|
| **D1. Konum** | `#tab-strategy` içi 2 alt sekme: **`Özet`** (mevcut Strateji içeriği) ve **`Grafik`** (yeni görsel rehber) | **Onaylandı** |
| **D2. Sayı Kaynağı** | `GET /api/v1/strategy/pipeline` (`params`) üzerinden canlı okuma | **Onaylandı** |
| **D3. Ön Uç Mimarisi** | Ayrı `ui/strategy_guide.js` modülü (`node --check` ile izole doğrulama) | **Önerilen varsayılan** |

---

## 6. Uygulama Sırası

1. `tests/test_decision_chain.py` + `src/execution/autopilot_engine.py` (`chain_params` ek alanları) → pytest
2. `tests/test_ui_strategy_page.py` + `ui/index.html` (`#strategy-subtabs`) + `ui/strategy_guide.js` + `ui/strategy.js` → `node --check` + UI pytest
3. Tam test paketi + servis yenileme + Chromium desktop/mobil görsel doğrulama + Vault güncellemesi
