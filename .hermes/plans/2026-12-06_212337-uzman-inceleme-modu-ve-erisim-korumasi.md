# Kullanıcı Girişi, Sayfa Yetkisi, Kokpit Ayrımı ve Fiyat Güvenliği — Plan rev 3

- tarih: 2026-12-06 (rev 1 21:23 UTC → rev 2 → rev 2.1 → rev 2.2 → **rev 3** 22:10 UTC)
- durum: Faz A uygulandı (06.12, `2666a8e`, 669 passed, canlı); Faz 0 ve sonrası onay bekliyor
- ilke: **minimum yük, arka planda yeni döngü yok, karar zincirine dokunma, her faz tek başına geri alınabilir**
- dokunulmayacak: `sweep_reversal.py`, `screener_engine` puanlama, `AutopilotEngine` giriş kapıları ve `evaluate_exit` kuralı, `calculate_trade_metrics`, Backtest motoru, WS tick akışı (`biquote_ws.py` ping/alias)

## Rev 3.1 (bağlı plan: `2026-12-06_222337-kokpit-analizler-kaldirma-ve-ayarlar-alt-sayfalar.md`)
- Faz 4 ayrı `#tab-users` sekmesi **açılmaz**; içerik **Ayarlar → Admin** alt sayfasına gider. Uzmanın kendi şifre/oturum ekranı **Ayarlar → Kullanıcı**.
- Yetki: Ayarlar sekmesi her giriş yapana görünür; uzman yalnız `Kullanıcı` sayfasını görür. `Sistem`, `Admin`, `/api/v1/settings*`, `/api/v1/admin/*` yalnız admin.
- `cockpit.analytics` sayfa anahtarı ve `/cockpit/analytics` kaldırılır (Kokpit Analizler bölümü silinir).

## Rev 3 değişiklikleri
1. **Yeni bulgu (B9, simülasyonla kanıtlandı):** ortak sembol yalnız ekranı değil, belirli koşulda **açık pozisyonun fiyatını** da bozabilir → yeni **Faz A (Fiyat güvenliği)**, ilk sıraya alındı.
2. K7 kapandı: konum veritabanı kurulacak (DB-IP Lite City, yerel, mmap).
3. K8 kapandı: eşzamanlı oturumda **uyarı yok**; admin `Kullanıcılar` sekmesinden aktif oturumları ve IP/cihazları takip eder.
4. Tüm fazlar yük açısından yeniden tasarlandı (Bölüm 4). Kokpit ayrımı arka plan yükünü **azaltacak** şekilde kuruldu.
5. Faz numaraları: A, 0, 1, 2, B, 3, 4, 5.

## 1. Mevcut durum (canlıda ölçüldü)

| # | Bulgu | Kanıt |
|---|---|---|
| B1 | Kimlik doğrulama yok; `/ws` herkese açık | `src/api/*.py`; `main.py:335` |
| B2 | Port 8000 Traefik'i atlayıp internete açık | `http://43.131.47.253:8000/api/v1/health` → 200 |
| B3 | Sunucu durumunu değiştiren 27 uç şifresiz | `routes.py` 21, `bt_routes.py` 5, `signals_routes.py` 1 |
| B4 | Strateji parametreleri ve BT arşivi açık | `/strategy/pipeline` 17 KB, `/bt/runs` 336 KB |
| B5 | CORS her kaynağa açık, kimlik bilgisiyle | `main.py:310-316` |
| B6 | Tek ortak `primary_symbol`; GET `/market/state?symbol=X` bile değiştirir | `routes.py:526-555` |
| B7 | WS her olayı herkese yayınlar | `websocket_hub.py:27-39` |
| B8 | Tek `ui/index.html` tüm sekmeleri içerir | 7 sekme, 42 `fetch` |
| **B9** | **Yarış: sembol değişimi REST fiyat beklerken olursa eski sembolün fiyatı yeni sembolün `fast_current_price`'ı olur; `get_realtime_price` bunu 2. katmanda döndürür** | aşağıda |

