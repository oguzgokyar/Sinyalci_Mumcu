# OB & FVG Topluluk Deneyimleri, SMC Bot Tuzakları ve Başarı Formülleri

> **Araştırma Kapsamı:** ForexFactory, Reddit (r/algotrading, r/Forex), TradingView Pine Script topluluk kodları ve açık kaynak MT5/Python SMC projeleri.  
> **Derlenme Tarihi:** Kasım 2026  
> **Hedef:** Sinyalci Mumcu algoritmik sinyal motoru için sahadaki gerçek tecrübeler, kantitatif tuzaklar ve çalışan başarı modellerinin çıkarılması.

---

## 1. YÖNETİCİ ÖZETİ VE TOPLULUK KONSENSÜSÜ

Perakende trading topluluğunda Smart Money Concepts (SMC), Order Block (OB) ve Fair Value Gap (FVG) kavramları son yılların en popüler metodolojisi haline gelmiştir. Ancak algoritmik tarafa (EA / Bot geliştiricileri ve kantitatif analistler) geçildiğinde topluluk son derece net iki kampa ayrılmaktadır:

| Topluluk Segmenti | Bakış Açısı | Temel Argüman |
|---|---|---|
| **Kantitatif Analistler & r/algotrading** | Şüpheci / Negatif | "Ham OB ve FVG'ler istatistiksel olarak rastgele seviyelerden (placebo) farksızdır. Brüt 0.05R-0.07R civarındaki zayıf beklenti, spread ve komisyon düşüldüğünde tamamen erir." |
| **Manuel/Prop Traderlar (r/Forex, ForexFactory)** | Pozitif / Bağlamsal | "Metodoloji XAUUSD, NAS100 ve DAX'ta çalışıyor; ancak kilit nokta mekanik ezber değil, likidite avı ve seans zamanlamasıdır (Killzone)." |
| **Başarılı Bot Geliştiricileri (MT5 / Pine Script)** | Hibrit / Filtrelenmiş | "Tek başına OB veya FVG para kaybettirir. Sadece çoklu zaman dilimi (MTF), hacim/displacement eşiği, likidite süpürmesi (sweep) ve seans filtresiyle puanlanan (confluence) setuplar pozitif beklenti (expectancy) üretir." |

Topluluktan çıkan en kritik ortak ders: **Mekanik olarak her OB ve FVG'yi işleme alan hiçbir bot uzun vadede hayatta kalamaz.** Başarı, "neyi filtrelediğinizde" gizlidir.

---

## 2. FOREXFACTORY TOPLULUK TARAMASI VE EA GERÇEKLERİ

ForexFactory, perakende EA geliştiricilerinin en eski ve en büyük buluşma noktasıdır. "Order Block Algorithm", "FVG EA" ve "SMC Bot" konularındaki binlerce mesaj ve onlarca thread incelendiğinde şu dinamikler öne çıkmaktadır:

### A) Öne Çıkan Thread'ler ve Topluluk Talepleri
1. **"Order Block and Smart Money Concept MT5 EA Bots" (66+ yanıt):**
   - Topluluğun en çok aradığı şey tam otomatik MT5 SMC robotudur. Ancak paylaşılan botların %90'ı ya "aşırı optimize edilmiş (overfitted) backtest" sunmakta ya da demo hesapta birkaç hafta çalışıp gerçek hesapta batmaktadır.
   - Geliştiricilerin en çok şikayet ettiği konu: **CPU yükü ve gecikme (latency)**. Grafikteki geçmiş mumları tarayıp ZigZag/Swing tepe-diplerini ve OB kutularını her tick'te hesaplayan MQL kodları MetaTrader'ı kilitlemektedir.
2. **"The5ers EA: Automated ICT & Smart Money Trading on MT5":**
   - Prop firm (fonlama şirketi) hesaplarını geçmek için tasarlanan kurumsal EA modellerinde, basit tek gösterge yerine **"Dashboard & State Machine"** mimarisi kullanıldığı görülmüştür.
   - Bu EA'larda işlem açma şartı: Swing structure kırılımı (BOS) -> FVG veya OB bölgesine geri çekilme (retracement) -> Risk yönetimi (SL OB arkası + spread tamponu).
