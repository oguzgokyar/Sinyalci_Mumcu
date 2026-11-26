# Plan (rev4): Acil Düzeltmeler — 25.11 Sorunlarının Çözümü

- Tarih: 2026-11-25 (rev4: kapsam yalnızca 7 acil sorunun çözümüne daraltıldı)
- Kaynaklar:
  - `vault/04_Gelisme_ve_Hafiza/Islem_Analizi_2026-11-25.md`
  - `vault/04_Gelisme_ve_Hafiza/Arastirma_SLTP_ve_Strateji_Bosluklari_2026-11-25.md`
- Temel commit: `ac75a4c` (131 passed)
- Test komutu: `PYTHONPATH=. .venv/bin/pytest tests -q`
  - A1 bitene kadar: `--deselect tests/test_api.py::test_control_pause_and_panic_close`
- Kurallar: TDD (önce kırmızı test). `calculate_trade_metrics` çarpanları değişmez. Fiyat kaynağı canlı **mid**.
- Uygulama sırası: A1 → A6 → A3 → A4 → A8 → A2 → A7 → A5. Her madde ayrı commit; dağıtım en sonda tek seferde; push için onay alınır.
- rev4.1: A8 (günlük kâr/zarar sıfırlama + kalıcı günlük kayıt) eklendi.

---

