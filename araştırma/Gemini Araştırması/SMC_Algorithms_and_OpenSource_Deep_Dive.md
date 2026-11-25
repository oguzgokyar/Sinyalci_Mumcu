# Açık Kaynak SMC (Smart Money Concepts), Order Block (OB) ve Fair Value Gap (FVG) Derinlemesine Algoritmik Araştırma Raporu

**Hedef Vade:** 12-72 Saatlik Forex (EURUSD, GBPUSD) ve Emtia (XAUUSD, BRENT/WTI) Swing/Intraday Ticaret Sistemi  
**Tarih:** Kasım 2026  
**Kapsam:** GitHub, TradingView (Pine Script v5/v6), Python (Polars/NumPy/VectorBT/NautilusTrader) Algoritmik Mimarileri  

---

## 1. GITHUB VE AÇIK KAYNAK DÜNYASINDA ÖNE ÇIKAN REPOLAR

Kurumsal emir akışını ve ICT/SMC prensiplerini kod tabanına döken açık kaynak ekosistemi incelendiğinde, öne çıkan 6 ana mimari kategori ve temsilci repolar şunlardır:

### 1.1. `joshyattridge/smart-money-concepts` (PyPI: `smartmoneyconcepts`)
- **Konum:** Python dünyasında en popüler (>2.2k ⭐, 900+ fork) bağımsız SMC hesaplama kütüphanesi.
- **Mimari:** NumPy ve Pandas vektörizasyonu ile hesaplanan saf analitik katman.
- **Metotlar:**
  - `smc.fvg(ohlc, join_consecutive=False)`: 3 barlık dengesizlik tespiti, bitişik FVG'leri birleştirme ve ileriye dönük mitigasyon indeksi (`MitigatedIndex`) atama.
  - `smc.swing_highs_lows(ohlc, swing_length=50)`: Çift yönlü kayan pencere (rolling window) ile ekstremum tespiti ve ardışık tepeleri/dipleri tekilleştirme (`consecutive_highs/lows deduplication`).
  - `smc.bos_choch(ohlc, swing_highs_lows, close_break=True)`: Son 4 yapısal noktanın dizilimini `[-1, 1, -1, 1]` kontrol ederek trend devamı (BOS) veya trend dönüşü (CHoCH) ayrımı.
  - `smc.ob(ohlc, swing_highs_lows, close_mitigation=False)`: Kırılımdan önceki minimum/maksimum mumu bulma, hacim soğurma yüzdesi hesaplama ve `breaker` dönüşümü takibi.
  - `smc.retracements(ohlc, swing_highs_lows)`: Dealing range içindeki derinlik ve OTE geri çekilme yüzdeleri.
- **Değerlendirme:** Güvenilir bir matematiksel baz sunar; ancak canlı barlarda sağ pencere gecikmesi (lag) olduğundan kırılım anları için canlı olay güdümlü (event-driven) modifikasyon gerektirir.

### 1.2. `islero/ICT-NT` (NautilusTrader Tabanlı Kurumsal ICT Çerçevesi)
- **Konum:** Endüstriyel seviyedeki C++/Cython tabanlı `nautilus_trader` üzerinde ICT algoritmalarını çalıştıran en gelişmiş mimari.
- **Mimari Yaklaşım:**
  - **SharedState (Blackboard Mimari Deseni):** Çoklu zaman dilimi göstergelerinin ve kural motorlarının durumlarını merkezi bir thread-safe durum deposunda paylaşması.
  - **Kural Tabanlı Boru Hattı (`RuleBase`):**
    - `DailyBiasRule`: Günlük operasyonel yön tayini (SmartPivotPoints + Displacement + Zone OTE + Weekly block kontrolü).
    - `MarketStructureRule`: Trend yönünün (HH/HL/LH/LL) durum makinesi takibi.
    - `EntryIctRule`: Turtle Soup likidite süpürmesi ile HTF Bias birleşimi.
    - `ExpectedTargetRule` & `RewardRiskRatioRule`: Karşıt likidite havuzlarına göre minimum 1:2.0 R/R şartı.
- **Önemi:** 12-72 saatlik vadeler için gecikmesiz (lookahead-bias barındırmayan) ve bar kapanışlarına duyarlı gerçekçi infaz mimarisi sağlar.

