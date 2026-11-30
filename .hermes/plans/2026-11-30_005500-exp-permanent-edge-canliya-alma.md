# Plan: `exp/permanent-edge` (`P3A_WIDER_5M`) Canlıya (`master`) Alma Planı

## Goal
Kilitli Holdout (`2026-08-01 → 2026-11-30`) testinde `+$2.966,23` (`+5,51R`, Max DD `8,08R`) ile `BASE`'e (`−$20.606,66`, `−130,65R`) açık fark atan `exp/permanent-edge` (`P3A_WIDER_5M`) strateji ve risk motorunu mevcut `master` UI/Kokpit geliştirmelerini bozmadan canlıya almak.

## Holdout Doğrulama Özeti (`2026-08-01 → 2026-11-30`)
- **Rapor:** `vault/04_Gelisme_ve_Hafiza/BT_P3A_WIDER_5M_Kilitli_2026-11-30.md` (`A=39`, `B=40`)
- **`BASE` (Run 39):** 760 işlem, WR `%29,47`, Net **`−130,65R`** (`−$20.606,66`), Max DD **`139,48R`** (4/4 ay zarar)
- **`P3A_WIDER_5M` (Run 40):** 42 işlem, WR `%38,10`, Net **`+5,51R`** (`+$2.966,23`), Max DD **`8,08R`** (3/4 ay kâr: `08: +$1.437`, `09: +$2.517`, `10: -$2.536`, `11: +$1.548`)
- **Fark (`Δ B−A`):** `+0,303R/işlem`, `2×` maliyette `+0,1196R`, walk-forward `%100` (`+0,303R`)
- **Dürüstlük Notu:** İşlem sayısı 4 ayda `n = 42` olduğu için %95 güven aralığı sıfırı keser (`[-0,128; +0,725R]`, `p = 0,081` → resmi karar `belirsiz`); ayrıca `vs_random = -0,0547R` (rastgele taban `+0,186R`). 47 aylık toplamda (3,5 yıl OOS + 4 ay Holdout) `+$18.230` (`+31,36R`, WR `%36,3`).

## Current Context / Assumptions
- `master` dalında yakın zamanda yapılan Kokpit UI (`ui/index.html`, `tests/test_ui_sidebar.py`) ve `ScreenerCandidate.score_breakdown` (`src/execution/screener_engine.py`) değişiklikleri bulunuyor (henüz commit edilmeyen son Kokpit düzeni dahil).
- `exp/permanent-edge` dalında (`42` dosya, `+2310 / -40` satır) `src/smc/sweep_reversal.py`, `src/execution/autopilot_engine.py`, `src/execution/decision_chain.py`, `src/execution/screener_engine.py`, `src/common/settings_schema.py`, `src/backtest/*` ve `+45` yeni birim/entegrasyon testi yer alıyor.
- `ui/index.html` dosyasına `exp/permanent-edge` içinde hiç dokunulmadığı için UI tarafında çakışma beklenmez; tek olası birleştirme noktası `src/execution/screener_engine.py` (`score_breakdown` + `sweep_reversal` yönlendirmesi) olacaktır.

## Decisions

| Karar | Seçenekler | Önerilen Varsayılan |
|---|---|---|
| Canlıya alma biçimi | (A) `exp/permanent-edge` dalını `master`'a birleştirip paper canlıda `chain_experiment_config` bayrağıyla etkinleştirmek ve 2 hafta izlemek<br>(B) Holdout `n=42` nedeniyle `master`'a almamak | **(A) Paper canlıda etkinleştirip 2 hafta izlemek**: `master` zaten kağıt (paper) işlem açıyor; eski `BASE` aynı 4 ayda `-$20.606` kaybettiğinden `P3A_WIDER_5M` ile paper izleme net olarak daha düşük risklidir (`Max DD 8R vs 139R`). |
| Canlı `chain_experiment_config` modu | (A) `strategy_core: "sweep_reversal"`, `entry_mode: "confirm"`, `sl_mode: "structural"`, `lot_mode: "risk_pct"`, `closed_only: true`, `r_min_atr: 1.0`, `r_max_atr: 4.5`<br>(B) Varsayılan (`legacy`) bırakmak | **(A) `P3A_WIDER_5M` ayarlarını `system_kv`'ye yazmak**: Bu sayede eski 4 açık canlıda hemen kapanır; tek karar zinciri korunur (INVARIANT 8). |
| `reentry_cooldown_min` | (A) `15.0` dk (Run 35 ile birebir)<br>(B) `1.0` dk | **(A) `15.0` dk**: Lab doğrulamasıyla birebir uyum (V4 mutabakat). |