### B9 ayrıntısı (`/opt/data/cache/scratch/probe_price_race.py`, salt-okunur simülasyon)
- `update_fast_quote` (`live_feed.py:341-370`) REST beklerken (`await to_thread`) `primary_symbol` XAUUSD→EURUSD değişir; dönen XAUUSD fiyatı (2650) `fast_current_price`'a yazılır ve yeni sembolün son mumuna işlenir.
- `get_realtime_price("EURUSD", allow_cache=False)` (`autopilot_engine.py:621-623`) → **2650.0**; `evaluate_exit("SELL", SL 1.0600, …)` → **`SL_HIT` @ 2650**.
- Koşullar: o sembolde WS tick'i 15 sn'den eski (hafta sonu, kopuk/sessiz soket) + o anda biri Kokpit'te sembol değiştirir. Swing işlemler hafta sonunu açık geçirir (medyan tutuş 38 sa) → koşul gerçekçi; kullanıcı sayısı arttıkça olasılık artar.
- `allow_cache=False` yalnız 4. katmanı kapatır; 2. katman **karar amaçlı çağrılarda da** açıktır. Etkilenen çağrılar: SL/TP yönetimi (`:1366`), açık PnL (`:647`), elle kapatma (`:797`), giriş kapısı canlı fiyatı (`:828` → büyük sapmada `FEED_DRIFT` ile engeller, güvenli yönde), sinyal ömrü (`:1241` → sinyali yanlışlıkla düşürebilir), `routes.py:301/394`.
- `update_all_timeframes` (`live_feed.py:376`) döngü içinde `self.primary_symbol`'ü her TF'de yeniden okur → değişim anında H4 bir sembolden, H1 başka sembolden gelebilir (karışık grafik).

### Ortak sembolün etkilediği diğer okumalar
| Okuma | Etki | Karar zincirine etkisi |
|---|---|---|
| Kokpit grafik, FVG/OB, rejim | Başkasının sembolüne atlar / boş kalır | Yok (görüntü) |
| Kokpit → Analizler, rejim alanı | Yalnız seçili sembol eşleşirse dolu (`cockpit_analytics.py:88,309`) | Yok |
| Sinyaller → Canlı grafik barları | Bellekteki barlar yalnız sembol eşleşirse (`signals_view_service.py:447,661`) | Yok |
| `/feed/status`, `/news/status` varsayılan sembolü, `/health` | Son seçilen sembolü gösterir | Yok |
| Tarama, puanlama, giriş kararı (`screener_engine`) | **Etkilenmez** (kendi bar önbelleği + WS) | Yok |
| Fiyat 2. katmanı (B9) | Yanlış sembol fiyatı | **Var: SL/TP, PnL, elle kapatma, sinyal ömrü** |

## 2. Yazma uçları (hepsi admin)

| Grup | Uçlar |
|---|---|
| Acil / kasa | `control/panic_close`, `operations/wallet/reset`, `operations/wallet/config` |
| Otopilot | `autopilot/toggle`, `control/pause`, `control/resume`, `autopilot/scan-now` |
| İşlem | `positions/{id}/close`, `signals/{id}/execute`, `signals/{id}/dismiss` |
| Risk / kalkan | `operations/circuit-breaker` (PUT), `…/override-today`, `operations/market-calendar` (PUT), `signals/lifecycle/config` (PUT) |
| Strateji | `strategy/watchlist`, `…/add`, `…/remove`, `market/chart-config` (PUT) |
| Ayarlar | `settings` (PUT), `settings/test` |
| Backtest | `bt/experiments` (POST), `bt/base-run`, `bt/experiments/{code}/run`, `…/holdout`, `bt/live-flags/{flag}`, `signals-view/bt/…/context-summary/analyze` |
| Görünüm | `market/symbol` (POST) → Faz B'de durum değiştirmeyen uyumluluk ucu |
| Ağır okuma | `/screener/radar?scan_now=true` → uzmanda `scan_now` yok sayılır |

Kural: **varsayılan kapalı.** Sınıflanmamış yeni uç testi kırar (`test_every_route_is_classified`).

## 3. Hedef mimari

```
İnternet ─► Traefik (TLS, tek giriş) ─► FastAPI (tek süreç)
                                         ├─ /login, /logout
                                         ├─ AuthGate (saf ASGI, istek başına: 1 HMAC + RAM sözlük)
                                         │    admin → her şey · uzman → izinli sayfaların GET uçları
                                         ├─ /api/v1/market/state?symbol=X → SymbolViewCache (istek güdümlü)
                                         └─ /ws → olaylar sayfa iznine göre süzülür
```

