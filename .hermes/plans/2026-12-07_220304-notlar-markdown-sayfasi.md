# Notlar Sayfası — Mimariye Uyumlu Geliştirme Planı

> **For Hermes:** Use subagent-dev-orchestration skill to implement this plan task-by-task.

**Goal:** Mevcut panele, proje klasöründeki Markdown dosyalarını listeleyen; oluşturma, düzenleme, silme ve etiketleme destekleyen bir `Notlar` sayfası eklemek.

**Architecture:** Mevcut FastAPI uygulamasına bağımsız not deposu ve APIRouter; mevcut vanilla JavaScript/Tailwind arayüzüne bağımsız Notlar modülü eklenir. `sidebar-watchlist` ortak kabukta aynen kalır. Markdown dosyaları tek gerçek veri kaynağıdır; işlem veritabanı ve karar motoruyla bağlantı kurulmaz.

**Tech Stack:** Mevcut FastAPI, Pydantic v2, PyYAML; Python standart kütüphanesi; vanilla JavaScript, mevcut Tailwind ve `ViewRuntime.latest()`; pytest ve Node yerleşik test çalıştırıcısı.

**Durum:** Kullanıcı `başla` onayıyla varsayılan kararlar uygulandı. Son doğrulama: 754 pytest + 79 Node (26 Notlar) başarılı; izole Chromium desktop/mobile CRUD/409/dirty-watchlist/reload/sil geçti. Bağımsız inceleme bulguları testle düzeltilmiştir. Vault güncellendi. Fast deploy ile canlı doğrulandı (yerel+HTTPS); kalıcı volume ve günlük yerel ZIP yedeği kuruldu, +2 yedek testi geçti. Build alınmadı. Aşağıdaki metin özgün tasarım ve kabul kapsamıdır.

---

## 1. Kodda doğrulanmış mevcut yapı

| Bulgu | Kaynak | Tasarıma etkisi |
|---|---|---|
| Uygulama HTML kabuğu ve vanilla JS modüllerinden oluşuyor. | `ui/index.html:51-65`, `ui/index.html:4130-4144` | React, yeni frontend sunucusu veya build zinciri eklenmez. |
| Sağ watchlist, sekmelerden bağımsız ortak `aside`; ana içerik ayrı `main`. | `ui/index.html:87-130` | Notlar, aynı `main` içine eklenir; watchlist kopyalanmaz, taşınmaz, gizlenmez. |
| Watchlist masaüstünde sağda, mobilde üstte. | `ui/index.html:90` ve `tests/test_ui_sidebar.py:98-105` | Mevcut responsive davranış korunur. |
| Sekme listesi ve açılış davranışı `switchTab()` içinde açıkça tanımlı. | `ui/index.html:1509-1540` | `notes`, listeye ve etkinleşme kancasına eklenir. |
| Yetkiler backend ve frontend tarafında ayrı haritalarda. | `src/security/permissions.py:12-54`, `ui/auth/session.js:4-6` | İki harita da genişletilir; yalnız menü eklemek yeterli değildir. |
| Uzman yazmaları kendi hesap işlemleri dışında reddediliyor. | `src/security/permissions.py:90-106` | Not ekleme/düzenleme/silme/etiketleme admin'e özel kalır. |
| Admin izin listesi backend kataloğundan geliyor. | `src/api/auth_routes.py:127,177`, `ui/settings/account_pages.js:121-122` | `PAGES` kataloğuna ekleme ile Ayarlar → Admin izin kutusu oluşur; bu dosyada ayrı sabit liste gerekmez. |
| Yeni GET rotalarının sınıflandırılmasını ve uzman yazma yasağını denetleyen testler mevcut. | `tests/test_auth_access.py:197-218` | Yeni not rotaları bu testlerden geçmek zorunda. |
| Ayrı router ekleme örneği mevcut. | `src/api/signals_routes.py:10`, `src/api/main.py:343-349` | `notes_routes.py` router'ı aynı usulle bağlanır. |
| Yalnız `ui/` statik sunuluyor. | `src/api/main.py:351-358` | Notlar `ui/` altında tutulmaz; içerik yalnız yetki kontrollü API'den okunur. |
| Son seçim kazanır mantığı ortak yardımcıda mevcut. | `ui/view_runtime.js:2-19` | Geç gelen not yanıtlarının yanlış seçimi doldurması önlenir. |
| Watchlist parite tıklaması kokpite geçiş yapıyor. | `ui/index.html:3621-3624` | Kaydedilmemiş notu koruma kontrolü yalnız not listesini değil genel sekme geçişini kapsar. |
| Test oturumu canlı veriden ayrılıyor. | `tests/conftest.py:14-44` | Not kökü de test geçici dizinine yönlendirilir. |
| `data/` Git dışında. | `.gitignore:6`, `git check-ignore data/notes/example.md` | Notlar commit/push ile taşınmaz; yedekleme ve dağıtımda veri kalıcılığı ayrıca doğrulanır. |
| PyYAML mevcut bağımlılık; mevcut kabukta Markdown renderer/sanitizer yüklenmiyor. | `requirements.txt:9`, `ui/index.html` script envanteri | İlk sürüm güvenli Markdown kaynak metni editörüdür; zengin önizleme ayrı karar. |

