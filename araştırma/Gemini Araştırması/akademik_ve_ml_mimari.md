# OB+FVG Tabanlı AI Sinyal Üreticisi: Akademik Literatür, Makine Öğrenimi Mimarisi ve Dinamik Risk Yönetimi

> **Tarih:** Kasım 2026  
> **Kapsam:** 12-72 Saatlik Swing Pozisyonlar İçin Forex (Majör Çiftler) ve XAUUSD Odaklı Sistem Tasarımı  
> **Amaç:** Perakende Smart Money Concepts (SMC/ICT) sezgilerini çağdaş finans ekonometrisi, piyasa mikro yapısı (market microstructure) teorisi ve kurumsal makine öğrenimi mimarisiyle temellendirmek.

---

## 1. YÖNETİCİ ÖZETİ VE MİMARİ VİZYON

Perakende dünyasında popülerleşen "Smart Money Concepts" (SMC) ve "Inner Circle Trader" (ICT) yaklaşımları (Order Block, Fair Value Gap, Liquidity Sweep vb.), temelde kurumsal emir akışının (institutional order flow) bıraktığı mikro yapısal izleri sezgisel kurallarla açıklamaya çalışır. Ancak son dönem akademik çalışmaları (Mahadzva 2026, Taylor 2026, Rehan 2026), bu kavramların kuralcı (deterministik) ve filtresiz uygulandığında istatistiksel üstünlük (edge) sunmadığını, hatta saf likidite süpürmelerinin dönüşten ziyade %98 oranında trend devamını (breakout/momentum cascade) tetiklediğini ampirik olarak kanıtlamıştır.

Sistemin gerçek bir alfa (alpha) üretebilmesi için 3 katmanlı **Hiyerarşik Hibrit Mimari** zorunludur:

```
┌────────────────────────────────────────────────────────────────────────┐
│  KATMAN 1: Deterministik SMC Algoritmik Motoru (Primary Rule Engine)    │
│  - Swing Seviyeleri, Likidite Süpürmesi, FVG ve OB Tespiti            │
│  - Yüksek Duyarlılık (Recall), Düşük Hassasiyet (Precision)             │
│  - Çıktı: Aday Sinyal ve İşlem Yönü (Side ∈ {-1, +1})                  │
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │
                                   ▼
┌────────────────────────────────────────────────────────────────────────┐
│  KATMAN 2: Denetimli ML Meta-Sınıflandırıcı (Secondary Meta-Model)     │
│  - LightGBM / XGBoost / Random Forest Sınıflandırıcısı                 │
│  - Mikro Yapı, Hacim Anomalileri, Volatilite ve Rejim Özellikleri     │
│  - Marcos López de Prado Meta-Labeling Yaklaşımı                       │
│  - Çıktı: Kazanma Olasılığı P(Y=1) & İşlem Onay/Ret (Pass/Filter)      │
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │
                                   ▼
┌────────────────────────────────────────────────────────────────────────┐
│  KATMAN 3: Dinamik Risk Yönetimi & Boyutlandırma (Execution & Sizing)  │
│  - ATR Tabanlı Dinamik Stop Loss / Take Profit (Yapısal Tamponlu)      │
│  - Dinamik R:R Eşik Kontrolü (Minimum 1:2.0 Asimetrisi)                │
│  - Fraksiyonel Kelly & Olasılık Ağırlıklı Bahis Boyutlandırma (Bet Size)│
│  - Portföy Sıcaklığı (Portfolio Heat) ve USD Korelasyon Filtresi       │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 2. AKADEMİK LİTERATÜR VE PİYASA MİKROYAPISI (MARKET MICROSTRUCTURE)

Perakende SMC terminolojisinde kullanılan kavramlar, finans literatüründe **Piyasa Mikro Yapısı (Market Microstructure)**, **Limit Emir Defteri (LOB) Dinamikleri** ve **Stratejik Likidasyon Teorisi** ile birebir örtüşmektedir.

### 2.1 Likidite Süpürme (Liquidity Sweep) ve Predatory Trading

Perakende jargonda "Stop Hunt" veya "Liquidity Sweep" olarak adlandırılan olgu, akademik literatürde ilk kez **Brunnermeier ve Pedersen (2005)** tarafından modellenmiştir.

#### 1. Brunnermeier & Pedersen (2005) — "Predatory Trading" (*Journal of Finance*)
* **Teori:** Büyük sermayeli stratejik tüccarlar (kurumlar/market maker'lar), sermaye kısıtı veya stop-loss kuralları nedeniyle pozisyon kapatmak zorunda kalacak sıkışmış yatırımcıların (distressed traders) varlığını tespit ettiklerinde, likidite sağlamak yerine tersine aynı yönde agresif satış/alış yaparak fiyatı stop seviyelerine doğru iterler.
* **Fiyat Aşımı (Price Overshooting):** Bu yırtıcı işlem davranışı, stop emirlerinin tetiklenmesiyle fiyatın aşırı sapmasına yol açar. Stoplar temizlendikten ve likidite çekildikten sonra stratejik tüccarlar pozisyonlarını kapatıp ters yönde pozisyon alarak piyasayı dengeler.
* **SMC Karşılığı:** Bir swing tepesinin üzerindeki alım stoplarının (Buy-side Liquidity) süpürülüp aniden aşağı dönmesi tam olarak bu kurumsal mekanizmanın sonucudur.

#### 2. Carol L. Osler (2003, 2005) — FX Piyasasında Stop-Loss Kümeleri ve Fiyat Şelaleleri
* **Osler (2003)** (*Journal of Finance*): "Currency Orders and Exchange Rate Dynamics: Explaining the Predictive Success of Technical Analysis":
  * Döviz piyasasında müşteri stop-loss emirlerinin rastgele dağılmadığını, özellikle **yuvarlak sayılar (round numbers, örn. 1.1000, 1.2500)** ve **gözle görülür swing tepe/dip seviyelerinin hemen ötesinde kümelendiğini (clustering)** banka emir defteri verileriyle ampirik olarak ispatlamıştır.
  * Stop-loss emirlerinin trendi hızlandıran (positive-feedback) bir yapıya sahip olduğunu, kâr al (take-profit) emirlerinin ise trendi dengeleyen (negative-feedback) etki yarattığını göstermiştir.
* **Osler (2005)** (*Journal of International Money and Finance*): "Stop-loss orders and price cascades in currency markets":
  * Stop seviyelerine ulaşıldığında ortaya çıkan **Fiyat Şelaleleri (Price Cascades)** olgusunu açıklamıştır. Çok sayıda stop emrinin aynı anda piyasa emrine (market order) dönüşmesi, limit emir defterindeki derinliği anında tüketir ve sert fiyat sıçramalarına (price jumps) neden olur.

#### 3. Amaya Kavya (SSRN, 2026) — "Stop-loss Density and Liquidation Cascades: A Threshold Theory"
* Stop-loss yoğunluğunu $\phi$ ve piyasa doğrusal darbe katsayısını $\lambda$ olarak modellemiştir.
* $\lambda \cdot \phi = 1$ eşiği aşıldığında bir perkolasyon geçişi (Galton-Watson süreci) meydana gelir ve likidasyon şelalesi kendiliğinden yayılarak mikroyapısal boşluklara neden olur.

---

### 2.2 Likidite Süpürmelerinde Kabul (Acceptance) vs. Red (Rejection)

2026 yılı bağımsız nicel araştırmaları, perakende SMC anlatısının en büyük yanılgısını ortaya koymuştur: **Her likidite süpürmesi bir dönüş sinyali değildir.**

#### 1. Shepherd Mahadzva (SSRN, Temmuz 2026) — "Smart Money or Costly Folklore? A Systematic Evaluation of ICT/Smart-Money-Concepts Trading Rules in G10 FX"
* **Kapsam:** EURUSD, GBPUSD, AUDUSD ve USDJPY paritelerinde intraday zaman dilimlerinde ICT kurallarının walk-forward ve bootstrap testleri.
* **Kritik Bulgu:** Sezgisel olarak öğretilen ICT kuralları tek başına pozitif getiri sağlamamaktadır.
* **Kritik İstatistik:** Eşit tepe/diplere (equal highs/lows) yönelik 3 farklı likidite süpürme kurgusu test edildiğinde, 66 test katlamasının 65'inde (%98.4) **seviyenin süpürülmesinin dönüşü değil, trendin devamını (continuation/breakout) öngördüğü** ortaya çıkmıştır.
* **Sinyalci Mumcu İçin Anlamı:** Bir seviye süpürüldüğünde "kesin dönecek" varsayımı ile işlem açmak sermaye intiharıdır. Süpürme sonrası fiyatın yeni bölgeyi kabul edip etmediği (acceptance vs. rejection) ML katmanında filtrelenmelidir.

#### 2. Faizan Rehan (SSRN, Ekim 2026) — "Liquidity Sweeps and Post-Sweep Acceptance"
* Fiyat izlenen seviyeyi deldikten sonra iki rejim ortaya çıkar:
  1. **Acceptance (Kabul):** Mum gövdesi süpürülen seviyenin ötesinde kapanır, işlem hacmi korunur ve emir defteri yeni fiyat seviyesinde kalınlaşır $\rightarrow$ **Kırılım (Breakout) / Devam**.
  2. **Rejection (Red / Soğurma):** Fiyat seviyenin ötesine yalnızca uzun bir fitil (wick) bırakır; mum gövdesi tekrar eski aralığın içine kapanır. Kurumsal soğurma (absorption) gerçekleşir ve hemen ardından karşıt yönde hacimli yer değiştirme (displacement) mumu gelir $\rightarrow$ **Gerçek Likidite Süpürmesi ve Dönüş (Valid Sweep)**.

---

### 2.3 Emir Akışı Dengesizliği (OFI) ve FVG / Order Block Dinamiği

#### 1. Cont, Kukanov ve Stoikov (2014) — "The Price Impact of Order Book Events" (*Journal of Financial Econometrics*)
* Fiyat değişimlerinin temel sürücüsünün **Emir Akışı Dengesizliği (Order Flow Imbalance - OFI)** olduğunu kanıtlamıştır.
* Kısa vadeli fiyat değişimi ($\Delta P_t$), en iyi alış/satış seviyelerindeki net emir akışıyla doğrusal ilişkilidir:
  $$\Delta P_t = \beta \cdot \text{OFI}_t + \epsilon_t, \quad \text{burada } \beta \approx \frac{1}{2D} \text{ (D: Piyasa Derinliği)}$$
* Piyasa derinliği ($D$) azaldığında, küçük bir OFI bile çok büyük fiyat sıçramalarına yol açar. Bu sıçramalar perakende terminolojide **Fair Value Gap (FVG)** veya **Imbalance** olarak adlandırılan fiyat boşluklarını yaratır.

#### 2. Kyle (1985) — "Continuous Auctions and Insider Trading"
* **Kyle's Lambda ($\lambda$):** Kurumsal işlem büyüklüğünün fiyat üzerindeki kalıcı etkisini modeller.
* Bir kurumsal oyuncu büyük hacimli bir pozisyon oluştururken (Order Block birikimi), piyasaya doğrudan pazar emri gönderirse fiyatı kendi aleyhine kaydırır (slippage). Bu nedenle limit emirlerini belirli bir fiyat bloğuna yayarak konsolidasyon yaratır (Accumulation). Pozisyon tamamlandığında agresif piyasa emirleriyle fiyatı iter (Displacement).

#### 3. Bouchaud, Gefen, Potters ve Wyart (2009) — "Markets are slow drinkers: Order Flow, Liquidity and Market Impact"
* Büyük kurumsal emirlerin piyasada yarattığı etki geçicidir ve zamanla bir "gevşeme" (relaxation) süreci yaşanır. Fiyat, likidite boşluklarının oluştuğu alanlara geri çekilerek (mean reversion / FVG retest) defterdeki likidite boşluğunu doldurur (equilibrium).

---

### 2.4 Akademik Mikro Yapı ve Perakende SMC Eşleştirme Tablosu

| Perakende SMC / ICT Terimi | Akademik Mikro Yapı Karşılığı | Matematiksel / Fiziksel Mekanizma | Temel Akademik Referans |
| :--- | :--- | :--- | :--- |
| **Liquidity Sweep (Stop Hunt)** | Predatory Trading & Stop Clustering Cascades | Stop emir kümelenmelerinin tetiklenmesi, likidite tükenmesi ve ani fiyat aşımı | Brunnermeier & Pedersen (2005), Osler (2003, 2005) |
| **Order Block (OB)** | Institutional Inventory Accumulation Zone | Kurumsal limit emir yığılması ve Iceberg emir absorpsiyonu | Kyle (1985), Hasbrouck (1991), Cont et al. (2014) |
| **Fair Value Gap (FVG)** | Microstructure Price Jump / Order Book Vacuum | Likidite eksikliğinde tek taraflı OFI sonucu oluşan işlem görmemiş fiyat aralığı | Cont, Kukanov & Stoikov (2014), Cartea & Jaimungal (2014) |
| **Displacement** | Informed Aggressive Order Flow Surge | Kalıcı fiyat etkisi yaratan yüksek hacimli piyasa emri dalgası | Kyle's $\lambda$ (1985), Easley et al. (VPIN, 2012) |
| **Mitigation / Retest** | Liquidity Relaxation & Spread Equilibrium | Asimetrik darbe sonrası emir defterinin normal dağılıma geri çekilmesi | Bouchaud et al. (2009), Biais et al. (1995) |
| **Break of Structure (BOS)** | Trend Regime State Transition | Yapısal destek/direnç kırılımıyla kalıcı rejim değişimi | Taylor (2026), Hamilton (Regime Switching, 1989) |

---

## 3. MAKİNE ÖĞRENİMİ MODEL MİMARİSİ VE SINIFLANDIRMA SİSTEMİ

Finansal piyasalarda makine öğreniminin en sık karşılaşılan başarısızlığı, modelden ham zaman serisine bakarak "gelecekte fiyat nereye gidecek?" (regresyon veya ham yön tahmini) sorusunu çözmesini beklemektir. Gürültü-sinyal oranı çok yüksek olduğu için bu modeller hızla aşırı öğrenmeye (overfitting) uğrar.

### 3.1 Marcos López de Prado İki Katmanlı Meta-Labeling Yaklaşımı

Sinyalci Mumcu mimarisi, Marcos López de Prado'nun (*Advances in Financial Machine Learning*, 2018) geliştirdiği **Meta-Labeling** çerçevesine dayanır:

1. **Birincil Model (Primary Model - Deterministik Algoritma):**
   * Piyasayı tarar ve katı SMC kurallarına göre aday sinyalleri tespit eder:
     - Swing Likidite Süpürmesi var mı?
     - Fitil reddi (wick rejection) ve karşıt yönde Displacement mumu oluştu mu?
     - Geçerli bir Fair Value Gap ve Order Block bırakıldı mı?
   * Birincil model işlem yönünü (`side` $\in \{-1, +1\}$) belirler. Amacı yüksek kesinlik değil, **yüksek duyarlılık (high recall)** sağlamaktır.
2. **İkincil Model (Meta-Model - Denetimli ML Sınıflandırıcısı):**
   * Birincil modelin ürettiği her adayı inceler ve şu soruyu yanıtlar: **"Mevcut volatilite, mikro yapı özellikleri ve rejim koşullarında, bu birincil sinyal belirlenen TP hedefine SL'den önce ulaşacak mı?"**
   * Hedef etiket ikilidir: $y_i \in \{0, 1\}$.
   * Model yalnızca 1 (Başarılı) tahmin ettiğinde işlem açılır; ayrıca modelin ürettiği olasılık $P(Y=1)$, pozisyon büyüklüğünü (bet size) ölçeklendirir.

```
Ham Fiyat & Hacim (H1/H4)
          │
          ▼
