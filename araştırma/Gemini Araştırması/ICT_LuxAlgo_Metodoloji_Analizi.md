# ICT & Lux Algo Metodoloji Analizi
## OB+FVG Tabanlı AI Trade Sinyal Üreticisi İçin Araştırma Raporu

**Tarih:** Kasım 2024 | **Kaynak:** innercircletrader.net, luxalgo.com, TradingView, GitHub (Pine Script), YouTube transkriptleri

---

## 1. ICT — Inner Circle Trader (Michael J. Huddleston)

### 1.1 Order Block (OB) Tanımı

#### Bullish Order Block
- **Tanım:** Güçlü bir yükseliş hareketi (impulse) öncesindeki **son bearish mum**
- **4 Zorunlu Koşul:**
  1. İkinci mum (bullish), önceki bearish mumun LOW'unu kapar (aşağı wick tarar)
  2. İkinci mum, önceki bearish mumun HIGH'ının **üzerinde kapanır** (tam engulfment)
  3. OB zonu içinde veya hemen üstünde **düşük TF'de Fair Value Gap** oluşmuş olmalı
  4. Düşük TF'de **Market Structure Shift (MSS)** yukarı yönde teyit edilmeli
- **Zayıf OB kriteri:** FVG olmayan OB çok daha düşük olasılıklıdır

#### Bearish Order Block
- **Tanım:** Güçlü bir düşüş hareketi öncesindeki **son bullish mum**
- **4 Zorunlu Koşul:**
  1. İkinci mum (bearish), önceki bullish mumun HIGH'ını tarar
  2. İkinci mum, önceki bullish mumun LOW'unun **altında kapanır**
  3. OB zonu içinde veya hemen altında **düşük TF'de FVG** oluşmuş olmalı
  4. Düşük TF'de **MSS aşağı yönde** teyit edilmeli

#### OB Alt Türleri (2024-2026 Güncellemeleri)
| Tür | Açıklama |
|-----|----------|
| **Breaker Block** | Başarısız OB → Fiyat sweep'ten sonra tersine döner. **ZORUNLU:** Likidite sweep gerektirir |
| **Mitigation Block** | Sweep GEREKTIRMEZ; fiyat higher high veya lower low yapamaz |
| **Rejection Block** | OB üzerindeki uzun wick (gölge) reddini gösterir |
| **Propulsion Block** | Güçlü momentum OB'ları |
| **Hidden Order Block** | Gizli kurumsal bölgeler |
| **Suspension Block** | 2025 yeni model — geçici askıya alma seviyeleri |

> ⚠️ **2026 Önemli Güncelleme (7th Edition):** "Breaker için likidite sweep zorunludur, mitigation block için değil. Sweep yoksa Breaker yok." — Kritik ayrım netleştirildi.

---

### 1.2 Fair Value Gap (FVG) Tanımı

#### Temel Yapı
- **3 mumlu formasyon**: 1. ve 3. mumun high/low'ları arasında **örtüşmeyen boşluk**
- Bullish FVG: 1. mumun high'ı < 3. mumun low'u
- Bearish FVG: 1. mumun low'u > 3. mumun high'u

#### FVG Kalite Kriterleri
- Orta mum geniş body olmalı (impulse mum)
- Trend yönüyle uyumlu olmalı (HTF bias)
- Premium/Discount bölgesiyle örtüşmeli (Bullish bias → Discount FVG)
- Karmaşık/range bölgelerindeki FVG'ler güvenilmez

#### Giriş Noktaları (ICT Terminolojisi)
| Nokta | Açıklama |
|-------|----------|
| **IOFED** | FVG'nin tam kenarı (en agresif giriş) |
| **Consequent Encroachment** | FVG'nin %50 midpoint'i (en yaygın giriş) |
| **FVG Far Edge** | FVG'nin tam karşı kenarı (en muhafazakâr) |

#### FVG Ailesi (Variants)
| Variant | Açıklama |
|---------|----------|
| **First Presented FVG** | Günün/session'ın ilk FVG'si — en temiz delivery |
| **BISI** | Up-closed FVG (buy-side imbalance) |
| **SIBI** | Down-closed FVG (sell-side imbalance) |
| **Inversion FVG (iFVG)** | Kırılan ve polaritesi dönen FVG |
| **Implied FVG** | Wick'ler üzerinden implied boşluk |
| **Balanced Price Range (BPR)** | Karşı yönlü 2 FVG'nin overlap alanı |
| **Reaper iFVG** | 2025 yeni model — inversino FVG türevi |
| **Enigma FVG** | 2025 yeni model — özel imbalance yapısı |

---