3. **"I will code your EAs and Indicators for no charge" (3900+ sayfa):**
   - MQL yazılımcılarına gelen en yaygın istek: *"Bana HTF trendine göre çalışan, FVG + OB kesişiminde limit emir atan bir bot yap."*
   - Yazılımcıların geri bildirimi: Kullanıcılar kuralları sözel olarak çok iyi anlatmakta ("fiyat kurumsal emir bölgesine gelince tepki verir"), ancak kodlamaya gelindiğinde "Hangi mum OB?", "Wick mi Body mi?", "Ne zaman geçersiz (mitigated) sayılır?" sorularına net mekanik yanıt verememektedir.

### B) ForexFactory Geliştiricilerinin Karşılaştığı Temel Zorluklar
- **Gecikmeli Pivot Tespiti (Lag):** Bir swing tepe/dip noktasının kesinleşmesi için sağında en az 2-3 mum kapanması gerekir. Bu da algoritmanın kırılımı (BOS/CHoCH) 2-3 bar sonra algılamasına ve agresif hareketin kaçırılmasına yol açar.
- **Haber Olaylarında Patlama:** Yüksek etkili haberlerde (NFP, CPI, FOMC) OB bölgeleri kağıt gibi yırtılmaktadır. ForexFactory topluluğunun geliştirdiği başarılı EA'ların (örneğin *Fornax Gold*, *Ultima Hybrid*) istisnasız tamamında **ForexFactory XML takvimine WebRequest ile bağlanıp haberden 30 dk önce ve sonra ticareti durduran haber filtresi** bulunmaktadır.
- **Telifli Göstergeler / DLL Dolandırıcılığı:** MQL5 Market ve ForexFactory'de satılan SMC botlarının birçoğu görsel olarak çok çekici grafikler çizmekte fakat gerçek hesapta Myfxbook bağlantıları 3-6 ay sonra devasa drawdown (%50-%70) ile kesilmektedir.

---

## 3. REDDIT (r/algotrading & r/Forex) KANTİTATİF ANALİZİ

Reddit'in r/algotrading topluluğu, SMC konseptlerini en sert matematiksel ve istatistiksel testlere tabi tutan gruptur.

### A) Büyük Çaplı Akademik ve Topluluk Backtestleri

#### 1. Tangirala (2026) — S&P 500 Kapsamlı SMC Testi
- **Kapsam:** 496 hisse senedi, 2010–2026 (16 yıl), 2.2 milyon olay, 44 farklı ICT/SMC detektörü.
- **Metodoloji:** Her SMC sinyali, aynı anda üretilen "rastgele giriş (random entry)" kontrol grubu ile karşılaştırıldı.
- **Sonuç:** **44 detektörün hiçbiri (0/44)** istatistiksel anlamlılık düzeyinde rastgele girişi geçemedi.
- **Kritik Hata Tespiti:** Sıfır getirili baseline'a (zero-return null) göre test edildiğinde 38/44 karlı görünüyordu. Ancak bu, piyasanın genel yukarı yönlü sürüklenmesinden (drift) kaynaklanıyordu; rastgele girişle karşılaştırıldığında edge sıfırlandı.

#### 2. r/algotrading — 100+ Perakende Stratejisi, 700 Versiyon Testi
- 477 hisse senedi üzerinde 4 saatlik grafiklerde test edildi.
- **Bulgu:** Order block sıçramaları ve FVG dolumları kağıt üzerinde yüksek kazanma oranı (%60+) gösterse de, aynı SL/TP oranına sahip rastgele girişler benzer sonuç verdi.
- Komisyon ve kayma (slippage) dahil edildiğinde Sharpe oranı negatife düştü.

#### 3. Placebo Bölge (Placebo Zones) Testi
- Bir r/algotrading araştırmacısı, tespit edilen her gerçek FVG ve OB için, grafikte rastgele mumlar üzerine aynı yükseklik ve mesafede **"sahte (placebo) kutular"** yerleştirdi.
- 14 farklı ölçümde, gerçek FVG'lerin sahte kutulara göre reaksiyon üstünlüğü **%1'den az** çıktı.
- **Çıkarım:** Fiyatın FVG veya OB bölgesinden dönmesi çoğu zaman o seviyenin kurumsal gücünden değil, fiyat serisinin doğal ortalamaya dönüş (mean reversion) eğiliminden kaynaklanmaktadır.