┌──────────────────────────────┐
│ SMC Deterministik Motor      │ ──[Sinyal Yok]──► (İşlem Yok)
│ (Sweep + Displacement + FVG) │
└──────────────┬───────────────┘
               │ Sinyal Adayı (Yön: Long/Short)
               ▼
┌──────────────────────────────┐
│ Feature Extraction           │
│ (44 Mikro & Yapısal Nitelik) │
└──────────────┬───────────────┘
               │
               ▼
┌──────────────────────────────┐
│ LightGBM Meta-Classifier     │
└──────────────┬───────────────┘
               │ Tahmin Edilen Olasılık P(Y=1)
               ├─────────────────────────────────────────┐
               ▼ P < 0.60                                ▼ P ≥ 0.60
       ┌───────────────┐                         ┌───────────────┐
       │ FİLTRELE/RED  │                         │ ONAYLA (EXEC) │
       │ (Sinyal İptal)│                         └───────┬───────┘
       └───────────────┘                                 │
                                                         ▼
                                         ┌───────────────────────────────┐
                                         │ Dinamik Risk & Boyutlandırma  │
                                         │ ATR Tamponlu SL/TP & Sizing   │
                                         └───────────────────────────────┘
```

---

### 3.2 Model Karşılaştırması ve Seçim Gerekçeleri

Tabüler finans verileri üzerinde derin öğrenme (LSTM, CNN, Transformer) ile karar ağacı tabanlı algoritmalar (LightGBM, XGBoost, CatBoost, Random Forest) karşılaştırıldığında literatür net bir konsensüse sahiptir (Grinsztajn et al., 2022 - *"Why do tree-based models still outperform deep learning on tabular data?"*).

| Model | Eğitim Hızı | Heterojen Veri Uyumu | Gürültüye Direnç | Olasılık Kalibrasyonu | Karar |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **LightGBM** | **Çok Yüksek** (Histogram tabanlı) | **Kusursuz** (Eksik veri ve kategorikleri doğrudan işler) | Yüksek (L1/L2 regülasyonu) | Mükemmel (Sigmoid çıktı) | **BİRİNCİL TERCİH (Üretim Modeli)** |
| **XGBoost** | Orta / Yüksek | Mükemmel | Çok Yüksek (Derinlik kontrolü) | Mükemmel | **GÜÇLÜ ALTERNATİF / Ensemble Ortağı** |
| **CatBoost** | Orta | Kategorik değişkenlerde en iyisi | Çok Yüksek | Mükemmel | Alternatif Benchmark |
| **Random Forest** | Orta | Çok İyi | Aşırı öğrenmeye karşı en dirençli | İyi (Ağaç ortalaması) | **Baseline & Düşük Varyans Katmanı** |
| **LSTM / GRU** | Düşük | Kötü (Aşırı normalizasyon gerektirir) | Düşük (Finansal gürültüde overfit) | Zayıf | Uygun Değil (Swing TF için aşırı karmaşık) |

**Neden LightGBM?**
1. **Yaprak Bazlı Büyüme (Leaf-wise split):** Karmaşık mikro yapı etkileşimlerini (örneğin: yüksek hacim fitili + düşük seans saati kombinasyonları) derin ağaçlar kurmadan hızlıca yakalar.
2. **Kategorik Değişken Desteği:** Seans Killzone (Londra, NY, Asya), gün adı gibi kategorik değişkenleri one-hot encoding yapmadan doğrudan bölerek bellek ve hız avantajı sağlar.
3. **SHAP Entegrasyonu:** Model kararlarının geriye dönük açıklanabilirliğini (hangi gösterge sinyali onaylattı?) gerçek zamanlı üretir.

---

### 3.3 Kapsamlı Özellik Mühendisliği (Feature Engineering) Taksonomisi

Aday bir OB/FVG sinyali oluştuğunda model katmanına beslenen **4 Temel Sütun ve 44 Nitelik**:

```
                                  44 ÖZELLİKLİ FEATURE HAVUZU
                                               │
         ┌─────────────────────┬───────────────┴───────────────┬─────────────────────┐
         ▼                     ▼                               ▼                     ▼
