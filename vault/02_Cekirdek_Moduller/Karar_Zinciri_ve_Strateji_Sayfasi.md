---
title: Karar Zinciri ve Strateji Sayfası
created: 2026-11-28
type: module
tags: [karar_zinciri, strateji, otopilot, invariant8, ui]
---

# Karar Zinciri ve Strateji Sayfası

- durum:: canli
- katman:: yurutme
- kaynak:: `src/execution/decision_chain.py`, `AutopilotEngine._run_cycle_impl`, `GET /api/v1/strategy/pipeline`, `ui/strategy.js`
- kural:: [[04_Gelisme_ve_Hafiza/Gelistirme_Kurallari_ve_Invariantlar]] (INVARIANT 8)
- plan:: `.hermes/plans/2026-11-28_224500-strateji-sayfasi-tek-karar-zinciri.md`

## Tek zincir
Otopilot, elle uygulama (`POST /signals/{id}/execute`) ve Backtest Lab aynı fonksiyonları kullanır:
- `entry_shield_block(symbol, now)` → CONFIG_INVALID · COOLDOWN · haber (NEWS_BLACKOUT / NEWS_FEED_STALE) · takvim (MARKET_CLOSED, HOLIDAY, ROLLOVER…)
- `risk_lock_block(symbol, open_symbols, open_count, locked, manual=False)` → AUTOPILOT_OFF · SYMBOL_OPEN · CIRCUIT · MAX_POSITIONS. Sıra sabittir.
  - Elle uygulamada `manual=True`: otopilot anahtarı aranmaz, diğer kilitler aynıdır.
  - ZONE_USED elle uygulamada da aranır (02.12): sinyal `zone_key` kolonunu taşır; `zone_used_by_key()` kontrol eder, işlem açılınca `_mark_zone_traded()` bölgeyi işaretler. Eski (`zone_key` NULL) sinyallerde kontrol atlanır.
- `open_paper_trade(...)` → tek emir noktası (lot `decision_chain.lot_size`).

Kaldırılanlar (28.11):
- `/backtest/run` + `src/execution/backtest_engine.py` (sentetik veri, ayrı karar)
- `/strategy/steps` (kurgusal 11 adım)
- `is_bot_paused` (ölü bayrak): `/control/pause` artık otopilotu kapatır.

## Adımlar ve kodlar (`decision_chain.STAGES`, `REASONS`)
| # | Adım | Eleme kodları |
|---|---|---|
| 1 | Piyasa verisi | NO_DATA |
| 2 | Kurulum puanı | Sweep çekirdeği: NO_DATA, NO_ZONE, WAIT_ZONE, R_BAND (`reason` başından). Legacy: NO_DIRECTION (< 60), LOW_SCORE (< 75) |
| 3 | Kalkanlar | CONFIG_INVALID, CIRCUIT_LOCKED, COOLDOWN, NEWS_*, takvim kodları, ZONE_USED, NO_LIVE_PRICE, FEED_STALE, FEED_DRIFT |
| 4 | Sinyal | — (sabit SL `fixed_sl_distance`, TP 2R) |
| 5 | Risk kilitleri | AUTOPILOT_OFF, SYMBOL_OPEN, CIRCUIT, MAX_POSITIONS |
| 6 | Emir | OPENED |

- **Sabitler** (sayfa yalnızca bunları gösterir): `MIN_SIGNAL_SCORE=75`, `MAX_OPEN_POSITIONS=5`, `TP_R_MULTIPLE=2.0`, `screener_engine.SCORE_WEIGHTS`, `DIRECTION_MIN_SCORE=60`.
- **Kalkanlardan önce puan:** puanı/yönü yetmeyen adayın izi kalkan yerine kendi nedenini taşır. Davranış aynıdır, çünkü bu aday zaten işlem açamaz.

## İz ve huni
- `run_cycle` sonucu `trace: [{symbol, bar_time, score, setup, stage, code, reasons, detail?}]` taşır ve karar günlüğüne (`data/journal/*.jsonl.gz`) kendiliğinden yazılır. `blocked` listesi eskisiyle birebir aynı kalır.
- `PipelineStats`:
  - Aday = sembol × H1 mumu; mum başına ulaşılan en ileri adım tutulur.
  - Gün sınırı devre kesiciyle aynı (`day_boundary`, canlıda TSİ).
  - Servis yeniden başlarsa ilk `/strategy/pipeline` çağrısı bugünün günlüğünü okuyup bellekle birleştirir.
- `/strategy/pipeline` alanları: `stages` (sade açıklama + koddan kural metni + ⚠ `STAGE_NOTES`), `params`, `symbols`, `funnel`, `recent` (son 20 sinyal + işlem sonucu, `signal_uid` ile), `changes`, `autopilot_enabled`.

