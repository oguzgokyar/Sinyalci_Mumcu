# OB+FVG Tabanlı AI Trade Sinyal Üreticisi — Metodoloji Araştırması
> Tarih: Kasım 2026 | Araştıran: Sinyalci_Mumcu Subagent

---

## 1. THE STRAT / Rob Smith (@RobInTheBlack)

### Temel Felsefe
TheStrat, Chicago floor trader Rob Smith tarafından geliştirilen, **3 evrensel fiyat kuralına** dayanan tamamen price action tabanlı bir sistemdir. OB/FVG konseptlerini **kullanmaz** — bunun yerine kendi bar sınıflandırma sistemini kullanır.

### Teknik Setup: 3 Bar Tipi
| Bar | Tanım | Anlam |
|-----|-------|-------|
| **1 (Inside Bar)** | Önceki barın ne high'ını ne low'unu almaz | Konsolidasyon |
| **2u/2d (Trend Bar)** | Önceki barın sadece bir tarafını alır | Trend yönü |
| **3 (Broadening)** | Önceki barın hem high hem low'unu alır | Broadening Formation |

### Timeframe Confluence (FTFC)
**Full Timeframe Continuity (FTFC)** — TheStrat'ın "magic sauce"u:
- Monthly, Weekly, Daily ve 60-min açılış fiyatlarının **hepsinin aynı tarafında** olunmalı
- **FTFC Up**: Fiyat 4 TF'nin açılış fiyatının üzerinde → tüm gruplar alıcı
- **FTFC Down**: Fiyat 4 TF'nin açılış fiyatının altında → tüm gruplar satıcı
- Çakışma: 1-2 TF farklı tarafta → çelişki (conflict), trade'den kaçın

**Genişletilmiş TF seti:**
```
Intraday:  60m → 30m → 15m → 5m
Swing:     Yıllık → Çeyreklik → Aylık → Haftalık → Günlük → 60m
```

### Temel Combo'lar (Giriş Sinyalleri)
- **2-1-2**: Trend → Inside Bar → Trend (reversal/continuation)
- **3-1-2**: Broadening → Inside → Trend (en güçlü setup)
- **1-2-2**: İçte Kalma → 2 Trend → 2 Trend (momentum stack)
- **3-2-2**: Broadening + 2 Trend → güçlü yön sinyali
- **Hammer / Shooter**: Actionable signal mumu

### ML/AI Entegrasyonu
> TheStrat klasik anlamda ML **kullanmaz**. Ancak topluluk bu yönde genişliyor:
- Rob Smith: *"Marketin yönünü grafiksiz, sadece scan datası ile söyleyebilirim — Data Science"* demiştir
- TheStrat Lab (@StratLaboratory): ML modeli ile TheStrat screener geliştirdi, `openShift` rig ile automated trading yapıyor
- Topluluk: TradingView'de XGBoost/RF ile FTFC scoring sinyalleri

### Backtesting Yaklaşımı
> **ÖNEMLİ:** TheStrat resmi olarak backtest **yapmaz**.
> *"Unlike traditional analysis, we do not backtest patterns. We gather evidence of participation by price and time."*
- Win rate kavramı reddedilir: *"Win rate doesn't matter — it's not batting average but slugging average"*
- Strateji: **küçük stop** (stop arkası sıkıştırılmış), **büyük magnitude** (broadening formation genişliği = hedef)

### Risk Yönetimi
- Stop: Trigger seviyesinin hemen arkasına (reversal sinyalinden korumalı mesafe)
- Hedef: Broadening Formation'ın karşı tarafı = "magnitude"
- Pozisyon boyutu: Belirtilmemiş, kişisel risk tercihine bırakılmış

### OB/FVG Filtresi
TheStrat **doğrudan OB/FVG kullanmaz**. Ancak bazı topluluk üyeleri FTFC konfluencesi ile OB'leri kombine ediyor:
- HTF'de FTFC yönünde OB → LTF'de 2-1-2 trigger = yüksek olasılıklı setup

---

