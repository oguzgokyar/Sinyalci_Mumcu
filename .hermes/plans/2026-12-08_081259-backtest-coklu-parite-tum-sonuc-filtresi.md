# Backtest Çoklu Parite ve Tüm Sonuç Görünümü Implementation Plan

> **For Hermes:** Use subagent-dev-orchestration skill to implement this plan task-by-task.

**Goal:** XAUUSD + EURUSD gibi birden fazla parite seçildiğinde Backtest Lab sonuç alanındaki grafik, istatistikler, A/B analizi, kırılımlar ve işlem incelemesini yalnız bu seçime göre güncellemek.

**Architecture:** Grafik-özel tekli filtre yerine ortak sonuç seçimi ve atomik sonuç snapshot'ı. Basit arayüz filtresi değil, mevcut Python değerlendirme fonksiyonlarını tekrar kullanan salt-okunur sonuç analiz servisi. Kayıtlı koşular yeniden simüle edilmeyecek, veritabanındaki sonuç/deney kararı değişmeyecek. Tümü özgün kayıtlı sonucu geri getirecek.

**Tech Stack:** FastAPI sync GET, mevcut Registry/DuckDB, mevcut NumPy/istatistik fonksiyonları, vanilla JS, LightweightCharts, pytest + Node VM.

**Durum:** Analiz ve plan; uygulama yapılmadı. Yalnız bu markdown oluşturuldu; kod/config/vault değişmedi, test çalıştırılmadı. Önceki turdaki doğrulama kaydı: 755 pytest passed + önceden mevcut 1 hata, ilgili 69 Node passed; bu turda yeniden ölçülmüş baz çizgisi değildir.

**Yerine geçtiği kapsam:** `.hermes/plans/2026-12-08_074633-backtest-sonuc-grafigi-parite-filtresi.md` içindeki “yalnız grafik, kartlar ve replay değişmez, tek seçim” kararları bu yeni istek için kaldırılır. Eski özellik `83b0fb2` ile uygulanmıştır; geri kalan eski araştırma planları bu işin bağımlılığı değildir.

---

## 1. Analiz: mevcut kod ve değişiklik gereksinimi

Kodla doğrulanan öncüller:

- `ui/bt.js`: `equityView.selectedSymbol` ve `btLabSetEquitySymbol` yalnız grafiği değiştiriyor; mevcut açıklama özellikle kartların tüm koşuya ait olduğunu söylüyor. `ui/index.html` `btlab-equity-symbol` tekli select. Bunlar yeni talebi karşılamıyor.
- `ui/bt.js:245–262`: `summaryCards` yalnız sayı/toplam değil, güven aralığı, rastgele tabana fark, maliyet duyarlılığı ve muhasebe doğrulaması gösteriyor. İki paritenin kart değerleri toplanamaz; örneğin beklenti ve kazanma oranı işlemler üzerinden yeniden hesaplanmalı.
- `src/backtest/eval/metrics.py:9–57`: kapalı işlem sıralaması, temel metrikler, düşüş ve sembol/yıl/saat/yön/çıkış kırılımları mevcut.
- `src/backtest/pipeline.py:34–57`: `summarize_run` net/brüt, günlük blok bootstrap güven aralığı, aynı maliyetli rastgele taban ve maliyet duyarlılığını hesaplıyor. JavaScript'te ikinci istatistik motoru yazılmayacak.
- `src/backtest/pipeline.py:84–102`: `compare_trades` Δ güven aralığı, walk-forward ve K8 kararı üretiyor. Boş tarafları kontrol etmeden çağırmak sıfırı gerçek beklenti gibi gösterebilir; alt küme servisinde veri yetersizliği açık işlenmeli.
- `src/backtest/pipeline.py:190–198`: kayıtlı trades ham `r_net` taşırken summary `spec.cost_mult` ile hesaplanabiliyor. Yeni servis kart/grafik/A-B için tek maliyet-normalizasyonu kullanmalı; maliyeti iki kez uygulamamalı.
- `src/backtest/runner.py:276–285`: V3 `accounting.ok`, tüm koşunun bakiye ve günlük defter mutabakatıdır. Seçili paritelere özgü günlük defter yok; V3 onayı alt kümeye kopyalanamaz.
- `src/backtest/runner.py:230–231`: engellenen kayıtlar `time` ve motorun blocked alanlarıyla kaydediliyor. Seçili sembollerle eşleşenler filtrelenir; sembolsüz eski kayıtlar seçime mal edilmez, kapsam eksikliği belirtilir.
- `ui/bt.js:543–562`: replay listesi A kolunun son 400 satırını gösteriyor, B'de eksik olmayı işaretliyor. Yeni seçim önce tüm kayıtları filtrelemeli, sonra görüntü sınırını uygulamalı. Hesap kaynağı hiçbir zaman 400 satırlık liste olamaz.
- `ui/bt.js:577–595`: replay koşu kimliğini `st.shown.runId` üzerinden alıyor. B işlemlerini listeye katınca satırın gerçek runId'si açık taşınmalı; aksi halde B işlemi A context'iyle sorgulanır.
- `src/api/bt_routes.py:210–219`: deney specs YAML'den gelir, eksik olabilir; `runs` özet listesi spec içermez. Semboller için seçilen A/B run detail kaydı esas kaynak olmalı; güncel YAML geçmiş koşunun spec'i yerine geçmez.
- `src/security/permissions.py:55`: `/api/v1/bt/` GET uçları `btlab` sayfasına bağlı. Yeni GET'ler aynı izinle çalışmalı; girişsiz ve izinsiz erişim testleri korunmalı.