### B) r/Forex'teki Diskrete (Manuel) Başarı ile Botlar Arasındaki Uçurum
r/Forex topluluğunda *"5. prop firm hesabımı patlattım, backtest mükemmeldi ama canlıda battı"* başlıkları çok sıktır. Bunun temel sebepleri:
1. **Bağlam (Context) Kaybı:** Manuel bir trader günün makro temasını, DXY'nin (Dolar Endeksi) hareketini ve likidite havuzlarını gözle süzerken; basit bir bot yalnızca `Close > High[1]` gibi 3-5 mumluk kalıplara bakar.
2. **Inducement (Yemleme) Algısı:** Piyasa yapıcılar perakende trader'ların OB çizdiği yerleri bilerek test edip stop patlatır (stop hunt). Manuel trader stop sonrası dönüşü yakalayabilirken, bot stop olup devre dışı kalır.

---

## 4. SMC BOTLARININ DÜŞTÜĞÜ EN BÜYÜK 7 OVERFIT VE TASARIM TUZAĞI

Topluluk tecrübelerinden derlenen ve bir SMC botunu canlı piyasada iflasa sürükleyen 7 ölümcül tuzak şunlardır:

```
┌────────────────────────────────────────────────────────────────────────┐
│                   SMC BOTLARININ 7 ÖLÜMCÜL TUZAĞI                      │
├────────────────────────────────────────────────────────────────────────┤
│ 1. Lookahead Bias (Geleceği Görme Hatası - Zigzag/MTF Kaçağı)          │
│ 2. Selection Bias & Curve Fitting ("20. Denemede Çalıştı" Yanılsaması) │
│ 3. Likidite Tuzağı: Stop-Loss'u OB Sınırına Yapıştırmak                │
│ 4. Düşük Zaman Dilimi (M1/M5) Spread & Slippage İllüzyonu              │
│ 5. Piyasa Rejimi (Trend vs Range) Ayrımı Yapmamak                      │
│ 6. LLM Spagetti Kodu & Mitigasyon Durumunun Takip Edilememesi          │
│ 7. Asya / Düşük Hacimli Seanslarda Sinyal Aramak                      │
└────────────────────────────────────────────────────────────────────────┘
```

### 1. Lookahead Bias (Geleceği Görme Hatası)
- **Tuzak:** Python veya Pine Script'te swing tepe/dip noktalarını bulmak için `scipy.signal.argrelextrema`, ZigZag veya TradingView'de `request.security(..., lookahead = barmerge.lookahead_on)` kullanılması.
- **Gerçek:** Bu fonksiyonlar tepe noktasını belirlemek için o tepeden sonraki 2-5 barı kullanır. Backtest motoru sinyali geçmişteki tepe muma koyar; oysa gerçek zamanlı canlı işlemde o tepe henüz tepe olarak teyit edilmemiştir! Bu durum backtestte %80 kazanma oranı verirken canlıda anında çöker.

### 2. Selection Bias ve P-Hacking ("Versiyon 20" Tuzağı)
- **Tuzak:** Bot geliştiricisi parametreleri sürekli kurcalar: ATR çarpanını 1.5 yapar olmaz, 1.8 yapar, swing barını 5'ten 7'ye çeker, RSI filtresi ekler... 20. denemede karlı bir eğri bulur ve "Stratejiyi keşfettim!" der.
- **Gerçek:** r/algotrading topluluğunun vurguladığı gibi: *"Eğer 20 varyasyon denedikten sonra biri çalıştıysa, bir edge keşfetmediniz; sadece geçmiş verideki rastgele gürültüyü modellediniz (selection bias)."* Out-of-sample (örneklem dışı) veride bu strateji hemen çöker.

### 3. Likidite Tuzağı: Stop-Loss'u OB Kutusunun Hemen Altına Koymak
- **Tuzak:** ICT teorisinde öğretildiği gibi SL'yi tam OB mumunun en düşük seviyesine (low) koymak.
- **Gerçek:** Perakende botların hepsi emirlerini aynı seviyeye yığdığı için kurumsal algoritmalar bu seviyeyi birkaç pip/tick delip likiditeyi süpürür (inducement / turtle soup) ve ardından hedefe gider. Stop olan bot izlemekle yetinir.