### 1.3 HTF-LTF Konfluence Sistemi (Top-Down Analiz)

```
GÜNLÜK (1D) → Bias belirleme, PD Array işaretleme
    ↓
4 SAATLIK (4H) → HTF PD Array teyidi, premium/discount
    ↓
1 SAATLIK (1H) → Orta vadeli yapı, OB/FVG bölgeleri
    ↓
15 DAKİKA (M15) → Bias ve draw-on-liquidity context
    ↓
5 DAKİKA (M5) → Yapı bağlamı
    ↓
1-3 DAKİKA (M1-M3) → Giriş trigger'ı (MSS + FVG)
```

#### ICT 2024 Mentorship Modeli (Özelleşmiş Zincir)
- **M15:** Parent chart — bias ve liquidity draw
- **M5:** Yapı bağlamı
- **M1:** Entry trigger

---

### 1.4 Entry Trigger Modeli

#### Standart 3 Adımlı Giriş (Sweep → BOS/MSS → Retest)
```
1. LİKİDİTE SWEEP (EQH/EQL veya swing high/low)
   ↓
2. BOS / MSS (Market Structure Shift — sweep yönünün tersine)
   ↓
3. RETEST (OB veya FVG'ye geri dönüş)
   → Entry trigger: OB/FVG tap + düşük TF'de MSS
```

#### Silver Bullet Modeli (Time-Based)
| Pencere | NY Saati | GMT (Yaz) |
|---------|----------|-----------|
| London SB | 03:00–04:00 | 07:00–08:00 |
| NY AM SB | 10:00–11:00 | 14:00–15:00 |
| NY PM SB | 14:00–15:00 | 18:00–19:00 |

**Silver Bullet giriş sırası:**
1. Belirli 1 saatlik pencerede fiyatı izle
2. Likidite sweep → günün veya session high/low'unu tarar
3. FVG oluşumu (displacement sonrası)
4. FVG'ye retest + MSS teyidi
5. FVG içinden giriş (CE veya IOFED)

---

### 1.5 Stop Loss Mantığı

| Senaryo | SL Konumu |
|---------|-----------|
| **OB üzerinden giriş** | OB LOW'un 10–20 pip altı (bullish) veya OB HIGH'ın 10–20 pip üstü (bearish) |
| **FVG üzerinden giriş** | FVG'nin far edge'inin ötesi + küçük buffer |
| **MSS extreme** | MSS'in oluştuğu swing high/low'un ötesi |
| **ICT 2024 Modeli** | 08:30 NY sonrası oluşan high/low'un ötesi |

> ⚠️ **Klasik Hata:** OB'nin tam kenarına SL koymak — fiyat tipik retest spike'ta bu seviyeyi test eder.

---

### 1.6 Çalışma Timeframe'leri

| Kullanım Amacı | TF |
|---------------|-----|
| Günlük Bias | 1D, 4H |
| HTF PD Array | 4H, 1H |
| Yapı Bağlamı | M15, M5 |
| Entry Trigger | M5, M3, M1 |
| Scalping (SB) | M1–M3 |

---

### 1.7 ICT 2024–2026 Metodoloji Güncellemeleri

| Yıl | Güncelleme |
|-----|-----------|
| **2024** | 2024 Mentorship → M15/M5/M1 üçlü TF modeli, 08:30 NY Model, BISI/SIBI terminolojisi |
| **2024** | Relative Equal Highs/Lows kavramı öne çıktı |
| **2025** | Venom Model 2025, Reaper iFVG, Enigma FVG, Suspension Block, Unicorn Model + SMT divergence |
| **2026** | 7th Edition: BOS/CHoCH, CHoCH, IDM, CRT, SCOB — tüm bunlar **SMC community'den geldiği** gerekçesiyle çıkarıldı |
| **2026** | Breaker vs Mitigation Block ayrımı netleştirildi (sweep zorunluluğu) |
| **2026** | IPDA (Interbank Price Delivery Algorithm) modeli öne çıktı |

> ⚠️ **Kritik Not:** ICT 2026'da BOS, CHoCH, Inducement, SCOB gibi kavramların ICT metodolojisine ait **olmadığını** açıkça ilan etti. Bunlar SMC community ilaveleridir.

---

## 2. Lux Algo — @LuxAlgo

### 2.1 Genel Yaklaşım

Lux Algo, ICT metodolojisinin **algoritmik otomasyonunu** sağlar. TradingView'da tarihin en çok beğenilen (#1) indikatörüne sahiptir (165,000+ boost, Eylül 2026 itibariyle). ICT'yi "bir tıkla" uygulamaya dönüştürür.