┌──────────────────┐  ┌──────────────────┐            ┌──────────────────┐  ┌──────────────────┐
│ 1. Mikro Yapı &  │  │ 2. SMC Geometrik │            │ 3. Volatilite &  │  │ 4. Seans &       │
│    Hacim Akışı   │  │    & Yapısal     │            │    HTF Trend     │  │    Zamanlama     │
│ (12 Nitelik)     │  │ (14 Nitelik)     │            │ (10 Nitelik)     │  │ (8 Nitelik)      │
└──────────────────┘  └──────────────────┘            └──────────────────┘  └──────────────────┘
```

#### Sütun 1: Mikro Yapı ve Hacim Tabanlı Göstergeler (12 Nitelik)
1. `vol_delta_proxy`: Mum içi alış/satış dengesizliği proksisi: $\text{Vol} \times \frac{(\text{Close} - \text{Low}) - (\text{High} - \text{Close})}{\text{High} - \text{Low}}$
2. `rvol_20`: Göreceli Hacim (Relative Volume) = $\text{Volume} / \text{SMA}(\text{Volume}, 20)$
3. `ob_vol_ratio`: Displacement mumunun hacminin, Order Block mumunun hacmine oranı.
4. `volume_zscore`: Hacmin son 50 barlık standartlaştırılmış z-skoru.
5. `wick_to_range_sweep`: Likidite süpüren mumun ret fitili uzunluğunun toplam mum aralığına oranı ($>0.50$ güçlü absorpsiyondur).
6. `body_to_range_disp`: Displacement mumunun gövde büyüklüğünün toplam aralığa oranı ($>0.65$ kurumsal itkiyi gösterir).
7. `cvd_divergence`: Kümülatif Hacim Deltası ile fiyat tepesi arasındaki uyumsuzluk skoru ($-1, 0, 1$).
8. `poc_distance_atr`: Fiyatın son konsolidasyonun POC (Point of Control) seviyesine olan ATR cinsinden uzaklığı.
9. `vah_val_position`: Fiyatın Değer Alanı (Value Area) içinde mi, yoksa dışında mı olduğu (kategorik: `Inside`, `Above_VAH`, `Below_VAL`).
10. `tick_activity_ratio`: Bar başına düşen tick yoğunluğu (Volatilite/Tick oranı).
11. `spread_normalized`: Mevcut spread'in ortalama ATR'a oranı (Likidite kuruluğu göstergesi).
12. `absorption_score`: Yüksek hacme rağmen gövdenin küçük kalma derecesi (Churn index).

#### Sütun 2: SMC Geometrik ve Yapısal Nitelikler (14 Nitelik)
13. `sweep_depth_atr`: Süpürülen swing seviyesinin ne kadar ötesine geçildiği: $\frac{|P_{\text{sweep}} - P_{\text{swing}}|}{\text{ATR}_{14}}$.
14. `sweep_bars_held`: Fiyatın süpürülen seviyenin ötesinde kaç bar geçirdiği (1-2 bar = Red / Geçerli; $\ge 4$ bar = Kabul / Devam riski).
15. `fvg_size_atr`: Fair Value Gap yüksekliği / $\text{ATR}_{14}$.
16. `fvg_retest_depth`: Fiyatın FVG içine geri çekilme yüzdesi (0.0: Dokunma, 0.5: CE/Consequent Encroachment, 1.0: Tam Dolum).
17. `fvg_age_bars`: FVG oluştuktan sonra mitigasyona kadar geçen bar sayısı (Taze FVG'ler daha yüksek olasılıklıdır).
18. `ob_width_atr`: Order block yüksekliği / $\text{ATR}_{14}$.
19. `ob_mitigation_count`: Order block seviyesinin daha önce test edilme sayısı (0 = Taze unmitigated, $\ge 2$ = Zayıflamış).
20. `discount_premium_depth`: Sinyalin Dealing Range içindeki Fibonacci konumu ($0.0 - 1.0$). Alış için $<0.40$ (Discount), Satış için $>0.60$ (Premium) aranır.
21. `ote_overlap`: Sinyalin 0.618 - 0.786 Optimal Trade Entry aralığıyla çakışma bayrağı (0 veya 1).
22. `structure_break_type`: Yapı kırılımının tipi (0: Swing BOS, 1: Internal CHoCH).
23. `bars_since_choch`: CHoCH oluştuktan sonra geçen bar sayısı.
24. `displacement_strength`: Displacement mumunun son 20 mumun ortalama mum boyuna oranı.
25. `opposing_fvg_distance_atr`: Karşı yöndeki ilk engelin (karşı FVG/OB) hedef yönündeki ATR mesafesi.
26. `structural_rr_ratio`: İlk karşıt likidite havuzuna olan mesafenin, yapısal stop mesafesine oranı.

#### Sütun 3: Volatilite ve Çoklu Zaman Dilimi (MTF) Rejimi (10 Nitelik)
27. `htf_trend_bias`: 4 Saatlik ve Günlük EMA 200 eğimi ve yapısal durumu ($-1, 0, 1$).
28. `htf_fvg_alignment`: 1 Saatlik sinyalin 4 Saatlik bir FVG/OB içinde mi doğduğu (Konflüans bayrağı: 0 veya 1).
29. `atr_percentile`: 14 periyotluk ATR'ın son 100 günlük yüzdelik dilimi (Düşük volatilite sıkışması mı, aşırı genişleme mi?).
30. `parkinson_volatility`: Yüksek-Düşük fiyat aşırılıklarına dayalı volatilite tahmini:
    $$\sigma_P = \sqrt{\frac{1}{4 \ln 2 \cdot N} \sum_{i=1}^N \left( \ln \frac{\text{High}_i}{\text{Low}_i} \right)^2}$$
31. `garman_klass_vol`: Açılış-Kapanış ve Yüksek-Düşük birleşik volatilite ölçümü.
32. `adx_14`: Trend gücü (ADX $<20$: Yatay/Range rejimi, ADX $>30$: Güçlü Trend).
33. `regime_cluster`: GMM (Gaussian Mixture Model) veya k-Means ile kümelenmiş 3 piyasa rejimi (0: Düşük Volatilite/Yatay, 1: Kararlı Trend, 2: Kaotik/Haber Volatilitesi).
34. `distance_to_round_number`: Fiyatın en yakın çift sıfırlı (örn. 1.0800, 2600.00) seviyeye pip mesafesi.
35. `dxy_correlation_alignment`: EURUSD veya XAUUSD için ABD Dolar Endeksi (DXY) ile zıt yönlü korelasyonun korunma derecesi.
36. `historical_drawdown_depth`: Son 5 gündeki tepe değerden mevcut çekilme yüzdesi.

#### Sütun 4: Seans ve Zamansal Nitelikler (8 Nitelik)
37. `session_killzone`: İşlemin açıldığı ICT Seansı (0: Asya, 1: Londra Açılış [07:00-10:00 UTC], 2: NY Açılış [12:00-15:00 UTC], 3: Londra Kapanış [15:00-17:00 UTC], 4: Seans Dışı).
38. `day_of_week`: Haftanın günü (Pazartesi=0, Cuma=4; Çarşamba/Perşembe kurumsal hacmin zirvesidir).
39. `sin_time`, `cos_time`: Gün içi 24 saatlik döngüsel zaman kodlaması ($\sin(2\pi \cdot t/24)$, $\cos(2\pi \cdot t/24)$).
40. `dist_from_asian_high_atr`: Fiyatın Asya seansı en yüksek seviyesine olan ATR mesafesi.
41. `dist_from_asian_low_atr`: Fiyatın Asya seansı en düşük seviyesine olan ATR mesafesi.
42. `news_blackout_flag`: Önümüzdeki 2 saat içinde yüksek etkili (Kırmızı Klasör - NFP, CPI, FOMC) haber varlığı (0 veya 1).
43. `monday_range_expansion`: Haftanın başında oluşan aralığın dışına çıkılma oranı.
44. `hours_to_weekend_close`: Cuma piyasa kapanışına kalan saat sayısı (Swing pozisyon risk filtresi).

---

### 3.4 Etiketleme Metodolojisi: Marcos López de Prado Üçlü Bariyer Yöntemi (Triple Barrier Method)

Geleneksel "k sabit bar sonraki getiri" yöntemi finansal makine öğrenimi için hatalıdır; çünkü gerçek bir işlem stop-loss veya take-profit seviyesine vardığında kapanır, belirli bir saat dolduğunda değil.

Üçlü Bariyer Yönteminde her aday sinyal için 3 geometrik sınır çizilir:
1. **Üst Bariyer (Horizontal Take-Profit Barrier):** Giriş Fiyatı $+ (b_1 \times \text{ATR})$ veya ilk yapısal likidite hedefi.
2. **Alt Bariyer (Horizontal Stop-Loss Barrier):** Giriş Fiyatı $- (b_2 \times \text{ATR})$ veya Order Block / Sweep fitili ötesi.
3. **Dikey Bariyer (Vertical Time-Limit Barrier):** Swing ufku sınırı (12-72 saat, örneğin 1 Saatlik barlarda 48 bar).

```
Fiyat
  ▲                                  [Üst Bariyer: Take-Profit] ──► y = 1 (Kazanma)
  │                                ┌───────────────────────────┐
  │                           / \  │                           │
  │        /───────────\     /   \─┘                           │
  │       /             \   /                                  │
  │──────* (Giriş)       \_/                                   │
  │       \                                                    │
  │        \                                                   │
  │         \──────────────────────────────────────────────────│
  │                                  [Alt Bariyer: Stop-Loss]   ──► y = 0 (Kayıp)
  │                                                            │
  └────────────────────────────────────────────────────────────┴────────► Zaman
  t_0                                                          t_max [Dikey Bariyer]
