# Backtest Sonuç Grafiği — Parite Filtresi Implementation Plan

> **For Hermes:** Use subagent-dev-orchestration skill to implement this plan task-by-task.

**Goal:** Backtest Lab → Sonuç grafiğinde Tümü veya tek parite seçildiğinde, kayıtlı koşunun net kümülatif R eğrisini yeniden backtest çalıştırmadan güncellemek.

**Architecture:** Mevcut `/trades` yanıtları zaten eksiksiz yükleniyor. Bu verileri sonuç görünümünün belleğinde tutup seçili sembolün kapanan işlemlerinden eğriyi tarayıcıda hesapla. Tümü için mevcut `/equity` verisini kullan; tek koşu ve A/B aynı seçim/render akışını paylaşsın. Yeni endpoint, veritabanı yazımı veya paket yok.

**Tech Stack:** Mevcut vanilla JavaScript, Lightweight Charts (`addLineSeries`), HTML/Tailwind, Node `node:test` + `vm`, pytest.

**Durum:** Öneri; uygulama onayı bekliyor. Bu turda yalnızca bu plan dosyası yazıldı. Kod değiştirilmedi, test paketi çalıştırılmadı. Node v26.12.1 ve pytest 9.2.0 kullanılabilirliği doğrulandı. Aşağıdaki testler ve başarı koşulları planlanmıştır; gerçekleşmiş sonuç değildir.

---

## 1. Kodda doğrulanan mevcut davranış

- `ui/index.html:1275–1292`: Sonuç alanında koşu seçimi, özet kartlar, A/B grafiği ve kırılımlar var; grafik için sembol seçimi yok. Ekleme ankrajı: `<div id="btlab-equity" class="h-56 w-full"></div>`.
- `ui/bt.js:302–317`, `btLabShowRun`: koşu üst verisi, `/equity` ve **tüm** `/trades` birlikte yükleniyor.
- `ui/bt.js:319–337`, `btLabShowExperiment`: A/B için iki eğri, iki işlem listesi ve B engelleri yükleniyor. `st.shown` A/B eğri/işlem verilerini saklamıyor.
- `src/api/bt_routes.py:353–371`: `/trades` tüm kayıtları döndürüyor. `/equity`, yalnız `status == CLOSED` ve `r_net != null` işlemlerini `exit_time` sırasıyla topluyor, kümülatif sonucu dört ondalığa yuvarlıyor. Eğri dolar bakiye veya yüzde getiri değil, net R toplamı.
- `src/backtest/registry.py:73–85`: işlemler sayfalama olmadan yükleniyor; sonuç filtresi için yeni sorgu gerekmiyor.
- `ui/bt.js:285–300`: grafik her çizimde yeniden kuruluyor. Aynı saniyedeki tekrar noktalarında **ilk** noktayı tutuyor; bu, eşzamanlı kapanışlarda son toplamı eksik gösterebilir. Bu grafikle sınırlı düzeltmede aynı saniyenin **son kümülatif** değeri tutulmalı.
- `ui/bt.js:8–10`: replay istek kapısı var; sonuç yüklemelerinin kendi son-istek koruması yok. Hızlı koşu/deney değişiminde eski yanıtın yeni filtre/verileri ezmesini önlemek bu işin parçası.
- `tests/test_ui_bt.py`, `tests/test_bt_api.py:68–83` mevcut HTML/API sözleşmelerini test ediyor. `tests/ui_chart_stability.test.cjs:325–338` Lab genişlik gözlemcisini test ediyor.

### Okunan proje hafızası

- `vault/01_Mimari/Backtest_Lab_Mimarisi.md`
- `vault/04_Gelisme_ve_Hafiza/Backtest_Haber_Ve_Seans_Denetimi_2026-12-06.md`

Notlar bağlamdır; bu planın teknik öncülleri yukarıdaki kaynak kodla ayrıca doğrulandı. Önceki başka planlar onaylanmış bağımlılık kabul edilmedi.

## 2. Kullanıcı deneyimi ve kapsam