### 1.3. `harshatangirala/smc-ict-research` (LuxAlgo Python Çevirisi ve İstatistiksel Analiz)
- **Konum:** TradingView'in pazar lideri LuxAlgo göstergelerinin satır satır Python'a aktarıldığı ve 16 yıllık S&P 500 verisinde test edildiği bilimsel repo.
- **Kritik Katkıları:**
  - `docs/specs/*.yaml`: SMC konseptlerinin en net matematiksel spesifikasyonlarını tanımlamıştır.
  - **Outlier Volatilite Filtresi:** `(High - Low) >= 2 * ATR` olan haber spikelarını Order Block belirlemesinden çıkaran `high_vol_bar` mantığı.
  - **Displacement Formülü:** Gövde ortalaması `SMA(body, 5)` ve fitil katsayısı (`wick <= 0.36 * body`) ile mükemmel kurumsal mum tespiti.
  - **Adaptif FVG Eşiği:** Sabit pip yerine kümülatif getiri mutlak ortalamasının 2 katı (`2 * cumulative_mean(abs(delta_pct))`) ile piyasa rejimine dinamik uyum.

### 1.4. `frankabingale1111/smc-backtest` (VectorBT ile XAUUSD/Metaller İçin SMC Motoru)
- **Konum:** Numba ile optimize edilmiş `vectorbt` motoruyla çalışan, özellikle XAUUSD (Altın) ve Kripto için geliştirilmiş sistem.
- **Öne Çıkan Özellikleri:**
  - H4 SMA/Yapısal Bias + Günlük Likidite Süpürmesi (PDH/PDL Stop Hunt) + H1 FVG Retest modeli.
  - **0-12 Puanlık "Setup Scoring" Sistemi:** Yanlış sinyalleri filtrelemek için sadece skoru $\ge 8$ olan "A+ Setup"lara giriş izni verilmesi.
  - Fitil oranı analizi: Likidite süpüren mumun fitilinin toplam aralığa oranı (`wick / range`).

### 1.5. `nerds-gaming/xauusd-ml-trader` (`smc_strategy.py`)
- **Konum:** Altın (XAUUSD) için Makine Öğrenimi ve SMC göstergelerini birleştiren strateji reposu.
- **Öne Çıkan Özellikleri:**
  - **OB %50 Denge Noktası (Mean Threshold / Equilibrium Tap):** Limit emirlerin tam OB kutusunun ortasına yerleştirilmesi, böylece Stop-Loss mesafesinin daraltılıp Risk/Reward oranının 1:3 - 1:4 seviyesine çıkarılması.
  - Likidite süpürmesi sonrasında kurulan OB kurulumlarına ek güven skoru (`confidence_bonus = 0.2`) verilmesi.

### 1.6. TradingView Pine Script v5/v6 Referansları (LuxAlgo SMC & Nephew_Sam_)
- `swings(len)` fonksiyonu: Geçmiş barlarda en yüksek/en düşük barları takip edip trend osilatörü (`os`) ile teyit eden gecikmesiz pivot mimarisi.
- `display_ob()` ve `box.set_extend()`: Canlı grafikte barlar ilerledikçe kırılmayan OB'lerin sağa uzatılması, fiyat kutu tabanını kırdığı anda kutunun dondurulup yeni Breaker Block başlatılması.

---

## 2. MATEMATİKSEL TESPİT FORMÜLLERİ VE ALGORİTMİK KURALLAR

Algoritmik bir sistemde "göz kararı" sübjektif yorumlar geçersizdir. Aşağıdaki kurallar, açık kaynak projelerin en sağlam matematiksel sentezidir:

### 2.1. Kurumsal Yer Değiştirme (Displacement) Formülasyonu
Bir hareketin perakende gürültüsü değil, kurumsal emir akışı olduğunu doğrulamak için:
$$\text{Body}_i = |\text{Close}_i - \text{Open}_i|$$
$$\text{Range}_i = \text{High}_i - \text{Low}_i$$
$$\overline{\text{Body}}_{i, k} = \frac{1}{k} \sum_{m=0}^{k-1} \text{Body}_{i-m} \quad (k=5)$$

