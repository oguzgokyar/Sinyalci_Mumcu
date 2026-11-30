---
title: Etkin Pariteler Kenar Çubuğu (Sidebar) & Kokpit 3'lü Analiz Grid'i
created: 2026-11-27
type: memory
tags: [ui, sidebar, kokpit, radar, responsive, tdd, mimari]
---

# Etkin Pariteler Kenar Çubuğu (Sidebar) & Kokpit 3'lü Analiz Grid'i

- durum:: tamamlandi
- katman:: UI & Web Kokpiti
- test_durumu:: 437_passed (+10 test, tests/test_ui_sidebar.py)

---

## 1. Problem ve Kullanıcı İhtiyacı
1. **Tek Noktadan Hızlı Parite Gezinimi:** Kullanıcı takipteki etkin paritelerin (EURUSD, XAUUSD, GBPUSD, USDJPY, NAS100) canlı fiyatlarını, yön/sinyal rozetlerini ve skorlarını tek bakışta görebileceği ince bir kenar çubuğu (sidebar) talep etti. Karta tıklandığında hangi sekmede olunursa olunsun doğrudan Canlı Kokpit'in o pariteye odaklanması istendi.
2. **Kasa / Kâr / Zarar Görünürlüğü:** Sanal kasa bakiyesi, günlük realize net kâr/zarar ve anlık yüzen (floating) PnL değerinin kenar çubuğunun en tepesinde sürekli göz önünde olması istendi.
3. **İşlemler Masasının Sadeleştirilmesi:** `tab-operations` sayfasındaki 5'li *"⚡ Fırsat Radarı & Canlı Teknik Puanlama"* kartları masayı kalabalıklaştırıyordu; bunların operasyon masasından kaldırılması talep edildi.
4. **Kokpit Analiz & SMC Seviye & Log Bütünlüğü:** Paritenin analiz sonuçlarının kokpitte zaman dilimi grafiğinin altına aktarılması, ayrıca `Aktif POI & FVG Havuzu` ve `Canlı Olay Logları` bloklarının da grafiğin altına alınarak bu 3 bölümün yan yana 3 kolonlu modern bir grid olarak sunulması istendi.

---

## 2. Mimari Çözüm ve Yapılan Değişiklikler

### A. Sağ Kenar Çubuğu (Sidebar - `#sidebar-watchlist`)
- **Masaüstü Yerleşim:** Sayfanın SAĞ tarafında (`order-first md:order-last`), 208px (`w-56`), `md:sticky md:top-4`, `bg-dark-900 border-gray-800`.
- **En Üst: Kasa / Kâr / Zarar Kartı (`#sidebar-wallet-card`):**
  - `#sb-balance`: Bakiye (örn. `$45,134.52`).
  - `#sb-daily-pnl`: Günlük realize net kâr/zarar (yeşil/kırmızı).
  - `#sb-floating-pnl`: Canlı açık işlemlerin yüzen PnL'i.
  - `#sb-circuit-badge`: Devre kesici durumu (NORMAL / KİLİTLİ).
  - `loadOperationsSummary()` ve WebSocket `positions_tick` ile anlık güncellenir.
- **Alt Bölüm: Etkin Parite Kartları (`#sidebar-symbol-cards`):**
  - Takip listesindeki her sembol için 2 satırlı, hiyerarşik kart:
    - **Üst Satır:** Solda Hisse/Parite Adı (daha büyük, belirgin, kalın beyaz `text-sm font-black text-white font-num`) + Sağda Güncel Fiyatı (`text-xs font-black font-num text-cyan-300`).
    - **Alt Satır:** Solda Setup/Yön Rozeti (`BUY`/`SELL`/`NÖTR`) + Sağda SMC Skoru (`65/100`) veya açık pozisyon varsa `İŞLEMDE` rozeti.
  - Tıklandığında `goToCockpitSymbol(symbol)` çalışarak kokpit sekmesini açar ve pariteye odaklanır.
- **Mobil Yerleşim:** Mobilde dikey alanı tıkamamak için header altında yatay kayan (`overflow-x-auto flex-row order-first`) kart şeridine dönüşür; sıfır gövde taşması (0 horizontal overflow) sağlar.

### B. İşlemler Masasının Sadeleştirilmesi
- `tab-operations` içindeki `#op-radar-grid` ve Fırsat Radarı başlığı tamamen kaldırıldı. İşlemler masası artık yalnızca Açık Sanal İşlemler ve Üretilen Sinyaller masalarına odaklanmaktadır.

