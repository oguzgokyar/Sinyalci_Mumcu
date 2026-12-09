# Link ile Erişim (paylaşım anahtarı) — Plan

> Durum: **ONAY BEKLİYOR**. Onay kelimesi: "başla". Bu plan, `2026-12-08_221514-ai-erisim-linki.md` ile canlıya alınan `/l/<jeton>` + uzman hesabı yöntemini **sadeleştirerek yerine geçer** (K1).

## Talep (kullanıcının sözleriyle)
1. Ayarlar'da "Link ile erişim" bölümü olsun; etkinleştirince **24 saat geçerli, 8 karakterli** bir anahtar üretilsin.
2. Anahtar, admin'in gezdiği **her sayfanın adresinde** görünsün. Admin adres çubuğundaki linki olduğu gibi yapay zekâ aracına ya da bir kişiye gönderebilsin.
3. Süre dolunca ya da Ayarlar'dan kapatılınca link hiçbir şey açmasın.

## Analiz (kodda doğrulandı)
| Konu | Bulgu | Sonuç |
|---|---|---|
| Anahtarın adresteki yeri | `#` sonrası sunucuya gitmez; `?t=` gider. `ui/router.js:134` adresi `pathname + search + hash` olarak yazıyor, yani `?t=` her sayfa değişiminde **zaten korunur** | Adres: `https://fvg.atolyehanem.com/?t=Ab3kP9xQ#/sinyaller/backtest/kosu/53/islem/205` |
| Ziyaretçinin yetkisi | `permissions.allowed("expert", pages, …)`: uzmana yalnız GET izni verir, her yazma isteği 403 döner (`src/security/permissions.py:93`) | Ziyaretçi, sanal bir **salt okunur uzman** olarak ele alınır. Gerçek hesap ve şifre gerekmez |
| Sayfa içi istekler | HTML'den sonra gelen `/static`, `/api` ve `/ws` istekleri `?t=` taşımaz | İlk istekte `sinyalci_share` çerezi (HttpOnly, Lax, kalan süre) yazılır; sonraki istekler bu çerezle doğrulanır |
| Admin kendi linkini açarsa | `resolve_user` (gerçek oturum) önce kontrol edilir | Admin yetkisi düşürülmez |
| 8 karakterin güvenliği | `generate_password` alfabesi 56 karakter: 56⁸ ≈ 9.7×10¹³ olasılık (≈46 bit). Saniyede 1000 deneme yapılsa bile 24 saatte tutturma olasılığı ≈ 10⁻⁶ | Yeterli. Karşılaştırma `hmac.compare_digest` ile yapılır |
| Adresin sızması | Tarayıcıların varsayılan referrer politikası (`strict-origin-when-cross-origin`) başka sitelere adresin yalnız alan adı kısmını gönderir | Yine de `index.html`'e `<meta name="referrer" content="same-origin">` ve `X-Robots-Tag: noindex` eklenir |
| İstek sınırı | `gate._rate_ok(user["id"])` kullanıcı başına dakikada 240 istek sayıyor. Tüm ziyaretçiler tek sanal kullanıcı olursa sınırı paylaşırlar ve 429 alabilirler | Paylaşım ziyaretçileri için sayaç anahtarı `share:<ip>` olur |
| Mevcut `/l/<jeton>` | Uzman hesabı açmayı ve kart başına link üretmeyi gerektiriyor; aynı işi yapan ikinci bir yol | K1: kaldırılır (tek yöntem) |

## Önerilen tasarım
**Ayarlar → Admin → "Link ile erişim" kartı** (yalnız admin görür):
- Kapalıyken: görünecek sayfalar (onay kutuları) ve **[Etkinleştir (24 saat)]** düğmesi.
- Açıkken: `Anahtar: Ab3kP9xQ · kalan 23 sa 41 dk` · **[Mevcut sayfanın linkini kopyala]** · **[Kapat]**.
- Kapatıp yeniden etkinleştirmek **yeni anahtar** üretir; eski linkler ölür (K3).