**Zorunlu Koşullar (ICT Displacement Candle):**
1. **Gövde Üstünlüğü:** $\text{Body}_i > \overline{\text{Body}}_{i, 5}$ ve $\text{Body}_i \ge 1.2 \times \text{ATR}(14)_i$
2. **Fitil Simetrisi (Clean Body):**
   $$\text{UpperWick}_i = \text{High}_i - \max(\text{Open}_i, \text{Close}_i) \le 0.36 \times \text{Body}_i$$
   $$\text{LowerWick}_i = \min(\text{Open}_i, \text{Close}_i) - \text{Low}_i \le 0.36 \times \text{Body}_i$$
3. **Yön Teyidi:**
   - $\text{Bullish Displacement} \iff \text{Close}_i > \text{Open}_i \land \text{Gövde Üstünlüğü} \land \text{Fitil Simetrisi}$
   - $\text{Bearish Displacement} \iff \text{Close}_i < \text{Open}_i \land \text{Gövde Üstünlüğü} \land \text{Fitil Simetrisi}$

### 2.2. Fair Value Gap (FVG) ve Consequent Encroachment (CE)
Ardışık 3 mumluk pencere $[i-2, i-1, i]$:
- **Bullish FVG (Alış Dengesizliği / BISI):**
  $$\text{Low}_i > \text{High}_{i-2} \quad \text{ve} \quad \text{Close}_{i-1} > \text{High}_{i-2}$$
  $$\text{FVG Top} = \text{Low}_i, \quad \text{FVG Bottom} = \text{High}_{i-2}$$
  $$\text{Consequent Encroachment (CE - 50\%)} = \frac{\text{FVG Top} + \text{FVG Bottom}}{2}$$
- **Bearish FVG (Satış Dengesizliği / SIBI):**
  $$\text{High}_i < \text{Low}_{i-2} \quad \text{ve} \quad \text{Close}_{i-1} < \text{Low}_{i-2}$$
  $$\text{FVG Top} = \text{Low}_{i-2}, \quad \text{FVG Bottom} = \text{High}_i$$
  $$\text{Consequent Encroachment (CE - 50\%)} = \frac{\text{FVG Top} + \text{FVG Bottom}}{2}$$
- **Dinamik Boyut Filtresi (Volatilite Uyarlamalı):**
  $$\Delta\%_{i-1} = \frac{|\text{Close}_{i-1} - \text{Open}_{i-1}|}{\text{Open}_{i-1}} \times 100$$
  $$\text{Adaptive Threshold}_i = 2 \times \frac{1}{N} \sum_{t=1}^N \Delta\%_t$$
  $$\text{Şart:} \quad \Delta\%_{i-1} > \text{Adaptive Threshold}_i \quad \text{ve} \quad (\text{FVG Top} - \text{FVG Bottom}) \ge 0.5 \times \text{ATR}(14)_i$$
- **Mitigasyon ve Invalidation Durumları:**
  - *Unmitigated (Aktif):* Fiyat henüz FVG bölgesine değmedi.
  - *Partially Mitigated (CE Tap):* Fiyat CE (%50) seviyesine dokundu ve reaksiyon verdi (Optimal Limit Girişi).
  - *Fully Mitigated (Kapanmış):* Fiyat FVG tabanını/tavanını tamamen örttü ($\text{Low}_t \le \text{FVG Bottom}$ bullish için).
  - *Inversion FVG (IFVG):* Fiyat FVG'yi zıt yönde güçlü gövdeyle kırdığında, eski destek artık direnç (veya tersi) olarak saklanır.

### 2.3. Order Block (OB) ve Mean Threshold (MT)
Order Block, bir likidite süpürmesi veya yapısal kırılımdan (BOS) önceki kurumsal konsolidasyon veya ters yönlü son mumdur.
- **Volatilite Ayıklama Eşiği (Outlier Guard):**
  $$\text{ValidCandle}_k \iff (\text{High}_k - \text{Low}_k) < 2.0 \times \text{ATR}(14)_k$$
- **Bullish Order Block Tespiti:**
  Bar $t$ anında bir Swing High yukarı kırıldığında ($\text{Close}_t > \text{SwingHigh}$):
  $$k^* = \arg\min_{k \in [\text{pivot\_index}, t)} \text{Low}_k \quad \text{şartıyla} \quad \text{ValidCandle}_k$$
  $$\text{OB Top} = \text{High}_{k^*}, \quad \text{OB Bottom} = \text{Low}_{k^*}$$
  $$\text{Mean Threshold (MT - 50\%)} = \frac{\text{High}_{k^*} + \text{Low}_{k^*}}{2}$$