### 4. Düşük Zaman Dilimi Spread ve Slippage İllüzyonu
- **Tuzak:** M1 ve M5 grafiklerinde 1:3 R:R oranıyla yüzlerce işlem üreten botlar tasarlamak.
- **Gerçek:** Kağıt üstünde 3 pip SL, 9 pip TP harika görünür. Ancak canlı piyasada:
  - Londra açılışında spread 0.8 pip'ten 2.5 pip'e fırlar.
  - Girişte 0.5 pip slippage, çıkışta 0.5 pip slippage yenir.
  - Toplam işlem maliyeti 3-4 pip'e ulaşarak teorik beklentiyi (+0.07R) tamamen negatife çevirir.

### 5. Piyasa Rejimi (Market Regime) Filtresinin Eksikliği
- OB ve FVG'ler trend piyasalarında harika bir geri çekilme (retracement) aracıdır; ancak yatay (range/consolidation) piyasalarda her iki yöndeki OB'ler de sürekli kırılır ve zikzak çizerek hesabı tüketir.

### 6. Mitigasyon (Tükenmişlik) Takipsizliği
- Bir kez test edilmiş (tapped/mitigated) bir OB'nin gücü %70 azalır. İki kez test edilen bir OB artık destek değil, likidite mıknatısıdır. Botların durumu bir State Machine ile yönetmemesi arka arkaya sahte sinyaller üretir.

### 7. Asya ve Ölü Seans İşlemleri
- Asya seansında hacim düşüktür; oluşan FVG'ler genellikle anlamsızdır ve Londra açılışındaki manipülasyon hareketiyle (Judas Swing) tamamen süpürülür.

---

## 5. KARLI KALAN ALGORİTMALARIN BAŞARI FORMÜLLERİ ("PÜF NOKTALARI")

Toplulukta ve açık kaynak kodlarda (FvgGold, SmartMoney MTF EA, Canddle.ai verileri) hayatta kalmayı başaran sistemlerin uyguladığı **6 altın kural**:

### 1. Çoklu Zaman Dilimi (MTF) Hiyerarşisi — "Top-Down" Yaklaşımı
Tek bir zaman dilimine bakan hiçbir sistem başarılı olamamıştır. Başarılı formül:
- **HTF (Daily / H4):** Yön tayini (Macro Bias), Piyasa Rejimi (Trend mi, Range mi?) ve Premium/Discount konumu.
- **MTF (H1 / M15):** Kilit Kurumsal Seviyeler (Major Swing High/Low, Likidite Havuzları BSL/SSL, Günlük/Haftalık En Yüksek-En Düşük Seviyeler PDH/PDL).
- **LTF (M5 / M1):** Tetikleyici (Displacement mumu, FVG oluşumu veya LTF CHoCH onayı).

### 2. Confluence (Bileşke) Puanlama Motoru (0-100 Skoru)
Başarılı botlar ikili (binary) "EVET/HAYIR" mantığı yerine puanlama motoru kullanır. 100 üzerinden en az 75 puan almayan hiçbir sinyal açılmaz:

```python
def calculate_confluence_score(setup):
    score = 0
    
    # 1. Likidite Süpürmesi (En kritik tetikleyici)
    if setup.liquidity_swept: 
        score += 25
        
    # 2. Deplasman ve Hacim Kalitesi
    if setup.candle_body_ratio > 0.70 and setup.candle_range > 1.8 * setup.atr:
        score += 20
    if setup.volume > 1.5 * setup.volume_sma20:
        score += 10
        
    # 3. FVG + OB Kesişimi (Unicorn Setup)
    if setup.fvg_overlaps_with_ob:
        score += 20
        
    # 4. Premium / Discount Uyumu
    # Bullish için Discount (< %50 Fib), Bearish için Premium (> %50 Fib)
    if setup.is_in_correct_pd_zone:
        score += 15
        
    # 5. Seans Zamanlaması (Killzone)
    if setup.session in ['London_Open', 'NY_Open']:
        score += 10
        
    return score # Minimum 75/100 işlem açılış eşiğidir
```

