# Sinyalci_Mumcu: 12-72 Saatlik OB/FVG Forex & Emtia AI Algoritmik Trade Botu Mimarisi
**Sürüm:** 1.0.0 (Production Blueprint)  
**Hedef Varlıklar:** FX Majors/Minors (EURUSD, GBPUSD, USDJPY, AUDUSD vb.) ve Emtialar (XAUUSD, WTI Crude Oil, XAGUSD)  
**Hedef Zaman Ufku:** 12 - 72 Saat (Multi-Session Swing Trading)  
**Çekirdek Felsefe:** Smart Money Concepts (SMC: OB, FVG, Liquidity Sweeps, BOS/CHoCH) + Hibrit AI/ML Doğrulama + Kurumsal Risk Yönetimi

---

## 1. Mimari Katmanlar (Architectural Layers)

Sistem, gevşek bağlı (loosely coupled), olay güdümlü (event-driven) mikroservis ve modüler mimaride 5 ana katmandan oluşur.

```
+---------------------------------------------------------------------------------------+
|                                1. DATA INGESTION & STORAGE                             |
|  - MT5 / cTrader / IBKR Gateway (Tick & OHLCV Feeds)                                 |
|  - Real-Time Bar Synthesizer (M1 -> M5 -> M15 -> H1 -> H4 -> D1)                      |
|  - Redis Cache (Hot) | QuestDB/TimescaleDB (Warm Time-Series) | DuckDB/Parquet (Cold)  |
+-------------------------------------------+-------------------------------------------+
                                            |
                                            v
+---------------------------------------------------------------------------------------+
|                       2. MARKET STRUCTURE & FEATURE ENGINE (SMC)                      |
|  - Fractal/ATR Swing Engine (Highs/Lows, EQH/EQL)                                     |
|  - Liquidity Sweep Detector (BSL / SSL avı tespiti)                                  |
|  - Structure Shifter (BOS vs. CHoCH body/wick validasyonu)                           |
|  - OB / FVG Havuzları (Mitigation takibi, Consequent Encroachment, Premium/Discount) |
+-------------------------------------------+-------------------------------------------+
                                            |
                                            v
+---------------------------------------------------------------------------------------+
|                                    3. AI / ML KATMANI                                 |
|  - Rejim Sınıflandırıcı: HMM / GMM (Trend-Genişleme, Range-Sıkışma, Yüksek Volatilite)|
|  - Setup Skorlama: CatBoost / LightGBM (Win Prob, Calibrated EV, SHAP analizi)        |
|  - Haber & Duygu Filtresi: Local SLM/LLM (ForexFactory takvim, Hawkish/Dovish Bias)   |
+-------------------------------------------+-------------------------------------------+
                                            |
                                            v
+---------------------------------------------------------------------------------------+
|                             4. SİNYAL & KARAR MOTORU (DECISION)                       |
|  - HTF Macro Bias (D1/H4 Direction & Draw on Liquidity)                               |
|  - MTF POI Mapping (H1/M15 Unmitigated OB/FVG & Equilibrium)                         |
|  - LTF Confirmation (M5/M1 Sweep -> Displacement -> CHoCH -> Return to FVG/OB)       |
|  - Composite Gatekeeper (Setup Score >= 0.70 & News Clear & Regime Compatible)        |
+-------------------------------------------+-------------------------------------------+
                                            |
                                            v
+---------------------------------------------------------------------------------------+
|                           5. RİSK & YÜRÜTME MOTORU (EXECUTION)                        |
|  - Fractional Kelly & Sermaye Bazlı Dinamik Lotlama (%0.5 - %1.5 Risk)                |
|  - Multi-Leg Emirler (Limit Entry, Hard SL, TP1 %50, TP2 %25, Runner %25 Trailing)    |
|  - 12-72 Saat Pozisyon Yönetimi (Rollover/Swap koruması, Breakeven, HTF Trail)        |
|  - Slippage Guard, Spread Spreading & Latency Monitor                                |
+---------------------------------------------------------------------------------------+
```

---

### 1.1 Data Ingestion & Storage Katmanı

12-72 saatlik swing stratejisinde sadece kapanmış mumlar değil, kilit kurumsal seviyelerdeki emir akışı (order flow) ve fitil (wick) anomalileri de önemlidir.

