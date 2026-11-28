# Plan: SMC / Order Block / FVG Trade Simülasyon Aracı (Strateji Laboratuvarı v1)

> **rev1.1 (26.11 10:25):** Bu dosya tasarım belgesidir. Görev bazlı uygulama planı: `.hermes/plans/2026-11-26_102500-smc-lab-uygulama-plani.md`. rev3/rev4 acil düzeltmeleri (A1–A8) uygulandı (187 passed). Reddedilmiş korelasyon kalkanı nedeniyle L4'teki "USD maruziyet tavanı" çıkarıldı.

- Tarih: 2026-11-26
- Temel: `ac75a4c` + çalışma ağacı (140 passed, 1 deselected — panik testi hariç)
- İlişkili plan: `.hermes/plans/2026-11-25_224631-veri-guvenilirligi-ve-strateji-geometrisi.md` (rev3). Bu plan rev3'ün **Faz 5 (Strateji Laboratuvarı)** maddesini genişletir ve **Faz 3 (skor v2)** maddesinin yerine geçer. rev3 Faz 0–1 (test izolasyonu, canlı mid, cooldown, tek haber kaynağı) önce yapılır.
- Kaynak doğrulaması: `vault/04_Gelisme_ve_Hafiza/Kaynak_Dogrulama_SMC_2026-11-26.md`
- Test komutu: `PYTHONPATH=. .venv/bin/pytest tests -q --deselect tests/test_api.py::test_control_pause_and_panic_close`
- Değişmezler: `calculate_trade_metrics` çarpanları (FX 100k, XAU 100 oz, endeks 1) aynen kalır; devre kesici yalnızca yeni işlemi kilitler; WS ping ve alias haritası korunur.

## 0. Yön belirleyen gerçek
Bağımsız ve titiz testlerin hiçbiri (eXpeed 15 yıl M1, Vossebuerger 18 yıl/108 konfig, backtestingmax 30 test, forextester 264 bin FVG, nordman 38 bin FVG, harshatangirala 44 kavram, statoasis 648 test) OB/FVG/SMC'nin **öğretildiği haliyle** maliyet sonrası sağlam bir kenar ürettiğini göstermedi. Pozitif ama doğrulanması gereken izler:
- Trend rejimi yönü taşıyor (Taylor 2026, arXiv:2610.35887).
- H4 OB testleri H1/M15'ten daha az kötü (backtestingmax: kârlı 3 testin hepsi H4; eXpeed: H4 ilk dönüş).
- Likidite süpürmesi **devam** yönünü öngörüyor, ders kitabındaki dönüşü değil (Mahadzva 2026, SSRN 7430998).
- EURUSD H1 CHoCH+FVG **tersine (fade)** işlem holdout'ta PF 1,50 (aynı kaynak, p=0,019).
- FVG/OB bölgesi rastgele seviyeden 5–15 dk daha iyi tutuyor (nordman). Bu bilgi bir bağlam sinyali, tek başına tetik değil.

Bu yüzden araç "kanıtlanmış bir stratejiyi uygulayan bot" olarak değil, **kanonik tanımları birebir uygulayıp kanıt üreten simülatör** olarak kurulur. Canlıya (paper) yalnızca kanıt kapısını geçen kurulum modeli çıkar.

## 1. Hedef mimari

```
L0 Veri ─ Dukascopy M1 (2012→) → Parquet/DuckDB → NY 17:00 hizalı M5/M15/H1/H4/D1/W1
L1 SMC primitifleri (saf fonksiyon, her nesnede created_idx + confirmed_idx)
   swing(iç/dış) · yapı(BOS/CHoCH, iç/dış) · likidite(EQH/EQL, PDH/PDL, PWH/PWL, Asya) · sweep
   displacement · FVG(+CE, IFVG, BPR, durum) · OB(+MT, breaker, durum) · dealing range/PD/OTE · seans(DST)
L2 Kurulum modelleri (bildirimsel pydantic/YAML) + tabanlar (rastgele yön, eşlenik kontrol seviyesi, trend-only)
L3 Yürütme simülatörü (olay güdümlü; LTF yolu; limit/stop/market; trade-through dolum; spread/kayma/swap)
L4 Risk (yüzde risk lotu yalnızca simülasyon $ eğrisi için, günlük limit) — calculate_trade_metrics çarpanlarıyla
L5 Değerlendirme (R, beklenti+bootstrap GA, PF, DD, MFE/MAE; walk-forward; dokunulmamış holdout; BH; DSR)
L6 Ürün (API job + UI: model seç, çalıştır, equity, işlem listesi, grafik üstünde bölgeler)
L7 Kanıt kapısı → paper autopilot (screener aynı L1/L2 kodunu kullanır: sim/canlı paritesi)
```

