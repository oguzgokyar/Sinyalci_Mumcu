---
title: Risk ve Yürütme Motoru (12-72 Saat Swing Odaklı)
created: 2026-11-24
type: module
tags: [risk, yurutme, stop_loss, take_profit, partial, trailing]
---

# Risk ve Yürütme Motoru (12-72 Saat Swing Odaklı)

- katman:: risk_ve_yurutme
- durum:: taslak_onaylandi
- sermaye_riski:: sabit_yuzde_0_75_ila_1_0

## Güncel kod notu — 08.12 (yayınlanmadı)
Paper motor TP1 tam kapanış kullanır; aşağıdaki kademeli çıkış maddeleri eski tasarımdır. Ortak `trade_geometry_config` varsayılan SL çarpanı 1 / TP 2R; kasa riski mevcut `paper_risk_pct`. Stop ölçeklenince risk bazlı lot fiili stop mesafesinden hesaplanır. [[04_Gelisme_ve_Hafiza/Ortak_SL_TP_Backtest_Risk_Yapilandirmasi_2026-12-08]].

## 1. Pozisyon Boyutlandırma (Position Sizing)
Her işlemde riske edilen sermaye miktarı sabit yüzdedir:
$$\text{Risk Tutarı} = \text{Bakiye} \times 0.01 \quad (\%1.0 \ \text{Maksimum})$$
$$\text{Lot Miktarı} = \frac{\text{Risk Tutarı}}{\text{Stop Loss Mesafesi (Pip)} \times \text{Pip Değeri}}$$
- Fractional Kelly katsayısı tavan olarak kullanılır; hesap drawdown'a girdiğinde risk dinamik olarak %0.50'ye düşürülür.
- İlişkili çiftlerde (örn: EURUSD, GBPUSD) aynı yönlü eş zamanlı açık risk azami %2.5'i geçemez.

## 2. Dinamik Stop-Loss Tamponu (Spread Shield)
- Stop Loss asla sadece mum fitilinin 1 pip altına konmaz.
- Gece rollover ve haber dalgalanmalarındaki spread açılmalarına karşı:
  $$\text{SL Mesafesi} = \text{Fitil Ekstremi} \pm (0.5 \times \text{ATR}(14, \text{H1}))$$

## 3. Kademeli Kâr Alımı ve Risksizleştirme (Scale-Out & Breakeven)
12-72 saatlik vadede kârı korumak için 3 kademeli çıkış kuralı:
1. **TP1 (%50 Kısmi Kâr):** Fiyat **1:2.0 R:R** seviyesine veya ilk karşıt M15 likiditesine ulaştığında pozisyonun yarısı kapatılır.
   - **Kritik Kural:** TP1 alındığı anda Stop Loss derhal **Giriş Fiyatı + 1 pip (BE)** seviyesine çekilir. İşlem artık %100 risksizdir.
2. **TP2 (%25 Kısmi Kâr):** Fiyat **1:3.5 - 1:4.0 R:R** seviyesine veya H1 major swing seviyesine ulaştığında kapatılır.
3. **Runner (%25 Kalan):** H1 salınım dipleri/tepeleri boyunca dinamik izleyen stop (trailing stop) ile sürülür. Karşıt bir H4 CHoCH mumu geldiğinde veya işlem süresi 72 saati aştığında pozisyon tamamen kapatılır.

## 4. Hard Stop ve Slippage Koruması
- Tüm emirler broker sunucusunda geçerli **Hard Stop-Loss** ile açılır (istemci kapansa dahi hesap korunur).
- Maksimum kayma (slippage) sınırı: Forex için 1.5 pip, Altın (XAUUSD) için 30 centtir. Bu eşik aşılırsa emir reddedilir.

## 5. Uygulama durumu (26.11.2026)
- **Giriş kapısı:** giriş = canlı mid. OHLC fiyatı canlı fiyattan > 0,25 ATR saparsa `FEED_DRIFT`; son H1 mumu güncel değilse `FEED_STALE` (3 dk tolerans); canlı fiyat yoksa `NO_LIVE_PRICE`.
- **Yeniden giriş bekleme süresi:** SL/TP/BE, elle ve acil kapanışların hepsi aynı `reentry_cooldown_min` (canlıda 15 dk) değerini kullanır; KV'de kalıcıdır.
- **Devre kesici:** her işlemden hemen önce yeniden kontrol edilir; `run_cycle` tekildir. Gün sınırı TSİ 00:00 (`day_boundary=tsi`).
- **Acil kapatma / kasa sıfırlama:** canlı fiyat ve gerçek PnL ile kaydedilir (`*_NOPRICE` yedeği).
- **Günlük arşiv:** `daily_pnl` tablosu, `/api/v1/daily-stats`.
- Ayrıntı: [[04_Gelisme_ve_Hafiza/Acil_Duzeltmeler_2026-11-26]].

