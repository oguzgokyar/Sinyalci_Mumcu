# Etkin Pariteler Kenar Çubuğu (Sidebar) & Kokpit 3'lü Analiz Grid Uygulama Planı (Rev 2)

> **Revizyon Notu (Rev 2):** Kullanıcının ek direktifleri doğrultusunda plan genişletildi:
> 1. Parite sidebar'ının en üstüne kompakt **Kasa / Kâr / Zarar & Yüzen PnL** kartı eklendi.
> 2. `İşlemler & Sinyaller` sekmesinden *"⚡ Fırsat Radarı & Canlı Teknik Puanlama"* kartları kaldırıldı.
> 3. Paritenin analiz sonuçları ve değerleri **Canlı Kokpit** sayfasına aktarıldı.
> 4. `Aktif POI & FVG Havuzu` ve `Canlı Olay Logları` blokları da zaman dilimi grafiğinin altına taşındı.
> 5. Zaman dilimi grafiğinin altına bu 3 bölüm **3 kolonlu responsive bir Grid** (`grid-cols-1 lg:grid-cols-3`) olarak yerleştirildi.
> **Yetki/Protokol:** `sinyalci-mumcu-workflow` onay kapısı uyarınca bu aşamada kod değiştirilmez; plan kaydedilir ve kullanıcının `"başla"` onayı beklenir.

---

## 1. Mevcut Durum Analizi (Kod Doğrulamalı)

| Alan | Mevcut Durum | İlgili Dosya & Satır |
| :--- | :--- | :--- |
| **Sayfa Düzeni (Layout)** | Header en üstte; ardından sekmeler (`tab-cockpit` ... `tab-btlab`) alt alta sıralanıyor. Herhangi bir parite sidebar'ı yok. | `ui/index.html:36-92` (Doğrulandı) |
| **Kasa & PnL Bilgisi** | Sadece `tab-operations` sayfasındaki 6'lı kart barında gösteriliyor. Canlı kokpitte veya genel ekranda bakiye ve anlık kâr/zarar özeti yer almıyor. | `ui/index.html:253-300` (Doğrulandı) |
| **Fırsat Radarı Kartları** | `tab-operations` içerisinde 5'li grid halinde (`#op-radar-grid`) gösteriliyor. Operasyon masasında gereksiz alan kaplıyor. | `ui/index.html:302-316` (Doğrulandı) |
| **Kokpit Grafik & Sağ Kolon** | Kokpitte 2 kolon grafik (`#chart-container`), 1 kolon ise hem Algoritmik Pozisyon (`#active-position-card`), hem `#poi-list` hem de `#event-logs`'u sıkışık biçimde barındırıyor. | `ui/index.html:156-222` (Doğrulandı) |
| **Radar Veri Akışı** | `loadRadarCards()` `/api/v1/screener/radar` endpoint'inden verileri çekiyor ancak doğrudan `op-radar-grid` içine basıyor; kokpitteki seçili sembole aktarılmıyor. | `ui/index.html:2292-2356` (Doğrulandı) |
| **Mevcut Test Durumu** | 427 testin tamamı geçiyor (TDD regresyon riski yok). | `tests/` süiti (Doğrulandı: 427 passed) |

---

## 2. Mimari ve Tasarım Yaklaşımı (Rev 2)

### 2.1. İnce Kenar Çubuğu (Parite Sidebar) & En Üst Kasa Kartı
- **Konum:** Sayfa düzeninde sol tarafta (veya kullanıcı tercihine göre sağda) 208px (`w-52`) ince ve minimalist sütun (`md:sticky md:top-4`).
- **En Üst: Kasa / Kâr / Zarar Kartı (`#sidebar-wallet-card`):**
  - **Sanal Kasa Bakiyesi:** `$50,000.00` (`#sb-balance`) — kalın `font-num text-sm text-gray-100`.
  - **Günlük Realize Net PnL:** `+$120.00` (yeşil) veya `-$50.00` (kırmızı) (`#sb-daily-pnl`).
  - **Canlı Yüzen (Floating) PnL:** Açık işlemlerin anlık kâr/zararı `+$25.50` (`#sb-floating-pnl`).
  - **Kasa Durumu:** Devre kesici kilitliyse kırmızı uyarı rozeti, normalse zümrüt yeşili mini gösterge.
  - Sayfa yüklendiğinde (`loadOperationsSummary`) ve WebSocket üzerinden her saniye gelen `positions_tick` ile sıfır gecikmeyle güncellenir.
