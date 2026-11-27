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

- Karartma dakikaları Ayarlar › Kalkanlar'dan (`shields.news_blackout_*`) açılışta ve her kayıtta tek bekçiye uygulanır (`NewsService.apply_blackout_minutes`). 27.11 öncesinde ekranda düzenlenebiliyordu ama uygulanmıyordu.

## 2. Rollover kalkanı — kodda olan (27.11.2026, kaynak koddan doğrulandı)
- **Tek tanım:** `src/common/market_calendar.py` `in_rollover(dt, mode)`. `live_feed.is_in_rollover_window`, otopilot giriş kapısı, kokpit rozeti ve backtest bunu kullanır.
- **Pencere:** `utc_fixed` (varsayılan) 20:50–21:15 UTC. `ny` modu 16:50–17:15 NY (yaz saati uyumlu), ama E18'de desteklenmedi.
- Kalkan kapalıyken de **her zaman açık**; engel `blocked[]` içinde `ROLLOVER` olarak raporlanır. Ayar: KV `market_calendar_guard.rollover_mode`.
- Kokpit "Piyasa Kalkanları" kartı: Swap rozeti + Takvim rozeti (`calendar_block`) + gerçek "Sonraki Rollover" (`next_rollover_utc`).
- Tatil, kapalı seans ve diğer zaman kuralları: [[02_Cekirdek_Moduller/Risk_ve_Yurutme_Motoru]] §6.

## 3. Çarşamba Triple Swap — uygulanmıyor (kaldırıldı 27.11)
- Fikir: Çarşamba 21:00/22:00 GMT'de 3 günlük swap kesilir; XAU long'larda maliyet yüksek.
- Kodda hiç bağlanmamıştı (`RiskManager.is_wednesday_gold_blocked` çağrılmıyordu). 27.11 tekilleştirmede ölü kod ve ayar silindi.
- Swap maliyeti paper PnL'de ve backtestte modellenmediği için faydası ölçülemiyor. Backlog: önce swap modeli, sonra ölçüm, sonra karar.

## 4. Volume Delta & CVD (Cumulative Volume Delta) ile Absorption Tespiti
SMC'deki "kurumsal alım" soyut varsayımını teyit eden en güçlü araçtır:
- **Pasif Limit Emilimi (Absorption):** Fiyat bir Bullish OB veya FVG seviyesine doğru sertçe düşerken piyasa satıcıları agressif satış yapar (CVD düşer); fakat fiyat OB seviyesinde düşmeyi bırakıp taban yapıyorsa, orada devasa kurumsal pasif alıcılar vardır. Bu A+ dönüş sinyalidir.
- **CVD Uyumsuzluğu (Divergence):** Fiyat yeni bir dip (Lower Low) yaparken CVD daha yüksek bir dip (Higher Low) yapıyorsa satıcı gücü tükenmiştir.

## İlgili Notlar
- [[02_Cekirdek_Moduller/Risk_ve_Yurutme_Motoru]] — Risk parametreleri.
- [[04_Gelisme_ve_Hafiza/Quant_ve_Topluluk_Tuzaklari]] — Topluluk tecrübeleri ve swap felaketleri.
