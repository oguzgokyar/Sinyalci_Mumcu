---
title: Sinyalci Mumcu - Ana Dizin ve Sistem Hafızası
created: 2026-11-24
updated: 2026-12-05
type: index
tags: [index, mimari, smc, forex, emtia]
---

# Sinyalci Mumcu — Sistem Hafıza ve Mimari Kataloğu

> **Sinyalci Mumcu:** 12-72 saatlik swing / intraday-swing vadede Forex (EURUSD, GBPUSD) ve Emtia (XAUUSD / Altın, Brent) piyasalarında kurumsal **Order Block (OB)** ve **Fair Value Gap (FVG)** konseptlerini; **Photon Trading İnducement**, **TTrades CISD Tetikleyicisi**, **Gaussian HMM Rejim Tespiti** ve **CatBoost Setup Skorlaması** ile birleştiren prodüksiyon seviyesinde algoritmik trade sistemidir.

---

## 01. Sistem Mimarisi & Altyapı
- [[01_Mimari/Notlar_Sayfasi_ve_Markdown_Deposu]] — Notlar: ortak sağ watchlist, başlık/içerik panelleri; data/notes Markdown CRUD, etiketler, admin/uzman yetkileri, revizyon ve atomik yazma (fast deploy ile canlı; günlük yerel yedek).
- [[04_Gelisme_ve_Hafiza/Uzman_Erisimi_Giris_ve_Yetki_2026-12-07]] — Giriş/yetki + **Link ile erişim**: Ayarlar → Admin'den 24 saatlik 8 karakterli anahtar; `?t=` ile salt okunur paylaşım (ajan/kişi).
- [[01_Mimari/URL_Yonlendirme_ve_Derin_Baglanti]] — Uniq URL: `#/kokpit/XAUUSD/M15`, `#/sinyaller/gecmis/sinyal/123`, `#/backtest/deney/E19`; F5'te aynı ekran, Geri/İleri, Linki kopyala, girişten sonra aynı adres (ui/router.js; sunucu değişikliği yok).
- [[01_Mimari/Sistem_Mimarisi]] — Çoklu zaman dilimi (D1 $\to$ H4 $\to$ H1 $\to$ M15) hiyerarşisi ve genel veri akışı.
- [[01_Mimari/Veri_ve_Depolama_Plani]] — MT5/cTrader beslemesi, Redis (hot) + QuestDB (warm) + DuckDB (cold) katmanları ve sıfır lookahead garantisi.
- [[01_Mimari/Veri_Akisi_Gelistirme_Plani]] — Dinamik piyasa verisi, Biquote SignalR WS, NewsGuard FairEconomy takvimi ve cTrader Gateway uygulama spesifikasyonu (PRD).
- [[01_Mimari/Durum_Makinesi_FSM]] — 11 aşamalı işlem yaşam döngüsü (`SCAN_BIAS` $\to$ `WAIT_POI_TAP` $\to$ `LTF_CONFIRM` $\to$ `IN_POSITION`).
- [[01_Mimari/Iletisim_ve_Port_Haritasi]] — Port haritası, Traefik SSL ve WebSocket bağlantı rotaları.
- [[01_Mimari/Dinamik_Konfigurasyon_ve_HotReload]] — Observer tabanlı dinamik ayar enjeksiyonu, Fernet şifreleme ve SQLite/YAML çift yönlü senkronizasyonu.
- [[01_Mimari/Backtest_Lab_Mimarisi]] — Backtest Lab (BT0–BT7): canlı motorun kendisiyle geri oynatma, M1'den oluşan mum, HistData+Dukascopy, A/B + kilitli dönem, V1–V8 doğrulama, `/api/v1/bt` ve Backtest Lab sekmesi.
- [[01_Mimari/SMC_Simulasyon_Mimarisi]] — Strateji Laboratuvarı v1: kanonik SMC primitifleri, kurulum modelleri, gerçekçi yürütme simülatörü, rastgele taban ve kanıt kapısı (plan).