> "LuxAlgo's SMC indicator became the first one-click automation of ICT's workflow, letting challengers map liquidity pools, order blocks, and market structure in seconds instead of hours."

---

### 2.2 OB Algılama Algoritması

**Algoritmik OB tespiti — Pine Script kodu analizi:**

```pinescript
// OB Filtresi (volatilite bazlı)
atr = ta.atr(200)
cmean_range = ta.cum(high - low) / n
ob_threshold = ob_filter == 'Atr' ? atr : cmean_range

// OB geçerlilik koşulu:
if (high[i] - low[i]) < ob_threshold[i] * 2
    // Volatilite altındaki mumlar OB olarak işaretlenir
    max := math.max(high[i], max)
    min := max == high[i] ? low[i] : min
```

**OB Türleri:**
- **Internal Order Blocks:** Swing yapısı içindeki daha kısa vadeli OB'lar (sensitivity: 5–49)
- **Swing Order Blocks:** Daha uzun vadeli swing'lerden üretilen OB'lar (sensitivity: 50–100)

**Mitigation Yöntemleri:** Close (default), Wick, Average
**OB Filtresi:** ATR veya Cumulative Mean Range (düşük veri durumlarında CMR önerilir)

**Volumetrik OB (Price Action Concepts):**
- OB içindeki alım/satım hacmi bar grafik olarak görünür
- Volume % metriği gösterilir (kurumsal aktivite teyidi)
- Mitigate olan OB'lar silinir; varsayılan olarak son 5 OB görünür

---

### 2.3 FVG Algılama Algoritması

**Pine Script implementasyonu:**

```pinescript
// FVG koşulları
bullish_fvg_cnd := src_l > src_h2       // 3. mumun low > 1. mumun high
    and src_c1 > src_h2                   // Orta mum high > 1. mumun high
    and delta_per > threshold             // Yüzdesel değişim eşiği
    and change_tf                         // TF değişimi (MTF için)

bearish_fvg_cnd := src_h < src_l2       // 3. mumun high < 1. mumun low
    and src_c1 < src_l2                   // Orta mum low < 1. mumun low
    and -delta_per > threshold            // Negatif yönde eşik
    and change_tf
```

**Auto Threshold (Otomatik FVG Filtresi):**
```
threshold = fvg_auto ? ta.cum(math.abs(change_tf ? delta_per : 0)) / n * 2 : 0
```
- Yüzde değişimi (delta_per) kümülatif ortalama × 2 üzerinden otomatik filtreleme
- Önemsiz FVG'leri otomatik filtreler

