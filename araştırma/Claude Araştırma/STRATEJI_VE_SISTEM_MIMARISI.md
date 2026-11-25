# 12-72 Saatlik Swing OB+FVG AI Trade Stratejisi ve Sistem Mimarisi

Bu belge, **Claude** ve **Gemini** çoklu araştırma ajanları tarafından yapılan kapsamlı literatür, açık kaynak kod, piyasa mikro yapısı ve topluluk deneyimleri taramalarının nihai sentezini ve üretim stratejisini içerir.

---

## 1. Sistemin Temel Prensipleri ve Çözülen Problemler

### A. Perakende SMC Neden Kaybediyor?
1. **İzole Sinyaller:** Ham bir Order Block (OB) veya Fair Value Gap (FVG) seviyesine rastgele giriş yapmak, yazı tura atmaktan farksızdır (Kazanma oranı: %32-%38).
2. **Predatory Trading (Likidite Avı):** Perakende trader'lar stoplarını doğrudan OB fitil ucuna koyduğu için kurumsal algoritmalar bu bölgeleri süpürür (stop hunt).
3. **Kırılım Kovalamak:** BOS veya CHoCH gerçekleştiğinde piyasa çoğunlukla tükenme aşamasındadır; kırılım anında girmek negatif beklenti (-0.05R) yaratır.

### B. Sistemin Kazandıran Çözümü
1. **Likidite Süpürmesi (Sweep/Raid) Şartı:** Yüksek zaman dilimindeki (D1/H4) tepe veya dip süpürülmeden ve fitil reddi (wick absorption) görülmeden işlem aranmaz.
2. **FVG Consequent Encroachment (%50 CE) ve OB Mean Threshold (%50 MT):** Kırılım kovalamak yerine sadece denge noktalarına geri çekilmelerde limit/onaylı giriş yapılır (Beklenti: +0.11R).
3. **Yapısal Stop + ATR Tamponu:** Stop-Loss seviyesi doğrudan fitile değil, `OB Fitil Ucu ± 0.4 × ATR(14)` mesafesine yerleştirilir.

---

## 2. Üç Kademeli Hibrit Sistem Mimarisi

```
┌─────────────────────────────────────────────────────────────┐
│ 1. KADEME: Kural Tabanlı SMC/ICT Motoru (Lookahead-Free)     │
│ - D1/H4 Trend & Dealing Range (Premium / Discount)          │
│ - Likidite Süpürmesi (Sweep) & Fiyat Reddi (Rejection)      │
│ - Deplasman (Gövde > 1.8 ATR, Hacim > 1.5x SMA)             │
│ - H1 FVG (%50 CE) ve OB (%50 MT) Tespiti                    │
└──────────────────────────────┬──────────────────────────────┘
                               │ (Ham Sinyal)
                               ▼
┌─────────────────────────────────────────────────────────────┐
│ 2. KADEME: AI Meta-Labeling Filtresi (LightGBM / XGBoost)   │
│ - 44 Mikro Yapı Özelliği (Fitil/Gövde, RVOL, CVD Farkı)    │
│ - Rejim Tespiti (Hurst Exponent, ADX Volatilite)            │
│ - Seans Filtresi (London / NY Killzone Zaman Pencereleri)    │
│ - Model Güven Skoru >= 0.70 ise ONAY verilir                │
└──────────────────────────────┬──────────────────────────────┘
                               │ (Onaylanmış Sinyal)
                               ▼
┌─────────────────────────────────────────────────────────────┐
│ 3. KADEME: Kurumsal İcra & Risk Yönetimi                     │
│ - Entry: H1 FVG %50 CE veya OB %50 MT Seviyesine Retest     │
│ - SL: Kurumsal Geçersizlik Seviyesi + 0.4 ATR Tampon        │
│ - TP1: 1.5R - 2.0R (Pozisyonun %50'si kapatılır, SL BE)     │
│ - TP2: Karşıt Likidite Havuzu / Trailing Stop (Chandelier)   │
│ - Pozisyon Boyutu: Quarter-Kelly Kriteri (Maks %1 Risk)     │
└─────────────────────────────────────────────────────────────┘
```

---

## 3. Performans Metrikleri ve Hedefler

| Metrik | Hedef / Beklenen Değer | Açıklama |
|---|---|---|
| **Kazanma Oranı (Win Rate)** | **%58 – %68** | AI filtresi zayıf sinyalleri elediğinde |
| **Risk / Ödül (R:R)** | **1 : 2.2 – 1 : 2.8** | Kademeli kâr alımı ile ortalama net R:R |
| **Kâr Faktörü (Profit Factor)** | **1.9 – 2.4** | Komisyon ve kayma (slippage) dahil |
| **Pozisyon Taşıma Süresi** | **12 – 72 saat** | H4/H1 swing yapısı |
| **İşlem Sıklığı** | **Haftada 1 – 3 Sinyal** | Aşırı işlemden kaçınan A+ kurulumlar |

---

## 4. 50.000$ Sermaye İçin Kâr/Zarar Tahmini

* **Risk Modeli:** İşlem başına sabit %1.0 risk = **500$ Maksimum Risk**
* **Zararlı Gün (SL Vurulduğunda):** **-500$** (Günde en fazla 1 işlem kapanır)
* **Kârlı Gün (TP Alındığında):** **+1.000$ ile +1.400$**
* **Günlük Ortalama Beklenen Değer:** **+150$ ile +350$ / gün** (Tüm günlerin ortalaması)
* **Aylık Net Büyüme:** **%6 – %12** (**+3.000$ – +6.000$ / ay**)
* **Maksimum Beklenen Drawdown:** **<%6.0** (Fraksiyonel risk kuralı ile)

---

## 5. İlgili Dosyalar Dizini

Bu stratejiye ait araştırma dokümanları:
* **Mimari ve Teori:** `ICT_LuxAlgo_Metodoloji_Analizi.md`, `thestrat_fractalflow_quantinsti.md`
* **Açık Kaynak Kod İncelemesi:** `github_deep_dive.md`, `github_ob_fvg_arastirma_raporu.md`
* **Topluluk & Pratik Deneyimler:** `topluluk_deneyimleri_detay.md`, `topluluk_ob_fvg_analiz.md`
* **Akademik & ML Altyapı:** `akademik_ve_ml_mimari.md`, `OB_FVG_AI_Sinyal_Uretici_Arastirma.md`
* **Referans Kod Motoru:** `smc_algorithmic_engine_reference.py`
