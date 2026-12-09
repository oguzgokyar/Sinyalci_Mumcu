# Backtest Canlı Strateji Uyumu ve Kalıcı Temizlik — Revizyon 2

> **For Hermes:** Use subagent-dev-orchestration skill for sequential implementation and independent reviews. No implementation is authorized by this planning document alone.

**Goal:** Canlı stratejide etkisi doğrulanmış adayları bırakmak, eski sistem sonuçlarının güncel kanıt gibi kullanılmasını engellemek ve onaylı eski ham sonuç/yorumları arşivsiz silmek.

**Architecture:** Mevcut E08 frozen ön kayıt altyapısını bütün uygun adaylara genişlet; tek referans/uyumluluk sözleşmesini API, CLI, sonuç/replay, rapor ve canlı monitörde uygula. Önce yeni kirlenmeyi kapat, sonra kesin silme manifestini uygula. Canlı işlem stratejisi ve mevcut açık işlemler değişmeyecek.

**Tech Stack:** Mevcut FastAPI, Python, DuckDB, SQLite, vanilla JS, pytest/Node ve Obsidian Markdown. Yeni altyapı/paket/LLM yok.

**Revizyon:** 2026-12-09; yeniden analiz başlangıcı 11:58 UTC, incelenen HEAD `0ee9bde`. Bu belge aynı dosyadaki Rev1'in yerini alır; ayrıca `2026-12-08_102730-backtest-canli-strateji-uyumu-kapsam.md` geçersizdir. Yeni kullanıcı kararı yok: eski ham sonuçlar kalıcı silinecek, arşiv bırakılmayacak. Yakın tarihli kanıtı eksik kayıtların silinmesi ayrıca kapsam kararıdır.

**Bu turdaki sınır:** Yalnız bu plan güncellendi. Kod, canlı DB, vault, deney YAML veya servis değiştirilmedi; job başlatılmadı. İnceleme doğrudan kaynak okuma, AST rota envanteri, read-only DB, git blob karşılaştırması ve mevcut karar günlüğüne dayanır. Tam test suite veya oturumlu tarayıcı bu turda çalıştırılmadı. Vault'un son test raporu 805 passed/0 failed diyor; bu geçmiş kayıt, bu turun ölçümü değildir. Alt ajan sağlayıcısının önceki403 hatası nedeniyle analiz ana oturumda yapıldı, çok-ajan denetimi iddia edilmez.

---

## 1. Önceki plandaki yanlış/eski kabullerin düzeltilmesi

| Rev1 varsayımı | Rev2 doğrulaması |
|---|---|
|52 koşu|56 koşu;53–56 sonradan eklenmiş |
|E08 kodu uygulanmamış|E08 artık gerçek SL/TP/risk adayı; benzersiz kimlik, nested geometri merge, frozen_kv var. Korunacak ve genelleştirilecek |
|Bütün adaylarda A/B snapshot bağımsız alınır|Bu kusur frozen olmayan yollarda sürüyor; E08 bunu kısmen çözmüş |
|Eski news before15/test45 baz hatası var|Başka geliştirme bu testi etkin NewsGuard sözleşmesine düzeltmiş. Güncel rapor805 passed/0 failed; eski hata plana taşınmaz |
|47'nin autopilot kodu bugünküyle aynı|Geometri geliştirmesinden sonra artık aynı değil; sweep/scorer hâlâ aynı, execution/schema/runner farklı |
|Arşivleme seçenek olabilir|Kullanıcı kalıcı silme istedi; ham sonuç yedeği/arşivi oluşturulmayacak |
|Core/policy mismatch her durumda silme gerekçesi|Yanlış: adayın amacı zaten kontrollü policy farkıdır. Yeni sözleşme baseline kimliği ile izinli candidate patch'i ayrı tutacak |
|Git commit eşitliği yeterli|UI/auth commit'i davranış değiştirmeyebilir; +dirty ise değişen kaynaklar bilinmeyebilir. Davranış kaynak manifesti esas |
|Eski ID silinince bütün bağlantılar kapanır|Yeni hash router, paylaşılan linkler, Signals default E19, browser/server cache ve sidecar'lar da denetlenmeli |

## 2. Analiz kapsamı ve güncel canlı referans