## 6. Piyasa Takvimi Kalkanı (27.11.2026)
durum:: **canlıda aktif** (27.11 22:05 UTC, kullanıcı onayı): tatil + kapalı seans açık, `rollover_mode=utc_fixed`; erken kapanış / yıl sonu / haftalık açılış kapalı
- Modül: `src/common/market_calendar.py`, saf ve deterministik (ağ yok). Canlı motor ve backtest aynı kodu çalıştırır.
- Giriş yolunda haber kontrolünden hemen sonra çalışır: `AutopilotEngine.calendar_block()` → `market_calendar.evaluate()`. Yalnızca **yeni işlem ve sinyal** engellenir; açık pozisyon yönetimi ve radar sürer.
- Kurallar ve neden kodları:

| Kod | Kural | Varsayılan alt bayrak |
|---|---|---|
| `MARKET_CLOSED` | hafta sonu, CME günlük arası 17–18 NY (endekste 16:15–18), Kutsal Cuma, 24 Ara 17:00 NY → 25 Ara ve 31 Ara 17:00 NY → 1 Oca, ABD tatili **ve erken kapanış günlerinde** 13:00 NY sonrası CME. Veri kalite raporu (`quality.report(df, symbol)`) da aynı fonksiyonu kullanır | açık |
| `HOLIDAY` | ilgili piyasanın tam tatili: US/NYSE, UK, TARGET2, Japonya (tam liste) + ad-hoc + FF "Holiday" (canlı); UTC günü | açık |
| `ROLLOVER` | **her zaman** (kalkan kapalıyken de): `utc_fixed` 20:50–21:15 UTC (varsayılan) · `ny` 16:50–17:15 NY | `utc_fixed` |
| `HOLIDAY_EARLY` | ABD erken kapanış günleri | kapalı |
| `YEAR_END` | 24.12–02.01 | kapalı |
| `WEEKLY_OPEN` | Pazar 17–19 NY | kapalı |

- Ayar: `MarketCalendarGuardConfig`, KV `market_calendar_guard`. Uçlar: `GET/PUT /api/v1/operations/market-calendar` (birleştirerek kaydeder; yaklaşan tatiller ve sembollerin anlık durumunu da döner). Strateji sekmesinde "6. Piyasa Takvimi Kalkanı" akordiyonu; Backtest Lab'da `market_calendar_guard` canlı bayrağı (motora anında uygulanır); Bilgi Bankası bölümü.
- Gerekçe ve ölçüm: [[04_Gelisme_ve_Hafiza/Tatil_Etkisi_Analizi_2026-11-27]] · katalog E14 / E14b–d / E17 / E18.
- **Tek kaynak (27.11 tekilleştirme, plan `2026-11-27_223000-zaman-kurallari-tekillestirme.md`):** rollover'ın 4 tanımı tek `market_calendar.in_rollover` fonksiyonuna indi. Ölü `RiskManager` rollover/Çarşamba/Cuma metotları, `ShieldsConfig` ve `config.yaml` `guards` alanları silindi. `/api/v1/strategy` `guards` alanı canlı kaynaklardan üretiliyor. Kokpit kartı otopilotun `calendar_block` kararını gösteriyor. Eski ve yeni kod aynı veride (2025-10 → 2026-04) birebir aynı işlemleri açtı (A 994 / B 968, özetler eşit).
- Bilinen eksik: FF haber karartması yalnızca `HIGH` etkide çalışıyor. `notify_swap_guard` bildirim ayarı tanımlı ama kullanılmıyor.

## İlgili Notlar
- [[01_Mimari/Durum_Makinesi_FSM]] — Pozisyon takip adımları.
- [[03_AI_ve_Filtreler/Haber_Kalkani_ve_Swap_Yonetimi]] — Swap ve seans korumaları.
