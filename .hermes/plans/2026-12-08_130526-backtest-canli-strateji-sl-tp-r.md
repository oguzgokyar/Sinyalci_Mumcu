# Ayarlar → Strateji ve Backtest: ortak SL/TP ve risk yapılandırması

> Uygulayıcı: Her aşamada mevcut dosyaları yeniden okuyarak TDD RED→GREEN uygula. Bu belge plan olup uygulama izni değildir.

**Revizyon 2 — Kullanıcının son talebi:** Varsayılan SL/TP 1R/2R. Ayarlar → Strateji üzerinden yönetilsin; sonrasında Backtest'te risk ve TP farklı değerlerle bağımsız test edilebilsin. Rev1'in yalnız Lab parametresi yaklaşımının yerine bu ortak yapılandırma geçer.
**Durum:** Kullanıcı başla onayı sonrası uygulandı; 785 pytest + 97 Node, izole Chromium/Runner PASS; canlı yayın/restart yapılmadı. Uygulama notu: vault/04_Gelisme_ve_Hafiza/Ortak_SL_TP_Backtest_Risk_Yapilandirmasi_2026-12-08.md. Önceki plan-turu kaydı: Yalnız salt okunur kod/KV incelemesi ve bu plan dosyası düzenlendi. Testler ve uygulama henüz yapılmadı; aşağıdaki test adları önerilen yeni testlerdir, mevcut sembol iddiası değildir.
**Amaç:** Aynı AutopilotEngine kodunun canlıda ve Backtest'te aynı risk/SL/TP tanımını kullanması; deneylerin canlı ayarı değiştirmeden bağımsız değerlerle çalışması.
**Mimari:** Mevcut paper_risk_pct kasa riski için tek kaynak olarak korunur. SL/TP geometrisi için doğrulanan ortak şema ve KV kaydı eklenir; canlı motor bunu okur, Backtest aynı kaydın sabit kopyasını kullanır. Global sabit monkeypatch veya ikinci karar motoru yok.
**Teknolojiler:** Mevcut Python/Pydantic/FastAPI, JS/HTML, SQLite KV, DuckDB registry, pytest ve Node. Yeni bağımlılık yok.

## 1. Doğrulanan mevcut davranış ve riskler
- `src/execution/autopilot_engine.py:1158–1177`: yapısal/ATR/sabit SL seçilir; TP1 global `chain.TP_R_MULTIPLE` ile üretilir. Mevcut TP 2R.
- `src/execution/autopilot_engine.py:309–355`: risk `paper_risk_pct` KV'den yüklenir; chain JSON ayrı okunur. Canlı KV salt okunur incelemesinde sweep_reversal/confirm/structural/risk_pct, closed_only=true, stop bandı 1–4,5 ATR doğrulandı.
- `src/api/routes.py:133–150`: POST `/operations/wallet/config` riski KV'ye ve çalışan motorun risk_pct alanına yazar; Dict[str,float] nedeniyle iş riski doğrulaması zayıf. Aynı risk için ikinci KV eklenmeyecek.
- `ui/index.html:669,3772,3883–3894`: kasa risk input'u ve mevcut okuyucu/yazıcı var. Eski formda %0,5–3 sınırı varken `RiskStrategyConfig` %0,5–2 öneriyor; doküman tek başına güvenilir değil. Bu tutarsızlık ortak doğrulama ile giderilecek.
- `src/common/settings_schema.py:78–91`: RiskStrategyConfig içinde tp1_rr_ratio ve eski kısmi/runner alanları var; paper autopilot TP hesaplaması bunları okumuyor. Bu alanı sadece UI'da düzenlenebilir yapmak sorunu çözmez. Tüm okuyucular taranacak; aktif TP için tek kaynak bırakılacak, ölü alanlar görünür biçimde kullanımdan kaldırılacak veya kontrollü uyumluluk yönlendirmesi yapılacak.
- `ui/settings/strategy_settings.js:44–57`: çekirdek kartı şu an salt okunur; `p.tp_r` gösteriyor. Yeni düzenlenebilir kart bundan ayrı, karttaki özet ise etkin ayardan üretilecek.
- `src/execution/autopilot_engine.py:1060–1064`: pipeline tp_r globalden, risk_pct motordan geliyor. Yeni geometriyle birlikte gerçek etkin değerler dönecek.
- `src/backtest/catalog.py:34`: E08 uygulanmamış (`flag=None`). Eski geçersiz E08 kayıtlarını tekrar geçerli ilan etme.
- `src/backtest/pipeline.py:168–171`: canlı KV snapshot + üst seviye spec.kv birleştirme; kısmi chain JSON'u vermek sweep_reversal değerini kaybettirebilir. Yeni R deneyi chain stratejisini değiştirmeyecek.
- `src/backtest/runner.py:30–32`: snapshot allowlist'inde paper_risk_pct var; yeni geometri KV'si eklenmeli.
- `ui/bt.js:155–180`, `src/api/bt_routes.py:227–275`: mevcut aday/JSON ön kayıt akışı var, SL/TP formu yok. KV değerleri str() ile çevriliyor; nesne/string sözleşmesi yeni şemada açık ve doğrulanmış olmalı.
- `src/backtest/test_info.py:5–29`: sonuç açıklaması güvenli allowlist üzerinden; geometri alanları ve gerçek frozen risk görüntülenecek.
- `vault/01_Mimari/Ayarlar_ve_Entegrasyonlar_Mimarisi.md` tasarım katmanında eski hot-reload/TP iddiaları içeriyor; uygulama sırasında kodla uyumlu güncellenecek.

