---
title: Acil Düzeltmeler (A1–A8) — 26.11.2026
created: 2026-11-26
updated: 2026-11-26
type: memory
tags: [duzeltme, test_izolasyonu, giris_kapisi, haber_kalkani, devre_kesici, orderblock, gunluk_pnl]
---

# Acil Düzeltmeler (A1–A8) — 26.11.2026

- durum:: tamamlandi_dagitildi
- plan:: `.hermes/plans/2026-11-25_224631-veri-guvenilirligi-ve-strateji-geometrisi.md` (rev4.1)
- kaynak:: [[Islem_Analizi_2026-11-25]], [[Arastirma_SLTP_ve_Strateji_Bosluklari_2026-11-25]]
- toplam_test:: 187_passed (başlangıç 131)
- commitler:: eff2fb2 (A1), 149a92a (A6), 9656c62 (A3), 639091c (A4), f8f2004 (A8), 207aa68 (A2), 4dba36d (A7), 73cdd8c (A5)

| # | Sorun (25.11) | Çözüm | Test dosyası |
|---|---|---|---|
| A1 | Testler canlı DB'de PANIC_CLOSE yapıyor ve `app_settings.json`'a yazıyordu (risk %1,5) | `tests/conftest.py` → `SINYALCI_SQLITE_PATH/DUCKDB_PATH/SETTINGS_FILE/CALENDAR_CACHE` tmp'ye yönlendirilir; pytest altında canlı DB açılırsa `RuntimeError`; risk tekrar 0.01 | `test_isolation.py` |
| A6 | Panic/Wallet kapanışı 0 PnL | `AutopilotEngine.close_all(reason)`: canlı mid + gerçek PnL; fiyat yoksa `<reason>_NOPRICE` | `test_close_all.py` |
| A3 | SL/TP kapanışları bekleme süresi başlatmıyordu | Tüm kapanışlar `reentry_cooldown_min` (canlıda **15 dk**); KV `symbol_cooldowns` ile kalıcı | `test_cooldown.py` |
| A4 | Devre kesici ~20 sn bayat; eşzamanlı `run_cycle` | Her işlemden hemen önce `_is_locked_now()`; `asyncio.Lock` → `busy` | `test_breaker_recheck.py` |
| A8 | Günlük değerler arşivlenmiyordu | `daily_pnl` tablosu, dakikalık canlı satır, gün devrinde kesinleşme, geçmişten doldurma, `/daily-stats`; gün sınırı **TSİ 00:00** (`tsi`) | `test_daily_pnl.py` |
| A2 | Giriş bayat OHLC kapanışından | Giriş = canlı mid; `FEED_DRIFT` (> 0,25 ATR), `FEED_STALE` (mum saat başından 3 dk'dan fazla geride), `NO_LIVE_PRICE` | `test_entry_gate.py` |
| A7 | Kırılmış OB'ler puan alıyor, aynı bloğa 10 giriş | Gövde kapanışıyla `invalidated`; sabit `True` bayraklar kaldırıldı; KV `traded_zones` ile bölge başına tek işlem (7 gün) → `ZONE_USED` | `test_ob_lifecycle.py` |
| A5 | Otopilot haber bekçisi boştu | `NewsService` (tek takvim + bekçi) kokpit ve otopilotta ortak; saatlik senkron her seferinde bekçiyi yeniler (eskiden yalnızca açılışta); NAS100/XAU → USD; 26 saat bayatsa `NEWS_FEED_STALE`; `/news/status` + Strateji rozeti | `test_news_service.py` |

## Öğrenilen dersler
- **Periyodik takvim senkronu bekçiyi güncellemiyordu.** `CalendarSyncWorker._run_loop` yalnızca önbelleği yeniliyordu; olaylar bekçiye sadece açılışta yükleniyordu. Artık `on_events` geri çağrısı her başarılı senkronda bekçiyi yeniler.
- **`override_day` anahtarı `day_start.date()` ile tutuluyordu.** TSİ sınırında bu, bir önceki UTC tarihine denk gelir. Anahtar artık `day_label()` ile üretiliyor.
- `run_cycle` sonucu `blocked: [{symbol, reason}]` listesi döner. Olası nedenler: `CIRCUIT`, `FEED_DRIFT`, `FEED_STALE`, `NO_LIVE_PRICE`, `ZONE_USED`, `NEWS_BLACKOUT`, `NEWS_FEED_STALE`.
- Kokpit setup skoru `has_swept_liquidity` bayrağını okuyordu. Sabit `True` kaldırıldığı için kokpit skoru bir miktar düşebilir; gerçek tespit sonraki fazda yapılacak.

## Dağıtım doğrulaması (26.11 00:17 UTC)
- `/news/status`: 76 olay (5 yüksek etkili), `stale=false`, `shared_with_autopilot=true`.
- `/daily-stats`: 24.11 −1.526,79; 25.11 −1.781,17 (geçmişten dolduruldu); 26.11 canlı satır.
- `/screener/radar`: `atr14`, `bar_time` ve `ob_*` alanları dolu.
- `/scan-now`: hata yok.
- Canlı ayarlar: `day_boundary=tsi`, `reentry_cooldown_min=15`.