### Çalışma alanı sınırı

İnceleme başlangıcında `master`, `b50033c`; mevcut ilgisiz değişiklikler: `tests/ui_chart_stability.test.cjs`, `ui/settings/account_pages.js`, `vault/04_Gelisme_ve_Hafiza/Uzman_Erisimi_Giris_ve_Yetki_2026-12-07.md`. Başka çalışmaların untracked dosyaları da var. Bunlar bu planın parçası değildir; üzerine yazılmaz.

`git worktree list` çıktısında `/opt/data/Sinyalci` görünmedi. Üretim çalışma dizini veya volume bağlantısı dokümandan varsayılmayacak; canlıya alma öncesinde gerçek çalışan servis ve veri mount'u okunarak doğrulanacak.

## 2. Kullanıcı deneyimi ve yerleşim

Masaüstü hedefi:

```text
Üst menü: … | Notlar | …
┌──────────────── Notlar sayfası / mevcut main ────────────────┬───────────────┐
│ Başlık listesi (~240 px) │ Seçili notun içerik alanı          │ Mevcut        │
│ [+ Yeni not]            │ Başlık                            │ sidebar-      │
│ Başlıkta ara            │ Etiketler: [SMC] [XAUUSD] [+]      │ watchlist     │
│ Etiket filtresi         │ Markdown içerik / editör           │               │
│                         │                                    │ Kasa / PnL    │
│ Not başlığı             │ [Düzenle] [Sil]                     │ Pariteler     │
│ Etiketler · tarih       │ Düzenlerken: [Kaydet] [Vazgeç]      │ Canlı fiyat   │
└─────────────────────────┴────────────────────────────────────┴───────────────┘
```

- Notlar başlığı, not sayısı ve `Yeni not` düğmesi; solda başlık listesi, sağda seçili not.
- Liste: güncellenme tarihine göre yeniden eskiye; eşitlikte ID ile sabit sıralama.
- Başlık arama + etiket filtresi. İlk sürümde tüm gövdelerde tam metin arama yok.
- Okuma modu; admin `Düzenle` ile başlık, etiket ve Markdown gövdesini değiştirir.
- Açık `Kaydet` ve `Vazgeç`; otomatik kaydetme yok. Ctrl/Cmd+S yalnız not editörü etkinse kaydeder ve tarayıcı sayfa-kaydet eylemini önler.
- Yeni not önce istemcide taslaktır; ilk Kaydet'te dosya oluşur. Boş taslağı terk etmek diskte boş not üretmez.
- Not değiştirirken, sekme değiştirirken ve watchlist üzerinden kokpite giderken kaydedilmemiş içerik uyarısı. İptalde seçili not, editör ve etkin sekme değişmez.
- Sekme geçişi koruması `switchTab()` içinde `activeTab = tab` atamasından ÖNCE çalışır. `notes` sekmesinden çıkışta `NotesPage.beforeLeave()` senkron onay döndürür; iptal false. Aynı kontrol not seçimi ve filtre ile seçimi değiştiren akışlarda kullanılır.
- Tarayıcı kapatma/yenileme için yalnız dirty durumda `beforeunload`; hata yanıtında taslak silinmez.
- Mobilde ortak watchlist mevcut gibi üstte; Notlar alanında liste/içerik arası geri düğmeli geçiş. Dar ekrana üç sütun sıkıştırılmaz.
- Uzman erişimi verilmişse okur ve filtreler; yazma kontrolleri render edilmez. Yetki bilgisi yüklenene kadar düzenleme açılmaz.
- Boş liste, arama sonucu yok, yükleniyor, 401/403/404 ve kayıt hatası ayrı görünür durumlar.

