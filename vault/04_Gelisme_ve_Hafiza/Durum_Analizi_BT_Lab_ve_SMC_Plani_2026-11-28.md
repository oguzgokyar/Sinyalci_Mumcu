---
title: Durum Analizi — Backtest Lab Sonrası SMC Planı (28.11.2026)
created: 2026-11-28
type: audit
tags: [backtest, lab, smc, denetim, puanlama]
---

# Durum Analizi — Backtest Lab Sonrası SMC Planının Geçerliliği

- durum:: analiz_tamam_plan_rev3_onay_bekliyor
- katman:: sistem
- plan:: `.hermes/plans/2026-11-26_102500-smc-lab-uygulama-plani.md` (rev3)
- ilgili:: [[BT_Kosu_BASE_A_2026-11-28]], [[BT_Mutabakat_2026-11-27_2200]], [[Lab_Beklenti_ve_Karar_Dogrulama_2026-11-26]], [[Tam_Sistem_Analizi_ve_Puanlama_2026-11-26]]

## Gelinen nokta
- **Lab canlı motorun kendisini çalıştırıyor:** `BacktestRunner` → `AutopilotEngine` + SimClock + HistoricalMarket. V4 mutabakatı 5/5 eşleşti; muhasebe tutarlı; 443 test geçiyor.
- **BASE (2023-01 → 2026-07, 5 sembol, 5 dk kadans):**
  - 8346 işlem, kazanma oranı %32,9
  - Brüt −0,023R; net −0,065R [−0,096; −0,034]
  - Maliyet 0,042R/işlem
  - Günde 8,4 işlem; çıkıştan sonraki 60 dk içinde yeniden giriş %27,6; medyan tutma 164 dk
- **Rastgele yön tabanı:** brüt +0,009R. Ters yön brüt +0,031R, maliyet sonrası ≈ −0,011R. Legacy sinyal rastgeleden yaklaşık 0,03R (brüt) kötü.

## Kritik bulgular
1. **E02/E03/E08/E10 geçersiz.** Dördünün B kolu `include_forming: false`, `kv: {}`, yalnızca XAUUSD. Sonuçları birebir aynı. Katalogda `flag=None` olan adaylar ön kayıttan geçiyor (`bt_routes.py:222-261`). Bunlar aslında "E01-XAU" ölçümü: kapanmış mumla karar XAU'da −0,103R [−0,194; −0,012].
2. **Taban karşılaştırması net ile brüt.** `vs_random` stratejinin net değerini tabanın brüt değeriyle karşılaştırıyor; fark ≈ 0,042R abartılı.
3. **İşlem kayıtlarında sinyal üst verisi yok.** Skor ve bileşen kırılımı yapılamıyor.
4. **Spread modeli zayıf.** ASK yalnızca 26 gün (Kasım 2026); saatlik medyan model 2023–2026'ya uygulanıyor. BID kaynağı HistData; Temmuz 2026'da Dukascopy ile birebir aynı.
5. **SMC katmanı yok.** Katalog E02–E13 uygulanmamış. Motor yalnızca sabit pip SL ve piyasa girişi yapıyor; HTF portu yok.

## Emir karar yolları (28.11, kodla doğrulandı)
- **Karar algoritması tek:** `score_bars` (SMA50 yönü + skor ≥ 75) ve sabit pip SL/TP (`autopilot_engine.py:788-831`).
- **Açılış yolu 1 — Otopilot:** `autopilot_enabled=true` (canlıda açık). 18 sn'de bir `run_cycle` çalışır; cooldown, haber, takvim, ZONE_USED, giriş kapısı, devre kesici ve en fazla 5 pozisyon kontrol edilir.
- **Açılış yolu 2 — Elle uygulama:** `POST /signals/{id}/execute` (`routes.py:311-359`). Yalnızca ACTIVE, canlı fiyat ve sinyal geçerliliğine bakar. **Devre kesici, cooldown, ZONE_USED, haber/takvim, aynı sembolde açık pozisyon ve 5 pozisyon sınırı kontrol edilmez.**
- **Durum — Kilitli:** Devre kesici açıkken `generate_signals_when_locked=true` ile otopilot sinyal üretir, işlem açmaz.
- **Ölü kontrol:** `/control/pause` yalnızca `is_bot_paused` bayrağını değiştirir; hiçbir döngü bu bayrağı okumaz (`routes.py:46, 432-443`).
- **Bağlı değil:** `AccountMode` (DEMO/LIVE) şemada var ama kullanılmıyor; tüm işlemler paper.