### L1 kanonik tanımlar (referanslar sabitlenir, parametreler ayarlanabilir)
| Primitif | Varsayılan tanım | Referans | Lookahead önlemi |
|---|---|---|---|
| Swing | Pivot k bar sol/sağ; iç k=3, dış k=10 (LuxAlgo: iç 5, swing 50 seçenek) | LuxAlgo SMC, smc lib | `confirmed_idx = i + k`; smc lib `shift(-n)` kullanır → doğrudan kullanılmaz |
| BOS/CHoCH | Gövde kapanışı; her seviye tek olay; trend `None` ile başlar; iç ve dış ayrı | LuxAlgo, vault SMC motoru | Kırılım mumu kapanınca |
| Sweep | Fitil seviyeyi ≥ x·ATR aşar, kapanış seviyenin içinde | Vault CISD notu (C2 closure), Mahadzva | Mum kapanışı |
| Displacement | Gövde ≥ 1,2·ATR14, fitiller ≤ 0,36·gövde, yön kaydı | Vault SMC motoru | Mum kapanışı |
| FVG | 3 mum, boşluk ≥ 0,5·ATR (eşik parametre); CE; durumlar: taze → dokunuldu → CE → doldu → ters (IFVG) | ICT/LuxAlgo, smc lib, forextester | 3. mum kapanışı |
| OB (A: eXpeed) | Ters renkli mum, 12 mumun en düşüğü/yükseği, gövde ≥ 0,1·ATR; 12 mum içinde yüksek aşılıp kapanışla doğrulanır; uzak kenar = OB ve sonraki mumun dibi | eXpeed (önceden sabitlenmiş kural) | Doğrulama mumu kapanınca |
| OB (B: ICT/LuxAlgo) | Yapıyı kıran displacement öncesi son ters mum; outlier < 2·ATR | ICT, LuxAlgo, vault | Kırılım kapanınca |
| OB durumu | taze → ilk temas (mitigated) → MT ihlali → uzak kenar ötesi kapanış (invalid → breaker) | ICT | Bar bar güncellenir |
| Dealing range / PD / OTE | Son dış swing yüksek/düşük; EQ %50; OTE %62–79 | ICT, eXpeed PD çalışması | Swing teyidiyle |
| Seans/Killzone | New York saatine göre (DST dahil): Londra 02–05 NY, NY AM 07–10 NY | ICT, eXpeed (NY saati) | — (mevcut kod sabit UTC, DST yok) |

### L2 kurulum modelleri (ilk sürüm)
| Kod | Model | Neden |
|---|---|---|
| M-OB1 | H4/H1 OB ilk dönüş, yakın kenar limit, SL uzak kenar + 0,25 ATR, 2R | eXpeed/backtestingmax protokolü (karşılaştırılabilir) |
| M-FVG1 | HTF yönünde FVG tap-and-reject (LTF kapanış teyidi) | MoAbdullahi (IS pozitif, OOS negatif → doğrulama) |
| M-A+ | HTF bias + karşı likidite süpürmesi + CHoCH + displacement FVG/OB girişi + PD | "Klasik A+" (vault IDM/CISD notları) |
| M-SWC | Süpürme sonrası **devam** | Mahadzva bulgusu |
| M-FADE | CHoCH+FVG tersine | Mahadzva (EURUSD H1) |
| B-RND / B-CTRL / B-TREND | Rastgele yön (aynı an), eşlenik kontrol seviyesi, trend-only | Her raporda zorunlu taban |
Kapı/filtreler (her modele bağımsız aç/kapa): HTF bias (D1/H4 yapı), PD, killzone, haber penceresi, rejim.

### L3 yürütme gerçekçiliği
- Yol: giriş ve çıkış LTF (M1, yoksa M5) ile; aynı barda SL ve TP → SL.
- Limit dolumu varsayılan **trade-through** (1 tick/0,1 pip geçmeli); "touch" yalnızca karşılaştırma için. Boşlukla açılışta dolum = açılış.
- Maliyet: sembol bazında spread tablosu (+ rollover genişlemesi), kayma, komisyon, swap (Çarşamba ×3).
- Pozisyon: sembol başına tek; bölge başına tek işlem (zone memory); TTL; zaman stopu; opsiyonel %50 TP1 + BE + trailing.