## 02. Çekirdek Modüller (SMC & İnfaz)
- [[02_Cekirdek_Moduller/SMC_Algoritmik_Motor]] — Displacement, FVG (CE %50), OB (Mean Threshold %50), BOS/CHoCH ve OTE matematiksel kuralları.
- [[02_Cekirdek_Moduller/Tuzak_ve_Inducement_Filtresi]] — Photon & Phantom İnducement (IDM) kuralı; likidite süpürmeyen tuzak OB'lerin elenmesi.
- [[02_Cekirdek_Moduller/CISD_Giris_Tetikleyicisi]] — TTrades CISD (Change in State of Delivery) ve Candle 2 Closure objektif tetikleme modelleri.
- [[02_Cekirdek_Moduller/Sinyal_Yasam_Dongusu_TTL]] — Sinyal yaşam süresi: sembol bazlı TTL, H1 tavanı, R cinsinden fiyat kayması, SL/TP teması, kurulum bozulması; Strateji sekmesinden ayarlanabilir.
- [[02_Cekirdek_Moduller/Karar_Zinciri_ve_Strateji_Sayfasi]] — Tek karar zinciri (INVARIANT 8): 6 adım, eleme kodları, döngü izi ve günlük huni, `/strategy/pipeline`, Strateji sayfası (`Özet` + `Grafik` etkileşimli rehber alt sekmeleri) ve değişiklik günlüğü.
- [[02_Cekirdek_Moduller/Risk_ve_Yurutme_Motoru]] — Sabit %0.75-1.0 risk, dinamik ATR stop-loss, 1:2.0R'da %50 kâr realizasyonu ve runner izleme.