- **Alt Kısım: Etkin Parite Kartları (`#sidebar-symbol-cards`):**
  - Watchlist'teki her parite için 2 satırlık kompakt kart:
    - **1. Satır:** Sembol Kodu (`EURUSD`, `XAUUSD`) + Anlık Yön Rozeti (`BUY`, `SELL`, `NÖTR`).
    - **2. Satır:** Canlı Fiyat (`1.09345`, `3654.06`) + Radar Skoru (`65/100`) veya açık işlem varsa yanıp sönen amber `İŞLEMDE` rozeti.
  - **Aktif Seçim Vurgusu:** Seçili parite sol kenardan mavi çizgi (`border-l-4 border-blue-500`) ve aydınlık zeminle (`bg-dark-800/90`) belirginleşir.
  - **Tıklama:** Tıklandığında `goToCockpitSymbol(symbol)` tetiklenir; hangi sekmede olunursa olunsun Canlı Kokpit'e geçer ve o paritenin grafiği ile analiz değerleri yüklenir.
- **Responsive:** Mobilde dikey alanı tıkamamak için header altında yatay kayan (`overflow-x-auto flex-row`) kart şeridine dönüşür.

### 2.2. İşlemler & Sinyaller Sayfasından Fırsat Radarının Kaldırılması
- `tab-operations` içindeki 5'li `#op-radar-grid` ve "⚡ Fırsat Radarı & Canlı Teknik Puanlama" başlığı tamamen kaldırılır.
- Operasyon masası sadece **Açık Sanal İşlemler Masası** ve **Üretilen Sinyaller Masası**'na odaklanarak sadeleşir, dikey alan tasarrufu sağlanır.

### 2.3. Canlı Kokpit: Grafiğin Altına 3'lü Analiz & SMC Grid'i
Kokpitte zaman dilimi grafiğinin (`#chart-container`) sağındaki sütun yalnızca **Algoritmik Pozisyon & Kurulum** (`#active-position-card`) için bırakılır. Açık pozisyon kartı ferah bir alanda net bir şekilde incelenir.

Grafiğin ve pozisyon kartının hemen altına ise tam genişlikte **3 Kolonlu Grid** (`grid grid-cols-1 lg:grid-cols-3 gap-4`) eklenir:

```
+---------------------------------------------------------------------------------------+
|                                CANLI KOKPİT EKRANI                                    |
| [Metrik Kartları: Canlı Fiyat | AI Rejim HMM | SMT Divergence | Piyasa Kalkanları]    |
+---------------------------------------------------------------------------------------+
| [Grafik Kutusu: Lightweight Chart Canvas (2 cols)]   | [Açık Pozisyon Kartı (1 col)]   |
+------------------------------------------------------+--------------------------------+
|                   ZAMAN DİLİMİ GRAFİĞİNİN ALTINDAKİ 3'LÜ GRİD                         |
+------------------------------+-------------------------------+------------------------+
| 1. PARİTE TEKNİK ANALİZ      | 2. AKTİF POI & FVG HAVUZU     | 3. CANLI OLAY LOGLARI  |
|    & FIRSAT RADARI DEĞERLERİ |                               |                        |
| • Setup: BUY/SELL/NÖTR       | • Toplam Seviye Sayısı        | • Sistem & Emir Logları|
| • SMC Skoru: 65/100          | • Extreme OB (MT) Seviyeleri  | • WebSocket & FSM      |
| • RSI: 54.42 | ATR: 17.92    | • FVG (CE %50) Seviyeleri     | • Gerçek zamanlı akış  |
| • 10 EMA | 50 SMA            | • Dinamik seviye listesi      | • 24 saatlik buffer    |
| • Gerekçe / Analiz Notu      |                               |                        |
+------------------------------+-------------------------------+------------------------+
```

