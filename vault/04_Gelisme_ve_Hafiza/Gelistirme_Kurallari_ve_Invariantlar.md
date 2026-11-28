---
title: Geliştirme Kuralları ve Asla Çiğnenmeyecek Invariantlar
created: 2026-11-24
type: memory
tags: [kurallar, invariantlar, guvenlik, mimari_prensipler]
---

# Geliştirme Kuralları ve Asla Çiğnenmeyecek Invariantlar

- katman:: hafiza
- durum:: baglayici_kural

Bu projenin kodlanması, test edilmesi ve canlıya alınması sürecinde aşağıdaki kurallar tavizsiz uygulanacaktır:

## 1. Veri ve Simülasyon Invariantları
- **INVARIANT 1 (Sıfır Lookahead):** Hiçbir SMC fonksiyonu o anda açık olan barın (`bar[0]`) tamamlanmamış verisine bakarak POI üretemez. Yalnızca `close[1]` ve daha eski kapalı barlar geçerlidir.
- **INVARIANT 2 (Dinamik Spread Simülasyonu):** Backtestlerde asla sabit 0.1 pip spread kullanılmaz. Gece saatlerinde XAUUSD spreadi $3.00, Londra açılışında $0.50, normal saatlerde $0.25 olarak değişken modellenir.

## 2. İnfaz ve Risk Invariantları
- **INVARIANT 3 (Hard Stop-Loss Zorunluluğu):** Broker tarafına iletilen her emirde mutlaka fiziksel Stop-Loss parametresi bulunacaktır; sanal/hafızada stop kesinlikle yasaktır.
- **INVARIANT 4 (Tek İşlem Riski Tavanı):** Tek bir işlemde riske edilen sermaye miktarı %1.0'ı asla geçemez.
- **INVARIANT 5 (1:2.0R Breakeven Zorunluluğu):** Fiyat 1:2.0R seviyesine ulaştığında pozisyonun %50'si realize edilir ve Stop-Loss derhal Giriş Fiyatı + 1 pip seviyesine çekilir.

## 3. Piyasa Kalkanı Invariantları
- **INVARIANT 6 (Haber Karartması):** Yüksek etkili (Red folder) ABD verilerinden önceki 30 dakika ve sonraki 15 dakika içinde yeni emir açılamaz.
- **INVARIANT 7 (Zaman kuralları — tek kaynak `src/common/market_calendar.py`)** (27.11.2026, kaynak koddan doğrulandı):
  - Rollover 20:50–21:15 UTC (`rollover_mode=utc_fixed`) her zaman engellenir.
  - Piyasa takvimi kalkanı açıkken: tam tatil (`HOLIDAY`) ve kapalı seans (`MARKET_CLOSED`: hafta sonu, CME arası) yeni işlem açmaz.
  - Yalnızca yeni işlem engellenir; açık pozisyon yönetimi ve radar sürer.
  - Çarşamba XAU long yasağı **uygulanmıyor** (hiç bağlanmamıştı, 27.11'de kaldırıldı; swap modeli backlog'da).
  - Yeni bir zaman kuralı eklenecekse bu modüle eklenir; paralel tanım (RiskManager, config.yaml, ShieldsConfig) açılmaz.

## 4. Karar Mimarisi Invariantı
- **INVARIANT 8 (Tek karar zinciri — kullanıcı kararı 28.11.2026):** Emir kararı tek bir zincirden çıkar. Otopilot, canlı elle uygulama ve backtest/simülasyon aynı fonksiyonu aynı kapılarla çağırır. İkinci bir karar yolu, karar "modu" ya da motor seçici (`legacy | smc` gibi) açılmaz. Karar mimarisi SMC'dir: Order Block + FVG + yapı (BOS/CHoCH). Simülasyonda yalnızca veri ve saat portu değişir. Deney varyantları aynı zincirin parametreleridir; karar verilince kaybeden parametre silinir.

## İlgili Notlar
- [[01_Mimari/Sistem_Mimarisi]] — Genel sistem şeması.
- [[02_Cekirdek_Moduller/Risk_ve_Yurutme_Motoru]] — Risk parametreleri.
- [[04_Gelisme_ve_Hafiza/Quant_ve_Topluluk_Tuzaklari]] — Hatalardan çıkarılan dersler.