### İncelenen yollar
1. `src/backtest/catalog.py`, `spec.py`, `runner.py`, `pipeline.py`, `registry.py`, `result_view.py`, `test_info.py`, `report.py`, `news.py`, `eval/baselines.py`.
2. `src/api/bt_routes.py` bütün20 rotası; `signals_routes.py` backtest/context7 rotası.
3. `scripts/bt.py` run/compare/holdout/report ve `scripts/bt_compare_base.py` eski varsayılan kontrol.
4. `screener_engine.score_bars`, `autopilot_engine` config yükleme/entry shields/zone/geometri/lot/SL-TP; market_calendar actual readers.
5. Lab UI form/yükleme/sonuç/cache/replay, Signals BT default/cache, `ui/router.js` run/experiment/trade deep-link yolu.
6. AuthGate normal uzman ve yeni paylaşım anahtarı yolu; backtest GET izinleri ve admin yazma ayrımı.
7. Vault bütün106 Markdown dosyasının sınıflandırma taraması, aday saf rapor manifesti, karma not referans taraması ve merkezi symlink.

### Canlı durum — kaynaklar ayrı
- SQLite read-only KV: sweep_reversal, confirm, closed_only true, structural SL, risk_pct lot; ATR1.0–4.5; cooldown15dk; risk%1;5 parite.
- Takvim: enabled, holidays/closed/weekly_open true; rollover utc_fixed.
- Circuit: enabled, include_open_stop_risk true, generate_signals_when_locked true, day_boundary tsi.
- `trade_geometry_config` KV **yok**; engine `_load_config` (`autopilot_engine.py:347–353`) açık kod default'u SL×1/TP2R yükler.
- Son okunabilen canlı journal kaydı `2026-12-09T12:01:16.544860+00:00`: RAM'de de sweep/confirm/ATR1–4.5/closed_only ve SL×1/TP2R görülüyor. Bu anlık gözlem bütün gelecek ayarlara garanti değildir.
- uvicorn PID1106539, başlangıç2026-12-09 11:06:22 UTC. İnceleme sırasında aktif bt.py süreci yok;20 job JSON'un tamamı done.
- Tracked çalışma ağacı temiz. Untracked eski planlar/araştırmalar ve3 BT notu var; henüz geliştirmeye dahil edilmez. Merkezi vault symlink'i proje vault'una çözülüyor.

## 3. Güncel veri envanteri ve silme sınıfları

| Sınıf | Run ID | Run | Trade | Blocked |
|---|---|---:|---:|---:|
|Eski legacy|1–24,27–30,37–39|31|90.238|857.554|
|Eski sweep/lab kampanyaları|25,26,31–36,40–50|19|4.293|34.834|
|Yakın tarihli ama current kaynağı kanıtlanmamış|51–56|6|1.421|16.044|
|Toplam|1–56|56|95.952|908.432|

Diğerleri:22 deney,3 holdout açılma kaydı,34 YAML,20 tamamlanmış job,3 sidecar (`run_41`, `run_42`, `run_51`),106 vault MD,29 saf backtest raporu,22 karma not inceleme adayı. Regexle aday bulunan karma not sayısı silinecek dosya sayısı değildir. DB boyutu gözlemde66.596.864 byte; diskten kaç byte geri kazanılacağı vaat edilmez.

### Yakın tarihli kayıtların gerçek durumu
-47: sweep ve scorer içeriği bugünküyle aynı; autopilot/runner/schema farklı, chain/circuit/calendar policy de farklı. Bugünkü kontrol değil.
-48–50: lab fvg_after_choch kodu; current sweep/scorer ile aynı değil.49 aday flag,50 ayrıca retest. Bu farklar eski lab sonuçlarıdır; güncel mimari kanıtı olarak tutulmayacak.
-51/52 ve55/56: +dirty; frozen_kv false; frozen KV anahtarları canlıyla eşleşse de engine/runner/schema eski. E01 include_forming farkı var; `closed_only` nedeniyle runner aynı kapalı bar yoluna gider.
-53/54: temiz commit, fakat engine/runner/schema bugünküyle farklı ve geometry snapshot yok;54 ATR aday policy farkı taşır. Bu kayıtlar legacy değildir; güncel sınıflandırması kaynak geçiş kanıtı olmadan yapılamaz.
- E01 registry şu anda55/56'ya, E19 registry53/54'e bakıyor. Eski E19 holdout43/44 sonucu registry içinden artık görünmüyor; holdout açılma kaydı ise korunmuş. Upsert sorunu fiilen veri bağını değiştirmiş.

**Silme önerisi:**1–50 onaylanan eski kampanyalar;51–56 current sonuç diye gösterilmesin. Temiz başlangıç için bunları da silmek önerilir fakat “eski ham sonuç” onayına kendiliğinden dahil edilmez. İki seçenek için manifest üretilir;56'nın hepsinin eski legacy olduğu söylenmez.

