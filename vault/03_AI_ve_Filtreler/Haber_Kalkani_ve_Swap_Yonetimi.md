---
title: Haber Kalkanı, Swap Yönetimi ve Emir Akışı (CVD)
created: 2026-11-24
type: module
tags: [kalkan, haber_filtresi, swap, rollover, cvd, orderflow]
---

# Haber Kalkanı, Swap Yönetimi ve Emir Akışı (CVD)

- katman:: piyasa_kalkani
- durum:: taslak_onaylandi
- kritik_parite:: XAUUSD_ve_Majörler

## 1. Makroekonomik Haber Kalkanı (News Blackout)
- **Kırmızı Klasör (High-Impact):** ABD CPI, PPI, NFP, FOMC Faiz Kararı, ISM İmalat.
- **Kural:**
  - Haber saatinden **30-45 dakika önce** bot yeni limit/market emir alımını durdurur.
  - Açık pozisyonlarda kâr > 1R ise Stop Loss derhal Breakeven'a çekilir veya %50 kısmi kâr alınır.
  - Haber açıklandıktan sonraki ilk **15-30 dakika boyunca** piyasanın oluşturduğu devasa mumlar ve yapay FVG'ler yok sayılır (Full Sweep riski).

### 1.1 Uygulama durumu (26.11.2026) — Tek haber kaynağı
- `src/ml/news_service.py` → `NewsService`: tek `CalendarSyncWorker` (ForexFactory/FairEconomy haftalık JSON, saatlik senkron) ve tek `NewsGuard`. `routes.py` aynı örneği `LiveMarketEngine` ve `AutopilotEngine`'e verir.
- Kara pencere: yüksek etkili olaydan 45 dk önce ile 15 dk sonrası. Eşleme: `symbol_currencies` (XAU* → XAU+USD; NAS100/USTEC/US30/SPX → USD).
- Takvim 26 saatten uzun senkronlanamazsa `NEWS_FEED_STALE` → yeni işlem açılmaz. Durum: `GET /api/v1/news/status` + Strateji pipeline rozeti (`#news-source-badge`).
- Ayrıntı: [[04_Gelisme_ve_Hafiza/Acil_Duzeltmeler_2026-11-26]].

> [!warning] Kod durumu (27.11.2026, kaynak koddan doğrulandı)
> Bu nottaki Çarşamba XAU long yasağı **uygulanmıyor** (`RiskManager.is_wednesday_gold_blocked` çağrılmıyor). Canlıdaki rollover engeli 20:50–21:15 UTC (`live_feed.is_in_rollover_window`). Tatil ve kapalı seans kuralları: [[02_Cekirdek_Moduller/Risk_ve_Yurutme_Motoru]] §6. Düzeltme planı: `.hermes/plans/2026-11-27_223000-zaman-kurallari-tekillestirme.md`.

## 2. XAUUSD ve Gece Rollover Kalkanı
- **Gece Rollover (21:00 - 23:00 GMT):** Broker spreadleri normalin 5 ila 20 katına fırlar ($0.20'den $4.00'a çıkar).
- **21:00 - 22:00 GMT Molası:** XAUUSD piyasası 1 saatlik takas molasına girer; 20:55'te spread patlar.
- **Kalkan Kuralı:** 20:45 - 22:15 GMT saatleri arasında sistem yeni emir kabul etmez, açık SL seviyeleri geçici tampon payıyla korunur.

## 3. Çarşamba Triple Swap (Üç Günlük Faiz) Tuzağı
- Çarşamba günleri 21:00/22:00 GMT'de T+2 takası sebebiyle pozisyonlardan **3 günlük swap** kesilir.
- Altın (XAUUSD) Long pozisyonlarında bu kesinti brüt kârın %30-%50'sini yok edebilir.
- **Kural:** Çarşamba günleri saat 17:00 GMT'den sonra yeni XAUUSD Long pozisyonu AÇILMAZ. Açık işlemler hedefe yakınsa erken realize edilir.

## 4. Volume Delta & CVD (Cumulative Volume Delta) ile Absorption Tespiti
SMC'deki "kurumsal alım" soyut varsayımını teyit eden en güçlü araçtır:
- **Pasif Limit Emilimi (Absorption):** Fiyat bir Bullish OB veya FVG seviyesine doğru sertçe düşerken piyasa satıcıları agressif satış yapar (CVD düşer); fakat fiyat OB seviyesinde düşmeyi bırakıp taban yapıyorsa, orada devasa kurumsal pasif alıcılar vardır. Bu A+ dönüş sinyalidir.
- **CVD Uyumsuzluğu (Divergence):** Fiyat yeni bir dip (Lower Low) yaparken CVD daha yüksek bir dip (Higher Low) yapıyorsa satıcı gücü tükenmiştir.

## İlgili Notlar
- [[02_Cekirdek_Moduller/Risk_ve_Yurutme_Motoru]] — Risk parametreleri.
- [[04_Gelisme_ve_Hafiza/Quant_ve_Topluluk_Tuzaklari]] — Topluluk tecrübeleri ve swap felaketleri.