## A1. Testleri canlı veriden ayırmak
**Sorun:** Testler canlı ortama yazıyor.
- `test_api.py` / `test_new_endpoints.py` → `create_app()` → `routes.py:28` modül düzeyindeki `db` = `data/sinyalci.db`. `test_control_pause_and_panic_close` açık işlemleri 0 PnL ile kapatıyor (25.11'de 5 olay, #82 dahil).
- `test_new_endpoints.py::test_get_and_update_settings` canlı `config/app_settings.json` dosyasına `max_risk_per_trade: 0.015` yazmış (dosyada şu an 0.015).

**Çözüm:**
1. `src/common/config.py`: `SINYALCI_SQLITE_PATH` ve `SINYALCI_DUCKDB_PATH` env değişkenleri varsa `storage` yollarını ezer.
2. `src/common/settings_manager.py`: `SETTINGS_FILE` → `SINYALCI_SETTINGS_FILE` env'i (yoksa `config/app_settings.json`).
3. `src/ml/calendar_sync.py`: `CACHE_FILE` → `SINYALCI_CALENDAR_CACHE` env'i.
4. Yeni `tests/conftest.py` (modül düzeyi, `src` import edilmeden önce çalışır): tüm env yollarını `tempfile.mkdtemp()` altına yönlendirir; ayarlar dosyasının bir kopyasını tmp'ye alır.
5. Emniyet kilidi: `routes.py`'de `"pytest" in sys.modules` iken çözülmüş DB yolu canlı `data/sinyalci.db` ise `RuntimeError` fırlatılır.

**Testler** (`tests/test_isolation.py`):
- `test_routes_db_is_not_live_db`
- `test_settings_file_is_not_live`
- `test_panic_close_in_tests_does_not_touch_live_db` (canlı DB'nin mtime ve satır sayısı değişmemeli)

**Kabul:** Tam test paketi çalıştıktan sonra `data/sinyalci.db`'nin `trades`/`signals` sayıları ve `config/app_settings.json` içeriği değişmemiş olur.
**Ek iş (K-A1):** `config/app_settings.json` içindeki `max_risk_per_trade` 0.015 → 0.01'e geri alınır (testin yazdığı değer).

## A2. Canlı mid ile giriş ve bayat veri reddi
**Sorun:** Giriş fiyatı ve SL/TP `cand.price` (= OHLC `closes[-1]`, `screener_engine.py:96`) üzerinden hesaplanıyor (`autopilot_engine.py:592-603`). 25.11'de OHLC 20–40 pip geride kaldı; çıkış canlı tick ile yapıldığı için GBPUSD'de 13 anında SL oluştu.

**Çözüm:**
1. `ScreenerCandidate`'e alanlar: `atr14`, `bar_time` (son mumun açılış zamanı). `analyze_symbol` bunları doldurur (`fvg_engine.calculate_atr`).
2. `AutopilotEngine._entry_gate(cand, now) -> (ok, live, reason)`:
   - `live = get_realtime_price(sym, fallback_price=None, allow_cache=False)`; fiyat yoksa → `NO_LIVE_PRICE`.
   - `bar_time < now_saat_başı` ve saat başından 3 dk'dan fazla geçtiyse → `FEED_STALE`.
   - `|cand.price − live| > max_feed_drift_atr × atr14` (varsayılan 0,25) → `FEED_DRIFT`.
3. Kapıdan geçen adayda **giriş = live**; SL/TP canlı girişten hesaplanır (sabit mesafeler korunur). Sinyal kaydı da `live` ile yapılır.
4. Reddedilen aday sinyal olarak yazılmaz; `run_cycle` sonucunda `trades_blocked[{symbol, reason}]` listesine eklenir ve loglanır.
5. Radar (`/screener/radar`): adayda `feed_stale` / `drift_atr` alanları gösterilir.

**Testler** (`tests/test_entry_gate.py`):
- `test_entry_uses_live_mid_not_candidate_price`
- `test_gbp_20251125_drift_rejected` (cand 1.3063, live 1.3087, atr 0.0019)
- `test_stale_bar_rejected`, `test_bar_grace_first_minutes`
- `test_no_live_price_rejected`
- `test_sl_tp_from_live_entry`

**Kabul:** 25.11 GBP senaryosu işlem açmaz; normal veride giriş fiyatı canlı mid'e eşittir.

## A3. Tek yeniden giriş bekleme süresi (otomatik + elle)
**Sorun:** `_manage_open_trades` (`:712`) kapanışta bekleme süresi başlatmıyor; yalnızca elle kapatma ve panik başlatıyor. Bekleme süreleri bellekte tutulduğu için yeniden başlatmada sıfırlanıyor.

**Çözüm:**
1. `_manage_open_trades`'te `close_trade(...)` True dönerse `set_symbol_cooldown(sym)`. SL_HIT, TP1_HIT ve BE_EXIT aynı süreyi kullanır.
2. `set_symbol_cooldown` bitiş zamanını KV `symbol_cooldowns`'a (JSON) yazar; `_load_config` okur; süresi dolanlar temizlenir.
3. UI: Strateji › Kasa & Risk › `wallet-cooldown-min` (ID korunur); etiket "Yeniden Giriş Bekleme Süresi (dk) — otomatik ve elle tüm kapanışlar".
4. Değer (K-A3): 1 → 15 dk. Dağıtımdan sonra `PUT` ile ayarlanır.

**Testler:** `test_sl_exit_sets_cooldown`, `test_tp_exit_sets_cooldown`, `test_manual_and_auto_same_duration`, `test_no_reentry_after_sl_next_cycle`, `test_cooldown_persists_across_engine_restart`.

## A4. Devre kesicinin işlem anında yeniden kontrolü ve döngü kilidi
**Sorun:** `locked` değeri taramadan yaklaşık 20 sn önce hesaplanıyor (`:552`). `/scan-now` ve arka plan döngüsü aynı anda `run_cycle` çalıştırabiliyor. 25.11'de limit aşıldıktan sonra 2 işlem daha açıldı.

**Çözüm:**
1. `_is_locked_now()`: `_daily_totals` + canlı yüzen PnL → limit kontrolü. Override ve enabled kurallarına uyar.
2. `run_cycle` içinde her `record_trade` çağrısından hemen önce `_is_locked_now()`; kilitliyse aday `trades_blocked(reason="CIRCUIT")` olur.
3. `self._cycle_lock = asyncio.Lock()`. Kilit doluysa `run_cycle` `{"status": "busy"}` döner (bekletilmez).

**Testler:** `test_breaker_rechecked_before_each_trade` (taramada zarar oluşur, işlem açılmaz), `test_second_trade_blocked_after_first_crosses_limit`, `test_concurrent_run_cycle_returns_busy`.

## A5. Tek haber kaynağı (NewsService)
**Sorun:** `AutopilotEngine.news_guard = NewsGuard()` (`:203`) hiç olay yüklemiyor. Takvim yalnızca `live_feed`'deki ayrı örnekte. NAS100/USTEC USD'ye eşlenmiyor.

**Çözüm:**
1. `src/ml/news_service.py`: `NewsService` = tek `CalendarSyncWorker` + tek `NewsGuard`. `sync()` worker'ı çalıştırır ve olayları guard'a yükler.
2. `routes.py`: `news_service = NewsService()` → `LiveMarketEngine(news_service=...)` ve `AutopilotEngine(news_service=...)`. Diğer `NewsGuard()` örnekleri kaldırılır. Varsayılan parametre yalnızca testler içindir (önbellekten yükler).
3. Senkron aralığı 6 saat → **1 saat**. Kaynak FairEconomy/ForexFactory haftalık JSON (25.11'de doğrulandı).
4. `NewsGuard.is_in_blackout` eşlemesi: XAU*/XAG* → [XAU, USD]; NAS100/US100/USTEC/US30/SPX/US500 → [USD]; altı harfli çiftler → iki para birimi.
5. Arıza politikası (K-A5): son başarılı senkron 26 saatten eskiyse → yeni işlem açılmaz (`NEWS_FEED_STALE`).
6. `GET /api/v1/news/status`: kaynak adı/URL, `last_sync`, `last_error`, olay sayısı, kapsanan tarih aralığı, sıradaki HIGH olay, sembol bazında kara pencere, `stale`.
7. Strateji › Pipeline'a küçük bir "Haber Kalkanı" rozeti: kaynak, durum, son senkron, sıradaki olay. (Bilgi Bankası'ndaki iki kolonlu haber akışı sonraki fazda.)

**Testler** (`tests/test_news_service.py`):
- `test_single_instance_shared_by_live_and_autopilot`
- `test_autopilot_blocks_inside_pce_window` (25.11 13:30 UTC)
- `test_nas100_maps_to_usd`, `test_xau_maps_to_usd`
- `test_stale_calendar_blocks_new_trades`
- `test_news_status_schema`
- `test_sync_interval_one_hour`

## A6. Acil kapatma ve kasa sıfırlamada gerçek fiyat ve PnL
**Sorun:** `routes.py:393` (`panic_close`) ve `reset_wallet` çıkış fiyatı = giriş fiyatı, PnL = 0 yazıyor; gerçek sonuç kayboluyor.

**Çözüm:** `AutopilotEngine.close_all(reason)`:
- Her açık işlem için `get_realtime_price(allow_cache=False)` + `calculate_trade_metrics` ile kapatır.
- Fiyat yoksa `exit_price = entry`, `pnl = 0`, `reason + "_NOPRICE"`.
- `close_trade` True dönerse bekleme süresi başlatılır (A3).
- `panic_close` ve `reset_wallet` bu metodu kullanır.

**Testler:** `test_panic_close_records_live_pnl`, `test_panic_close_without_price_marks_noprice`, `test_wallet_reset_records_live_pnl`.

## A7. OB geçersizliği ve bölge başına tek işlem
**Sorun:** `structure_engine.py` OB'leri hiç `invalidated`/`mitigated` işaretlemiyor ve `has_swept_liquidity` / `is_extreme` değerlerini `True` sabit yazıyor. Kırılmış bloklar puan almaya devam ediyor (25.11 GBP 1.3068–1.3086) ve aynı bloğa tekrar tekrar giriliyor (25.11 XAU 3516–3540: 10 işlem).

**Çözüm:**
1. `detect_structure_and_obs`: OB oluştuktan sonraki mumlarda **gövde kapanışı** uzak kenarın ötesindeyse `invalidated=True`. Sabit `True` bayraklar kaldırılır (varsayılan `False`, ileride gerçek tespit).
2. `screener_engine`: yalnızca `not invalidated` OB'ler temas puanı alır. Adaya bölge bilgisi eklenir: `ob_top`, `ob_bottom`, `ob_created_at` (yoksa `None`).
3. Bölge anahtarı: `"{sym}|{dir}|{ob_created_at}|{ob_top}|{ob_bottom}"`. KV `traded_zones` (JSON, 7 gün sonra temizlenir).
4. `run_cycle`: anahtar daha önce işlem gördüyse → `trades_blocked(reason="ZONE_USED")`. İşlem açıldığında anahtar yazılır.
5. Kural (K-A7): sonuç ne olursa olsun bölge başına tek işlem.

**Testler** (`tests/test_ob_lifecycle.py`):
- `test_ob_invalidated_on_body_close_beyond_distal`
- `test_wick_beyond_distal_does_not_invalidate`
- `test_invalidated_ob_gets_no_tap_points`
- `test_zone_traded_once` (25.11 XAU senaryosu: ikinci giriş reddedilir)
- `test_traded_zones_expire`
- `test_flags_not_hardcoded_true`

**Kabul:** 25.11 GBP senaryosunda kırılmış OB puan almaz; XAU senaryosunda aynı bölgeye ikinci işlem açılmaz.

## A8. Günlük kâr/zararın her gün sıfırlanması ve kalıcı günlük kayıt
**Şimdiki durum:**
- Günlük Zarar/Kâr kartları ve devre kesici, `_daily_totals` ile gün başından (`compute_day_start`, ayar `day_boundary=utc` → 00:00 UTC = 03:00 TSİ) bu yana kapanan işlemlerden hesaplanıyor. Yani değerler yeni günde zaten sıfırlanıyor, ama **gün sonunda hiçbir yere kaydedilmiyor**.
- Geçmiş günler yalnızca `trades` tablosundan yeniden hesaplanabiliyor. Yüzen PnL, gün içi en kötü/en iyi seviye ve devre kesicinin tetiklendiği saat kayboluyor.

**Çözüm:**
1. **Yeni tablo `daily_pnl`** (SQLite, `db_manager._init_sqlite`):

   | Grup | Alanlar |
   |---|---|
   | Kimlik | `day` (YYYY-MM-DD, PK), `day_boundary`, `day_start_utc`, `day_end_utc` |
   | Kapanan işlemler | `realized_profit`, `realized_loss`, `realized_net`, `win_count`, `loss_count`, `zero_count`, `trades_closed`, `trades_opened` |
   | Bakiye | `start_balance`, `end_balance`, `unrealized_at_close`, `equity_at_close`, `open_positions_at_close` |
   | Gün içi | `intraday_min_net`, `intraday_max_net` (yüzen dahil), `breaker_triggered`, `breaker_triggered_at`, `loss_limit_usd` |
   | Dağılım | `by_symbol` (JSON: sembol → işlem/kâr/zarar), `by_exit_reason` (JSON) |
   | Durum | `finalized` (0/1), `backfilled` (0/1), `updated_at` |

2. **Canlı satır:** 2 sn'lik döngüde dakikada bir bugünün satırı upsert edilir (`finalized=0`). Gün içi en kötü/en iyi net ve devre kesicinin ilk tetiklenme saati burada izlenir.
3. **Gün devri:** Döngü `compute_day_start` değerinin değiştiğini görünce önceki günün satırını `trades` tablosundan kesin olarak yeniden hesaplar, gün içi alanları korur ve `finalized=1` yapar. Bugünün satırı sıfırdan açılır; kartlar ve devre kesici yeni günde 0'dan başlar.
4. **Açılışta telafi:** Sunucu kapalıyken gün değiştiyse, açılışta kesinleşmemiş geçmiş satırlar kesinleştirilir. `trades` tablosunda olup `daily_pnl`'de olmayan günler (24.11, 25.11) `backfilled=1` ile doldurulur; bu günlerde gün içi alanlar boş kalır.
5. **Kalıcılık kuralı:** Kesinleşmiş satırlar silinmez; kasa sıfırlama (`reset_wallet`) da silmez. Silme ancak ayrı ve açık bir yönetici işlemiyle yapılabilir (bu planda yok).
6. **API:**
   - `GET /api/v1/daily-stats?from=YYYY-MM-DD&to=YYYY-MM-DD` → günlük satırlar
   - `GET /api/v1/daily-stats/today` → canlı satır
   - Arayüz bu planda yok; veri ileride raporlama ve strateji analizi için kullanılacak.
7. `get_operations_summary` günlük değerleri `_daily_totals`'tan hesaplamaya devam eder (tek gerçek kaynak `trades`). `daily_pnl` bir anlık görüntü ve arşivdir.

**Testler** (`tests/test_daily_pnl.py`):
- `test_new_day_resets_daily_cards` (dünkü zarar bugünkü kartlara yansımaz)
- `test_rollover_finalizes_previous_day`
- `test_intraday_min_max_tracked`
- `test_breaker_trigger_time_recorded_once`
- `test_backfill_missing_days_from_trades`
- `test_startup_finalizes_stale_rows`
- `test_wallet_reset_keeps_daily_history`
- `test_daily_stats_api_range`
- `test_day_boundary_respected` (utc / broker / tsi)

**Kabul:** Gün devrinden sonra kartlar 0 gösterir ve önceki günün satırı `finalized=1` olarak `daily_pnl`'de bulunur. 24.11 ve 25.11 geçmişten doldurulmuş olur.

---

## Dağıtım ve doğrulama
1. Tüm testler yeşil (beklenen: 131 + yaklaşık 44 yeni). Ardından canlı DB sayımları ve `app_settings.json` testten önceki haliyle karşılaştırılır.
2. `ps aux | grep [u]vicorn` → PID kill; `run_server.sh` yaklaşık 3 sn içinde yeniden başlatır.
3. Doğrulama:
   - `/operations/summary`
   - `/autopilot/scan-now` (`trades_blocked` gerekçeleri görünür)
   - `/news/status` (olay > 0, `stale=false`)
   - `/screener/radar` (`drift_atr`, `feed_stale`)
   - Strateji sayfasında haber rozeti
   - `/daily-stats?from=2026-11-24` (24.11 ve 25.11 doldurulmuş, bugün canlı satır)
4. Bekleme süresi 15 dk olarak ayarlanır (K-A3); ayarlar dosyası düzeltilir (K-A1).
5. Vault:
   - `Islem_Analizi_2026-11-25` durumu `cozuldu`
   - `Haber_Kalkani_ve_Swap_Yonetimi`, `SMC_Algoritmik_Motor`, `Risk_ve_Yurutme_Motoru` güncellenir
   - Test raporu güncellenir
   - Yeni not: `Acil_Duzeltmeler_2026-11-26.md`

**Geri alma:** Her madde ayrı commit olduğu için `git revert <sha>` ve servis yeniden başlatma yeterli.

## Sonraki fazlar (bu planın kapsamı dışında)
- **Bölge-çapalı giriş kapısının tamamı:** yapısal SL (uzak kenar + 0,25 ATR), 0,5–2 ATR risk bandı, hedef engeli, dolar risk tavanı, XAU lotu.
- **Skor v2**, killzone ve günlük işlem tavanı; Bilgi Bankası "Skorlama Modeli" bölümü ve sürüm geçmişi.
- **UI:** Bilgi Bankası iki kolon (sol akordiyon kartlar, sağ haber akışı); pipeline'ın gerçek akışı göstermesi.
- **Strateji Laboratuvarı:** gerçek veri, rastgele taban.

## Açık kararlar
| # | Karar | Önerim |
|---|---|---|
| K-A1 | `app_settings.json` risk 0.015 → 0.01 geri alınsın mı | Evet |
| K-A2 | Bayat veri eşiği / mum gecikme toleransı | 0,25 ATR / 3 dk |
| K-A3 | Bekleme süresi | 15 dk |
| K-A5 | Takvim 26 saatten eskiyse | Yeni işlem açılmaz |
| K-A7 | Bölge başına tek işlem (TP olsa da) | Evet |
| K-A8 | #82 kaydı | Dokunulmaz |
| K-A9 | Gün sınırı (günlük sıfırlama saati) | Seçenekler: **UTC 00:00 = 03:00 TSİ** (şu anki), broker günü 22:00 UTC = 01:00 TSİ, ya da yeni `tsi` seçeneği 21:00 UTC = 00:00 TSİ. Öneri: TSİ gece yarısı (00:00) |
| K-A10 | Geçmiş günlerin (24–25.11) doldurulması | Evet (`backfilled=1`) |
