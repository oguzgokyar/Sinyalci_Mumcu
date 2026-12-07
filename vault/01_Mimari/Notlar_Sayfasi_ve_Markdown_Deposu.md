---
title: Notlar Sayfası ve Markdown Deposu
created: 2026-12-07
type: architecture
tags: [notlar, markdown, ui, storage, guvenlik]
---

# Notlar Sayfası ve Markdown Deposu

- durum:: canli
- katman:: ui_api_storage
- veri_koku:: data/notes/

## Yerleşim ve yetki

`ui/index.html` → `#nav-notes` / `#tab-notes`; solda 240 px başlık/arama/etiket listesi, sağda içerik/editör. Ortak `#sidebar-watchlist` masaüstünde en sağda, mobilde mevcut yatay kaydırılabilir liste olarak üstte kalır. Mobil not detayından `Listeye Dön` ile çıkılır.

Admin oluşturur/düzenler/etiketler/siler; uzman yalnız Ayarlar → Admin'den `notes` sayfa izni verilmişse okur. Yeni izin `sensitive=True`; mevcut uzmanlara otomatik verilmez. Backend `permissions.PAGES`, `TAB_PAGE`, `PAGE_API_MAP`; frontend `ui/auth/session.js` eşlemesi. Uzman yazmaları genel AuthGate kuralıyla 403; yeni COMMON_WRITE istisnası yok.

## Dosya modeli

`src/storage/notes_store.py` → `NotesStore`. Varsayılan kök storage modülünün proje kökünden türeyen `data/notes/`; `SINYALCI_NOTES_DIR` ile değiştirilebilir. Her not `<UUID>.md`; YAML frontmatter `id,title,tags,created_at,updated_at`, ardından kayıpsız UTF-8 gövde. Başlık 160 karakter, 20 etiket ×40 karakter, gövde 200 KiB, dosya 240 KiB. Etiketlerde Unicode NFC + casefold tekilleştirme. Başlık değişince dosya adı sabit kalır.

Yazma: `.notes.lock` flock → SHA-256 revision karşılaştırması → 0600 geçici dosya + fsync → atomik os.replace. Eski revizyon 409 NOTE_CONFLICT. Silme `.trash/<UUID>--<benzersiz>.md` altına taşır. Symlink, yol geçişi ve normal dosya olmayan girişler reddedilir. Bozuk dosya listeden ayrılır ve tanı sayacıyla bildirilir; silinmez. Klasör yalnız ilk yazmada oluşur. Harici eşzamanlı editörler flock'a uymayabileceği için onlarla mutlak yarış garantisi yoktur.

`vault/` ajan mimari hafızasıdır; kullanıcı notlarından ayrıdır. Markdown dosyaları statik sunulmaz. Ek SQLite/JSON indeks, watcher veya periyodik tarama yok.

## REST API

`src/api/notes_routes.py` bağımsız router; `src/api/main.py` içinde include.

| Yöntem | Yol | Açıklama |
|---|---|---|
| GET | `/api/v1/notes?q=&tag=&offset=&limit=` | Metadata items, total/has_more, available_tags, bozuk dosya bilgileri |
| GET | `/api/v1/notes/{id}` | Metadata + content + revision |
| POST | `/api/v1/notes` | title/tags/content → 201 |
| PUT | `/api/v1/notes/{id}` | title/tags/content/revision → 200 |
| DELETE | `/api/v1/notes/{id}` | JSON revision → 204, çöp dizinine taşı |

Yanıtlar no-store; rotaya özel `BoundedNotesRoute` JSON parse öncesi Content-Length/chunked akışı 256 KiB'de sınırlar (413). Çok yoğun JSON kaçışları daha küçük gerçek gövdelerde de bu isteğin sınırına ulaşabilir. Dosya işlemleri sync route/threadpool üzerinden; ticaret event loop'una yeni bloklayan iş eklenmez.

## Frontend ve kayıp önleme

