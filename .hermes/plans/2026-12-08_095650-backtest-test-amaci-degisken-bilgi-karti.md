# Backtest Sonuç — Testin Amacı ve Değişkenleri Bilgi Bölümü Implementation Plan

> **For Hermes:** Use subagent-dev-orchestration skill to implement this plan task-by-task.

**Goal:** Açık sonuçta neyin, neden ve hangi ayarlarla test edildiğini; A ile B arasındaki gerçek farkı ve seçili parite kapsamını sade Türkçe açıklamak.

**Architecture:** Mevcut result-view yanıtına kayıtlı koşu üst verisinden türetilen `test_info` ekle. UI Sonuç başlığının altında açık bir “Bu test neyi ölçüyor?” kartı gösterir; amaç, kontrol/adayı, değişkenler ve sabit koşulları ayırır. Kaynak güncel canlı ayarlar veya değişebilen YAML değil, gösterilen run kayıtlarıdır. LLM çağrısı, yeni backtest, DB yazımı ve ek metadata endpoint'i yok.

**Tech Stack:** Mevcut Python/FastAPI result-view servisi, vanilla JS/HTML, pytest, Node VM, gerçek Chromium.

**Durum:** Plan; henüz uygulama yok. Bu turda yalnız bu plan dosyası yazıldı. Kod/config/vault değişmedi, test çalıştırılmadı. Son doğrulama kaydı 767 passed + mevcut 1 hata; bu turun ölçümü değildir.

---

## 1. Analiz ve kodla doğrulanan bulgular

- `ui/index.html` `#btlab-result`: sonuç başlığı, karar, sayısal kartlar, ortak çoklu parite seçimi ve grafik var; amaç/değişken açıklaması yok.
- `ui/bt.js` `commitResultView`: koşu/deney ve filtre değişiminde ortak render noktası. Bilgi kartı aynı snapshot ile güncellenirse eski koşunun açıklaması yeni sonuca karışmaz.
- `src/backtest/result_view.py`: kayıtlı koşular zaten elde; `source`, `arms`, `selection`, `comparison`, `formal_verdict` üretir. `test_info` burada üretilebilir. Yeni bilgi için ağ isteği gerekmiyor.
- `src/backtest/spec.py:21–33`: kayıtlı spec `description`, `symbols`, `start/end`, `cadence_min`, `include_forming`, `kv`, `cost_mult`, `seed`, `unlock_holdout` taşır.
- `src/backtest/pipeline.py:168–171`: etkin KV = `{**kv_base, **spec.kv}`. `extra.kv` kayıtlı etkin snapshot'tır; tarihsel açıklama için `{**extra.kv, **spec.kv}` kaynak alınır. Bugünkü varsayılanlardan eksik tarihsel değeri doldurma.
- `src/api/bt_routes.py:244–274`: aday hipotezi B `spec.description` alanına yazılır; registry taslakta `result.hypothesis` de içerir. Ancak gerçek E19 tamamlanmış sonucunda hypothesis alanı yok, A/B descriptions mevcut. Dolayısıyla hipotezin her zaman registry'de kaldığı varsayılamaz.
- `src/api/bt_routes.py` deney detayındaki `specs` güncel YAML'leri okur. Geçmiş koşu aynı E01/E19 koduyla tekrar çalıştırılabilir; bilgi kartı bunlara dayanamaz.
- `src/backtest/catalog.py`: aday etiketleri/açıklamaları sağlar fakat bugünkü kataloğun amacı eski koşuda gerçekten sınanan değişikliği kanıtlamaz. Yalnız ikincil başlık yardımı; veri farklarının önüne geçmez.
- Gerçek read-only örnek: E19 holdout A #43 description “Kontrol — canlı R bandı 1,0–4,5 ATR…”, B #44 “Aday — R bandı 3,0–5,0 ATR…”. Başlık/description ile frozen etkin ayar farkları birlikte doğrulanabilir.

Okunan hafıza: `vault/04_Gelisme_ve_Hafiza/Backtest_Coklu_Parite_Tum_Sonuclar_2026-12-08.md` ve ilgili Backtest Lab mimarisi/skill. Önceki çoklu filtre sözleşmesi korunur.