## 4. Doğrulanan kök nedenler — öncelikli bulgular

### P0: E08 ön kayıt ile çalıştırma kimliği uyuşmuyor
`bt_routes.py:275` E08-<12hex> üretir, kayıt/YAML bu kimlikle yazılır. `ui/bt.js:209–213` ise dönen `pre.code` yerine yerel `code=E08` ile `/experiments/E08/run` çağırır. DB'deki eski E08 “geçersiz”; normal UI akışı yeni oluşturulan deneyi başlatamaz. Statik uçtan uca doğrulandı; bu turda POST yapılmadı. Yeni test önce bunu RED göstermeli. Kayıt defteri de katalog aile kodunu yeni instance kimliğiyle eşleştirmeyi öğrenmeli.

### P0: Güvenli snapshot yalnız E08'de
`bt_routes.py:246–280`: E08 frozen A/B, geometri alan-bazlı merge ve no-op reddi; diğer adaylar kv boş A, nested JSON tamamen değiştirilmiş B. `pipeline.py:168–171` frozen olmayan run'da canlı snapshot okur; `scripts/bt.py:140–147` iki kolu ayrı çağırır. Ayar değişmesi/eksik JSON yüzünden yalnız amaçlanan değişken kıyaslanmayabilir.

### P1: Eski adaylar / etkisiz öneriler aynı havuzda
`score_bars:91–135` sweep yolunda erken döner. Legacy scoring flags178 sonrası okunur. Takvim `_mcal` ise diğer takvim alanlarını kapatarak paket değiştirebilir. Mevcut whitelist flag'e dokunmayı ölçüyor, beklenen gerçek semantik farkı değil.

### P1: Referans seçimindeki kaçışlar
- `bt_routes.py:500`: canlı monitör son BASE'i isimle alır; uyumluluk/kimlik yok.
- `scripts/bt_compare_base.py:27`: varsayılan18; dönem/parite dilimlenir ama strateji sürümü eşleşmez.
- `backtest_view_service.py:73`: Signals filtre ölçütü yalnız core=sweep.
- `ui/signals/signals_bt_panel.js:270–272`: default açıkça E19/A seçer.
- Lab list/detail/result-view/experiment detail bütün kayıtları geçirir; `bt_experiment` güncel YAML'i tarihsel spec gibi döndürür.

### P1: İstatistik ve yürütme kapsamı
- `scripts/bt.py:147` ham trades compare, summary190 satırında cost_mult uygulanmış. Yeni compare aynı etkin R listesine taşınmalı.
- Normal run_spec `RunConfig.news` vermez; runner `_NoNews`. Tarihsel takvim context'i işlem filtresi değildir.
- `report.py:29` risk bazlı lot kaydına da “sabit lot” etiketi koyar.
- Parametre aynı olsa bile cadence, M1 adversarial path, haber kapsamı ve maliyet modeli canlı tick yürütmesiyle aynı değildir. “Canlı strateji çekirdeği” ile “birebir canlı yürütme” ayrı etiketlenmeli.

### P1: Silme DB ile bitmiyor
`_RUN_TRADES_CACHE` sadece runId ile kayıt tutar; result-view16/60sn cache, UI selection cache, Signals60sn run cache, context JSON ve job JSON eski payload taşıyabilir. Derin bağlantı/geri tuşu/paylaşılan link eski runId'ye gider. Kimlik kapısı hem listede hem direct-ID ve cache-hit üzerinde uygulanmalı.

### P1: Hafıza geri kirleniyor
Vault, strategy_changelog.json ve Hermes proje skill'leri eski sonuç/öneri taşıyor. `scripts/bt.py --report` eski referansla yeni vault raporu yazabilir. Sadece MD silmek kalıcı çözüm değil; rapor yazan yol da yeni referansı zorunlu kılmalı.

## 5. Aday havuzunun karar tablosu