### 3. Deplasman (Displacement) İçin Katı Matematiksel Eşikler
Sadece renk değiştiren mum OB olamaz. Bir mumu kurumsal "Order Block" yapan şey arkasından gelen patlayıcı harekettir:
- **Gövde / Toplam Range Oranı:** En az `%70` (fitil küçük, gövde devasa olmalı).
- **ATR Çarpanı:** Mum boyu `> 1.5 * ATR(14)` veya `2.0 * ATR(14)`.
- **Hacim Spike'ı:** `Volume > 1.5 * SMA(Volume, 20)`.

### 4. Giriş ve SL/TP İnce Ayarları (Sniper Giriş Yerine Güvenli Giriş)
- **Giriş:** OB'nin uç noktasına körü körüne limit emir koymak yerine, **%50 Denge Noktası (Mean Threshold / Equilibrium)** hedeflenir. Bu, hem stop mesafesini daraltır hem de R:R oranını 1:2'den 1:3.5'e çıkarır.
- **SL Tamponu (Buffer):** Stop seviyesi OB'nin tam ucuna değil, `OB Extreme - (0.5 * ATR)` mesafesine konur. Bu sayede sahte wick süpürmelerinden korunulur.
- **Hedef (TP):** Sabit pip hedefi yerine karşı taraftaki likidite havuzu (Önceki Swing High veya SSL/BSL) hedeflenir.

### 5. Seans ve Killzone Filtrelemesi (Zamanlama Her Şeydir)
Canddle.ai'nin 300 ICT botu üzerinde yaptığı testte, **Killzone filtresi olmayan tek bir bot bile kar edememiştir**.
- **Londra Killzone:** 07:00 - 10:00 UTC (En yüksek hacim ve yapısal kırılımlar).
- **New York Killzone:** 12:00 - 15:00 UTC (Trend devamı veya Londra dönüşleri).
- **Asya Seansı:** Kesinlikle işlem yapılmaz; yalnızca Asya'nın en yüksek ve en düşük seviyeleri (Asian High/Low) Londra'da süpürülmek üzere işaretlenir.

### 6. Günlük İşlem Limiti ve Risk Disiplini
- Başarılı algoritmalar günde en fazla **1 veya 2 işlem** alır. Sık işlem yapan botlar hızla komisyona yenik düşer.
- Günlük %2 kayıptan sonra bot o gün için kendini tamamen kapatır.

---

## 6. TRADINGVIEW PINE SCRIPT TOPLULUK KODLARININ MİMARİ İNCELEMESİ

TradingView topluluğundaki açık kaynaklı göstergeler (özellikle LuxAlgo SMC, Zeiierman Ranked OBs, Smart Money Tracker JOAT, FibAlgo) incelendiğinde öne çıkan algoritmik mantıklar şunlardır:

### A) LuxAlgo Smart Money Concepts Mimari Analizi

LuxAlgo'nun resmi açık kaynak Pine Script v5/v6 kodundan çıkarılan kritik mekanikler:

#### 1. Swing Noktalarının Hesaplanması
LuxAlgo, klasik gecikmeli `ta.pivothigh()` yerine yönsel durum makinesi (`os` - oscillator state) kullanır:
```pinescript
swings(len) =>
    var os = 0
    upper = ta.highest(len)
    lower = ta.lowest(len)
    os := high[len] > upper ? 0 : low[len] < lower ? 1 : os[1]
    top = os == 0 and os[1] != 0 ? high[len] : 0
    btm = os == 1 and os[1] != 1 ? low[len] : 0
    [top, btm]
```
- `len = 5` parametresi iç yapı (internal structure), `len = 50` parametresi ise ana swing yapısı (swing structure) için kullanılır.

#### 2. Kırılım (BOS / CHoCH) ve Confluence Filtresi
Kırılımın geçerli sayılması için LuxAlgo mum gövdesinin seviyeyi geçmesini (`ta.crossover(close, swing_level)`) şart koşar. Ayrıca opsiyonel **Confluence Filtresi**:
```pinescript
bull_concordant = (high - math.max(close, open)) > math.min(close, open - low)
```
Bu koşul, kırılım mumunun üst fitilinin alt fitilinden büyük olmamasını, yani yukarı yönlü itici gücün (momentum) kapanışta korunduğunu denetler.