## 2. Kullanıcıya gösterilecek bölüm

**Yer:** Sonuç başlığının hemen altında, sayısal sonuçlardan önce. İlk bakışta anlaşılabilir açık kart; uzun teknik ayrıntılar `details/summary` altında.

### Üstte sade özet

**Bu test neyi ölçüyor?**

1. **Amaç:** Kayıtlı deney/koşu açıklaması. Eksikse “Bu kayıt için test amacı belirtilmemiş.” Sonuçlara bakarak amaç uydurma veya başarı iddiası üretme.
2. **Kontrol ve aday:** A kontrol açıklaması; B aday açıklaması. Tek koşuda yalnız ilgili kol/koşu gösterilir, karşılaştırma yoksa “Tek koşu; bu görünüm bir A/B karşılaştırması değildir.”
3. **Değişenler:** Gerçek kayıtlı farklar sade etiket ve A → B değerleriyle. Örn. “İzin verilen stop uzaklığı (ATR): alt sınır 1,0 → 3,0; üst sınır 4,5 → 5,0.” Birden çok değişiklik varsa hepsi görünür, “Tek değişken” diye sunulmaz.
4. **Test koşulları:** Tarih aralığı (bitiş hariç), test edilen tüm pariteler, karar sıklığı, maliyet çarpanı ve kaydedilmiş strateji/SL/lot gibi önemli sabitler.
5. **Görüntülenen kapsam:** Tümü veya XAUUSD + EURUSD; filtre değişince bu satır güncellenir, özgün test amacı/değişkenleri değişmez. “Bu seçim kayıtlı sonucun alt kümesidir, yeni test değildir.”

### Örnek görünüm (E19 için şema; uygulamada kayıttan üretilecek)

- Amaç: Sweep+CHoCH stratejisindeki stop uzaklığı bandını karşılaştırmak.
- A: 1,0–4,5 ATR; B: 3,0–5,0 ATR.
- Değişenler: alt ve üst ATR sınırı.
- Ortak koşullar: iki kayıtta eşit olduğu doğrulanan ayarlar, karar sıklığı ve tarihler.
- Görüntülenen kapsam: XAUUSD + EURUSD; özgün koşu paritelerinden seçili alt küme.

**Önemli:** E19 başlığındaki “canlı” kelimesi bugünkü canlıyla eşitlik iddiası değildir. “Koşu kaydındaki kontrol” etiketi kullanılır; bugün canlı motorda farklı ayar olabilir.

## 3. Kaynak ve veri sözleşmesi

Yeni önerilen `test_info` alanı (`RESULT_VIEW_VERSION` artırılır):

- `mode`: run / experiment.
- `purpose`: text + source + available. Description serbest metni hipotez sayılmadan “Kayıtlı açıklama” olarak etiketlenebilir.
- `arms`: run_id, arm, description, start/end, symbols, cadence, forming flag, cost, commit/spec_hash; yalnız güvenli alanlar.
- `differences`: path, Türkçe label, A/B değeri, değer mevcutluğu ve source.
- `shared_conditions`: yalnız iki tarafta bilinen ve eşit olan koşullar.
- `warnings`: eksik snapshot/açıklama, birden fazla değişken, eşit parametreler fakat farklı kod, dönem/parite farkı, çözülemeyen alanlar.
- `provenance`: “Kayıtlı koşu ayarları”, runId/commit/hash kısa görünümü.

### Fark kuralları