- **Bearish Order Block Tespiti:**
  Bar $t$ anında bir Swing Low aşağı kırıldığında ($\text{Close}_t < \text{SwingLow}$):
  $$k^* = \arg\max_{k \in [\text{pivot\_index}, t)} \text{High}_k \quad \text{şartıyla} \quad \text{ValidCandle}_k$$
  $$\text{OB Top} = \text{High}_{k^*}, \quad \text{OB Bottom} = \text{Low}_{k^*}$$
  $$\text{Mean Threshold (MT - 50\%)} = \frac{\text{High}_{k^*} + \text{Low}_{k^*}}{2}$$
- **Hacim Soğurma Skoru (Volume Absorption):**
  $$\text{OB Strength} = \left(\frac{\text{Displacement}}{\text{ATR}_{14}}\right) \times \left(\frac{\text{Volume}_{k^*} + \text{Volume}_{k^*+1}}{\overline{\text{Volume}}_{20}}\right)$$
- **İptal ve Breaker Block Geçişi:**
  - Bullish OB için: Fiyat mumu $\text{Close}_m < \text{OB Bottom}$ yaparsa OB geçersiz olur ve Bearish Breaker Block'a çevrilir.
  - Bearish OB için: Fiyat mumu $\text{Close}_m > \text{OB Top}$ yaparsa Bullish Breaker Block'a çevrilir.

### 2.4. Piyasa Yapısı: BOS ve CHoCH Ayrımı
- **Pivots (Fraktal Ekstremumlar):**
  Sol ve sağ bakış penceresi $L$ (H4 için $L=5$, H1 için $L=8$):
  $$\text{PivotHigh}_i = \text{High}_i == \max(\text{High}_{i-L:i+L})$$
  $$\text{PivotLow}_i = \text{Low}_i == \min(\text{Low}_{i-L:i+L})$$
- **Geçiş Durum Tablosu:**
  Fiyat $H_{\text{last}}$ (Son teyitli Swing High) üzerine mum kapanışı yaptığında:
  $$\text{Signal} = \begin{cases} \text{BOS (Trend Devamı)}, & \text{eğer } \text{Trend}_{\text{prev}} == \text{BULLISH} \\ \text{CHoCH (Karakter Değişimi/Dönüş)}, & \text{eğer } \text{Trend}_{\text{prev}} == \text{BEARISH} \end{cases}$$
  $$\text{Trend}_{\text{new}} \gets \text{BULLISH}$$
  
  Fiyat $L_{\text{last}}$ (Son teyitli Swing Low) altına mum kapanışı yaptığında:
  $$\text{Signal} = \begin{cases} \text{BOS (Trend Devamı)}, & \text{eğer } \text{Trend}_{\text{prev}} == \text{BEARISH} \\ \text{CHoCH (Karakter Değişimi/Dönüş)}, & \text{eğer } \text{Trend}_{\text{prev}} == \text{BULLISH} \end{cases}$$
  $$\text{Trend}_{\text{new}} \gets \text{BEARISH}$$

### 2.5. Premium / Discount ve OTE (Optimal Trade Entry)
İşlem yapılan majör aralık ($\text{Dealing Range}$): Son majör tepe ($R_H$) ve dip ($R_L$).
$$\text{Range} = R_H - R_L$$
$$\text{Equilibrium (EQ - 50\%)} = R_L + 0.50 \times \text{Range}$$
$$\text{Premium Zone (Satış Alanı)} = [R_L + 0.50 \times \text{Range}, \ R_H]$$
$$\text{Discount Zone (Alış Alanı)} = [R_L, \ R_L + 0.50 \times \text{Range}]$$
$$\text{OTE Bullish Fibonacci Alanı} = [R_H - 0.786 \times \text{Range}, \ R_H - 0.618 \times \text{Range}]$$
$$\text{OTE Bearish Fibonacci Alanı} = [R_L + 0.618 \times \text{Range}, \ R_L + 0.786 \times \text{Range}]$$
**Sıkı Filtre Kuralı:** Discount bölgesinde olmayan hiçbir Bullish OB/FVG'ye ALIŞ emri verilmez; Premium bölgesinde olmayan hiçbir Bearish OB/FVG'ye SATIŞ emri verilmez.