Okunan hafıza: `vault/01_Mimari/Backtest_Lab_Mimarisi.md`, `vault/04_Gelisme_ve_Hafiza/Backtest_Sonuc_Parite_Filtresi_2026-12-08.md`. Kod, kayıtların önündedir.

## 2. Önerilen kullanıcı deneyimi

Sonuç başlığında ortak **Sonuç pariteleri** kontrolü:

- Checkbox/çiplerle çoklu seçim; Tümünü seç / Temizle.
- Seçenekler koşunun/iki kolun kayıtlı spec sembolleri ve veri sembollerinden oluşur; XAUUSD/Forex dışı NAS100 gibi enstrümanlar da korunur.
- Başlangıç ve koşu/deney değişiminde **Tümü**.
- Örnek: **XAUUSD ✓ EURUSD ✓** → bu iki paritenin birleşik net R eğrisi, bu iki paritenin işlem toplamı, kazanma oranı, beklentisi ve diğer tüm sonuçları.
- Her checkbox değişiminde anlık istek yerine **Uygula** düğmesi. Taslak seçim ile uygulanan seçim ayrı tutulur; ekranda daima uygulanan kapsam yazılır.
- Temizle taslağı boşaltır; boş seçimde Uygula pasif, “En az bir parite seçin”. Son başarılı görünüm boş seçim yüzünden sessizce Tümü'ne dönmez.
- Yükleme sırasında tüm sonuç alanında tek loading durumu; kartları başka seçim, grafiği eski seçim bırakacak karma render yok.
- Filtrelenmiş görünümde rozet: **“XAUUSD + EURUSD · Kayıtlı koşunun seçili parite sonuçları”**.
- Açıklama: “Bağımsız yeniden backtest değildir; diğer pariteler çıkarılarak yeniden emir simülasyonu yapılmaz.”

### Ortak filtreye tabi alanlar