| Mevcut aile | Karar | Kanıt / yeni davranış |
|---|---|---|
|E01|Kaldır|closed_only true iken include_forming farkı etkin değil |
|E02/E03/E04/E05/E06|Kaldır|Eski OB/displacement/FVG/EMA/RSI puanlama yolu; canlı sweep candidate reader'ı değil |
|E07|Eski paket kaldır|SL/lot seçimi eski nested JSON'u sıfırlayabilir; mevcut E08 ve risk reader'ları üzerinden açık ayrı değişkenlere dönüştür |
|E08|**Koru ve genelleştir**|SL×, TP R, risk çalışır; frozen snapshot/unique ID mevcut. Bunları3 açık parametre seçeneği yap; bundled değişimde paket etiketi |
|E09/E10/E13/E15/E16|Kaldır|flag=None/uygulanmıyor veya zaten düzeltilmiş sabit davranış |
|E11|Eski preset kaldır; zone kategorisi sonraki aşama|`_is_zone_used`391–404 overlap gerçekten okuyabilir; sırf OB adı geçti diye legacy sayma. Mevcut FVG mapped zone davranışına özgü fixture olmadan havuza açma |
|E12|Açık-risk kategorisi koşullu|include_open_stop_risk okuyucusu var, canlıda true. Aday “true aç” no-op; açık onaylı false karşılaştırması risk deneyi olarak etiketlenmeli |
|E14/E14b/E14c/E14d/E17/E18|Takvim alanları olarak yeniden kur|market_calendar261–291 reader'ları gerçek. Mevcut _mcal paketini at; yalnız seçilen alanı değiştir, diğer canlı ayarları koru. Etkisiz/aynı değer reddi |
|P2|Paket kodunu kaldır|Cuma/saat/günlük limit ayrı gerçek entry_shield okuyucuları; tek alan veya açık named bundle |
|P3A|Kaldır|Bugünkü çekirdeğe geçiş artık aday değil; kontrolün kendisi |
|P3B|Giriş modu parametresi olarak koru|sr.evaluate entry_mode gerçekten okunuyor; aynı çekirdekte confirm/retest; eski sonuç taşınmaz |
|E19|ATR bandı parametresi olarak koru|r_min/r_max actual scorer ve final SL geometri kapısında okunur; yeni instance kimliği,3.5–5 girilebilir |

İlk teslimin görünür havuzu: **ATR bandı + SL mesafe + TP hedefi + kasa riski + confirm/retest + cooldown**. Saat/takvim/circuit/zone yalnız semantic/no-op tests yeşil olduktan sonra açılır. Her birinin geçmiş performans sonucu silinir; “önceki kabul” yeni havuza miras kalmaz. Yeni kod/core varyantı bu işin içinde canlıya eklenmez.

## 6. Hedef: mevcut altyapıyı genişleten minimal sözleşme

### Referans ve kimlik
Yeni `src/backtest/identity.py`; `capture_reference`, `validate_pair`, `classify_run`. E08 frozen_kv yeniden icat edilmez; ortak yapılır.

- `reference_id`: canlı çekirdek davranışı + etkin ayar snapshot'ı. KV yoksa engine'in **o anda yürürlükteki doğrulanmış** varsayılanı resolve edilip explicit saklanır (geometri örneği). Tarihi kaydı bugünkü varsayılanla geriye dönük mühürlemek yasak.
- `candidate_id` aileyi, benzersiz `experiment_id` koşu kampanyasını belirtir. Eski family code overwrite yok; UI run/ledger/route dönen instance'ı kullanır.
- `source_digest`: versioned manifestte scorer/sweep/autopilot/decision/calendar/schema/config/parser ve sim runner/pipeline/baseline kod kimlikleri. UI/auth/docs-only commit farkı strateji değişmiş sayılmaz. Dynamic import/bağımlılık kapsamı test fixture ile korunur; bütün repository hash'i kullanılmaz.
- `effective_policy`: tam güvenli runtime ayarları; app Settings kaynaklı haber blackout/config de dahil. circuit.override_day gibi tarih-bağımlı operasyonel değer **kontrol modeline kör kopyalanmaz**; excluded/runtime-state sınıfı açıklanır. Autopilot açık/kapalı, gerçek bakiye/açık pozisyonlar geçmiş simülasyona yanlış taşınmaz.
- `execution_profile`: cadence, veri sürümü, M1 fill policy, spread/cost, news mode/coverage. Strateji uyumu ile yürütme sadakati ayrı durumlar.
- A/B aynı baseline reference/source/window/symbol/data/risk/cost paylaşır; **yalnız izinli patch** farklıdır. Aday full policy hash'i baseline ile aynı olmak zorunda değildir; aksi halde her gerçek deney yanlışlıkla reddedilir.
- `frozen_kv=true` tek başına yeterli değil: boş/eksik snapshot bu bayrakla kabul edilmez. Immutable kampanya digest başlangıçta ve sonuç yazmadan önce doğrulanır; çalışan code değişirse sonuç current olmaz.

