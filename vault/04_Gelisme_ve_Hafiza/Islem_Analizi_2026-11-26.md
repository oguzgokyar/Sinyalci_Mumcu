---
title: İşlem Analizi — 26.11.2026 (A1–A8 sonrası ilk gün)
created: 2026-11-26
updated: 2026-11-26
type: memory
tags: [analiz, gunluk, sl_atr, killzone, tatil, risk]
---

# İşlem Analizi — 26.11.2026 (10:23 UTC itibarıyla)

- durum:: bulgular_dogrulandi_karar_bekliyor
- gunluk_net:: −655,48 realize, −46,99 yüzen; gün içi en düşük −838,92
- islem:: 7 açıldı (#96–#102); kapanan 3, hepsi SL; 4 açık
- ilgili:: [[Acil_Duzeltmeler_2026-11-26]], [[Arastirma_SLTP_ve_Strateji_Bosluklari_2026-11-25]]

## Çalışan düzeltmeler
- **Giriş fiyatı:** 7 girişin tamamı, giriş anındaki 5m mumun aralığında (A2). Bayat fiyatla anında stop döngüsü yok.
- **Bölge hafızası ve bekleme süresi:** `traded_zones` altında 6 farklı bölge kayıtlı; aynı bölgeye ikinci giriş yok (A7). XAU'da SL sonrası 15 dk bekleme uygulandı (A3).
- **Sinyal hacmi:** 25.11'de 1.313 sinyal vardı, bugün 42. Haber kaynağı taze, devre kesici tetiklenmedi.
- **#96'nın açılışı:** 00:00:08 UTC'de, eski kodla açıldı (dağıtım 00:17'de yapıldı). UTC gün başında kilit açılınca girdi.

## Sorunlar
1. **XAU/NAS stopları gürültünün içinde.** SL/ATR oranları: #97 0,16, #98 0,20, #99 0,18, #102 0,26. #97 2,4 dk'da, #99 3 dk'da stop oldu (−605 $). #97 girişten sonra +2,8R'ye çıktı, ama önce −5R gördü.
2. **Giriş bölgenin dışında, SL bölgenin önünde.** #99 ve #102 SELL girişi 3562; OB alt sınırları 3577,8 ve 3568,8 ve SL (3568,3) bölgeye girmeden duruyor. #97 BUY 3590, OB üst sınırı 3584,3 = SL. "OB test edildi" kontrolü H1 mumunun high/low değerine bakıyor; fiyat bölgeden çoktan çıkmış olabiliyor. Bu, Faz 2'deki bölge-çapalı giriş kapsamında.
3. **Asya seansında işlem.** Kapanan 3 işlemin (#97 02:21, #98 05:32, #99 06:16 UTC) üçü de killzone dışında ve üçü de zarar.
4. **ABD tatili (Thanksgiving).** NAS100 ABD tatilinde işlendi. Takvimdeki `Holiday` etkili olaylar kalkanda kullanılmıyor.
5. **RSI tavanı hâlâ etkisiz (v1).** #98 NAS100 BUY, RSI 71,18 "aşırı alım" etiketine rağmen 75 puanla açıldı.
6. **İşlem başı risk tutarsız (sabit lot).** NAS 50 $, FX yaklaşık 200 $, XAU 300 $.
7. **Açık riskin devre kesiciyle ilişkisi.** Kalan pay yaklaşık 798 $; 4 açık işlemin toplam stop riski yaklaşık 920 $. Hepsi stop olursa gün yaklaşık −1.620 $ ile kapanır, yani −1.500 $ limitinin ötesine geçer. Devre kesici yalnızca yeni işlem açarken kontrol ediyor; açık riski hesaba katmıyor.
8. **USD yoğunlaşması.** EUR BUY, GBP BUY ve USDJPY SELL üç ayrı USD-kısa pozisyon. Korelasyon kalkanı kullanıcı kararıyla iptal edilmişti; bilgi amaçlı.
9. **FX hedefleri tatil günü için gerçekçi değil.** EUR/GBP ATR'si yaklaşık 9 pip, TP 40 pip (4,6 ATR).
10. **Engellenen adaylar kaydedilmiyor.** `blocked` gerekçeleri yalnızca döngü yanıtında var; FEED_DRIFT / ZONE_USED / NEWS sayıları sonradan denetlenemiyor.
11. **#96 USDJPY SELL açıkken kurulum BUY'a döndü** (05:41–09:52 arası 8 BUY sinyali). Kurulum bozulunca çıkış kuralı yok.