1. Grafiğin hemen üstüne etiketli bir açılır seçim: **Grafik paritesi: Tümü / XAUUSD / EURUSD / …**.
2. İlk açılış ve her yeni koşu/deney için varsayılan **Tümü**.
3. Seçenekleri sabit `SYMS` listesinden değil mevcut koşunun `spec.symbols`, `metrics.net.by_symbol` ve işlem sembollerinden oluştur. A/B'de iki kolun birleşimini kullan. Koşuya dahil olup hiç kapanan işlemi olmayan parite de seçilebilsin.
4. Parite değişimi yalnız grafiği ve grafik açıklamasını günceller. Üst kartlar, kabul/red kararı, Δ, walk-forward, kırılım tabloları ve tekrar oynatma listesi **değişmez**.
5. Açıklama açık olsun: **“Grafik: EURUSD · Kümülatif net R. Özet kartlar ve deney kararı tüm koşuya aittir.”** Tümü seçilince de kapsam belirtilebilir.
6. A/B karşılaştırmasında aynı parite iki kola birlikte uygulanır. Renkler korunur: A mavi, B yeşil. Lejantta kol + seçili sembol görünür.
7. Bir kolda işlem yoksa o kola sahte sıfır çizgisi ekleme; açıklamada “A/B: kapanan işlem yok” yaz. İki kol da boşsa eski eğriyi temizle ve “Bu paritede kapanan işlem bulunamadı” göster.
8. Filtre değiştirirken ağ isteği, yeni backtest, polling veya kalıcı ayar yazımı yapma. İlk sonuç yüklemesindeki mevcut istekler korunur.
9. Dar ekranda kontrol ve etiket satır kırılsın; klavye ile seçim ve görünür label desteklensin. Durum metni için `aria-live="polite"` kullan.

**Kapsam dışı:** Çoklu parite seçimi, parite başına ayrı çizgiler, dolar/sermaye simülasyonu, filtrelenmiş bootstrap/K8 kararı, yeni strateji analizi, CSV dışa aktarım, Sinyaller → Backtest mum grafiğinin değiştirilmesi.

## 3. Hesaplama sözleşmesi

Önerilen yerel yardımcılar (`ui/bt.js` içinde; yeni global modül zorunlu değil):

- `equityForSymbol(trades, symbol)`: kaynak diziyi değiştirmeden `CLOSED`, sembol eşleşmesi, mevcut ve sonlu sayısal `r_net`, geçerli `exit_time` filtresi; kapanış zamanına göre kararlı sıralama; net R birikimi; dört ondalık çıktı.
- `chartPoints(points)`: tarihleri UTC epoch saniyeye çevir; geçersiz noktaları çizime sokma; artan sırala; aynı saniye için son kümülatif değeri tut. Bunu Tümü ve parite çiziminde ortak kullan.
- `renderEquitySelection()`: mevcut sonuç snapshot'ından seçili pariteye göre bir/iki kolu üret, `equityChart` çağır, açıklama/boş durumu güncelle.
- `btLabSetEquitySymbol(value)`: değeri mevcut seçeneklerle doğrula, geçersizse Tümü'ne dön, yalnız yerel render yap. HTML inline handler kullanılacaksa mevcut `Object.assign(window, ...)` ihracına ekle.

Snapshot önerisi: `st.equityView = { selectedSymbol: '', symbols: [...], arms: [{ title, points, trades }] }`. Tek koşuda bir kol, A/B'de iki kol. Bu veri replay state'inden ayrı tutulur.

`ViewRuntime.latest()` ile **ayrı** sonuç kapısı kullan. Bilet `btLabShowRun`/`btLabShowExperiment` başlangıcında alınır, tüm await adımlarından sonra kontrol edilir. Eski yanıt/hata DOM'u veya snapshot'ı değiştiremez. En güncel yükleme sırasında kontrol pasif ve yükleniyor olmalı; hata olursa eski grafiği yeni koşuya aitmiş gibi gösterme. Replay kapısını sonuç kapısı yerine kullanma.

### Sabit test veri sözleşmesi

Fixture sırasız verilsin: EURUSD CLOSED +1.25R (`2025-01-02T11:00:00Z`), XAUUSD CLOSED +2R (aynı zaman), EURUSD CLOSED -0.5R (`2025-01-03T11:00:00Z`), ayrıca OPEN +99R ve CLOSED `r_net=null` kayıtları. EURUSD eğrisi +1.25 → +0.75; Tümü'nün ilk zamanındaki son toplam +3.25, son toplam +2.75 olmalı. Ek fixture aynı saniyede farklı milisaniyeli kapanış içermeli; noktalar saniyeye indirgendikten sonra son toplam korunmalı. Beklenen değerler uygulama sırasında test runner ile doğrulanacak.

Bu görünüm **mevcut portföy koşusundaki sembol katkısıdır**; o sembolle baştan bağımsız koşu yapılmış gibi sunulmaz. İşlem bazlı risk/lot veya portföy kısıtları tekrar hesaplanmaz.

## 4. Uygulama adımları (onay sonrası, TDD)

### Görev 1 — İzole test harness ve hesap sözleşmesi