### Çıktı / okuyucu sözleşmesi
Aynı metadata-only sınıflandırma Lab/Signals/CLI/detail/result-view/context/report/live-monitor üzerinde. Başka snapshot'a ait sonuç yeni current diye seçilmez. Current reference yoksa açık boş durum; eski BASE veya E19 fallback yok.

Aynı referansın izinli aday sonuçları görünür; eşzamanlı canlı ayar değişince önceki kampanya “başka referans” olur, güncel başarı iddiası taşımaz. Kullanıcı yalnız uygun testleri istiyor; aktif varsayılan ekran ayrı geçmiş arşiv tab'ı oluşturmaz.

Paylaşım anahtarı güvenlik mekanizması değişmez. Admin-only prereg/cleanup korunur; uzman/shared kullanıcı direct-ID GET ile silinen/veri dışı koşuyu geri alamaz. Silme için yeni herkese açık HTTP endpoint önerilmiyor; yerel kontrollü CLI yeterli.

## 7. Kalıcı silme ve geri döndürülemez sınır

### DB
- Onaylı eski ID'ler → bt_trades/bt_blocked/run metadata ve bağlı experiment.result summary/delta/verdict kopyaları kalıcı kaldırılır.
- Eski kampanya sayımları/trial_count yeni referansın trials hesabına katılmaz; fakat geçmiş deney sayısı metadata-only saklanabilir, yeniden hipotez testinin körlüğü iddia edilmez.
- **Run sequence sıfırlanmaz, ID yeniden kullanılmaz.** Silinen #18 bağlantısı yeni bir #18'e açılmamalı.
-3 holdout exposure kaydı korunur veya sonuç içermeyen exposure metadata'sına dönüştürülür. Yeni UUID ile geçmiş dönemi tekrar “hiç açılmamış” sayan mevcut experiment-only unlock semantiği düzeltilir. Dosya/ham sonuç silinmesi bilimsel exposure gerçeğini silmez.

### Dosya ve cache
- İlişkili20 completed job payload,3 context sidecar, eskinin34 YAML tanımı ve29 saf rapor için exact manifest. Sayılar uygulama başında tekrar sorgulanır, global glob delete yok.
- BASE/BASE_FAST sabit dosyaları eski başlıkla referans kalmaz; yeni capture yolu generate eder. Yeni E08 sağlayan kod silinmez; eski E08_A/B YAML ise eski deney kaydıdır.
- Server cache purge + `data_generation`/tombstone check; browser current schema/cache geçersizliği ve silinen deep-linkte açık404/410. Paylaşım linki/normal cookie aynı backend doğrulamasına tabi.
- DB transaction ile filesystem unlink **tek atomic işlem değildir**. Kalıcı metadata-only maintenance ledger: prepared → DB committed → files purged → verified. Silme sırasında yeni BT job/context job/pre-reg yazımları ortak lock ile bloke. Hata olursa kayıtlı ID/path manifestinden idempotent devam; payload yedeğine geri dönme yok. DELETE başarısızsa DB rollback; DB commit sonrası unlink hatasında “tamamlandı” denmez.
- Manifest yalnız kimlik/neden/path/sayım/checksum; trade/PnL/performans paragrafı içermez. Sonuç yedeği/zip/trash/arşiv yok.
- Bağlı DB/sidecar cache'in silindiği exact target readback/SQL orphan sorgusuyla doğrulanır; read-only old ID tests cache-hit dahil.
- DuckDB VACUUM güvenli fiziksel silme garantisi değildir; copy-to-clean yöntemi payload geçici kopyası oluşturabileceği için onaysız yapılmaz. OS blok/Git geçmişi/bilinmeyen yedeklerin forensik silinmesi bu işin garantisi değil. Git history rewrite kapsam dışı.

### Silinmeyecekler
Canlı `data/sinyalci.db` trade/signal/PnL kayıtları, market M1/Biquote ham fiyatlar, tarihsel haber takvimi/events, SL/TP açık işlem durumu, güvenlik notları ve yazılım doğruluğu regresyon testleri. Eski performans sonucu ile eski davranışı koruyan güvenlik testi aynı şey değildir.

## 8. Vault ve bilgi kirliliği temizliği

**Saf rapor silme adayları (29; exact mevcut yollar):**