### C. Canlı Kokpit: Grafiğin Altı 3'lü Modüler Grid
- Grafiğin yanındaki sütun yalnızca **Algoritmik Pozisyon & Kurulum** (`#active-position-card`) için ferah bir alana kavuşturuldu.
- Grafiğin altına 3 kolonlu responsive grid (`grid-cols-1 lg:grid-cols-3 gap-4`) eklendi:
  1. **1. Kolon (`#cockpit-radar-card`):** Seçili paritenin RSI (14), 10 EMA, 50 SMA, 14 ATR metrikleri, SMC Skoru (0-100), Setup rozeti, Strateji Karar Gerekçesi metni ve OB/FVG sayıları.
  2. **2. Kolon (`#cockpit-poi-card`):** Aktif POI & FVG Havuzu (`#poi-list`, `#poi-count`).
  3. **3. Kolon (`#cockpit-logs-card`):** Gerçek zamanlı WebSocket ve FSM sistem akışı (`#event-logs`).

---

## 3. Doğrulama ve Test Sonuçları
- **TDD:** `tests/test_ui_sidebar.py` yazılarak 10 test ile DOM elementleri, JS binding'leri, operasyon masasından radarın kaldırılması, eski header sembol butonlarının temizlenmesi, logodan 12-72h Swing Algo rozetinin kaldırılması, işlem kartı başlık temizliği ve akordiyon ID'lerinin korunumu güvenceye alındı.
- **Süit:** `PYTHONPATH=. .venv/bin/pytest tests -q` -> **437 passed** (0 regresyon).
- **Görsel Doğrulama (CDP Headless Chromium):**
  - Masaüstü (1440x900): `scrollWidth == clientWidth == 1425px` (0 taşma).
  - Mobil (390x844): `scrollWidth == clientWidth == 390px` (0 taşma, yatay kaydırma peek affordance kusursuz).
  - Tıklama: `sb-card-XAUUSD` tıklandığında anında kokpite geçiş ve grafik/metrik senkronizasyonu doğrulandı.
  - Konsol: Sıfır JavaScript hatası (Zero console errors).
- **30.11 Güncellemesi (İlk Ziyaret Varsayılanı):** `ui/index.html` açılış akışı `async function startApp()` içine alınarak `await loadWatchlistCheckboxes()` sonrası `currentSymbol = currentWatchlist[0]` ataması `initChart()` ve `fetchLiveMarketData(true)` öncesine çekildi; böylece Canlı Kokpit ilk ziyarette sabit `EURUSD` yerine etkin paritelerin en başındaki hisseyle açılır (`tests/test_ui_sidebar.py::test_cockpit_defaults_to_first_active_watchlist_symbol`, toplam 484 passed).
- **30.11 Güncellemesi (Kokpit & İşlemler Açık Emirler Tam Yükseklik):** Kokpit `Algoritmik Pozisyon & Kurulum` kartı altındaki alt bilgi alanı (`Otopilot SL/TP1 infaz takibi aktif` / `Altın: 100oz • FX: 100k`) ve `justify-between` kaldırılarak yukarıdan aşağı yalnızca etkin emirler gösterildi; İşlemler sekmesindeki `#op-positions-container` üzerinden `overflow-y-auto max-h-[380px]` kaldırılarak scroll olmadan tam yükseklikte listeleme sağlandı (`tests/test_ui_sidebar.py::test_cockpit_and_operations_positions_full_height_without_footer_or_scroll`, toplam 485 passed).
- **30.11 Güncellemesi (Sağ Pozisyon Kolonu + Karar Zinciri Kartı + POI Alt Satır):** `ScreenerCandidate.score_breakdown` (`score_bars()` içinde 6 bölüm puanı) eklendi; `#tab-cockpit` sağ kolonu `#cockpit-positions-panel` olarak altında hiçbir kart olmadan yalnızca etkin emirlere ayrıldı, sol `lg:col-span-2` altına 2x2 grid ile üstte `Teknik Analiz & Fırsat Radarı` + `Karar Zinciri Puanlama` (`#cockpit-chain-card`), altta `Aktif POI & FVG Havuzu` + `Canlı Olay Logları` yerleştirildi (`487 passed`).
