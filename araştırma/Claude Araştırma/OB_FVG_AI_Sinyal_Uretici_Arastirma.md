# OB+FVG Tabanlı AI Forex Sinyal Üreticisi — Kapsamlı Araştırma Raporu

> **Tarih:** Kasım 2026  
> **Hedef:** 12-72 saatlik swing pozisyon için Order Block + Fair Value Gap sinyal üreticisi  
> **Platform:** Python, platform-bağımsız, Forex majör + XAUUSD  

---

## 1. AKADEMİK / TEKNİK LİTERATÜR

### 1.1 Temel Akademik Çalışmalar

#### 📄 ICT/SMC Nicel Testleri (arXiv)

| # | Makale | Bulgu | URL |
|---|--------|-------|-----|
| 1 | **"Evaluating the Predictive Validity of ICT's AMD Model on CME NQ Futures"** — Veer Taylor (2026) | AMD sinyali günlerin %44'ünde ateşleniyor; trend yönüyle uyumlu hücrelerde %62-71 başarı (Cohen's h=0.23-0.43). **Trend rejimi bilmeksizin AMDin yönsel bilgi üretmediği kanıtlandı.** | [arXiv:2610.35887](https://arxiv.org/abs/2610.35887) |
| 2 | **"SMC/ICT Statistical Edge Research"** — harshatangirala (2026) | LuxAlgo Pine Script'ten Python'a çevrilen tüm SMC konseptleri S&P500 üzerinde istatistiksel olarak test edildi; MHC (multiple hypothesis correction) ile kenar tespiti | [GitHub](https://github.com/harshatangirala/smc-ict-research) |
| 3 | **"XAUUSD Trading AI: XGBoost + SMC"** — JonusNattapong (2025) | 23 feature (OB+FVG dahil), XGBoost sınıflandırıcı, 6 yıl backtest, %85.4 kazanma oranı iddiası (dikkatli yorumlanmalı — overfitting riski mevcut) | [HuggingFace Paper](https://huggingface.co/JonusNattapong/xauusd-trading-ai-smc-v2/raw/main/XAUUSD_Trading_AI_Paper.md) |

#### ⚠️ Kritik Bulgular
- **Taylor (2026)**: ICT konseptleri trend rejimine bağımlı; trendsiz piyasada sinyal gücü dramatik düşüyor
- **Agarwal (2023)** (alıntılanan): Power of 3'ü 14 forex çifti üzerinde 21 yıl test etmiş — pozitif sonuçlar
- SMC'nin akademik literatürdeki yeri hâlâ sınırlı; mevcut çalışmaların büyük bölümü preprint / practitioner odaklı

---

### 1.2 Piyasa Yapısı Tespiti — İlgili Teknik Makaleler

| Makale | İçerik | Kaynak |
|--------|--------|--------|
| "Staged Sliding Window Transformer for FX Anomaly Detection" (2026) | EUR/USD yüksek frekanslı veri üzerinde Transformer mimarisi: Acc=0.93, AUC=0.95; RF, LSTM, CNN'i geçiyor | [arXiv:2504.00287](https://arxiv.org/pdf/2504.00287) |
| "RegimeNAS: Regime-Aware Architecture Search" (2025) | Multi-TF feature + multi-head self-attention ile piyasa rejim tespiti (Trending/Ranging/High-Vol) | [arXiv:2508.11338](https://arxiv.org/html/2508.11338) |
| "Adaptive Regime-Aware RL for Portfolio Optimization" (2025) | KMeans ile latent rejim tespiti + PPO; custom Gym ortamı | [arXiv:2509.14385](https://arxiv.org/html/2509.14385) |

---

## 2. ML/AI YAKLAŞIMLARI

### 2.1 OB Tespiti İçin Makine Öğrenimi Modelleri

#### 🏆 Kullanılan Modeller (Öncelik Sırasıyla)

```
XGBoost (Gradient Boosting)  ← SMC/OB tespitinde en yaygın
LSTM                          ← Temporal bağımlılıklar için
Transformer (Staged/Windowed) ← FX anomali tespitinde SOTA
Random Forest                 ← Baseline / ensemble bileşeni
PPO / TD3 / SAC (RL)         ← Entry zamanlaması için
```

#### XGBoost — Neden Öne Çıkıyor?
- **JonusNattapong (2025)**: 23 feature + OB/FVG ile binary sınıflandırma
- **Springer (2026)**: LSTM vs XGBoost karşılaştırması — *"LSTM trending piyasalarda, XGBoost düzensiz ortamlarda daha iyi"*
- Hiperparametreler (kanıtlanmış başlangıç noktası):
```python
xgb_params = {
    'n_estimators': 200,
    'max_depth': 7,
    'learning_rate': 0.2,
    'scale_pos_weight': 1.17,  # sınıf dengesizliği için
    'objective': 'binary:logistic',
    'subsample': 0.8,
    'colsample_bytree': 0.8,
}
```

#### Transformer — FX Microstructure
- Staged sliding window + self-attention → çok ölçekli zaman özelliği
- OB/liquidity anomalisi tespitinde F1=0.91, AUC=0.95
- **Dezavantaj**: Yüksek hesaplama maliyeti, swing TF'de overkill olabilir

---

### 2.2 OB/FVG için Feature Engineering

#### Temel SMC Feature Seti (literatürden derleme)

```python
# ── Temel OB Detection Kriterleri ──
volume_spike       = current_volume > avg_volume * 1.5
range_expansion    = current_range > (swing_range) * 0.5
price_rejection    = abs(close - open) > current_range * 0.6

# ── FVG (3-mum imbalance) ──
bullish_fvg = (prev_high < curr_low) and (curr_low > next_high)
bearish_fvg = (prev_low  > curr_high) and (curr_high < next_low)

# ── SMC Swing Hiyerarşisi ──
# STH/STL → ITH/ITL → LTH/LTL (3 katman)
# BOS (Break of Structure): ITH/ITL kırılması
# CHoCH (Change of Character): LTH/LTL kırılması
```

#### 39 ICT/SMC Feature (GitHub RL Projesi — NdipEstaban, 2024)
Swing seviyeleri: STH, STL, ITH, ITL, LTH, LTL  
Olaylar: BOS (bull/bear), CHoCH (bull/bear)  
Bölgeler: Bullish OB, Bearish OB, Breaker Block, FVG  
Metrikler: OB güç skoru, FVG büyüklüğü, volume ratio  

**Kaynak**: [GitHub RL Bot — ICT/SMC Features](https://github.com/NdipEstaban/QuantL_Reinforcement_Learning)

---

### 2.3 Piyasa Yapısı (BOS/CHoCH) Tespit Algoritması

```python
# Mekanik BOS/CHoCH tanımı (Taylor 2026 / NdipEstaban 2024'ten)
def detect_market_structure(df, lookback=20):
    """
    STH/STL → ITH/ITL → LTH/LTL hiyerarşisi
    BOS  : kapanış fiyatı ITH üstünde (bullish) / ITL altında (bearish)
    CHoCH: kapanış fiyatı LTH üstünde (bullish) / LTL altında (bearish)
    """
    # Swing seviyeleri: sola ve sağa N mum içinde en yüksek/alçak
    for i in range(lookback, len(df)-lookback):
        window_left  = df['High'].iloc[i-lookback:i]
        window_right = df['High'].iloc[i+1:i+lookback+1]
        is_STH = df['High'].iloc[i] > window_left.max() and \
                 df['High'].iloc[i] > window_right.max()
        # ITH: sol ve sağda STH var
        # LTH: sol ve sağda ITH var
    # BOS  → ITH kırıldığında
    # CHoCH → LTH kırıldığında (daha güçlü sinyal)
```

---

### 2.4 RL ile Entry Zamanlaması

#### Kullanılan Framework

| Framework | Algoritma | Kullanım |
|-----------|-----------|----------|
| Stable-Baselines3 | PPO | En yaygın (NdipEstaban, JonusNattapong) |
| Stable-Baselines3 | TD3 | Sürekli aksiyon uzayı |
| Stable-Baselines3 | SAC | Off-policy, sample-efficient |
| gym-trading-env | Env wrapper | Özel Gym ortamı için |

#### XAUUSD RL Ensemble (2025)
PPO + TD3 + SAC ensemble → güven bazlı pozisyon boyutu  
6 piyasa rejimi otomatik tespit (ADX + trend yönü)  
**Kaynak**: [AI-XAUUSD-Trading HuggingFace](https://huggingface.co/JonusNattapong/AI-XAUUSD-Trading)

---

## 3. TEKNİK MİMARİ

### 3.1 Veri Pipeline

#### Granülarite Seçimi (Swing 12-72 saat için)

| Amaç | Timeframe | Açıklama |
|------|-----------|----------|
| Makro bias / rejim | **D1** | Piyasa yönü, trend/range tespiti |
| Kurumsal yapı | **H4** | Ana OB bölgeleri, önemli seviyeler |
| Yönsel konfirmasyon | **H1** | Dealing range, FVG |
| Entry | **M15** | Giriş zamanlaması, kesin OB temas |
| (Opsiyonel) Noise filtreleme | M5 | Anti-spike kontrol |

**En kanıtlanmış swing stack**: D1 → H4 → H1 → M15

#### Veri Kaynakları (Python, platform-bağımsız)

```python
# Ücretsiz / açık kaynak seçenekler
import yfinance as yf          # yfinance: majör Forex + XAUUSD
import ccxt                    # ccxt: 100+ borsa, kripto + spot
# MetaTrader5 (MT5 kuruluysa)
import MetaTrader5 as mt5      # Tick + OHLCV, gerçek zamanlı
# Databento (akademik, Taylor 2026'da kullanılan)
# Dukascopy / FXCM API (tick data için)
```

---

### 3.2 Multi-Timeframe Analiz Implementasyonu

#### Yaklaşım 1: Resampling (VectorBT PRO)
```python
# H1 veri çek → H4 ve D1'e yeniden örnekle
# Dezavantaj: look-ahead bias riski
from vectorbtpro import vbt
h1_data = vbt.Data.pull("EURUSD", timeframe="1h")
h4_data = h1_data.resample("4h")
```

#### Yaklaşım 2: Paralel Veri Çekimi (Önerilen)
```python
# Her TF'yi bağımsız çek, timestamp ile hizala
tfs = {"D1": "1d", "H4": "4h", "H1": "1h", "M15": "15m"}
data = {tf: yf.download("EURUSD=X", period="2y", interval=interval)
        for tf, interval in tfs.items()}
```

#### MTF Confluence Skoru (Opherium Dhenze Strategy)
```python
SCORE_WEIGHTS = {
    "h4_h1_alignment": 3,
    "d1_agreement": 2,
    "premium_discount": 2,
    "choch": 3,  # En yüksek ağırlık
    "bos": 2,
    "displacement": 2,
    "fvg": 2,
    "ob": 2,
    "fib_618_confluence": 2,
}
# Minimum eşik: 8-10 puan → işleme gir
```

---

### 3.3 Backtesting Engine Karşılaştırması

| Engine | Hız | Gerçekçilik | Canlı Trading | Durum | Swing için Öneri |
|--------|-----|-------------|---------------|-------|-----------------|
| **NautilusTrader** | ⚡⚡⚡⚡ (Rust) | ⭐⭐⭐⭐⭐ | ✅ Birinci sınıf | 🟢 Aktif | **En iyi genel seçim** |
| **vectorbt** | ⚡⚡⚡⚡⚡ | ⭐⭐⭐ | ❌ | 🟢 Aktif | Hızlı parametre optimizasyonu |
| **backtesting.py** | ⚡⚡⚡ | ⭐⭐⭐⭐ | ❌ | 🟢 Aktif | Hızlı prototip |
| **PyBroker** | ⚡⚡⚡ | ⭐⭐⭐⭐ | ❌ | 🟢 Aktif | ML + walk-forward |
| **QuantConnect LEAN** | ⚡⚡⚡ | ⭐⭐⭐⭐⭐ | ✅ | 🟢 Aktif | Çok varlıklı production |
| ~~Backtrader~~ | ⚡ | ⭐⭐⭐ | ⚠️ | 🔴 Durgun | **Kullanma (2023'ten beri güncelleme yok)** |

#### Önerilen İki Aşamalı Yaklaşım
```
Faz 1 (Araştırma)  → vectorbt    : 10.000+ parametre kombinasyonu saniyeler içinde
Faz 2 (Doğrulama)  → NautilusTrader : Tick gerçekçiliği, spread modeli, canlıya geçiş
```

---

### 3.4 Slippage ve Spread Modellemesi

#### Majör Forex için Ortalama Spread (backtest için)
```python
TYPICAL_SPREADS = {
    "EURUSD": 0.0001,   # 1 pip
    "GBPUSD": 0.0001,
    "USDJPY": 0.010,
    "XAUUSD": 0.30,     # 30 cent / troy ons
}
# Swing TF'de spread maliyeti küçük — kritik değil
# Slippage: H1+ TF için 1-2 pip yeterli model
```

---

## 4. RİSK YÖNETİMİ

### 4.1 OB Tabanlı Stop Loss Algoritması

```python
def calculate_ob_stop_loss(ob: dict, direction: str, atr: float,
                            buffer_pips: float = 0.0003) -> float:
    """
    OB'nin dışına + ATR buffer koy.
    Bullish OB: OB alt sınırının altı
    Bearish OB: OB üst sınırının üstü
    """
    if direction == "long":
        # OB alt kenarının altı (swing low + buffer)
        sl = ob['low'] - buffer_pips - (atr * 0.5)
    else:
        # OB üst kenarının üstü
        sl = ob['high'] + buffer_pips + (atr * 0.5)
    return sl
```

### 4.2 Liquidity Target (TP Mantığı)

```python
def calculate_liquidity_targets(df, current_price: float,
                                 direction: str) -> list:
    """
    Equal Highs/Lows → liquidity pools
    FVG midpoint → kısa vadeli hedef
    Opposing order block → uzun vadeli hedef
    """
    targets = []
    # 1. En yakın FVG midpoint (kısa TP)
    # 2. Önceki swing high/low (orta TP)
    # 3. HTF OB bölgesi (uzun TP)
    return targets
```

**Öneri**: 1:2 R/R minimum; 3 kademeli TP (1/3 → 1/3 → 1/3)

---

### 4.3 Pozisyon Boyutu

#### Kelly Criterion (ML güven skoru ile entegrasyon)

```python
def kelly_position_size(
    model_confidence: float,  # ML'den gelen 0-1 arası prob
    win_loss_ratio: float,     # ortalama kazanç / kayıp
    account_balance: float,
    max_risk_pct: float = 0.02,  # maksimum %2 risk
    kelly_fraction: float = 0.25  # 1/4 Kelly (güvenli)
) -> float:
    """
    Half/Quarter Kelly önerilir — full Kelly çok agresif.
    ML modeli güven skoru p olarak kullanılır.
    """
    p = model_confidence
    q = 1 - p
    b = win_loss_ratio
    
    full_kelly = (b * p - q) / b
    fractional_kelly = full_kelly * kelly_fraction
    
    # Güvenlik: asla %2'den fazla risk alma
    risk_pct = min(fractional_kelly, max_risk_pct)
    risk_amount = account_balance * risk_pct
    return risk_amount
```

**Literatür bulgusu**: Pratik öneri → `0.25 × Kelly` (quarter-Kelly)

---

### 4.4 Korelasyon Filtresi

```python
# Aynı anda açık pozisyon kuralları
CORRELATION_RULES = {
    # Yüksek korelasyon grupları — aynı anda max 1 işlem
    "USD_long_group":  ["EURUSD", "GBPUSD", "AUDUSD"],  # negatif USD korelasyon
    "USD_short_group": ["USDCHF", "USDJPY", "USDCAD"],  # pozitif USD korelasyon
    "SAFE_HAVEN":      ["XAUUSD", "USDJPY"],             # risk-off korelasyon
}
# Net exposure limiti: max 3 standart lot eşdeğeri
# XAUUSD + EURUSD aynı anda → sadece birini al
```

---

## 5. BAŞARILI HİBRİT SİSTEMLER

### 5.1 Rule-Based + ML Hibrit Yaklaşımlar

#### Katman 1: Rule-Based (Mekanik OB/FVG Tespit)
```
D1 bias → H4 OB tespiti → H1 FVG konfirmasyonu → M15 entry
(Deterministik, yorumlanabilir, overfitting yok)
```

#### Katman 2: ML Skoru (Entry Kalitesi Puanlama)
```
XGBoost / Random Forest → OB kalite skoru (0-1)
Özellikler: volume ratio, range expansion, body/wick oranı,
            HTF alignment, premium/discount location,
            FVG büyüklüğü, BOS/CHoCH konfirmasyonu
```

#### Katman 3: RL (Optimal Entry Zamanlaması)
```
PPO → M15 girdi → ne zaman gireceğini öğren
State: [OB_score, FVG_active, BOS_confirmed, session, spread]
Action: [hold, enter_long, enter_short, close]
```

**Referans implementasyon**: [NdipEstaban RL Bot](https://github.com/NdipEstaban/QuantL_Reinforcement_Learning)

---

### 5.2 Piyasa Rejimi Tespiti

#### ADX Tabanlı (Basit, Kanıtlanmış)
```python
def detect_regime(df, adx_period=14, adx_threshold=25):
    """
    ADX > 25: Trending (OB entry geçerli)
    ADX < 20: Ranging (OB güvenilirliği düşük, FVG öncelikli)
    """
    adx = ta.ADX(df['high'], df['low'], df['close'], adx_period)
    regime = np.where(adx > adx_threshold, "TRENDING", "RANGING")
    return regime
```

#### ML Tabanlı (Daha Sofistike)
```python
# KMeans / GMM ile latent rejim
# Kaynak: RegimeAware-PPO (GitHub: GabrielNixon)
# Features: volatility, ATR ratio, price position, volume trend
from sklearn.mixture import GaussianMixture
gmm = GaussianMixture(n_components=3)  # 3 rejim: bull, bear, range
regimes = gmm.fit_predict(features)
```

**XAUUSD 6 Rejim Modeli** (JonusNattapong, 2025):
1. Strong Bull (ADX>25, ↑)
2. Bull Trend (ADX 20-25, ↑)
3. Bear Trend (ADX 20-25, ↓)
4. Strong Bear (ADX>25, ↓)
5. Ranging (ADX<20)
6. High Volatility / News (ATR spike)

---

### 5.3 News/Event Filtresi

```python
# Yüksek volatilite dönemlerini filtrele
HIGH_IMPACT_NEWS_FILTER = {
    "NFP": "first_friday_month",          # Non-Farm Payroll
    "FOMC": "8x_per_year",                # Fed kararları
    "CPI": "monthly",                     # Enflasyon
    "XAUUSD_specific": ["COMEX_expiry"],  # Gold futures expiry
}

# Implementasyon: economic calendar API
# - https://economic-calendar.tradingview.com/events (ücretsiz)
# - investing.com/economic-calendar (scraping)
# Kural: NFP ±2 saat → pozisyon açma
```

---

## 6. ÖNERİLEN SİSTEM MİMARİSİ (ÖZET)

```
┌─────────────────────────────────────────────────────────┐
│                   VERİ PIPELINE                          │
│  yfinance / MT5 → D1, H4, H1, M15 OHLCV                │
└──────────────────────┬──────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────┐
│              RULE-BASED KATMAN                           │
│  • D1 bias tespiti (ADX + SMA200)                       │
│  • H4 Order Block tespiti (volume + range + rejection)   │
│  • H1 FVG tespiti (3-mum imbalance)                     │
│  • M15 BOS/CHoCH konfirmasyonu                          │
│  • MTF confluence skoru (8+ puan → trade zone)          │
└──────────────────────┬──────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────┐
│              ML SKORU KATMANI                            │
│  • XGBoost: OB kalite skoru (0-1 güven)                 │
│  • Piyasa rejimi: ADX veya KMeans/GMM                   │
│  • News filtresi: economic calendar                      │
└──────────────────────┬──────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────┐
│              RİSK YÖNETİMİ                               │
│  • SL: OB dışı + ATR buffer                             │
│  • TP: FVG midpoint, swing high/low, karşı OB           │
│  • Pozisyon boyutu: Quarter-Kelly (ML confidence input)  │
│  • Korelasyon filtresi: max 1 işlem/grup                 │
└──────────────────────┬──────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────┐
│              BACKTESTING                                  │
│  Faz 1: vectorbt (hızlı parametre taraması)             │
│  Faz 2: NautilusTrader (tick gerçekçiliği + spread)     │
│  Walk-forward validation (data sızıntısı önleme)         │
└─────────────────────────────────────────────────────────┘
```

---

## 7. PYTHON PAKETLERİ / KAYNAKLAR

### Hazır SMC Kütüphaneleri
```bash
pip install smartmoneyconcepts   # OB, FVG, BOS, CHoCH, Swing H/L
pip install vectorbt             # Backtesting (hızlı)
pip install nautilus_trader      # Backtesting (gerçekçi)
pip install stable-baselines3    # RL (PPO, TD3, SAC)
pip install gym-trading-env      # Trading Gym ortamı
pip install xgboost              # ML sınıflandırıcı
pip install ta-lib               # Teknik göstergeler
pip install yfinance             # Ücretsiz veri
```

### Referans GitHub Repoları
| Repo | İçerik |
|------|--------|
| [joshyattridge/smart-money-concepts](https://github.com/joshyattridge/smart-money-concepts) | `pip install smartmoneyconcepts` — OB, FVG, BOS, CHoCH |
| [NdipEstaban/QuantL_Reinforcement_Learning](https://github.com/NdipEstaban/QuantL_Reinforcement_Learning) | 39 ICT/SMC feature + PPO RL bot |
| [Suman903/smc-backtester](https://github.com/Suman903/smc-backtester) | MTF OB confluence backtester (15m/30m/1H/4H) |
| [harshatangirala/smc-ict-research](https://github.com/harshatangirala/smc-ict-research) | İstatistiksel kenar araştırması |
| [Ad1xon/AI-Algorithmic-Trading-Backtester](https://github.com/Ad1xon/AI-Algorithmic-Trading-Backtester) | MT5 + RF + SMC backtester |
| [goldendhenze/opherium-dhenze-gold-strategy](https://github.com/goldendhenze/opherium-dhenze-gold-strategy) | XAUUSD SMC + Fibonacci + MTF |

---

## 8. KRİTİK UYARILAR VE PİTFALLS

### ⚠️ Akademik Bulgulardan Çıkan Önemli Uyarılar

1. **Trend rejimi zorunlu**: Taylor (2026) kanıtladı — OB/FVG sinyalleri trend rejimine bağımlı; ranging piyasada güvenilirlik düşüyor.

2. **Overfitting riski yüksek**: %85.4 win rate iddiaları (JonusNattapong) in-sample olabilir. Walk-forward validation zorunlu.

3. **Look-ahead bias**: MTF analizi yanlış uygulandığında geleceği kullanan "mükemmel" sonuçlar çıkar. Her TF'de closed candle kullan.

4. **Backtrader kullanma**: 2023'ten beri güncelleme yok; NautilusTrader veya vectorbt tercih et.

5. **Full Kelly tehlikeli**: Quarter-Kelly (0.25×) kullan; full Kelly gerçek varyansı hesaba katmaz.

6. **XAUUSD spread**: H1+ TF'de spread etkisi küçük; tick/M1 testinde spread modeli kritik.

7. **SMC subjektifliği**: Mekanik kurallara çevirmek zor; threshold değerleri (volume spike 1.5x, range expansion 0.5) tartışmalı — sensitivity analysis yap.

---

## 9. SSRN / EK KAYNAKLAR

| Kaynak | URL |
|--------|-----|
| "Forecasting Stock Market Liquidity with ML" (RF, XGBoost, LSTM — German DAX + XAUUSD) | [ICFM 2025 PDF](https://www.icfm.ro/fs.icfm.ro/Paper03.FS2.2025.pdf) |
| "Self-augmenting RRL for Forex" (8 currency pair, Springer 2026) | [Springer](http://www.link.springer.com/article/10.1007/s40622-026-00479-x) |
| "LSTM vs XGBoost Hybrid Intraday Trading" (Springer 2026) | [Springer](http://link.springer.com/article/10.1007/s44163-026-01318-9) |
| "Regime-Switching RL for Crypto" (GMM + PPO) | [Springer PDF](https://link.springer.com/content/pdf/10.1007/s42521-024-00123-2.pdf) |
| ICT Liquidity Matrix MT5 (MQL5 Blog) | [MQL5](https://www.mql5.com/en/blogs/post/778995) |

---

*Rapor oluşturma: Kasım 2026 — Hermes Agent araştırması*  
*Dosya: `/opt/data/Sinyalci_Mumcu/research/OB_FVG_AI_Sinyal_Uretici_Arastirma.md`*