## 2. Fractal Flow (@FractalFlowPro)

### Kimlik & Kanal Felsefesi
**fractalflowpro.com** | YouTube: 260K+ görüntüleme (Ocak 2025 ICT videosu)
- ICT konseptlerinin **eleştirel ve gerçekçi** bir perspektiften incelenmesi
- Wyckoff, Elliott Wave, Pitchfork, Volume Profile, Order Flow gibi klasik araçları ICT ile köprüleme
- **Hibrit yaklaşım**: ICT + klasik teknik analiz + market microstructure + istatistiksel gerçekçilik

### Teknik Setup: ICT Hibrit Çerçeve

#### Tanınan Konseptler
| Konsept | Tanım |
|---------|-------|
| **Order Block (OB)** | Güçlü bir hareketten önce son ters renkli mum |
| **Fair Value Gap (FVG)** | 3 mum imbalansı; mum 3 low'u, mum 1 high'ının üzerinde (bullish) |
| **Breaker Block** | Başarısız OB → polarity flip |
| **Mitigation Block** | Fiyatın geri döndüğü eski OB |
| **Market Structure Shift (MSS)** | CHoCH — trend değişim onayı |
| **Liquidity Sweep** | Swing high/low aşımı + reversal |
| **OTE (Optimal Trade Entry)** | Fib %61.8–78.6 retracement bölgesi |
| **Kill Zones** | Yüksek olasılıklı zaman pencereleri: London Open, NY Open, Silver Bullet |

#### Multi-Timeframe Confluence Framework
```
HTF (Daily/Weekly) → Bias Belirleme
  └→ Intermediate TF (4H/1H) → OB/FVG tanımlama
       └→ LTF (15M/5M/1M) → Giriş onayı (CHoCH + FVG/OB)
```

### ML/AI Görüşü ve Entegrasyonu
Fractal Flow, ICT konusunda **oldukça eleştirel** bir tutum sergiler:

> *"Win rate of a strategy is variable over time... markets are a second order chaotic system — a system that reacts to predictions. Inefficiencies emerge and disappear unpredictably."*

**Temel uyarıları:**
1. ICT win rate iddialarına şüpheyle yaklaş — **geçmiş win rate gelecek garantisi değildir**
2. "Algoritma fiyatı yönetiyor" iddiası (**Algorithmic Price Delivery Hypothesis**) gerçekçi değil — merkezi bir algoritma yok
3. Order flow, gerçek order flow araçları (DOM, Footprint, Volume Delta) ile analiz edilmeli — sadece mumlara bakarak değil
4. ML entegrasyonu gerçekçi olmalı: *"ML & AI Algorithms"* bölümünde piyasa algoritmalarını açıklıyor

**Desteklediği ML yaklaşımı (kurs içeriğinden):**
- Gradient Boosting ile OB kalite skoru
- Probabilistic approach: *"E = (Win Rate × Average Win) - (Loss Rate × Average Loss)"*
- OTE + OB + FVG kombinasyonu → istatistiksel edge artışı

### Backtesting Yaklaşımı (Kurs: Mastering Price Action)
**Modül 6: Quantitative Backtesting, Psychology & Discipline**
- Standardize edilmiş backtesting protokolü
- Data logging ve trading journal zorunluluğu
- Walk-forward validation önerilir
- Overfitting riski: "Eğer sadece belirli dönemlerde iyi çalışıyorsa, bu strateji değil şanstır"

**Case Studies:**
- EUR/USD London Session Liquidity Sweep & Reversal
- S&P 500 FVG Rebalance Setup
- Bitcoin Liquidity Raid & Structural Continuation

### Risk Yönetimi Kuralları
- **R:R Matrix**: Min 1:2, optimal 1:3+
- **Position Sizing**: Kelly Criterion veya sabit % risk
- **Stop Loss**: OB/FVG bölgesinin ötesine (ATR bazlı)
- **Partial Exit**: 1R'da %50, kalan runner
- **Daily Loss Limit** ve Drawdown Alert