```
vault/04_Gelisme_ve_Hafiza/BT_E01_2026-11-27.md
vault/04_Gelisme_ve_Hafiza/BT_E01_2026-12-06.md
vault/04_Gelisme_ve_Hafiza/BT_E01_2026-12-08.md
vault/04_Gelisme_ve_Hafiza/BT_E02_2026-11-28.md
vault/04_Gelisme_ve_Hafiza/BT_E03_2026-11-28.md
vault/04_Gelisme_ve_Hafiza/BT_E08_2026-11-28.md
vault/04_Gelisme_ve_Hafiza/BT_E10_2026-11-28.md
vault/04_Gelisme_ve_Hafiza/BT_E14_2026-11-27.md
vault/04_Gelisme_ve_Hafiza/BT_E14_Kilitli_2026-11-27.md
vault/04_Gelisme_ve_Hafiza/BT_E17_2026-11-27.md
vault/04_Gelisme_ve_Hafiza/BT_E18_2026-11-27.md
vault/04_Gelisme_ve_Hafiza/BT_E19_2026-12-03.md
vault/04_Gelisme_ve_Hafiza/BT_E19_2026-12-08.md
vault/04_Gelisme_ve_Hafiza/BT_E19_Kilitli_2026-12-04.md
vault/04_Gelisme_ve_Hafiza/BT_Kosu_BASE_A_2026-11-28.md
vault/04_Gelisme_ve_Hafiza/BT_Kosu_BASE_FAST_A_2026-11-27.md
vault/04_Gelisme_ve_Hafiza/BT_Kosu_E01_5M_B_2026-11-30.md
vault/04_Gelisme_ve_Hafiza/BT_Kosu_E02_CLEAN_F_B_2026-11-29.md
vault/04_Gelisme_ve_Hafiza/BT_Kosu_E07_A15_5M_B_2026-11-30.md
vault/04_Gelisme_ve_Hafiza/BT_Kosu_E07_A15_F_B_2026-11-29.md
vault/04_Gelisme_ve_Hafiza/BT_Kosu_E07_A20_F_B_2026-11-29.md
vault/04_Gelisme_ve_Hafiza/BT_Kosu_P2_A20_F_B_2026-11-29.md
vault/04_Gelisme_ve_Hafiza/BT_Kosu_P3A_P2_F_B_2026-11-29.md
vault/04_Gelisme_ve_Hafiza/BT_Kosu_P3A_SWEEP_F_B_2026-11-29.md
vault/04_Gelisme_ve_Hafiza/BT_Kosu_P3A_WIDER_5M_B_2026-11-30.md
vault/04_Gelisme_ve_Hafiza/BT_Kosu_P3A_WIDER_F_B_2026-11-29.md
vault/04_Gelisme_ve_Hafiza/BT_Kosu_P3A_WIDER_P2_F_B_2026-11-30.md
vault/04_Gelisme_ve_Hafiza/BT_Kosu_P3B_SWEEP_5M_B_2026-11-30.md
vault/04_Gelisme_ve_Hafiza/BT_Kosu_SMC2_1Y_B_2026-11-29.md
```

E01/E19 yakın tarihli raporlarının final silme kararı run51–56 kararıyla eşlenir; manifestte bağlı ID kanıtı olmadan silinmez.3 untracked raporun varlığı sınıflandırma yapmaya engel değil, ama başka oturum değişikliği kör glob ile ezilmez.

**Karma notlar:** 22 regex adayı tek tek bölüm düzeyinde okunacak. Özellikle 00_Index, Backtest_Lab_Mimarisi, Karar_Zinciri_ve_Strateji_Sayfasi, Kalici_Cozum_Ablasyon, Durum_Analizi_BT_Lab, Tatil_Etkisi, SMC_Yapisal_Duzeltmeler, Uygulama_Fazi_ve_Test_Raporu. Eski başarı/kayıp tabloları ve güncel diye yazılan çıkarımlar kaldırılır. Lookahead hata mekanizması, muhasebe/SL-TP doğrulama, invariant ve tarihsel yazılım test sayıları korunur. “Eski sonuç kaldırıldı; güncel referans henüz yok” yazılır, yeni performans iddiası icat edilmez.

`strategy_changelog.json` içindeki “bugünkü zincir rastgeleden negatif” ve eski BASE üstünlüğü/performans rakamları da aktif UI hafızasıdır; nedensel yazılım düzeltme açıklaması bırakılıp sonuç çıkarımı kaldırılır.

Skill referansları (`sinyalci-mumcu-workflow/SKILL.md`, `references/backtest-lab.md`, `strategy-research.md`) eski sonuçlardan öneri taşıyor; ilgili bölümler yerinde temizlenecek. Prosedürel TDD/runner/simülatör yöntemi korunur. Bu plan turunda skill/vault değiştirilmez; başka profil hafızasına dokunulmaz.