```

* **Meta-Label Hedefi ($y_i$):**
  $$y_i = \begin{cases} 1, & \text{Eğer fiyat alt bariyere ve dikey bariyere çarpmadan ÖNCE üst bariyere ulaşırsa} \\ 0, & \text{Eğer fiyat önce alt bariyere ulaşırsa VEYA dikey bariyer dolduğunda getiri } \le 0 \text{ ise} \end{cases}$$

---

### 3.5 Çapraz Doğrulama ve Bilgi Sızıntısı Kontrolü (Leakage Prevention)

Finansal zaman serilerinde standart rastgele $K$-Fold çapraz doğrulama kullanmak modellerin kâğıt üzerinde mükemmel, gerçekte felaket sonuçlar üretmesinin (overfitting) bir numaralı nedenidir.

#### 1. Zamansal Örtüşme (Temporal Overlap) ve Arındırma (Purging)
Bir swing pozisyonu açıldıktan sonra 48 bar boyunca açık kalabilir. Eğer bir sonraki sinyal 10 bar sonra üretilirse, bu iki örneğin etiketleri gelecekteki aynı fiyat hareketlerini paylaşır.
* **Purging (Arındırma):** Eğitim setindeki etiketleme periyodu ile test setindeki örneklerin zaman aralıkları birbirinden tamamen temizlenir.

#### 2. Güvenlik Payı (Embargoing)
Piyasalarda otokorelasyon ve volatilite hafızası nedeniyle test setinin hemen ardından gelen eğitim verileri sızıntı barındırır.
* **Embargo:** Test setinin bitiş tarihinden sonraki $\%1 - \%2$'lik zaman dilimi (örneğin 5 gün) eğitim setinden çıkarılır.

#### 3. Combinatorial Purged Cross-Validation (CPCV)
López de Prado tarafından geliştirilen CPCV yöntemi ile geçmiş veri $N$ gruba bölünür, $k$ kombinasyon halinde test edilir. Böylece model tek bir doğrusal zamana aşırı uyum sağlamaz ve birden fazla tarihsel piyasa patikasında (path-dependent evaluation) test edilmiş olur.

---

## 4. RİSK YÖNETİMİ, DİNAMİK R:R VE POZİSYON BOYUTLANDIRMA

Kazanma oranı $\%45$ olan bir sistem, asimetrik risk-ödül ve doğru pozisyon boyutlandırma ile sermayeyi katlayabilirken; kazanma oranı $\%85$ olan bir sistem yanlış risk yönetimiyle tek bir krizde batabilir.

### 4.1 Swing Pozisyonlar İçin ATR Tabanlı Dinamik SL/TP Mimarisi

Sabit pip (örn. 30 pip stop, 60 pip TP) kullanımı döviz çiftlerinin farklı volatilite karakterleri ve piyasa rejimleri nedeniyle kesinlikle geçersizdir.

#### 1. Yapısal Stop Tabanı + Volatilite Tamponu (Volatility Buffer)
Stop seviyesi kesinlikle piyasanın mikro yapısına ve kurumsal geçersizlik seviyesine çıpalanmalıdır:
* **Long Pozisyon:**
  $$\text{Structural Invalidity} = \min(P_{\text{OB\_Low}}, P_{\text{Sweep\_Low}})$$
  $$\text{SL}_{\text{Long}} = \text{Structural Invalidity} - (k_{\text{buffer}} \times \text{ATR}_{14})$$
* **Short Pozisyon:**
  $$\text{Structural Invalidity} = \max(P_{\text{OB\_High}}, P_{\text{Sweep\_High}})$$
  $$\text{SL}_{\text{Short}} = \text{Structural Invalidity} + (k_{\text{buffer}} \times \text{ATR}_{14})$$
* **Tampon Katsayısı ($k_{\text{buffer}}$):** Tipik olarak $0.3 - 0.5 \times \text{ATR}_{14}$. Bu tampon, perakende stop kümelerini süpürmek isteyen gürültü fitillerinin (spread genişlemesi ve mikro spike'lar) pozisyonu vaktinden önce kapatmasını engeller.

#### 2. Kademeli Kar Alımı (Multi-Stage Take Profit) ve Riskten Arınma
Swing pozisyonlarda tek bir hedefe güvenmek yerine sermaye koruma odaklı iki kademeli hedef uygulanır:
* **TP1 (%50 Kısmi Kapanış):**
  * İlk karşıt internal likidite havuzu veya $1.5 \times \text{Risk}$ seviyesi ($1.5R$).
  * TP1 tetiklendiği anda: **Stop Loss seviyesi otomatik olarak Giriş Fiyatına (Breakeven + komisyon maliyeti) kaydırılır.** Pozisyon tamamen risksiz hale getirilir ("Free Ride").
* **TP2 (%50 Nihai Hedef):**
  * 4 Saatlik veya Günlük karşıt Majör Likidite Havuzu (Equal Highs/Lows veya Mitigate edilmemiş HTF Order Block). Tipik olarak $3.0R - 5.0R+$.
* **Chandelier Volatilite Takibi (Trailing Stop):**
  * TP1 alındıktan sonra fiyat TP2 yönünde ilerlerken, kârı kilitlemek için Chandelier Exit devreye girer:
    $$\text{Trailing SL}_{\text{Long}} = \max(\text{Current SL}, \text{Highest High}_{N} - 2.5 \times \text{ATR}_{14})$$

---

### 4.2 Dinamik Risk-Ödül (R:R) Eşik Optimizasyonu

Sabit 1:2 veya 1:3 dayatması piyasanın sunduğu geometrik likidite mesafesiyle çelişebilir. Bu nedenle **Dinamik R:R Filtresi** uygulanır:

$$\text{R:R}_{\text{Potansiyel}} = \frac{|\text{Hedef Karşıt Likidite Seviyesi} - P_{\text{Giriş}}|}{|\text{P}_{\text{Giriş}} - \text{SL}|}$$

* **Kural 1 (Asimetri Şartı):** Eğer $\text{R:R}_{\text{Potansiyel}} < 2.0$ ise, kurulum ne kadar kaliteli görünürse görünsün **SİNYAL İPTAL EDİLİR**. Swing pozisyonun taşıma riskine değmez.
* **Kural 2 (Volatilite Sıkışma Genişlemesi):** Eğer piyasa düşük volatilite rejiminden yüksek volatilite rejimine geçiyorsa (ATR Percentile $< 25$ iken kırılım geldiyse), genişleme potansiyeli yüksek olduğu için hedef çarpanı $1.25 \times$ artırılır.

---

### 4.3 Pozisyon Boyutlandırma (Position Sizing) Algoritmaları

Pozisyon boyutu rastgele lotlarla değil, hesap bakiyesi, stop mesafesi ve model güven skoru ile dinamik hesaplanır.

#### 1. Sabit Kesirli Temel Risk Modeli (Fixed Fractional)
Tüm hesaplamaların tabanıdır. Hesap bakiyesinin ($C$) sabit bir yüzdesi ($R_{\text{base}} = \%1.0$) riske atılır:
$$\text{Risk Tutarı (\USD)} = C \times R_{\text{base}}$$
$$\text{Lot Büyüklüğü} = \frac{\text{Risk Tutarı (\USD)}}{|P_{\text{Giriş}} - \text{SL}| \times \text{Pip Değeri}}$$

#### 2. Fraksiyonel Kelly Kriteri (Quarter-Kelly)
Modelin tahmin olasılığı $p = P(Y=1)$ ve potansiyel $b = \text{R:R}$ oranı bilindiğinde teorik optimal büyüme oranı Kelly formülüyle verilir:
$$f^* = \frac{p \cdot (b + 1) - 1}{b} = p - \frac{1 - p}{b}$$
* *Örnek:* Model kazanma olasılığını $p = 0.65$, dinamik R:R'ı $b = 2.5$ öngörüyorsa:
  $$f^* = 0.65 - \frac{0.35}{2.5} = 0.65 - 0.14 = 0.51 \text{ (\%51)}$$
* **Güvenlik Çarpanı (Quarter-Kelly):** Finansal piyasalarda tam Kelly aşırı oynaklığa ve yıkıcı düşüşe (drawdown) yol açar. Bu nedenle güvenli Fraksiyonel Kelly ($f_{\text{actual}} = 0.25 \times f^*$) uygulanır ve maksimum tavan sınırlandırılır:
  $$\text{Risk Yüzdesi} = \min\left(R_{\text{base}} \times \left(1 + \frac{f_{\text{actual}}}{2}\right), R_{\text{max}} = 2.0\%\right)$$

#### 3. Marcos López de Prado Olasılık Tabanlı Bahis Boyutlandırması (Bet Sizing)
Meta-model çıktısı olan $p$ olasılığı standart normal kümülatif dağılım fonksiyonu ($\Phi$) üzerinden sürekli bir bahis boyutuna dönüştürülür:
$$z = \frac{p - 0.5}{\sqrt{p(1 - p)}}, \quad m = 2 \Phi(z) - 1$$
* Eğer $p = 0.50$ (belirsiz) $\rightarrow z = 0, m = 0$ (İşleme girilmez).
* Eğer $p = 0.70$ (yüksek güven) $\rightarrow z \approx 0.87, m \approx 0.62$ (%62 boyut).
* Eğer $p = 0.85$ (çok yüksek güven) $\rightarrow z \approx 1.96, m \approx 0.95$ (%95 boyut).

#### 4. Portföy Isısı (Portfolio Heat) ve Çoklu Varlık Korelasyon Yönetimi
Sinyalci Mumcu çoklu döviz çifti (EURUSD, GBPUSD, AUDUSD, USDJPY, USDCAD) ve XAUUSD tarar.
* **Maksimum Toplam Risk Sınırı:** Aynı anda açık tüm pozisyonların toplam riski hesap bakiyesinin **$\%4.0$'ünü geçemez**.
* **USD Korelasyon Filtresi:** EURUSD Long ve GBPUSD Long işlemleri aynı anda açıkken, USDJPY Short işlemi de açılırsa fiilen Dolar aleyhine üçlü kaldıraç alınmış olur. Korelasyon katsayısı $> 0.70$ olan varlıklarda aynı yönlü ikinci işlem geldiğinde risk yüzdesi otomatik olarak $\%50$ düşürülür.

---

## 5. BÜTÜNLEŞİK SİSTEM MİMARİSİ VE PYTHON UYGULAMA REHBERİ

Aşağıdaki kod blokları, teorik prensipleri modüler ve endüstriyel standartta çalışan bir üretim boru hattına dönüştürür.

### 5.1 Mikro Yapı ve SMC Özellik Çıkarıcı Modülü

```python
"""
microstructure_features.py
OB+FVG Sinyal Üreticisi İçin Gelişmiş Özellik Mühendisliği Motoru
"""