## Strateji sayfası ve pipeline denetimi (28.11, kod + karar günlüğü)
- **Sayfadaki 11 adımlı pipeline kurgusal:** `/strategy/steps` sabit metin döndürüyor. HMM, CatBoost, CISD, M15/M5 teyidi, MT5 limit emri, kayma kalkanı hiçbirini `run_cycle` çalıştırmıyor.
- **Algoritma ayarları bağlı değil ya da yanlış:**
  - "Min skor 6–11 / varsayılan 8": gerçek eşik kodda sabit 75/100.
  - "FVG min ATR" kullanılmıyor.
  - "TP1 kısmi %" yalnızca eski `/backtest/run` motorunda kullanılıyor.
- **Eski hızlı backtest kartı** (`runBacktestSimulation`) INVARIANT 8 ihlali; kaldırılacak.
- **Gerçek zincir:**
  1. H1 mum
  2. Skor: SMA50 yönü 20, EMA10 pullback 15, RSI 15, son OB teması 25, yönlü FVG varlığı 15, displacement 10
  3. ≥ 75
  4. Cooldown / haber / takvim / ZONE_USED / giriş kapısı
  5. Sabit pip SL + 2R
  6. Sinyal
  7. Devre kesici + açık sembol + 5 pozisyon kontrolü
  8. Paper işlem
