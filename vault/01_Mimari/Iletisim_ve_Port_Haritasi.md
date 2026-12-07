---
title: İletişim, Port ve Domain Yönlendirme Haritası
created: 2026-11-24
type: architecture
tags: [domain, traefik, ssl, portlar, ag]
---

# İletişim, Port ve Domain Yönlendirme Haritası

- katman:: altyapi_ve_ag
- domain:: `https://fvg.atolyehanem.com`
- yerel_port:: `8000`
- proxy:: `Traefik v3.6 (Coolify Proxy)`
- ssl:: `Let's Encrypt (Otomatik Yenilemeli)`

## 1. Domain ve Ağ Yönlendirmesi
- **Gelen İstek:** `https://fvg.atolyehanem.com` (IP: `43.131.47.253`)
- **Traefik Router:** `/data/coolify/proxy/dynamic/fvg.yaml`
- **Hedef Konteyner:** `http://hermes-f52hwptu6x4rwnl3htlqcq5q:8000` (Docker `coolify` ağı üzerinde 0.05ms gecikme)
- **Protokol:** HTTP/2 + TLS 1.3 (HTTP -> HTTPS 308 zorunlu yönlendirme)
- **Doğrudan port yok:** host `43.131.47.253:8000` Coolify panelidir; Sinyalci konteynerine dışarıdan tek yol Traefik (https).
- **Giriş zorunlu (07.12):** girişsiz `/api/*` → 401, sayfalar → 303 `/login`; `/ws` oturumsuz 4401. Rol/sayfa izinleri: [[04_Gelisme_ve_Hafiza/Uzman_Erisimi_Giris_ve_Yetki_2026-12-07]]

## 2. API ve Servis Uç Noktaları
- **Kokpit UI:** `https://fvg.atolyehanem.com/`
- **Giriş:** `GET /login`, `POST /api/v1/auth/login` (JSON), `POST /api/v1/auth/logout`, `GET /api/v1/me`, `GET /api/v1/me/security`, `POST /api/v1/me/password`
- **Admin:** `GET|POST /api/v1/admin/users`, `PUT|DELETE /api/v1/admin/users/{id}`, `POST …/reset-password`, `POST …/revoke-sessions`, `GET …/activity`, `GET /api/v1/admin/logins`
- **Sağlık Kontrolü:** `https://fvg.atolyehanem.com/api/v1/health` (girişsiz yalnız `{"status":"ok"}`)
- **Strateji ve Risk Yapılandırması:** `https://fvg.atolyehanem.com/api/v1/strategy`
- **Açık Pozisyonlar:** `https://fvg.atolyehanem.com/api/v1/positions`
- ~~Kokpit Analiz Merkezi `GET /api/v1/cockpit/analytics`~~ — 2026-12-06'da kaldırıldı (404); bkz. [[04_Gelisme_ve_Hafiza/Kokpit_Analizler_Kaldirma_ve_Ayarlar_Alt_Sayfalari_2026-12-06]]
- **Ayarlar:** `GET|PUT /api/v1/settings`, `POST /api/v1/settings/test` — UI `Ayarlar → Sistem` alt sayfası (`ui/settings/settings_shell.js`)
- **Canlı WebSocket Akışı:** `wss://fvg.atolyehanem.com/ws`
- **Acil Durdurma:** `POST https://fvg.atolyehanem.com/api/v1/control/panic_close`

## 3. Sinyal Yaşam Döngüsü Uç Noktaları
- `GET /api/v1/signals?status=ACTIVE|CLOSED|EXECUTED|EXPIRED|CANCELLED` — ACTIVE kayıtlarda `valid`, `remaining_sec`, `drift_r`, `live_price`; tümünde `expires_at`, `ttl_min`, `invalidation_label`.
- `POST /api/v1/signals/{id}/execute[?force=true]` — canlı fiyatla dolum; hata kodları `SIGNAL_NOT_ACTIVE`, `NO_LIVE_PRICE`, `SIGNAL_INVALID`; uyar modunda `confirm_required`.
- `GET /api/v1/signals/lifecycle` — ayarlar + son 7 gün düşme nedenleri + sembol bazlı etkin ömür.
- `GET|PUT /api/v1/signals/lifecycle/config` — ayarı okur / kaydeder (anında motora uygulanır, 422 doğrulama).

## 4. WebSocket Olayları (`/ws`)
- `market_tick` (2 sn), `positions_tick` (2 sn), `signals_tick` (sinyal düştüğünde, oluştuğunda veya işlem açıldığında; 18 sn'lik döngü).
- Bağlantı başına süzgeç (07.12): admin tüm olaylar; uzman `market_tick`/`radar_tick`/`positions_tick` + izinli sayfaların olayları (`permissions.WS_EVENT_PAGES`).

İlgili: [[02_Cekirdek_Moduller/Sinyal_Yasam_Dongusu_TTL]]