## 3. Depolama sözleşmesi

**Önerilen kök:** `<proje>/data/notes/`.

- Mevcut veri dizini geleneğine uyar; uygulama dosyası değil kullanıcı verisidir.
- Konum `SINYALCI_NOTES_DIR` ile değiştirilebilir. Varsayılan, storage modülünün dosya konumundan türetilen proje köküdür; process cwd'sine bağımlı olmaz.
- Ajan mimari hafızası olan `vault/` ile karıştırılmaz. Notlar API'si `vault/`, `config/` veya başka dizinleri okuyamaz/yazamaz.
- Dizin ilk yazmada oluşur. Salt okunur listeleme yan etkiyle klasör oluşturmaz.
- Her not: `<UUID>.md`. Başlık dosya adı değildir; başlık değişince dosya yolu değişmez.
- Birincil kaynak her zaman dosyadır; ayrı SQLite tablosu, JSON indeks veya senkron tutulması gereken ikinci veri kaynağı yok.

Önerilen dosya biçimi:

```markdown
---
id: "sunucunun ürettiği UUID"
title: "Altın işlem gözlemleri"
tags: [SMC, XAUUSD]
created_at: "UTC ISO-8601"
updated_at: "UTC ISO-8601"
---

# Gözlemler

- Likidite süpürmesi sonrası kapanışı bekle.
```

- UTF-8; metadata `yaml.safe_load` / `safe_dump` ile, gövde ise içerik kaybetmeden ayrıştırılır.
- Başlık trim sonrası 1–160 karakter. Gövde en fazla 200 KiB UTF-8; dosya/istek sınırı da gövde dışı payla ayrıca uygulanır.
- En fazla 20 etiket; her biri trim sonrası 1–40 karakter; boş/tekrar etiketler temizlenir. Karşılaştırma Unicode normalizasyonu + casefold ile, gösterim ilk girilen biçimle yapılır.
- ID ve oluşturulma zamanı sunucunun sorumluluğundadır. API istemcisi dosya yolu veya kök dizin gönderemez.
- API ile oluşturulan şemaya uyan dosyaların harici düzenlemesi desteklenir. Rastgele metadata'sız `.md` dosyalarını otomatik içeri alma ilk sürümde yok; bu dosyalar silinmez/değiştirilmez.
- Bozuk metadata içeren dosya tüm listeyi 500'e düşürmez; liste yanıtında içerik/yol sızdırmayan tanı bilgisi verilir, dosya korunur. Doğrudan açılışta yapılandırılmış hata döner.

### Veri kaybını önleme

