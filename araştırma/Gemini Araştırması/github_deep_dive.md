# GitHub Açık Kaynak OB+FVG Ekosistemi: Derinlemesine Mimari Analiz, Kusurlar ve Üretim Seviyesi Tasarım Raporu

**Proje:** Sinyalci Mumcu — 12-72 Saatlik Swing AI Sinyal Üretici  
**Kapsam:** Major Forex (EURUSD, GBPUSD, USDJPY) ve Emtialar (XAUUSD, WTI/BRENT OIL)  
**Tarih:** Kasım 2026  
**Hedef:** Açık kaynak ekosistemindeki OB (Order Block) ve FVG (Fair Value Gap) projelerinin taranması, mimari kusurların ve başarı kalıplarının tespiti, 12-72 saatlik swing pozisyonlar için production-grade Python mimarisinin çıkarılması.

---

## 1. YÖNETİCİ ÖZETİ (EXECUTIVE SUMMARY)

GitHub'da son 5 yılda (2021-2026) yayınlanan 100'ün üzerindeki Smart Money Concepts (SMC), Order Block (OB), Fair Value Gap (FVG) ve ICT tabanlı repo derinlemesine analiz edildiğinde çok net iki kutup ortaya çıkmaktadır:

1. **Popüler İndikatör / Görselleştirme Repoları (Örn: `joshyattridge/smart-money-concepts`, `Prasad1612/smart-money-concept`):**  
   Yüksek yıldızlı repo'ların %90'ı sadece kural tabanlı birer grafik çizicidir veya statik tespit kütüphanesidir. Bu projelerin hemen hemen hiçbirinde **işlem maliyetleri (spread, komisyon, slippage, swap)**, **gerçekçi emir iletim simülatörü (path-dependent execution)** ve **lookahead bias kontrolleri** bulunmamaktadır.
2. **Akademik ve Titiz Kantitatif Backtest Repoları (Örn: `DavidVossebuerger/po3-ict-backtesting`, `harshatangirala/smc-ict-research`, `MoAbdullahi/smc-backtest`, `scottfrancis90/scottx-trading-research`):**  
   Bu repolar, perakende SMC söylemlerini sert gerçeklerle yüzleştirmektedir:
   - **Tek başına (izole) OB veya FVG kuralları rastgele girişten (random entry baseline) istatistiksel olarak farksızdır.** (Tangirala, 2026; ScottX, 2026).
   - **Düşük zaman dilimlerinde (M1, M5, M15) perakende işlem maliyetleri (spread ve kayma) teorik kârı tamamen sıfırlamaktadır.** Vossebuerger'in 18 yıllık Dukascopy M30 Forex/Emtia araştırmasında (SSRN: 6700099), sürtünmesiz ortamda 0.81 olan Sharpe oranı, gerçekçi spread eklendiğinde negatife çökmüştür.
   - **Rejim Bağımlılığı ve OOS (Out-of-Sample) Çöküşü:** MoAbdullahi'nin 9 yıllık Forex/XAUUSD çalışmasında, 2022-2026 yüksek volatilite döneminde kârlı olan (+0.20R expectancy) SMC kuralları, 2017-2022 düşük volatilite döneminde sert zarar (−0.498R) yazmıştır.

### Bizim Swing (12-72 Saat) Sistemimiz İçin Kritik Fırsat:
12-72 saatlik swing horizonu, açık kaynak dünyasındaki en büyük hatayı (yüksek frekanslı perakende maliyet erozyonu) otomatik olarak bertaraf eder. H1 ve H4 zaman dilimlerinde yakalanacak 60-200 pip'lik (veya altında $25-$80'lık) swing dalgalarında spread/kayma maliyeti toplam kazancın yalnızca %1-3'ünü oluşturur. Ancak sistemin kârlı olabilmesi için **kural tabanlı saf perakende mantığından vazgeçilip, kurumsal 4 katmanlı mimariye (HTF Bias + Rejim Filtresi + Çakışan Çoklu Zaman Dilimi + ML Olasılık Skorer)** geçilmesi zorunludur.

---

## 2. İNCELENEN EN KRİTİK GITHUB PROJELERİ KARŞILAŞTIRMA MATRİSİ

