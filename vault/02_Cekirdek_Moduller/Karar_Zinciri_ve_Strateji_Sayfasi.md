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
- `entry_shield_block(symbol, now)` → COOLDOWN · haber (NEWS_BLACKOUT / NEWS_FEED_STALE) · takvim (MARKET_CLOSED, HOLIDAY, ROLLOVER…)
- `risk_lock_block(symbol, open_symbols, open_count, locked, manual=False)` → AUTOPILOT_OFF · SYMBOL_OPEN · CIRCUIT · MAX_POSITIONS. Sıra sabittir.
  - Elle uygulamada `manual=True`: otopilot anahtarı aranmaz, diğer kilitler aynıdır.
  - ZONE_USED elle uygulamada aranmaz: sinyal bölge anahtarı saklamıyor ve sinyal zaten tek kullanımlık.
- `open_paper_trade(...)` → tek emir noktası (lot `decision_chain.lot_size`).

Kaldırılanlar (28.11):
- `/backtest/run` + `src/execution/backtest_engine.py` (sentetik veri, ayrı karar)
- `/strategy/steps` (kurgusal 11 adım)
- `is_bot_paused` (ölü bayrak): `/control/pause` artık otopilotu kapatır.

## Adımlar ve kodlar (`decision_chain.STAGES`, `REASONS`)
| # | Adım | Eleme kodları |
|---|---|---|
| 1 | Piyasa verisi | NO_DATA |
| 2 | Kurulum puanı | NO_DIRECTION (< 60), LOW_SCORE (< 75) |
| 3 | Kalkanlar | CIRCUIT_LOCKED, COOLDOWN, NEWS_*, takvim kodları, ZONE_USED, NO_LIVE_PRICE, FEED_STALE, FEED_DRIFT |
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

## Sayfa
Strateji sekmesi (adı yalnızca "Strateji") yukarıdan aşağı:
1. Zincir şeması (6 kutu, haber kaynağı rozeti)
2. "Şu an semboller nerede?"
3. Günlük huni
4. Son kararlar
5. Değişiklik günlüğü
6. Zincir ayarları: kasa/devre kesici, sinyal ömrü, pariteler, devre kesici, takvim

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
