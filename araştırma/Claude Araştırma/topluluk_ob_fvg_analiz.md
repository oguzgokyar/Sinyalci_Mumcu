# OB+FVG Algoritmik Trading — Topluluk Araştırması Raporu
> Kaynak: ForexFactory, Reddit (r/algotrading, r/Forex), TradingView, Discord/Telegram, akademik backtest çalışmaları  
> Derlenme: Kasım 2026

---

## 1. GENEL BULGULAR — Topluluk Konsensüsü

### A) Kutuplaşmış Görüşler
Topluluk ikiye bölünmüş durumda:

| Görüş Grubu | Argüman | Kaynak |
|---|---|---|
| **Şüpheciler (Algotrader çoğunluğu)** | "FVG ve OB, placebo seviyelerden istatistiksel olarak farklı değil" | r/algotrading — kapsamlı backtest çalışmaları |
| **Uygulayıcılar (Forex/Gold trader'lar)** | "XAU, DAX, NAS100'da gerçekten çalışıyor; ama bağlam kritik" | r/Forex, ForexFactory |
| **Orta yol** | "Mekanik tanımlarla test edilebilir; bazı özel konfigürasyonlar hayatta kalıyor" | r/algotrading, BuildAlpha |

---

## 2. BACKTEST BULGULARI — Sayısal Veriler

### 🔴 Olumsuz Sonuçlar (Büyük Çaplı Testler)

#### RipBacktest — EUR/USD 22 Yıl (2004-2026), 5dk Bar
```
Strateji: Liquidity Sweep + OB + FVG, 2R hedef
├── Agresif giriş (zona limit): -0.291 R/trade (13,544 trade)
├── Konservatif giriş (5dk kapanış sonrası): -0.171 R/trade (4,945 trade)
└── Maliyet öncesi: agresif ≈ 0 (break-even), sonra hep negatif
```
**Verdict:** "Buried — No proven edge"

#### r/algotrading — Order Blocks, TÜM Piyasalar (1 Yıl Testi)
- Python ile tam sistematik OB stratejisi
- 1m, 3m, 5m, 15m, 30m, 1H, 4H, 1D — tüm timeframe'ler
- Crypto, US Stocks, Futures, Forex — tüm piyasalar
- **Sonuç:** Çoğunlukla negatif; Forex yaklaşık break-even

#### Akademik Çalışma — S&P 500, 2010-2026 (Tangirala, 2026)
- 44 SMC/ICT detektörü, 496 hisse, 2.2 milyon event
- Composition-matched random entry karşı test
- **Sonuç:** 0/44 konsept herhangi bir horizonda random'ı geçemedi
- Önemli not: Zero-return null'a karşı 38/44 anlamlı görünüyor — baseline okuma hatası klasik tuzak

#### r/algotrading — 100+ Strateji, 700 Versiyon Testi
> "SMC (order block bounces, FVG, 50% retracement) 477 hisse, 4H chart, 2023-2026 test edildi. Win rate umut verici görünse de, aynı SL/TP ile random girişler benzer sonuç verdi. Strateji random'dan 3.8-16.5 baz puan daha kötü performans gösterdi."

#### StatOasis — ICT vs Coin Flip (SPY, QQQ, DIA, IWM)
| Entry | Beat Random | Best Variant Net |
|---|---|---|
| Order Block | 81.5% (SPY) | $110,039 |
| Fair Value Gap | 44.4% (SPY) | $100,388 |
| Liquidity Sweep | 33.3% | $68,897 |
| Buy-and-Hold | — | **$551,738** |
- Hiçbiri buy-and-hold'u geçemedi
- OB, en güçlü ICT ailesi (SPY'da majority of variants beat random)

---

### 🟡 Karışık/Nötr Sonuçlar

#### Dhaval Barot Araştırması (2026) — ES, NQ, GC Futures
- 7 yıl data, 40,000 FVG, 5m/15m/1H
- FVG'ler ölçülebilir bir reaksiyon gösterdi
- **Ancak:** Execution maliyetleri hesaba katınca güvenilir trading avantajına dönüşmüyor

#### r/algotrading — Placebo Testi
- Her gerçek FVG için aynı boyut/mesafede sahte zonlar oluşturuldu
- 14 ölçüm, 3 varlık, 3 TF, 2 dönem
- Fark < 1%, hiçbiri istatistiksel anlamlılığa ulaşmadı
- OB için 31 test — tutarlı fark yok

---

### 🟢 Olumlu Sonuçlar (Küçük Çaplı / Özel Konfigürasyonlar)

#### TebotechSignals — 150 Trade Karşılaştırması
| Model | Win Rate | Profit Factor |
|---|---|---|
| OB tek başına | 54% | 1.77 |
| FVG tek başına | 50% | 1.17 |
| OTE | 54% | 2.10 |
| **OB + FVG Confluence** | **69%** | **2.93** |
- 5 parite, 4 ay, 1:2 minimum R:R
- **XAU/USD en yüksek** (confluence: 75%)

#### GitHub — Entry Model Comparison (1H OTE Zone içi)
| Model | Win % | Expectancy | PF |
|---|---|---|---|
| CHoCH baseline | 17.9% | -0.259R | 0.59 |
| FVG | 27.6% | +0.070R | 1.16 |
| OB | 26.7% | +0.113R | 1.26 |
| **COMBO (FVG veya OB)** | **28.6%** | **+0.086R** | **1.22** |
| FVG + momentum filtre | 30.8% | +0.206R | 1.52 |

#### Canddle.ai — 300 ICT Varyant, 9/10 Para Kaybetti
- Hayatta kalan **%10** ortak özellikleri:
  - Killzone filtresi: **zorunlu** (London/NY)
  - 1H veya 4H — 15m altı hiçbiri geçmedi
  - Günlük max 2 trade limiti
  - FVG birincil giriş sinyali olarak (OB ikincil)
- En iyi varyant: ICT-047 (FVG + London KZ, GBPUSD 1H) — Win Rate: 54.2%, +4.7%/ay

#### Scribd — Pine Script SMC Backtest (Nifty50, BankNifty, BTCUSD, 2023-2026)
| Strateji | Win Rate | Profit Factor | Max DD |
|---|---|---|---|
| Temel OB | 65% | 1.8 | 14% |
| OB + FVG | 71% | 2.3 | — |
| Full SMC Automation | 76% | 2.9 | 7.8% |
| Multi-TF SMC | 79% | — | — |
> ⚠️ Dikkat: Küçük örneklem, in-sample optimizasyon şüphesi

---

## 3. FOREXFACTORY COMMUNITY

### Ana Thread'ler ve Bulgular

**"Order Block and Smart Money Concept MT5 EA Bots" (66 yanıt)**
- Topluluk gerçek çalışan EA yerine indicator paylaşıyor
- CPU yük sorunları (bazı EA'lar %60-100 CPU kullanıyor)
- Expired indicator şikayetleri yaygın
- Belirgin başarı hikayesi yok; paylaşılan rezultatlar parçalı

**"I will code your EAs and Indicators for no charge" (3900+ sayfa)**
- OB+FVG+SR kombine EA talepleri çok yaygın (Temmuz 2025)
- Ücretsiz kodlama yapılıyor ama gerçek performans verisi yok

**"The5ers EA: Automated ICT & Smart Money Trading on MT5"**
- ICT AI Signal MT5 EA: Market Structure + FVG + OB + Risk Management
- Dashboard: Swing/Internal structure, FVG, iFVG, BPR, Unicorn, SFP
- Gerçek hesap sonuçları: Indiana Gold — %4.4 ile %7.4 dönem getiri (küçük örneklem)

**"Smart Money Concept (SMC) and ICT Indicators MT4-MT5" (Mayıs 2024)**
- Paylaşılan ücretsiz indikatörler: Auto OB with BOS, Smart Market Structure
- Popüler dosyalar (binlerce indirme) ama performans verisi yok

**"Simple Manipulation Based Scalping"**
- London açılışı + FVG yöntemi manuel olarak işe yarıyor (traderclaim)
- Asian High sweep → FVG oluşumu → Giriş çerçevesi

---

## 4. REDDIT TOPLULUK TARTIŞMALARI

### r/algotrading — Dominant Görüşler

**En upvote alan bulgular:**
1. "SMC/ICT kavramları teknik analizi farklı isimle yeniden paketliyor"
2. "FVG ve OB mekanik olarak kodlanabilir ama edge kanıtlanamıyor"
3. "Backtest'te kârlı görünen her şey, aynı trade sayısıyla rastgele girişten karşılaştırılmalı"
4. "Her yeni filter eklediğinde geçmiş verilere fit ediyorsun, gelecek verileri tahmin etmiyorsun"

**Kritik uyarı (topluluk katkısı):**
> "Version 20 sonunda çalışıyorsa bu discovery değil, selection. Her attempt'i say."

### r/Forex — Pratik Deneyimler

**OB+FVG kullanan ve sonuç bildiren traderlar:**
- "OB + FVG DAX, XAU, NAS100'da iyi çalışıyor. Piyasayı gerçekten izlemek gerekiyor."
- "Gerçek anlamda çalışan tek şey: liquidity, order blocks, FVG. ICT/SMC terminolojisinden uzak dur."
- "FVG/OB sadece destek-direnç bölgesi. Gereksiz isimler."
- "5. prop firm hesabını patlattım — FVG/OB'a dayalı sistemi forward testlerdi iyi, canlıda değil."

**Blew 5th Prop Account thread:**
> "Stratejim: Günlük bias (equilibrium), confluence ile giriş, FVG/OB içinde giriş. Her backtest ve forward test başarılı görünüyordu. İlk gerçek işlemde ters gitti."

---

## 5. TRADINGVIEW — En Popüler OB+FVG Pine Script İndikatörleri

### Öne Çıkan Script'ler (2024-2025)

| Script | Özellik | Topluluk Puanı |
|---|---|---|
| **Order Blocks FVG + Volume Profile** (TheScalpingAnt) | OB + FVG + Volume Profile kombinasyonu | ⭐ Yüksek |
| **Order Blocks & FVGs (until tapped)** (SARANJEET14) | Swing RSI diverjans + MACD + VWAP | ⭐ Yüksek |
| **SMC BY KRV** | Multi-TF yapı + OB + FVG + Liquidity | ⭐ Yüksek |
| **Smart Order Blocks v2** | FVG-confirmed + Swing tabanlı ikili OB tespiti | ⭐ Yüksek |
| **OB/FVG + Volume Profile Confluence** | ATR tabanlı confluence toleransı | ⭐ Orta |
| **SMC Pro BTC - ICT OB & FVG** | BOS/CHoCH + OB + FVG backtest stratejisi | ⭐ Orta |

### TradingView Topluluk Ortak Yaklaşımı
- OB geçerliliği için **BOS veya CHoCH zorunlu**
- FVG'nin OB içinde oluşması **"Grade A" sinyal**
- **Mitigasyon**: Fiyat OB'a döndüğünde zone kaldırılır (zaten kullanıldı)
- **Multi-TF**: Daha yüksek TF OB için yön; daha düşük TF FVG ile hassas giriş

---

## 6. DISCORD & TELEGRAM TOPLULUKLAR

### Aktif Sunucular / Botlar

**SMC Trading Discord (15,000+ üye)**
- ICT/SMC odaklı en büyük Discord sunucusu
- Verified profitable analistler → sinyal paylaşımı
- Gerçek hesap track record: Yok (çoğunlukla paper/demo)

**Uluka Ultra MT5 EA (Discord + Telegram)**
- SMC tabanlı tam otomasyon: Liquidity Sweeps + OB + FVG + CHoCH + BOS
- "DNA fingerprint" ile trade'den öğreniyor (pazarlama dili)
- Her giriş Discord/Telegram'a anlık paylaşım
- Gerçek performans: Doğrulanmamış

**QUANTUM_NINJA / SMC ICT Alert Bot (HuggingFace)**
- Prodüksiyon kalitesi Telegram alert sistemi
- A+ Gate kriterleri:
  1. Market Structure Alignment (20 puan)
  2. Liquidity Event Quality (20 puan)
  3. Order Block Validity (15 puan)
  4. FVG Confluence (15 puan)
  5. Premium/Discount Positioning (10 puan)
  6. Session Timing (10 puan)
  7. Risk-to-Reward Ratio (10 puan)
- Toplam 100 üzerinden puanlama; alert format: `SCORE: 94/100`

---

## 7. BAŞARI KRİTERLERİ — Topluluktan Çıkan Ortak Bulgular

### ✅ En İyi Pratikler (Community Wisdom)

#### 1. KILLZONE FİLTRESİ — En Kritik Faktör
```
London Killzone:  07:00 - 11:00 UTC (en güçlü)
New York Killzone: 13:00 - 17:00 UTC (ikinci güçlü)
Asian Session:    ASLA (ICT setuplarda %2.1 geçiş oranı vs Killzone'da %18.4)
```
- Canddle.ai 300 varyant testinde: **Killzone filtresi olmayan hiçbir strateji hayatta kalmadı**

#### 2. TIMEFRAME HİYERARŞİSİ
```
HTF Bias:    Daily / H4 (yön belirleme, ana trend)
Konfirmasyon: H4 / H1 (BOS/CHoCH, OB tespiti)
Giriş:       H1 / M15 (FVG ile hassas giriş)
Gürültü:     M5 altı — HAYIR (çok fazla sahte FVG)
```
- Multi-timeframe yaklaşım olmadan OB+FVG edge değil gürültü

#### 3. OB+FVG CONFLUENCE ŞARTLARI (Grade A Setup)
1. HTF trend yönü ile uyum (Daily/H4 bias)
2. Önceki yüksek/düşük üzerinde **liquidity sweep**
3. Sweep sonrası **BOS veya CHoCH** oluşumu
4. OB ve FVG'nin **aynı bölgede örtüşmesi** (confluence)
5. Zone **dokunulmamış** (fresh, mitigated değil)
6. İşlem **killzone içinde**

#### 4. OB GEÇERLİLİK KURALLARI
- Son ters renkli mum (displacement öncesi)
- Displacement: güçlü impulsive mum (gövde/range oranı yüksek)
- OB'dan sonra **FVG oluşumu zorunlu** (en azından Grade A için)
- OB daha önce **hit edilmemiş** olmalı
- BOS olmadan OB geçersiz

#### 5. FVG KALİTE KRİTERLERİ
- 3 mumlu imbalance: Mum1 high < Mum3 low (bullish FVG)
- **Büyük FVG > Küçük FVG** (ATR'a göre ölçekle)
- **HTF FVG > LTF FVG** (H4 FVG, M15 FVG'den güçlü)
- OB içindeki FVG = **en yüksek kalite**
- Displacement volume spike ile birlikte (20 bar SMA'nın 1.5-3x üstü)

#### 6. RİSK YÖNETİMİ
- SL: OB low'unun altı (OB'yu tamamen geçersiz kılan seviye)
- Max 1-2 trade/gün (strateji geçiş oranı %22 artıyor)
- R:R minimum 1:2, hedef 1:3+
- Max %1 risk/trade
- Günlük kayıp limiti → oturumu kapat

---

## 8. SIK YAPILAN HATALAR — Topluluk Uyarıları

| Hata | Neden Başarısız? | Çözüm |
|---|---|---|
| Her mumu OB saymak | Seçicilik yok; kenar bulanıklaşıyor | BOS + FVG + mitigasyon durumu zorunlu |
| HTF bias olmadan işlem | LTF CHoCH'lar sürekli başarısız | H4/D1 yönüne hizala |
| Liquidity sweep beklemeden giriş | Gerçek kurumsal tetikleyici kaçırılıyor | SSL/BSL sweep'i bekle |
| Killzone dışı işlem | Sinyaller bozuk, spread/slippage kötü | Sadece London + NY |
| OB olmadan FVG girişi | Confluence avantajı yok | Her ikisini birden bekle |
| M5 altı timeframe | Çok gürültülü, sahte FVG çok | Min M15, tercih H1 |
| SL'yi zona içine koymak | Normal gürültü SL'yi tetikliyor | OB low'un altına koy |
| 20 varyant sonunda çalışan strateji | Overfitting, curve-fitting | Her attempt'i say; out-of-sample test et |
| Displacement olmayan OB | Kurumsal katılım kanıtı yok | Displacement güçlü impulsive mum zorunlu |
| Premium'da long, discount'ta short | Yüksekten alıp düşükten satıyorsun | Trend yönünde: long = discount, short = premium |

---

## 9. EN İYİ PERFORMANS GÖSTEREN VARLIKLAR

Topluluk konsensüsüne göre OB+FVG için en uygun piyasalar:

| Varlık | Neden? | Topluluk Görüşü |
|---|---|---|
| **XAU/USD (Gold)** | Yüksek likidite, kurumsal yapı net | ⭐⭐⭐ En güçlü |
| **NAS100** | Net institutional footprint | ⭐⭐⭐ Çok güçlü |
| **DAX (GER40)** | Temiz OB reaksiyonları | ⭐⭐ Güçlü |
| **GBP/USD** | London killzone'da en aktif | ⭐⭐ İyi |
| **EUR/USD** | Likit ama gürültülü | ⭐ Orta |
| **BTC/USD** | 24h = killzone mantığı bozuluyor | ⚠️ Dikkat |
| **US Stocks** | Kurumsal şeffaflık farklı | ⚠️ Karışık |

---

## 10. AI/ML + OB+FVG HİBRİT YAKLAŞIMLAR

### Toplulukta Öne Çıkan Yaklaşımlar

**1. Scoring/Puanlama Sistemi**
Birden fazla kriteri puanlayarak "A+ setup" filtrelemesi:
```python
score = {
    "market_structure": 0-20,
    "liquidity_event": 0-20,
    "ob_validity": 0-15,
    "fvg_confluence": 0-15,
    "premium_discount": 0-10,
    "session_timing": 0-10,
    "rr_ratio": 0-10
}
# Minimum 70+ = sinyal; 85+ = yüksek conviction
```

**2. OB Gradeleme Sistemi**
- **Grade A**: OB + FVG örtüşümü + volume spike
- **Grade B**: OB + volume spike VEYA FVG örtüşümü
- **Grade C**: Basit OB, confluence yok

**3. FvgGold-EA Skoru (GitHub)**
| Bileşen | Ağırlık | Ölçüm |
|---|---|---|
| Gap Boyutu | 0-30 | ATR'a göre FVG genişliği |
| Displacement | 0-30 | Impulsive mum gövde/range oranı |
| HTF Hizalama | 0-20 | EMA 50/200 yönü |
| Tazelik | 0-10 | FVG oluşum yaşı |
| Premium/Discount | 0-10 | H1 EMA'ya göre konumu |
| OB Confluence | +20 bonus | FVG + OB örtüşümü |

**4. Momentum Filtresi (Kritik Bulgu)**
GitHub backtest: FVG + momentum filtresi → **+0.206R expectancy, PF 1.52**  
(Filtresiz FVG: +0.070R)

---

## 11. AÇIK KAYNAK PROJELER VE KAYNAKLAR

### Çalışan/İncelenebilir Projeler
1. **FvgGold-EA** (GitHub: foeed) — XAUUSD MT5, FVG+OB+Killzone, MinScore=50
2. **SMC Liquidity Hunter** (GitHub: GdotAiM) — Full-stack web app, 302 test, 0 hata
3. **smc-ict-research** (GitHub: harshatangirala) — Akademik çalışma, Python, S&P 500
4. **scottx-trading-research** (GitHub) — 70+ backtest, ICT OB, FVG, CRT
5. **QUANTUM_NINJA** (HuggingFace) — Telegram alert bot, Python async, Redis

### Pine Script Kütüphanesi (TradingView)
- LuxAlgo SMC implementasyonu (en çok referans alınan)
- ICT Concepts Indicator [TFlab] — MT4 (Temmuz 2025)
- Smart Order Blocks v2 — FVG + Swing dual detection
- OB/FVG + Volume Profile Confluence — ATR filtreli

---

## 12. ÖZET — Sinyal Üreticisi İçin Çıkarımlar

### Kesinleşmiş Bulgular:
1. **OB+FVG confluence tek başına yeterli değil** — ek filtreler şart
2. **Killzone filtresi kritik** — olmadan %80+ başarısızlık oranı
3. **Multi-TF yaklaşım zorunlu** — tek timeframe = gürültü
4. **XAU/USD ve NAS100 en uygun** — kurumsal yapı daha net
5. **Confluence = edge** — tek OB veya tek FVG değil, ikisi birden
6. **Displacement kanıtı zorunlu** — impulsive hareket olmadan OB geçersiz
7. **Liquidity sweep öncesi beklenmeli** — gerçek kurumsal trigger bu

### Tartışmalı/Belirsiz:
- Mekanik (tamamen otomasyon) vs. diskreter (bağlam okuma) OB tespiti
- Out-of-sample gerçek edge var mı? (Büyük testlerde hayır, küçük/özel testlerde evet)
- Overfitting riski yüksek — parametre sayısı çok fazla

### Yapılmaması Gerekenler:
- M5 altı timeframe'de OB+FVG
- Killzone dışı işlem
- Confluence olmadan giriş
- Asian session'da ICT setup
- 20+ varyant test edip "buldum" demek