1. **Kolon 1: Parite Teknik Analiz & Fırsat Radarı (`#cockpit-radar-card`):**
   - O an seçili olan paritenin (`currentSymbol`) screener radar sonuçları.
   - Setup yönü rozeti, SMC Skoru (0-100 progress çubuğu ile), RSI değeri, 10 EMA, 50 SMA ve 14 ATR mesafesi.
   - Algoritmanın karar gerekçesi (`cand.reason` — örn. *"Fiyat 50 SMA üstünde (Boğa Trendi); 10 EMA ortalamasına geri çekildi; Boğa FVG desteği mevcut"*).
   - Tespit edilen OB ve FVG sayıları, son tarama zaman damgası.
2. **Kolon 2: Aktif POI & FVG Havuzu (`#cockpit-poi-card`):**
   - Başlık: `Aktif POI & FVG Havuzu` + `#poi-count`.
   - Seviye listesi: `#poi-list` (mevcut `space-y-1.5 max-h-60 overflow-y-auto text-[11px] font-num`).
3. **Kolon 3: Canlı Olay Logları (`#cockpit-logs-card`):**
   - Başlık: `Canlı Olay Logları` + `● Aktif` nabız göstergesi.
   - Terminal log kutusu: `#event-logs` (mevcut `h-60 overflow-y-auto bg-dark-950 p-2.5 rounded border border-gray-800 text-[11px] font-num`).

---

## 3. Kararlar Tablosu (Decisions Table)

| Karar | Seçenekler | Tavsiye Edilen Varsayılan | Gerekçe |
| :--- | :--- | :--- | :--- |
| **1. Sidebar Konumu** | (A) Sol Kenar Çubuğu<br>(B) Sağ Kenar Çubuğu | **(A) Sol Kenar Çubuğu (İstenirse Sağ)** | Kullanıcı ilk mesajında *"Sol kenar çubuğu..."*, ikinci mesajında *"Sağ partite sidebar..."* ifadesini kullandı. Trading terminolojisinde sol sidebar genel standarttır; CSS flex düzeninde `order-first` veya `order-last` ile istenen tarafa anında alınabilir. |
| **2. Kasa Kartı Detay Düzeyi** | (A) Yalnızca Bakiye<br>(B) Bakiye + Günlük Net + Yüzen PnL + Devre Kesici Rozeti<br>(C) Kapsamlı 6'lı metrik | **(B) Bakiye + Günlük Net + Yüzen PnL + Devre Kesici** | Sidebar'ın minimalist doğasını bozmadan en kritik finansal risk durumunu tek bakışta sunar. |
| **3. Fırsat Radarı Taşınma Yöntemi** | (A) Sadece kokpitte seçili sembolü göster<br>(B) Kokpitte seçili sembolü göster + sidebar mini kartlarında tüm sembolleri özetle | **(B) Kokpitte detay + sidebar'da özet** | Böylece işlemler masasından kalkan radar verisi hiçbir yerde kaybolmaz; sidebar'da tüm paritelerin skoru görülürken, kokpitte seçili paritenin derin teknik analizi grafiğin altında incelenir. |
| **4. Grafiğin Altındaki Grid Düzeni** | (A) 3 Kolon Yan Yana (`grid-cols-1 lg:grid-cols-3`)<br>(B) 2 Kolon Üst Üste<br>(C) Sekmeli (Tabs) | **(A) 3 Kolon Yan Yana Grid** | Kullanıcının *"bu 3 bölümü grid olarak ekle"* talimatına birebir uygundur; ekran alanını dengeli ve simetrik doldurur. |
| **5. Mobil Davranış** | (A) Sidebar üstte yatay scroll, 3'lü grid alt alta dikey yığılma<br>(B) Sidebar çekmece | **(A) Yatay scroll sidebar + dikey 3'lü grid** | Mobilde hiçbir öğe taşmaz; pariteler üstte kaydırılır, kokpit ve altındaki 3 kart sırayla okunabilir. |

