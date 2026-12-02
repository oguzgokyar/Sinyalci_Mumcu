---
title: Kalıcı Çözüm Faz 0 Korumaları ve 3,5 Yıllık Lab Ablasyon Sonuçları
created: 2026-11-30
type: research
tags: [backtest-lab, ablasyon, sweep-choch, atr-sl, risk-lot, faz-0]
---

# Kalıcı Çözüm Faz 0 Korumaları ve 3,5 Yıllık Lab Ablasyon Sonuçları

- durum:: deney_tamamlandi_kabul_kapisi_bekliyor
- tarih:: 2026-11-30
- canli_dal:: `master` (Faz 0 canlıda `:8000`: otopilot duraklatıldı, canlı tarama aktif, `block_weekly_open=true`, `include_open_stop_risk=true`, `OHLCVBar.is_open` + `closed_only`)
- deney_dali:: `exp/permanent-edge` (`/opt/data/Sinyalci_Mumcu_perm`, commit `78f0937`, `528_passed`)
- donem:: 2023-01-01 → 2026-08-01 (43 ay, 5 sembol; Holdout `2026-08 → 2026-11` KİLİTLİ ve açılmadı)

## 1. Faz 0 — Canlı Güvenlik ve Doğruluk (`master`)
1. `POST /api/v1/control/pause` + `block_weekly_open=true`: Otomatik zararlı emir açılışı durduruldu; canlı tarama her 18 sn + `scan-now` çalışmayı sürdürüyor.
2. `OHLCVBar.is_open` & `fetch_biquote_bars(..., closed_only=True)`: Oluşan (`isOpen=True`) ile kapanmış mum ayrımı eklendi (`4` test: `test_live_feed_closed.py`).
3. **E12 Açık SL Riski Devre Kesicisi (`include_open_stop_risk=True`):** Açık işlemlerin stop riskini `sum(min(floating, pnl_at_sl))` ile günlük limite katarak yüzen zararı çift saymadan kilitler; `PUT /operations/circuit-breaker` ve `ui/index.html` `saveCircuitConfig` merge korumalı (`2` test: `test_breaker_open_risk.py`). Canlıda `:8000`'de aktif edildi.
4. **`/api/v1/knowledge`:** Eski CatBoost/kısmi-BE anlatımı canlı tek karar zincirine (`TP1'de Tam Kapanış`, `INVARIANT 8`) hizalandı (`483 passed`).

## 2. Faz 1 & 2 — 3,5 Yıllık Lab Ablasyon Tablosu (Run 27–38 vs Run 18 `BASE`)
Referans `BASE` (Run 18, `cadence=5`): `n=8.346`, WR `%32,9`, Net **`−0,0652R`** (`−543,9R`, Max DD `555,6R`), `vs_random = −0,0316R`.