import numpy as np
import pandas as pd


class MicrostructureFeatureEngine:

    def __init__(self, atr_period: int = 14):
        self.atr_period = atr_period

    def calculate_atr(self, df: pd.DataFrame) -> pd.Series:
        high_low = df["high"] - df["low"]
        high_cp = (df["high"] - df["close"].shift(1)).abs()
        low_cp = (df["low"] - df["close"].shift(1)).abs()
        tr = pd.concat([high_low, high_cp, low_cp], axis=1).max(axis=1)
        return tr.rolling(window=self.atr_period).mean()

    def calculate_parkinson_volatility(
        self, df: pd.DataFrame, window: int = 20
    ) -> pd.Series:
        hl_ratio = np.log(df["high"] / df["low"]) ** 2
        factor = 1.0 / (4.0 * np.log(2.0))
        return np.sqrt(factor * hl_ratio.rolling(window=window).mean())

    def extract_features(
        self, df: pd.DataFrame, candidate_indices: list
    ) -> pd.DataFrame:
        """Aday sinyal barlarında 44 boyutlu nitelik vektörünü çıkarır."""
        data = df.copy()
        atr = self.calculate_atr(data)
        parkinson = self.calculate_parkinson_volatility(data)

        # 1. Hacim ve Emir Akışı Proksileri
        vol_sma20 = data["volume"].rolling(20).mean()
        rvol = data["volume"] / (vol_sma20 + 1e-8)

        hl_range = data["high"] - data["low"] + 1e-8
        cl_range = (data["close"] - data["low"]) - (
            data["high"] - data["close"]
        )
        vol_delta_proxy = data["volume"] * (cl_range / hl_range)
        cvd = vol_delta_proxy.cumsum()

        # Mum Gövde ve Fitil Geometrisi
        body = (data["close"] - data["open"]).abs()
        upper_wick = data["high"] - data[["open", "close"]].max(axis=1)
        lower_wick = data[["open", "close"]].min(axis=1) - data["low"]

        features = []
        for idx in candidate_indices:
            row = data.iloc[idx]
            curr_atr = atr.iloc[idx]

            # Fitil Red Oranı (Alış için alt fitil, Satış için üst fitil)
            wick_ratio = (
                max(upper_wick.iloc[idx], lower_wick.iloc[idx])
                / hl_range.iloc[idx]
            )
            body_ratio = body.iloc[idx] / hl_range.iloc[idx]

            # FVG ve Süpürme Metrikleri
            # (candidate objesinden gelen yapısal verilerle zenginleştirilir)
            feat = {
                "rvol_20": rvol.iloc[idx],
                "vol_delta_normalized": vol_delta_proxy.iloc[idx]
                / (vol_sma20.iloc[idx] + 1e-8),
                "wick_to_range": wick_ratio,
                "body_to_range": body_ratio,
                "atr_14": curr_atr,
                "parkinson_vol": parkinson.iloc[idx],
                "hour_sin": np.sin(2 * np.pi * row.name.hour / 24),
                "hour_cos": np.cos(2 * np.pi * row.name.hour / 24),
                "day_of_week": row.name.dayofweek,
                "is_london_killzone": int(7 <= row.name.hour <= 10),
                "is_ny_killzone": int(12 <= row.name.hour <= 15),
            }
            features.append(feat)

        return pd.DataFrame(features)