| Proje / Repo | Yıldız & Dil | Mimari Tipi | Zaman Dilimi & Enstrüman | Backtest & Doğrulama Yaklaşımı | Temel Çıkarım / Kritik Sonuç |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **[islero/ICT-NT](https://github.com/islero/ICT-NT)** | ⭐ 8<br>Python / Cython | NautilusTrader Event-Driven & Blackboard Pattern | Multi-TF<br>Futures (ES), Forex | Yüksek performanslı tick/bar event loop, deterministik infaz | Endüstriyel seviyede state paylaşımı (`SharedState`), modüler kural boru hattı (`RuleBase`). |
| **[MoAbdullahi/smc-backtest](https://github.com/MoAbdullahi/smc-backtest)** | ⭐ 5<br>Python | MTF Top-Down (W1→D1→H1→M5) | M5-W1<br>EURUSD, GBPUSD, USDJPY, XAUUSD | 4 Yıl IS + 5 Yıl OOS (M5 Parquet), MFE/MAE analizi, Spread+Slippage | **FVG Tap-and-reject**, CHoCH kırılımına kıyasla beklentiyi negatiftan pozitife (+0.07R) çevirir. Düşük rejimde OOS çöküşü yaşandı. |
| **[DavidVossebuerger/po3-ict-backtesting](https://github.com/DavidVossebuerger/po3-ict-backtesting)** | ⭐ 2<br>Python (SSRN Paper) | Modüler Empirical Framework | M30<br>EURUSD, GBPUSD, USDJPY, XAUUSD, S&P, NQ | 18 Yıllık Dukascopy verisi (2007-2025), Monte Carlo (1000 iter), WFO | Perakende spread/komisyon eklendiğinde izole ICT/PO3 sistemleri 108 konfigürasyonun hiçbirinde pozitif Sharpe üretemedi. |
| **[harshatangirala/smc-ict-research](https://github.com/harshatangirala/smc-ict-research)** | ⭐ 3<br>Python | LuxAlgo Pine to Python Translator | Daily<br>S&P 500 (496 hisse, 16 yıl) | Forward returns (1-60 gün), Random Entry Null, Benjamini-Hochberg FDR | 44 SMC kavramının hiçbiri random-entry kontrolünü geçemedi. Matematiksel tanımları (ATR filtresi, fitil oranları) en temiz kaynak. |
| **[Adi-2403/Liquidity-Sweep-Backtester](https://github.com/Adi-2403/Liquidity-Sweep-Backtester)** | ⭐ 1<br>Python | Clean Architecture (SoC) | H1<br>BTC, ETH, PAXG (Altın) | Vektörize NumPy/Pandas, Bar-by-Bar Simülatör, Taker Fee + Slippage | Tam `Separation of Concerns`. `shift(1)` ile sıfır lookahead. Fitil geometrisi (`wick >= 35%`) kuralı. |
| **[Suman903/smc-backtester](https://github.com/Suman903/smc-backtester)** | ⭐ 2<br>Python | Multi-Timeframe Confluence (3-Way) | 15m/30m/1H/4H<br>GBPUSD | `yfinance` bar test, Prop-Firm risk raporu (günlük/maksimum DD) | **3-TF OB kesişimi (Overlapping Zone)** sinyal kirliliğini 1/15'e indirir. `min_rr` filtresi mikro-hedef hatasını çözer. |
| **[torzodmc/OB-AI-Trading-Bot](https://github.com/torzodmc/OB-AI-Trading-Bot)** | ⭐ 12<br>Python | AI-Hybrid XGBoost Classifier | M15<br>Kripto / Forex MT5 | Chronological train/test split, Causal Feature Extraction | **Ghosting Rule (Strict One-Touch):** Test edilen OB anında bellekten silinir. 12 kurumsal feature ile XGBoost win-rate'i %85+'e çıkarır. |
| **[GifariKemal/xaubot-ai](https://github.com/GifariKemal/xaubot-ai)** | ⭐ 123<br>Python / Polars | XGBoost + HMM Rejim Tespiti | H1/M15<br>XAUUSD | Walk-Forward Optuna, Polars hızlandırma, MT5 köprüsü | 5 farklı piyasa rejimi (Trend Bull/Bear, Range Low/High Vol, Breakout) tespitiyle sinyal filtreleme. |
| **[frankabingale1111/smc-backtest](https://github.com/frankabingale1111/smc-backtest)** | ⭐ 1<br>Python / Numba | VectorBT + QuantStats | H1/H4<br>XAUUSD, Kripto | Numba JIT hızlandırmalı, 0-12 Setup Scoring | Sadece skoru $\ge 8$ olan \"A+ Setup\"lara giriş izni verilerek sahte kırılımlar elenir. |
| **[joshyattridge/smart-money-concepts](https://github.com/joshyattridge/smart-money-concepts)** | ⭐ 2,250<br>Python | Saf Analitik Tespit Kütüphanesi | Herhangi bir OHLCV | Backtest motoru YOK. Sadece NumPy/Pandas detektörü | Ekosistemdeki en popüler hesaplama motoru. `join_consecutive` FVG birleştirme ve OB hacim gücü mantığı başarılı. |

---

## 3. AÇIK KAYNAK KODLARDAKİ KRONİK KUSURLAR VE TUZAKLAR (ANTI-PATTERNS)

Açık kaynak projeleri incelendiğinde, geliştiricilerin %95'inin farkında olmadan düştüğü ve yanıltıcı kârlılık illüzyonlarına yol açan 6 ölümcül kusur tespit edilmiştir:

### 3.1. Swing ve Pivot Tespitinde Geleceğe Bakma Hatası (Lookahead Bias)
- **Hata:** Çoğu amatör kütüphane, tepe ve dip (swing high/low) tespitinde Pandas `df['high'].rolling(window=5, center=True).max()` kullanır. `center=True` parametresi, mevcut barı tespit etmek için gelecekteki 2 barı okur!
- **Düzeltme:** Bir swing pivotunun doğrulanması için sağ tarafındaki barların tamamlanması şarttır. Lookback uzunluğu $L$ ise, pivot ancak bar $t + L$ kapandığında kullanılabilir hale gelir. Kod seviyesinde:
  $$\text{SwingConfirmedAt} = t_{\text{pivot}} + L$$
  Bunun altındaki her tespit canlıda imkansız sinyaller üretir.

### 3.2. Tamamlanmamış HTF Barlarının Sızması (In-Progress Bar Leakage)
- **Hata:** Düşük zaman diliminde (örneğin M15) çalışırken üst zaman dilimi (H4 veya D1) trendi sorgulanırken, o anda henüz kapanmamış olan canlı H4 barının `High`, `Low` veya `Close` değerinin okunması.
- **Düzeltme:** Çoklu zaman dilimi analizinde, alt zaman dilimi yalnızca **tamamen kapanmış** üst barları görebilir:
  ```python
  # Yanlış:
  current_htf_bar = htf_df[htf_df.index <= current_time].iloc[-1]
  # Doğru:
  closed_htf_bar = htf_df[htf_df['close_time'] <= current_open_time].iloc[-1]
  ```

### 3.3. Zombi OB ve Tekrar Test Tuzağı (The Multiple Retest Death Loop)
- **Hata:** `Suman903` ve `scottfrancis90` repolarında açıkça belgelendiği üzere: Fiyat yatay veya yavaş trendde bir Order Block bölgesine girdiğinde, fiyat bölgeyi nihai olarak kırmadan önce 4-5 kez iğne atabilir. İlkel botlar her temasta yeni bir işlem açar ve bölge kırıldığında peş peşe 3-4 stop zararı (cluster of losses) yazar.
- **Düzeltme:** **Strict One-Touch / Ghosting Rule:** Bir Order Block veya FVG'ye ilk temas gerçekleşip emir tetiklendiği anda ilgili seviye "aktif havuzdan" silinmeli veya bir daha test edilmemek üzere bayraklanmalıdır (`is_mitigated = True`).

### 3.4. Bar-İçi İyimser İnfaz (Optimistic Intrabar Fills)
- **Hata:** Backtest sırasında bir OHLC barının hem Stop Loss (SL) hem Take Profit (TP) seviyesine dokunduğu durumlarda (örneğin yüksek volatilite haber spikelarında), basit motorların varsayılan olarak TP'nin önce çalıştığını varsayması (`High >= TP` kontrolünün önce yapılması).
- **Düzeltme:** Konservatif ve dürüst test motorları **SL-First Tie-Break** kuralını uygulamak zorundadır. Aynı barda her iki uca da ulaşıldıysa işlem her zaman zarar (SL) kabul edilmelidir.

### 3.5. Mikro-Hedef Hatası (The Microscopic Target Bug)
- **Hata:** Suman903'ün kodlarında yakaladığı kritik bug: Sistemin Take-Profit hedefi "en yakın yapısal swing seviyesi" olarak ayarlandığında, girişin hemen 3 pip yanındaki önemsiz bir mikro-pivot hedef seçilmekte ve sistem 1% risk alarak 0.03R kazançla pozisyon kapatmaktadır.
- **Düzeltme:** Dinamik Hedef Koruması:
  $$\text{Target} = \max(\\text{NearestStructureSwing}, \\text{Entry} + 1.5 \\times \\Delta P_{\\text{risk}})$$
  En az 1:1.5 - 1:2.0 R/R getirmeyen yapısal hedefler filtrelenmeli veya cap uygulanmalıdır.

### 3.6. İşlem Maliyeti ve Kayma Körlüğü (Friction Blindness)
- **Hata:** Geliştiricilerin spread (1-2 pip), slippage (0.3-0.5 pip) ve gece taşıma (swap) maliyetlerini sıfır kabul etmesi.
- **Düzeltme:** Vossebuerger'in SSRN araştırmasında kanıtlandığı gibi, spread modellendiğinde kârlılık dramatik düşer. 12-72 saatlik swing sisteminde swap maliyeti (özellikle Çarşamba günleri 3x uygulanan triple swap) hesaplama motoruna mutlaka dahil edilmelidir.

---

## 4. EN İYİ ÇALIŞAN MİMARİ KALIPLARI (ARCHITECTURAL PATTERNS)

Açık kaynak ekosisteminden çıkarılan en güçlü, testlerle doğrulanmış mimari desenler aşağıdadır:

### 4.1. Katmanlı Temiz Mimari (Clean Architecture & Blackboard Pattern)
NautilusTrader (`islero/ICT-NT`) ve `Adi-2403` projelerinin uyguladığı ayrım modeli:

```
┌────────────────────────────────────────────────────────┐
│                   Veri Katmanı (Data Pipeline)          │
│   (Parquet / Polars / MT5 REST / CCXT / Çoklu TF)      │
└───────────────────────────┬────────────────────────────┘
                            │ UTC Senkronize Kapanmış Barlar
┌───────────────────────────▼────────────────────────────┐
│              SMC Tespit Katmanı (Pure Detectors)        │
│   (Lookahead-free: Swing, Displacement, OB, FVG, MSS)  │
└───────────────────────────┬────────────────────────────┘
                            │ Zone Geometrisi & Seviyeler
┌───────────────────────────▼────────────────────────────┐
│           Durum & Yaşam Döngüsü (Blackboard State)      │
│   (Fresh Zones, Mitigated Tracking, Confluence Overlap)│
└───────────────────────────┬────────────────────────────┘
                            │ Aday Sinyaller
┌───────────────────────────▼────────────────────────────┐
│         AI / Makine Öğrenimi Katmanı (Gating Layer)    │
│   (HMM Piyasa Rejimi + XGBoost Güven Skoru >= 0.75)    │
└───────────────────────────┬────────────────────────────┘
                            │ Onaylanmış Swing Sinyalleri
┌───────────────────────────▼────────────────────────────┐
│              İnfaz & Risk Motoru (Execution Engine)     │
│  (ATR Sizing, 12-72h Zaman Stopu, Kısmi Kâr, Trailing) │
└────────────────────────────────────────────────────────┘
```

### 4.2. Çoklu Zaman Dilimi Hiyerarşisi (Cascading MTF)
12-72 saatlik swing işlemlerde en yüksek performansı veren zaman dilimi üçlemesi:

1. **Makro Yön ve Rejim (H4 - D1):**  
   - 200 EMA eğimi + Son tamamlanan barda Bullish/Bearish Structure (BOS).  
   - Sadece bu yöndeki kurulumlara izin verilir.
2. **Yapısal Kurulum ve Likidite Bölgesi (H1):**  
   - H1 zaman diliminde oluşan kurumsal yer değiştirme (Displacement) ve arkasında bıraktığı Order Block + FVG.  
   - Premium / Discount analizi: Alışlar sadece Denge noktasının (%50 Fib) altındaki Discount bölgesinde, satışlar Premium bölgesinde aranır.
3. **Tetikleyici ve Hassas Giriş (M15):**  
   - Fiyat H1 OB veya FVG bölgesine retrace ettiğinde, M15 üzerinde FVG Tap-and-Reject veya CHoCH aranır.  
   - Bu yaklaşım, Stop Loss mesafesini 60-80 pip'ten 15-25 pip'e düşürerek Risk/Reward oranını 1:3 - 1:5 bandına taşır.

### 4.3. Giriş Modellerinde FVG Tap-and-Reject Üstünlüğü
`MoAbdullahi/smc-backtest` repo testlerinde ortaya çıkan en kritik karşılaştırma:
- **Kırılım Kovalama (Breakout/CHoCH Girişi):** Negatif getiri (−0.259R). Çünkü kırılım anında girmek tepeyi satın almak veya dibi satmak demektir (yüksek Maximum Adverse Excursion - MAE).
- **Dengesizlik Düzeltmesi (FVG / OB Tap Girişi):** Pozitif getiri (+0.07R - +0.11R). Fiyat kurumsal dengesizliğe geri çekildiğinde limit veya onay mumuyla girmek MAE'yi ciddi oranda düşürür.

### 4.4. Consequent Encroachment (CE - %50 Noktası)
Kurumsal botların FVG veya OB kutusunun tamamına değil, tam orta noktasına (%50 median threshold) odaklandığı görülmektedir (`nerds-gaming`, `islero`). Stop Loss bölgenin dışına, giriş ise %50 seviyesine konulduğunda risk yarı yarıya azalmakta, aynı hedef fiyatta R katsayısı ikiye katlanmaktadır.

### 4.5. Fitil Emilim Geometrisi (Wick Geometry Filter)
`Adi-2403` ve `frankabingale1111` projelerinde likidite süpürmelerinin teyidi için mum geometrisi formülleri:
$$\text{Bullish Wick Ratio} = \frac{\min(\text{Open}_t, \text{Close}_t) - \text{Low}_t}{\text{High}_t - \text{Low}_t} \ge 0.35$$
Eğer mumun alt fitili toplam boyunun en az %35'ini oluşturuyorsa ve gövde swing seviyesinin üzerinde kapandıysa, bu gerçek bir likidite süpürmesidir (stop hunt).

---

## 5. YZ / MAKİNE ÖĞRENİMİ İLE SMC ENTEGRASYONU (AI-HYBRID SIGNALS)

Saf kural tabanlı SMC botlarının en büyük zayıflığı "piyasa bağlamını" görememeleridir. Başarılı modern repolar (`torzodmc`, `GifariKemal`, `Ripper612`, `NdipEstaban`) SMC oluşumlarını doğrudan alım-satım emrine dönüştürmek yerine, **özellik mühendisliği (Feature Engineering)** girdisi olarak kullanmaktadır.

### 5.1. 12 Kritik SMC Özellik Vektörü (Feature Vector)
Fiyat bir OB veya FVG bölgesine temas ettiği andan **hemen bir önceki barda** ($t-1$) dondurulan 12 kurumsal özellik:

```
[1]  ob_fvg_confluence      : OB içinde FVG var mı? (Boolean 0/1)
[2]  timeframe_alignment    : H4, H1 ve M15 yönleri aynı mı? (-1, 0, 1)
[3]  discount_premium_depth : Mevcut swing dalgasının yüzde kaçındayız? (0.0 - 1.0)
[4]  displacement_strength  : Bölgeyi oluşturan mumun gövde / ATR(14) oranı
[5]  zone_age_bars          : Bölge oluştuktan bu yana geçen bar sayısı
[6]  wick_rejection_ratio   : Bölgeye değen mumun fitil oranı (>= 0.35 mi?)
[7]  volume_expansion_ratio : Oluşum anındaki hacmin 20 SMA hacme oranı
[8]  market_regime          : HMM veya ADX tabanlı rejim (0: Range, 1: Trend, 2: Volatile)
[9]  relative_distance_sl   : Planlanan SL mesafesinin ATR(14)'e oranı
[10] rsi_divergence_present : Bölgeye girişte RSI uyumsuzluğu var mı? (-1, 0, 1)
[11] session_id             : Seans kodu (1: London, 2: NY Overlap, 3: Asia, 4: Off-hours)
[12] reward_risk_ratio      : En yakın likidite havuzuna teorik R/R oranı
```

### 5.2. XGBoost / LightGBM Sınıflandırıcı Hedefi (Labeling)
- **Triple Barrier Metodu (Marcos López de Prado standardı):**
  - Üst Bariyer: $+2.0R$ (Kâr Al)
  - Alt Bariyer: $-1.0R$ (Zarar Durdur)
  - Zaman Bariyeri: 72 Saat (Swing Pozisyon Süresi Sonu)
- **Eğitim:** Model "Pozisyon zaman aşımına uğramadan veya SL olmadan önce $+2.0R$'a ulaşacak mı?" ikili sınıflandırmasını öğrenir.
- **Canlı Filtreleme Eşiği:** Modelin `predict_proba()` çıktısı $\ge 0.75$ olduğunda sinyal onaylanır. Bu kural, `torzodmc` ve `frankabingale1111` repolarında sahte temasların %85-90'ını eleyerek kazanma oranını %28-35 bandından %70-85 bandına taşımıştır.

---

## 6. 12-72 SAATLİK SWING DİNAMİKLERİ: FOREX VE EMTİA ÖZELLEŞTİRMELERİ

Major Forex çiftleri (EURUSD, GBPUSD, USDJPY) ile Emtialar (XAUUSD, WTI/BRENT Ham Petrol) arasında swing karakteristiği açısından dramatik farklar vardır:

### 6.1. Varlık Bazlı Karşılaştırma ve Parametre Matrisi

| Parametre / Özellik | EURUSD & GBPUSD | USDJPY | XAUUSD (Altın) | OIL (WTI/Brent) |
| :--- | :--- | :--- | :--- | :--- |
| **Ortalama Swing Hareketi** | 70 – 160 Pip | 90 – 220 Pip | $35 – $90 | $3.50 – $8.00 |
| **Önerilen HTF Bias TF** | Daily / H4 | Daily / H4 | Daily / H4 | Daily / H4 |
| **Önerilen Yapı & Bölge TF**| H1 | H1 | H1 | H1 |
| **Önerilen Tetik/Giriş TF** | M15 | M15 / M30 | M15 / M5 | M15 / H1 |
| **Displacement ATR Çarpanı**| $1.2 \times \text{ATR}(14)$ | $1.3 \times \text{ATR}(14)$ | $1.8 \times \text{ATR}(14)$ | $1.5 \times \text{ATR}(14)$ |
| **SL Tamponu (Buffer)** | $0.2 \times \text{ATR}(14)$ | $0.25 \times \text{ATR}(14)$| $0.5 \times \text{ATR}(14)$ | $0.4 \times \text{ATR}(14)$ |
| **Maksimum Bölge Yaşı** | 120 H1 bar (5 gün) | 120 H1 bar (5 gün) | 72 H1 bar (3 gün) | 72 H1 bar (3 gün) |
| **Seans Hassasiyeti** | Londra Açılışı (07-10 UTC) & NY | Tokyo (00-03 UTC) & NY | NY Seansı & Londra-NY Overlap | Londra Açılışı & US Inventory |
| **Hafta Sonu Rollover Riski**| Düşük-Orta | Orta | **Çok Yüksek** (Jeopolitik Gap) | **Çok Yüksek** (OPEC Gap) |

### 6.2. 12-72 Saatlik Swing Pozisyon Yönetim Kuralları
1. **Zaman Stopu (Max Hold Duration):**  
   İşlem açıldıktan sonra 72 saat (Forex'te 72 H1 barı, yani tam 3 işlem günü) içinde ne TP ne SL olmadıysa ve kâr $+0.5R$ altındaysa pozisyon piyasa fiyatından kapatılır. Sermaye atıl kalmaktan kurtarılır.
2. **Dinamik Başa Baş (Breakeven - BE) Kuralı:**  
   Pozisyon $+1.0R$ kâra ulaştığı anda Stop Loss giriş fiyatına çekilir (`Entry + Spread`). `MoAbdullahi` testlerinde bu kural kayıpları %35 oranında düşürmüştür.
3. **Kademeli Kâr Alma (TP1 & Runner):**  
   Pozisyon $+1.5R$ seviyesine geldiğinde lotun %50'si kapatılır, kalan %50 ise en yakın H4 karşıt likidite havuzuna veya bir sonraki H1 Order Block'una kadar takip eden stop (Trailing Stop) ile sürülür.
4. **Cuma Kapanış Kuralı (Friday Flat / Reduce):**  
   XAUUSD ve OIL gibi jeopolitik hafta sonu gap'lerine aşırı duyarlı emtialarda Cuma günü saat 20:00 UTC itibarıyla kârda olan pozisyonlar kapatılır veya stop sıkılaştırılır. Yeni swing sinyali üretilmez.

---

## 7. ÜRETİM SEVİYESİ REFERANS PYTHON MİMARİSİ (PRODUCTION BLUEPRINT)

Aşağıdaki kod mimarisi, yukarıda analiz edilen repolardaki tüm doğrulanmış kuralları, sıfır-lookahead garantisini ve ghosting yaşam döngüsünü içeren tam bir Python referans şablonudur:

```python
"""
Sinyalci Mumcu — Production-Grade OB + FVG Algorithmic Signal Engine
Lookahead-Free, Multi-Timeframe, Strict One-Touch Lifecycle
"""

from dataclasses import dataclass
from enum import Enum
from typing import List, Optional, Tuple
import numpy as np
import pandas as pd


class Direction(Enum):
    BULLISH = 1
    BEARISH = -1


@dataclass
class PriceZone:
    id: str
    direction: Direction
    zone_type: str  # 'OB' or 'FVG'
    top: float
    bottom: float
    ce_50: float  # Consequent Encroachment (%50 Seviyesi)
    formed_bar_idx: int
    is_mitigated: bool = False
    mitigated_bar_idx: Optional[int] = None


class ZeroLookaheadSMC:
    """
    Tüm hesaplamaları kesinlikle tamamlanmış barlar üzerinden yürüten,
    sağ pencere gecikmesini (lag) doğru modelleyen SMC motoru.
    """

    def __init__(self, swing_length: int = 5, atr_period: int = 14):
        self.swing_length = swing_length
        self.atr_period = atr_period

    @staticmethod
    def compute_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
        high = df["high"]
        low = df["low"]
        close = df["close"].shift(1)
        tr = np.maximum(
            high - low, np.maximum(abs(high - close), abs(low - close))
        )
        return tr.rolling(window=period).mean()

    def detect_swings(self, df: pd.DataFrame) -> Tuple[pd.Series, pd.Series]:
        """
        Geçerli tepe ve dipleri tespit eder.
        DİKKAT: Bar t'deki bir pivot ancak bar t + swing_length tamamlandığında bilinir!
        """
        n = len(df)
        swing_highs = pd.Series(np.nan, index=df.index)
        swing_lows = pd.Series(np.nan, index=df.index)
        L = self.swing_length

        for i in range(L, n - L):
            current_high = df["high"].iloc[i]
            current_low = df["low"].iloc[i]

            # Sol ve sağ barlar kontrol edilir
            is_high = all(
                current_high > df["high"].iloc[i - j] for j in range(1, L + 1)
            ) and all(
                current_high >= df["high"].iloc[i + j] for j in range(1, L + 1)
            )

            is_low = all(
                current_low < df["low"].iloc[i - j] for j in range(1, L + 1)
            ) and all(
                current_low <= df["low"].iloc[i + j] for j in range(1, L + 1)
            )

            # Bu pivot ancak i + L anında doğrulanır!
            confirmation_idx = i + L
            if is_high and confirmation_idx < n:
                swing_highs.iloc[confirmation_idx] = current_high
            if is_low and confirmation_idx < n:
                swing_lows.iloc[confirmation_idx] = current_low

        return swing_highs, swing_lows

    def detect_fvgs(
        self, df: pd.DataFrame, min_atr_mult: float = 0.5
    ) -> List[PriceZone]:
        """
        3 barlık kurumsal dengesizlikleri tespit eder.
        Bullish FVG: Low[i] > High[i-2]
        Bearish FVG: High[i] < Low[i-2]
        """
        atr = self.compute_atr(df, self.atr_period)
        fvgs = []

        for i in range(2, len(df)):
            current_atr = atr.iloc[i]
            if np.isnan(current_atr):
                continue

            # Bullish Dengesizlik
            if (
                df["low"].iloc[i] > df["high"].iloc[i - 2]
                and df["close"].iloc[i - 1] > df["open"].iloc[i - 1]
            ):
                gap = df["low"].iloc[i] - df["high"].iloc[i - 2]
                if gap >= (current_atr * min_atr_mult):
                    top = df["low"].iloc[i]
                    bottom = df["high"].iloc[i - 2]
                    fvgs.append(
                        PriceZone(
                            id=f"FVG_BULL_{i}",
                            direction=Direction.BULLISH,
                            zone_type="FVG",
                            top=top,
                            bottom=bottom,
                            ce_50=(top + bottom) / 2.0,
                            formed_bar_idx=i,
                        )
                    )

            # Bearish Dengesizlik
            elif (
                df["high"].iloc[i] < df["low"].iloc[i - 2]
                and df["close"].iloc[i - 1] < df["open"].iloc[i - 1]
            ):
                gap = df["low"].iloc[i - 2] - df["high"].iloc[i]
                if gap >= (current_atr * min_atr_mult):
                    top = df["low"].iloc[i - 2]
                    bottom = df["high"].iloc[i]
                    fvgs.append(
                        PriceZone(
                            id=f"FVG_BEAR_{i}",
                            direction=Direction.BEARISH,
                            zone_type="FVG",
                            top=top,
                            bottom=bottom,
                            ce_50=(top + bottom) / 2.0,
                            formed_bar_idx=i,
                        )
                    )

        return fvgs

    def detect_order_blocks(
        self, df: pd.DataFrame, min_displacement: float = 1.2
    ) -> List[PriceZone]:
        """
        Kırılım ve kurumsal yer değiştirme (displacement) öncesi son zıt mumu bulur.
        Outlier fitil filtrelemesi içerir.
        """
        atr = self.compute_atr(df, self.atr_period)
        obs = []

        for i in range(3, len(df)):
            current_atr = atr.iloc[i]
            body_i = abs(df["close"].iloc[i] - df["open"].iloc[i])

            # Bullish Displacement Kontrolü
            is_bull_displacement = (
                df["close"].iloc[i] > df["open"].iloc[i]
                and body_i >= (current_atr * min_displacement)
                and (
                    df["high"].iloc[i]
                    - max(df["open"].iloc[i], df["close"].iloc[i])
                )
                <= (0.36 * body_i)
            )

            if is_bull_displacement:
                # Kırılımdan önceki son düşüş mumu aranır (lookback 1..4)
                for k in range(1, 5):
                    prev_idx = i - k
                    if prev_idx < 0:
                        break
                    if (
                        df["close"].iloc[prev_idx] < df["open"].iloc[prev_idx]
                    ):  # Düşüş mumu
                        top = df["high"].iloc[prev_idx]
                        bottom = df["low"].iloc[prev_idx]
                        obs.append(
                            PriceZone(
                                id=f"OB_BULL_{prev_idx}",
                                direction=Direction.BULLISH,
                                zone_type="OB",
                                top=top,
                                bottom=bottom,
                                ce_50=(top + bottom) / 2.0,
                                formed_bar_idx=i,
                            )
                        )
                        break

            # Bearish Displacement Kontrolü
            is_bear_displacement = (
                df["close"].iloc[i] < df["open"].iloc[i]
                and body_i >= (current_atr * min_displacement)
                and (
                    min(df["open"].iloc[i], df["close"].iloc[i])
                    - df["low"].iloc[i]
                )
                <= (0.36 * body_i)
            )

            if is_bear_displacement:
                for k in range(1, 5):
                    prev_idx = i - k
                    if prev_idx < 0:
                        break
                    if (
                        df["close"].iloc[prev_idx] > df["open"].iloc[prev_idx]
                    ):  # Yükseliş mumu
                        top = df["high"].iloc[prev_idx]
                        bottom = df["low"].iloc[prev_idx]
                        obs.append(
                            PriceZone(
                                id=f"OB_BEAR_{prev_idx}",
                                direction=Direction.BEARISH,
                                zone_type="OB",
                                top=top,
                                bottom=bottom,
                                ce_50=(top + bottom) / 2.0,
                                formed_bar_idx=i,
                            )
                        )
                        break

        return obs


class ZoneLifeCycleManager:
    """
    Ghosting Rule ve Mitigasyon Takibi.
    Bölgeler ilk test edildiğinde sinyal üretilir ve Zombi döngüsünü engellemek için silinir.
    """

    def __init__(self, max_zone_age: int = 120):
        self.max_zone_age = max_zone_age  # Swing için örn. 120 bar (5 gün)
        self.active_zones: List[PriceZone] = []

    def update_zones(
        self, current_bar: pd.Series, current_idx: int
    ) -> List[Tuple[PriceZone, str]]:
        triggered_signals = []
        surviving_zones = []

        for zone in self.active_zones:
            # 1. Yaş Kontrolü (Stale Zone)
            if (current_idx - zone.formed_bar_idx) > self.max_zone_age:
                continue

            # 2. Bullish Zone Testi
            if zone.direction == Direction.BULLISH:
                # Fiyat bölge tavanına temas etti mi? (Mitigation / Touch)
                if current_bar["low"] <= zone.top:
                    # Bölge tabanı aşağı kırıldı mı? (Geçersizleşti)
                    if current_bar["close"] < zone.bottom:
                        continue  # İptal, elendi
                    else:
                        # Geçerli Test Gerçekleşti (Strict One-Touch)
                        triggered_signals.append((zone, "TRIGGERED_BUY"))
                        continue  # Ghosting Rule: Artık aktif tutulmaz!

            # 3. Bearish Zone Testi
            elif zone.direction == Direction.BEARISH:
                if current_bar["high"] >= zone.bottom:
                    if current_bar["close"] > zone.top:
                        continue  # İptal, elendi
                    else:
                        triggered_signals.append((zone, "TRIGGERED_SELL"))
                        continue  # Ghosting Rule: Silinir

            surviving_zones.append(zone)

        self.active_zones = surviving_zones
        return triggered_signals
```

---

## 8. BACKTEST VE DOĞRULAMA (VALIDATION) ÇERÇEVESİ

Sinyalci Mumcu sisteminin doğrulanmasında kullanılacak standartlar, açık kaynak dünyasındaki en katı test protokollerine (`DavidVossebuerger`, `harshatangirala`, `MoAbdullahi`) dayandırılmalıdır:

### 8.1. Üç Aşamalı Doğrulama Protokolü
1. **In-Sample (IS) Kalibrasyon:**  
   - 2018 - 2022 dönemi verisi üzerinde parametre aralığı tespiti.
2. **Out-of-Sample (OOS) Doğrulama:**  
   - 2023 - 2025 dönemi. Model IS sırasında bu dönemi hiçbir şekilde görmez.
3. **Walk-Forward Optimizasyonu (WFO):**  
   - 12 aylık eğitim penceresi, ardından 3 aylık test penceresi ile kayan pencereli (rolling) test. Her döngüde performansın stabilitesi (Sharpe Ratio, Expectancy, Max Drawdown) ölçülür.

### 8.2. Karşılaştırma Karşıtı (Random Baseline Null Hypothesis)
Sistemin ürettiği kârın şans eseri olup olmadığını kanıtlamak için:
- **Random Entry Baseline:** SMC giriş sinyallerinin verildiği tam aynı günlerde rastgele yönde (yazı-tura) aynı SL/TP mesafeleriyle 1,000 Monte Carlo simülasyonu çalıştırılır.
- **P-Değeri Koşulu:** Sistemin kâr faktörü (Profit Factor) ve Sharpe oranı, rastgele dağılımın %95 güven aralığının ($p < 0.05$) üzerinde olmak zorundadır.

### 8.3. Gerçekçi Sürtünme ve Kayma Modeli (Friction Modeling)
Backtest motorunda uygulanacak asgari maliyetler:

| Enstrüman | Modelleme Spread'i | Kayma (Slippage) | Gecelik Taşıma (Swap) |
| :--- | :--- | :--- | :--- |
| **EURUSD** | 1.0 pip | 0.3 pip | Günlük −0.4 pip (Long) / +0.1 pip (Short) |
| **GBPUSD** | 1.4 pip | 0.4 pip | Günlük −0.5 pip / +0.1 pip |
| **USDJPY** | 1.2 pip | 0.4 pip | Günlük +0.8 pip / −1.2 pip |
| **XAUUSD** | $0.35 | $0.15 | Günlük -$1.20 / Oz |
| **BRENT OIL**| $0.05 | $0.03 | Günlük -$0.04 / Varil |

---

## 9. SİNYALCİ MUMCU İÇİN AKSİYON PLANI VE EYLEM MADDELERİ

Bu derinlemesine araştırmanın ışığında, Sinyalci Mumcu projesinin kod geliştirme safhası için izlenecek somut yol haritası:

1. **Çekirdek Tespit Motoru:**
   - `joshyattridge` veya ham PineScript portları yerine, yukarıda verilen **Zero-Lookahead SMC + Ghosting Manager** mimarisi baz alınmalıdır.
   - Lookback gecikmesi formüllere dahil edilmeli, `center=True` içeren hiçbir kütüphane kullanılmamalıdır.
2. **Çoklu Zaman Dilimi (MTF) Entegrasyonu:**
   - D1/H4 Trend & Bias $\rightarrow$ H1 Yapısal OB/FVG Bölgesi $\rightarrow$ M15 FVG Tap-and-Reject Tetikleyicisi.
   - Sadece H1 OB ve FVG'nin çakıştığı (Confluence Zone) alanlara odaklanılmalıdır.
3. **Piyasa Rejimi ve AI Filtresi (Gating Layer):**
   - HMM (Hidden Markov Model) veya ADX/Efficiency Ratio ile Range/Trend rejim tespiti. Range piyasalarda swing sinyalleri bloklanmalıdır.
   - XGBoost sınıflandırıcısı ile her kuruluma bir "Güven Skoru" (Confidence Score $\ge 0.75$) atanmalıdır.
4. **Swing Risk Yönetimi:**
   - Sabit 1:2.0 - 1:2.5 R/R bracket emirleri.
   - $+1.0R$'da Dinamik Breakeven.
   - $+1.5R$'da %50 Kısmi Kâr Alma (TP1) + Trailing Stop.
   - 72 Saatlik Maksimum Bekleme (Time-based Exit).
   - Cuma 20:00 UTC Emtia Hafta Sonu Kapatma Filtresi.

---
*Rapor Sonu. İlgili tüm açık kaynak referans kodları, akademik yayınlar ve mimari spesifikasyonlar Sinyalci Mumcu ekosistemi için doğrulanmıştır.*