1. **Besleme Sağlayıcıları (Connectors):**
   - **MetaTrader 5 (MT5):** Python MT5 IPC / Shared Memory veya Docker-Wine üzerinde ZeroMQ/gRPC bridge. Tick ve Bar verisi akışı.
   - **cTrader:** cTrader Open API (WebSocket) & FIX API (ultra düşük gecikmeli kurumsal emir iletimi).
   - **Interactive Brokers (IBKR):** `ib_insync` veya TWS/Gateway C++ API üzerinden Forex ECN ve Emtia vadeli işlem verisi.
2. **Çoklu Zaman Dilimi Senkronizasyonu (Multi-Timeframe Synchronization):**
   - **Bar Synthesizer:** Ham M1 veya tick verisinden deterministik olarak M5, M15, H1, H4, D1 barları oluşturulur.
   - **Lookahead Bias Koruması:** Bir üst zaman diliminin (ör. H4) özellikleri, ancak o H4 barının `close_time` anı tamamlandığında feature motoruna dahil edilir.
   - **Zaman Dilimi Standartlaştırması:** Tüm zaman damgaları katı biçimde UTC (veya broker rollover saatine göre New York 17:00 EST / 5-günlük temiz mum standardına) normalize edilir.
3. **Depolama Katmanları (Storage Tiers):**
   - **Hot Cache (In-Memory / Redis / DragonflyDB):** Son 1000 bar (tüm timeframe'ler), aktif emir durumları, açılmamış bekleyen POI listeleri.
   - **Warm Storage (QuestDB / TimescaleDB):** Son 1 yılın tick ve çoklu zaman dilimi OHLCV verileri. SQL ile mikro saniye seviyesinde zaman serisi sorgusu.
   - **Cold Storage (DuckDB + Parquet on NVMe/S3):** Geçmiş 5-10 yıllık eğitim veri setleri, backtest logları ve ML feature tabloları. DuckDB ile sıfır kopyalama (zero-copy) veri işleme.

---

### 1.2 Market Structure & Feature Engineering Engine

SMC kavramlarını matematiksel ve deterministik kurallara bağlayan katmandır.

1. **Swing High / Low Tespiti:**
   - Standart N-bar fraktal (Sol $N$ bar, Sağ $N$ bar; ör. H1 için $N=3$, D1 için $N=2$) veya dinamik ATR tabanlı Zigzag filtresi.
   - Eşit Tepeler / Dipler (EQH / EQL): Belirli bir pip toleransı ($ATR \times 0.05$) dahilinde çift tepe/dip tespiti (potansiyel likidite havuzu).
2. **Likidite Süpürme (Liquidity Sweep - BSL / SSL):**
   - Fiyat bir önceki Swing High'ı (Buy-side Liquidity - BSL) veya Swing Low'u (Sell-side Liquidity - SSL) fitil ile deler fakat bar kapanışı seviyenin altında/üstünde kalır.
   - $\text{Sweep Ratio} = \frac{\text{Wick Penetration Distance}}{\text{Total Bar Range}} > 0.4$
3. **Piyasa Yapısı Değişimi (BOS vs. CHoCH):**
   - **BOS (Break of Structure):** Trend yönündeki son swing seviyesinin mum gövdesi (body close) ile kırılması (Trend devamı).
   - **CHoCH (Change of Character):** Trendin tersi yönündeki en son korunmuş swing seviyesinin gövde ile kırılması (Trend dönüşünün ilk sinyali).
4. **Order Block (OB) Modellemesi:**
   - Bir BOS/CHoCH oluşturan agresif yer değiştirme (displacement) hareketinden önceki son ters renkli mum (veya mum grubu).
   - **OB Doğrulama Kriterleri:**
     - Agresif mumun gövdesi, son $k$ mumun ortalama gövde büyüklüğünün en az 2 katı olmalıdır ($Displacement > 2 \times ATR$).
     - Hareketi başlatan mum ile birlikte geçerli bir FVG oluşmalıdır.
   - **Mitigation State:**
     - `UNMITIGATED`: Fiyat henüz OB bölgesine geri dönmedi.
     - `PARTIALLY_MITIGATED`: Fiyat OB'nin %50 seviyesine (Mean Threshold) dokundu.
     - `INVALIDATED`: Fiyat OB'nin dip/tepe sınırını gövde ile kapattı.
5. **Fair Value Gap (FVG / Imbalance) Havuzu:**
   - 3 mumluk formasyon:
     - Bullish FVG: $\text{Candle}_1.\text{High} < \text{Candle}_3.\text{Low}$ (Boşluk = $\text{Candle}_3.\text{Low} - \text{Candle}_1.\text{High}$)
     - Bearish FVG: $\text{Candle}_1.\text{Low} > \text{Candle}_3.\text{High}$
   - **Consequent Encroachment (C.E.):** FVG aralığının %50 orta noktası. Kurumsal geri çekilme hedefidir.
   - FVG Yaşam Döngüsü: Açık FVG havuzuna eklenir; fiyat C.E.'yi doldurduğunda "mitigated" olarak işaretlenir.
6. **Premium vs. Discount Bölgeleme:**
   - Aktif HTF işlem aralığı (Trading Range): En son onaylanmış Swing Low ile Swing High arası.
   - Fiyat %50 (Equilibrium) altında ise: Sadece **LONG** aranır (Discount).
   - Fiyat %50 üzerinde ise: Sadece **SHORT** aranır (Premium).

---

### 1.3 AI / ML Katmanı (Üçlü Hibrit İstihbarat)

Klasik kural tabanlı SMC botlarının en zayıf noktası "her OB/FVG seviyesinde işleme girmeye çalışıp testere piyasasında (choppy market) stop olmaktır". Bu katman sinyalleri süzer.

```
                           +------------------------------+
                           |  HAM SMC KURULUMU (POI TIK)  |
                           +--------------+---------------+
                                          |
                   +----------------------+----------------------+
                   |                      |                      |
                   v                      v                      v
        +--------------------+  +--------------------+  +--------------------+
        |  1. REJİM MODELİ   |  |  2. SETUP SKORLAMA |  | 3. HABER & SENTIMENT|
        |    (HMM / GMM)     |  |    (CatBoost)      |  |     (Local LLM)    |
        | - Trend Genişleme  |  | - Kazanma Olasılığı|  | - NFP/CPI/FOMC Bias|
        | - Range/Akümülasyon|  | - R:R Beklenen Değer|  | - Blackout Penceresi|
        | - Volatil Şok      |  | - SHAP Güven Filtri|  | - Para Birimi Skoru|
        +---------+----------+  +---------+----------+  +---------+----------+
                   \                      |                      /
                    \                     |                     /
                     +--------------------+--------------------+
                                          v
                              [ BİLEŞİK ONAY MATRİSİ ]
                        Skor >= 0.70 & Rejim Uyumlu & Haber Temiz
                                          v
                                    İŞLEM ONAYI
```

#### A. Rejim Sınıflandırıcı (Market Regime: HMM / GMM)
- **Amaç:** Piyasanın içinde bulunduğu makro dinamiği belirlemek.
- **Model:** 3 veya 4 durumlu Gaussian Hidden Markov Model (`hmmlearn`):
  1. *Regime 0: Low Volatility Range / Accumulation* (Sadece Range Bound Likidite süpürme stratejileri aktif).
  2. *Regime 1: High Volatility Expansion / Trending* (Trend yönlü BOS + OB/FVG pullback stratejileri tam güç aktif).
  3. *Regime 2: Volatile Shock / News Spike* (Tüm yeni emir girişleri dondurulur).
- **Girdi Öznitelikleri:** Log-returns, Normalized ATR, Parkinson Volatility, ADX, Tick Volume varyansı.

#### B. Setup Skorlama & Olasılık Kalibrasyonu (Tabular ML - CatBoost / LightGBM)
- **Amaç:** Belirlenen bir OB/FVG kurulumunun 12-72 saat içinde stop olmadan en az 1:2 R:R hedefine ulaşma olasılığını $P(\text{Win})$ tahmin etmek.
- **Model:** `CatBoostClassifier` (kategorik SMC verilerini ve non-linear etkileşimleri mükemmel işler).
- **Öznitelikler (Features):**
  - *HTF Uyumu:* D1/H4 trend yönü ile kurulum yönünün skaler skoru ($[-1, +1]$).
  - *Mitigation Seviyesi:* OB'ye kaçıncı geliş? (1. dokunuş %70 daha yüksek başarıya sahiptir; 3+ dokunuş zayıftır).
  - *Displacement Hızı:* OB'yi oluşturan mumların momentumu (ATR katı, gövde/gölge oranı).
  - *FVG Boyutu & Konumu:* FVG'nin trading range içindeki yüzdelik konumu (Fibonacci 0.618 - 0.786 OTE bölgesi mi?).
  - *Likidite Durumu:* Setup öncesinde belirgin bir BSL/SSL süpürüldü mü? (İkili flag ve süpürme hacmi).
  - *Zamanlama (Killzones):* Londra Açılışı (07:00-10:00 UTC), New York Açılışı (12:00-15:00 UTC) bayrakları.
- **Çıktı & Eşik:** Kalibre edilmiş (Platt Scaling) olasılık $P \ge 0.68$ ve Pozitif Beklenen Değer ($EV = P \times \text{Target\_R} - (1-P) \times 1.0 > 0.40$).

#### C. LLM Tabanlı Haber Duygu ve Makro Bias Analizi
- **Amaç:** 12-72 saatlik swing pozisyonları ekonomik haber şoklarından ve faiz beklentilerinden korumak.
- **Pipeline:**
  1. **Veri Toplama:** ForexFactory JSON/Scraper veya FXStreet API üzerinden haftalık yüksek etkili (Kırmızı Klasör - Red Folder) takvim takibi (CPI, NFP, Faiz Kararları, PMI).
  2. **Haber Karartması (Blackout Window):**
     - Yüksek etkili haberden 30 dakika önce yeni emir alımı durdurulur.
     - Açık pozisyonlar için SL seviyesi derhal Breakeven'a çekilir veya risk yarıya indirilir.
  3. **Local SLM/LLM (Mistral-7B / Llama-3-8B via Ollama / vLLM):**
     - Açıklanan verinin beklenti (consensus) vs gerçekleşen (actual) sapmasını analiz eder.
     - Çıktı: `{"currency": "USD", "sentiment": "HAWKISH", "bias_strength": 0.85, "impact_duration_hours": 48}`
     - Eğer HTF teknik analizi Dolar için Bullish iken Fed/CPI haberi güçlü Hawkish geldiyse sinyal skoru çarpanı 1.2x artırılır; çelişki varsa işlem iptal edilir.

---

### 1.4 Sinyal & Karar Motoru (Decision Engine)

Sistem, katı hiyerarşik çoklu zaman dilimi süzgeci (Top-Down Execution) uygular:

1. **Adım 1: HTF Makro Eğilim (D1 / H4 Bias):**
   - D1 ve H4 üzerinde son BOS yönü ve hedef likidite noktası (Draw on Liquidity - DOL) belirlenir.
   - Fiyat D1 indirim bölgesinde (Discount) ve yükseliş yönlü ise yön: **BULLISH**.
2. **Adım 2: MTF Kurumsal Seviye Haritalama (H1 / M15 POI):**
   - Fiyatın tepki vermesi beklenen taze (unmitigated) H1/M15 Bullish Order Block veya Bullish FVG havuzu tespit edilir. Fiyat bu bölgeye girdiğinde `POI_ACTIVE` bayrağı kalkar.
3. **Adım 3: LTF Giriş Teyidi (M5 / M1 Confirmation):**
   - Fiyat POI'ye dokunduktan sonra doğrudan kör limit emirle girilmez.
   - M5 zaman diliminde:
     - 1. İç likidite süpürülür (Liquidity Sweep).
     - 2. Agresif yeşil mumla M5 CHoCH gerçekleşir (Yer değiştirme / Displacement).
     - 3. Kırılım sırasında taze bir M5 FVG oluşur.
4. **Adım 4: Limit Emir Kurulumu:**
   - M5 FVG'nin üst sınırına veya M5 OB'nin tepe noktasına Limit Alış (Buy Limit) yerleştirilir.
   - Stop Loss: M5 Swing Low'un 2 pip altına (Spread + tampon) sabitlenir.

---

### 1.5 Risk & Yürütme Motoru (Execution & Trade Management)

12-72 saatlik işlemlerde sermaye erimesini önleyen kurumsal risk kuralları:

1. **Pozisyon Boyutlandırma (Fractional Kelly):**
   - Her işlem için baz risk: Hesap sermayesinin **%0.75 - %1.00**'i.
   - Formül:
     $$\text{Lot Miktarı} = \frac{\text{Sermaye} \times \text{Risk Oranı}}{\text{SL Mesafesi (Pip)} \times \text{Pip Değeri}}$$
   - Korelasyon Koruması: Aynı anda aynı baz/karşıt para birimine (ör. EURUSD Long + GBPUSD Long + USDCHF Short) bağlı toplam risk portföyün **%3.0**'ünü aşamaz.
2. **Çok Kademeli Kâr Alımı (Multi-Tier Take Profit):**
   - **TP1 (%50 Pozisyon Kapatma):** $1:2.0$ Risk/Reward oranına ulaşıldığında veya en yakın M15 likidite havuzunda tetiklenir.
     - *Aksiyon:* Pozisyonun yarısı kapatılır, Kalan %50 için Stop Loss derhal **Breakeven + Komisyon/Spread Tamponu** seviyesine çekilir (Risksiz pozisyon).
   - **TP2 (%25 Pozisyon Kapatma):** $1:3.5 - 1:4.0$ R:R veya H1 major swing seviyesinde kapatılır.
   - **Runner (%25 Pozisyon - Trend Takipçisi):**
     - Kalan çeyrek pozisyon, H1 üzerinde oluşan yeni swing diplerin altına dinamik olarak taşınır (Structure-based trailing).
     - Pozisyon, karşıt yönde bir H4/D1 CHoCH oluşana kadar veya 72 saatlik tavan süre dolana kadar tutulur.
3. **Zaman & Seans Koruması (Session & Rollover Guard):**
   - **Gece Rollover Filtresi (21:45 - 23:15 UTC):** Broker spread'lerinin açıldığı saatlerde yeni emir iletilmez; açık pozisyonların SL mesafeleri yapay spread iğnelerine karşı geçici sanal tamponla korunur.
   - **Hafta Sonu Kapatma / Azaltma:** Cuma günü 20:00 UTC'de kârda olan pozisyonlar kapatılır veya gap riskine karşı %80 realize edilir.
4. **Yürütme Güvenliği (Execution Safeguards):**
   - **Slippage Guard:** Beklenen fiyattan broker slippage toleransı FX için 1.5 pip, XAUUSD için 30 cent üzeri ise piyasa emri derhal iptal edilir.
   - **Heartbeat & Orphan Order Monitor:** Bot ile broker bağlantısı 5 saniyeden uzun koparsa, broker tarafında her zaman sunucu taraflı Hard Stop-Loss bulunması zorunludur.

---

## 2. Teknoloji Yığını (Tech Stack)

| Katman | Teknoloji / Kütüphane | Tercih Nedeni ve Rolü |
| :--- | :--- | :--- |
| **Ana Dil & Çalışma Ortamı** | **Python 3.11+ / Rust Core** | Hızlı geliştirme, zengin finansal ML ekosistemi. Kritik SMC parsing algoritmaları için Rust (`pyo3`) veya Numba JIT. |
| **Veri Manipülasyonu** | **Polars** | Pandas'a kıyasla 15-40x daha hızlı, çok çekirdekli (multithreaded), bellek tasarruflu lazy-evaluation. |
| **Backtesting & Engine** | **NautilusTrader** | Rust çekirdekli, kurumsal kalitede olay güdümlü (event-driven) simülasyon, tick seviyesi emir defteri ve gerçekçi slippage modelleme. |
| **Matris Araştırması** | **VectorBT PRO** | Hızlı parametre optimizasyonu, Monte Carlo analizleri ve walk-forward doğrulaması. |
| **ML / AI Çerçevesi** | **CatBoost & Scikit-Learn** | Hızlı eğitim, overfitting'e dayanıklılık, SHAP analizi, TimeSeriesSplit doğrulama. |
| **Rejim Modelleme** | **hmmlearn / PyEMMA** | Gizli Markov Modelleri (HMM) ile piyasa rejimlerinin tespiti. |
| **NLP & LLM** | **Ollama / vLLM (Mistral-7B / Llama-3-8B)** | Lokal, düşük maliyetli, veri gizliliğini koruyan JSON-formatlı makro ekonomik analiz. |
| **Broker Entegrasyonları** | **MetaTrader5 / cTrader Open API / ib_insync** | Doğrudan broker API'leri, FIX protokolü desteği. |
| **Gerçek Zamanlı İletişim** | **Redis / ZeroMQ** | Microservisler arası düşük gecikmeli mesajlaşma (Pub/Sub) ve durum takibi. |
| **Zaman Serisi Veritabanı**| **QuestDB veya TimescaleDB** | Milyonlarca satır tick ve OHLCV verisi için SQL destekli ultra hızlı depolama. |
| **Analitik & Feature Store**| **DuckDB + Apache Parquet** | Yerel diskte sıfır sunucu maliyetli, yüksek performanslı analitik sorgulama ve model eğitimi. |
| **İzleme & Telemetri** | **Prometheus + Grafana + Telegram Bot** | PnL, draw-down, gecikme süresi, açık pozisyonlar ve anlık görsel sinyal uyarıları. |

---

## 3. 12-72 Saatlik İşlem Döngüsü: State-Machine İş Akışı

Aşağıdaki durum makinesi (Finite State Machine - FSM), her bir parite için asenkron bir worker döngüsünde çalışır.

```
+---------------------------------------------------------------------------------------------------------+
|                                  STATE-MACHINE WORKFLOW (12-72h SWING)                                  |
+---------------------------------------------------------------------------------------------------------+

 [STATE 0: SYSTEM_BOOT / RECONNECT]
         |
         v
 [STATE 1: HTF_MACRO_SCAN (D1/H4)] ---------- (Piyasa Yapısı Net Değilse) ---------> [BEKLE: 1 Saat]
         | (Net Trend & Draw on Liquidity)                                                    |
         v                                                                                    |
 [STATE 2: MTF_POI_MAPPING (H1/M15)] <--------------------------------------------------------+
         | (Unmitigated OB/FVG & Premium/Discount Belirlendi)
         v
 [STATE 3: WATCHING_POI_TAP] <----------------+ (Fiyat bölge dışında dalgalanıyor)
         |                                    |
         | (Fiyat H1/M15 POI'ye Temas Etti)   |
         v                                    |
 [STATE 4: LTF_CONFIRMATION_SEEK (M5/M1)] ----+ (Zaman aşımı / Yapı bozuldu)
         |
         | (Likidite Süpürme + Agresif Displacement + M5 CHoCH)
         v
 [STATE 5: AI_ENSEMBLE_VALIDATION]
         |
         +---> (CatBoost Skor < 0.70 VEYA Haber Karartması VEYA Rejim Uyumsuz) ---> [REDDET & POI İPTAL]
         |
         | (Skor >= 0.70 & Tüm Filtreler Yeşil)
         v
 [STATE 6: ORDER_CALCULATION_AND_DISPATCH]
         | (Dinamik Lot, M5 FVG'ye Limit Emir, Hard SL, TP1, TP2, Runner Tanımları)
         v
 [STATE 7: PENDING_ORDER_ACTIVE] ------------ (6 Saat İçinde Fill Olmazsa) ---------> [İPTAL ET / BAŞA DÖN]
         |
         | (Emir Gerçekleşti - FILLED)
         v
 [STATE 8: POSITION_ACTIVE_MONITORING (12-72h)]
         |
         +---> (Fiyat SL'e Vurdu) --------------------------------------------------> [STATE 11: LOG & AUDIT]
         |
         | (Fiyat TP1'e Ulaştı - 1:2 R:R)
         v
 [STATE 9: RISK_FREE_AND_SCALE]
         | (%50 Kâr Alındı, SL -> Breakeven + Spread Seviyesine Taşındı)
         v
 [STATE 10: RUNNER_TRAIL_AND_EXPIRY (H1 Swing Trail)]
         |
         +---> (Fiyat TP2'ye Ulaştı: Kalanın %50'si Kapatıldı)
         +---> (Fiyat H1 Trailing Stop'a Vurdu)
         +---> (Ters Yönlü H4 CHoCH Oluştu: Acil Çıkış)
         +---> (Zaman Sınırı: 72 Saat Doldu: Kalan Kapatıldı)
         v
 [STATE 11: POST_TRADE_ANALYSIS & LEARNING]
         | (Trade metriği DuckDB'ye yazıldı, CatBoost online/offline eğitim havuzuna eklendi)
         v
 [DÖNGÜ STATE 1'E DÖNER]
```

---

### Durumların Detaylı Tanımı ve Tetikleyicileri

| Durum (State) | Kontrol Edilen Mantık | Geçiş Kriteri (Transition) | Bir Sonraki Durum |
| :--- | :--- | :--- | :--- |
| **0. RECONNECT** | Broker API ve DB bağlantılarını kontrol et. Açık pozisyonları senkronize et. | Bağlantı OK & Veriler güncel. | `HTF_MACRO_SCAN` |
| **1. HTF_MACRO_SCAN** | D1 ve H4 mumlarını tara. Trend yönünü, major swing tepe/dipleri, DOL (Draw on Liquidity) tespit et. | Trend yönü net (Bullish/Bearish). | `MTF_POI_MAPPING` |
| **2. MTF_POI_MAPPING** | H1 ve M15 grafiklerinde unmitigated OB ve FVG havuzlarını çıkar. Fiyatın Premium/Discount durumunu doğrula. | Geçerli en az 1 taze POI mevcut. | `WATCHING_POI_TAP` |
| **3. WATCHING_POI_TAP** | M15 fiyatının POI koordinatlarına ($\pm$ tolerans) girip girmediğini izle. | Fiyat POI içine girdi. | `LTF_CONFIRMATION_SEEK` |
| **4. LTF_CONFIRMATION** | M5 zaman diliminde: Likidite süpürüldü mü? Zıt yönde güçlü gövdeli mum ile M5 CHoCH ve taze M5 FVG oluştu mu? | Onaylandı / Zaman Aşımı (4 saatte onay yoksa iptal). | `AI_VALIDATION` veya `MTF_POI_MAPPING` |
| **5. AI_VALIDATION** | Rejim Modeli (HMM) $\ne$ Shock, CatBoost Skoru $\ge 0.70$, Red Folder haberine $> 30$ dk var. | Tüm şartlar sağlandı. | `ORDER_DISPATCH` |
| **6. ORDER_DISPATCH** | Sermayenin %1'i hesaplanır, SL mesafesine göre lot bulunur. M5 FVG'ye Limit Alış/Satış, broker'a sunucu SL ile iletilir. | Broker emri kabul etti (Ticket alındı). | `PENDING_ACTIVE` |
| **7. PENDING_ACTIVE** | Emir kuyrukta bekler. Fiyat kurulumu tetiklemeden hedefe giderse veya 6 saat dolarsa emir iptal edilir. | Fill Oldu / Timeout İptal. | `POSITION_ACTIVE` veya `STATE 1` |
| **8. POSITION_ACTIVE** | Pozisyon açık. Gece rollover spread kontrolü yapılır. Her 5 dakikada bir fiyat TP1 veya SL kontrol edilir. | TP1 tetiklendi / SL tetiklendi. | `RISK_FREE_SCALE` veya `POST_TRADE` |
| **9. RISK_FREE_SCALE** | Pozisyonun %50'si piyasa fiyatından kapatılır. Kalan %50'nin Stop Loss'u başa başa (Giriş Fiyatı + 1 pip) çekilir. | SL güncellemesi broker tarafından onaylandı. | `RUNNER_TRAIL` |
| **10. RUNNER_TRAIL** | Kalan kısım H1 swing dipleri/tepeleri boyunca izleyen stopla sürülür. 72 saat dolarsa piyasadan çıkılır. | Pozisyon tamamen kapandı. | `POST_TRADE_ANALYSIS` |
| **11. POST_TRADE** | Slippage, R-multiple, tutma süresi, MAE/MFE metrikleri DuckDB'ye yazılır. Hata/başarı telemetrisi loglanır. | Kayıt tamamlandı. | `HTF_MACRO_SCAN` |

---

## 4. Örnek Veri Modeli ve Kod Mimarisi Şablonu

### 4.1 Çekirdek Veri Yapıları (Python Pydantic Şeması)

```python
from datetime import datetime
from enum import Enum
from typing import Optional, List
from pydantic import BaseModel, Field

class Direction(str, Enum):
    BULLISH = "BULLISH"
    BEARISH = "BEARISH"

class POIType(str, Enum):
    ORDER_BLOCK = "ORDER_BLOCK"
    FAIR_VALUE_GAP = "FAIR_VALUE_GAP"

class MitigationState(str, Enum):
    UNMITIGATED = "UNMITIGATED"
    PARTIALLY_MITIGATED = "PARTIALLY_MITIGATED"
    MITIGATED = "MITIGATED"
    INVALIDATED = "INVALIDATED"

class POI(BaseModel):
    id: str
    symbol: str
    timeframe: str  # H4, H1, M15
    poi_type: POIType
    direction: Direction
    top_price: float
    bottom_price: float
    equilibrium_price: float  # Mean Threshold / Consequent Encroachment
    created_at: datetime
    mitigation_state: MitigationState = MitigationState.UNMITIGATED
    displacement_atr_mult: float
    has_liquidity_sweep_prior: bool

class TradeSetup(BaseModel):
    setup_id: str
    symbol: str
    direction: Direction
    htf_bias: Direction
    mtf_poi: POI
    entry_price: float
    stop_loss: float
    tp1_price: float
    tp2_price: float
    risk_reward_ratio: float
    ai_score: float = Field(..., ge=0.0, le=1.0)
    market_regime: str
    created_at: datetime
```

### 4.2 SMC Algoritmik Tespiti (Polars ile Vektörize FVG Tespiti)

```python
import polars as pl

def detect_fair_value_gaps(df: pl.DataFrame, min_gap_pips: float = 0.0003) -> pl.DataFrame:
    """
    Polars kullanarak 3 mumluk Fair Value Gap (FVG) formasyonunu ultra hızlı tespit eder.
    df kolonları: ['timestamp', 'open', 'high', 'low', 'close', 'volume']
    """
    return (
        df.lazy()
        .with_columns([
            pl.col("high").shift(2).alias("high_lag2"),
            pl.col("low").shift(2).alias("low_lag2"),
        ])
        .with_columns([
            # Bullish FVG: Candle 1 High < Candle 3 Low
            (pl.col("low") - pl.col("high_lag2")).alias("bullish_fvg_gap"),
            # Bearish FVG: Candle 1 Low > Candle 3 High
            (pl.col("low_lag2") - pl.col("high")).alias("bearish_fvg_gap"),
        ])
        .with_columns([
            pl.when(pl.col("bullish_fvg_gap") > min_gap_pips)
            .then(pl.lit("BULLISH_FVG"))
            .when(pl.col("bearish_fvg_gap") > min_gap_pips)
            .then(pl.lit("BEARISH_FVG"))
            .otherwise(pl.lit(None))
            .alias("fvg_type")
        ])
        .filter(pl.col("fvg_type").is_not_null())
        .collect()
    )
```

---

## 5. Üretim Dağıtımı ve Güvenilirlik İlkeleri (Production Deployment)

1. **İzolasyon & Çalışma Ortamı:**
   - Worker servisleri Docker container'larında çalışır.
   - MT5 Windows Server ortamında veya Linux üzerinde Wine + Xvfb headless yapılandırmasında barındırılır.
2. **Yedeklilik & Failover:**
   - Her emrin `client_order_id` (magic number + UUID) ile idempotency anahtarı bulunur. Tekrarlanan emir iletimi engellenir.
   - Broker tarafında her zaman fiziksel SL (Stop-Loss) bulunur. Bot kapansa bile sermaye piyasa insafına bırakılmaz.
3. **Loglama ve Görselleştirme:**
   - Her trade kararının anında ekran görüntüsü (chart snapshot: HTF, MTF ve LTF seviyeleri çizili olarak) üretilip S3/MinIO'ya ve Telegram bildirim kanalına gönderilir.
   - Modelin neden işleme girdiği SHAP feature importance değerleriyle birlikte loglanır.
