---
title: Araştırma — SMC Uyumlu SL/TP Yöntemi ve Strateji Boşluk Analizi (25.11.2026)
created: 2026-11-25
updated: 2026-11-25
type: research
tags: [arastirma, sl_tp, orderblock, fvg, backtest, bosluk_analizi, haber_kaynagi]
---

# SMC Uyumlu SL/TP Yöntemi ve Strateji Boşluk Analizi

- durum:: arastirma_tamam_karar_bekliyor
- veri:: Yahoo 15m 60 gün (02.09–25.11.2026) → H1; EURUSD, GBPUSD, USDJPY, XAU (GC=F vekili)
- betikler:: `araştırma/Hermes Araştırma/sltp_backtest_2026-11-25/`
- ilgili:: [[Islem_Analizi_2026-11-25]], [[02_Cekirdek_Moduller/SMC_Algoritmik_Motor]], [[02_Cekirdek_Moduller/Risk_ve_Yurutme_Motoru]]

## 1. Yöntem
- Sinyaller projenin kendi `ScreenerEngine.analyze_symbol` fonksiyonuyla, son 50 kapanmış H1 mumu kullanılarak üretildi. v1 skorunun birebir yeniden üretildiği `assert` ile doğrulandı.
- İşlem yolu 15 dakikalık mumlarla izlendi. Aynı mumda hem SL hem TP görülürse SL kabul edildi (muhafazakâr varsayım). Spread R'den düşüldü. Sembol başına aynı anda tek pozisyon, en uzun tutma 72 saat.
- Standart hata: R ∈ {−1, +2} için yaklaşık 1,4/√n. n=450 → ±0,07R, n=150 → ±0,12R. 0,1R'den küçük farklar istatistiksel gürültüdür.

## 2. Sonuçlar (beklenen R / işlem)
| Sinyal | M0 sabit pip | M1 1×ATR | M2 OB uzak kenar + 0,25 ATR (piyasa) | M3 OB yakın kenar limit | M4 OB orta nokta (MT) limit | M6 bölge-çapalı |
|---|---|---|---|---|---|---|
| v1 ≥ 75 | −0,146 (n350) | −0,081 (n456) | −0,171 | −0,140 | −0,282 | −0,179 |
| v2 ≥ 75 | −0,096 | −0,123 | −0,152 | −0,169 | −0,243 | −0,253 |
| v2 + geçerli OB + killzone + HTF | — | −0,093 (n96) | −0,097 (n81) | −0,019 (n70) | — | −0,092 (n63) |

Karşılaştırma tabanları (M1):
- Rastgele yön, her bar: −0,018
- Rastgele yön, v1 sinyal anlarında: −0,057
- Yalnızca trend yönü (SMA50), her bar: −0,060
- v1 ≥ 85: −0,054

**Bulgular**
1. **Hiçbir SL/TP/giriş varyantı pozitif beklenti üretmedi.** v1 sinyali rastgele yönden ayırt edilemiyor (−0,08 vs −0,06). Kazanma oranları %28–35; 2R için başa baş noktası maliyetsiz %33,3.
2. **Sorun SL/TP geometrisinden çok sinyal seçimindedir.** SL/TP yöntemi beklentiyi ±0,1R içinde oynatıyor; bu fark gürültü düzeyinde.
3. **Orta noktadan (MT) limit giriş en kötüsü (−0,24 ile −0,28).** Dolum ters seçilim yaratıyor: yalnızca derine inip bozulan bölgelerde doluyor. Bu sonuç literatürle aynı.
4. **Killzone filtresi her yöntemde işlem sayısını yaklaşık yarıya, düşüşü (drawdown) yaklaşık %30–45 azalttı.** İşlem başına beklentiyi anlamlı biçimde değiştirmedi.
5. **XAU, yöntemlerin çoğunda pozitifti (+0,1 ile +0,4); USDJPY her yöntemde en kötüydü (−0,2 ile −0,6).** Bu dönemde altın trendde, USDJPY yataydaydı; sembole veya rejime bağlılık var.