## Step-by-Step Tasks

### Task 1: `master` çalışma ağacını temizle ve birleştir
1. `/opt/data/Sinyalci_Mumcu` içinde `master` üzerindeki mevcut UI/Kokpit değişikliklerini kendi commit'i olarak kaydet (yalnızca ilgili dosyalar):
   ```bash
   git add ui/index.html src/execution/screener_engine.py tests/test_ui_sidebar.py tests/core/test_score_bars.py vault/04_Gelisme_ve_Hafiza/Etkin_Pariteler_Kenar_Cubugu_ve_Kokpit_Grid_2026-11-27.md vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md .hermes/plans/2026-11-30_003000-kokpit-duzen-ve-karar-zinciri-karti.md
   git commit --author="oguzgokyar <oguz.gokyar@ogr.iu.edu.tr>" -m "feat(ui): cockpit right positions column and decision chain score card"
   ```
2. `exp/permanent-edge` dalını `master`'a birleştir (`git merge --no-ff exp/permanent-edge`):
   - `src/execution/screener_engine.py` çakışırsa hem `score_breakdown` alanını hem de `sweep_reversal` yönlendirmesini koruyarak çöz (`score_breakdown` alanının `Sweep+CHoCH` adaylarında da dolu veya `{}` olmasını sağla).

### Task 2: Tam test paketini doğrula
```bash
PYTHONPATH=. .venv/bin/pytest tests -q
```
**Beklenen çıktı:** Tüm testler yeşil (`530 passed`, 0 hata).

### Task 3: Canlı `system_kv` konfigürasyonunu uygula ve sunucuyu yeniden başlat
1. `chain_experiment_config` ve `reentry_cooldown_min` ayarlarını canlı `data/sinyalci.db` KV tablosuna (`system_kv`) yaz (veya ilgili API ile uygula):
   - `chain_experiment_config`: `{"strategy_core":"sweep_reversal","entry_mode":"confirm","sl_mode":"structural","lot_mode":"risk_pct","closed_only":true,"r_min_atr":1.0,"r_max_atr":4.5}`
   - `reentry_cooldown_min`: `15.0`
   - Mevcut güvenlik kalkanlarını koru (`block_weekly_open: true`, `include_open_stop_risk: true`).
2. `uvicorn` PID'ini yeniden başlat (`ps aux | grep [u]vicorn` → `kill <pid>`, `run_server.sh` ~3 sn'de ayağa kaldırır).
3. `curl -sf http://127.0.0.1:8000/api/v1/operations/summary` ve `curl -sf http://127.0.0.1:8000/api/v1/strategy/pipeline` ile canlı motorun hatasız çalıştığını doğrula.

### Task 4: Canlı doğrulama, V5 & Vault senkronizasyonu
1. `PYTHONPATH=. .venv/bin/python scripts/bt_journal_check.py --no-telegram` ile günlük tutarlılığı kontrol et (`0 mismatch`).
2. `vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md` (`toplam_test:: 530_passed`) ve `vault/00_Index.md` dosyalarını güncelle.

## Acceptance Criteria
1. `master` dalında tüm testler (`530+ passed`) yeşil geçer.
2. Canlı `:8000` `Sweep+CHoCH` (`r_min_atr=1.0`, `r_max_atr=4.5`), yapısal SL ve `%1` risk bazlı lot ile çalışır; Kokpit UI ve Karar Zinciri Kartı hatasız açılır.
3. İlk 2 hafta sonunda V4 (`scripts/bt_reconcile.py`) ile canlı↔Lab mutabakatı doğrulanır.

## Risks, Tradeoffs, and Open Questions
- **Düşük işlem sıklığı:** `P3A_WIDER_5M` 5 paritede ayda ortalama **10–11 işlem** açar (tek parite `XAUUSD` açıkken ayda ~2–3 işlem). İşlem sıklığı düşük olduğu için birkaç gün hiç sinyal gelmemesi normaldir.
- **Mevcut açık işlem:** Canlıda açık olan `XAUUSD BUY` pozisyonu yeni strateji aktif edildikten sonra da mevcut SL/TP seviyeleriyle 2 saniyelik yönetim döngüsünde normal şekilde kapanana kadar izlenir.
