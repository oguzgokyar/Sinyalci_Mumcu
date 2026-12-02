---
title: Karar Zinciri & Puanlama Denetimi ve Düzeltmeleri
created: 2026-12-02
type: memory
tags: [karar_zinciri, puanlama, sweep-choch, v5, zone_used, tdd]
---

# Karar Zinciri & Puanlama Denetimi (02.12) ve Düzeltmeleri

- durum:: tamamlandi
- tarih:: 2026-12-02
- katman:: karar_zinciri + backtest_v5
- plan:: `.hermes/plans/2026-12-02_220909-karar-zinciri-puanlama-duzeltmeleri.md`
- testler:: `tests/test_chain_scoring_audit.py` (19), `tests/test_signal_api.py` (+3), `tests/backtest/test_journal_check.py` (+3) → 549 → 574 passed

## Denetimde doğrulanan (sorunsuz)
- 1–2 Aralık günlüğündeki 44.593 sweep adayı canlı ayarla `score_bars`'tan yeniden geçirildi: score/setup/SL/bölge alanlarında **0 fark** (deterministik, lookahead yok).
- Karar anında kullanılan 223 H1 mum son hâlleriyle birebir aynı (kapanmamış mumla karar yok).
- İşlem 116 (EURUSD): kasa 45.337 $ × %1 = 453 $ → 3,17 lot; SL 2,24 ATR, TP 2R doğru. Zarar 580 $ (1,28R): 13:59:27→13:59:45 arası 8,7 pip gerçek sıçrama, kod hatası değil.

## Bulgular → düzeltmeler
| # | Bulgu | Düzeltme | Commit |
|---|---|---|---|
| 1 | Puan ≠ kırılım toplamı (`NO_ZONE` 20≠0, `R_BAND` 40≠60), `screener_engine.py` | Puan = `SWEEP_WEIGHTS` kırılım toplamı: 0 / 0 / 40 / 60 / 85 | `808b623` |
| 2 | 75 altı her sweep adayı `NO_DIRECTION` ("puan 60'ın altında") | `base_code` sweep `reason` başındaki kodu kullanır (`NO_DATA/NO_ZONE/WAIT_ZONE/R_BAND`) | `bd9608f` |
| 4 | Elle uygulamada `ZONE_USED` yok | `signals.zone_key` kolonu; `zone_used_by_key()`; işlem açılınca `_mark_zone_traded()` | `6a75cd9` |
| 3 | V5 eski formülle puanlıyordu (430'da 427 sahte sapma) | Günlük `state.exp_cfg` taşır; `check_file(path, exp_cfg)` + adayın `price`'ı; script canlı KV'yi okur (salt okunur) | `c3d93a2` |
| 5 | Bozuk `chain_experiment_config` sessizce `legacy`'ye düşüyordu | `exp_cfg_error` → `CONFIG_INVALID` kalkanı (yeni işlem kilitli; tarama + SL/TP sürer); kaydedince kalkar | `9f3f44a` |
| 8 | Strateji sayfası kurulum açıklaması eski formül; sinyal ömrü sembol bazlı değil | `SWEEP_SETUP_PLAIN`, `_ttl_text` ("60 dk (NAS100 15 dk, USDJPY 90 dk, …)") | `6364682` |

Önce başka oturumun audit-log işi ayrı commit'lendi: `c6b22b6`.

## Kararlar
- D1: Puan = kırılım toplamı (gizli "veri" anahtarı eklenmedi).
- D2: Bozuk ayar → yeni işlem kilidi (koda gömülü canlı varsayılan yok).
- D3: Boş KV hâlâ `legacy` (Backtest Lab BASE koşuları buna dayanıyor).
- D4: Elle uygulamaya `_entry_gate` eklenmedi; sinyal yaşam döngüsü (TTL ≤ sonraki H1 kapanışı, kayma ≤ 0,25R, `reject`) aynı işi görüyor.

## Gerçek veri kanıtı (V5, 01.12 günlüğü, yeni kod)
`23308` aday yeniden puanlandı, `skipped_no_cfg 0`. Farkların **tamamı** yalnız `score` alanında ve yalnız bilinçli eşleme değişikliğinden: `20→0` × 21.566, `40→60` × 187. Başka alan farkı yok → giriş kararı değişmedi (`qualifies` yalnız 85'te).

## Dersler
- Puan alanı ile kırılımı ayrı formüllerle hesaplamak sessiz tutarsızlık üretir; puanı kırılımdan türet ve testle (`score == sum(breakdown)` her kod dalı için).
- Çekirdek değişince yeniden oynatma (V5) çekirdeğin ayarını da kayıtla taşımalı; aksi hâlde kontrol sürekli yanlış alarm verir ve güvenilmez olur.
- `try/except → varsayılan` deseni strateji ayarında tehlikeli: varsayılan başka bir stratejiyse, hatayı görünür kalkan koduna çevir.

## Sonraki fazlar (Lab ön kaydı gerekir)
Kademeli kurulum kalitesi puanı · CHoCH kapanışından geç giriş sınırı · açık pozisyon için haber koruması · `ml_prob = score/100` alanının kaldırılması.
