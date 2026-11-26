---
title: Derin İşlem Analizi — 25.11.2026
created: 2026-11-25
updated: 2026-11-25
type: memory
tags: [analiz, strateji, veri_kalitesi, haber_kalkani, skor, risk]
---

# Derin İşlem Analizi — 25.11.2026

- durum:: cozuldu (bkz. [[Acil_Duzeltmeler_2026-11-26]])
- gunluk_net:: -1781.17 USD realize (39 kapanış), açık #82 USDJPY
- kok_neden_1:: biquote_ohlc_gecikmesi (14:00 UTC sonrası)
- kok_neden_2:: autopilot_news_guard_bos
- kok_neden_3:: sabit_pip_SL (ATR'den bağımsız)
- ilgili:: [[Tam_Sistem_Denetimi_2026-11-24]], [[02_Cekirdek_Moduller/SMC_Algoritmik_Motor]], [[03_AI_ve_Filtreler/Haber_Kalkani_ve_Swap_Yonetimi]]

## Bulgular (kodla ve 5m Biquote verisiyle doğrulandı)
1. **OHLC beslemesi saatlerce geride kaldı.** Sinyalin giriş fiyatı (`closes[-1]`, `screener_engine.py:96`) ile aynı andaki 5m mum karşılaştırıldı: 07–13 UTC sapma 0 pip; 14 UTC 3–8, 16 UTC 15–20 (USDJPY 42'ye kadar), 17 UTC 31–39 pip; XAU 19 UTC'de 62 puan. Biquote geçmişinde 17:00–18:00 H1 mumları eksik. Çıkışlar canlı WS tick ile yapıldığı için (bayat giriş + canlı çıkış) GBPUSD'de 13 ardışık anlık SL oluştu (−2.864 $). #82'nin giriş fiyatı da bayat; gösterilen kâr yapay.
2. **Autopilot haber kalkanı hiç çalışmıyor.** `AutopilotEngine.news_guard = NewsGuard()` (`autopilot_engine.py:203`) hiçbir zaman olay yüklemiyor; olayları yalnızca `live_feed` örneği yüklüyor. USD Core PCE + GDP (13:30 UTC, HIGH) etrafındaki 12:45–13:45 kara penceresinde 11 işlem açıldı (#70–#80). Bu işlemler net +1.204 $ ile şanslı kapandı, ama #79 49 saniyede 4 puan kaymayla −504 $ verdi.
3. **SL/TP enstrüman oynaklığına göre ayarlanmamış.** SL/ATR(H1) oranları: XAU 6/≈30 (0,2 ATR, 5m ortalama mum boyunun bile altında), GBP 20/19 pip (≈1 ATR), EUR 20/13 pip (1,5 ATR), JPY 35/23 pip (1,5 ATR). Sonuçlar: XAU'da TP kolay ama SL gürültüyle tetikleniyor; JPY'de TP (70 pip) günlük aralığı (50 pip) aşıyor ve 6 işlemde hiç TP yok. 5m simülasyonda XAU SL'i 12 puan olsaydı 7 SL'in 4'ü TP'ye dönüyordu.
4. **Skor modelinde filtreler etkisiz.** EMA10 ile mesafe ≤%0,8 koşulu FX'te yaklaşık 100 pip olduğundan her zaman sağlanıyor ve bedava +15 veriyor. RSI aşırı alım/satım tavanı `min(score,45)` SMC puanlarından önce uygulandığı için no-op (#58 RSI 19 ve #60 RSI 28,7 ile 85/75 puan aldı). Fiilî giriş formülü: trend 20 + EMA 15 + OB 25 + FVG 15 = 75. LTF onayı (CISD) autopilot'a bağlı değil.
5. **SL yapısal seviyeye göre konmuyor.** XAU ayı OB'si 3516–3540 (24 puan genişlik) olduğu halde SL girişin 6 puan üstünde, yani OB'nin içinde (#61, #62).
6. **Korelasyon kontrolü yok.** Aynı anda EURUSD BUY (USD kısa) ile GBPUSD SELL ve USDJPY BUY (USD uzun) pozisyonları açıktı. 16 UTC'deki USD satışı bunlardan ikisini stop etti.

7. **PANIC_CLOSE'ların hepsi test çalıştırmasından geldi.** 08:49:19, 13:01:19, 13:01:55, 13:02:14 ve 22:45:52 kapanışlarının her biri, Hermes `state.db` kayıtlarında bir pytest çıktısından 2–6 sn önceye denk geliyor. `tests/test_api.py::test_control_pause_and_panic_close` canlı `data/sinyalci.db` üzerinde çalışıyor. 22:45:52'deki kapanış analiz oturumundaki test çalıştırmasıydı: #82 USDJPY 0 PnL ile kapandı. Düzeltme planı: Faz 0 (test DB izolasyonu).
8. **Displacement puanı yön ayırt etmiyor.** `has_disp`, trendin tersine kopuşta da +10 veriyor.

## Başarı nedenleri
- XAU SELL: güçlü trend günü (3550 → 3426). Ayı yönü D1/H1 ile uyumluydu; 12 puanlık TP ≈0,4 ATR olduğu için 4–25 dk içinde doldu (5 TP × 600 $).
- EURUSD #78: 16 UTC USD satışıyla TP (+400 $). Kenar (edge) değil, makro hareket.