## 2. Kesin anlamlar ve önerilen varsayılanlar
| Alan | Varsayılan | Anlam |
|---|---|---|
| SL mesafe çarpanı | 1,00 | Stratejinin bulduğu giriş–stop mesafesinin çarpanı |
| TP hedefi | 2,00 R | Fiili giriş–SL mesafesinin kaç katında tam kapanış |
| İşlem başına kasa riski | Eksik kayıtta %1; mevcut kayıt korunur | SL'de riske edilen bakiyenin yüzdesi; mevcut paper_risk_pct |

**1R tanımı:** Her işlemin fiili giriş–SL mesafesi 1R'dir. “SL=2” seçimi -2R zarar demek değildir; stop mesafesini iki katına çıkarmaktır. Arayüz bu alanı yanlış biçimde “SL R” yerine “SL mesafe çarpanı” diye adlandırmalı. Kullanıcının istediği 1R/2R varsayılanı: SL çarpanı 1 / TP 2. Kasa riski %1, R birimiyle aynı kavram değildir.

**Sınırlar (onay sonrası önerilen varsayılan):** SL çarpanı 0,25–4; TP 0,25–10R; kasa riski %0,1–2. Tüm sayılar sonlu, pozitif ve bool olmayan sayısal girdi olmalı. Canlı ve Lab aynı sınırlarda başlar; Lab için daha geniş risk limiti ayrı onay gerektirir. Mevcut kayıt limit dışındaysa sessizce kırpılmaz veya canlı risk değiştirilmez; UI uyarı gösterir ve yeni kayıtta geçerli değer istenir. Bu aralıklar mevcut davranış iddiası değil tasarım önerisidir.

## 3. Kullanıcı akışı
**Kullanıcı düzeltmesi — kasa riski mevcut tek kaynaktır:** Mevcut kasa risk alanı yerinde kalacak; yeni risk alanı veya bu iş kapsamında taşıma yapılmayacak. Canlı kokpit/motor zaten `paper_risk_pct → self.risk_pct` değerini kullanır. Yeni Strateji kartına yalnız SL mesafe çarpanı ve TP hedefi eklenir; mevcut kasa riskine salt okunur özet/bağlantı verilebilir. Aşağıdaki aşamalarda risk alanını taşıma/yeniden düzenleyici ekleme önerileri bu düzeltmeyle geçersizdir. Backtest'te risk yüzdesi yalnız B kolunun mevcut `paper_risk_pct` değerini geçersiz kılar; canlı kayda yazmaz. Kokpit `risk_amount` mevcut riskten hesaplanır (`autopilot_engine.py:733`); `target_amount` şu an sabit 2 ile çarpılıyor (`:734`), TP ayarı eklenirken etkin TP çarpanını kullanacak şekilde düzeltilmelidir.