| Run | Kod | Kadans | İşlem | WR | Net E[R] | Toplam R | Max DD | Δ vs BASE18 (WF) | vs Rastgele | 2× Maliyet | Durum |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 27 | `E07_A15_F` (`1.5×ATR` + `%1` lot) | `0` | 4.729 | %33,8 | `−0,0238R` | `−112,7R` | `147,3R` | `+0,0413R [+0,0016;+0,0814]` (**%100**) | `−0,0034R` | `−0,0530R` | Risk kabul / Performans red (`G2`) |
| 28 | `E07_A20_F` (`2.0×ATR` + `%1` lot) | `0` | 3.571 | %33,3 | `−0,0295R` | `−105,2R` | `138,6R` | `+0,0357R [−0,013;+0,082]` (%75) | `−0,0117R` | `−0,0508R` | Risk kabul / Net negatif |
| 29 | `E02_CLEAN_F` *(eski+OB+yön+örtüşme)* | `0` | 1.169 | %31,7 | `−0,1029R` | `−120,3R` | `132,1R` | `−0,0378R` (%25) | `−0,0169R` | `−0,1449R` | Elendi |
| 30 | `P2_A20_F` *(Cuma/12–16UTC/≤2)* | `0` | 2.801 | %33,3 | `−0,0311R` | `−87,0R` | `110,6R` | `+0,0341R` (%62,5) | `−0,0238R` | `−0,0532R` | Elendi |
| 31 | `P3A_SWEEP_F` (`R≤3.0`) | `0` | 114 | %30,7 | `−0,0978R` | `−11,2R` | `25,9R` | `−0,0326R` (%37,5) | `+0,0052R` | `−0,1166R` | Elendi (aşırı dar R bandı) |
| **32** | **`P3A_WIDER_F` (`Sweep+CHoCH`, `R≤4.5`)** | **`0`** | **402** | **%36,3** | **`+0,0701R`** | **`+28,19R`** | **`17,9R`** | **`+0,1353R [−0,007;+0,271]` (%100)** | **`+0,0704R`** | **`+0,0552R`** | **4/4 yıl pozitif (`+$17.393`)** |
| 33 | `P3A_P2_F` (`R≤3.0` + zaman) | `0` | 80 | %35,0 | `+0,0321R` | `+2,57R` | `13,6R` | `+0,0973R` (%50) | `+0,0562R` | `+0,0142R` | Düşük `n` |
| 34 | `P3A_WIDER_P2_F` (`R≤4.5` + zaman) | `0` | 268 | %35,5 | `+0,0439R` | `+11,77R` | `14,5R` | `+0,1091R` (%100) | `+0,0176R` | `+0,0292R` | `P3A_WIDER` saf halden zayıf |
| **35** | **`P3A_WIDER_5M` (`Sweep+CHoCH`, `R≤4.5`)** | **`5`** | **424** | **%36,1** | **`+0,0610R`** | **`+25,85R`** | **`20,0R`** | **`+0,1261R [−0,012;+0,261]` (%100)** | **`+0,0634R`** | **`+0,0462R`** | **5m tek kârlı kol (`+$15.264`, `belirsiz`)** |
| 36 | `P3B_SWEEP_5M` *(FVG retest)* | `5` | 157 | %26,1 | `−0,2457R` | `−38,58R` | `48,5R` | `−0,1806R` (%25) | `−0,1724R` | `−0,2745R` | Elendi (adverse selection) |
| 37 | `E07_A15_5M` (`1.5×ATR` + `%1` lot) | `5` | 6.315 | %32,9 | `−0,0512R` | `−323,4R` | `349,8R` | `+0,0140R [−0,018;+0,046]` (%62,5) | `−0,0161R` | `−0,0802R` | Risk kabul / Net negatif |
| 38 | `E01_5M` (`include_forming=False` tek) | `5` | 6.162 | %32,9 | `−0,0632R` | `−389,4R` | `404,7R` | `+0,0020R` (%50) | `−0,0337R` | `−0,1047R` | `FEED_STALE: 97.306` tuzağı |

## 3. Ek OOS ve Teşhis Bulguları (`P4_META_ML`, TP, H4)
- **OB Bölge Kalkanı (`ZONE_USED`):** Run 35 (`P3A_WIDER_5M`)'te `4.301` kez ve Run 37 (`E07_A15_5M`)'de `86.212` kez tekrar girişi engelledi. Ancak `E02_CLEAN_F` (`−0,1029R`) eski skorlama yapısının temel kenarsızlığını tek başına çözmediğini doğruladı.
- **Kapanmış Mum Tuzağı (`E01_5M`):** `AutopilotEngine._entry_gate` içinde `bar_dt < hour_start` kontrolü nedeniyle `closed_only=True` (`stale_ref = hour_start - 1h`) olmadan `include_forming=False` tek başına saat içi `97.306` taramayı `FEED_STALE` olarak eler. `P3A_WIDER_5M` `closed_only=True` ile düzgün çalıştı (`FEED_STALE=160`).
- **TP Hassasiyeti (Run 35):** `TP=1.0R` (`+0,0277R`), `1.5R` (`+0,0202R`), `2.0R` (`+0,0640R`), `2.5R` (`+0,0718R`) — dördü de hem `2023–24` hem `2025–26.07` yarılarında pozitif.
- **`P4_META_ML` (`2023–24` eğitim + 72s purge → `2025–26.07` OOS):** `P3A_WIDER_5M` üzerinde `AUC = 0,467` (beklentiyi düşürdü); `E07_A15_5M` üzerinde `AUC = 0,514` (en iyi %30'luk dilim `+0,0118R`, 2× maliyette negatif). **Elendi.**
- **Sonuç Kapısı (`K8 + G2`):** `P3A_WIDER_5M` `BASE 18` karşısında `8/8 (%100)` walk-forward pencerede ve `2×` maliyette (`+0,0462R`) pozitif, iki yarıda da (`23–24: +0,018R`, `25–26: +0,122R`) rastgeleden üstün ve tek taraflı `p = 0,039`; ancak `n = 424` ile 2-taraflı %95 bootstrap alt sınırı `−0,012R` (`vs BASE`) ve `−0,055R` (`vs random`) olarak `0`'ı az kestiği için formal karar `belirsiz`. Holdout (`2026-08 → 2026-11`) ve `master` geçişi **kullanıcı onayı olmadan açılmadı**.