Merkezi Obsidian doğrudan aynı vault'a symlink; iki ayrı kopya silme yok. Wikilink/Dataview taraması ve symlink path safety test edilir. Eski `.hermes/plans/` ve araştırma klasörleri performans anlatımı içerebilir: bu plan onları geçersiz referans ilan eder; toplu silme yapılmaz, kullanıcı kapsamı dışında başka oturum araştırmasını silmek yasak. Salt geçmiş Git blob'ları güncel bilgi kaynağı değildir, rewrite yok.

## 9. Uygulama sırası — bağımlılık ve TDD kapıları

### Faz0: Hemen ölçüm bütünlüğü (silme yok)
Dosyalar `src/api/bt_routes.py`, `ui/bt.js`, `tests/test_bt_api.py`, `tests/ui_trade_geometry.test.cjs`.
1. Önce RED: E08 response.code ile sonraki run POST aynı unique ID olmalı; eski E08 invalid kaydı kullanılmamalı.
2. GREEN: UI `pre.code` taşır; progress/ledger/route/holdout aynı instance kimliğiyle işler.
3. Fail-closed snapshot kontrolü; eski overwrite yeni prereg'de409. Bu kapı readonly mevcut sonuçları silmez.

### Faz1: Tek immutable referans ve aday sözleşmesi
Dosyalar yeni `src/backtest/identity.py`, mevcut spec/catalog/pipeline, bt_routes, scripts/bt.py.
1. RED→GREEN: A/B aynı frozen snapshot; gerçek geometri defaults explicit; kod-digest değişimi; UI-only commit digest değişmez; eksik core/unknown keys reddi; yanlış source/kernel reddi.
2. E08 mevcut merge/validation yeniden kullanılır. ATR ve diğer aktif adaylar tipli nested patch'e bağlanır. No-op ve current-strategy-only whitelist doğrulanır.
3. `cmd_compare` aynı normalized cost profile/effective trades kullanır; geçersiz çift yazmadan önce reddedilir. Run-spec validation DB açmadan/iş başlatmadan yapılır.
4. API/CLI process-arası aynı job/maintenance lock; eski `_active_job(code)` tek kampanyayla sınırlı kalmaz. Callback exception lock'u bırakır.

### Faz2: Okuyucular/UI/raporlar
Dosyalar registry metadata readers, result_view/test_info, signals_routes, backtest_view_service/context_service, scripts/bt_compare_base.py, report, ui/bt.js/signals_bt_panel/router.
1. RED→GREEN: eski BASE18 hiçbir fallback'te seçilmez; default E19 kalkar; list/detail/context/cache/shared direct-ID aynı uyumluluk ölçütünde.
2. Silinen deep-linkte route yeni ID'ye bağlanmaz; boş current sayfası düzgün render; Geri/F5/pending selection eski veri göstermez.
3. Yeni aile+instance ledger; çoklu filtre/bilgi kartı/replay A/B actual runId korunur. Shared/read-only kullanıcının config fetch gerektiren yazma kontrolleri gizli/pasif; GET izinleri gevşetilmez.
4. Reporting referans kimliği ve yürütme sınırlarını yazar; PnL etiketi gerçek lot modeline uygun.

### Faz3: Dry-run manifest ve nihai kapsam kapısı
Yeni `src/backtest/cleanup.py`, `scripts/bt_cleanup.py`; **şu an dosyalar yok, önerilen yeni modüllerdir**.
1. Metadata-only dry-run: ID/bağlı experiment+payload/job/sidecar/YAML/vault dosyası, gerekçe, hash/sayım.
2. İki seçenek:1–50 sil /1–56 sil. Son6 kaynak kanıtsız ve no-op/old behavior kayıtlarının kapsama girip girmediği açık karar.
3. Kaynak fingerprint/mtime/last runId/aktif süreç değiştiyse manifest geçersiz; apply durur. Eski sayıları harfiyen DELETE'e taşımak yok.

### Faz4: Kalıcı silme + hafıza temizliği
1. Synthetic DuckDB ve temp filesystem'de TDD: transaction rollback, FK/orphan, symlink/path escape, sequence nonreuse, tombstone, unlink interruption ve idempotent recovery.
2. Yazma kapıları bakım kilidindeyken onaylı manifest uygula; canlı piyasa/pozisyon loop'u kilitlenmez. Background context worker yokluğu doğrula.
3. DB commit ve dosya unlink sonrası cache/old link reread; kaldırılmış payload hiçbir list/detail/report/sidecar'dan gelmez. Tek aşama başarısı genel başarı sayılmaz.
4. Vault karma bölümleri düzenle, saf raporları kaldır, indeks/Dataview/changelog/skills temizle. Tam payload yedeği yok.

