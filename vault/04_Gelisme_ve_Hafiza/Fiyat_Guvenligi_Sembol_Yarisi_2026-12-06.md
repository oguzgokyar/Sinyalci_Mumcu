---
title: Fiyat Güvenliği — Kokpit Sembol Değişimi Yarışı (Faz A)
created: 2026-12-06
type: bugfix
tags: [canli-fiyat, yaris-kosulu, sl-tp, live-feed, tdd]
---

# Fiyat Güvenliği — Kokpit Sembol Değişimi Yarışı (Faz A)

- durum:: uygulandi_test_edildi
- tarih:: 2026-12-06
- katman:: ingestion + execution
- toplam_test:: 669_passed
- node_test:: 40_passed
- plan:: `.hermes/plans/2026-12-06_212337-uzman-inceleme-modu-ve-erisim-korumasi.md` (Faz A, B9)

## Sorun (B9)
`LiveMarketEngine` tek bir ortak `primary_symbol` tutar; Kokpit'te parite seçmek (`GET /market/state?symbol=`, `POST /market/symbol`) onu değiştirir.
- `update_fast_quote()` REST'i `await asyncio.to_thread(...)` ile beklerken sembol değişirse, **eski sembolün fiyatı yeni sembolün `fast_current_price`'ına ve son mumlarına** yazılıyordu.
- `get_realtime_price()` 2. katmanı yalnız `primary_symbol == sym` kontrol ediyordu → bu yanlış fiyatı **karar amaçlı çağrılarda da** (`allow_cache=False`) döndürüyordu.
- Simülasyon (`/opt/data/cache/scratch/probe_price_race.py`): açık EURUSD SELL (SL 1.0600) için fiyat **2650 (XAUUSD)** okundu → `evaluate_exit` = **`SL_HIT`**.
- Etkilenen yollar: SL/TP yönetimi, açık PnL, elle kapatma, giriş kapısı canlı fiyatı (`FEED_DRIFT` ile güvenli yönde), sinyal ömrü.
- Koşul: o sembolde WS tick'i 15 sn'den eski (hafta sonu, sessiz soket) + aynı anda Kokpit'te parite değişimi. Çok kullanıcıda olasılık artar.
- `update_all_timeframes()` de döngüde `self.primary_symbol`'ü her TF'de yeniden okuyordu → karışık sembol barları.

## Çözüm (davranış değişikliği yok; yalnız yanlış sembolün fiyatı engellenir)
- `src/ingestion/live_feed.py`:
  - `fast_price_symbol`: `fast_current_price`'ın ait olduğu sembol etiketi.
  - `set_primary_symbol(symbol, benchmark)`: sembol + fiyat + etiket + mumları tek yerden temizler (rotalar bunu kullanır).
  - `_apply_primary_price(symbol, p)`: fiyatı yalnız `symbol` hâlâ birincil sembolse (alias normalize) yazar; WS tick, WS önbellek ve REST yollarının üçü de bunu kullanır.
  - `update_fast_quote()` ve `update_all_timeframes()` sembolü başta yerel değişkene alır; her `await` sonrası sembol değişmişse sonucu **atar** (bar/fiyat/yapı yazmaz).
- `src/execution/autopilot_engine.py` `get_realtime_price` 2. katman: yalnız `fast_price_symbol` istenen sembolle (alias dahil) eşleşirse kullanılır; etiketsiz değer kullanılmaz. Diğer katmanlar (WS tick, REST, radar, fallback) aynen.
- `src/api/routes.py`: `/market/state` ve `/market/symbol` → `live_engine.set_primary_symbol(...)`.

## Doğrulama
- `tests/test_price_symbol_guard.py` (8): yarışta fiyat atılır, yeni sembolün mumlarına dokunulmaz, 2. katman etiket şartı, eşleşen sembol/alias hâlâ kullanılır, uçtan uca yanlış `SL_HIT` yok, WS etiket + sembol değişiminde temizlik, bar yenilemesinde karışık sembol yok. Uygulama öncesi **6/8 RED**.
- Tam paket 661 → 669 passed; Node 40; mevcut `test_live_feed*.py`, `test_fast_tick_and_cache.py`, `test_dynamic_ingestion.py`, `test_smt_engine.py` değişmeden yeşil.
- Scratch simülasyonu sonrası: `fast_current_price=None`, `get_realtime_price(EURUSD)=1.055`, `evaluate_exit=None`.
- Canlı (uvicorn 22:54 UTC): `/market/state` XAUUSD→EURUSD→NAS100→XAUUSD her biri kendi fiyatı ve mumu; Chromium CDP 7 hızlı parite geçişi → ekran ve sunucu aynı (EURUSD 1.08234), JS hatası 0; `scan-now` 5 aday; açık pozisyon yoktu.

## Kalan (Faz B)
Ortak `primary_symbol` hâlâ var: iki kişi aynı anda farklı parite açarsa **ekranlar** birbirini değiştirebilir (artık fiyat/karar etkisi yok). Kalıcı çözüm Faz B: sembol başına görünüm önbelleği, `primary_symbol` çalışma sırasında sabit.

## İlgili
- [[01_Mimari/Sistem_Mimarisi]]
- [[04_Gelisme_ve_Hafiza/Canli_Piyasa_Verisi_ve_PnL_Hata_Cozumleri]]
- [[04_Gelisme_ve_Hafiza/Gelistirme_Kurallari_ve_Invariantlar]]