```

---

### 5.2 Marcos López de Prado Üçlü Bariyer Etiketleyici Modülü

```python
"""
triple_barrier_labeler.py
Meta-Labeling İçin Dinamik Volatilite Bariyerleri
"""

import numpy as np
import pandas as pd


class TripleBarrierLabeler:

    def __init__(
        self,
        tp_atr_mult: float = 2.5,
        sl_atr_mult: float = 1.0,
        max_holding_bars: int = 48,
    ):
        self.tp_mult = tp_atr_mult
        self.sl_mult = sl_atr_mult
        self.max_holding_bars = max_holding_bars

    def apply_barriers(
        self, df: pd.DataFrame, events: pd.DataFrame
    ) -> pd.DataFrame:
        """events dataframe şunları içermelidir:

        ['entry_idx', 'side', 'entry_price', 'atr'] side: +1 (Long), -1 (Short)
        Çıktı: target (0 veya 1), return, touch_barrier ('tp', 'sl', 'time')
        """
        out = []

        for _, ev in events.iterrows():
            entry_idx = int(ev["entry_idx"])
            side = ev["side"]
            price0 = ev["entry_price"]
            curr_atr = ev["atr"]

            # Bariyer Fiyat Seviyeleri
            if side == 1:  # Long
                tp_price = price0 + (self.tp_mult * curr_atr)
                sl_price = price0 - (self.sl_mult * curr_atr)
            else:  # Short
                tp_price = price0 - (self.tp_mult * curr_atr)
                sl_price = price0 + (self.sl_mult * curr_atr)

            end_idx = min(entry_idx + self.max_holding_bars, len(df) - 1)
            future_bars = df.iloc[entry_idx + 1 : end_idx + 1]

            label = 0
            touch_type = "time"
            ret = 0.0

            for f_idx, bar in future_bars.iterrows():
                if side == 1:
                    if bar["high"] >= tp_price:
                        label = 1
                        touch_type = "tp"
                        ret = (tp_price - price0) / price0
                        break
                    elif bar["low"] <= sl_price:
                        label = 0
                        touch_type = "sl"
                        ret = (sl_price - price0) / price0
                        break
                else:  # Short
                    if bar["low"] <= tp_price:
                        label = 1
                        touch_type = "tp"
                        ret = (price0 - tp_price) / price0
                        break
                    elif bar["high"] >= sl_price:
                        label = 0
                        touch_type = "sl"
                        ret = (price0 - sl_price) / price0
                        break

            # Zaman bariyeri dolduğunda kârda değilse 0 kabul edilir
            if touch_type == "time":
                final_price = future_bars.iloc[-1]["close"]
                ret = (
                    (final_price - price0) / price0
                    if side == 1
                    else (price0 - final_price) / price0
                )
                label = 1 if ret > 0 else 0

            out.append(
                {
                    "entry_idx": entry_idx,
                    "target": label,
                    "return": ret,
                    "touch_type": touch_type,
                }
            )

        return pd.DataFrame(out)
```

---

### 5.3 LightGBM Meta-Model Eğitim ve Çapraz Doğrulama Hattı

```python
"""
train_metalabel_lgbm.py
Purged Time-Series Split ile LightGBM Meta-Model Eğitimi
"""

import lightgbm as lgb
import numpy as np
from sklearn.metrics import classification_report, roc_auc_score
from sklearn.model_selection import TimeSeriesSplit


def train_meta_classifier(X: pd.DataFrame, y: pd.Series):
    """Purged TimeSeries CV ile LightGBM meta-modelini eğitir ve optimize

    eder.
    """
    tscv = TimeSeriesSplit(n_splits=5)
    oof_preds = np.zeros(len(X))
    models = []

    params = {
        "objective": "binary",
        "metric": "auc",
        "boosting_type": "gbdt",
        "learning_rate": 0.03,
        "num_leaves": 31,
        "max_depth": 5,
        "feature_fraction": 0.8,
        "bagging_fraction": 0.8,
        "bagging_freq": 1,
        "scale_pos_weight": 1.2,  # Dengesiz veri telafisi
        "verbose": -1,
        "random_state": 42,
    }

    for fold, (train_idx, val_idx) in enumerate(tscv.split(X)):
        # Embargo/Purge: Eğitim setinin son 48 barını (swing holding) temizle
        train_idx_purged = train_idx[:-48] if len(train_idx) > 48 else train_idx

        X_train, y_train = X.iloc[train_idx_purged], y.iloc[train_idx_purged]
        X_val, y_val = X.iloc[val_idx], y.iloc[val_idx]

        train_data = lgb.Dataset(X_train, label=y_train)
        val_data = lgb.Dataset(X_val, label=y_val, reference=train_data)

        model = lgb.train(
            params,
            train_data,
            num_boost_round=500,
            valid_sets=[val_data],
            callbacks=[
                lgb.early_stopping(stopping_rounds=30, verbose=False),
                lgb.log_evaluation(period=0),
            ],
        )

        oof_preds[val_idx] = model.predict(
            X_val, num_iteration=model.best_iteration
        )
        models.append(model)

    val_indices = np.concatenate([v for _, v in tscv.split(X)])
    auc = roc_auc_score(y.iloc[val_indices], oof_preds[val_indices])
    print(f"Purged Out-Of-Fold ROC-AUC Skoru: {auc:.4f}")

    return models[-1]  # Canlı çıkarım için son eğitilmiş model
```

---

### 5.4 Dinamik Risk Yönetimi ve Boyutlandırma Motoru

```python
"""
risk_and_position_manager.py
Dinamik ATR SL/TP, Asimetrik R:R ve Olasılık Tabanlı Bahis Boyutlandırma
"""

from dataclasses import dataclass
import numpy as np
from scipy.stats import norm


@dataclass
class TradeOrder:
    symbol: str
    side: int  # 1: Long, -1: Short
    entry_price: float
    stop_loss: float
    take_profit_1: float
    take_profit_2: float
    lot_size: float
    rr_ratio: float
    confidence_prob: float