1. Geçici dosya aynı dizinde, kısıtlı izinle yazılır; flush/fsync sonrası `os.replace` ile atomik değiştirilir. Başarısız yazmada eski not kalır; temp temizlenir.
2. Dosya revizyonu ham dosya baytlarının SHA-256 özeti. Güncelleme ve silme, okunan `revision` değerini taşır. Sunucudaki revizyon farklıysa `409 NOTE_CONFLICT`; eski içerik sessizce ezilmez.
3. Revizyon kontrolü + yazma/silme aynı kilit kapsamında yapılır. Linux stdlib `fcntl.flock` ile kök altı `.notes.lock` kullanılır; yeni worker eklenmez. Not kilidi ticaret motorunun hiçbir kilidiyle ortak olmaz.
4. Kontrolsüz harici editörlerin aynı anda yazması kilide uymayabilir. Son kontrol riski azaltır, fakat uygulama dışı eşzamanlı yazmalar için mutlak garanti verilmez; bu sınır dokümante edilir.
5. Silme onaylıdır; aktif dosya `.trash/<UUID>--<benzersiz-silme-kimliği>.md` altına taşınır. Normal listeden çıkar, geri getirilebilir dosya kalır. İlk sürümde otomatik çöp temizliği ve çöp kutusu UI'si yok.
6. UUID biçimi doğrulanır; symlink dosyalar ve kök dışına çıkan yollar reddedilir. `.trash`, geçici dosyalar ve kilit dosyası not listesine girmez. Not kökü yalnız güvenilen OS kullanıcısı tarafından yazılabilir olmalıdır.

## 4. Backend bileşenleri ve önerilen API

### Yeni dosyalar

- `src/storage/notes_store.py`: `NotesStore` ve şema/alan doğrulaması; liste/oku/oluştur/güncelle/sil; atomik dosya erişimi ve hata sınıfları.
- `src/api/notes_routes.py`: `notes_router`, ince HTTP katmanı ve Pydantic istek/yanıt modelleri. Storage'dan başka servis import etmez.

### Değişen dosyalar

- `src/api/main.py`: yalnız yeni router import/include.
- `src/security/permissions.py`: `PAGES`, `TAB_PAGE`, `PAGE_API_MAP` içine `notes`. Notlar strateji ayrıntısı içerebileceği için `sensitive=True` önerilir; yeni uzmanlara kendiliğinden verilmez.
- `tests/conftest.py`: importlardan önce `SINYALCI_NOTES_DIR` test köküne ayarlanır.

| Yöntem | Yol | Sözleşme |
|---|---|---|
| GET | `/api/v1/notes` | `q`, `tag`, `offset`, `limit`; yalnız metadata listesi, `total`, `has_more`, mevcut etiketler; not gövdeleri dönmez. |
| GET | `/api/v1/notes/{note_id}` | Metadata + gövde + `revision`. |
| POST | `/api/v1/notes` | `{title, tags, content}` → 201 ve kalıcı not. |
| PUT | `/api/v1/notes/{note_id}` | `{title, tags, content, revision}` → kaydedilmiş not + yeni revizyon. |
| DELETE | `/api/v1/notes/{note_id}` | JSON `{revision}` → çöp dizinine taşıma; 204. |

- UUID tipli yol parametresi; eksik not 404, geçersiz alan 422, revizyon çakışması 409, fazla büyük istek 413, disk yazma hatası 503. Ham mutlak yollar hata mesajına konmaz.
- PUT/DELETE için revizyon zorunlu; olmayan not PUT ile kendiliğinden oluşturulmaz.
- JSON içerik tipiyle işlem; Markdown veya HTML doğrudan çalıştırılmaz.
- AuthGate, girişsiz erişimi 401; izinsiz uzman erişimini 403 yapar. GET listesi/detail yalnız `notes` sayfa izniyle açılır; yazmalar mevcut genel admin-only kuralıyla kapanır. `COMMON_WRITE` genişletilmez.
- Not yanıtları `Cache-Control: no-store`; hassas gövdeler localStorage'a veya genel uygulama loguna yazılmaz.
- Dosya işlemleri senkron `def` route üzerinden FastAPI threadpool'unda çalışır; `async def` içinde bloklayan disk taraması eklenmez.
- İlk sürüm request-time dosya taraması; metadata filtreleme için dosyalar okunur, seçili gövde ayrıca istenir. Not sayısı büyüdüğünde ölçülerek indeks/cache kararı alınır; henüz ölçülmemiş gecikme garantisi verilmez.

## 5. Frontend modülleri