#### 3. Order Block Seçim Algoritması
LuxAlgo'da kırılım gerçekleştikten sonra algoritma geriye dönük olarak OB arar:
- Kırılım anı `n` ile kırılan swing seviyesinin oluştuğu bar `loc` arasındaki tüm barlar taranır.
- Boğa kırılımı için aralıktaki **en düşük dip (lowest low)** yapan mum tespit edilir.
- Ayı kırılımı için aralıktaki **en yüksek tepe (highest high)** yapan mum tespit edilir.
- **Volatilite Filtresi:** `high[i] - low[i] < ob_threshold * 2` koşulu ile anormal spike barları filtrelenir (burada `ob_threshold`, `ta.atr(200)` veya kümülatif ortalama range'dir).

#### 4. FVG Hesaplanması ve Otomatik Eşik (Auto Threshold)
Basit 3 mum kuralının ötesinde, gürültüyü engellemek için dinamik eşik formülü uygulanır:
```pinescript
delta_per = (close[1] - open[1]) / open[1] * 100
threshold = fvg_auto ? ta.cum(math.abs(delta_per)) / bar_index * 2 : 0
bullish_fvg = (low > high[2]) and (close[1] > high[2]) and (delta_per > threshold)
```
Bu sayede sadece piyasa ortalamasının en az 2 katı büyüklükte gövdeye sahip mumların bıraktığı boşluklar FVG olarak kabul edilir.

### B) Zeiierman ve FibAlgo: Dinamik Kalite Derecelendirmesi (UDT Koleksiyonları)
Modern Pine Script v6 göstergelerinde (Zeiierman Ranked OB, FibAlgo), tespit edilen her OB bir nesne (UDT - User Defined Type) olarak saklanır:
- `qualityScore` alanı sürekli güncellenir.
- Fiyat OB içine girdikçe (mitigation progress) kalite puanı düşürülür.
- Fiyat bölgeyi terk ettiğinde veya tamamen delip geçtiğinde kutu silinir veya **Breaker Block** statüsüne geçirilir.
- Array içindeki OB'ler `obs.sort(order.descending, sort_field = "qualityScore")` ile sıralanarak grafikte sadece en güçlü ilk 3-5 blok tutulur.

### C) Pine Script'teki Meşhur Gizli Hata: MTF Security Lookahead
Toplulukta yayınlanan yüzlerce "karlı" Pine Script stratejisinin sahte olmasının bir numaralı sebebi:
```pinescript
// TEHLİKELİ KOD:
[pdh, pdl] = request.security(syminfo.tickerid, 'D', hl(), lookahead = barmerge.lookahead_on)
```
`lookahead = barmerge.lookahead_on` parametresi kullanıldığında, günün en yüksek ve en düşük seviyesi günün ilk dakikasından itibaren biliniyormuş gibi simüle edilir. Bu hata düzeltildiğinde (`lookahead = barmerge.lookahead_off`), stratejilerin kar eğrisi anında eksiye dönmektedir.

---

## 7. AÇIK KAYNAK MT5/PYTHON PROJELERİNDEN KANITLANMIŞ MİMARİLER

Topluluk araştırmasında incelenen iki başarılı açık kaynak proje, Sinyalci Mumcu için doğrudan referans teşkil etmektedir:

### 1. SmartMoney MTF EA v2 (MQL5 / GitHub)
- **Varlık ve TF:** XAUUSD (Altın), M1 tetikleyici, M15 yapı, H4 trend.
- **Sonuç:** 434 işlem, %50 kazanma oranı, 1.20 Profit Factor, %43 net getiri.
- **Mimari:**
  - `UpdateHigherTimeframeStructure()`: H4 trend yönü (+1, -1, 0).
  - `CalculatePremiumDiscountZones()`: Fiyatın %50 denge seviyesine göre konumu ve OTE (%61.8 - %78.6 Fib) bölgesi.
  - `DetectLiquiditySweep()`: Önceki 10 barın en düşüğünün delinip anında yukarıda kapanması (`closePosition > 0.6` ve `lowerWick / body >= 2.0`).
  - `DetectConsolidationBreakout()` & `DetectInternalStructureShift()`.
  - Puanlama motoru ile toplam konfirmasyon sayısı kontrolü.

### 2. QUANTUM_NINJA / SMC ICT Alert Engine (Python / HuggingFace)
- Telegram üzerinden kurumsal kalitede sinyal üreten asenkron Python motoru.
- 7 kapılı (A+ Gate) değerlendirme sistemi:
  1. Market Structure Alignment (20 puan)
  2. Liquidity Event Quality (20 puan)
  3. Order Block Validity (15 puan)
  4. FVG Confluence (15 puan)
  5. Premium/Discount Positioning (10 puan)
  6. Session Timing (10 puan)
  7. Risk-to-Reward Ratio (10 puan)
- Toplam puanı 80 ve üzeri olan kurulumlar Telegram'a anlık "High Conviction Signal" olarak iletilmektedir.

---

## 8. SİNYALCİ MUMCU PROJESİ İÇİN STRATEJİK YOL HARİTASI

Bu topluluk ve literatür taraması ışığında, Sinyalci Mumcu motorunun tasarımında uygulanması gereken nihai kurallar:

1. **Ham FVG/OB Algoritmasından Uzak Durun:**
   - Asla tek başına "FVG oluştu, emir aç" veya "OB'ye dokundu, satın al" kuralı işletilmemelidir.
2. **Likidite Süpürmesini (Liquidity Sweep) Baş Şart Yapın:**
   - Gerçek kurumsal hareketler daima bir önceki tepe veya dibin likiditesi süpürüldükten sonra başlar. Sweep olmadan üretilen sinyaller elenmelidir.
3. **Puanlama (Confluence Scoring) Motorunu Zorunlu Kılın:**
   - Sinyaller ikili (boolean) değil, 0-100 arasında puanlanmalıdır. Sinyalci Mumcu, yalnızca **80+ puan** alan "Grade A+" sinyalleri kullanıcıya iletmelidir.
4. **Zaman Dilimi Ayrımı (H4 Trend -> H1 Seviye -> M15/M5 Giriş):**
   - H4 trendine zıt olan hiçbir internal OB işleme alınmamalıdır.
5. **Killzone Dışında Motoru Uyutun:**
   - Londra Açılışı (07:00 - 10:00 UTC) ve New York Açılışı (12:00 - 15:00 UTC) haricinde sinyal araması durdurulmalı veya katı filtreler uygulanmalıdır.
6. **Ekonomik Takvim Entegrasyonu:**
   - Yüksek etkili (kırmızı bülten) haberlerden 30 dakika önce ve 15 dakika sonra sinyal üretimi dondurulmalıdır.
7. **Stop Loss'a ATR Tamponu Ekleyin:**
   - Stop seviyesi OB ucuna sıfır yanaştırılmamalı, `OB Extreme ± (0.5 * ATR)` payı bırakılmalıdır.

---

### Rapor Özeti Tablosu: Ne Yapılmalı, Ne Yapılmamalı?

| Konu | ❌ Yapılmaması Gereken (Tuzak) | ✅ Yapılması Gereken (Başarı Formülü) |
|---|---|---|
| **Zaman Dilimi** | M1 veya M5'te tek zaman dilimli bot çalıştırmak | H4 (Trend) + H1 (Yapı/Seviye) + M15 (Giriş/FVG) |
| **Giriş Şartı** | Her FVG veya OB bölgesine limit emir koymak | Likidite süpürmesi (Sweep) + FVG/OB kesişimi beklemek |
| **Giriş Seviyesi** | Bölgenin en dış ucundan girmek | Bölgenin %50 Denge Noktasından (Mean Threshold) girmek |
| **Stop Loss** | OB fitilinin hemen arkasına yapıştırmak | OB fitilinin `0.5 * ATR` gerisine koymak |
| **Seans** | 7/24 aralıksız sinyal taramak | Sadece Londra ve NY Killzone saatlerinde aktif olmak |
| **Hacim/Boyut** | Her renk değişimini OB kabul etmek | Mum gövdesi > %70, Range > 1.8 ATR ve Hacim > 1.5x SMA |
| **Filtreleme** | 20 parametreyi curve-fit etmek | 0-100 puanlık Confluence Scoring mimarisi kurmak |
| **Haberler** | Haber anında OB seviyesine güvenmek | Kırmızı bülten haberlerinden önce ticareti durdurmak |