### Ayarlar → Strateji
- Yeni “SL / TP” kartı: yalnız SL mesafe çarpanı, TP hedefi, etkin özet ve “Varsayılana dön (SL 1 / TP 2)” düğmesi. Varsayılan düğmesi kasa riskini değiştirmez.
- Mevcut kasa risk alanı yerinde ve tek kaynak kalır; taşınmaz, ikinci risk düzenleyicisi eklenmez.
- “Canlı stratejiye kaydet” açık etkili düğme: yeni üretilecek sinyaller/yeni işlemler için uygulanır. Açık pozisyonların fiyatları/lotları/çıkış kuralları yeniden hesaplanmaz.
- Bekleyen eski sinyallerin SL/TP'si yeni ayarla sessizce değiştirilmez. Yeni ayar öncesi sinyaller sürümle işaretlenip manuel/otomatik girişte açık gerekçeyle eski sürüm olarak reddedilir/iptal edilir; mevcut manuel giriş ve ACTIVE sinyal yeniden kullanımı yollarında da aynı kontrol olmalı. Bu politika kullanıcıya kaydetme metninde belirtilir.
- Kaydetme başarılı denmeden GET ile kalıcı + etkin değerler okunur. Mevcut oturum/rol yetkilendirmesi korunur.

### Backtest
- “Canlı strateji — Risk / SL / TP testi” seçeneği; A kolu ön kayıt anındaki canlı ayarlar, B kolu ayrı SL çarpanı / TP R / kasa risk yüzdesi.
- Yeni açılan kart canlı değerleri yükler (ilk varsayılan 1/2); B için 1/1,75 ve 1/1,5 hızlı seçimi sunulabilir. A/B özetindeki risk yüzdesi de görünür.
- SL, TP veya riskten en az birinin değişmesi yeterlidir. Yalnız risk testi, yalnız TP testi ve birleşik test desteklenir. Değişen birden fazla alan “birleşik test” olarak belirtilir; sonucu tek değişkene bağlama.
- JSON ile kullanım da desteklenir: aynı doğrulanmış KV şemasına seri hale getirilir. Form/JSON çakışması sessizce çözülmez; tek kaynak modu seçilir veya açık hata verilir. Uygulama bitince gerçek çalışan JSON örneği teslim edilir; bu turda henüz çalışan payload iddiası yok.
- Deney hiçbir zaman canlı ayarı kaydetmez. A ve B aynı anda dondurulan yapılandırmadan oluşturulur; canlı sonradan değişse de yeniden koşu etkilenmez.
- Yeni deney eski YAML/sonuçları ezmez; katalog aday kodundan ayrı benzersiz deney kimliği kullanılır. Eski E08 geçersiz kayıtları korunur.