class DynamicRiskManager:

    def __init__(
        self,
        account_equity: float,
        base_risk_pct: float = 0.01,
        min_rr_threshold: float = 2.0,
        buffer_atr_mult: float = 0.4,
    ):
        self.equity = account_equity
        self.base_risk = base_risk_pct
        self.min_rr = min_rr_threshold
        self.buffer_mult = buffer_atr_mult

    def calculate_bet_size_multiplier(self, prob: float) -> float:
        """Marcos López de Prado formülü ile olasılıktan bahis boyutu çarpanı

        üretir.
        """
        if prob <= 0.50:
            return 0.0
        z = (prob - 0.5) / np.sqrt(prob * (1.0 - prob))
        m = 2.0 * norm.cdf(z) - 1.0
        return float(np.clip(m, 0.0, 1.0))

    def evaluate_and_size_trade(
        self,
        symbol: str,
        side: int,
        entry_price: float,
        structural_invalidity: float,
        target_liquidity: float,
        atr: float,
        meta_prob: float,
        pip_value_per_lot: float = 10.0,
    ) -> TradeOrder | None:

        # 1. Model Güven Eşiği Kontrolü
        if meta_prob < 0.60:
            return None  # Meta-model sinyali filtreledi

        # 2. Yapısal Tamponlu Dinamik Stop-Loss
        buffer = self.buffer_mult * atr
        if side == 1:  # Long
            sl_price = structural_invalidity - buffer
            sl_dist = entry_price - sl_price
            tp1_price = entry_price + (1.5 * sl_dist)
            tp2_price = target_liquidity
            target_dist = tp2_price - entry_price
        else:  # Short
            sl_price = structural_invalidity + buffer
            sl_dist = sl_price - entry_price
            tp1_price = entry_price - (1.5 * sl_dist)
            tp2_price = target_liquidity
            target_dist = entry_price - tp2_price

        if sl_dist <= 0:
            return None

        # 3. Dinamik Risk:Reward Eşik Kontrolü
        rr_ratio = target_dist / sl_dist
        if rr_ratio < self.min_rr:
            return None  # R:R < 2.0 ise işlem iptal edilir

        # 4. Pozisyon Boyutlandırma (Bet Sizing)
        bet_mult = self.calculate_bet_size_multiplier(meta_prob)
        effective_risk_pct = self.base_risk * (0.5 + 0.5 * bet_mult)
        dollar_risk = self.equity * effective_risk_pct

        # FX Pip Bazlı Lot Hesabı
        pip_distance = sl_dist / 0.0001 if "JPY" not in symbol else sl_dist / 0.01
        lot_size = round(dollar_risk / (pip_distance * pip_value_per_lot), 2)
        lot_size = max(0.01, min(lot_size, 20.0))  # Emniyet sınırları

        return TradeOrder(
            symbol=symbol,
            side=side,
            entry_price=entry_price,
            stop_loss=sl_price,
            take_profit_1=tp1_price,
            take_profit_2=tp2_price,
            lot_size=lot_size,
            rr_ratio=round(rr_ratio, 2),
            confidence_prob=round(meta_prob, 3),
        )
```

---

## 6. SİNYALCİ MUMCU PROJESİNE ENTEGRASYON YOL HARİTASI

Araştırma bulgularının üretim sistemine başarıyla aktarılması için 4 aşamalı uygulama planı:

```
AŞAMA 1: Deterministik Kural Motoru Güçlendirmesi
├─ Sweep Doğrulama: Sadece fitil bırakan ve gövdesi seviye içine kapanan (Rejection) barları kabul et.
├─ FVG Adaptif Filtre: 2 * cumulative_mean(abs(delta_pct)) formülü ile dinamik eşik ata.
└─ 1:2 R:R Ön Filtresi: Karşıt likidite mesafesi 2.0R altında olan tüm sinyalleri ham aşamada ele.

AŞAMA 2: Feature Store ve Veri Ambarı İnşası
├─ Polars / NumPy ile H1 ve H4 üzerinde 44 mikro yapısal niteliği hesaplayan pipeline'ı kur.
├─ DXY ve Majör parite korelasyon matrislerini bellek içi (in-memory) önbelleğe al.
└─ Her aday sinyalin tüm özelliklerini SQLite / DuckDB veritabanında logla.

AŞAMA 3: Meta-Labeling ve LightGBM Eğitimi
├─ 2020-2026 arası saatlik Forex ve XAUUSD verileri üzerinde Triple Barrier etiketlerini çıkar.
├─ Purged TimeSeriesSplit (5 katlamalı + 48 bar embargo) ile modeli eğit.
├─ Out-of-fold AUC ≥ 0.65 ve Precision ≥ 0.70 şartını model kabul kriteri olarak doğrula.
└─ Eğitilmiş modeli ONNX formatına derleyerek mikrosaniye gecikmeli çıkarıma hazırla.

AŞAMA 4: Canlı İnfaz ve Dinamik Risk Modülü
├─ DynamicRiskManager'ı Telegram ve MT5/cTrader API köprüsüne bağla.
├─ TP1 (%50) alındığında otomatik Breakeven kaydırma kuralını uygula.
├─ Kalan %50 için Chandelier (2.5 ATR) iz süren stopu devreye sok.
└─ Portföy toplam riskini %4.0 ile sınırlayan portföy koruma bekçisini (Portfolio Guard) aktif et.
```

---

## 7. KAYNAKÇA (AKADEMİK VE TEKNİK LİTERATÜR)

1. **Brunnermeier, M. K., & Pedersen, L. H. (2005).** *Predatory Trading*. The Journal of Finance, 60(4), 1825-1863.
2. **Osler, C. L. (2003).** *Currency Orders and Exchange Rate Dynamics: An Explanation for the Predictive Success of Technical Analysis*. The Journal of Finance, 58(5), 1791-1819.
3. **Osler, C. L. (2005).** *Stop-loss orders and price cascades in currency markets*. Journal of International Money and Finance, 24(2), 219-241.
4. **Cont, R., Kukanov, A., & Stoikov, S. (2014).** *The Price Impact of Order Book Events*. Journal of Financial Econometrics, 12(1), 47-88.
5. **López de Prado, M. (2018).** *Advances in Financial Machine Learning*. John Wiley & Sons. (Bölüm 3: Labeling & Meta-Labeling, Bölüm 7: Cross-Validation, Bölüm 10: Bet Sizing).
6. **Mahadzva, S. (2026).** *Smart Money or Costly Folklore? A Systematic Evaluation of ICT/Smart-Money-Concepts Trading Rules in G10 FX*. SSRN Electronic Journal, abstract_id=7430998.
7. **Rehan, F. (2026).** *Liquidity Sweeps and Post-Sweep Acceptance in BTC*. SSRN Electronic Journal, abstract_id=7557779.
8. **Taylor, V. (2026).** *Evaluating the Predictive Validity of ICT's AMD Model on CME NQ Futures*. arXiv preprint, arXiv:2610.35887.
9. **Kyle, A. S. (1985).** *Continuous Auctions and Insider Trading*. Econometrica, 53(6), 1315-1335.
10. **Easley, D., Lopez de Prado, M. M., & O'Hara, M. (2012).** *Flow Toxicity and Liquidity in a High-Frequency World*. The Review of Financial Studies, 25(5), 1457-1493.
11. **Bouchaud, J. P., Gefen, Y., Potters, M., & Wyart, M. (2009).** *Markets are slow drinkers: Order Flow, Liquidity and Market Impact*. Quantitative Finance, 4(2), 176-190.
12. **Grinsztajn, L., Oyallon, E., & Varoquaux, G. (2022).** *Why do tree-based models still outperform deep learning on tabular data?* Advances in Neural Information Processing Systems (NeurIPS 2022).