Yeni:
- `ui/notes/notes_state.js`: seçili ID, liste, arama/etiket, taslak, dirty, revision; API istemcisi ve hata eşleme.
- `ui/notes/notes_page.js`: `window.NotesPage`; DOM render, not seçimi, editör, oluşturma, kaydetme, silme; `onTabActivated()` ve `beforeLeave()`.
- `ui/notes/notes.css`: yalnız `#tab-notes` kapsamlı gerekli responsive/scroll stilleri; genel tablo, input veya body stillerine dokunmaz.

Mevcut:
- `ui/index.html`: `nav-notes`, `tab-notes` yerleşim kabuğu, modül script/style yükleme; sekme listesi, açılış ve dirty çıkış kontrolü.
- `ui/auth/session.js`: `TAB_PAGE`, `TAB_ORDER` genişletilir; uzman için yeni yazma kontrolleri de görünmez olur. Asıl erişim koruması sunucudadır.

Davranış sınırları:
- JS ilk yüklemede handler bağlar; sayfa açılmadan not API çağrısı yapmaz.
- Liste ve detay için ayrı `ViewRuntime.latest()` kapısı; geç yanıt başka notun/taslağın üzerine yazamaz.
- Notlar sekmesinden çıkışta GET'ler geçersizleştirilir. PUT/POST'u iptal etmek işlemi geri almaz; yazma sırasında tekrar kaydet/sil/seçim/sekme çıkışı engellenir, sonuç belirlenene kadar taslak korunur.
- Yazmada ağ hatası sonucu belirsiz olabilir. Oluşturma UUID'si sunucu tarafından üretildiğinden kör POST retry yapılmaz; hata bildirilir, liste yenilenerek kayıt kontrol edilir ve taslak korunur. İdempotency anahtarı gerekiyorsa ayrı küçük iyileştirme olarak ele alınır.
- Liste yalnız sekme açılışı, kullanıcı yenilemesi ve başarılı CRUD ardından yenilenir. Periyodik polling, dosya watcher'ı ve yeni WS olayı yok.
- Başlık, etiket ve not gövdesi `textContent`/`value` ile basılır. Kullanıcı girdisi `innerHTML`e ham taşınmaz.
- İlk sürüm Markdown kaynak düzenleyicisidir; okuma görünümü whitespace koruyan güvenli metindir. Kalın/başlık/tablo gibi zengin Markdown önizlemesi kapsam dışıdır. İstenirse yerel renderer + HTML temizleyici için ayrıca bağımlılık ve güvenlik kararı alınır; CDN veya elle yazılmış regex renderer eklenmez.

## 6. Uygulama sırası ve TDD kapıları

Her adımda ilgili başarısız test önce yazılır, mevcut kodda RED görülür, minimum uygulama sonrası GREEN doğrulanır. Aşağıdaki testler henüz yazılmadı/çalıştırılmadı; sonuç veya test sayısı taahhüdü değildir.

### Adım 1 — Test izolasyonu ve dosya sözleşmesi
- `tests/conftest.py` not kökü izolasyonu; yeni `tests/test_notes_store.py`.
- Testler: `test_notes_root_is_isolated`, `test_create_persists_utf8_markdown`, `test_rename_preserves_id_and_filename`, `test_tags_normalized_without_duplicates`, `test_title_and_content_limits`.
- Ardından `src/storage/notes_store.py` temel CRUD uygulanır.

### Adım 2 — Dosya güvenliği ve kayıp önleme
- Aynı test dosyası: `test_traversal_and_symlink_rejected`, `test_malformed_file_does_not_break_list`, `test_failed_replace_preserves_original`, `test_stale_revision_cannot_update_or_delete`, `test_concurrent_updates_only_one_succeeds`, `test_delete_moves_file_out_of_active_list`.
- Atomik yazma, revizyon, kilit ve çöp dizini uygulanır.