**FVG Türleri (Price Action Concepts):**
| Tür | Açıklama |
|-----|----------|
| FVG | Standart 3 mumlu imbalance |
| **Inverse FVG** | Tersine çevrilen FVG (2024'te eklendi) |
| **Double FVG (BPR)** | Çift FVG = Balanced Price Range (Ocak 2024'te eklendi) |
| **Volume Imbalance** | Hacim bazlı dengesizlik |
| **Opening Gap** | Seans açılış boşlukları |

---

### 2.4 HTF-LTF Konfluence Sistemi (Lux Algo Yaklaşımı)

**6 Adımlı Ticaret Planı:**

| Adım | Ne Bakılır | Araç |
|------|-----------|-------|
| **1. Bias** | Swing BOS/CHoCH → yön teyidi | Market Structure Engine |
| **2. Likidite** | EQH/EQL, günlük-haftalık high/low | Liquidity Pools |
| **3. Değer Bölgesi** | Discount (long) veya Premium (short) | Premium/Discount Bands |
| **4. Bölge İzolasyonu** | Yeni OB veya FVG | OB + FVG Scanner |
| **5. Teyit** | Internal BOS/CHoCH zone içinde, veya blok reddeden mum kapanışı | Internal Structure + Alerts |
| **6. Yönetim** | Giriş + SL (bloğun karşı tarafı) + TP (karşı likidite) | Alerts + MTF |

**Örnek Workflow (15M → 4H):**
```
4H CHoCH aşağı → Bearish bias
↓
Fiyat premium bölgeye çıkar → 4H bearish OB + 4H FVG üst üste gelir
↓
M15'e in → Internal BOS aşağı (zone içinde)
↓
Giriş: BOS mumunun kapanışında short
SL: OB'nin 5–10 pip üstü (veya 0.25 ATR)
TP1: En yakın bullish OB | TP2: Prior EQL sweep
```

**Stacked POI Yaklaşımı (Belgelenmiş Strateji):**
```
4H FVG
1H OB
1H FVG
↓
Hepsini harita olarak çiz, hangisini seçtiğini 5M'in söylemesine izin ver
```

---

### 2.5 Entry Trigger

**Lux Algo resmi yaklaşımı:**
- OB'ye fiyat döndüğünde: **Confirmation entries** (blok içinde internal BOS/CHoCH)
- FVG'de: **Retracement fill** + iç yapı değişimi
- Sweep + BOS + Retest üçlüsü temel mantık

**Lux Algo kendi eklentisi — Displcement Sweep Reversal (indikatör):**
> "Detects liquidity sweeps followed by a structural reversal supported by significant price displacement and a Fair Value Gap."

---

### 2.6 Stop Loss Mantığı

| Yöntem | SL Noktası |
|--------|-----------|
| **OB tabanlı** | OB'nin tam karşı tarafının ötesi |
| **Swing tabanlı** | Swing OB → strong high/low ötesi |
| **ATR tabanlı** | 0.25 ATR bloğun ötesi (15M+ için) |

---

### 2.7 Lux Algo 2024–2025 Güncellemeleri

| Tarih | Güncelleme |
|-------|-----------|
| Eyl 2024 | SMC indikatörü: Perf. iyileştirme, OB/FVG/EQH-EQL algılama güçlendirildi |
| Oca 2024 | PAC: **Inverse FVG** eklendi |
| Oca 2024 | **Double FVG** (BPR) eklendi; "Balanced Price Range" → "Double FVG" olarak yeniden adlandırıldı |
| Nis 2024 | PAC: OB volume placeholder'ları alert'lere eklendi |
| Ara 2024 | Alert Scripting (PAC) devreye alındı |
| Oca 2025 | Trend bazlı persistent placeholder'lar eklendi |
| May 2025 | "Any Imbalance Exited" condition eklendi |
| Tem 2025 | LUCID modülü tanıtıldı |
| Eyl 2025 | SMC: EQH/EQL alert düzeltmesi |
| Eyl 2025 | Tarih/saat placeholder'ları eklendi |

---

## 3. Karşılaştırmalı Analiz — ICT vs Lux Algo

| Kriter | ICT (Orijinal) | Lux Algo |
|--------|---------------|---------|
| **OB Tanımı** | Son karşı mum + 4 koşul + LTF FVG zorunlu | Volatilite filtreli (ATR/CMR) son karşı mum |
| **FVG Filtresi** | HTF bias + premium/discount bölge + MSS | Auto threshold (% değişim kümülatif ort × 2) |
| **HTF-LTF** | Günlük → 4H → 1H → M15 → M5 → M1 | 4H → M15 veya özelleştirilebilir |
| **Entry Trigger** | Sweep + MSS + OB/FVG retest | BOS/CHoCH zone içi + OB/FVG tap |
| **SL Mantığı** | OB extreme + 10–20 pip buffer | OB far side + 0.25 ATR |
| **Temel TF** | M5/M1 (intraday), 1H (swing) | 4H (bias), M15 (entry) |
| **Kullandığı Terim** | MSS (Market Structure Shift) | BOS, CHoCH (SMC terminolojisi) |
| **Volume** | Yok (fiyat aksiyon odaklı) | Volumetrik OB (PAC indikatöründe) |
| **Fark** | BOS/CHoCH ICT terminolojisi DEĞİL | BOS/CHoCH kullanır (SMC topluluğu karışımı) |

---

## 4. AI Trade Sinyal Üreticisi İçin Çıkarımlar

### 4.1 OB Tespit Algoritması

**Kritik Parametreler:**
```python
# Bullish OB tespiti
def is_bullish_ob(candle_1, candle_2, candle_3=None):
    """
    candle_1: Bearish OB mumu (son bearish)
    candle_2: Impulse mumu (engulfing bullish)
    """
    # Zorunlu koşullar
    engulfs_low = candle_2.low < candle_1.low        # Low sweep
    engulfs_high = candle_2.close > candle_1.high    # Üstte kapanış
    
    # OB zayıflık tespiti: LTF FVG yoksa düşük ağırlık
    has_ltf_fvg = check_ltf_fvg(candle_1.zone, ltf='5m')
    has_mss = check_mss_upward(candle_2, ltf='5m')
    
    score = 0
    if engulfs_low and engulfs_high: score += 50
    if has_ltf_fvg: score += 30
    if has_mss: score += 20
    
    return score >= 50, score  # (valid, confidence)
```

**Volatilite Filtresi (Lux Algo yaklaşımı):**
```python
atr_200 = ta.atr(200)
ob_valid = (candle.high - candle.low) > atr_200 * 0.5
# Çok volatil/küçük mumlar filtrelenir
```

### 4.2 FVG Tespit Algoritması

```python
def is_fvg(c1, c2, c3, bias='bullish', min_pct=0.0):
    """
    c1, c2, c3: Ardışık 3 mum
    bias: HTF bias (bullish/bearish)
    min_pct: Minimum yüzde değişim filtresi
    """
    if bias == 'bullish':
        gap = c3.low - c1.high                    # Gap miktarı
        is_valid = c3.low > c1.high               # Boşluk var mı
        pct_change = (c2.close - c2.open) / c2.open * 100
    else:
        gap = c1.low - c3.high
        is_valid = c3.high < c1.low
        pct_change = abs((c2.close - c2.open) / c2.open * 100)
    
    # Lux Algo auto-threshold yaklaşımı
    auto_threshold = cumulative_mean(pct_changes, n=500) * 2
    threshold = max(min_pct, auto_threshold)
    
    return is_valid and pct_change > threshold, gap
```

### 4.3 Konfluence Skoru (10 Faktörlü)

TradingView FVG+OB Quality Scorer metodundan:

| Faktör | Kontrol | Max Puan |
|--------|---------|---------|
| **1. Displacement/CISD** | Impulse mum body > %70 range, CISD? | 10 |
| **2. Liquidity Sweep** | BSL/SSL alındı mı? Swing pivot sweep? | 10 |
| **3. Premium/Discount** | Bullish → Discount (<50%), Bearish → Premium (>50%) | 10 |
| **4. Market Structure** | Trend yönüyle uyumlu BOS var mı? | 10 |
| **5. HTF Bias** | Günlük mum yönü uyumlu mu? | 10 |
| **6. OTE Fibonacci** | %62–79 retracement bölgesi? (70.5 ideal) | 10 |
| **7. FVG + OB Overlap** | Aynı bölgede FVG + OB üst üste? | 10 |
| **8. Volume** | Displacement hacmi 20 bar ortalamasının 3×'ı? | 10 |
| **9. Kill Zone** | Kill zone içinde mi? (09:30, 10:00, 14:00 NY) | 10 |
| **10. Stacked POI** | 4H + 1H OB/FVG üst üste? | 10 |

**Toplam 100 puan — Öneri:** ≥70 → "Yüksek" sinyal

### 4.4 Önerilen Mimari

```
HTF Analiz (D1, 4H)
├── Bias Belirleme (Daily OB + FVG → Bullish/Bearish)
├── Premium/Discount hesapla
└── Draw-on-Liquidity işaretle (EQH/EQL, prev high/low)

MTF Konfluence (1H, 4H)
├── OB Zonu bul (volatilite filtreli)
├── FVG Bul (auto-threshold)
└── Stacked POI kontrol (4H FVG + 1H OB üst üste?)

LTF Entry (M15, M5, M1)
├── Kill Zone zamanı kontrol
├── Liquidity Sweep tespit (swing high/low break + close back)
├── MSS/BOS teyidi (sweep yönünün tersine)
└── OB/FVG retest entry trigger

Risk Yönetimi
├── SL: OB extreme + ATR buffer
├── TP1: OTE %62 bölgesi
└── TP2: Karşı taraf OB/FVG
```

---

## 5. Özet ve En Önemli Çıkarımlar

### ICT Metodolojisinden
1. **FVG zorunluluğu:** OB + LTF FVG = Çok daha güçlü setup
2. **Liquidity Sweep zorunluluğu:** Sweep olmadan giriş düşük kaliteli
3. **Zaman bazlı filtre:** Kill Zone + Silver Bullet saatleri içinde trade → yüksek olasılık
4. **HTF bias hiyerarşisi:** Her şey üstten aşağı bağlanmalı (D1 → 4H → 1H → M5 → M1)
5. **SL buffer:** OB extreme'e çok yakın SL = stop avlanır

### Lux Algo Algoritmasından
6. **Volatilite filtresi:** ATR/CMR bazlı OB filtresi → küçük/gürültülü OB'ları eler
7. **Auto FVG threshold:** % değişim kümülatif ortalaması × 2 → gürültüsüz FVG
8. **Stacked POI:** 4H + 1H üst üste FVG/OB bölgesi → kurumsal destek kuvvetli
9. **Mitigation takibi:** OB fiyat tarafından kırılınca silinmeli (sadece fresh OB geçerli)
10. **Volume teyidi:** Volumetrik OB (hacim > ortalama 3×) → kurumsal aktivite teyidi

---

*Kaynak: innercircletrader.net, luxalgo.com, tradingview.com/script/CnB3fSph, github.com (Pine Script), YouTube transkriptleri*
*Araştırma tarihi: Kasım 2024*