- **OB zorunlu değil:** OB'siz yol 20+15+15+15+10 = 75 eşiği tutuyor. 27.11 günlüğü: 1925 döngü, ≥75 aday-döngü 616, bunların yalnızca 179'unda (%29) OB teması var. FVG yalnızca "var mı" diye bakılıyor, fiyatın FVG içinde olup olmadığına bakılmıyor.
- **Görünmeyen engeller:** 616 uygun aday-döngüden 66'sı ZONE_USED, 5'i işlem oldu. Kalanlar (cooldown, açık sembol, mevcut ACTIVE sinyal) `blocked` listesine nedenle yazılmıyor. Cooldown kontrolü `qualifies` hesabından önce `continue` ediyor.
- **Hazır veri kaynağı:** karar günlüğü `data/journal/*.jsonl.gz` (27.11'den beri, her döngü). Strateji sayfasının huni ve zaman çizelgesi buradan beslenir.
- **Uygulandı (28.11 23:15 UTC):** tek karar zinciri + Strateji sayfası. Ayrıntı: [[02_Cekirdek_Moduller/Karar_Zinciri_ve_Strateji_Sayfasi]].
  - Elle uygulama, otopilotun kalkan ve kilitlerinden geçer.
  - `/backtest/run`, `/strategy/steps` ve ölü duraklat bayrağı kaldırıldı.
  - Kokpit skoru artık zincirin kendi kararı.
  - 473 test geçiyor.
- **P0 uygulandı (28.11 23:45 UTC):**
  - E02, E03, E08 ve E10 defterde `geçersiz`.
  - Ön kayıt artık kodu olmayan adayı ve bayrağına dokunmayan B kolunu reddediyor.
  - Rastgele taban net↔net karşılaştırılıyor. BASE rastgeleden −0,032R [−0,060; −0,002] kötü (hâlâ anlamlı; eski −0,074R abartılıydı).
  - İşlem kayıtlarında sinyal skoru ve gerekçesi var.
  - Toplam karşılaştırma sayacı eklendi.
  - Spread modeli (P0.4) bekliyor.
  - 479 test geçiyor.

## Karşılaştırma: görünürlük planı ve 11 adımlı tasarım (28.11)
- **Görünürlük + tek zincir planı** (`2026-11-28_224500`) karar mantığını değiştirmez. Beklenti BASE ile aynı (−0,065R); etkisi teşhis ve elle işlem koruması.
- **11 adımlı tasarımın SMC çekirdeği** (adım 1–4, 7: HTF yön, POI, temas bekleme, LTF CISD, bölge kenarından giriş, yapısal SL) daha yüksek potansiyel taşır. SMC v2 planı (rev4) zaten bunu hedefliyor.
- **Adım 5 (HMM + CatBoost):** eğitilmiş model ve etiket yok. 300–800 işlemle aşırı uyum riski yüksek. Kanıtsız eklenmez.
- **Adım 9 (2R'de %50 + BE):** kazanma oranını kozmetik olarak artırır. Beklenti ancak P(4R | 2R) > 0,5 ise artar. Lab'da A/B ile seçilir.
- **Karar:** iki iş rakip değil. Önce tek zincir + görünürlük, sonra 11 adımın SMC çekirdeği SMC v2 olarak aynı zincire; her adım Lab'da tek değişkenle.

## Planın geçerliliği
- **Yapıldı (yeniden yapılmayacak):** L1, L3, L5, L6, L7, G2, G3, G4, G5, G9, G6'nın çoğu.
- **Hâlâ gerekli:** L2 primitifleri, L4 modelleri, kanıt kapısı, gölge mod. Bunlar Lab üzerine S1–S5 olarak eklenecek; önce P0 ölçüm düzeltmeleri.

## Puan
| Boyut (ağırlık) | 26.11 | 28.11 | SMC sonrası |
|---|---|---|---|
| Yöntem sadakati (20) | 5 | 5 | 17 |
| Kanıtlanmış kenar (25) | 3 | 2 | 5–15 |
| Yürütme (15) | 6 | 7 | 12 |
| Risk (15) | 8 | 10 | 12 |
| Veri (10) | 5 | 8 | 9 |
| Simülasyon / doğrulama (15) | 2 | 12 | 14 |
| **Toplam** | **29** | **44** | **69–79** |

Kârlı işlem puanı: 10 → 8 (zarar artık yüksek güvenle ölçüldü) → SMC sonrası 25–35; bir model kapıdan geçerse 45–55.

## Beklenen doğruluk (Lab verisiyle güncel)
| Metrik | Şimdi (ölçüldü) | Beklenen |
|---|---|---|
| Tespit doğruluğu | ~%6 | ~%100 |
| Günlük işlem | 8,4 | 0,3–1,5 |
| Maliyet / R | 0,042 | 0,015–0,025 |
| Kazanma oranı (2R) | %32,9 | %31–37 |
| Brüt beklenti | −0,023R | −0,03…+0,05R |
| Net beklenti | −0,065R | −0,05…+0,03R |
| Yıllık toplam R | ≈ −150R | −30…+20R |
| Kapıyı geçen model olasılığı | — | ~%15–25 |

## SMC v2 uygulama planı (28.11 23:40, onay bekliyor)
- Plan: `.hermes/plans/2026-11-28_234001-smc-v2-tek-zincir.md` (rev4'ün yerine geçen uygulanabilir plan; `legacy|smc` seçici yok).
- Kurulum (ön kayıtlı): H4 son kırılım yönü → H1 aynı yönde en son kırılım (≤48 mum) → bacağın OB'si (zorunlu) → OB'ye en yakın FVG (≥0,3 ATR) → canlı fiyat FVG içinde, ilk dönüş → SL = OB uzak kenarı ∓ 0,1 ATR, R bandı 0,5–3 ATR, TP 2R; lot risk bazlı (%1).
- Yalnızca kapanmış mumlar; önek (lookahead) testi taslakta 40/40 geçti; değerlendirme ~0,8 ms.
- `score_bars` + SMA/EMA/RSI + `structure_engine`/`fvg_engine`/`SetupScorer` silinir (INVARIANT 8).
- Lab: `HistoricalMarket.bars_h4`, günlük v2, `bt.py compare-runs 18 <id>`; kapı G1 (Δ üst GA ≥ 0, maliyet/R ve işlem/gün < BASE), G2 (rastgeleye göre alt GA > 0 = kenar).
- Commit'ler: `907c1de` (önceki oturum UI + notlar), `8d12b28` (tek zincir + Strateji + P0).

- 29.11 ön ölçüm: [[04_Gelisme_ve_Hafiza/Kiyas_Mevcut_Zincir_vs_SMC_v2_2026-11-29]] — v2 işlem başına belirsiz (Δ −0,041R [−0,173; +0,088]); toplam kayıp/düşüş ~10 kat az.

## Çoklu pipeline değerlendirmesi (29.11, karar bekliyor)
Soru: biri geliştirilip test edilirken diğeri canlı otopilotta çalışsın.
- M1 Sürümlü tek zincir: canlı = `master`, geliştirme = `smc-v2` dalı + Lab; kapıdan geçen sürüm canlının yerine geçer. INVARIANT 8 ile tam uyumlu (şu anki plan).
- M2 Test örneği (staging): ayrı worktree + ayrı port (:8001) + ayrı `SINYALCI_SQLITE_PATH/DUCKDB_PATH/SETTINGS_FILE/JOURNAL_DIR`, kendi paper kasası; canlı veriyle ileri test. Her örnekte tek zincir; INVARIANT 8 "örnek başına tek zincir, emir yetkisi tek örnekte" diye netleştirilmeli.
- M3 Aynı süreçte gölge zincir / M4 iki zincirin aynı kasada emir açması: INVARIANT 8 ihlali → önerilmez.
- Kaynak: 2 çekirdek, ~780 MB boş RAM; canlı uvicorn ~100 MB; sunucuda eski kopyalar da çalışıyor (`/opt/data/Sinyalciv2`, `/opt/data/Sinyalci_Forex` dashboard'ları).
- İstatistik: v2 ~0,5 işlem/gün → 3 ayda ~45 işlem; ileri test kenar kanıtlamaz, uygulama/parite doğrular. Kanıt Lab'den.