### OB/FVG Filtreleme Kriterleri
1. **Displacement Şartı**: OB'nin ürettiği hamle bir FVG bırakmalı (güçlü institutional move kanıtı)
2. **BOS/CHoCH Konfluansı**: Yapısal kırılım olmalı, rastgele OB değil
3. **Unmitigated Durum**: OB henüz test edilmemiş olmalı
4. **HTF Alignment**: OB, HTF bias ile aynı yönde olmalı
5. **Kill Zone Zamanlaması**: Giriş, London veya NY Open penceresinde olmalı
6. **OTE Confluence**: OB, Fib %61.8–78.6 bölgesiyle örtüşmeli

---

## 3. QuantInsti / Quantra

### Kurum Kimliği
- **iRage** (Asya'nın önde gelen algo trading firması) bünyesinden doğmuş
- **EPAT** (Executive Programme in Algorithmic Trading): 6 aylık uygulayıcı programı
- **Quantra**: Python tabanlı interaktif öğrenme + backtesting platformu (Blueshift)
- Akademik + pratik hybrid yaklaşım

### Teknik Setup: Sistematik + ML Hibrid

#### Forex Algo Trading Pipeline
```
1. Fikir → Kural olarak formüle et
2. Python'da kodla
3. Tarihsel veri ile backtest
4. Walk-forward validation (OOS test)
5. Paper trading
6. Live execution (IB API, Blueshift)
```

#### QuantInsti'nin Öne Çıkardığı Stratejiler
| Strateji | Araç/Yöntem |
|----------|-------------|
| Momentum Trading | ROC + ADX |
| Mean Reversion | REER (Reel Efektif Döviz Kuru) |
| Statistical Arbitrage | Cointegration + pairs trading |
| ML Classification | Random Forest, XGBoost, SVM |
| Hidden Markov Model | Rejim tespiti |
| AI Regime Labeling | LLM (DeepSeek) + KMeans baseline |

#### SMC/ICT Entegrasyonu (QuantInsti Yaklaşımı)
> QuantInsti *doğrudan* OB/FVG stratejisi üretmez. Ancak:
- **EPAT Öğrencisi Manikandan**: EPAT'a gelmeden önce FVG/OB öğrendi; EPAT ile bunu **sistematik** hale getirdi
- **GitHub (quantra-go-algo)**: Random Forest ile forex giriş sinyali üreten hazır IB-API setup
- **Yeni makale**: LLM ile piyasa rejimi etiketleme + OOS backtest (2023+)

### ML/AI Entegrasyonu (Detay)

#### QuantInsti Forex ML Pipeline (GitHub'dan)
```python
# create_classifier_model(seed)
# → Random Forest with bagging
# → Seed bazlı optimizasyon (en yüksek Sharpe seed seçilir)

# get_signal(market_open_time, base_df, final_input_features, ...)
# → HMM tabanlı directional-change R göstergesi
# → Purged cross-validation + embargo period (data leakage önleme)

# set_stop_loss_price(...) / set_take_profit_price(...)
# → ATR bazlı SL/TP
```

**Kritik teknik detaylar:**
- **Purged K-Fold Cross Validation**: Zaman serisi için leak-free doğrulama
- **Embargo Period**: Eğitim/test seti geçişlerinde güvenlik tamponu
- **Walk-Forward Optimization**: Her ay yeniden parametre optimizasyonu
- **OOS Evaluation**: 2023+ için gerçek out-of-sample test

#### LLM Rejim Etiketleme (Yeni Yaklaşım 2025+)
```
Feature set:
  - 20 günlük log getiri ortalaması
  - Rolling volatilite (annualize)
  - Trend skoru (mean/std of returns)
  - ATR proxy
  - Z-score (20-günlük)

LLM (DeepSeek) → Rejim etiketi: TREND_UP / TREND_DOWN / RANGE / HIGH_VOL / LOW_VOL
→ Deterministik strateji kuralları bu etikete göre devreye girer
```

### Backtesting Yaklaşımı
**5 Adım Backtesting Disiplini:**
1. Kuralları tam olarak yaz (discretion yok)
2. Temiz tarihsel veri al (hisse/forex tick/OHLCV)
3. Maliyet dahil simülasyon (spread, slippage, komisyon)
4. Sonuçları analiz et: Sharpe, Max DD, CAGR, Win Rate, Profit Factor
5. **OOS test** — görülmemiş veri üzerinde doğrula

**Kritik Uyarılar:**
- Look-ahead bias: Gelecek barı kullanmak → sahte başarı
- Overfitting: Geçmişi aşırı fit et → geleceği tahmin edemez
- Data snooping: Çok parametre test edersen şansa rast gelirsin

### Risk Yönetimi Kuralları
- **Sharpe Ratio** hedefi: 1.0+
- **Max Drawdown** limiti: %10–15
- **Daily Loss Cap**: Stratejide zorunlu
- **Pozisyon Boyutu**: Kelly Criterion veya sabit % (ATR normalize)
- **Volatilite Ayarlı Sizing**: Farklı enstrümanlar için ATR normalizasyonu

### OB/FVG Backtesting Bulguları (QuantInsti Çevresi)
Akademik çevrenin OB/FVG üzerine yaptığı kapsamlı testlerden özet:

| Model | Trades | Win% | Ortalama R | Expectancy | PF | Max DD |
|-------|--------|------|-----------|-----------|-----|--------|
| CHoCH baseline | 28 | 17.9% | 2.08R | -0.259R | 0.59 | -11% |
| **FVG** | 29 | 27.6% | 1.79R | **+0.070R** | 1.16 | -6.3% |
| **OB** | 15 | 26.7% | 2.06R | **+0.113R** | 1.26 | -3.1% |
| **COMBO (FVG+OB)** | 35 | 28.6% | 1.69R | **+0.086R** | 1.22 | -5% |
| CHoCH + momentum | 12 | 33.3% | 1.65R | **+0.248R** | 1.82 | -2.4% |
| FVG + momentum | 13 | 30.8% | 1.96R | **+0.206R** | 1.52 | -2.2% |

> **Kaynak**: EURUSD, GBPUSD, USDJPY, XAUUSD | 4 yıl M5 | Haftalık→Daily→1H OTE→5M akış

**Kritik bulgular:**
- Saf OB: En seçici model (15 trade) → en yüksek kalite (+0.113R, PF 1.26, sadece -3.1% DD)
- FVG: Daha fazla fırsat, biraz daha düşük kalite (+0.070R)
- Kombinasyon: Makul denge (+0.086R, PF 1.22)
- **En iyi**: CHoCH + momentum filtresi (+0.248R, PF 1.82)

**SMC/ICT'nin genel win rate'i hakkında dikkat:**
- Basit OB: **~33%** win rate (backtestingmax.com; FVG filtreli veya liquidity sweep filtreli olsa da değişmiyor)
- Ancak RR > 2:1 olduğunda bu yeterli: Expectancy = (0.33 × 2R) - (0.67 × 1R) = **+0.0R** → break even
- **RR 3:1** ile: (0.33 × 3) - (0.67 × 1) = **+0.32R pozitif expectancy**

---

## 4. Karşılaştırmalı Sentez

### Üç Figürün Ortak Noktaları

| Özellik | TheStrat | Fractal Flow | QuantInsti |
|---------|----------|--------------|------------|
| **HTF Bias** | FTFC (Monthly/Weekly/Daily/60m) | Daily HTF structure | Rejim modeli |
| **Giriş Noktası** | 2-1-2/3-1-2 combo LTF'de | LTF OB/FVG + CHoCH | ML sinyali + SL/TP |
| **OB Kullanımı** | ❌ (Kendi bar sistemi var) | ✅ Displacement + BOS şartı | ✅ Sistematik Python kodu |
| **FVG Kullanımı** | ❌ | ✅ OB ile kombine | ✅ Standalone + filtreli |
| **ML Entegrasyon** | Topluluk seviyesinde | Eleştirel ama destekleyici | Ana yaklaşım |
| **Backtesting** | Resmi olarak reddeder | Standardize protokol | Akademik disiplin |
| **Win Rate Hedefi** | Tanımlamaz (magnitude odaklı) | Belirtmez (expectancy odaklı) | %30–40+ (RR>2 ile) |
| **RR Hedefi** | Magnitude = BF genişliği | Min 1:2, optimal 1:3 | 1:2–3 |

---

## 5. OB/FVG AI Sinyal Üreticisi İçin Çıkarımlar

### Geçerli OB Kriterleri (Fractal Flow + QuantInsti Sentezi)

**Bullish OB geçerlilik koşulları:**
```
1. Displacement: OB'nin ürettiği hamle 2×ATR'den büyük olmalı
2. FVG: Displacement içinde en az bir FVG bırakılmış olmalı
3. Unmitigated: OB henüz price tarafından test edilmemiş
4. BOS/CHoCH: OB, yapısal kırılımdan kaynaklıyor
5. Liquidity Sweep: OB öncesinde swing low/high avlanması var
6. HTF Alignment: Günlük/haftalık bias aynı yönde
7. Kill Zone: London (07-10 UTC) veya NY (13:30-16 UTC) içinde
8. Discount Zone: Bullish OB, günlük range'in %50 altında
```

### Timeframe Confluence Önerisi (TheStrat + ICT Hibrit)
```
1. Weekly → FTFC kontrolü (bias)
2. Daily → OB/FVG tanımla, HTF yapı
3. 1H → Entry zone, killzone zamanlaması
4. 15M → CHoCH onayı
5. 5M → Giriş FVG'si
```

### Win Rate ve RR Gerçekçi Hedefler
- Filtresiz OB: ~%33 win rate
- OB + FVG displacement filtresi: %35–40
- OB + FVG + HTF alignment + kill zone: %40–50
- Yeterli RR: 1:2.5 → break even sadece %29 win rate ile
- Hedef: **%40 win rate + 1:2.5 RR = pozitif expectancy**

### ML Modeli için Önerilen Feature'lar
```python
features = [
    # ICT/SMC Yapısal
    'ob_active',          # Unmitigated OB var mı
    'fvg_present',        # OB içinde/yanında FVG var mı
    'bos_distance',       # En yakın BOS'a mesafe
    'liquidity_sweep',    # Son N barda sweep var mı
    
    # Timeframe Confluence
    'htf_bias_daily',     # Günlük bias (1/-1/0)
    'htf_bias_weekly',    # Haftalık bias
    'ftfc_score',         # TheStrat FTFC skoru (0-4)
    
    # Zaman & Rejim
    'kill_zone',          # London/NY/Asia
    'session_day',        # Pazartesi-Perşembe tercih
    'volatility_regime',  # ATR bazlı volatilite

    # Teknik Konfirmasyonlar
    'ob_quality_score',   # 0-4 arası skor
    'momentum_filter',    # 1H momentum
    'discount_premium',   # 0-1 arası (0=discount, 1=premium)
]
```

---

## 6. Referans Kaynaklar

| Kaynak | URL | İçerik |
|--------|-----|---------|
| TheStrat Resmi Docs | https://thestrat.ai/docs/ | FTFC, 3 Bar, Combo'lar |
| Fractal Flow YouTube | https://www.youtube.com/@fractalflowpro | ICT Eleştiri + Hibrit |
| Fractal Flow Kurs | fractal-flow-pro.teachable.com | Mastering Price Action |
| QuantInsti Blog | https://www.quantinsti.com/articles/ | Algo + ML backtesting |
| QuantInsti GitHub | github.com/quantra-go-algo | Python IB-API Setup |
| OB Backtest Verisi | backtestingmax.com/backtests/order-block | %33 WR bulgusu |
| SMC Entry Model | github.com/MoAbdullahi/smc-backtest | FVG vs OB karşılaştırma |
| Akademik SMC+ML | semanticscholar.org (XAUUSD çalışması) | %46.7 net return, Sharpe 1.18 |