### Verilebilir sayfalar
| Anahtar | Sayfa | Not |
|---|---|---|
| `cockpit` | Canlı Kokpit | parite geçişi serbest (izleme listesi) |
| `cockpit.analytics` | Kokpit → Analizler | |
| `operations` | İşlemler | kasa/PnL görünür; kenar çubuğu kasa kartı da bu izinle |
| `signals` | Sinyaller → Canlı + Geçmiş | |
| `signals.backtest` | Sinyaller → Backtest | ⚠ strateji bilgisi |
| `strategy` | Strateji | ⚠ strateji bilgisi |
| `knowledge` | SMC Bilgi Bankası | |
| `btlab` | Backtest Lab (görüntüleme) | ⚠ strateji bilgisi |
| — | Ayarlar, Kullanıcılar | verilemez |

Sayfa → API haritası `src/security/permissions.py`'de tek tabloda (uygulamada sekmelerin `fetch` listesiyle testle eşlenir).
WS olay → sayfa: `market_tick` (cockpit|signals), `radar_tick` (cockpit), `positions_tick` (cockpit|operations), `signals_tick` (signals|operations), `audit_event` (operations), `bt_job_progress` (btlab).

## 4. Yük ve performans tasarımı

| Bileşen | Yöntem | Ek yük |
|---|---|---|
| Oturum doğrulama | İmzalı çerez (stdlib HMAC); kullanıcı kaydı RAM'de 5 sn | istek başına µs düzeyi, DB okuma yok |
| Middleware | Saf ASGI (Starlette `BaseHTTPMiddleware` değil: WS/stream'i bozmaz, ek görev açmaz) | ~0 |
| Şifre | `hashlib.scrypt` yalnız girişte | girişte ~50 ms |
| Erişim kaydı | Yalnız giriş, sayfa (sekme) açılışı, 403/429; RAM kuyruğu, mevcut dakikalık defter döngüsünde toplu INSERT | dakikada 1 yazma |
| Oturum `last_seen` | RAM'de, dakikada bir toplu yazma | dakikada 1 yazma |
| Konum | DB-IP Lite City `.mmdb`, `MODE_MMAP`, **yalnız girişte** sorgu | RAM ~0, disk ~130 MB (11 GB boş) |
| WS süzme | Bağlantı başına izinli olay kümesi; `broadcast` içinde tek küme kontrolü | ~0 |
| Ayrı DB | `data/auth.db` (WAL) | canlı `sinyalci.db` kilitlerinden bağımsız |
| Kokpit görünümü | İstek güdümlü sembol önbelleği; **30 sn'lik koşulsuz arka plan bar yenilemesi kaldırılır** | ölçüm: sembol başına ~0,15–0,24 sn, CPU 0,05–0,11 sn; kimse bakmıyorsa **0** |
| Yeni arka plan döngüsü | Yok | — |
| Yeni bağımlılık | Yalnız `maxminddb` (onaylı) | — |

Bilinçli olarak **yapılmayacaklar:** `uvicorn --workers >1` (RAM önbellekleri bölünür), Redis/harici oturum deposu, JWT kütüphanesi, istek başına DB yazımı, dış GeoIP API'si, karar/çıkış koduna mantık değişikliği.

## 5. Fazlar

### Faz A — Fiyat güvenliği (B9) · ~1 saat · ilk sıra, tek başına yayın
Davranış değişikliği yok; yalnız yanlış sembol fiyatının sızması engellenir.
- `LiveMarketEngine`: `fast_current_price` yanında `fast_price_symbol`; `update_fast_quote` ve `update_all_timeframes` başta sembolü yerel değişkene alır, `await` sonrası `self.primary_symbol` değişmişse sonucu **atar** (bar/fiyat yazmaz).
- `get_realtime_price` 2. katman: yalnız `fast_price_symbol == sym` ise kullanılır (alias normalize). Diğer katmanlar aynen.
- Testler (`tests/test_price_symbol_guard.py`): `test_symbol_switch_during_rest_quote_discards_price` (scratch simülasyonunun test hali, bugün RED), `test_symbol_switch_during_bar_refresh_discards_bars`, `test_layer2_requires_symbol_tag`, `test_layer2_still_used_when_symbol_matches`, `test_manage_positions_no_false_sl_on_switch`.
- Kabul: tam paket yeşil; canlıda `/positions` ve `/operations/summary` önce/sonra aynı.

### Faz 0 — Acil kapı · ~15 dk · kod yok · Coolify erişimi gerekir
- Port 8000'in dış yayını kapatılır; Traefik iç ağdan erişir. Faz 1 yayınlanana kadar Traefik BasicAuth.
- Doğrulama: `:8000` dışarıdan kapalı; `https://fvg…/` → 401.

### Faz 1 — Giriş, oturum, giriş kaydı · ~3 saat
- `src/security/auth.py`: scrypt hash, HMAC imzalı oturum çerezi (`HttpOnly; Secure; SameSite=Strict`, 12 sa), `SINYALCI_SESSION_SECRET` (üretimde yoksa açılış hatası).
- `src/security/users.py` + `data/auth.db`: `users (id, username, pw_hash, role, display_name, pages, active, session_version, created_at, last_login)`, `sessions (id, user_id, created_at, last_seen, ip, device, os, browser, country, city, revoked)`, `login_events (ts, username_tried, user_id, success, ip, user_agent, device, os, browser, country, city)`, `access_log (ts, user_id, event, path, status)`.
- `src/security/client_info.py`: gerçek IP (yalnız Traefik iç ağından `10.0.0.0/8` gelen `X-Forwarded-For`'a güvenilir), User-Agent çözümü (stdlib regex), konum (`maxminddb`, mmap).
- `scripts/geoip_update.py`: DB-IP Lite City aylık indirme (atomik değiştirme). Kayıt yoksa konum "bilinmiyor" (giriş yine çalışır).
- `src/api/auth_routes.py`: `GET/POST /login`, `POST /logout`, `GET /api/v1/me`, `POST /api/v1/me/password`. 5 hatalı deneme → 10 dk kilit. Giriş sayfasında KVKK notu.
- `scripts/users.py add-admin <ad>` (şifre ekrana basılmaz).
- CORS: yalnız `https://fvg.atolyehanem.com`.
- Saklama: `login_events`/`sessions` 90 gün, `access_log` 30 gün (mevcut `prune_audit_events` çağrısının yanına).
- Testler: `conftest.py` → `SINYALCI_AUTH_MODE=off` + `SINYALCI_AUTH_DB` tmp (mevcut ~651 test aynen); yeni testler `@pytest.mark.auth`.

### Faz 2 — Yetki katmanı · ~3 saat
- `permissions.py`: `PAGES`, `PAGE_API_MAP`, `ADMIN_ONLY`, `PUBLIC`.
- `AuthGate` (saf ASGI): anonim → `/login` / 401; admin → geç; uzman → GET + izinli sayfa, değilse 403.
- `/ws`: el sıkışmada çerez; oturumsuz → 4401; bağlantıya `allowed_events`.
- `/screener/radar`: uzmanda `scan_now` yok sayılır.
- Hız sınırı: uzman `/api` için 120 istek/dk (RAM kayan pencere) → 429.
- `session_version` artınca (pasifleştirme, şifre sıfırlama, "oturumları kapat") eski çerezler geçersiz.

### Faz B — Kokpit'i kişiye özel yap · ~3 saat · ayrı yayın
- `src/ingestion/symbol_views.py`: `update_all_timeframes` gövdesinin saf hali → `SymbolView`; `build_market_state(view, tf, …)` bugünkü `get_market_state` ile **aynı şema**.
- `SymbolViewCache`: istek güdümlü; 30 sn tazelik; sembol başına tek uçuş kilidi (10 kişi aynı pariteye bakarsa 1 hesap); en fazla izleme listesi + 2 sembol (LRU); sembol başına HMM, yalnız yeni H1 mumunda `to_thread` fit; DXY barları ortak 60 sn.
- `/market/state?symbol=X`: önbellekten; `primary_symbol`'e dokunmaz. Uzmanda sembol izleme listesinde olmalı (değilse 422).
- `primary_symbol` çalışma sırasında **hiç değişmez** (açılış varsayılanı) → B9'un kökü kapanır.
- `background_market_ticker` içindeki koşulsuz 30 sn `update_all_timeframes` kaldırılır (yalnız görüntü verisiydi; karar yolu kullanmıyor — kodda doğrulandı) → **kimse bakmıyorsa REST ve CPU yükü düşer**. 2 sn fiyat yedeği (`update_fast_quote`) aynen kalır.
- `cockpit_analytics` ve `signals_view_service` bellek barlarını `primary_symbol` eşleşmesi yerine önbellekten alır (yoksa bugünkü yedekler: screener `last_bars`, parquet).
- UI: `selectSymbol` içindeki `POST /market/symbol` satırı kaldırılır (canlı mum zaten `market_tick` ile her izleme sembolüne geliyor).
- Testler (`tests/test_symbol_views.py`): `test_view_state_matches_legacy_engine_state` (aynı sahte barlarla alan alan eşit), `test_two_symbols_do_not_overwrite_each_other`, `test_market_state_does_not_change_primary_symbol`, `test_cache_fresh_within_30s_no_refetch`, `test_single_flight_concurrent_requests`, `test_lru_cap`, `test_hmm_refit_only_on_new_h1_bar`, `test_no_view_refresh_without_requests`, `test_expert_symbol_outside_watchlist_422`, `test_select_symbol_no_post_market_symbol`; mevcut `test_live_feed*.py`, `test_fast_tick_and_cache.py`, `ui_chart_stability.test.cjs` aynen yeşil.
- Kabul: iki tarayıcı (admin XAUUSD, uzman EURUSD) 5 dk; her 10 sn `#chart-title` + son mum kendi paritesinde (CDP); `/operations/summary` ve otopilot taraması önce/sonra aynı; boşta 10 dk Biquote REST sayısı önce/sonra (azalma beklenir).

### Faz 3 — Arayüz · ~2 saat
- `startApp()` başında `/api/v1/me` → `window.currentUser`; nav/alt sekmeler izne göre; `switchTab` izinsiz sekmeye geçmez.
- Yazma düğmeleri `data-admin-only` → uzmanda gizli. Başlıkta kullanıcı adı + `Çıkış`.
- Mantık `ui/auth/auth_ui.js`'de; `ui/index.html`'e çapa metinleriyle küçük hunk'lar.
- Sekme açılışı `access_log`'a tek olay (polling'ler kaydedilmez).

### Faz 4 — Admin: `Kullanıcılar` sekmesi · ~3 saat
- `#tab-users` (`tab-knowledge`'dan sonra), `ui/users/users_admin.js`.
- Liste: ad, kullanıcı adı, aktif, son giriş (zaman · IP · cihaz · şehir/ülke "yaklaşık"), **aktif oturum sayısı**, izinli sayfalar.
- Detay: sayfa izinleri (⚠ uyarılı), aktif oturumlar (IP, cihaz, konum, son görülme, "bu oturumu kapat"), son 50 giriş (başarısızlar dahil), son 50 sayfa erişimi.
- İşlemler: ekle, izin değiştir, pasifleştir, şifre sıfırla, sil, tüm oturumları kapat. Admin rolü yalnız terminalden.
- Eşzamanlı oturum için uyarı/rozet **yok** (K8); bilgi yalnız listede ve detayda.
- API: `GET/POST /api/v1/admin/users`, `PUT/DELETE /api/v1/admin/users/{id}`, `POST …/{id}/reset-password`, `POST …/{id}/revoke-sessions`, `POST /api/v1/admin/sessions/{sid}/revoke`, `GET …/{id}/logins`, `GET …/{id}/access`.

### Faz 5 — Vault, test raporu, yayın · ~1 saat
- Vault: `01_Mimari/Iletisim_ve_Port_Haritasi.md`, yeni `04_Gelisme_ve_Hafiza/Kullanici_Yetki_ve_Fiyat_Guvenligi_<tarih>.md`, `Uygulama_Fazi_ve_Test_Raporu.md`, `00_Index.md`.
- Yayın: secret env → `geoip_update.py` → `add-admin` → uvicorn PID ile yeniden başlat → Bölüm 7.

## 6. TDD testleri (Faz A ve B yukarıda)

| Dosya | Testler |
|---|---|
| `tests/security/test_auth.py` | `test_password_hash_roundtrip`, `test_wrong_password_rejected`, `test_session_tamper_rejected`, `test_session_expired_rejected`, `test_session_invalid_after_version_bump`, `test_missing_secret_fails_startup`, `test_login_lockout_after_5_failures` |
| `tests/security/test_client_info.py` | `test_client_ip_trusts_only_proxy`, `test_spoofed_xff_ignored`, `test_ua_parse_device`, `test_geo_lookup_offline_db`, `test_geo_missing_db_unknown` |
| `tests/security/test_permissions.py` | `test_every_route_is_classified`, `test_every_write_route_admin_only`, `test_page_api_map_matches_ui_fetches` |
| `tests/security/test_gate.py` | `test_anonymous_api_401`, `test_anonymous_page_redirects_login`, `test_health_public`, `test_admin_full_access`, `test_expert_allowed_page_200`, `test_expert_denied_page_403`, `test_expert_any_write_403` (27 uç parametrik), `test_expert_cockpit_symbol_switch_allowed_in_watchlist`, `test_expert_scan_now_ignored`, `test_settings_never_grantable`, `test_cors_foreign_origin_blocked`, `test_rate_limit_429`, `test_gate_no_db_read_per_request` |
| `tests/security/test_ws_filter.py` | `test_ws_rejects_anonymous`, `test_ws_events_filtered_by_pages`, `test_admin_receives_all_events` |
| `tests/security/test_admin_users_api.py` | `test_create_user_and_login`, `test_update_pages_takes_effect`, `test_disable_user_kills_session`, `test_reset_password`, `test_revoke_single_session`, `test_concurrent_sessions_listed`, `test_failed_login_logged`, `test_expert_cannot_call_admin_api`, `test_cannot_grant_admin_via_api`, `test_retention_prune` |
| `tests/test_ui_auth.py` | `test_admin_only_buttons_marked`, `test_tab_users_after_knowledge`, `test_div_balance`, `node --check ui/auth/*.js ui/users/*.js` |

Taban: başlamadan tam paket (~651 pytest + Node); her faz sonunda taban + yeni testler yeşil.

## 7. Kabul ölçütleri (canlıda)
1. Faz A: yarış testi yeşil; açık pozisyonlar ve PnL önce/sonra aynı.
2. Anonim: `/`, `/api/v1/*` (health hariç), `/ws` kapalı; `:8000` dışarıdan kapalı.
3. Uzman (örn. `cockpit` + `signals`): yalnız bu sekmeler; `/strategy/pipeline`, `/bt/runs`, `/settings` → 403; 27 yazma ucu → 403; yazma düğmeleri görünmez; Kokpit'te parite geçişi admin'i etkilemez.
4. Admin: panel ve WS bugünkü gibi; otopilot, SL/TP yönetimi, tarama kesintisiz.
5. `Kullanıcılar`: giriş IP/cihaz/konum, aktif oturumlar, oturum kapatma çalışır.
6. Yük: boşta 10 dk CPU ve Biquote REST sayısı önce/sonra (artış yok, Faz B sonrası azalma beklenir); istek başına gecikme farkı < 1 ms (`/api/v1/positions` 100 istek ortalaması).
7. Masaüstü + 390 px ekran görüntüsü (admin ve uzman), `Runtime.exceptionThrown` yok.

## 8. Kararlar

| # | Karar | Durum |
|---|---|---|
| K1 | Kullanıcı adı + şifre | ✅ |
| K2 | Ayarlar hiçbir uzmana verilemez | önerilen (varsayılan) |
| K3 | Uzman Kokpit'te parite değiştirir | ✅ (Faz B) |
| K4 | Admin rolü yalnız terminalden | önerilen (varsayılan) |
| K5 | Kasa kartı yalnız `operations` izniyle | önerilen (varsayılan) |
| K6 | Faz 0 hemen | **bekliyor** (Coolify erişimi) |
| K7 | Konum: DB-IP Lite City + `maxminddb` | ✅ |
| K8 | Eşzamanlı oturum: uyarı yok, admin takip eder | ✅ |
| K9 | Bekleyen 15 dosya önce commit edilsin mi | **bekliyor** |

## 9. Uygulama sırası ve efor

| Sıra | Faz | Efor | Yayın |
|---|---|---|---|
| 1 | A — Fiyat güvenliği | ~1 sa | tek başına |
| 2 | 0 — Port + BasicAuth | 15 dk | Coolify |
| 3 | 1 — Giriş + kayıt | ~3 sa | 2 ile birlikte |
| 4 | 2 — Yetki | ~3 sa | |
| 5 | B — Kokpit ayrımı | ~3 sa | tek başına |
| 6 | 3 — Arayüz | ~2 sa | 4 ile birlikte |
| 7 | 4 — Kullanıcılar sekmesi | ~3 sa | |
| 8 | 5 — Vault + yayın | ~1 sa | |

Toplam ~16 saat. Faz başına bir commit; her biri test yeşil. Geri dönüş: Faz A/B `git revert`; auth `SINYALCI_AUTH_MODE=off` (yalnız acil durum, Faz 0 BasicAuth'u arkada tutarak).

## 10. Sonraki fazlar (kapsam dışı)
- İzinli sayfalarda hassas alanları uzmandan gizleme (puan kırılımı, ATR bandı, `exp_cfg`).
- Ekranda uzman adıyla silik filigran.
- Uzman yorum/etiket kutusu + admin özeti.
- Açık işlemleri uzmana gecikmeli gösterme.
