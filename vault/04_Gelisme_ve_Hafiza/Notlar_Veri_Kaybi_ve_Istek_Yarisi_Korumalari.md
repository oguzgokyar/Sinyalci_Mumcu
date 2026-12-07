---
title: Notlar — Veri Kaybı ve İstek Yarışı Korumaları
created: 2026-12-07
type: memory
tags: [notlar, regresyon, guvenlik, async]
---

# Notlar — Veri Kaybı ve İstek Yarışı Korumaları

- durum:: uygulandi_yerel
- katman:: ui_api_storage

## İncelemede testle bulunan ve düzeltilenler

- Yeni not seçerken `selectedId` değişip eski `detail` kalırsa, yükleme sürerken Düzenle eski içeriği yeni ID'ye kaydedebilir. Seçim başında detail temizlenir ve görünüm yeniden çizilir; yüklenmeyen not düzenlenemez/silinemez.
- Yenile yalnız listeyi okursa eski revision kalır; 409'dan kurtulmak mümkün olmaz. Yenile seçili not detayını da yeniden okur; yeni düzenleme revizyonu tazedir.
- 201/200 fakat eksik/bozuk JSON yanıtında kaydın başarısız olduğu varsayılamaz. Yanıt kimliği/revizyonu doğrulanır; POST belirsizse çift gönderim kapalı kalır ve taslak korunur.
- Sekmeden ayrıldıktan sonra bekleyen arama debounce'u yeni GET başlatabilir. `beforeLeave` onaylandıktan sonra timer temizlenir ve GET kapıları geçersizleştirilir.
- ASCII olmayan revision `hmac.compare_digest(str,str)` içinde TypeError üretebilir. Revizyon önce tam 64 küçük hex karakter olarak doğrulanır; geçersiz değer 422 olur.
- Unicode surrogate gövde UTF-8 encode sırasında 500 üretebilir. `UnicodeEncodeError` kontrollü doğrulama hatasına çevrilir.
- FIFO gibi normal dosya olmayan `.md` girişini açmak thread'i kilitleyebilir. Normal dosya kontrolü + nonblocking open + fstat kullanılır.
- Dizin okuma hatası ham PermissionError yerine içerik/yol sızdırmayan NoteStorageError ile bildirilir.

## Bağımsız inceleme sonrası ek korumalar

- Arama timer'ı yalnız sekme çıkışında değil yeni/düzenle/seçim/yenile/etiket geçişinde de iptal edilir; yeni taslağı sonradan kapatamaz.
- GET iptali `loadingList/loadingDetail` durumlarını temizler; Daha fazla yükle kilitli kalmaz.
- Oturum hazır olmasını bekleyen etkinleşme callback'i await sonrasında etkin sekmeyi kontrol eder; sayfadan çıkıldıktan sonra GET başlatmaz.
- Liste/detail JSON şekli durum atamasından önce doğrulanır; bozuk GET render çökmesi veya revizyonsuz editör açmaz.
- YAML'ın farklı yorumladığı Unicode satır ayırıcıları ve surrogate karakterleri tek satırlık başlık/etiketlerde reddedilir. Dosya resolve erişim hataları listede izole edilir, detail'de kontrollü storage hatası olur.
- Bu ek turda 3 Node ve 2 Python regresyon testi önce RED, düzeltme sonrası GREEN görüldü.

## Kanıt

Yeni 4 Python sınır testi önce 4 FAIL, düzeltme sonrası PASS. İlk 3 ek Node regresyonu önce 3 FAIL, düzeltme sonrası PASS. Debounce regresyonu önce 1 FAIL, düzeltme sonrası PASS. Gerçek tarayıcı izole CRUD/409/dirty-watchlist/reload/sil testi geçti; masaüstü ve mobil sayfa yatay taşması 0, JS exception 0.

Not: Harici dosya editörleri uygulama flock kilidine uymuyorsa uygulama dışı yarışlara mutlak garanti yoktur. Trash dosyaları otomatik temizlenmez; ilk sürümde çöp kutusu UI'si yoktur.

İlgili: [[01_Mimari/Notlar_Sayfasi_ve_Markdown_Deposu]]
