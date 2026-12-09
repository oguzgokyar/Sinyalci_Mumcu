---
title: Uzman Erişimi — Giriş, Rol ve Sayfa İzinleri (Faz 1–4)
created: 2026-12-07
type: feature
tags: [guvenlik, auth, yetki, uzman-paylasim, kvkk]
---

# Uzman Erişimi — Giriş, Rol ve Sayfa İzinleri (Faz 1–4)

- durum:: canli
- tarih:: 2026-12-07
- katman:: api + ui + security
- commit:: d354317
- toplam_test:: 703_passed
- node_test:: 41_passed
- canli_dogrulama:: 81/81 (yerel + https), CDP admin/uzman 1440+390, 0 JS hatası
- plan:: `.hermes/plans/2026-12-06_212337-uzman-inceleme-modu-ve-erisim-korumasi.md`

## Ne yapıldı
Panel artık **kullanıcı adı + şifre** ile açılır. İki rol var:
- **Admin:** her şey (tüm sayfalar + 27+ yazma ucu: panic_close, kasa, otopilot, ayarlar, backtest başlatma, sinyal uygula/reddet, izleme listesi…).
- **Uzman:** yalnız **görüntüler**; hangi sayfaları göreceğini admin Ayarlar → Admin'den seçer. Hiçbir yazma ucu açılmaz (sunucu 403).

Uzmana verilebilen sayfalar (`src/security/permissions.py` `PAGES`): Canlı Kokpit, İşlemler, Sinyaller (Canlı+Geçmiş), Sinyaller → Backtest ⚠, Strateji ⚠, SMC Bilgi Bankası, Backtest Lab ⚠ (⚠ = strateji ayrıntısı içerir).
Sağ kenar çubuğu (kasa + parite kartları) her sekmede, Ayarlar dahil, herkese görünür.