**Akış:**
1. Admin etkinleştirir. `POST /api/v1/admin/share` → `auth.db`'deki tek satırlık `share_link` tablosu (`token, expires_at, pages, created_by`) doldurulur ve RAM önbelleği temizlenir.
2. `/api/v1/me`, admin için `share: {token, expires_at}` döner. `AppRouter.setShareToken(token)` adrese `?t=` ekler; bundan sonra admin her sayfayı gezdikçe adres çubuğu linki hazır tutar.
3. Ziyaretçi linki açar. `AuthGate`'te sıra şöyledir: gerçek oturum yoksa → `share.resolve()` → (`?t=` ya da çerez) + aktif + süresi geçmemiş → sanal kullanıcı `{id:-1, role:"expert", username:"paylasim", pages}`. İlk yanıtta çerez yazılır ve tek bir `SHARE_OPEN` kaydı düşülür (IP ile).
4. Süre dolunca ya da `DELETE /api/v1/admin/share` ile kapatılınca: önbellek temizlenir ve sonraki istekler 303 ile `/login`'e (API'de 401) düşer. Admin tarafında adresteki `?t=` kaldırılır.

**Dokunulmayacak yerler:** işlem motoru, emir zinciri, WebSocket yayın mantığı, gerçek kullanıcı ve oturumlar. Yeni zamanlayıcı yok.

| Bileşen | Ek maliyet |
|---|---|
| Oturumsuz istek | 1 RAM okuması (5 sn önbellek) + 8 karakter karşılaştırma |
| Oturumlu istek (admin/uzman) | 0 (paylaşım kontrolüne hiç girilmez) |
| Yazma | Yalnız etkinleştirme/kapatmada 1 SQLite yazması |

## Dosyalar (~150 satır + testler)
- Yeni `src/security/share.py`: `enable(pages, by)`, `disable()`, `status()`, `resolve(scope) → (user, set_cookie)`, 5 sn önbellek.
- `src/security/users.py`: `_SCHEMA`'ya `share_link` tablosu.
- `src/security/gate.py`: oturum yoksa paylaşım kontrolü, `send` sarmalayıcıyla `Set-Cookie` ve `X-Robots-Tag`, `_rate_ok` anahtarı.
- `src/api/auth_routes.py`: `GET/POST/DELETE /api/v1/admin/share`, `_me_payload` içine `share`, çıkışta `sinyalci_share` çerezini de silme. `/l/` ve `access-link` kaldırılır (K1).
- `src/security/permissions.py`: `/l/` `PUBLIC_PREFIX`'ten çıkarılır.
- `ui/settings/account_pages.js`: "Link ile erişim" kartı (uzman kartındaki 🔗 düğmesi kaldırılır).
- `ui/router.js`: `setShareToken()` (adrese `?t=` ekler/çıkarır); `copyLink` adresi zaten kopyalıyor.
- `ui/auth/session.js`: ziyaretçi çipi "Paylaşılan görünüm (salt okunur)".
- `ui/index.html`: referrer meta etiketi.

## TDD testleri
`tests/test_share_link.py`:
- `enable_creates_8char_token_24h`
- `query_token_grants_read_only_and_sets_cookie`
- `cookie_then_api_and_ws_work`
- `writes_403`
- `pages_respected`
- `expired_token_303_login`
- `disable_kills_cookie_and_query_immediately`
- `reenable_new_token_old_dead`
- `admin_session_not_downgraded_by_t`
- `wrong_token_constant_time_no_info`
- `share_rate_limit_per_ip`
- `non_admin_cannot_enable`
- `me_returns_share_only_for_admin`

`tests/ui_router.test.cjs`:
- `setShareToken_adds_and_removes_t_keeping_hash`

Gerçek tarayıcı (canlı): admin etkinleştirir → işlem 205'e gider → adresi kopyalar → temiz tarayıcıda açılır → aynı işlem görünür, giriş ekranı çıkmaz, panik kapat 403 → kapat → aynı link `/login` açar.

## Kararlar
| # | Karar | Önerilen |
|---|---|---|
| K1 | Dünkü `/l/<jeton>` + uzman kartı yöntemi | **Kaldır** (tek, basit yöntem kalsın) |
| K2 | Ziyaretçinin görebileceği sayfalar | **Etkinleştirirken seçilir; varsayılan hepsi** (Kokpit, İşlemler, Sinyaller, Sinyaller → Backtest, Strateji, Bilgi, Backtest Lab). Notlar varsayılan kapalı. Ayarlar her zaman kapalı |
| K3 | Yeniden etkinleştirme | **Yeni anahtar** (eski linkler ölür) |
| K4 | Süre | **Sabit 24 saat** (talep böyle) |
| K5 | Adresteki parametre adı | **`?t=`** (kısa) |
