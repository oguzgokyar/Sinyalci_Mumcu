---
title: Zaman Kurallarının Tekilleştirilmesi
created: 2026-11-27
type: hata_cozumu
tags: [kalkan, rollover, mimari, olu_kod]
---
# Zaman Kurallarının Tekilleştirilmesi (27.11.2026)
durum:: tamamlandı, canlıda
katman:: yürütme / ayarlar

## Sorun
"Ne zaman yeni işlem açılmaz?" sorusunun cevabı koddaki **altı yere** dağılmıştı ve çoğu çalışmıyordu. Durum vault ve commit'lerden değil, kaynak koddan doğrulandı.

| Tanım | Gerçek durum |
|---|---|
| `live_feed.is_in_rollover_window` 20:50–21:15 UTC | çalışıyordu (tek canlı kural) |
| `RiskManager.is_rollover_window` 20:45–22:15 UTC | ölü kod |
| `ShieldsConfig.rollover_*_utc`, `config.yaml guards` | ölü ayar; `/strategy` yanlış değeri yayınlıyordu |
| `RiskManager.is_friday_weekend_close` + `friday_close_hour_utc` | ölü |
| `RiskManager.is_wednesday_gold_blocked` + `wednesday_gold_long_cutoff_hour_utc` | ölü, ama Bilgi Bankası ve vault "uygulanıyor" diyordu |
| Ayarlar › haber dakikaları (`set-news-before/after`) | ekranda düzenlenebilir, `NewsGuard`'a **uygulanmıyordu** |
| Kokpit "Sonraki Rollover: 20:45 UTC" | sabit metin |

## Çözüm
- Tek modül: `src/common/market_calendar.py`.
  - `in_rollover(dt, mode)` (`utc_fixed` | `ny`), `evaluate()` (rollover her zaman açık, tatil ve kapalı seans kalkan bayrağıyla), `next_rollover()`.
- Tek ayar: KV `market_calendar_guard` (`rollover_ny_time` → `rollover_mode` göçü, model_validator).
- Silinenler: `RiskManager` zaman metotları, `ShieldsConfig` zaman alanları, `GuardsConfig` ve `config.yaml guards`. `config.yaml` dosyası kalır, çünkü DB yolları oradan okunuyor.
- Haber dakikaları: `NewsService.apply_blackout_minutes`, açılışta ve `PUT /settings` sonrasında çağrılıyor.
- Kokpit: `LiveMarketEngine.calendar_source = autopilot_engine`. `guards.calendar_block` ve `next_rollover_utc` otopilotla aynı karardan geliyor.
- Bilgi Bankası: elle yazılmış "Gece Rollover & Çarşamba 3x Swap" maddesi silindi; rollover maddesi koddan üretiliyor.

## Doğrulama
- 418 test geçti.
- Eski kod (`c32b5cf`, git worktree) ile yeni kod aynı veride (2025-10 → 2026-04, 5 sembol, hızlı mod) birebir aynı işlemleri açtı: kalkan kapalı 994, E14 ayarı 968; işlem özetleri eşit.
- Canlı: `/strategy` guards `20:50–21:15 UTC`; `/knowledge` içinde "20:45" ve "Çarşamba 17:00" yok; kokpit `calendar_block = MARKET_CLOSED · Hafta sonu`.

## Ek: veri kalite raporu (aynı gün)
- `src/backtest/market_data/quality.py` kendi sabit UTC kapanış saatlerini kullanıyordu (yaz saatine göre 20:55–22:05). Kışın XAU/NAS'ın 22–23 UTC arası boşluk sayılıyordu. Artık `market_calendar.market_closed(symbol, t)` kullanıyor; bu yedinci mükerrer tanımdı.
- Gerçek veride (5 sembol × 5 ay) iki takvim eksiği çıktı ve düzeltildi:
  - FX'te 24.12 / 31.12 17:00 NY sonrası kapalı (25.12 ve 01.01 seansları o saatte başlar).
  - ABD erken kapanış günlerinde CME 13:00 NY'de durur (NAS100 03.07.2025'te veri 12:58 NY'de bitiyor).
- Kalan boşluklar gerçek veri delikleri: NAS100 MLK sabahı, USDJPY kış rollover'ında 11–18 dk fiyat yok.

## Dersler
1. **Önce kaynak kod, sonra kayıtlar.** Vault ve Bilgi Bankası tasarımı anlatıyordu, gerçekleşeni değil. Planın ilk revizyonunda bile `config.yaml` "kullanılmıyor" sanıldı, çünkü arama yanlış fonksiyon adıyla (`load_config(` yerine `load_app_config`) yapılmıştı.
2. **Yeni kural eklemeden önce aynı kavramın bütün tanımlarını ve okuyucularını envanterle.** Takvim kalkanı ilk sürümde rollover için dördüncü bir tanım eklemişti.
3. **"Ekranda var ama etkisiz" ayarlar ayrı bir bulgu türüdür** (haber dakikaları). Kalan örnek: `notify_swap_guard`.
4. **Davranış korunarak yapılan refaktör, yan yana koşuyla (eski/yeni worktree, aynı veri) kanıtlanır.** Eski bir koşunun kaydıyla karşılaştırılmaz, çünkü veri depoya yeni gün eklendikçe değişir.

## İlgili
[[02_Cekirdek_Moduller/Risk_ve_Yurutme_Motoru]] §6 · [[03_AI_ve_Filtreler/Haber_Kalkani_ve_Swap_Yonetimi]] · [[04_Gelisme_ve_Hafiza/Tatil_Etkisi_Analizi_2026-11-27]] · [[04_Gelisme_ve_Hafiza/Gelistirme_Kurallari_ve_Invariantlar]]