---

## 4. TDD Test Planı

Yeni test dosyası: `tests/test_ui_sidebar.py`

1. **`test_sidebar_and_wallet_card_present`**:
   - `ui/index.html` içinde `#sidebar-watchlist`, `#sidebar-symbol-cards`, `#sidebar-wallet-card`, `#sb-balance`, `#sb-daily-pnl`, `#sb-floating-pnl` ID'lerinin varlığını doğrular.
2. **`test_radar_removed_from_operations_and_moved_to_cockpit`**:
   - `tab-operations` içinde eski `#op-radar-grid` bulunmadığını (kaldırıldığını) doğrular.
   - `tab-cockpit` içinde zaman dilimi grafiği altında `#cockpit-radar-card` elementinin varlığını doğrular.
3. **`test_cockpit_three_column_grid_elements`**:
   - Grafiğin altında 3'lü grid konteynerinin (`grid-cols-1 lg:grid-cols-3` veya `md:grid-cols-3`) varlığını doğrular.
   - Bu grid içinde `#cockpit-radar-card`, `#cockpit-poi-card` (içinde `#poi-list`, `#poi-count`) ve `#cockpit-logs-card` (içinde `#event-logs`) bileşenlerinin eksiksiz yer aldığını doğrular.
4. **`test_sidebar_and_radar_javascript_bindings`**:
   - `renderSidebarWatchlist`, `updateSidebarActiveState`, `updateSidebarWalletCard`, `renderCockpitRadarAnalysis`, `goToCockpitSymbol` fonksiyonlarının tanımlı olduğunu doğrular.
5. **`test_existing_strategy_and_circuit_ids_strictly_preserved`**:
   - `tests/test_ui_strategy_accordion.py` içindeki tüm `REQUIRED_STRATEGY_IDS` ve `STRATEGY_ACCORDION_SECTIONS` ID'lerinin korunduğunu teyit eder.

---

## 5. Uygulama Adımları (Bite-Sized Tasks)

### Görev 1: TDD Test Dosyasının Hazırlanması
- **Dosya:** `tests/test_ui_sidebar.py`
- **İçerik:** Sidebar, Kasa Kartı, 3'lü Kokpit Grid'i ve Operasyonlar masasından radarın kaldırılmasını kontrol eden testler.
- **Doğrulama:** `PYTHONPATH=. .venv/bin/pytest tests/test_ui_sidebar.py -v` çalıştırılır ve FAIL olduğu görülür (RED).

### Görev 2: `ui/index.html` İskeletine Sidebar ve Kasa Kartının Eklenmesi
- **Dosya:** `ui/index.html:88-105`
- **İşlem:**
  - Header altına `flex flex-col md:flex-row gap-4 items-start` wrapper eklenir.
  - Sidebar (`<aside id="sidebar-watchlist" ...>`):
    - En Üst: `#sidebar-wallet-card` (Bakiye, Günlük Realize PnL, Yüzen PnL).
    - Alt: `#sidebar-symbol-cards` (Etkin parite kartları listesi).
  - Sağ tarafa `<main class="flex-1 min-w-0 w-full space-y-4">` açılarak sekmeler içine taşınır.

### Görev 3: İşlemler Sayfasından Fırsat Radarının Kaldırılması
- **Dosya:** `ui/index.html:302-316`
- **İşlem:** `tab-operations` içindeki "⚡ Fırsat Radarı & Canlı Teknik Puanlama" başlığı ve `#op-radar-grid` kaldırılır.