---

## 3. 12-72 SAATLİK FOREX VE EMTİA MİMARİSİ (D1 -> H4 -> H1)

12 ila 72 saatlik swing pozisyonlar için sinyal ve veri akışı hiyerarşisi aşağıda modellenmiştir:

```
┌────────────────────────────────────────────────────────────────────────┐
│ 1. DÜZEY: D1 (GÜNLÜK) MAKRO FİLTRE & BİAS MOTORU                      │
│ - D1 Trend Yönü: 20 Günlük EMA/SMA & D1 CHoCH Durumu                   │
│ - Likidite Referansları: PDH (Önceki Gün High), PDL (Önceki Gün Low)   │
│ - Makro Dealing Range: Equilibrium (%50) konumu                        │
│ Çıktı: BIAS_DIRECTION (+1 Long, -1 Short, 0 Nötr)                      │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│ 2. DÜZEY: H4 (4 SAATLİK) YAPI VE POI (POINT OF INTEREST) HARİTASI      │
│ - H4 Swing Yapısı (HH, HL, LH, LL) & H4 BOS Kontrolü                   │
│ - H4 Order Block'lar (Hacim ve ATR filtreli)                           │
│ - H4 Fair Value Gap'ler & Consequent Encroachment (%50) Seviyeleri     │
│ - Likidite Süpürmesi Tespiti: PDH/PDL veya H4 swing seviyesi üzerinde  │
│   fitil bırakıp gövdeyle içeri dönme (Turtle Soup Stop-Hunt)           │
│ Çıktı: ACTIVE_POIs Listesi [Tür, Üst Fiyat, Alt Fiyat, %50 Seviyesi]   │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│ 3. DÜZEY: H1 (1 SAATLİK) TETİKLEME, TEYİT VE İNFAZ MOTORU              │
│ - Fiyat H4 POI bölgesine dokundu mu? (POI Tap Detection)               │
│ - H1 zaman diliminde CHoCH (Karakter Değişimi) oluştu mu?              │
│ - Kırılım mumunda Displacement ve H1 FVG teyidi var mı?                │
│ - Confluence Skorlama Motoru (0 - 12 Puan Kontrolü)                    │
│ Çıktı: ENTRY_SIGNAL, LIMIT_PRICE, STOP_LOSS, TAKE_PROFIT_1, TP_2       │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│ 4. DÜZEY: RİSK YÖNETİMİ & POZİSYON DURUM MAKİNESİ                      │
│ - Risk Parametresi: Hesap bakiyesinin %1.0'ı                           │
│ - Dinamik Lot = (Bakiye * %1) / (Giriş - SL Puanı * Tick Değeri)       │
│ - 1:1.5 R/R Seviyesinde -> Stop-Loss Giriş Fiyatına (Breakeven) Çekilir│
│ - 1:2.0 R/R Seviyesinde -> Pozisyonun %50'si Kapatılır (Partial TP)    │
│ - Kalan %50 -> Karşıt Likidite Havuzuna (PDH/PDL/EQL/EQH) Taşınır      │
└────────────────────────────────────────────────────────────────────────┘
```

### 3.1. Confluence Skorlama Matrisi (0-12 Puan)
Bir sinyalin infaz edilebilmesi için toplam skorun **$\ge 8$** olması zorunludur:

| Bileşen | Koşul | Puan |
|---------|-------|------|
| **HTF Bias Uyumu** | D1 ve H4 trend yönü aynı yönde | +3 Puan |
| **Bölge Doğrulaması** | Alış için Discount (<%50), Satış için Premium (>%50) | +2 Puan |
| **Likidite Süpürmesi** | PDH/PDL veya majör H4 pivotu taranıp geri dönüldü (Sweep) | +3 Puan |
| **Displacement Gücü** | Kırılım mumu gövdesi > 1.5×ATR ve fitiller < %36 | +2 Puan |
| **FVG / OB Confluence** | H4 OB ile H1 FVG aynı fiyat aralığında örtüşüyor | +2 Puan |
| **Zaman / Seans Filtresi** | Londra (07:00-10:00 UTC) veya New York (12:00-15:00 UTC) Killzone | +1 Bonus |

### 3.2. Pozisyon Durum Makinesi (State Machine) Diyagramı

