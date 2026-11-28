---
title: SMC Simülasyon Mimarisi (Strateji Laboratuvarı v1)
created: 2026-11-26
type: architecture
tags: [mimari, simulasyon, backtest, smc, orderblock, fvg]
---

# SMC Simülasyon Mimarisi (Strateji Laboratuvarı v1)

- durum:: plan_onay_bekliyor
- katman:: arastirma_ve_yurutme
- zaman_dilimi:: D1/H4 bağlam · H4/H1 kurulum · M5/M1 yol
- plan:: `.hermes/plans/2026-11-26_000752-smc-simulasyon-mimarisi.md` (tasarım), `.hermes/plans/2026-11-26_102500-smc-lab-uygulama-plani.md` (uygulama: L0–L9, TDD görevleri)
- veri_kaynagi:: Dukascopy doğrudan HTTP (`BID_candles_min_1.bi5`, LZMA, kayıt sırası zaman-open-close-low-high-hacim, ay 0 tabanlı), stdlib ile; paket kurulumu yok
- kaynaklar:: [[04_Gelisme_ve_Hafiza/Kaynak_Dogrulama_SMC_2026-11-26]]

## İlke
Araç "kanıtlanmış stratejiyi uygulayan bot" değil, **kanonik tanımları birebir uygulayıp kanıt üreten simülatör**dür. Canlı paper autopilot'a yalnızca kanıt kapısını geçen kurulum modeli bağlanır. Simülatör ve canlı screener aynı L1/L2 kodunu kullanır (parite).

## Katmanlar
- **L0 Veri:** Dukascopy M1 → Parquet/DuckDB, New York 17:00 hizalı yeniden örnekleme (DST dahil).
- **L1 Primitifler:** swing (iç/dış), BOS/CHoCH, likidite (EQH/EQL, PDH/PDL, Asya), sweep, displacement, FVG (CE/IFVG/BPR, durum), OB (eXpeed ve ICT/LuxAlgo varyantları, MT, breaker, durum), dealing range/PD/OTE, seanslar. Her nesnede `confirmed_idx`; önek testiyle lookahead yasak.
- **L2 Modeller:** M-OB1, M-FVG1, M-A+, M-SWC (süpürme-devam), M-FADE (CHoCH+FVG ters) + tabanlar (rastgele yön, eşlenik kontrol seviyesi, trend-only). Filtreler: HTF bias, PD, killzone, haber, rejim.
- **L3 Yürütme:** LTF yol, SL-önce, trade-through limit dolumu, gap dolumu, spread/kayma/komisyon/swap, bölge hafızası, TTL, zaman stopu.
- **L4 Risk:** yüzde risk lotu (yalnızca simülasyonun $ eğrisi için; canlıda backlog), günlük limit; `calculate_trade_metrics` çarpanları değişmez. Korelasyon/USD maruziyet kalkanı kullanıcı kararıyla kapsam dışı.
- **L5 Değerlendirme:** R metrikleri, bootstrap GA, walk-forward, dokunulmamış holdout, Benjamini–Hochberg, Deflated Sharpe, MFE/MAE.
- **L6 Ürün:** `POST /api/v1/lab/runs`, `GET /api/v1/lab/runs/{id}`, UI "Simülasyon" sekmesi (grafik üstünde bölgeler, işlem tekrar oynatma).
- **L7 Kanıt kapısı:** OOS + holdout beklenti > 0 (GA alt sınırı > 0, maliyet sonrası), tabanları BH-p < 0,05 ile geçmek, ≥ 200 OOS işlem, WFE 0,5–1,5.

## İlgili
- [[02_Cekirdek_Moduller/SMC_Algoritmik_Motor]]
- [[04_Gelisme_ve_Hafiza/Tam_Sistem_Analizi_ve_Puanlama_2026-11-26]]
