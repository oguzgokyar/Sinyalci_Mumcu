---
title: SMC Yapısal Düzeltmeler (Paket A & Paket B) — 07.12.2026
created: 2026-12-07
type: fix
tags: [smc, sweep_reversal, structure_engine, fvg_engine, lookahead, e20]
---

# SMC Yapısal Düzeltmeler (Paket A & Paket B)

- durum:: uygulandi_test_yesili_bekliyor_deploy
- katman:: smc_cekirdek
- kapsam:: `src/smc/sweep_reversal.py`, `src/smc/sweep_anatomy.py`, `src/smc/structure_engine.py`, `src/smc/fvg_engine.py`, `src/ingestion/live_feed.py`, `src/execution/strategy_changelog.json`
- ilgili:: [[02_Cekirdek_Moduller/SMC_Algoritmik_Motor]], [[04_Gelisme_ve_Hafiza/SMC_Uygunluk_Denetimi_OB_FVG_2026-11-25]], [[04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu]]

## 1. Paket A — Canlı Karar Motoru (`sweep_reversal.py` & `sweep_anatomy.py`)
`#41` (5 sembol) ve `#46` (`XAUUSD`) denetimleri sonrası tespit edilen 3 yapısal hesaplama hatası giderildi:
1. **`choch_ref` kırılmamış olmalı (`_is_swing_broken_before`):** Sweep öncesinde gövde kapanışıyla zaten kırılmış eski bir swing artık tekrar CHoCH referansı olarak seçilmez.
2. **`choch_ref` süpürme sonrası pivot olmalı (`swp.sw_idx < s.idx < swp.idx`):** Süpürülen dip/tepeden daha eski bir karşı swing CHoCH hedefi alınmaz.
3. **Bacak FVG alt sınırı (`lo_i = max(2, start_idx + 2)`):** FVG üçlüsünün başlangıcı (`k - 2`) sweep mumundan önceye taşamaz.

### Lab Ölçümü (E20 / Run #47, `2023-01 → 2026-08`, 5 dk kadans, holdout kilitli)
- **5 Sembol (`#35/#41` → `#47`):** `424 → 344` işlem, `E[R]`: `+0.0610R → +0.0672R` (`Δ = +0.0062R`, GA `[-0.075; +0.084]`), `Max DD`: **`19.98R → 16.33R`**, `vs_random`: `+0.0634R → +0.0838R`, WF `4/8 (%50)` → K8 **`belirsiz`**.
- **Pariteler:** `XAUUSD` (`89→73`, `+0.181R → +0.282R`, `+16.09R → +20.59R`, DD `9.44→8.39R`), `GBPUSD` (`93→76`, `+0.081R → +0.169R`, `+7.54R → +12.85R`, DD `9.38→6.26R`), `NAS100` (`68→58`, `+0.206R → +0.209R`, DD `8.17→7.15R`), `USDJPY` (`73→52`, `+0.020R → -0.027R`, DD `12.37→9.27R`), `EURUSD` (`101→85`, `-0.131R → -0.248R`).
- **Not:** Hafta sonu FVG/CHoCH yasağı, kurulum-zamanı tatil/Pazar açılışı filtreleri ve erken `+1R` başabaş (`BE`) / kısmi TP varyantları ayrıca ölçülmüş, 5 sembol genelinde beklentiyi düşürdükleri (`+0.077R → +0.011R/+0.052R`) için kapsam dışında bırakılmıştır.

## 2. Paket B — Kokpit POI/FVG Görünümü (`structure_engine.py`, `fvg_engine.py`, `live_feed.py`)
- **`live_feed.update_all_timeframes`:** `latest_fvgs`, `latest_swings`, `latest_obs` ve `H4` yapı hesabında oluşan (`is_open=True`) mumlar dışlandı.
- **`detect_structure_and_obs(..., window=1)`:**
  - Swingler `i > s.index + window` olmadan (onay mumu kapanmadan) aktifleşmez (lookahead=0, önek-eşdeğer).
  - `is_swept` yalnızca fitil süpürmelerinde (`h > sh.price and c <= sh.price` / `l < sl.price and c >= sl.price`) işaretlenir; gövde kapanışlı kırılımda işaretlenmez.
  - Başlangıç trendi sabit `BULLISH` değil `None`; ilk kırılım yönü ne olursa olsun `BOS` olarak başlar.
  - OB mum seçiminde kırılım yönünün tersi renkli mum tercih edilir (yoksa uç değer), aynı `(direction, ob_idx)` yinelenmez ve `MT (%50)` mitigasyonu (`ob.mitigated = True`) izlenir.
- **`detect_fvgs`:** Kronolojik sırasız veri gelirse `timestamp` sıralaması normalize edilir.