1. Etkin KV birleştirilir; JSON içeren izinli ayarlar (chain_experiment_config, market_calendar_guard, circuit_breaker_config, signal_lifecycle_config) parse edilip alan bazında karşılaştırılır. JSON key sırası fark sayılmaz; liste sırası semantik bilinmiyorsa normalize edilmez.
2. Eksik ≠ false/0. Bir taraf eksikse “Kaydedilmemiş” gösterilir, kesin davranış farkı diye yorumlanmaz. Bozuk JSON açıklanır; sessizce varsayılana düşülmez.
3. Parametre karşılaştırmasında name/arm/description/unlock_holdout/seed gibi kimlik ve yönetim alanlarını strateji değişkeni sayma. Seed değişirse tekrarlanabilirlik notu; dönem/parite/cadence/cost/include_forming farkları açık test koşulu farkıdır, gizlenmez.
4. `git_commit` farklıysa “Kod sürümü farklı; parametre farkları tek başına tüm değişikliği açıklamaz.” `+dirty` varsa kaynak tam sabitlenmiş gibi sunma. E20/E21 gibi kod değişiklikli deneyde “Ayar farkı bulunamadı” ancak “aynı test” anlamına gelmez; açıklama+kod farkını göster, Git diff taraması otomatik yapılmaz.
5. Tek koşu A/B kardeşini tahmin etmez; yalnız kendi kayıtlı açıklama/parametreleri. İlgili deneyi açmak sonraki özellik olabilir.
6. Güvenli allowlist: görünüm için bilinen strateji/risk/takvim/maliyet alanları. Tüm KV/extra dump etme; bilinmeyen alan adının token/secret içermemesi tek başına güvenli sayılmaz. İzinli olmayan farklar varsa sayısı ve “Ayrıntısı gösterilmeyen kayıt alanları var” notu, değerleri yok.
7. Kart içeriği `esc`/textContent ile render; kayıtlı description/başlık/config metni HTML/JS olamaz. LLM veya harici ağ yok.

## 4. Dosyalar ve uygulama sırası

### Görev 1 — Saf açıklama üreticisi (TDD)
**Yeni:** `src/backtest/test_info.py`, `tests/backtest/test_test_info.py`.
- İlk RED→GREEN: tek koşunun kayıtlı description, zaman/symbol/cadence alanlarını güvenli döndür.
- İkinci RED→GREEN: A/B etkin KV farkı, JSON alan bazlı ATR alt/üst, eşit alanlar.
- Üçüncü RED→GREEN: eksik/bozuk snapshot, yalnız kod farkı/+dirty, description eksik, birden çok değişken, farklı dönem/parite, yetkisiz KV değeri sızıntısı ve kaynak değişmezliği.
- Fixture E19 benzeri sentetik frozen A/B; mevcut canlı KV, catalog veya YAML'yi değiştirince sonuç değişmemeli.

### Görev 2 — Result-view entegrasyonu (TDD)
**Değiştir:** `src/backtest/result_view.py`, `tests/backtest/test_result_view.py`, `tests/test_bt_result_view_api.py`.
- RED: run ve experiment yanıtında test_info kaynağı doğru runId'ler; OOS/holdout doğru kayıtlar; filtrede bilgi içeriği sabit ve selection ayrı.
- GREEN: build fonksiyonlarına üreticiyi ekle; hesap sürümünü artır, mevcut cache'e dahil et. İstatistik hesaplarına dokunma; yeni API route gerekmez.
- API JSON uyumu, auth 401/403 ve eski sonuç metriklerinin değişmediği regresyonu doğrula.

### Görev 3 — Bilgi kartı UI (TDD)
**Değiştir:** `ui/index.html`, `ui/bt.js`, `tests/test_ui_bt.py`, `tests/ui_bt_equity_filter.test.cjs`.
- Yeni ID önerileri: `btlab-test-info`, `btlab-test-info-details`.
- Önce RED: başlığın altında kart, amaç/kontrol/adayı, gerçek değişken A/B satırları, tek koşu boşluğu ve güvenli HTML escaping.
- GREEN: `commitResultView` içinde tek renderer. Parite filter apply yalnız kapsam satırını etkiler; taslak seçim bilgi kartında uygulanmış gibi gösterilmez.
- Sonraki RED→GREEN: hızlı run/experiment/filter yarışı, istek hatasında eski uygulanan bilgi korunması, ilk yükleme hatasında eski kart temizlenmesi. `failResultLoad` temizliği unutulmaz.
- Ayrıntı native details; mevcut input ID'leri korunur, grafik/kart yeniden başlatma veya ölçü sıfırlama eklenmez.

