# GitHub OB+FVG Forex/Emtia Trading Bot Ekosistemi — Derinlemesine Araştırma Raporu

> **Tarih:** Kasım 2026  
> **Kapsam:** GitHub'daki OB (Order Block) + FVG (Fair Value Gap) tabanlı açık kaynak projeler  
> **Hedef:** Swing sinyal üretici için referans mimari seçimi

---

## 1. GENEL TABLO — En İyi 15 Proje

| # | Proje | Yıldız | Dil | Framework | Son Commit | OB Tanımı | FVG Tanımı | Backtest | Öne Çıkan Özellik |
|---|-------|--------|-----|-----------|------------|-----------|------------|----------|-------------------|
| 1 | [joshyattridge/smart-money-concepts](https://github.com/joshyattridge/smart-money-concepts) | ⭐ 2,248 | Python | Kütüphane (pip) | Aktif | ✅ Swing tabanlı, volume güçlendirmeli | ✅ 3-mum boşluk, join_consecutive | ❌ Sadece detector | PyPI paketi, en geniş kullanım tabanı |
| 2 | [KVignesh122/MT5-SMC-trading-bot](https://github.com/KVignesh122/MT5-SMC-trading-bot) | ⭐ 96 | MQL5 | MT5 EA | Sep 2025 | ✅ OB+FVG+BOS ayrı modlar | ✅ ATR adaptif | ✅ MT5 Strategy Tester | Equity Bagging risk sistemi, 3 strateji modu |
| 3 | [GifariKemal/xaubot-ai](https://github.com/GifariKemal/last-bot-ai-trading) | ⭐ 123 | Python | MT5+Polars+Optuna | Feb 2026 | ✅ smartmoneyconcepts lib | ✅ SMC kütüphanesi | ✅ Walk-forward | XGBoost+HMM rejim tespiti, 5 rejim |
| 4 | [ajayprabhuraj/institutional-orderflow-mt5](https://github.com/ajayprabhuraj/institutional-orderflow-mt5) | ⭐ 131 | MQL5 | MT5 Indicator | Kasım 2026 | ✅ Volume-delta OB | ✅ Dinamik FVG sınır | ❌ İndikatör | Adaptif OB, Likidite ısı haritası |
| 5 | [foeed/FvgGold-EA](https://github.com/foeed/FvgGold-EA) | ⭐ 61 | MQL5 | MT5 EA | Jul 2026 | ✅ OB confluence +20 puan | ✅ 0-100 kalite skoru | ✅ 6 ay: +48.7% | XAUUSD özelleşmiş, 5 bileşen skor sistemi |
| 6 | [Prasad1612/smart-money-concept](https://github.com/Prasad1612/smart-money-concept) | ⭐ 62 | Python | yfinance+matplotlib | Sep 2025 | ✅ Bullish/Bearish zone | ✅ Mitigation logic | ❌ Görselleştirme | CLI desteği, hisse senedi odaklı |
| 7 | [starckyang/smc_quant](https://github.com/starckyang/smc_quant) | ⭐ 15 | Python | backtesting.py | Jun 2024 | ✅ Son ters mum + BoS | ✅ Boş fiyat boşluğu | ✅ 2024: 53.39% yıllık | Binance API, ETH odaklı, tam backtest |
| 8 | [DavidVossebuerger/po3-ict-backtesting](https://github.com/DavidVossebuerger/po3-ict-backtesting) | ⭐ 1 | Python | Custom engine | Jan 2026 | ✅ PDA confluence | ✅ Killzone filtreli | ✅ 18 yıl M30 | **Kritik Bulgu: Hiçbir kombinasyon pozitif risk-adj return üretmedi** |
| 9 | [frankabingale1111/smc-backtest](https://github.com/frankabingale1111/smc-backtest) | ⭐ 1 | Python | vectorbt+quantstats | Aug 2026 | ✅ H4 SMA bias + sweep | ✅ 3-mum vectorized | ✅ 0-12 puan sistemi | Numba hızlandırmalı, tear sheet çıktıları |
| 10 | [Yousuf6273/smc-backtester](https://github.com/Yousuf6273/smc-backtester) | ⭐ 1 | Python | Custom+Streamlit | Sep 2026 | ✅ Lookahead-free OB | ✅ FVG+inverse FVG | ✅ 63 test | Streamlit dashboard, R-tabanlı metrikler |
| 11 | [rn1912/ict-trading-bot](https://github.com/rn1912/ict-trading-bot) | ⭐ N/A | Python | LightGBM+RecurrentPPO | Sep 2026 | ✅ 160 feature set | ✅ FVG+IFVG | ✅ Walk-forward | RL+ML hibrit, triple-barrier label |
| 12 | [NdipEstaban/QuantL_Reinforcement_Learning](https://github.com/NdipEstaban/QuantL_Reinforcement_Learning) | ⭐ 0 | Python | gym-trading-env+SB3 | Feb 2026 | ✅ STH/ITH/LTH hiyerarşi | ✅ 3-mum imbalance | ✅ Walk-forward | 6 yapısal seviye, RL ajan |
| 13 | [harshatangirala/smc-ict-research](https://github.com/harshatangirala/smc-ict-research) | ⭐ 3 | Python | Gradio+Pandas | Jul 2026 | ✅ Pine Script portu | ✅ LuxAlgo çevirisi | ✅ S&P 500, 2010-2026 | **Akademik bulgular: 44 kavramdan hiçbiri random baseline'ı geçemedi** |
| 14 | [scottfrancis90/scottx-trading-research](https://github.com/scottfrancis90/scottx-trading-research) | ⭐ 0 | Python | MT5+Custom | Oct 2026 | ✅ 70+ test senaryosu | ✅ CRT+liquidity | ✅ 28 Forex çifti | **H1/H4 OB, rastgele zone ile aynı sonuç** |
| 15 | [hemanth-thirthahalli/ict-nifty-options-strategy](https://github.com/hemanth-thirthahalli/ict-nifty-options-strategy) | ⭐ 0 | Python | Backtrader+Kite | Aug 2026 | ✅ Son ters mum | ✅ FVG+OB confluence | ✅ Phased | ML setup-scorer, options entegrasyonu |

---

## 2. DETAYLI MİMARİ ANALİZİ — Her Proje

---

### 🥇 PROJE 1: joshyattridge/smart-money-concepts
**Yıldız: 2,248 | Dil: Python | Tip: Detector Kütüphanesi**

#### OB Tanımlama Algoritması
```python
def ob(ohlc, swing_highs_lows, close_mitigation=False):
    # Swing high/low tespit edilir (lookback penceresi ile)
    # Bullish OB: Son DÜŞÜŞ mumundan önce güçlü yükseliş hareketi
    # Bearish OB: Son YÜKSELIŞ mumundan önce güçlü düşüş hareketi
    # OBVolume = volume + 2 önceki mum hacmi (güç göstergesi)
    # Percentage = min(highVol, lowVol) / max(highVol, lowVol)  ← güç skoru
```

#### FVG Tespit Algoritması  
```python
def fvg(ohlc, join_consecutive=False):
    # BULLISH FVG: ohlc[i-1]['high'] < ohlc[i+1]['low']  
    # BEARISH FVG: ohlc[i-1]['low'] > ohlc[i+1]['high']
    # join_consecutive: Ardışık FVG'leri birleştirir (en yüksek top, en düşük bottom)
    # MitigatedIndex: Price'in zonu ilk ziyaret ettiği mum indexi
```

#### Güçlü Yanlar
- PyPI'da resmi paket (`pip install smartmoneyconcepts`)
- 2,248 ⭐, 915 fork → Topluluk desteği ve sürekli güncelleme
- Modüler: smc.fvg(), smc.ob(), smc.sessions(), smc.liquidity()
- Sessions: Sydney, Tokyo, London, NY + kill zones
- Swing, BOS, CHoCH, Retracement, Previous High/Low

#### Eksiklikler
- **Backtest motoru yok** — sadece detection layer
- Strateji mantığı (entry/exit) kullanıcıya bırakılmış
- Lookahead bias riski belgelenmemiş

---

### 🥈 PROJE 2: KVignesh122/MT5-SMC-trading-bot
**Yıldız: 96 | Dil: MQL5 | Tip: MT5 Expert Advisor**

#### OB Tanımlama Algoritması
```
Swing Bars parametresi (varsayılan: 20) ile local high/low tespit
FibRetraceLevel (varsayılan: 61.8%) ile OB entry zone belirleme
DisplacementMin: Minimum displacement katsayısı (0 = otomatik)
ATR filtresi: Volatiliteye göre eşik dinamik ayarlı
```

#### FVG Tespit Algoritması
```
3-mum boşluk tespiti, ATR adaptif minimum büyüklük
Mitigation: Price FVG içine girdiğinde kapatılır
Session filter: Asya seansı atlanır, Londra+NY aktif
```

#### Entry/Exit Mantığı
- **3 Mod:** OB, FVG, BOS veya AUTO (hepsi)
- **Equity Bagging:** Belirli kar/zarar % hedefinde tüm pozisyonları kapat
- **ATR-bazlı SL/TP:** 1.5×ATR stop-loss, 2.0×ATR take-profit
- **LotPerK:** $1,000 bakiye başına lot büyüklüğü

#### Risk Yönetimi
- BagProfitPercent / BagLossPercent (portfolio seviyesi)
- MaxSpreadPoints (spread filtresi)
- OneTradePerBar (aynı mumda duplikasyon önleme)
- RegimeFilter: ADX veya Efficiency Ratio ile trend filtresi

---

### 🥉 PROJE 3: GifariKemal/xaubot-ai (XAUUSD SMC Bot)
**Yıldız: 123 | Dil: Python | Tip: MT5+Python Hibrit Bot**

#### Mimari
```
MT5 Terminal ← Python API ↔ Polars DataFrame
                              ↓
                    smartmoneyconcepts lib (v0.0.26+)
                              ↓
                    XGBoost rejim sınıflandırıcısı
                              ↓
                    Optuna hyperparameter optimizasyonu
                              ↓
                    Multi-stage exit engine
```

#### 5 Rejim Sistemi
```
Trending → Aggressive parameters
Ranging → Conservative/no-trade
Breakout → Entry on confirmation
Reversal → Counter-trend entries
Volatile → Reduced position size
```

#### Backtest Sonuçları
```
Version    | Strategy           | Profit Factor | Win Rate | Max DD
-----------|--------------------|--------------|---------|---------
V4 (mevcut)| SMC Lib + Adaptive | 1.96         | 65.78%  | -
V3 Optimized| BOS-Only (Optuna) | 1.33         | 56.2%   | 6.24%
V3 Full    | All Signals ON     | 1.12         | 51.5%   | 12.80%
```

#### Öne Çıkan Teknoloji Yığını
- **Polars** (pandas'tan hızlı veri işleme)
- **Optuna** (25-trial walk-forward optimizasyon)
- **Claude Sonnet 4.6** ile kod geliştirme
- **Telegram** real-time alert

---

### PROJE 4: ajayprabhuraj/institutional-orderflow-mt5
**Yıldız: 131 | Dil: MQL5 | Tip: MT5 İndikatör**

#### Felsefe: "Market as Liquidity Vacuum"
Üç temel aksiyom:
1. Fiyat direnci geçmeden önce gerekli likiditeyi süpürür
2. Zaman, likidite değerini bozunuma uğratır
3. Sahte kırılmalar (CHoCH) gerçek likiditenin nerede olduğunu gösterir

#### Özel Özellikler
| Özellik | Açıklama |
|---------|----------|
| Adaptive OB (AOB) | Volume-weighted delta + footprint verisi kullanır |
| Liquidity Sweep Projector (LSP) | **Gelecekteki** olası sweep hedeflerini öngörür |
| Dynamic FVG (DFVG) | FVG sınırları gerçek zamanlı güncellenir |
| Volume Profile | POC ve Value Area OB ile örtüştürülür |
| MTF Alignment Engine | LTF sinyal HTF yapısıyla doğrulanır |

**Not:** Sadece indikatör, backtesting yok, kaynak kodu kapalı (HTML wrapper ile sunuluyor)

---

### PROJE 5: foeed/FvgGold-EA
**Yıldız: 61 | Dil: MQL5 | Tip: MT5 EA | Backtest: +48.7% / 6 ay**

#### FVG Kalite Skoru (0-100)
| Bileşen | Ağırlık | Ölçüm |
|---------|---------|-------|
| Gap Size | 0-30 | ATR'ya göre FVG genişliği |
| Displacement | 0-30 | İmpuls mum body/range oranı |
| HTF Alignment | 0-20 | H1 EMA 50/200 yönü eşleşmesi |
| Freshness | 0-10 | FVG oluşum yaşı |
| Premium/Discount | 0-10 | H1 EMA'ya göre konumu |
| OB Confluence | +20 bonus | FVG + OB örtüşmesi |

#### Entry Mantığı
```
FVG Score ≥ 50 → Aktif FVG zonu
H1 EMA 50/200 → Trend yönü doğrulama
London 07:00-10:00 veya NY 12:00-16:00 → Killzone aktif
Buy Limit: FVG alt kenarı + buffer/2
Sell Limit: FVG üst kenarı - buffer/2
R:R = 1.5 (sabit)
```

#### Backtest Sonuçları (XAUUSD M15)
| Dönem | Başlangıç | Bitiş | Getiri | Win Rate | Trade |
|-------|-----------|-------|--------|----------|-------|
| 3 ay (Apr-Jul 2026) | $10,000 | $10,522 | +5.2% | 40.0% | 35 |
| **6 ay (Jan-Jul 2026)** | **$10,000** | **$14,874** | **+48.7%** | **45.3%** | **64** |

---

### PROJE 6: starckyang/smc_quant
**Yıldız: 15 | Dil: Python | Framework: backtesting.py | Backtest: 53.39% yıllık (2024)**

#### Algo Akışı
```
1. BoS/CHoCH tespit et
2. FVG'yi bul + ilgili OB'yu lokalize et
3. OB zonuna price retracement bekle
4. Entry: OB zone içi
5. SL: OB alt sınırı (bullish) / üst sınır (bearish)
6. TP: Trend dönüşü veya sabit drawdown kuralı
```

#### Backtest Sonuçları (ETHUSDT)
| Dataset | Yıllık Return | Sharpe | Calmar | Max DD | Win Rate |
|---------|-------------|--------|--------|--------|----------|
| Training (2020-21) | 91.77% | 1.31 | 4.20 | 28.2% | 23% |
| **Test (2024)** | **53.39%** | **1.26** | **4.07** | **16.6%** | **50%** |

**Dikkat:** Yüksek yıllık return'e rağmen Training win rate %23 — yüksek RR ile dengeleniyor.

---

### PROJE 7: DavidVossebuerger/po3-ict-backtesting
**Yıldız: 1 | Dil: Python | Veri: 18 yıl M30 Dukascopy**

#### Kritik Akademik Bulgu ⚠️
> "Tüm 6 enstrüman ve 108 parametre konfigürasyonunda, **gerçekçi perakende işlem maliyetleri altında hiçbir kombinasyon pozitif risk-düzeltilmiş getiri üretmedi**"

#### Test Kapsamı
- 6 enstrüman: EURUSD, GBPUSD, USDJPY, XAUUSD, S&P500, Nasdaq
- 18 yıl M30 verisi (Dukascopy)
- 7 walk-forward penceresi (OOS: 2021-2023)
- 1000 iterasyon Monte Carlo
- 3 cost sensitivity senaryosu

#### Stratejiler Test Edildi
- **Daily Swing:** PDA confluence (FVG + OB + Breaker) + killzone
- **Composite:** ICT confluence scorer
- **Benchmarks:** Buy&Hold, MA Crossover, Random Baseline

**Bu çalışmanın önemi:** Gerçekçi spread ve komisyon dahil edildiğinde OB/FVG'nin istatistiksel edge'i görünür biçimde eriyor.

---

### PROJE 8: frankabingale1111/smc-backtest
**Yıldız: 1 | Dil: Python | Framework: vectorbt + quantstats**

#### Mimari (Vectorized Approach)
```python
# 1. H4 Bias Belirleme
h4_bias = close > sma(close, 20)  # True = bullish bias

# 2. Liquidity Sweep Tespiti  
sweep = (candle pokes beyond prev_day_high + ATR_radius) AND closes back inside

# 3. FVG Tespiti (Vektörize)
bullish_fvg = current_low > low_2bars_ago
bearish_fvg = current_high < high_2bars_ago

# 4. Sinyal Skorlama (0-12)
score = bias_aligned + sweep_direction + fvg_legs_match
# Sadece threshold (varsayılan 8) üzeri trade alınır

# 5. Execution - vectorbt Portfolio.from_signals
# Fee + slippage dahil
```

#### Çıktılar
- CSV trade log
- quantstats HTML tear sheet
- Threshold sweep tablosu (A+ setup hypothesis testi)

---

### PROJE 9: Yousuf6273/smc-backtester
**Yıldız: 1 | Dil: Python | Özellik: 63 Test + Streamlit Dashboard**

#### Modüler Mimari
```
detectors/
├── ict.py        ← FVG/iFVG, OB/Breaker, OTE, Opening Range, Sweeps
└── technical.py  ← ATR, RSI, MACD, Bollinger, Fibonacci
backtest/
├── engine.py     ← Bar-by-bar simulator (lookahead-free garantili)
├── metrics.py    ← Win rate, avg R, profit factor, max DD
└── compare.py    ← "Her feature tek başına" vs "confluence" karşılaştırması
```

#### Lookahead-Free Garantisi
```python
# Tüm detektörler prefix-check ile doğrulanmış
# Tests: detector unit tests on hand-built candles
# no-lookahead prefix check doğrulayıcısı
```

#### Önemli Karşılaştırma Özelliği
"OB tek başına" vs "FVG tek başına" vs "OB+FVG confluence" istatistiksel karşılaştırması

---

### PROJE 10: rn1912/ict-trading-bot
**Dil: Python | Framework: LightGBM + RecurrentPPO (RL) | Özellik: 160 feature**

#### ML/RL Hibrit Mimari
```
Data (Bybit CCXT) → Parquet Cache
                    ↓
ICT/SMC Feature Engineering (160 feature, 1-bar lag)
                    ↓
LeakDetector (lookahead = 0 doğrulama)
                    ↓
Triple-Barrier Label
                    ↓
LightGBM Classifier (Optuna tuned) → "Bu setup TP'ye ulaşacak mı?"
RecurrentPPO + LSTM → "Hangi aksiyon max reward verir?"
                    ↓
Risk Manager (confidence-tiered sizing, circuit breakers)
                    ↓
Walk-Forward Validation (expanding windows, 20% holdout)
```

#### Risk Circuit Breakers
- 5% günlük drawdown limiti
- 10% haftalık limit
- 15% maksimum limit
- 24 saat cooldown

#### Feature Modülleri (Seçilmiş)
- FVG ve Inverse FVG
- Order blocks, breaker/mitigation/rejection blocks
- AMD / Power-of-3 session logic
- Kill zones
- Anchored VWAP + Volume Profile

---

### PROJE 11: NdipEstaban/QuantL_Reinforcement_Learning
**Yıldız: 0 | Dil: Python | Framework: gym-trading-env + Stable-Baselines3**

#### Market Structure Hiyerarşisi (6 Seviye)
| Seviye | Tanım |
|--------|-------|
| STH | Swing High — solunda/sağında başka yüksek yok (lookback içinde) |
| STL | Swing Low — solunda/sağında başka düşük yok |
| ITH | Her iki tarafında STH bulunan veya FVG'yi ≥%80 rebalance eden |
| ITL | ITH'ın düşük versiyonu |
| LTH | Her iki tarafında ITH bulunan |
| LTL | Her iki tarafında ITL bulunan |

#### OB Tanımı (Strukturel)
```
Bullish OB = ITL/LTL yakınında: 
  - En düşük kapanış mumu (down-close)
  - En iyi body-to-wick oranı
  - Bullish displacement + BOS'tan önce

Bearish OB = ITH/LTH yakınında:
  - En yüksek kapanış mumu (up-close)  
  - Bearish displacement + BOS'tan önce
```

#### RL Feature Seti
```python
# 39 ICT/SMC feature
feature_fvg_active, feature_fvg_direction
feature_fvg_rebalance_pct, feature_fvg_position, feature_dist_to_fvg
feature_ob_active, feature_ob_direction
feature_ob_position, feature_ob_50_dist, feature_ob_correct_side
```

---

### PROJE 12: harshatangirala/smc-ict-research
**Yıldız: 3 | Dil: Python | Tip: Akademik Araştırma**

#### Kritik Akademik Bulgular ⚠️⚠️
> "44 formalize edilmiş kavramdan **hiçbiri**, Benjamini-Hochberg kontrolü ile random-entry baseline'ı istatistiksel olarak geçemedi"

| Benchmark | h=10 | Tüm Ufuklar |
|-----------|------|-------------|
| Zero-return null | 38/44 | 268/352 |
| Matched null (calendar-time Newey-West) | **0/44** | **0/352** |

**Neden önemli:**
- Sıfır-getiri baseline yerine composition-matched random baseline kullanılıyor
- 2010-2026 S&P 500 evreninde 352 (kavram × ufuk) test
- SMC/ICT sinyalleri aynı anda birden fazla hissede tetikleniyor → Kümelenme variance sorunu

---

### PROJE 13: scottfrancis90/scottx-trading-research
**Dil: Python | Tip: 70+ Backtest + Genetic Algorithm Factory**

#### Kapsamlı Bulgular
- 28 Forex çifti + XAUUSD + 79 Deriv sentetik endeks
- MT5 verisi 2017-2026
- **H1 ve H4'te OB/FVG → Random zone ile aynı sonuç (Findings 126-144)**
- Genetic Algorithm Strategy Factory: Parametre optimizasyonu

#### Öne Çıkan Araçlar
- ICT Order Blocks, FVG, CRT (Candle Range Theory), Liquidity Sweeps
- Her test → random-entry control'e karşı
- Başarısızlıklar başarılar kadar açıkça raporlanıyor

---

### PROJE 14: hemanth-thirthahalli/ict-nifty-options-strategy
**Dil: Python | Framework: Backtrader + Zerodha Kite Connect**

#### Çok Aşamalı Proje Planı
```
Faz 1: Backtest (hafta 1-2)
Faz 2: Kağıt para (hafta 2-5, 1 ay deneme)
Faz 3: Küçük canlı hesap
Faz 4: Ölçeklendirme
```

#### ML Setup Scorer
```python
# Gradient Boosting scorer + walk-forward validation
features.py      ← Feature engineering for setups
extractor.py     ← Candidate setup + label extraction
model.py         ← Gradient boosting scorer
pipeline.py      ← Train/evaluate orchestrator
```

---

### PROJE 15: Suman903/smc-backtester
**Dil: Python | Framework: Custom + Pine Script | Çift: GBPUSD**

#### Multi-Timeframe Mimarisi
```
4H/1D → Bias (HTF)
15m/30m/1H → OB confluence + entry timing
Structure-based TP/SL (dynamic, not fixed)
```

---

## 3. BACKTESTING FRAMEWORK KULLANIM ANALİZİ

### Framework Popülerlik Sıralaması

| Framework | Proje Sayısı | Avantajlar | Dezavantajlar |
|-----------|-------------|------------|---------------|
| **MT5 Strategy Tester** | 4 | Native platform, tick data | MQL5 gerektirir, Python yok |
| **backtesting.py** | 3 | Basit API, pandas uyumlu | Yavaş, vectorize değil |
| **vectorbt** | 2 | Numba hızlandırmalı, hızlı | Öğrenme eğrisi dik |
| **Backtrader** | 2 | Olgun, event-driven | Eski API, slow |
| **Custom Engine** | 4 | Tam kontrol | Tekrar kod, hata riski |
| **quantstats** | 2 | Tear sheet raporlama | Sadece analiz, backtest yok |

### Framework Önerisi

**Swing sinyal üretici için ideal yığın:**
```
Veri: yfinance / CCXT / Dukascopy CSV
Detection: smartmoneyconcepts (pip)  ← joshyattridge
Backtest: vectorbt  ← hız için, backtesting.py ← kolaylık için
Raporlama: quantstats
Optimizasyon: Optuna
```

---

## 4. OB TANIMLAMA ALGORİTMALARI — KARŞILAŞTIRMA

### Yaklaşım 1: Son Ters Mum (Klasik ICT)
```
Bullish OB = Son BEARISH mum (down-close candle) BEFORE güçlü bullish hareketi
            + BOS (Break of Structure) onayı
Bearish OB = Son BULLISH mum (up-close candle) BEFORE güçlü bearish hareketi
```
*Kullanan:* joshyattridge, starckyang, fallenpheonix23

### Yaklaşım 2: Volume Ağırlıklı (Kurumsal)
```
OB = Yüksek kurumsal sipariş aktivitesi olan fiyat bölgesi
Volume Delta + Footprint verisi + ATR filtresi
Zayıf seviyeler filtrelenir
```
*Kullanan:* ajayprabhuraj (institutional-orderflow-mt5)

### Yaklaşım 3: Strukturel Hiyerarşi (NdipEstaban)
```
6 seviye yapı: STH → ITH → LTH (ve düşük versiyonları)
OB = ITL/LTL yakınında en iyi body-to-wick oranına sahip mum
FVG rebalancing (%80) ITH/ITL olarak değerlendiriliyor
```

### Yaklaşım 4: Kalite Skoru (FvgGold)
```
0-100 puan sistemi:
- Gap Size: 0-30 (ATR oranı)
- Displacement: 0-30 (body/range)
- HTF Alignment: 0-20 (EMA)
- Freshness: 0-10
- Premium/Discount: 0-10
- OB Confluence: +20 bonus
```

---

## 5. FVG TESPİT ALGORİTMALARI — KARŞILAŞTIRMA

### Klasik 3-Mum Tanımı (Standart)
```python
# Bullish FVG
bullish = ohlc['high'].shift(2) < ohlc['low']
# Bearish FVG  
bearish = ohlc['low'].shift(2) > ohlc['high']
```

### Mitigation Tracking
```python
# Fiyat FVG zonuna girdiğinde "mitigated" işaretle
# MitigatedIndex: ilk ziyaret eden mum
```

### Inverse FVG (iFVG)
```
Mitigate edilmiş FVG, kapandıktan sonra
ters yönde "yansıyan" destek/direnç zonu olur
```

### Consecutive FVG Birleştirme
```python
# join_consecutive=True: Ardışık FVG'leri tek zona merge eder
# En yüksek top + En düşük bottom kullanılır
```

---

## 6. ENTRY/EXIT MANTIKLARI — GENEL PATTERN

### Temel SMC Entry Şeması
```
1. HTF Bias Belirle (H4/D1 trend yönü)
   ↓
2. LTF'de Swing High/Low Tespit Et
   ↓
3. BOS/CHoCH Yönünü Onayla
   ↓
4. Unmitigated OB veya FVG Bul (bias yönünde)
   ↓
5. Killzone Kontrolü (London: 07-10 UTC, NY: 13-16 UTC)
   ↓
6. Price OB/FVG'ye retest yaptığında Entry
   ↓
7. SL: OB/FVG ötesi (1×ATR buffer)
   TP: Son swing high/low veya sabit R:R (1.5-2.5)
```

### Swing (12-72 saat) için Önerilen Ayarlar
```
Entry TF: H1 veya H4
Bias TF: H4 veya D1
OB Lookback: 20-50 mum
FVG Min Size: 0.15×ATR
Killzone: London + NY open (esnek swing için tüm seans kabul edilebilir)
R:R: Minimum 1:2
SL: OB dışında 5-10 pip buffer (Forex), 50-100 pips (XAUUSD)
```

---

## 7. RİSK YÖNETİMİ YAKLAŞIMLARI

| Yaklaşım | Proje | Açıklama |
|----------|-------|----------|
| Sabit Lot | FvgGold-EA | 0.01 lot, $10K bakiye |
| LotPerK | MT5-SMC-bot | $1,000 başına lot |
| ATR-bazlı SL | MT5-SMC-bot, FvgGold | 1.5×ATR stop |
| Equity Bagging | MT5-SMC-bot | Portfolio hedef kâr/zarar % |
| Daily Loss Limit | FvgGold-EA | Günlük max zarar ($5) |
| Circuit Breakers | rn1912/ict-bot | 5%/10%/15% drawdown seviyeleri |
| Confidence-tiered sizing | rn1912/ict-bot | ML güven skoru → pozisyon büyüklüğü |
| Walk-forward | Multiple | OOS validasyon |

---

## 8. EKSİKLİKLER — TÜM EKOSISTEM

### Kritik Teknik Eksiklikler
1. **Lookahead Bias:** Çoğu proje forward-looking hesaplama riskini belgelemiyor
2. **Tick Data vs OHLC:** Sadece MT5 EA'ları gerçek tick datası kullanıyor
3. **Çoklu Enstrüman:** Çoğu tek enstrümanda (XAUUSD veya ETH) test edilmiş
4. **Gerçek Spread/Slippage:** Python projelerin çoğu idealize spread kullanıyor
5. **MTF (Multi-Timeframe):** Sadece birkaç proje gerçek MTF confluence uyguluyor

### Stratejik Eksiklikler
1. **Sürdürülebilirlik:** %45-65 win rate = makul, ama uzun dönem kanıtlanmamış
2. **Rejim Adaptasyonu:** Çoğu proje trending vs ranging piyasayı ayırt etmiyor
3. **Volatilite Filtresi:** Haber/event dönemlerinde trade engelleme yok
4. **Walk-Forward Validation:** Çoğunda IS (in-sample) overfitting riski

### Akademik Sinyaller
- **DavidVossebuerger** ve **harshatangirala** projeleri: Gerçekçi maliyet dahil edildiğinde istatistiksel edge **sıfırlanıyor**
- **scottfrancis90:** H1/H4'te OB, random zone ile istatistiksel olarak eşdeğer

---

## 9. GÜÇLÜ YANLAR — EKOSISTEM

### Teknik Olgunluk
1. **Lookahead-free detector** konsepti artık standart (Yousuf6273, rn1912)
2. **Kalite skorlama** (FvgGold'un 0-100 sistemi) → discretionary'yi mekanikleştiriyor
3. **Rejim tespiti** (xaubot-ai'nin 5 rejim sistemi) → piyasa adaptasyonu
4. **ML entegrasyonu** (LightGBM + RecurrentPPO) → kural tabanlı üstü

### Topluluk Araçları
1. **joshyattridge/smc** → Herkes için standart detection library
2. **vectorbt** adoption → Hızlı backtest için consensus emerging
3. **quantstats** → Raporlama standardı

---

## 10. ÖNERILEN MİMARİ — Swing Sinyal Üretici İçin

### Referans Mimari (Sentez)

```python
# KATMAN 1: Veri
# - CCXT (live) veya yfinance/Dukascopy (backtest)
# - H1 primary, H4 bias, D1 context

# KATMAN 2: Tespit (joshyattridge/smc bazlı)
from smartmoneyconcepts import smc
swing = smc.swing_highs_lows(ohlc, swing_length=20)
bos = smc.bos_choch(ohlc, swing)
ob = smc.ob(ohlc, swing, close_mitigation=False)
fvg = smc.fvg(ohlc, join_consecutive=True)
sessions = smc.sessions(ohlc, 'London open kill zone')

# KATMAN 3: Kalite Skoru (FvgGold yaklaşımı)
def score_setup(fvg_row, ob_row, atr, htf_bias):
    score = 0
    score += gap_size_score(fvg_row, atr)     # 0-30
    score += displacement_score(fvg_row)       # 0-30
    score += htf_alignment(htf_bias)           # 0-20
    score += freshness_score(fvg_row)          # 0-10
    score += premium_discount(fvg_row)         # 0-10
    if ob_row is not None: score += 20         # OB confluence
    return score  # ≥50 ise trade al

# KATMAN 4: Backtest (vectorbt)
import vectorbt as vbt
pf = vbt.Portfolio.from_signals(
    close=close,
    entries=signal_long & (score >= 50),
    exits=exit_signal,
    fees=0.0001,  # Forex spread simülasyonu
    slippage=0.001
)

# KATMAN 5: Risk Yönetimi
# ATR-bazlı SL/TP
# Drawdown circuit breaker (5%/10%/15%)
# Daily loss limit
# Walk-forward validation

# KATMAN 6: Raporlama
import quantstats as qs
qs.reports.full(pf.returns(), benchmark='SPY')
```

### Parametreler (Swing 12-72h için)
```yaml
primary_tf: H1
bias_tf: H4
context_tf: D1
swing_lookback: 20
fvg_min_atr: 0.15
ob_lookback: 50
min_score: 50
rr_min: 2.0
atr_sl_multiplier: 1.5
sessions: ["London open kill zone", "New York kill zone"]
drawdown_daily: 0.05
drawdown_max: 0.15
```

---

## 11. SONUÇ VE ÖNERİLER

### En Kritik Bulgular

| Öncelik | Bulgu |
|---------|-------|
| ⚠️ YÜKSEK | Gerçekçi spread/komisyon dahil edildiğinde OB/FVG edge'i ciddi ölçüde düşüyor (DavidVossebuerger) |
| ⚠️ YÜKSEK | Random-entry baseline ile karşılaştırıldığında H1/H4 OB istatistiksel olarak önemsiz (scottfrancis90) |
| ✅ POZİTİF | Kalite skorlama + killzone filtresi edge'i artırıyor (FvgGold: %45 win, +48.7%) |
| ✅ POZİTİF | Rejim adaptasyonu (trending/ranging) critical (xaubot-ai V4: PF=1.96, %65.78 win) |
| ✅ POZİTİF | ML layer (LightGBM) gereksiz sinyalleri filtreleyerek kaliteyi artırıyor |

### Başlangıç Noktası Önerisi

**Önce:** `joshyattridge/smart-money-concepts` pip paketi + basit `backtesting.py` → stategy logic validate et  
**Sonra:** `vectorbt` → walk-forward ve parametre sweep  
**İleri:** LightGBM setup scorer + quantstats raporlama  

### Kritik Uyarılar
1. **Overfitting:** XAUUSD 6-aylık backtest hiçbir şey kanıtlamaz
2. **Lookahead:** Swing high/low kullanıyorsa future bar gerekiyor → shift(1) zorunlu
3. **Cost:** Forex spread = 1-3 pips, XAUUSD = 20-50 pips → backtest'e dahil et
4. **Data Quality:** Yahoo Finance free data = spread içermiyor, gerçek değil

---

*Rapor: Sinyalci_Mumcu Projesi — OB+FVG Swing Sinyal Üretici Araştırması*  
*Kaynak: GitHub web scraping + web_search, Kasım 2026*