### Adım 3 — API ve izinler
- Yeni `tests/test_notes_api.py`; `tests/test_auth_access.py` yeni uçları kapsayacak biçimde genişletilir.
- Testler: CRUD dosya readback, pagination total/has_more, 404/409/413/422/503, girişsiz 401, izinsiz uzman 403, izinli uzman GET başarılı, tüm uzman yazmaları 403, statikten not dosyasına erişilememe.
- Yeni router bağlanır; mevcut route classification ve mutation yasağı testleri yeşil kalır.

### Adım 4 — Sayfa kabuğu ve ortak watchlist
- Yeni `tests/test_ui_notes_page.py`.
- Testler: `nav-notes`/`tab-notes` eşleşmesi, tek watchlist, main içi liste + içerik düzeni, script sırası, not stillerinin kapsamı, mevcut ID'lerin korunması.
- Sonra HTML kabuk ve modüller eklenir; global watchlist değiştirilmez.

### Adım 5 — Etkileşim, taslak ve istek yarışları
- Yeni `tests/ui_notes_page.test.cjs` ve Node suite'ini pytest'e bağlayan `tests/test_ui_notes_runtime.py`; mevcut Node test dosyasına ekleme yapılmaz.
- Testler: başlangıçta notes fetch yok, hızlı A→B seçiminde son yanıt, yavaş yanıt taslağı ezmez, yeni not kaydedilmeden dosya isteği yok, kaydetme hatasında taslak korunur, stale revision uyarısı, iptal edilen not/sekme/watchlist geçişinde taslak korunur, kayıt sürerken yinelenen yazma engeli, uzman kontrolleri kapalı, HTML girdisi metin olarak gösterilir.

### Adım 6 — Tam regresyon ve gerçek tarayıcı

Uygulama sonrası komutlar:

```bash
PYTHONPATH=. .venv/bin/pytest tests/test_notes_store.py tests/test_notes_api.py tests/test_ui_notes_page.py tests/test_ui_notes_runtime.py tests/test_auth_access.py tests/test_ui_sidebar.py tests/test_ui_settings_pages.py -q
node --test tests/ui_notes_page.test.cjs
node --check ui/notes/notes_state.js
node --check ui/notes/notes_page.js
PYTHONPATH=. .venv/bin/pytest tests/ -q
```

- Önce onay sonrasında mevcut tam test tabanı çalıştırılır; commit mesajındaki `720 passed + 53 Node` bu turda çalıştırılmış sonuç gibi kullanılmaz.
- Node alt test sayısı pytest wrapper sayısına eklenmez; raporda ayrı verilir.
- Tarayıcı: 1440×900 ve 390×844; oluştur → dosyayı API/diskten doğrula → yeniden yükle → düzenle → etiket filtrele → sil → aktif listeden yokluğunu ve trash dosyasını doğrula.
- İki sekmede çakışan düzenleme; kayıt hatası; editörden watchlist'e geçişte Vazgeç/İptal; sıfır JS hatası ve yatay taşma kontrolü.
- Yetkili uzman, yetkisiz uzman ve admin ayrı oturumlarla doğrulanır. Canlı parola/token okunmaz veya çıktıya basılmaz; mevcut oturum veya güvenli giriş akışı kullanılır.
- Watchlist fiyat/PnL akışının Notlar açıkken sürdüğü; diğer sekmelerin geçişleri ve grafiklerinin korunduğu doğrulanır.

## 7. Korunan kapsam, dağıtım ve hafıza

**Dokunulmayacak:** `src/smc/*`, `src/execution/autopilot_engine.py`, fiyat kaynağı ve `get_realtime_price`, `biquote_ws.py` ping/alias, risk/PnL çarpanları, işlem DB şeması, strateji ayarları, mevcut WS event sözleşmeleri. Yeni worker, yeni arka plan döngüsü, Redis, LLM veya dış API yok.

**Yük beklentisi:** Notlar kapalıyken ek not API isteği yok. Açılışta liste + seçili detay; kayıt/silme kullanıcı eylemi başına. Mevcut watchlist'in akışı yeniden başlatılmaz veya çoğaltılmaz. Disk tarama maliyeti not sayısıyla artar; büyürse ayrı ölçüm gerektirir.