- **Sayfa**
Strateji sekmesi (adı yalnızca "Strateji") iki alt sekmeye ayrılır (`#strategy-subtabs`):
1. **`Özet`** (`#strat-subtab-summary`, varsayılan): Zincir şeması (6 kutu, haber kaynağı rozeti), "Şu an semboller nerede?", Günlük huni, Son kararlar, Değişiklik günlüğü ve "Ayarlara git →" bağlantısı (`#strat-settings-link`). Zincirin sıcak ayar akordiyonları 07.12'den beri **Ayarlar › Strateji** sayfasında (`#settings-page-strategy`, `ui/settings/strategy_settings.js`; aynı ID'ler + Haber Kalkanı + salt okunur aktif çekirdek kartı); kokpit mum sayısı Ayarlar › Sistem'de. Bkz. [[04_Gelisme_ve_Hafiza/Ayarlar_Strateji_Sayfasi_ve_Uzman_Oturumlari_2026-12-07]].
2. **`Grafik`** (`#strat-subtab-guide`, `ui/strategy_guide.js`): Canlı `GET /api/v1/strategy/pipeline` (`params.sweep_params`, `params.sweep_weights`, `params.shields`, `params.watchlist`) üzerinden beslenen `Alış (BULL)` / `Satış (BEAR)` etkileşimli `Sweep + CHoCH` SVG kurulum grafiği, `85/100` puan çubuğu, gösterge & risk değerleri, işlem kesen kalkanlar ve 5 adımlı emir açılış akışı.

Kokpitteki "Karar Zinciri" kartı zincirin seçili semboldeki son kararını gösterir. Eski `x/12 Skor` ve "CatBoost Onaylı" kaldırıldı. HMM rejimi yalnızca bilgi olarak duruyor ("karara katılmaz").

## Değişiklik günlüğü süreci
Zinciri değiştiren her iş `src/execution/strategy_changelog.json` dosyasının en üstüne bir kayıt ekler: `date, kind (kural|zincir|sayfa|deney), title, what, why, evidence`. `test_changelog_valid_and_sorted` bu dosyayı korur.

## Bilinçli davranış değişiklikleri (28.11)
- **Sinyal–işlem bağı:** `record_signal` aynı ACTIVE sinyali döndürdüğünde işlem artık o sinyalin `signal_uid`'ine bağlanır.
- **5 pozisyon sınırı:** aynı döngüde açılanlar da sayılır. Lab'daki `test_max_open_counts_like_live` testi güncellendi; katalogdaki E16 adayı artık gereksiz.

## Bilinen eksikler (sayfada ⚠, SMC v2 ile kapanacak)
- OB zorunlu değil. 27.11'de ≥75 adayların %29'unda OB teması vardı.
- FVG yalnızca "var mı" diye bakılıyor; fiyatın FVG içinde olması aranmıyor.
- Yön SMA50'den geliyor, yapıdan (BOS/CHoCH) değil.
- SL sabit pip; giriş bölgeye temasla değil, anlık fiyattan.

## Faz 0 güncellemeleri (30.11)
- `OHLCVBar.is_open` ve `fetch_biquote_bars(..., closed_only=False)`: oluşan vs kapanmış mum ayrımı eklendi.
- `CircuitBreakerConfig.include_open_stop_risk`: açık pozisyon SL riskini günlük devre kesici hesabına ekler (canlıda aktif); UI/API merge korumalı.
- `/api/v1/knowledge`: eski CatBoost/kısmi-BE anlatımı kaldırılıp tek karar zinciri + TP1 tam kapanışa hizalandı.
- Canlı durum: otopilot duraklatıldı (`autopilot_enabled=false`), `block_weekly_open=true`, canlı tarama aktif. Deney kolları izole `exp/permanent-edge` dalında ölçüldü ([[04_Gelisme_ve_Hafiza/Kalici_Cozum_Ablasyon_ve_Sweep_CHoCH_2026-11-30]]).

## Sweep+CHoCH puanlaması ve denetim düzeltmeleri (02.12)
Puan = `score_breakdown` toplamı (`screener_engine.SWEEP_WEIGHTS = {sweep_choch: 40, confirm: 20, r_band: 25}`):

| `sweep_reversal.evaluate` kodu | Kırılım | Puan | İz kodu |
|---|---|---|---|
| NO_DATA (< 40 kapanmış mum) | 0+0+0 | 0 | NO_DATA |
| NO_ZONE (Sweep+CHoCH+FVG yok) | 0+0+0 | 0 | NO_ZONE |
| WAIT_ZONE (kurulum var, CHoCH eski / FVG bekleniyor) | 40+0+0 | 40 | WAIT_ZONE |
| R_BAND (onaylı, stop 1–4,5 ATR dışında) | 40+20+0 | 60 | R_BAND |
| Hazır | 40+20+25 | 85 | (kalkanlara geçer) |

- Giriş kararı değişmedi: `qualifies()` yalnız 85'te doğru.
- Zincir ayarı (`chain_experiment_config`) okunamazsa `exp_cfg_error` dolar ve `entry_shield_block` → `CONFIG_INVALID` (otopilot + elle uygulama); tarama ve SL/TP sürer, ayar kaydedilince kilit kalkar. Boş KV hâlâ `legacy` (Backtest Lab BASE).
- Karar günlüğü her kayda `state.exp_cfg` yazar; V5 (`journal_check.check_file(path, exp_cfg=None)`) sweep adaylarını o ayarla ve adayın `price` (REST) fiyatıyla yeniden puanlar; eski günlüklerde `bt_journal_check.py` canlı KV'yi kullanır, ayarsız sweep adayı `skipped_no_cfg`.
- Strateji sayfası: sweep çekirdeğinde kurulum adımı açıklaması `SWEEP_SETUP_PLAIN`; sinyal ömrü sembol bazlı (`chain_params.signal_ttl_by_symbol`).
- Bkz. [[04_Gelisme_ve_Hafiza/Karar_Zinciri_Puanlama_Denetimi_2026-12-02]].
