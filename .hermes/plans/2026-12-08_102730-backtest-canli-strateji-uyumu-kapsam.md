# Backtest Canlı Strateji Uyumu — Kapsam Onay Taslağı

Durum: Ön analiz; ayrıntılı uygulama planı için silme kapsamı kararı bekleniyor. Bu turda kod/veri/vault değiştirilmedi.

## Amaç
Canlı Sweep+CHoCH stratejisini tek referans almak; eski sistemde test edilmiş sonuçları güncel stratejinin kanıtı gibi gösteren katalog, sonuç listesi, karşılaştırma ve vault anlatımlarını kaldırmak.

## Doğrulanan durum
- Canlı KV: sweep_reversal, confirm, closed_only true, structural SL, risk_pct lot; ATR bandı1.0–4.5; cooldown15dk. Takvim açık, holiday/closed/weekly_open engelleri açık; circuit include_open_stop_risk true.
- catalog.py25 aday içeriyor; eski OB/EMA/RSI puanlama adayları ve kodu olmayan bayraklar aynı listede.
- Registry52 koşu: kayıtlı spec+extra üzerinden31 legacy,21 sweep_reversal. Core etiketi tek başına güncel sürüm uyumu değildir: kod düzeltmeleri, aday çekirdeği, maliyet/karar sıklığı, takvim/risk ve snapshot kaynağı da denetlenmeli.
- src/api/bt_routes.py listeleri tüm kayıtları döndürüyor. live-monitor ilk BASE kaydını referans alıyor (satır466); eski referansın güncel canlı karşılaştırmasına sızabileceği ayrı düzeltme alanı.
- vault103 Markdown içeriyor. Backtest_Lab_Mimarisi.md eski6350 işlemli sonucu hâlâ “Bugünkü kurallar” diye anlatıyor. Ana indeks eski BASE8346 sonucunu görünür referans tutuyor. Eski yorumlar güncel öneriye dönüşmemeli.

## KALACAK
Canlı karar motoru/SL-TP/risk/WS değişmez. Yeni UI çoklu filtre ve bilgi kartı korunur. Güncel strateji için gerçek reader/call-site ile anlamlı olduğu doğrulanan adaylar kalır. Yeni deney kontrolü kayıtlı canlı snapshot ve kod kimliğiyle sabitlenir.

## AKTİF SİSTEMDEN ÇIKACAK
Legacy stratejiye özgü adaylar; uygulanmayan/etkisiz/no-op bayraklar; eski sonuçlardan türetilmiş güncel başarı/başarısızlık yorumları; eski BASE'in canlı monitor referansı; geçmiş deney kodunun yeni deney üstüne yazılması.

## ÖNERİLEN YÖNTEM
1. Read-only çok katmanlı envanter: katalog+runtime, Registry+API/UI, vault+indeks; kritik bulguları ana oturum doğrular.
2. Strateji ve yürütme sürümü + frozen ayar kimliği sözleşmesi. Kayıtlar current compatible / historical incompatible / unknown ayrılır; unknown güncel diye kabul edilmez. sweep_reversal etiketi tek başına yetmez.
3. Yeni aday havuzu live snapshot'ına alan-bazlı patch uygular; A ve B aynı sabit kontrolü paylaşır. Yeni benzersiz deney kimliği; eski E19 gibi kodlar tekrar kullanılıp geçmiş sonuç bozulmaz. No-op ve yasak eski çekirdek geçişi reddedilir.
4. Sonuç/deney/Signals Backtest/live-monitor/default select/karar kapıları aynı uyumluluk sınıflandırmasını kullanır. Current kontrol ölçülmediyse “Güncel referans henüz yok”; eski BASE'e fallback yok. Yeni referans backtest çalıştırılması ayrıca kapsam/onay ister.
5. Vault temizliği: eski değerlendirmeler aktif notlardan/indeksten çıkarılır. Karma notlarda yalnız eski yorum kaldırılır; motor invariants, güvenlik bulguları, test/doğrulama yöntemleri korunur. Merkezi Obsidian sync biçimi uygulama öncesi doğrulanır; başka proje/profile dosyaları değiştirilmez.
6. TDD, API/UI/auth/CLI regresyon, dry-run migrate manifest ve geri dönüş. Kaynak parametre/trades/PnL değiştirilmez. Yeni sınıflandırma aktif trade engine'e davranış etkisi yaratmaz.

## Karar bekleyen kapsam
Eski koşu/deney ham kayıtları ve eski Markdown yorumlar kalıcı silinecek mi, yoksa vault dışı tek arşive alınıp UI/API/aktif hafızadan tamamen çıkarılacak mı?
Öneri: aktif yüzeylerden çıkar; geri dönüş için vault dışı manifestli arşiv. Bu tarihsel veriyi güncel kanıt olarak erişilebilir bırakmak anlamına gelmez.

## Ayrıntılı plan öncesi kapılar
- Kaldırılacak dosya/kayıtların kesin manifesti üretilecek; yalnız tarih veya E koduyla toplu silme yok.
-21 sweep kaydının hiçbiri incelemeden güncel ilan edilmeyecek; aday/lab ve pre-fix sürümler ayrı tutulacak.
- Önceki rule-variant performans çıkarımları yeni canlı için geçerli sayılmayacak. Sağlam yazılım testleri farklıdır; eski strateji performans yorumuyla karıştırılmayacak.
- Mevcut çalışma ağacında ilgisiz config/auth/test değişiklikleri korunacak. Commit/push/deploy/veri silme bu plan turunda yok.