## Mimari (minimum yük)
| Parça | Dosya | Maliyet |
|---|---|---|
| Şifre | `src/security/auth.py` scrypt (n=2^14) | yalnız girişte ~50 ms |
| Oturum | HMAC-SHA256 imzalı çerez `sinyalci_session` (HttpOnly, SameSite=Strict, https'te Secure, 12 sa) | istek başına 1 HMAC |
| Kullanıcı/oturum kontrolü | `UserStore.session_user` 5 sn RAM önbellek | istek başına DB yok |
| Kapı | `src/security/gate.py` saf ASGI `AuthGate`, **varsayılan kapalı** | ~µs |
| WS | `/ws` oturumsuz 4401 ile kapanır; `WebSocketHub` bağlantı başına izinli olay kümesi | gönderimde 1 küme sorgusu |
| Kayıtlar | `data/auth.db` (ayrı SQLite): `users`, `sessions`, `login_events`, `access_log` | erişim/son görülme RAM kuyruğu → dakikalık defter döngüsünde toplu yazım (`_flush_auth_store`), günde 1 budama (giriş 90 g, erişim 30 g) |
| Konum | `data/geoip/dbip-city-lite.mmdb` (DB-IP Lite 2026-12, CC BY 4.0) + `maxminddb` mmap | yalnız girişte; IP dışarı gönderilmez |
| Gerçek IP | `client_info.client_ip`: `X-Forwarded-For` yalnız güvenilir proxy'den (10/8, 172.16/12, 192.168/16, 127/8) | — |

Yeni arka plan döngüsü, Redis veya dış servis **yok**. Karar zinciri, `AutopilotEngine`, `calculate_trade_metrics`, WS tick akışı **değişmedi**.

## Kurallar (sunucu tarafında)
- Herkese açık: `/login`, `/logout`, `/api/v1/auth/login`, `/static/auth/*`, `/api/v1/health` (girişsiz yalnız `{"status":"ok"}`).
- Girişsiz: `/api/*` → 401, sayfa → 303 `/login`. `/static/*` (strateji JS'i dahil) de girişe bağlı.
- Uzman GET: `COMMON_GET` (kabuk, me, izleme listesi, grafik ayarı, haber rozeti, kasa özeti, radar, pozisyonlar) + izinli sayfaların `PAGE_API_MAP` önekleri. `ADMIN_ONLY_PREFIX` (`/settings`, `/admin/`, `/logs/export`, `/docs`, `/openapi.json`) her zaman kapalı.
- Uzman yazma: yalnız kendi hesabı (`/auth/logout`, `/me/password`, `/me/sessions/*`, `/me/page-open`).
- `strategy` izni yalnız `/strategy/pipeline` açar (07.12); zincir ayar okumaları Ayarlar → Strateji'de ve uzmana kapalı (`/operations/market-calendar` yalnız admin).
- Uzman `screener/radar?scan_now=` parametresi atılır (ağır tarama tetiklenemez). Uzman API limiti 240 istek/dk → 429.
- Kokpit parite değişimi uzmanda `POST /market/symbol` yerine `GET /market/state?symbol=` ile (Faz A fiyat koruması geçerli).
- 5 hatalı şifre → 10 dk kilit; hata mesajı kullanıcı var/yok ayırt etmez.
- Şifre değişimi / pasifleştirme → `session_version` artar, tüm oturumlar düşer. Son aktif admin silinemez/pasifleştirilemez.
- CORS `*` kaldırıldı → `SINYALCI_CORS_ORIGINS` (varsayılan `https://fvg.atolyehanem.com`).
- Acil geri dönüş: `SINYALCI_AUTH_MODE=off` (testler de bunu kullanır; `tests/conftest.py`).

## Arayüz
- `ui/auth/login.html` + `login.js`: giriş sayfası (KVKK notu: IP/cihaz/konum kaydı, 90 gün).
- `ui/auth/session.js`: `/api/v1/me` → `body.role-expert` sınıfı + CSS ile yazma düğmeleri gizlenir, izinsiz sekmeler gizlenir, `switchTab` sarmalanır (sayfa açılışı kaydı), 401'de girişe yönlendirme, başlıkta kullanıcı rozeti + Çıkış (işlem düğmelerinden ayırıcıyla ayrık). Uzmanda "Uygulama & API Ayarları" → "Hesabım".
- `ui/settings/account_pages.js`: **Kullanıcı** (profil: kullanıcı adı, ad — "Görebildiği" satırı kaldırıldı, "Rol", "Aktif oturumlarım" ve "Giriş geçmişim" yalnız admin'e gösterilir; şifre değiştir) ve **Admin** (uzman ekle + otomatik şifre, sayfa izin kutuları, şifre sıfırla, oturumları kapat, pasifleştir/sil, kullanıcı bazlı oturum/giriş/erişim kayıtları, son 50 giriş: zaman TSİ · IP · ülke/şehir · cihaz/OS/tarayıcı).
- `settings_shell.js`: `SETTINGS_ALLOWED_PAGES` ile uzman yalnız Kullanıcı sayfasını görür.

## Operasyon
- Kullanıcı yönetimi (kabuk): `PYTHONPATH=. .venv/bin/python scripts/auth_users.py list|create|reset|pages --username … [--role admin] [--pages cockpit,signals] --out <0600 json>` — şifre ekrana basılmaz.
- `data/auth.db`, `data/auth_secret` (0600, oturum imza anahtarı), `data/geoip/` git dışı (`data/`).
- İlk hesaplar 07.12: `admin` (admin), `uzman1` (Kokpit, İşlemler, Sinyaller, SMC Bilgi Bankası). Şifreler yalnız kullanıcıya Telegram ile iletildi.

## Faz 0 düzeltmesi
Plandaki "8000 portunu kapat" gereksiz çıktı: host `43.131.47.253:8000` **Coolify panelidir**; Sinyalci konteynerinin dış portu yok, yalnız Traefik `fvg.atolyehanem.com` (dinamik `fvg.yaml` → `10.0.1.x:8000`) üzerinden erişilir. Dışarıdan Sinyalci'ye tek yol https + giriş.

## Testler
`tests/test_auth_access.py` (32): scrypt/HMAC/expiry, kilit, son admin koruması, şifre değişimi oturum düşürür, sayfa normalize, toplu kayıt, XFF güveni, UA çözümleme, GeoIP yoksa güvenli, uzman yazma reddi, sayfa haritası, **her GET rotası sınıflandırılmış** (yeni rota eklenince test düşer), **her yazma ucu uzmana kapalı**, WS süzgeci, scan_now temizleme, uçtan uca giriş/çıkış/izin değişimi/pasifleştirme/şifre değişimi/WS 4401, auth kapalı eski davranış, CORS joker yok, health minimal.
`tests/test_ui_settings_pages.py` +3, Node +1 (uzman yalnız Kullanıcı sayfası).

## Link ile erişim (paylaşım anahtarı) — 09.12
08.12'deki `/l/<jeton>` + uzman kartı yöntemi kaldırıldı; yerine tek ayar geldi. **Ayarlar → Admin → "Link ile erişim"** → sayfaları seç → **Etkinleştir (24 saat)** → 8 karakterli anahtar (`src/security/share.py`, alfabe karışan karaktersiz 56 sembol ≈ 46 bit). Açıkken admin'in adres çubuğunda her sayfada `?t=<anahtar>` durur (`AppRouter.setShareToken`, `session.applyShareAddress`); adres olduğu gibi gönderilir: `https://fvg.atolyehanem.com/?t=Ab3kP9xQ#/sinyaller/backtest/kosu/53/islem/205`.
- **Ziyaretçi:** `AuthGate` gerçek oturum yoksa `share.resolve` → `?t=` veya `sinyalci_share` çerezi (HttpOnly, Lax, kalan süre; ilk yanıtta yazılır) → sanal `{id:-1, role:expert, shared:true, pages}`. Yetki = mevcut uzman kuralı: yalnız GET + seçili sayfalar; her yazma 403. Ayarlar/Hesabım gizli, çip "Paylaşılan görünüm · salt okunur". Admin kendi `?t=` linkinde admin kalır.
- **Kapatma:** `DELETE /api/v1/admin/share` ya da süre dolumu → aynı istekte 303 `/login` (önbellek temizlenir). Yeniden etkinleştirme yeni anahtar üretir.
- **Depolama/yük:** `auth.db` `share_link` tek satır; istek başına 5 sn RAM önbelleği + `hmac.compare_digest`. Giriş yapmış kullanıcılara ek maliyet yok. İstek sınırı ziyaretçide IP başına (`share:<ip>`).
- **Kayıt:** `SHARE_ENABLE`, `SHARE_DISABLE`, `SHARE_OPEN` (IP). Ek koruma: `X-Robots-Tag: noindex`, `<meta name="referrer" content="same-origin">`.
- **Sınır:** sayfa JS ile çizildiği için yalnız tarayıcı kullanan ajanlar içeriği görür.
- **Testler:** `tests/test_share_link.py` (14) + `tests/ui_router.test.cjs` (+3) + `tests/ui_chart_stability.test.cjs` (+2). Canlı HTTPS + iki ayrı Chromium 13/13: `/opt/data/cache/scratch/urlrouter/live_share_link.py`.

## İlgili
- [[04_Gelisme_ve_Hafiza/Fiyat_Guvenligi_Sembol_Yarisi_2026-12-06]]
- [[04_Gelisme_ve_Hafiza/Kokpit_Analizler_Kaldirma_ve_Ayarlar_Alt_Sayfalari_2026-12-06]]
- [[01_Mimari/Iletisim_ve_Port_Haritasi]]