### L5 kanıt kapısı (paper autopilot'a terfi şartı)
1. Holdout (hiç bakılmamış dönem) + walk-forward OOS'ta beklenti > 0, bootstrap %95 GA alt sınırı > 0, maliyet sonrası.
2. Rastgele yön ve kontrol seviyesi tabanını BH-düzeltilmiş p < 0,05 ile geçer.
3. OOS'ta ≥ 200 işlem; walk-forward verimliliği 0,5–1,5; sembollerin çoğunda aynı işaret.
4. Parametreler holdout'tan önce dondurulur; denenen varyant sayısı rapora yazılır (Deflated Sharpe).
Kapıyı geçemeyen model "araştırma" etiketinde kalır; UI bunu açıkça gösterir.

## 2. Fazlar (TDD)
| Faz | İş | Ana testler |
|---|---|---|
| F0 | rev3 Faz 0–1 (test izolasyonu, canlı mid girişi, cooldown, tek haber kaynağı) + `isOpen` mumunun atılması | `test_tests_never_touch_live_db`, `test_fetch_drops_open_bar` |
| F1 | Veri katmanı: Dukascopy içe aktarıcı, Parquet/DuckDB, NY hizalı yeniden örnekleme, veri kalite raporu (boşluk, düz bar, DST) | Örnek M1 dosyasından H1/H4 birebir; DST geçiş günü; boşluk tespiti |
| F2 | `src/smc/v2/` primitifleri (L1) | Elle kurulmuş fikstürlerle altın testler; **önek özelliği testi**: veri kesilerek hesaplanan sonuçlar, tam veride `confirmed_idx ≤ t` olanlarla aynı olmalı (lookahead yok) |
| F3 | Yürütme simülatörü + maliyet modeli | Limit trade-through, gap dolumu, SL-önce, swap, bölge hafızası, PnL'in `calculate_trade_metrics` ile tutarlılığı |
| F4 | Kurulum modelleri + tabanlar (L2) | Her model için kural birim testleri; rastgele taban tohum determinizmi |
| F5 | Değerlendirme (L5): metrikler, bootstrap, walk-forward, BH, DSR, rapor JSON/HTML | Bilinen dağılımla metrik doğrulaması; sıfır-kenar kalibrasyon testi (yanlış pozitif ≤ %5) |
| F6 | API (`POST /api/v1/lab/runs`, `GET /lab/runs/{id}`, iş kuyruğu) + UI "Simülasyon" sekmesi (Lightweight Charts üstünde bölgeler, işlem tekrar oynatma) | Uç nokta şeması; UI ID testleri (`test_ui_lab.py`) |
| F7 | Parite: screener ve autopilot L1/L2'yi kullanır; aktif model yalnızca kapıyı geçmiş olabilir; rev3 Faz 2 bölge-çapalı SL bu katmanda | Aynı bar dizisinde sim ve canlı aynı sinyali üretir (parite testi) |
| F8 | Vault + Bilgi Bankası + mevcut sentetik `/backtest/run` kaldırılır/yeniden yönlendirilir | — |

## 3. Açık kararlar
| # | Karar | Önerim |
|---|---|---|
| D1 | Tarihsel veri kaynağı | Dukascopy M1 (ücretsiz, eXpeed/Vossebuerger aynı kaynak). **Kurulum gerekir** (Python `dukascopy-python` veya `dukascopy-node`): onayın olmadan kurulmayacak |
| D2 | Dönem ve holdout | 2015–2026; holdout: 2015–2017 (dokunulmaz) + son 6 ay ileri test |
| D3 | Semboller | EURUSD, GBPUSD, USDJPY, XAUUSD, NAS100 |
| D4 | Ana zaman dilimleri | Bağlam D1/H4, kurulum H4/H1, tetik/yol M5/M1 |
| D5 | Dolum modeli | Varsayılan trade-through |
| D6 | Kanıt kapısı eşikleri | Yukarıdaki 4 madde |
| D7 | Kapı geçilene kadar canlı paper autopilot | Açık kalsın, UI'da "deneysel" etiketiyle; yalnızca rev3 güvenlik düzeltmeleri uygulanır, kapıyı geçmemiş model canlıya bağlanmaz |
| D8 | Disk | M1 5 sembol ~11 yıl ≈ 1–2 GB Parquet; sunucu diskinde onay |
