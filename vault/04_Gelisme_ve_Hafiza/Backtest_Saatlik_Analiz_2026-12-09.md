---
title: Backtest Lab — Saatlik Analiz ve E22 Saat Penceresi Deneyi
created: 2026-12-09
type: memory
tags: [backtest, lab, saatlik, e22, zarar-analizi]
---

# Backtest Lab — Saatlik Analiz ve E22 Saat Penceresi Deneyi

- durum:: kodda (commit edildi; canlı sunucu yeniden başlatması kullanıcı onayı bekliyor)
- katman:: backtest / ölçüm
- plan:: `.hermes/plans/2026-12-09_125602-backtest-saatlik-analiz.md`
- tetikleyen:: Koşu #53 zarar analizi (`araştırma/Hermes Araştırma/kosu53_zarar_analizi_2026-12-09/`)
- canli_etki:: yok (canlı KV, `sweep_reversal`, karar akışı değişmedi)

## Neden
Koşu #53'ün (E19/A = #52 E01/B, 206/206 aynı işlem) 119 kaybının analizinde iki yarıda da negatif kalan tek dilim **06–11 UTC giriş saati** çıktı (n=44, −0,276R; 2023/24/25 ayrı ayrı negatif). Lab bunu (1) gösteremiyordu: `by_hour_utc` hesaplanıyor ama UI'da yoktu, GA/iki yarı yoktu; (2) deneyemiyordu: katalogda bayraklı saat adayı yoktu ve kısmi `chain_experiment_config` JSON'u çekirdeği sessizce `legacy`'ye döndürüyordu.

## Ne eklendi
| Parça | Yer |
|---|---|
| Saat / seans / gün tabloları, zarar-saati blok taraması (144 hücre, BH) | `src/backtest/eval/hourly.py` |
| Salt okunur görünüm (result-view ile aynı parite seçimi, 16/300 sn önbellek) | `src/backtest/hourly_view.py` |
| `GET /api/v1/bt/runs/{id}/hourly`, `/experiments/{code}/hourly` (`symbol`, `tz=utc\|tsi`) | `src/api/bt_routes.py` |
| E22 katalog (`requires=block_hours_utc`), kısmi zincir ayarı birleştirme + A/B aynı canlı tabana sabitleme | `src/backtest/catalog.py`, `bt_routes._merge_chain_cfg` |
| `block_hours_utc` 0–23 doğrulama, sıralı/tekil | `src/common/settings_schema.py` |
| Saatlik kart (UTC/TSİ, A/B/Δ, n<10 soluk) + E22 saat seçici | `ui/bt_hourly.js`, `ui/bt.js`, `ui/index.html` (`#btlab-hourly`, `#btlab-hours-panel`) |
| CLI | `scripts/bt_hourly.py <run> [--symbols …] [--tz tsi]` |

## Doğrulama
- Koşu #53, XAU/GBP/NAS: 06–10 UTC saatleri n=44, E[R] −0,276 (zarar analiziyle birebir); toplam n=205 = result-view n.
- Blok taraması #53: 144 blok, 87'si ≥20 işlem, **BH sonrası anlamlı 0** → 06–11 bulgusu çoklu teste dayanmıyor; yalnız ön kayıtlı E22 hipotezi.
- Gerçek canlı KV ile `_merge_chain_cfg({"block_hours_utc":[10,6,7,8,9]})` → A/B yalnız `block_hours_utc` farklı, `strategy_core=sweep_reversal`, `r_max_atr=4.5` korunur.
- Testler: +13 `test_hourly.py`, +9 `test_bt_hourly_api.py`, +10 `test_bt_api.py` (E22/birleştirme), +2 `test_runner.py` (SESSION_HOUR, parite — motor zaten destekliyordu, ilk koşuda yeşil), +1 `test_ui_bt.py`, +1 `test_hourly_cli.py`, +1 Node sarmalayıcı (9 Node testi).
- Tam suite: **845 passed**, 2 failed — ikisi de başka oturumun commit'lenmemiş `tests/test_bt_deleted_links.py` dosyasında, bu işten önce de kırmızıydı.

## Dersler
- `chain_experiment_config` bir JSON dizgisidir; `kv.update` alan alan birleştirmez. Kısmi yama her zaman sunucuda canlı zincire birleştirilmeli, A kolu da aynı tabana yazılmalı (aksi halde A koşu anında canlıyı okur ve ön kayıtla koşu arasında taban kayabilir).
- Sonradan seçilen saat bloğu: ekranda "bakılan blok sayısı + BH" gösterilmeden saat bulgusu sunulmamalı.
- TSİ sabit +3'tür (Türkiye yaz saati yok); motor ve `block_hours_utc` UTC'dir.

## Sonraki adım (kullanıcı)
Backtest Lab → Yeni deney → **E22**, semboller XAU/GBP/NAS, 2023-01 → 2026-08, 5 dk, saatler 06–10 UTC işaretli → Ön kayıt + çalıştır. K8 kabul olsa bile canlı için kilitli dönem (bir kez, onaylı) gerekir.