**Yeni:** `tests/ui_bt_equity_filter.test.cjs`, `tests/test_ui_bt_equity_filter.py`.

- Mevcut `node:test` + `vm` yaklaşımıyla `ui/bt.js` yükle; minimal DOM, `ViewRuntime`, fetch ve LightweightCharts mock'ları kullan. Başka test dosyasının modifiye edilmiş harness'ini kopyalamak yerine bağımsız fixture kur.
- Python wrapper mevcut `tests/test_ui_chart_stability.py` yaklaşımını izlesin; Node yoksa sessiz başarılı sayma.
- Önce `equity_filters_closed_trades_by_symbol`, `equity_sorts_without_mutating_source`, `equity_keeps_final_cumulative_at_same_second`, `equity_ignores_invalid_values` senaryolarını yaz ve mevcut kodda RED doğrula.
- Sonra `ui/bt.js` yerel yardımcılarını ekle; testleri GREEN yap. Özel yardımcıları sırf test için globale açmak yerine dışarı sunulan seçim akışı ve `setData` çıktısını sınamak tercih edilir.

### Görev 2 — Tek koşu parite seçimi

**Değiştir:** `ui/index.html` (yukarıdaki benzersiz grafik ankrajı), `ui/bt.js`, `tests/test_ui_bt.py`.

- Yeni benzersiz ID'ler: `btlab-equity-symbol`, `btlab-equity-scope`.
- Önce `run_defaults_to_all`, `options_come_from_run_not_fixed_watchlist`, `selection_updates_chart_without_fetch`, `summary_and_replay_stay_unchanged`, `empty_symbol_clears_previous_line` testlerini ekle ve RED doğrula.
- Sonuç snapshot'ını kur, HTML label/select/durum metnini bağla; seçenek içeriğini mevcut `esc` yaklaşımıyla güvenli üret. Mevcut ID'leri değiştirme.
- Tümü için mevcut endpoint eğrisini, sembol için eksiksiz `/trades` dizisini kullan. `renderTrades` içindeki son 400 satırlık görüntü sınırını hesaplama kaynağı yapma.
- Node + HTML sözleşme testlerini GREEN yap.

### Görev 3 — A/B ve asenkron güvenlik

**Değiştir:** `ui/bt.js`, yeni Node test dosyası.

- Önce `ab_applies_same_symbol_to_both_arms`, `ab_handles_missing_arm_trades`, `new_result_resets_to_all`, `late_run_cannot_overwrite_experiment`, `late_experiment_cannot_overwrite_run`, `failed_load_does_not_mislabel_previous_chart` testlerini yaz, RED doğrula.
- A/B snapshot'ı ve iki kolun sembol birleşimini bağla. A/B seçenekleri için çalışmanın üst verisinde bulunmayan sıfır işlemli sembolleri gerekiyorsa mevcut run-list metadata'sından al; mevcut listede spec yoksa yalnız deney açılışında iki run metadata GET'i eklemek ayrı kabul gerektirmez, fakat **filtre değişiminde istek olmayacak**. Daha basit tercih: zaten alınan deney nesnesinde spec olup olmadığını uygulama başında doğrula; yoksa iki run üst verisini birlikte yükle ve test et.
- Ayrı sonuç kapısını kur; hata/yükleniyor/başarı durumlarını biletle koru. Yeni sonuç başarıyla yüklenince Tümü'ne dön.
- Mevcut genişlik gözlemcisi ve replay korumasının çalıştığını test et. Bu aşamada grafik nesnesi ömrünü yeniden tasarlama; mevcut remove/create davranışını koru.

### Görev 4 — Regresyon ve gerçek tarayıcı kontrolü

Repo kökünden:

```bash
node --check ui/bt.js
node --test tests/ui_bt_equity_filter.test.cjs tests/ui_chart_stability.test.cjs tests/ui_event_context.test.cjs
.venv/bin/pytest tests/test_ui_bt.py tests/test_bt_api.py tests/test_ui_bt_equity_filter.py tests/test_ui_chart_stability.py tests/test_ui_event_context.py -q
.venv/bin/pytest tests/ -q
```