## 4. Uygulama aşamaları
### Aşama 1 — Tek şema ve kalıcılık (önce RED, sonra GREEN)
**Dosyalar:** `src/common/settings_schema.py`, `src/execution/autopilot_engine.py`, `src/api/routes.py`; mevcut KV sabitleri ve API auth middleware konumu uygulama öncesi aramayla doğrulanır.
- Önerilen yeni şema `TradeGeometryConfig(sl_distance_mult=1.0, tp_r_multiple=2.0)`, önerilen KV `trade_geometry_config`. Risk paper_risk_pct olarak kalır. Yeni isimler tasarımdır, henüz repoda yoktur.
- Mevcut wallet/config uç yolunu typed kısmi güncelleme şemasıyla genişlet; eski risk/DD/cooldown payload'larını koru. Yeni GET sözleşmesiyle etkin geometri+risk okunabilsin. Risk ve geometri birlikte atomik güncellensin; validation veya DB hatasında RAM/kalıcı kayıt yarım kalmasın. Eski kardeş risk yazma yolu doğrulamayı aşamasın.
- Eksik geometri kaydı 1/2 demektir. Bozuk geometri sessizce başka stratejiye dönüşmez; yeni giriş CONFIG_INVALID ile durur, açık pozisyon yönetimi sürer.
- Eski RiskStrategyConfig tp1_rr_ratio/max_risk_per_trade tüm okuyucu/yazıcıları inventerlenir; aktif motor için ikinci kaynak bırakılmaz. Bu iş dışındaki broker/kısmi TP alanlarının semantiği değiştirilmez.
**Yeni testler:** `test_geometry_defaults_1_2`, `test_geometry_rejects_nonfinite_bool_out_of_range`, `test_wallet_config_backward_compatible`, `test_config_save_atomic`, `test_config_get_matches_runtime`, `test_invalid_geometry_blocks_entries_not_exits`, `test_existing_out_of_range_risk_not_silently_changed`.

### Aşama 2 — Ortak motor geometrisi ve sinyal sürümü
**Dosyalar:** `src/execution/autopilot_engine.py`, `src/execution/decision_chain.py`; sinyal kayıt/manuel uygulama okuyucuları search_files ile izlenerek gereken en dar dosyalar seçilir.
- Önce mevcut yöntemden taban SL mesafesi hesaplanır, çarpan uygulanır, fiyata yuvarlanır, fiili mesafeden yön/pozitiflik ve son ATR bandı doğrulanır. Mevcut giriş korumaları gevşetilmez.
- TP giriş ± fiili SL mesafesi × TP R. Risk bazlı lot aynı fiili mesafeyi kullanır; instrument PnL çarpanları korunur.
- Her run_cycle tek tutarlı config snapshot'ıyla sinyal üretir; kaydetme anında yarım eski/yarım yeni geometri oluşmaz.
- TP1 tam kapanış kalır; TP2 metadata ve lifecycle açıklamalarındaki sabit 2R okumaları inventerlenir; aktif hedefi yanlış anlatmasın. Runner/global sabit override yok.
- Açık pozisyonlar saklanmış SL/TP/lot ile yönetilir. Bekleyen sinyaller için sürüm kontrolü tüm execute yollarında aynı uygulanır.
**Testler:** BUY/SELL 1/2 varsayılan karakterizasyon; 1/1,75 ve 1,5/3 geometri; farklı kasa riskinde lot; yuvarlama/ATR bandı; açık trade değişmezliği; stale sinyal/manuel giriş; config güncellemesinde tutarlılık. `calculate_trade_metrics` Forex/altın/endeks invariantları.

### Aşama 3 — Strateji kartı
**Dosyalar:** `ui/index.html`, `ui/settings/strategy_settings.js`; `ui/strategy.js` / guide yalnız etkin TP/SL/risk gösterimi okuyorsa gerekli değişiklik.
- Benzersiz DOM id'leri; mevcut kasa risk alanının tekliği; form boş/NaN değerini `||1` ile sessiz düzeltme yok.
- Sayfa açılışında GET, kaydetme sonrası GET, görünür hata ve başarı, 1/2 varsayılan düğmesi; ek polling yok. Karttaki eski “kurallar buradan değişmez” açıklaması yeni düzenlenebilir parametrelerle çelişmesin; çekirdeğin kendisi salt okunur kalır.
- Rol kısıtı hem UI hem API'de korunur; uzman canlı ayar yazamaz.
**Testler:** mevcut `tests/test_ui_strategy_page.py`, `tests/test_ui_strategy_accordion.py` ve yeni odaklı Node testleri (harness önce okunur): yükleme/kaydetme/readback, erişim, reset, hatalı input, benzersiz id, eski DD/cooldown korunumu.