| Alan | Davranış |
|---|---|
| İşlem, kazanma oranı, net beklenti ve GA | Seçilen kapalı işlemlerden yeniden hesapla |
| Toplam R, maksimum düşüş, PF | Seçilen işlemlerin kronolojik birleşiminden hesapla; sembol DD'lerini toplama |
| Brüt sonuç / maliyet ×1 / ×1.5 / ×2 | Aynı seçili trades üzerinden mevcut fonksiyonla |
| Rastgele tabana fark | Kaydedilmiş baseline alanları varsa seçili alt kümeden, yoksa hesaplanamadı |
| A/B eğrisi ve Δ/GA | İki kola aynı sembol kümesi; her kolun kendi verisi ve maliyet spec'i |
| Walk-forward | Özgün deney tarih aralığı/pencereleri korunur; içindeki seçili işlemlerle hesapla |
| Sembol/yıl kırılımları | Yalnız seçili işlemler; yıl gruplaması mevcut giriş yılı sözleşmesini korur |
| Engelleme nedenleri | Her iki kolun seçili sembollü blocked kayıtları; eksik sembol alanları kapsam uyarısı |
| İşlem listesi ve tekrar oynatma | Yalnız seçili semboller; A/B kol seçimi, doğru runId, boşta eski çizimi temizle |
| V3 Muhasebe | Filtrede “Seçili işlem PnL toplamı” göster; V3 tutarlı rozeti yok. Ayrı açıklama: V3 yalnız tüm koşuya ait |
| Kabul/red rozeti | Filtrede “Alt küme analizi — keşif amaçlı”; özgün resmi deney kararı yeniden yazılmaz |

**Sayfa kapsamı sınırı:** Ortak filtre Sonuç ve onun işlem inceleme/replay alanına uygulanır. Veri kapsama haritası, yeni deney formu, karar defterinin tüm deney listesi, holdout kontrolleri ve canlı son 21 gün monitörü bağımsızdır; bunları seçili geçmiş koşuya göre filtrelemek yanlış olur. Bu alanlar açıkça “sonuç filtresinden bağımsız” kalır.

## 3. Analiz ve karar bütünlüğü

1. Filtreli A/B için hesaplanan geçici K8 değerlendirmesi gösterilebilir ancak **“Keşif amaçlı alt küme değerlendirmesi”** etiketli olmalı. Çok sayıda sembol kombinasyonu deneyip iyi sonucu seçmek yeni ön kayıt/holdout kanıtı değildir.
2. Resmi karar/verdict, trial_count, holdout_used, registry ve rapor dosyaları değişmez. Karar defteri özgün kararı korur. Filtre altında resmi genel kararı seçili alt kümeye aitmiş gibi gösterme; gerekirse bilgi açıklamasında “Özgün deney kararı” olarak ayır.
3. Bir A/B kolunda kapalı işlem yoksa Δ/GA/alt küme kararı “yetersiz veri”; diğer kolun kendi metrikleri görünür. İki kol da boşsa her bölüm açık boş durum döndürür; NaN/Infinity JSON'a çıkmaz.
4. Başlangıç sıfırından düşüş hesaplanır. Grafik aynı saniyeye tek son toplam noktası koyar; DD işlem bazında eşzamanlı kapanış sırasına duyarlıdır. Var olan metrik sözleşmesi korunur ve testlenir; toplu-zaman DD yeniden tanımlaması bu kapsamda yapılmaz.
5. Tümü özgün kayıtlı sonuçları gösterir; eski kayıtta maliyet ya da eksik baseline yüzünden hesap/seri tutarsızlığı bulunursa saklama. Tümü ↔ bütün sembollerin açık seçimi eşdeğer olmalı; canonical seçim bütün evreni kapsıyorsa Tümü yoluna indirgenir. Tarihi rapor düzeltmesi ayrı onay ister.

## 4. Teknik tasarım (önerilen yeni API ve dosyalar)

### Salt-okunur servis

Yeni `src/backtest/result_view.py`:

- `build_run_result_view(run, symbols)` ve `build_experiment_result_view(run_a, run_b, experiment, symbols)`; Registry I/O route katmanında.
- Semboller kullanıcı gönderdiği sembol evreniyle doğrulanır; normalize edilmiş benzersiz/sıralı tuple cache anahtarı olur. Bilinmeyen sembol 422; eksik koşu/deney 404; henüz sonuçsuz deney 409.
- Ham trades ve blocked değişmez; filtrelenmiş kopyalar. Maliyet dönüşümü tek yerde bir kez; `summarize_run` ve `compare_trades` aynı etkin R listesiyle beslenir.
- Yanıt sözleşmesi: `selection`, `source` (runId'ler/dönem/sürüm), `arms` (summary/equity), `comparison`, `availability`, `warnings`. İşlem verileri için UI'da başlangıçta alınan tam trades/blocked snapshot'ı kullanılabilir; API response aynı kaynağa bağlı olmalı. Kaynak eşleşmiyorsa render reddedilir.
- Seçili PnL toplamı üret; alt küme için accounting.ok üretme. Filtreli blocked_counts ayrı kurulur.
- Saf mevcut metrik fonksiyonlarının davranışını değiştirmeden boş/eksik alanları güvenli ele alan adaptör. Mevcut seed ve bootstrap tekrar sayıları korunur.

Yeni önerilen GET uçları `src/api/bt_routes.py` içinde:

- `/api/v1/bt/runs/{rid}/result-view?symbol=XAUUSD&symbol=EURUSD`
- `/api/v1/bt/experiments/{code}/result-view?symbol=XAUUSD&symbol=EURUSD`

İsimler henüz uygulamada yoktur; yeni sözleşmedir. GET olmak uzman salt-okunur sayfa iznini korur. Endpoint'te kayıtlı trades kullanılır; Runner, fiyat indirme, analiz işi başlatma veya registry yazımı yok.

### Yük sınırı

- Hesaplama sync route olarak FastAPI worker thread'inde; event loop'ta NumPy bootstrap çalıştırılmaz.
- Uygula başına tek toplu sonuç isteği; checkbox başına istek/polling yok.
- Süreli, boyutu sınırlı bellek cache'i: önerilen 16 sonuç / 60 saniye; key yalnız sembol değil runId, kaynak spec/hash/created_at ve hesap sürümünü içerir. Deneyde aktif OOS/holdout runId'leri değişince cache değişir. TTL ve kapasite uygulama ölçümüne göre doğrulanır; bunlar henüz benchmark sonucu değildir.
- Bootstrap bellek maliyeti mevcut `n_boot × benzersiz gün` boyutundan gelir. Onay sonrası gerçek büyük koşuda süre/RSS ölç; paralel filtre hesaplarına sınırsız fan-out ekleme. Yeni process pool/Redis/worker kurma. Yük kabul edilemezse uygulamayı sessizce ucuz farklı istatistiğe düşürme; ölçümü bildir.
- Tarayıcıda tekrar seçim için küçük sonuç cache'i; cache key kaynak run'lar + canonical symbols; ağ cevabında latest-ticket denetimi. Sonuç kapısı replay kapısından ayrı kalır.

### UI veri akışı

- `ui/bt.js`: `equityView` yerine ortak `resultView` snapshot (source, appliedSymbols, draftSymbols, raw arms, server view).
- `renderResultView(snapshot)` tek commit ile kart/grafik/Δ/WF/kırılım/verdict/replay listesine aynı kapsamı yazar.
- Başarısız seçim isteğinde eski başarılı görünüm etiketiyle kalır, taslak hata gösterir; yeni seçime aitmiş gibi etiketlenmez. Koşu değişimindeki hata eski koşunun içeriğini yeni başlık altında göstermez.
- Replay satırları `{runId, arm, trade}` taşır. Seçim/kol değişince eski replayGate iptal edilir; görünüm dışı kalan işlem/çizgi ve `lastReplayTrade` temizlenir. Haber context toggle eski işlemi diriltemez.
- A/B listesi için A/B kol düğmeleri; B'ye özgü işlem de görülebilir. Her iki kolun filtrelenmiş kayıtları istatistiklere eksiksiz girer, listeye son 400 satır sınırı yalnız filtre ve kol seçiminden sonra uygulanır.

## 5. TDD uygulama sırası

### Görev 1 — Mevcut sözleşme/baz çizgisi
- Git durumunu ve izin kurallarını tekrar oku; ilgisiz değişiklikleri koru.
- `tests/conftest.py` izolasyonunu doğrula; `PYTHONPATH=.` ile başlangıç suite çalıştır. Önceden mevcut `test_get_strategy_config` hata kaydı güncel mi ölç; kullanıcı config'ini değiştirme.
- Tümü view/parite evreni, tarih ve maliyet semantics fixture'larını kayıtlı spec üzerinden sabitle.

### Görev 2 — Saf alt küme servisinin ilk dikey dilimi
**Yeni:** `tests/backtest/test_result_view.py`, `src/backtest/result_view.py`.
- RED: iki sembol birleşimi için n/WR/E[R]/toplam/PF/DD ve kaynak bozulmazlığı.
- GREEN: mevcut `summarize_run`/metrics adaptasyonu; tekli/çoklu/boş ve açık kayıtlar.
- Sonraki RED→GREEN dilimi: cost_mult bir kez, rastgele veri eksikliği, brüt/maliyet hassasiyeti, alt kümeye V3 onayı sızmaması.
- Fixture: XAUUSD +2R ve EURUSD -1R, dışlanan GBPUSD +10R; seçili toplam 1R, n=2; DD ve oranları bağımsız referans fonksiyonlarla doğrula, önceden sayım iddiası yapma.

### Görev 3 — A/B ve yetersiz veri
- RED→GREEN: aynı symbol set'i iki kol, özgün dönem walk-forward, sabit seed deterministik güven aralığı, eksik/boş kol, alt küme keşif etiketi ve registry/verdict değişmezliği.
- `compare_trades` sonucunu globalde değiştirme; veri yetersizliğini serviste kapsa.

### Görev 4 — GET entegrasyonu ve yetki
**Değiştir:** `src/api/bt_routes.py`.
**Yeni:** `tests/test_bt_result_view_api.py`.
- RED→GREEN: yeni uçlar 200/404/409/422, tekrarlı sembol canonicalization, izinli uzman GET, izinsiz 403, anonim 401, hiçbir yazma/Runner çağrısı olmaması.
- Cache kaynak değişimi, kapasite/TTL ve full-universe → Tümü testleri.

### Görev 5 — Çoklu kontrol + atomik ekran
**Değiştir:** `ui/index.html`, `ui/bt.js`, `tests/test_ui_bt.py`, `tests/ui_bt_equity_filter.test.cjs`.
- Önce RED: çoklu seçim/Uygula/Temizle, aynı scope tüm bölümlere gider, seçilmeyen sembol kart/grafik/tabloya sızmaz.
- Önceki “summary_and_replay_stay_unchanged” testi yeni talebe göre “tüm sonuçlar birlikte değişir” beklentisine dönüşür; eski sözleşmeyi sessizce koruma.
- RED→GREEN: out-of-order yanıtlar, A→B→A, yükleme hatası, Tümü geri dönüşü, yeni koşuda reset, seçimi cache'den getirme.

### Görev 6 — Replay ve sınır durumları
- RED→GREEN: B satırının B runId'siyle context alması; filtre önce 400 sınırı sonra; filtre dışı replay temizliği ve geç yanıtın geri getirememesi.
- Tümü ve açık seçili bütün evren denkliği; eksik spec'li deneyde zero-trade semboller; seçimde histogram/WF ve engel kapsamı aynı.

### Görev 7 — Doğrulama, hafıza ve yayın sınırı

Planlanan komutlar:

```bash
PYTHONPATH=. .venv/bin/pytest tests/backtest/test_result_view.py tests/test_bt_result_view_api.py tests/test_bt_api.py tests/test_auth_access.py tests/test_ui_bt.py tests/test_ui_bt_equity_filter.py -q
node --check ui/bt.js
node --test tests/ui_bt_equity_filter.test.cjs tests/ui_chart_stability.test.cjs tests/ui_event_context.test.cjs
PYTHONPATH=. .venv/bin/pytest tests/ -q
```

- Gerçek Chromium: tek koşu/A-B, XAU+EUR, tek EUR, Tümü; kart toplamları ve son eğri değeri API/bağımsız fixture toplamıyla karşılaştır; işlem/engel/yıl/WF aynı seçime ait olmalı.
- Masaüstü+390 px: checkbox, klavye, Uygula, boş seçim, hata, hızlı seçim; konsol/taşma ve ek istek sayısı kontrolü. Gerçek ekran görüntüsü görsel inceleme.
- Büyük kayıt için endpoint süre/RSS/cache-hit ölçümü; eşzamanlı canlı işleyişe etkisi için health gecikmesini önce/sonra ölç. Sayı uydurma; ölçüm raporla.
- Vault mimari, atomik geliştirme notu, test raporu ve indeks gerçek sonuçlarla güncellenir.
- Kullanıcı ayrıca commit/push/canlıya alma isterse yeni backend route nedeniyle restart etkisi değerlendirilir; statik-only önceki yayın yöntemi bu yeni iş için yeterli değildir. Restart öncesi açık pozisyon yönetim kesintisi riskini açıkça ele al; doğrulama ve geri alma planı olmadan restart yapma.

## 6. Korunan alanlar ve geri dönüş

- Canlı emir motoru, SL/TP/PnL çarpanları, risk ayarları, market feed/ping ve strateji değişmez.
- `src/backtest/pipeline.py` istatistik davranışında genel refaktör yok; gerekirse adaptörle çöz. Yeni API read-only'dir.
- `data/backtest.duckdb`, deney YAML'leri, stored metrics/verdict/trials/holdout kaydı yazılmaz.
- Çalışma ağacında config, auth UI ve mevcut chart testinde ilgisiz kullanıcı değişiklikleri var; uygulama öncesi yeniden kontrol edilir. Yalnız izinli dosya/hunk düzenlenir.
- Geri dönüş: yeni UI ortak filtre akışı ve result-view endpoint modülünü önceki sürüme döndür; eski endpoint'ler korunur, DB migration yok.

## 7. Önerilen kararlar ve kabul ölçütleri

| Konu | Önerilen varsayılan |
|---|---|
| Seçim | Checkbox/çip çoklu seçim + Uygula + Tümünü seç/Temizle |
| Grafik | Seçilen paritelerin birleşik R eğrisi; A/B'de iki kol çizgisi |
| Güncelleme kapsamı | Tüm sonuç verileri + işlem/replay; deney formu ve canlı monitör hariç |
| İstatistik | Mevcut Python fonksiyonları, tek read-only toplu GET |
| Alt küme kararı | Keşif amaçlı; resmi deney kararı değişmez |
| Muhasebe | Seçili PnL toplamı; global V3 onayı taşınmaz |
| Boş seçim | Uygula pasif; sessiz Tümü dönüşü yok |
| Yeni koşu/deney | Tümü'ne sıfırla |
| Sembol karşılaştırması | Ayrı sembol çizgileri değil birleşik sonuç; ayrı çizgi özelliği sonraki kapsam |

Kabul: XAUUSD+EURUSD seçildiğinde bütün sonuç bölümleri aynı iki pariteye ait, başka sembol sızıntısı yok; metrikler tam işlem listesiyle uyuşuyor; istatistik/maliyet tekrar uygulanmıyor; A/B ve replay doğru kola ait; genel resmi sonuçlar değişmiyor; boş/eksik veri dürüstçe gösteriliyor; eski cevap yeni seçimi ezmiyor; tüm ilgili testler ve browser kontrolleri kayıtlı, bilinen baz hataları ayrı raporlu.
