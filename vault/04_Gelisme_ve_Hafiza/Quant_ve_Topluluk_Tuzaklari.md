---
title: Quant ve Topluluk Tecrübeleri & Ölümcül Bot Hataları
created: 2026-11-24
type: memory
tags: [quant, tuzaklar, algotrading, reddit, lookahead, overfitting]
---

# Quant ve Topluluk Tecrübeleri & Ölümcül Bot Hataları

- katman:: topluluk_hafizasi
- durum:: tamamlandi
- kaynak:: Reddit_r_algotrading_MQL5_QuantConnect

## 1. Çıplak SMC Neden %48-52 Vurur?
*r/algotrading* üzerindeki 100'den fazla bağımsız backtest çalışması, çıplak (filtresiz) OB ve FVG seviyelerinin rastgele seviyelerle aynı vurma oranına (%48-52) sahip olduğunu kanıtlamıştır.
Spread, komisyon ve kayma düşüldüğünde hesap erir.

## 2. En Sık Yapılan 5 Ölümcül Hata
1. **Lookahead Bias (Geleceği Görme Hatası):**
   - BOS kırılımı 5-15 bar sonra gelir. Geçmiş barda henüz kırılım yokken o mumu "OB" olarak etiketleyip emir koyan botlar canlıda iflas eder.
   - 4H mum kapanmadan içindeki High/Low seviyesini 15m analizine sızdıran botlar sanal kâr üretir.
2. **Overfitting (Aşırı Parametre Uydurmacası):**
   - Minimum FVG boyutu, fitil oranı, çubuk sayısı gibi 8-10 parametreyi geçmiş 1 yıla uyduran sistemler canlıda ilk haftadan çöker.
3. **Lagging OB (Bayatlamış Seviye):**
   - Fiyat haftalar sonra eski bir seviyeye döndüğünde faiz/makro rejim değişmiştir; o seviye destek değil hedef olur.
4. **Haber Volatilitesi:**
   - CPI/NFP'deki 150 piplik dev mumlar "Harika FVG" sanılıp limit emir atılır; haberin ikinci dalgası bu seviyeyi süpürür.
5. **Spread ve Swap Körlüğü:**
   - Gece 21:00-23:00 GMT rollover saatinde spreadin 10 katına çıktığı ve Çarşamba günleri 3 günlük swap kesildiği hesaba katılmadan kârlı bot yapılamaz.

## 3. Botu Hayatta Tutan 3 Altın Kural
1. Sadece kapalı barlarla (`close[1]`) hesaplama yap.
2. Yüksek etkili kırmızı haberlerde yeni emirlere karartma (blackout) uygula.
3. XAUUSD işlemlerinde 21:00 mola saatinde ve Çarşamba 17:00'den sonra yeni Long pozisyon açma.

## İlgili Notlar
- [[01_Mimari/Veri_ve_Depolama_Plani]] — Sıfır lookahead mimarisi.
- [[03_AI_ve_Filtreler/Haber_Kalkani_ve_Swap_Yonetimi]] — Swap ve seans kalkanı.
- [[04_Gelisme_ve_Hafiza/Gelistirme_Kurallari_ve_Invariantlar]] — Proje invariantları.