### Aşama 4 — Backtest frozen ayarlar ve deney kimliği
**Dosyalar:** `src/backtest/spec.py`, `runner.py`, `pipeline.py`, `catalog.py`, `src/api/bt_routes.py`; `scripts/bt.py` ve registry kimlik okurları uygulama öncesi okunur.
- LIVE_KV_KEYS yeni geometri kaydını içerir. Ortak şema A/B'de aynı kullanılır; risk yüzdesi ayrı mevcut anahtar.
- Ön kayıt anında güvenli KV allowlist'inden A tam kopyası + B kontrollü farkları saklanır. Eksik 1/2 geometri varsayılanı yeni ön kayıtta açıkça normalize edilip dondurulur; eski sonuçlara geriye dönük uydurulmaz.
- Kısmi trade_geometry JSON'u normalize edilmiş A değerleriyle birleştirilip doğrulanır; chain JSON'unu yeniden yazarak çekirdeği değiştirme. UI/API/CLI aynı doğrulamayı kullanır.
- Yeni deney kimliği CLI/catalog lookup, registry, YAML, job, rapor/result route ve frontend ile uyumlu olur. Eski genel adayları gereksiz yeniden tasarlama; E08 ailesi için minimal ayrım.
- A=B; R ailesinde ilgisiz bayrakla sahte fark; holdout; eşzamanlı iş; invalid eski E08 korumaları korunur.
**Testler:** `tests/test_bt_api.py`, `tests/backtest/test_runner.py`, `test_pipeline.py`, `test_compare.py`; yalnız risk/yalnız TP/yalnız SL/birleşik test, aynı dondurulmuş A/B, canlı ayar değişikliği sonrası aynı replay, benzersiz kayıt, CLI uyumu ve negatif API senaryoları.

### Aşama 5 — Backtest formu ve dürüst sonuçlar
**Dosyalar:** `ui/index.html`, `ui/bt.js`, `src/backtest/test_info.py`; sonuç okurları gerektiği kadar.
- Üç ayrı sayısal alan; A ve B özeti; yalnız B'ye etki uyarısı; JSON modu; mevcut parite/tarih/mod/tek iş akışı korunur.
- Sonuç kartı frozen SL çarpanı/TP/kasa riski ve değişen alanları gösterir; çoklu parite filtreleri/replay korunur.
- Her kol fiili SL'sine göre normalize edilir. Kasa riski değişimi R beklentisini kendiliğinden artırmış gibi yorumlanmaz; dolar PnL/bakiye ve DD bağlamı gösterilir. Lot yuvarlama/devre kesici yüzünden işlem sayısı ve R sonuçları da değişebilir; eşit sayıda işlem varsayma.
- Rastgele taban ve maliyet metrikleri gerçek işlem SL/TP geometrisinden türetilir; sabit 2R gömülü kalmadığı okunup test edilir.
**Testler:** yeni Node form payload/validation/aday değişimi/JSON çakışması; `tests/backtest/test_test_info.py`, `test_result_view.py`, `test_eval.py`, sentetik Runner A/B kapanış+muhasebe.

### Aşama 6 — Son doğrulama, vault ve yayın kapısı
- Onay sonrası başlangıç baseline'ı al; her modülde RED→GREEN; `.venv/bin/pytest tests/` tam paket ve ilgili Node testleri. Beklenen sayılar bu plan turunda bilinmiyor; raporda yalnız ölçülen sayı verilir.
- Gerçek tarayıcıda izole ortam: Strateji kaydet→GET→yeni sinyal; Backtest form→payload→frozen spec→kısa gerçek Runner sonucu. Kullanıcıya ait üretim kaydını sahte testle kirletme.
- Geometri 1/2 ve risk eski değeriyle karakterizasyon farkı olmamalı. Korunacaklar: fresh WS fiyatı, ping/alias, açık pozisyon yönetimi, circuit ayrımı, PnL çarpanları, haber ve sweep çekirdeği.
- `vault/01_Mimari/Ayarlar_ve_Entegrasyonlar_Mimarisi.md`, `Backtest_Lab_Mimarisi.md`, `vault/02_Cekirdek_Moduller/Risk_ve_Yurutme_Motoru.md`, ilgili yeni atomik hafıza notu, `vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md`, `vault/00_Index.md` güncellenir.
- Commit/push/deploy/restart talep edilmeden yapılmaz. Canlıya alma ayrıca istenirse kontrollü yayın, health ve hedef GET readback doğrulaması yapılır. Geliştirme sırasında canlı KV'ye yazılmaz; ilk açılış mevcut riski değiştirmez.

