---
title: Başarı Artırma Metodolojisi, SMT Korelasyonu ve Kısıtlılıklar
created: 2026-11-24
type: module
tags: [basari_artirma, smt, korelasyon, orderflow, cvd, kisitliliklar]
---

# Başarı Artırma Metodolojisi, SMT Korelasyonu ve Kısıtlılıklar

- katman:: ai_ve_filtreler
- durum:: baglayici_strateji
- temel_hedef:: win_rate_maksimizasyonu_ve_overfitting_engeli

## 1. Başarı Oranını %70+ Seviyesine Çıkaran 4 Temel Silah

### A. SMT Divergence (Smart Money Tool / Çapraz Varlık Uyumsuzluğu)
Kurumsal algoritmalar likidite toplarken korele varlıklar arasında uyumsuzluk yaratır.
- **EURUSD vs. DXY (Dolar Endeksi):**
  - Eğer DXY yeni bir High (Tepe) yapıyorsa, ancak EURUSD yeni bir Low (Dip) **YAPAMIYORSA** (High Low bırakıyorsa), EURUSD üzerindeki satıcı gücü tükenmiştir.
  - Bu anda EURUSD H1 Bullish OB/FVG seviyesinde ise işlem kazanma oranı **%80'in üzerine çıkar**.
- **XAUUSD (Altın) vs. US10Y (10 Yıllık Tahvil) / XAGUSD (Gümüş):**
  - Gümüş likiditeyi kırarken Altın kırmıyorsa sahte kırılım (Sweep) teyit edilir.

### B. Gerçek Vadeli İşlem Hacmi (CME Futures Order Flow / Footprint)
- CFD brokerlarındaki sentetik tick hacmi yerine CME Gold Futures (GC) ve Euro FX (6E) üzerinden CVD ve Footprint verisi izlenir.
- Fiyat H1 POI'ye dokunduğunda piyasa emirleri satışı zorlarken fiyatın durması (**Passive Absorption**) aranır.

### C. Katı Seans / Zaman Pencereleri (Time & Price Confluence)
Yalnızca kurumsal likiditenin aktığı zaman dilimlerinde işlem aranır:
- **Londra Açılış Killzone:** 07:00 – 09:30 UTC
- **New York Açılış Killzone:** 12:30 – 15:00 UTC
- **LBMA Altın Fixing Saatleri:** 10:30 ve 15:00 Londra Saati

### D. "Less is More" Prensibi (Seçicilik Eşiği)
- Confluence skorlama motorunda eşik $\ge 10/12$ seviyesine çekilir.
- Amaç her gün işlem açmak değil, haftada 1-3 adet "A+ Kurumsal Düzeneği" yakalamaktır.

---

## 2. Pazar Kısıtlılıkları ve Gerçek Dünya Duvarları

1. **İşlem Sıklığı Darboğazı (Frequency Bottleneck):**
   - Filtreler sıkılaştıkça işlem sayısı ayda parite başına 2–4'e düşer. Sistem sermaye ataletiyle (idle capital) karşılaşabilir.
2. **Overfitting (Aşırı Parametre Uyarlama) Tuzağı:**
   - 4'ten fazla gösterge ve katı parametre geçmiş veriye uydurulduğunda, piyasanın ilk rejim değişikliğinde bot iflas eder. Kural: **Maksimum 3–4 bağımsız filtre.**
3. **Hafta Sonu Fiyat Boşlukları (Weekend Gaps):**
   - 12-72 saatlik swing işlemlerde Cuma gecesi açık kalan pozisyonlar Pazar gecesi boşlukla (Gap) açılabilir.
   - **Kural:** Cuma 20:00 UTC itibarıyla kârda olan pozisyonlar kapatılır veya risk %0.25'e düşürülür.
4. **Negatif Swap Maliyeti:**
   - XAUUSD Long pozisyonlarında Çarşamba 3 günlük swap kesintisi kârı eritebilir. (Öneri; kodda uygulanmıyor. Swap modeli backlog'da, bkz. [[03_AI_ve_Filtreler/Haber_Kalkani_ve_Swap_Yonetimi]] §3.)

---

## 3. Altın Denge Formülü
> **"Hedef %80 win-rate değil; %60–%65 win-rate ile ortalama 1:2.5 – 1:3.0 Risk/Reward (R:R) oranını korumaktır."**
> Bu denge, aşırı uyarlamaya düşmeden uzun vadeli sürdürülebilir kurumsal matematik sağlar.

## İlgili Notlar
- [[02_Cekirdek_Moduller/Tuzak_ve_Inducement_Filtresi]] — İnducement ve likidite süpürmeleri.
- [[03_AI_ve_Filtreler/Haber_Kalkani_ve_Swap_Yonetimi]] — Swap ve haber filtreleri.
- [[04_Gelisme_ve_Hafiza/Quant_ve_Topluluk_Tuzaklari]] — r/algotrading verileri.