## 03. AI / ML & Piyasa Kalkanları
- [[03_AI_ve_Filtreler/AI_Rejim_ve_Skorlama_Katmani]] — 3 durumlu Gaussian HMM (Range, Trend, Şok) ve CatBoost setup skorlayıcı ($P(\text{Win}) \ge 0.68$).
- [[03_AI_ve_Filtreler/Haber_Kalkani_ve_Swap_Yonetimi]] — Yüksek etkili haber karartması (45/15 dk, Ayarlar'dan), tek rollover kuralı (20:50–21:15 UTC); Çarşamba swap kuralı uygulanmıyor (27.11).
- [[03_AI_ve_Filtreler/Basari_Artirma_ve_SMT_Korelasyonu]] — SMT Divergence (EURUSD/DXY, XAUUSD/US10Y), CME vadeli veri, kısıtlılıklar ve altın denge formülü.

## 04. Geliştirme Hafızası & Metodoloji Sentezi
- [[04_Gelisme_ve_Hafiza/GitHub_Snapshot_2026-12-09]] — Güncel çalışma ağacı snapshot kapsamı; 837 pytest passed, rollover saatine bağlı 10 failed; kod düzeltmesi/deploy yok.
- [[04_Gelisme_ve_Hafiza/BT_E01_2026-12-06]]
- [[04_Gelisme_ve_Hafiza/BT_E01_2026-12-08]]
- [[04_Gelisme_ve_Hafiza/BT_E19_2026-12-08]]
- [[04_Gelisme_ve_Hafiza/Backtest_Saatlik_Analiz_2026-12-09]] — Lab saatlik analiz (UTC/TSİ, seans, gün, zarar-saati taraması + BH), `/hourly` uçları, E22 saat penceresi deneyi, kısmi zincir ayarı birleştirme; koşu #53 06–11 UTC n=44 −0,276R (BH ile anlamlı değil); 845 pytest + 9 Node.
- [[04_Gelisme_ve_Hafiza/Ortak_SL_TP_Backtest_Risk_Yapilandirmasi_2026-12-08]] — Varsayılan SL1/TP2R, mevcut kasa riski tek kaynak, E08 frozen A/B ve JSON/form; 785 pytest + 97 Node; yayınlanmadı.
- [[04_Gelisme_ve_Hafiza/Backtest_Test_Amaci_Bilgi_Karti_2026-12-08]] — Frozen test amacı, A/B değişkenleri, ortak koşullar ve filtre kapsamı; 772 pytest passed + mevcut1 hata,69 Node; kontrollü restart ve health200.
- [[04_Gelisme_ve_Hafiza/Backtest_Coklu_Parite_Tum_Sonuclar_2026-12-08]] — Çoklu parite + Uygula, tüm sonuçlar ve A/B replay; salt-okunur istatistik API; 767 pytest passed + mevcut 1 hata, 68 Node; gerçek kayıtlı verili Chromium doğrulaması; canlı restart ve health 200.
- [[04_Gelisme_ve_Hafiza/Backtest_Sonuc_Parite_Filtresi_2026-12-08]] — Sonuç grafiğinde Tümü/tek parite, A/B ortak filtre; bellekte net R, seçimde sıfır istek; 69 Node PASS, tam pytest 755 passed + önceden mevcut 1 hata; izole Chromium kontrolü.
- [[04_Gelisme_ve_Hafiza/Notlar_Veri_Kaybi_ve_Istek_Yarisi_Korumalari]] — Seçim/detail kimlik uyumu, revizyon yenileme, belirsiz POST, debounce iptali, geçersiz Unicode/revizyon ve özel dosya kontrolleri; TDD RED→GREEN.
- [[04_Gelisme_ve_Hafiza/SMC_Yapisal_Duzeltmeler_Paket_AB_2026-12-07]] — Paket A (`sweep_reversal` CHoCH/FVG 3 yapısal hata, E20 Run #47) ve Paket B (`structure_engine` / `fvg_engine` / `live_feed` lookahead, `is_swept`, başlangıç trendi, OB ters mum & `MT %50` mitigasyonu, `isOpen` filtresi).
- [[04_Gelisme_ve_Hafiza/Ayarlar_Strateji_Sayfasi_ve_Uzman_Oturumlari_2026-12-07]] — Menü "Ayarlar"; Strateji sekmesindeki zincir ayarları Ayarlar → Strateji sayfasına (aynı ID'ler, + Haber Kalkanı, salt okunur aktif çekirdek kartı), mum sayısı Sistem'e; uzman yalnız aktif oturumlarını görür (`/me/security` giriş geçmişi admin'e); 711 pytest + 46 Node, CDP PASS.
- [[04_Gelisme_ve_Hafiza/Uzman_Erisimi_Giris_ve_Yetki_2026-12-07]] — Panel giriş zorunlu: admin her şey, uzman yalnız admin'in seçtiği sayfaları görür (tüm yazma uçları admin); scrypt + HMAC çerez + ASGI kapı (varsayılan kapalı), WS süzgeci, giriş kaydı IP/cihaz/konum (yerel DB-IP), Ayarlar → Kullanıcı/Admin; 703 pytest, canlı 81/81.
- [[04_Gelisme_ve_Hafiza/Fiyat_Guvenligi_Sembol_Yarisi_2026-12-06]] — Faz A: Kokpit sembol değişimi sırasında başka sembolün fiyatı `fast_current_price`'a sızıp açık pozisyonu yanlış `SL_HIT` ile kapatabiliyordu; sembol etiketi + `await` sonrası kontrol + `get_realtime_price` 2. katman etiket şartı; 669 pytest, canlı CDP PASS.
- [[04_Gelisme_ve_Hafiza/Kokpit_Analizler_Kaldirma_ve_Ayarlar_Alt_Sayfalari_2026-12-06]] — Kokpit `Analizler` alt sekmesi + `/cockpit/analytics` kaldırıldı (Sinyaller yerini aldı; `activeCockpitSubtab` tuzağı kapatıldı); Ayarlar sol menü + `Sistem` / `Kullanıcı` / `Admin` alt sayfaları, bağlı olmayan alan rozetleri; 661 pytest + 40 Node, CDP PASS.
- [[04_Gelisme_ve_Hafiza/Backtest_Haber_Ve_Seans_Denetimi_2026-12-06]] — Ücretsiz TradingView 4 yıllık takvim (`tv_4y_20261205`, 45.594 olay), ±15 dk haber/seans denetimi, H1/H4 bar-içi çizim, Lab adaptörü ve Sinyaller giriş `lot_size` görünümü; 651 pytest + 31 Node PASS.
- [[04_Gelisme_ve_Hafiza/Grafik_Kararliligi_ve_Istek_Yarislari_2026-12-05]] — R1: son seçim kazanır, geç boş/yanlış cevap engeli, ResizeObserver grafik boyutu; 607 pytest + 24 Node, Chromium desktop/mobil PASS; motor değişmedi.
- [[04_Gelisme_ve_Hafiza/Grafik_Kurulum_Odagi_2026-12-06]] — R3: Sinyaller grafiği seviyeli kayıtlarda kurulum odağı (yapı başı − 3 … çıkış + 3 bar) + işaret boşluğu kelepçesi + `Odak` çipi; H4 SL–TP bant payı medyan %29 → %45, kötüleşen 0/160; 39 Node, CDP PASS.
- [[04_Gelisme_ve_Hafiza/Grafik_Fiyat_Ekseni_Otomatik_Olcek_2026-12-06]] — R2: fiyat ekseni sürüklenince kalan `autoScale=false` yeni kayıt/parite/TF seçiminde geri açılır (Sinyaller Canlı/Geçmiş/Backtest + Kokpit), katman toggle zoom'u korur; 651 pytest + 29 Node, CDP PASS.
- [[04_Gelisme_ve_Hafiza/Canli_Piyasa_Verisi_ve_PnL_Hata_Cozumleri]] — Canlı Biquote WebSocket akışı, SignalR ping kalp atışı, dinamik PnL metrikleri ve devre kesici iyileştirmeleri.
- [[04_Gelisme_ve_Hafiza/Canli_Kokpit_Islem_Karti_UI_Modernizasyonu]] — İki panelli canlı işlem kartı tasarımı, sol yön vurgu şeridi ve dinamik Risk/Ödül slider çubuğu entegrasyonu.
- [[04_Gelisme_ve_Hafiza/Etkin_Pariteler_Kenar_Cubugu_ve_Kokpit_Grid_2026-11-27]] — Sol kenar çubuğu (sidebar), en üstte kasa/kâr/zarar kartı, parite mini kartları ile tek tıkla kokpite odaklanma; operasyon masasından fırsat radarının kaldırılması ve canlı kokpitte zaman dilimi grafiği altında 3'lü grid (Teknik Analiz & Radar, POI/FVG Seviye Havuzu, Canlı Olay Logları).
- [[04_Gelisme_ve_Hafiza/Sinyal_Yasam_Dongusu_Hata_Cozumleri]] — Bayat ACTIVE sinyal, bayat fiyatla dolum hataları ve kasa/kod uyumsuzlukları (hot-reload, pause, FSM).
- [[04_Gelisme_ve_Hafiza/TP1_Tam_Kapanis_ve_2sn_Yonetim]] — TP hedefinde kapanmama: TP1 yalnızca RISK_FREE yapıyordu; TP1 tam kapanış + 2 sn yönetim döngüsü.
- [[04_Gelisme_ve_Hafiza/Ayarlar_Sayfasi_Akordiyon_Modernizasyonu]] — Ayarlar (#tab-settings) sayfasının bağımsız açılıp kapanan Tailwind akordiyon yapısına dönüştürülmesi, varsayılan kapalı state ve test kalkanı.
- [[04_Gelisme_ve_Hafiza/Strateji_Yapilandirmasi_Akordiyon_Modernizasyonu]] — Strateji (#tab-strategy) yapılandırmasının 4 modüllü bağımsız akordiyon yapısına dönüştürülmesi, varsayılan kapalı state ve test kalkanı.
- [[04_Gelisme_ve_Hafiza/Tam_Sistem_Denetimi_2026-11-24]] — 6 ajanlı denetim: testlerin canlı DB'de panik kapanış yapması, 0-PnL panik, kalıcı "günlük" devre kesici, yetkisiz API.
- [[04_Gelisme_ve_Hafiza/Gunluk_PnL_ve_Devre_Kesici_Duzeltmesi]] — Kalıcı kilit hatası: günlük PnL tarih sınırı, aç/kapa devre kesici, kilitliyken sinyal üretimi, Günlük Zarar/Kâr kartları.
- [[04_Gelisme_ve_Hafiza/Islem_Analizi_2026-11-25]] — Derin işlem analizi: Biquote OHLC gecikmesi, autopilot haber kalkanının boş olması, sabit pip SL/ATR uyumsuzluğu, etkisiz skor filtreleri.
- [[04_Gelisme_ve_Hafiza/Arastirma_SLTP_ve_Strateji_Bosluklari_2026-11-25]] — 60 günlük backtest: SL/TP/giriş yöntemleri, rastgele taban karşılaştırması, bölge-çapalı yöntem önerisi, plan-kod boşluk tablosu, haber kaynağı doğrulaması.
- [[04_Gelisme_ve_Hafiza/Acil_Duzeltmeler_2026-11-26]] — A1–A8: test izolasyonu, canlı mid girişi ve bayat veri kapısı, tek bekleme süresi, devre kesici yeniden kontrolü, tek haber kaynağı (NewsService), OB geçersizliği ve bölge hafızası, günlük kâr/zarar arşivi (daily_pnl).
- [[04_Gelisme_ve_Hafiza/Islem_Analizi_2026-11-26]] — A1–A8 sonrası ilk gün: girişler canlı, döngü yok; XAU/NAS stopları 0,2 ATR, Asya seansı ve tatil işlemleri, açık risk > devre kesici payı, engellenen adaylar kaydedilmiyor.
- [[04_Gelisme_ve_Hafiza/Islem_Analizi_2026-11-27]] — 26–27.11 (#96–#107): −5,1R; OB'siz 75 puan, yönsüz displacement, yüzdesel EMA eşiği, oluşan mumla OB, bölge örtüşmesi, açık risk; what-if: K-B7 +647 $, seans/bölge yakınlığı kazananları da engelliyor.
- [[04_Gelisme_ve_Hafiza/Backtest_Mimarisi_Arastirma_2026-11-27]] — Backtest mimarisi araştırması: aynı kodla canlı/backtest (karar çekirdeği), M1'den oluşan mum, Dukascopy paritesi (−0,3 pip), PBO/DSR, doğrulama paketi V1–V8; plan onay bekliyor.
- [[04_Gelisme_ve_Hafiza/HistData_Veri_Kaynagi_2026-11-27]] — Dukascopy yavaşlatmasına çözüm: HistData yıllık/aylık M1 (5 sembol × 46 ay, 5 dk), ay bazında kaynak seçimi, NY duvar saati (DST) tuzağı, Dukascopy paritesi 0 dk / ~0 fark.
- [[04_Gelisme_ve_Hafiza/BT_Mutabakat_2026-11-27]] — V4 canlı mutabakatı 26.11: giriş 5/8 (eşleşmeyenlerin hepsi 75 puan eşiğinde), çıkış 5/5; NAS100 USTEC↔USATECH fiyat farkı.
- [[04_Gelisme_ve_Hafiza/BT_Mutabakat_2026-11-27_2200]] — V4 27.11 (karar günlüklü pencere): **GEÇTİ**, giriş 5/5, çıkış 5/5; BT'de 2 fazla işlem (veri kaynağı farkı). V5: 9619 aday, 0 sapma.
- [[04_Gelisme_ve_Hafiza/BT_Kosu_BASE_FAST_A_2026-11-27]] — İlk 4 yıllık temel koşu (hızlı mod): 6350 işlem, −0,072R/işlem, rastgele yönden anlamlı biçimde kötü.
- [[04_Gelisme_ve_Hafiza/BT_Kosu_BASE_A_2026-11-28]] — Temel koşu 5 dk (canlıya yakın, takvim kalkanı açık): 8346 işlem, −0,065R [−0,096; −0,034], rastgele yönden −0,074R kötü; brüt −0,023R. USDJPY ≈0, XAU/GBP en kötü.
- [[04_Gelisme_ve_Hafiza/Tatil_Etkisi_Analizi_2026-11-27]] — Tatil kuralı yok; FF "Holiday" LOW sayılıyor. 26.11 Şükran: 9/9 SL (−1.994 $). 4 yılda tam tatil E[R] −0,43 [−0,65; −0,20] vs normal −0,07. Tatil Kalkanı planı (E14).
- [[04_Gelisme_ve_Hafiza/BT_E14_2026-11-27]] — E14 tatil kalkanı A/B: **kabul** (risk). Δ +0,009R [+0,001; +0,018], en büyük düşüş 464 → 398R.
- [[04_Gelisme_ve_Hafiza/Zaman_Kurallari_Tekillestirme_2026-11-27]] — Rollover/Cuma/Çarşamba/haber dakikası: 6 dağınık tanım tek modüle indi; ölü ayarlar silindi; eski/yeni kod aynı işlemleri açtı.
- [[04_Gelisme_ve_Hafiza/BT_E14_Kilitli_2026-11-27]] — E14 holdout (08–11.2026): belirsiz, Δ −0,007R [−0,034; +0,016]; doğrulanmadı.
- [[04_Gelisme_ve_Hafiza/BT_E17_2026-11-27]] — E17 kapalı seans: belirsiz, etkisi nötr (Δ +0,001R, 12 işlem).
- [[04_Gelisme_ve_Hafiza/BT_E18_2026-11-27]] — E18 NY saatli rollover: belirsiz, hafif olumsuz (Δ −0,003R, düşüş 460 → 477R).
- [[04_Gelisme_ve_Hafiza/SMC_Uygunluk_Denetimi_OB_FVG_2026-11-25]] — Sinyal algoritmasının OB/FVG/BOS tanımlarına uygunluğu: OB temaslarının %5,8'i SMC-uyumlu, yön SMA50'den, SMC bonus puan; ölçüm ve eksik listesi.
- [[04_Gelisme_ve_Hafiza/Kaynak_Dogrulama_SMC_2026-11-26]] — Önceki araştırma iddialarının doğrulanması (kaynaksız %58–68 kazanma iddiası vb.) ve doğrulanmış ampirik SMC/OB/FVG çalışmaları.
- [[04_Gelisme_ve_Hafiza/Tam_Sistem_Analizi_ve_Puanlama_2026-11-26]] — Katman bazında eksikler (veri, karar, filtre, yürütme, risk, backtest lookahead) ve mevcut/gelişmiş sistem puanlaması.
- [[04_Gelisme_ve_Hafiza/Lab_Beklenti_ve_Karar_Dogrulama_2026-11-26]] — Lab rev2 kritik eksikleri (G1–G9), gerçekçi doğruluk beklentisi ve kararların A/B backtest protokolü.
- [[04_Gelisme_ve_Hafiza/Durum_Analizi_BT_Lab_ve_SMC_Plani_2026-11-28]] — Backtest Lab sonrası durum: BASE −0,065R (8346 işlem), E02/E03/E08/E10 geçersiz ön kayıt, taban net/brüt tutarsızlığı, SMC planı rev3 ve güncel puan.
- [[04_Gelisme_ve_Hafiza/Kiyas_Mevcut_Zincir_vs_SMC_v2_2026-11-29]] — Mevcut zincir vs SMC v2 taslağı ön ölçümü (aynı H1/M1 simülatör, 2023–26): v2 0,52 işlem/gün, net −0,101R (belirsiz), toplam kayıp ve düşüş ~10 kat az.
- [[04_Gelisme_ve_Hafiza/BT_SMC2_1Y_2026-11-29]] — Backtest Lab SMC v2, son 1 yıl (2025-08 → 2026-08): 102 işlem, net −0,286R [−0,537; −0,033]; bugünkü zincir −0,073R; Δ −0,21R (belirsiz), canlıya önerilmez.
- [[04_Gelisme_ve_Hafiza/Karar_Dogrulugu_Analizi_2026-11-29]] — Mevcut zincirin karar doğruluğu otopsisi (8128 işlem): yön isabeti %48,5 (bilgi yok), ters yön rastgeleden +0,02R iyi; ATR stop, zaman/sıklık paketi ve SMC süpürme-dönüşü ön kayıtlı deney adayları.
- [[04_Gelisme_ve_Hafiza/Kalici_Cozum_Ablasyon_ve_Sweep_CHoCH_2026-11-30]] — Faz 0 canlı korumaları (`is_open`, `E12` açık risk devre kesicisi, `/knowledge` senkronu) ve 12 kol 3,5 yıllık Lab ablasyonu (`P3A_WIDER_5M`: +0,061R, +$15.264, WF %100, `belirsiz`; `E02_CLEAN`/`P3B`/`E07`/`P4_META_ML` elendi).
- [[04_Gelisme_ve_Hafiza/Sistem_Kontrol_ve_Loglama_Mimarisi_2026-11-30]] — 30.11 canlı sistem kontrolü (`Şimdi Tara`, 5 parite taraması, `#tab-settings` ölü/kopuk alanlar) ve `audit_events` tabanlı İşlem Loglama Mimarisi analizi.
- [[04_Gelisme_ve_Hafiza/Kokpit_Analizler_Sekmesi_2026-12-01]] — (kaldırıldı 06.12) Canlı Kokpit alt sekmeleri (`Canlı Durum` + `Analizler`), `GET /api/v1/cockpit/analytics`, Sweep+CHoCH BSL/SSL teşhisi, piyasa karakteri, Run 35 beklenti kıyası ve takvimli gün otopsisi.
- [[04_Gelisme_ve_Hafiza/Karar_Zinciri_Puanlama_Denetimi_2026-12-02]] — Karar zinciri & puanlama denetimi: puan = kırılım toplamı (0/40/60/85), gerçek takılma kodları, elle uygulamada ZONE_USED, V5 doğru zincir ayarıyla, bozuk ayarda CONFIG_INVALID kilidi.
- [[04_Gelisme_ve_Hafiza/BT_E19_2026-12-03]] — E19 Lab A/B: R bandı 3,0–5,0 ATR vs canlı 1,0–4,5 (5 dk, 2023-01→2026-08): +0,104R vs +0,061R, Δ +0,043R [−0,023; +0,110] **belirsiz**, WF %62, max DD 20,0R → 14,2R; in-sample.
- [[04_Gelisme_ve_Hafiza/BT_E19_Kilitli_2026-12-04]] — E19 kilitli dönem (2026-08→2026-12): B +0,157R vs A +0,131R, Δ +0,025R [−0,154; +0,218] **belirsiz**; PnL $2.932 vs $2.966, her iki kol rastgeleden geri (−0,022 / −0,055R). Canlıyı otomatik değiştirmeye kanıt yok.
- [[04_Gelisme_ve_Hafiza/Islem_Analizi_2026-12-03]] — 03.12 (#117 `NAS100 BUY`, açık +$46,15 / +0,10R): canlı giriş ve V5 0 sapma doğrulandı; 3,98× ATR geniş bacaklı `confirm` girişi, açık pozisyonda 39× `SHIELD_BLOCKED: ZONE_USED` log gürültüsü, yarınki NFP korumasızlığı ve `USTEC` WS eksikliği tespit edildi.
- [[04_Gelisme_ve_Hafiza/Canli_Veri_WS_ve_Kokpit_Mum_Guncellemesi_2026-12-03]] — 03.12 canlı veri & kokpit güncellemesi: dinamik `USTEC`/izleme listesi SignalR `Subscribe`, 15 sn bayatlık süzgeci, REST `stale: true`/retry kalkanı, `ScreenerEngine` WS önceliği + `last_bars`, çoklu sembol `market_tick`, `NAS100` 2 ondalık ve Strateji 6. akordiyondan ayarlanabilir `200` mum (`586 passed`).
- [[04_Gelisme_ve_Hafiza/Etkin_Pariteler_SubSecond_WS_ve_Minimum_Yuk_2026-12-04]] — 04.12 Etkin Pariteler sub-second WS akışı, `<5 ms` TP/SL ve minimum sunucu yükü: `DatabaseManager` açık işlem RAM önbelleği, `manage_symbol_on_tick`, `TickStreamCoalescer` (250 ms) + `radar_tick`, `ScreenerEngine` saatlik H1 + Parquet RAM önbelleği, `ui/index.html` `livePrices` + WS `candleSeries.update()` + polling temizliği (`595 passed`).
- [[04_Gelisme_ve_Hafiza/Sinyaller_Backtest_Gorunumu_2026-12-06]] — 06.12 `Sinyaller → Backtest` (Sweep+CHoCH) görünümü ve M1 doğruluk denetimi: izole `src/execution/backtest_view_service.py`, `/api/v1/signals-view/bt/*` uçları, `ui/signals/signals_bt_panel.js` (7. modül), B1 yalnızca `sweep_reversal` (`13` koşu), B2 `🔒 Kilitli Dönem` (`#40/#43/#44`), B3 `bt_blocked` hariç, `TP2` gizli (`has_tp2=false`) ve sıfır fallback `load_mid()` HistData/Dukascopy M1 ile 5 maddelik denetim (`606 passed`).
- [[04_Gelisme_ve_Hafiza/Sinyaller_Sayfasi_Ve_Moduler_Yapi_2026-12-05]] — 05.12 `İşlemler` / `Sinyaller` sekme ayrımı ve modüler yapı inceleme çalışma alanı: izole `src/smc/sweep_anatomy.py`, `src/execution/signals_view_service.py`, `src/api/signals_routes.py` (`/api/v1/signals-view`), `ui/signals/*.js` (6 modül), `Anlamlı Geçmiş` (`68` kayıt), aç/kapa `Yapı`/`FVG`/`R:R`/`TP2`/`Ön Likidite` katmanları ve deterministik MFE/MAE teşhisi (`603 passed`).
- [[04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu]] — Güncel test sayısı, TDD doğrulama ve modüler bileşen raporu.
- [[04_Gelisme_ve_Hafiza/5_Buyuk_Otorite_Metodoloji_Matrisi]] — ICT, Photon, Phantom, MentFX ve TTrades metodolojilerinin karşılaştırmalı analizi.
- [[04_Gelisme_ve_Hafiza/Quant_ve_Topluluk_Tuzaklari]] — r/algotrading verileri (%48-52 placebo oranı), lookahead bias, geciken OB'ler ve spread patlamaları.
- [[04_Gelisme_ve_Hafiza/Gelistirme_Kurallari_ve_Invariantlar]] — Proje boyunca asla ihlal edilmeyecek kurallar ve kontrol listesi.

---

## Dataview Durum Sorgusu

```dataview
TABLE durum AS "Geliştirme Durumu", katman AS "Mimari Katman", zaman_dilimi AS "Zaman Dilimi"
FROM ""
WHERE katman != null
SORT file.name ASC
```