`ui/notes/notes_state.js` durum/API; `notes_page.js` orkestrasyon; `notes.css` yalnız `#tab-notes` kapsamlı. Kaynak Markdown editörü ve whitespace koruyan güvenli metin görünümü vardır; zengin Markdown renderer yok. Kullanıcı metni textContent/value ile gösterilir; ham HTML çalıştırılmaz.

Açık Kaydet/Vazgeç; Ctrl/Cmd+S editörde; etiket chip ekle/sil; başlık arama + etiket filtresi + Daha fazla yükle. Yeni not ilk Kaydet'e kadar yalnız taslak. Dirty not/sekme/watchlist geçişinde onay; iptal kokpit sembolünü değiştirmez. Yazma sürerken girdiler readOnly ve tekrar yazma/geçiş kilitlidir. Ağ/yanıtı belirsiz POST'ta kör tekrar kapalı, taslak korunur ve liste mutabakat için yenilenir. 409'da taslak korunur; Yenile seçili not revizyonunu yeniden okur.

Liste/detail ayrı `ViewRuntime.latest()` kapısı kullanır; yeni seçimde önceki detail temizlenir. Düzenleme/oluşturmada GET'ler geçersizleştirilir. Çıkışta bekleyen arama debounce'u iptal edilir. Notlar açılmadan API çağrısı, polling veya WS olayı yok.

## Doğrulama ve operasyon sınırı

TDD: `tests/test_notes_store.py`, `test_notes_api.py`, `test_notes_edge_cases.py`, `test_ui_notes_page.py`, `test_ui_notes_runtime.py`; Node `tests/ui_notes_page.test.cjs`.

Gerçek Chromium: izole `8018`, `--lifespan off`, `tests/conftest.py` geçici verileri; oluştur/GET readback/düzenle/etiket filtrele/409/eski taslağı watchlist geçişinde koru/reload/sil geçti. 1440 ve 390 px: sayfa yatay taşması ve JS exception yok. Ekran görüntüleri görsel incelendi. Canlı işlem döngüsü, piyasa akışı ve gerçek admin/uzman tarayıcı oturumları bu izole testle doğrulanmış sayılmaz; auth rolleri gerçek AuthGate API testleri ve Node arayüz testleriyle kapsanır.

**Fast deploy ile canlıya alındı (07.12).** Docker/Coolify build ve bağımlılık kurulumu yapılmadı; `/opt/data/Sinyalci_Mumcu` mevcut dizinindeki uvicorn süreci SIGTERM ile yenilendi, `run_server.sh` yeniden başlattı. Yerel ve HTTPS üzerinde admin CRUD + disk/trash readback, izinli uzman GET / yazma 403, izinsiz 403, girişsiz 401, eski revizyon 409 ve ortak kabuk doğrulandı. Geçici QA hesapları ve yalnız QA notu temizlendi. Piyasa/pozisyon/özet uçları 200; ticaret verilerine test satırı eklenmedi.

`/opt/data`, Docker named volume `f52hwptu6x4rwnl3htlqcq5q_hermes-data` üzerinde ext4 kalıcı mount; not kökü 0700 ve dosyalar 0600. `data/` Git dışıdır. `scripts/notes_backup.py` aktif + trash dosyalarını SHA-256 manifestli atomik ZIP olarak `/opt/data/backups/sinyalci-notes/` altına yedekler; geçici dizinde geri okuyarak doğrular. İki yedekleme testi aktif/trash geri yüklemeyi ve symlink reddini doğrular. Günlük 02:15 UTC (05:15 TSİ) sıfır-LLM Hermes cron `b730f0bd69a7`, köprü `/opt/data/scripts/sinyalci_notes_backup.py`. İlk gerçek yedek boş depo ile oluşturulup doğrulandı. Bu **aynı volume üzerinde yerel yedektir**, ayrı sunucu/offsite felaket kurtarma değildir; otomatik saklama süresi budaması yoktur. Testler gerçek not köküne yazmaz (`tests/conftest.py` env izolasyonu).

İlgili: [[04_Gelisme_ve_Hafiza/Notlar_Veri_Kaybi_ve_Istek_Yarisi_Korumalari]] · [[04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu]]