### Literatür ve dış testler (bizim sonuçlarla uyumlu)
- eXpeed Research Lab, *ICT Order Blocks: An Empirical Test*: 4H OB'de yakın kenardan limit ve OB ucunda stop ile rastgeleye karşı +2,4 puanlık (pp) üstünlük (z=3,6) var, ama maliyet sonrası net −0,03R / −0,06R. Stop tamponu büyüdükçe üstünlük azalıyor. "MT ötesinde kapanış OB'yi geçersiz kılar" kuralı desteklenmiyor. Sweep + M5 onayıyla giriş daha kötü. https://www.expeed.co.jp/ict-order-blocks-an-empirical-test/
- goforexhub, *Entry, stop and target*: yakın kenar > orta nokta > uzak kenar. Stop = uzak kenar + 0,25 ATR; risk 0,5 ATR'nin altında veya 3 ATR'nin üstündeyse işleme girilmez. Tüm kombinasyonlar negatif. https://www.goforexhub.com/en/guides/order-block-a-to-z-book/entry-stop-and-target
- backtestingmax, *Order Block Strategy Backtest*: 30 testin 3'ü maliyet sonrası kârlı, hepsi 4H. En iyi varyant "önce likidite süpürmüş bloklar" (dönem dışı veride 12/30). https://www.backtestingmax.com/backtests/order-block
- LiquidityScan: SL bölgenin içine değil, geçersizlik seviyesinin ötesine + volatilite tamponu (0,1–0,25 ATR). TP karşı likiditede. https://liquidityscan.io/blog/order-block-stop-loss-and-take-profit-institutional-placement-rules
- Proje araştırması (`araştırma/Claude Araştırma/ICT_LuxAlgo_Metodoloji_Analizi.md`): SL = OB uzak kenarı + 0,25 ATR; klasik hata, OB kenarına SL koymak.

## 3. Önerilen yöntem: Bölge-Çapalı Giriş ve Yapısal Geçersizlik
Amaç: Canlı fiyattan giriş yapıldığında SL/TP'nin algoritmanın sınırları dışına kaymasını **yapısal olarak imkânsız** kılmak.
1. **Bölge:** Sinyal kapanmış H1 mumlarından tespit edilen OB'ye bağlanır (yakın kenar, uzak kenar, MT kaydedilir).
2. **Giriş kapısı (canlı mid):**
   - Fiyat bölgenin içinde veya yakın kenara ≤ 0,25 ATR mesafedeyse → giriş.
   - Fiyat henüz bölgeye gelmediyse → sinyal bekler (TTL boyunca).
   - Fiyat uzak kenarı geçtiyse → iptal (`ZONE_BROKEN`).
   - Fiyat bölgeden lehe 0,25 ATR'den fazla kaçtıysa → kovalanmaz (`MISSED`).
3. **SL:** uzak kenar ± 0,25 × ATR14(H1). Girişe değil yapıya bağlıdır; canlı giriş SL'i oynatamaz.
4. **Risk bandı:** R < 0,5 ATR ise stop gürültünün içinde kalır; R > 2 ATR ise bölge çok geniştir (ör. XAU 3516–3540). İki durumda da işlem reddedilir; mesafe esnetilmez.
5. **TP:** giriş ± 2R (mevcut TP1 tam kapanış). Karşı H1 likiditesi 1R'den yakınsa hedef engellidir ve işleme girilmez.
6. **Bölge hafızası:** Her OB yalnızca bir kez işlenir. SL sonrası aynı bölgeye tekrar girilmez. Bir mum gövdesi uzak kenarın ötesinde kapanırsa OB geçersiz sayılır (breaker).

Dürüst değerlendirme: Bu yöntem bir **doğruluk ve risk düzeltmesidir**. 25.11'deki anında stop döngüsünü, aynı bloğa 10 kez girilmesini ve sınır dışı SL/TP'yi önler. Testte kendi başına pozitif beklenti **üretmedi** (−0,09 ile −0,25). Kenar (edge) arayışı seçim katmanında, ölçerek yapılmalıdır.