### Faz5: Doğrulama ve canlı geçiş
Yeni önerilen testler:
- `tests/backtest/test_reference_identity.py`
- `tests/backtest/test_candidate_contract.py`
- `tests/backtest/test_cleanup.py`
- `tests/test_bt_current_reference_api.py`
- `tests/test_bt_cli_contract.py`
- `tests/test_bt_deleted_links.py`
- `tests/test_vault_current_references.py`

Mevcut suite'ler bt API, geometry, sweep/runner, result_view/test_info, signals/context, auth/share, router ve Node korunur. Yeni fixture'lar canlı default varsaymak yerine explicit references üretir; eski güvenlik testlerini sadece legacy isimli diye silme.

Komutlar (uygulama sırasında):
```
PYTHONPATH=. .venv/bin/pytest tests/ -q
node --test tests/ui_bt_equity_filter.test.cjs tests/ui_trade_geometry.test.cjs tests/ui_chart_stability.test.cjs tests/ui_event_context.test.cjs
```
Router/share testlerinin gerçek dosya adları manifestten keşfedilip eklenir; test sayısı önceden vaat edilmez. Bu analizde805 suite çalıştırılmış gibi raporlanmaz.

Gerçek Chromium1440/390: new form→pre.code→run payload, all/subset, A/B replay, boş current, silinmiş URL/Geri/F5, shared allowed/denied; 0 JS hata ve scope tutarlılığı. Yeni auth secret/cookie üretme veya gizli dosya okumadan mevcut vault/login ile doğrula; erişim yoksa açık sınırlama.

Performans: listelerde büyük trades yüklemeden metadata-only uyumluluk; cache key kaynak/schema/generation; bootstrap backend iş maliyeti değişmedi. Yeni Redis/worker/hizmet yok.

Deployment ayrıca istenirse kontrollü restart, açık pozisyon yönetiminin kısa kesinti riski belirtilir; local/public health ve oturumlu exact target readback. Health200 tek başına current-run eşdeğerliği kanıtı sayılmaz.

### Faz6: Temiz referans testi (ayrı çalışma onayı)
Aktif current kontrol kalmazsa bu **doğru boş durumdur**. Yeni frozen current kontrol ve ATR3.5–5 deneyi ancak ayrıca çalıştırma onayıyla. Yeni deneme geçmiş holdout'u tekrar kör yapmaz. Haber filtresi veri-kapsam entegrasyonu ayrı onaylı iş; mevcut `_NoNews` sonucu “canlıyla birebir” denmez.

## 10. Güvenlik ve uygulama kararları

| Konu | Durum/öneri |
|---|---|
|Eski ham sonuçlar ve eski performans yorumları|✅ Kullanıcı: kalıcı sil, arşiv bırakma |
|Canlı strateji/risk/SL-TP/açık işlemler|Değişmeyecek; yalnız Lab mimarisi ve kanıt yönetimi |
|E08 mevcut SL/TP/risk altyapısı|Korunacak; eksik UI kimlik bağlantısı düzeltilecek |
|51–56 dahil tüm56 kayıt|Öneri temiz başlangıç için sil; açık kapsam onayı bekliyor |
|Holdout açılma metadata'sı|Korunacak; yanlış yeniden-körlük engeli |
|M1/haber ham veri, canlı emir geçmişi|Korunacak |
|Yeni uzun koşu / holdout / haber motoru|Bu planın otomatik yan etkisi değil; ayrı onay |
|Git geçmişi ve forensik disk silme|Kapsam dışı; vaat edilmiyor |
|Test baseline|İlk uygulama adımında yeniden çalıştır; geçmiş805 ile karıştırma |

**Stop koşulları:** manifest/source değişmesi, aktif job, farklı DB root, path/symlink kaçışı, başka oturum kaynak değişikliği, bilinmeyen kayıt current sayılması, orphan veya silme sonrası cache erişimi. Kod değişiklikleri geri alınabilir; silinen payload'lar geri alınabilir diye söz verilmez.

**Tamamlanma ölçütü:** Eski sonuç hiçbir aktif ekran/API/CLI/monitör/rapor/hafızada yeni canlı kanıtı olamıyor; adaylar gerçekten kullanılan okuyuculara bağlı; A/B baseline sabit ve fark denetimli; onaylı silme DB+dosya+cache+URL boyunca doğrulanmış; market verisi/açık pozisyonlar etkilenmemiş; bütün sonuçlar gerçek test ve browser kanıtıyla raporlu.