**Dağıtım ön koşulu:** Gerçek üretim proje yolu, kalıcı `data/` bağlantısı, uygulama OS yazma yetkisi ve yedekleme yöntemi doğrulanmadan canlıya alınmaz. `data/notes/` Git dışıdır; yalnız git push bu dosyaları yedeklemez veya başka makineye taşımaz. Not kökü deploy temizliğiyle silinmeyecek kalıcı veri alanında olmalı. Yeni notlar mevcut veri yedeklemesine dahil edilmeli; yedek geri yükleme testi yapılmalı.

**Geri dönüş:** UI/API değişiklikleri geri alınabilir; `data/notes/` ve `.trash` silinmez. Kaydedilmiş notlar uygulama sürümünden bağımsız MD olarak kalır. Güvenlik reddi, veri kaybı, mevcut sekmeler/watchlist regresyonu ya da test başarısızlığı varsa yayın durur.

**Uygulama tamamlandığında:** yeni `vault/01_Mimari/Notlar_Sayfasi_ve_Markdown_Deposu.md`; gerekirse atomik öğrenim notu; gerçek çalıştırılmış sayılarla `vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md` ve `vault/00_Index.md` güncellenir. Bu analiz turunda vault'a tamamlanmış özellik kaydı yazılmaz.

## 8. Kabul kriterleri

- Üst menüden Notlar açılır; masaüstünde liste solda, içerik sağda, ortak watchlist en sağda görünür.
- Oluşturulan not proje veri klasöründe gerçek UTF-8 `.md` dosyasıdır; yeniden yükleme/restart sonrası kaybolmaz.
- Başlık/gövde/etiket değişiklikleri aynı dosyaya güvenli kaydedilir; liste ve etiket filtresi tutarlıdır.
- Silme sonrası aktif listede görünmez; dosya trash altında korunur.
- Kaydedilmemiş metin not/sekme değişimi veya hata nedeniyle sessizce kaybolmaz.
- Eşzamanlı eski düzenleme yeni kaydı sessizce ezmez.
- Oturumsuz/izinsiz kullanıcı not içeriğine API veya statik URL ile erişemez; uzman yazamaz.
- Yeni ve eski testler yeşil; gerçek tarayıcı masaüstü/mobil kontrolleri tamam; ticaret motoru değişmemiş.

## 9. Kararlar — önerilen varsayılanlar

| Karar | Öneri | Gerekçe / kapsam |
|---|---|---|
| Dosya konumu | `data/notes/` | Proje içinde; runtime kullanıcı verisi; vault ve statik dizinden ayrı. |
| Not sahipliği | Ortak proje notları | Kişisel kullanıcı depoları ve not bazlı ACL ilk sürümde yok. |
| Yetki | Admin CRUD; izin verilmiş uzman salt okunur | Mevcut uzman güvenlik kuralıyla tam uyum. Varsayılan uzman erişimi kapalı. |
| Editör | Markdown kaynak metni; açık Kaydet/Vazgeç | Yeni bağımlılık yok; güvenli ve küçük ilk sürüm. Zengin önizleme ek onay gerektirir. |
| Silme | Onay + `.trash`'a taşı | Yanlış silmede geri kazanım; kalıcı silme/çöp UI'si ilk sürümde yok. |
| Arama | Başlık ve etiket | Basit ve sınırlı disk yükü; gövdede tam metin arama daha sonra. |
| Güncelleme | Kullanıcı eylemine bağlı REST | Yeni WS olayı, polling veya watcher gerektirmez. |
| Yedekleme | Üretim veri yedeğine dahil et | Git dışında oldukları için bağımsız kalıcılık doğrulaması şart. |

**Sonuç:** Mevcut mimariyi yeniden kurmak yerine ortak kabuğu kullanan izole bir dosya-notları modülü önerilir. Uygulama, kullanıcı onayı sonrası başlar; bu dosya tamamlanmış geliştirme veya test kanıtı değildir.