## 4. Strateji planı ile karar algoritması arasındaki boşluklar
| # | Planda / belgede | Kodda (karar akışı) | Kanıt | Fayda / zarar | Öneri |
|---|---|---|---|---|---|
| 1 | 12–72 saat swing, haftada 1–3 A+ kurulum | v1 H1 mumların %25–28'inde ≥75; 25.11'de 40 işlem, dakikalar süren tutma | Backtest; Canddle'ın 300 varyant testinde ayakta kalanların ortak özelliği günde en fazla 2 işlem | Aşırı işlem maliyeti ve tekrar eden stoplar ↓ / işlem sayısı ↓ | **Yüksek**: günlük işlem tavanı + bölge başına tek işlem |
| 2 | OB mitigasyonu/geçersizliği (gövde kapanışı) | `mitigated`/`invalidated` hiç güncellenmiyor | 25.11 XAU OB'si 10 işlemde kullanıldı | Doğruluk ↑ / yok | **Yüksek** (bölge hafızasıyla birlikte) |
| 3 | Likidite süpürmesi / IDM / tuzak OB | `has_swept_liquidity=True` ve `is_extreme=True` sabit kodlu, filtre fiilen yok | backtestingmax: en iyi varyant sweep, ama tüm testleri geçemedi | Potansiyel seçim kalitesi ↑ / karmaşıklık ve aşırı uydurma ↑ | Orta: gerçek tespit + ölçüm |
| 4 | Killzone (Londra/NY) | Yok (`check_ict_killzone` var, kullanılmıyor) | Tüm yöntemlerde drawdown −%30–45; literatürde ayakta kalan varyantların hepsinde var | Risk ↓, işlem sayısı ↓ / gece fırsatları kaçar | **Yüksek** (basit, düşük aşırı uydurma riski) |
| 5 | HTF bias (H4/D1 yapı) | Yalnızca H1 SMA50 | SMA200 vekili tek başına tutarsız; killzone ile birlikte en iyi kombinasyon | Ters trend işlemleri ↓ / gecikme | Orta: gerçek H4 yapısı + test |
| 6 | Premium/Discount, OTE | Yok | n=20–26, sonuçsuz | Belirsiz | Düşük (sonra) |
| 7 | OB+FVG örtüşmesi | FVG puanı bölgeden bağımsız (herhangi bir FVG) | Örtüşme şartı daha kötü (n küçük) | Belirsiz | Şart koşma; v2'de ölç |
| 8 | HMM rejimi (SHOCK) | Sadece kokpit sembolü için hesaplanıyor; karara girmiyor | Doğrulanmamış | Kaos anı koruması ↑ / model riski | Düşük (haber kalkanı kısmen karşılıyor) |
| 9 | CatBoost / ML skor | Yok; `ml_prob = score/100` (yanıltıcı) | — | — | Etiketi düzelt; ML için en az 300 etiketli işlem gerekir |
| 10 | SMT (DXY) | Sadece kokpitte, karara girmiyor | — | Potansiyel ↑ / karmaşıklık | Düşük (sonra) |
| 11 | Kısmi TP %50 + BE + runner + trailing, 72 saat zaman stopu | TP1 tam kapanış (25.11 kararı); zaman stopu yok | — | Belge ile kod uyumsuz | Pipeline ve Bilgi Bankası düzeltilmeli; zaman stopu opsiyonel |
| 12 | Riske göre lot, korelasyon tavanı, spread/kayma kalkanı | Yok | — | — | Kullanıcı kararıyla ertelendi/iptal |
| 13 | Çarşamba XAU long kesimi, Cuma kapanışı, rollover 20:45–22:15 | Rollover 20:50–21:15; diğerleri yok | Paper hesapta swap yok | Canlıda gerekli / paper'da etkisiz | Canlıya geçmeden önce |
| 14 | 11 adımlı pipeline (CISD, AI doğrulama, lot, kısmi TP) | Gerçek akış: tara → skor ≥75 → sabit SL → TP1 | — | UI yanıltıcı | Pipeline koddan üretilsin, haber kaynağı adımı eklensin |
| 15 | NAS100 haber eşlemesi / WS aboneliği | NAS100 → USD eşlemesi yok, WS'de yok | — | Endeks haber kalkanı çalışmaz | Faz 1.4 içinde düzelt |

## 5. Haber kaynağı doğrulaması (25.11.2026 23:34 UTC)
- **Birincil:** FairEconomy (ForexFactory) `nfs.faireconomy.media/ff_calendar_thisweek.json`
  - HTTP 200; Cloudflare önbelleği 60 sn; `last-modified` 22:42 UTC (gün içinde güncelleniyor); 76 olay.
  - Etki seviyeleri High/Medium/Low/Holiday; zaman damgaları ET ofsetli ISO; para birimleri USD/EUR/GBP/JPY/AUD/CAD/NZD/CHF/CNY.
- **Çapraz doğrulama:** Myfxbook RSS'te `United States Core PCE` 25.11 13:30 GMT; FF'de 08:30 −05:00 = 13:30 UTC. **Saatler eşleşiyor.**
- **Sınırlar:**
  - Yalnızca bu hafta (`nextweek` 404 döndürüyor).
  - `actual` alanı yok.
  - Resmî olmayan uç nokta; sık istekte engellenme riski var (biz saatte en fazla 1 istek yapacağız).
  - XAU ve endeksler için para birimi eşlemesi bizim sorumluluğumuzda.
- **Elenen kaynaklar:** TradingEconomics misafir hesabı kapatılmış; ForexFactory HTML Cloudflare 403 veriyor.
- **İkincil:** Myfxbook RSS (`myfxbook.com/rss/forex-economic-calendar-events`). Son ve yakın 100 olay, GMT, `actual` değeri var. Sağ kolondaki akışta gerçekleşen değerleri göstermek ve saat doğrulaması için kullanılabilir.