- Testler onay sonrası önce baz çizgisi, sonra değişikliklerle çalıştırılacak. Test sayısı önceden vaat edilmez; Node alt testleri pytest toplamına ayrıca eklenmez.
- Kimliği doğrulanmış tarayıcıda Backtest Lab aç; tek koşu ve A/B için Tümü → EURUSD → XAUUSD → Tümü dene. Ekrandaki son R toplamını ilgili fixture/kayıtlı işlem toplamıyla karşılaştır.
- Network üzerinden filtre değişiminde **sıfır ek istek** doğrula. Gerçek kayıt üzerinde her seçimi kontrol ederken yeni koşu başlatma veya holdout açma.
- Hızlı koşu/deney geçişi, bir kolda boş sonuç, sekmeden çıkıp dönme, genişlik değişimi; masaüstü ve 390 px mobil genişlikte kontrol et. Konsol hatası ve yatay taşma olmamalı.
- Gerçek tarayıcı ekran görüntüsünü alıp görsel incele. Erişim yoksa bunu doğrulanmadı diye raporla; test mock'unu canlı kanıt sayma.

### Görev 5 — Dokümantasyon ve teslim

**Değiştir:** `vault/01_Mimari/Backtest_Lab_Mimarisi.md`, `vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md`, `vault/00_Index.md`.

**Yeni:** `vault/04_Gelisme_ve_Hafiza/Backtest_Sonuc_Parite_Filtresi_2026-12-08.md` (gerçek uygulama tarihi farklıysa adı uyumlu seç).

- Grafik filtresinin yalnız görünüm olduğu, üst özetin global kaldığı ve eşzamanlı kapanışların son toplamla çizildiği kaydedilir.
- Yalnız gerçekten çalıştırılan testlerin sayısı ve kapsamı yazılır; yeni not indekse bağlanır.
- Kod diff'i kapsam açısından denetlenir. Kullanıcı istemeden commit/push/deploy yapılmaz. Canlıya alma ayrıca istenirse ilgili workflow ile uygulanır ve exact hedef tekrar okunarak doğrulanır.

## 5. Değişiklik sınırı ve riskler

- Mevcut çalışma ağacı temiz değil. `tests/ui_chart_stability.test.cjs` zaten değiştirilmiş; bu plan onu değiştirmeyi gerektirmez, yalnız regresyon olarak çalıştırır. Uygulama öncesi `git status --short` ve hedef dosyaların diff'i yeniden okunur; eşzamanlı değişiklikler geri alınmaz.
- Korunan alanlar: `src/execution/`, `src/smc/`, `src/risk/`, `src/backtest/runner.py`, `config/`, canlı SQLite ve `data/backtest.duckdb`. API davranışı/veritabanı şeması değişmez.
- Maliyet: sembol seçiminde bellekte filtre + kapanış sıralaması ve grafik çizimi; ek worker, sunucu döngüsü, Redis veya dış servis yok. Gerçek süre henüz ölçülmedi; büyük kayıtla uygulamada ölçülüp raporlanır.
- Tümü görünümünde aynı saniyede kapanan işlemler için grafik düzelir; bu değişiklik kayıtlı sonuçların veya rapor metriklerinin değiştiği anlamına gelmez.
- İlgisiz baz çizgisi hataları varsa gizleme veya test silme; kapsamı ayır ve bildir. Eski yanıtın yeni sonucu ezmesi, son toplam uyuşmazlığı veya replay regresyonu teslimi durdurur.
- Geri dönüş: yalnız bu özelliğin HTML/JS/test değişikliklerini geri al; kullanıcı değişikliklerine veya DB'ye dokunma.

## 6. Önerilen kararlar

| Konu | Önerilen varsayılan |
|---|---|
| Filtre biçimi | Tümü + tek parite açılır menü |
| Kapsam | Yalnız sonuç grafiği ve kapsam açıklaması |
| Başlangıç ve koşu değişimi | Tümü |
| A/B | Aynı sembol her iki kola uygulanır |
| Hesap | Kayıtlı kapanan işlemlerin kümülatif net R katkısı |
| Kalıcılık | Yalnız açık sonuç görünümünün belleği; localStorage yok |
| Sunucu yükü | Seçimde sıfır ağ isteği, sıfır yeni backtest |

## 7. Kabul ölçütleri

- [ ] Tümü/tek parite seçimi tek koşuda ve A/B'de çalışıyor.
- [ ] Eğrinin son değeri seçili kapanan işlemlerin net R toplamına eşit.
- [ ] Aynı saniye kapanışları, sırasız kayıtlar ve boş kollar güvenli.
- [ ] Üst kartlar, karar ve replay değişmiyor; bu ayrım kullanıcıya açıkça yazıyor.
- [ ] Filtre değişimi ek istek veya test koşusu başlatmıyor.
- [ ] Eski asenkron yanıt yeni sonucu/filtreyi ezmiyor.
- [ ] İlgili testler ve tam pytest paketi başarılı; gerçek tarayıcı kontrol durumu açıkça raporlanıyor.
- [ ] Vault ve indeks gerçek uygulama sonuçlarıyla güncellendi.