```
   ┌────────────────────┐
   │    1. SCAN_BIAS    │ ◄─── (Döngü Başı)
   └─────────┬──────────┘
             │ D1/H4 Bias = BULLISH & POI Bulundu
             ▼
   ┌────────────────────┐
   │ 2. WAIT_POI_TOUCH  │
   └─────────┬──────────┘
             │ Fiyat H4 POI / Discount bölgesine girdi
             ▼
   ┌────────────────────┐
   │ 3. SWEEP_AND_REJECT│
   └─────────┬──────────┘
             │ Fitille likidite süpürüldü (Turtle Soup)
             ▼
   ┌────────────────────┐
   │ 4. LTF_CHoCH_CONF  │
   └─────────┬──────────┘
             │ H1 mumunda yukarı CHoCH + FVG oluştu & Skor >= 8
             ▼
   ┌────────────────────┐
   │ 5. LIMIT_ORDER_SET │ Limit = FVG CE (%50) veya OB MT
   └─────────┬──────────┘ SL = Swing Low - 0.5 ATR
             │ Fiyat limite ulaştı ve pozisyon açıldı
             ▼
   ┌────────────────────┐
   │ 6. IN_POSITION     │
   └─────────┬──────────┘
             │ ──► Fiyat +1.5R ──► SL = Entry (Breakeven)
             │ ──► Fiyat +2.0R ──► %50 Kısmi Kâr Al (Partial)
             │ ──► Karşıt EQL/EQH veya +3.0R ──► Tam Kapanış
             ▼
   ┌────────────────────┐
   │ 7. POSITION_CLOSED │
   └────────────────────┘
```

---

## 4. PARİTE VE EMTİA ÖZELİNDE PARAMETRE OPTİMİZASYONLARI

12-72 saatlik swing işlemlerde enstrüman dinamikleri farklılık gösterir:

1. **XAUUSD (Altın):**
   - Karakteristik: Yüksek volatilite, derin likidite süpürmeleri (false breakouts).
   - Eşikler: Likidite süpürme penetrasyonu en az `0.35 * ATR(14)` olmalıdır.
   - Giriş: OB kenarı yerine kesinlikle **%50 Mean Threshold** veya FVG %50 CE beklenmelidir; aksi takdirde SL mesafesi çok genişler.
   - En verimli seans: New York Açılışı ve London/NY çakışması (12:00 - 16:00 UTC).

2. **EURUSD & GBPUSD (Forex):**
   - Karakteristik: Temiz seans döngüleri (London Killzone 07:00-10:00 UTC).
   - Eşikler: Asya seansı tepe/dip noktalarının Londra açılışında süpürülmesi (Judas Swing) en yüksek başarı oranına sahiptir.
   - Yayılım: Spread ve gecelik taşıma maliyeti (swap) swing pozisyonlarda dikkate alınmalıdır.

3. **BRENT / WTI (Ham Petrol):**
   - Karakteristik: Trend devamlılığı yüksektir. BOS yönündeki FVG retestleri, trend tersi CHoCH kurulumlarından %30 daha kârlıdır.
   - Çarşamba günleri EIA Stok verileri açıklanırken (14:30 UTC) yeni limit emir konulmamalı, açık pozisyonlar korunmalıdır.

---

## 5. SONUÇ VE ÖNERİLEN MİMARİ KARARLAR

Açık kaynak dünyasındaki en başarılı uygulamalar sentezlendiğinde, `Sinyalci_Mumcu` botumuz için şu kararlar alınmıştır:

1. **Gecikmesiz Vektörize Çekirdek:** Canlı barlarda "lookahead bias"ı önlemek için barlar kapandığında teyit edilen fraktal pivotlar ve barlık olay motoru kullanılacaktır.
2. **Kural Tabanlı Skorlama (Gating Engine):** Hiçbir tekil indikatör tek başına işlem açmayacak; D1 Bias + H4 POI + H1 CHoCH + Likidite Süpürmesi şartlarını içeren $\ge 8/12$ puan kuralı işletilecektir.
3. **Equilibrium Tap Limit Emirleri:** Piyasa emri (Market Order) yerine her zaman OB'nin %50 denge seviyesine Limit Emir bırakılarak risk/getiri oranı asimetrik olarak yükseltilecektir.