## 5. Yük / kapsam / çalışma ağacı
| Bileşen | İlave yük |
|---|---|
| Sinyal üretimi | Birkaç aritmetik işlem ve küçük RAM config okuması; ölçülmedi |
| Kaydetme | Kullanıcı eyleminde KV transaction + readback; tick başına DB yazısı yok |
| UI | Sayfa açma/kaydetme GET; yeni polling yok |
| Backtest | Mevcut A/B iki koşu; grid/otomatik optimizasyon yok |

Yeni servis/worker/Redis/LLM/API/indirme yok. Çok yıllı ağır koşu kullanıcı başlatmadıkça çalıştırılmaz. Tam canlı tick paritesi ve tarihsel haber tamamlaması bu planın dışında; mevcut simülasyon sınırlamaları görünür kalır.

Git tekrar kontrol edildi: diğer oturumların `config/app_settings.json`, `tests/ui_chart_stability.test.cjs`, `ui/auth/login.html`, `ui/settings/account_pages.js` ve uzman erişimi vault notu değişiklikleri korunur. index.html eşzamanlı değişebilir; implementasyon öncesi yeniden okunur ve benzersiz anchor ile edit yapılır. Önceki başka onaysız planlar karar kabul edilmez.

## 6. Kabul kriterleri ve durma koşulları
- Varsayılan 1R/2R; kayıt yokken eski motorla aynı çıktı.
- Strateji kaydı gerçekten yeni sinyal geometrisini ve risk bazlı lotu etkiler; açık pozisyonu etkilemez; eski bekleyen sinyaller politikasız taşınmaz.
- Backtest'te risk/SL/TP ayrı ve birlikte değişebilir, A/B ayarları saklanır ve canlı değişmez.
- Eksik/hatalı/değişmeyen JSON sessizce başarılı sayılmaz; eski sonuçlar ezilmez.
- Tam test paketi + odaklı browser/runner kanıtı olmadan tamamlandı/yayında denmez.
- Varsayılan karakterizasyon bozulursa, risk/PNL invariantı bozulursa, DB/RAM yarım config oluşursa, test canlı KV yazarsa veya eski kayıtlar ezilirse dur. Yalnız bu işin değişiklikleri geri alınır.

## 7. Onaya sunulan önerilen kararlar
1. Varsayılan SL mesafe çarpanı 1 / TP 2R; mevcut kasa riski korunur, kayıtsız varsayılan %1.
2. Kasa riski, SL mesafesi ve TP hedefi üç ayrı alan; Backtest hepsini bağımsız test eder.
3. Strateji kaydı yeni sinyal/yeni işlemlere uygulanır; açık işlemler sabit, eski bekleyen sinyaller sürüm kontrolüyle reddedilir/iptal edilir.
4. Pozitif sayısal sınırlar: SL 0,25–4, TP 0,25–10R, kasa riski %0,1–2; limit dışı eski kayıt sessiz değişmez.
5. A/B frozen kayıt ve benzersiz kimlik; gerçek performans iyileşmesi ancak ölçümden sonra söylenir.

“Başla” onayı bu önerilen varsayılanlarla uygulama iznidir; yalnız bu belgeyi planlama isteği uygulama veya canlı ayar değişikliği izni değildir.