### Görev 4 — Doğrulama ve kayıt

```bash
PYTHONPATH=. .venv/bin/pytest tests/backtest/test_test_info.py tests/backtest/test_result_view.py tests/test_bt_result_view_api.py tests/test_ui_bt.py tests/test_ui_bt_equity_filter.py -q
node --check ui/bt.js
node --test tests/ui_bt_equity_filter.test.cjs tests/ui_chart_stability.test.cjs tests/ui_event_context.test.cjs
PYTHONPATH=. .venv/bin/pytest tests/ -q
```

- Gerçek read-only #43/#44 E19 ve tek koşu #49 ile üretilen metni frozen spec/extra ile karşılaştır. E20/E21 gibi kod farkı ve description eksik örneklerle doğrula.
- Gerçek Chromium desktop1440/mobil390: metin sarma, details aç/kapa, filtre/run geçişi, 0 JS hata ve yatay taşma; ekran görüntüsünü görsel incele.
- Ek endpoint/LLM/per-checkbox isteği yokluğunu Network ile doğrula. İstatistik çıktıları ve trades sayısı önceki sürümle aynı kalmalı; yalnız açıklama eklenir.
- Önceden mevcut haber ayarı test hatasını ayrı raporla; kullanıcı config'ini değiştirme. Başarı sayısı çalıştırılan sonuçlardan yazılır.
- Uygulama sonunda `vault/01_Mimari/Backtest_Lab_Mimarisi.md`, atomik geliştirme notu, `vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md`, `vault/00_Index.md` güncellenir.
- Commit/push/deploy yalnız ayrıca istenirse. Backend açıklama alanı eklendiği için yayın kontrollü restart gerektirir; mevcut canlı pozisyon yönetimi etkisi ayrıca değerlendirilir.

## 5. Riskler ve sınırlar

- Dürüstlük önceliği: eksik amaç = belirtilmemiş; catalog'dan özgün hipotez uydurmak yok. “Test başarılı / canlıya uygundur” metni bu bilgi kartında üretilmez.
- Serbest description ile gerçek ayarlar çelişirse ikisi açık ayrılır; ayar satırı esas doğrulanabilir bilgidir. “Kayıtlı açıklama” tarihsel yorum, “Kaydedilmiş fark” doğrulanmış yapılandırmadır.
- Eski kayıt eksik parametre içeriyorsa bugünkü model varsayılanıyla doldurulmaz; bilinmiyor olarak görünür. Parametreler tüm kod davranışını anlatmaz.
- İlgisiz mevcut config/auth/test değişiklikleri korunur; hedef dosyalar başlangıçta temiz görünüyor, uygulama öncesi tekrar diff kontrolü gerekir.
- Canlı strateji, risk çarpanları, WS/ping, Runner, deney YAML'leri/Registry/trade kayıtları ve resmi kararlar değişmez.
- Geri dönüş: yalnız test_info alanı ve kart renderer/HTML hunks geri alınır; DB migration yok.

## 6. Önerilen kararlar / kabul

| Konu | Önerilen varsayılan |
|---|---|
| Kart | Sonuç başlığının altında açık sade özet + açılır teknik ayrıntı |
| Kaynak | Gösterilen run'ların frozen spec + extra.kv |
| Üretim | Deterministik Türkçe etiket/şablon; LLM yok |
| Amaç yoksa | Açıkça belirtilmemiş; tahmin yok |
| A/B değişkenleri | Gerçek alan farkları + önemli ortak koşullar + kod sürüm notu |
| Filtre | Amaç/değişken sabit; uygulanan kapsam satırı güncel |
| Yeni kayıt düzenleme | Bu aşamada yok; salt-okunur açıklama |

Kabul: Kullanıcı ilk bakışta neyin ölçüldüğünü, A/B farkını, dönem/pariteleri ve mevcut seçimin alt küme olduğunu anlayabilmeli; açıklama doğru koşuya ait ve güvenli olmalı; bilgi yokluğu gizlenmemeli; mevcut çoklu filtre, grafik ve hesaplar değişmemeli.