### Görev 4: Kokpitte Grafiğin Altına 3'lü Grid'in Eklenmesi
- **Dosya:** `ui/index.html:185-225`
- **İşlem:**
  - Grafiğin sağındaki kutu yalnızca `#active-position-card` (Algoritmik Pozisyon & Kurulum) olarak sadeleştirilir.
  - Grafiğin ve pozisyon kartının hemen altına `<div class="grid grid-cols-1 lg:grid-cols-3 gap-4">` eklenir:
    - **1. Kolon:** `#cockpit-radar-card` (Seçili paritenin RSI, EMA, SMA, ATR, Setup, Skor, Karar Gerekçesi, OB/FVG sayıları).
    - **2. Kolon:** `#cockpit-poi-card` (`#poi-list` ve `#poi-count`).
    - **3. Kolon:** `#cockpit-logs-card` (`#event-logs`).

### Görev 5: JavaScript Veri Akışı ve Senkronizasyonunun Kurulması
- **Dosya:** `ui/index.html` (Script bölümü)
- **İşlem:**
  - `updateSidebarWalletCard(sum, floatingPnl)`: Kasa bakiyesi ve kâr/zararı sidebar en üstündeki karta yansıtır.
  - `renderSidebarWatchlist()`: Parite mini kartlarını basar.
  - `renderCockpitRadarAnalysis(symbol)`: `currentSymbol` için radar analizini kokpitteki 1. grid kartına basar; sembol değiştikçe anında güncellenir.
  - `loadWatchlistCheckboxes()`, `loadRadarCards()`, `loadOperationsSummary()`, `ws.onmessage` fonksiyonları yeni bileşenlerle senkronize edilir.

### Görev 6: TDD Testlerinin ve Tüm Test Süitinin Doğrulanması
- **Komut:** `PYTHONPATH=. .venv/bin/pytest tests/test_ui_sidebar.py -v` (Yeni testlerin PASS olduğu görülür - GREEN).
- **Komut:** `PYTHONPATH=. .venv/bin/pytest tests -q` (Tüm 427+ testin yeşil olduğu teyit edilir).

### Görev 7: Canlı Dağıtım ve Headless Tarayıcı ile Görsel Doğrulama
- **İşlem:** Uvicorn PID kapatılır ve `run_server.sh` ile yeniden başlatılır.
- **Doğrulama:** Headless Chromium üzerinden hem masaüstü (1280x800) hem mobil (390x844) ekran görüntüleri alınarak sidebar, kasa kartı ve 3'lü kokpit grid'i görsel olarak test edilir.

### Görev 8: Obsidian Vault Senkronizasyonu (.hermes.md Protokolü)
- `vault/01_Mimari/UI_ve_Gosterge_Mimarisi.md` güncellenir.
- `vault/04_Gelisme_ve_Hafiza/Etkin_Pariteler_Kenar_Cubugu_ve_Kokpit_Grid_2026-11-27.md` eklenir.
- `vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md` test sayısı güncellenir.
- `vault/00_Index.md` güncellenir.

---

## 6. Kabul Kriterleri (Acceptance Criteria)

- [ ] Parite sidebar'ının en üstünde Kasa Bakiyesi, Günlük Net PnL ve Canlı Yüzen PnL'i gösteren minimalist bir Kasa Kartı yer alır (`#sidebar-wallet-card`).
- [ ] Sidebar'da takipteki tüm paritelerin mini kartları yer alır; tıklandığında anında Canlı Kokpit'e odaklanır.
- [ ] `İşlemler & Sinyaller` masasından Fırsat Radarı kartları kaldırılmıştır; masa sadece açık işlemlere ve sinyallere odaklanır.
- [ ] Canlı Kokpitte zaman dilimi grafiğinin altında yan yana 3 kolonlu bir grid yer alır (`grid-cols-1 lg:grid-cols-3`):
  1. Seçili Paritenin Canlı Teknik Analiz & Radar Puanlaması (RSI, EMA, SMA, ATR, Skor, Setup, Karar Gerekçesi)
  2. Aktif POI & FVG Seviye Havuzu (`#poi-list`)
  3. Canlı Olay Logları (`#event-logs`)
- [ ] Zaman dilimi grafiğinin yanındaki alan yalnızca Algoritmik Pozisyon & Kurulum kartına ayrılmıştır.
- [ ] Mevcut tüm DOM ID'leri ve backend veri akışları korunur; pytest test süiti eksiksiz geçer.
