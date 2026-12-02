---
title: Backtest koşusu SMC2_1Y/B
created: 2026-11-29
type: backtest
tags: [backtest, rapor]
---

# Backtest koşusu SMC2_1Y/B

- kosu_id:: 24
- donem:: 2025-08-01 → 2026-08-01 · semboller: XAUUSD, EURUSD, GBPUSD, USDJPY, NAS100
- mod:: 5 dk karar sıklığı
- haber_filtresi:: yok (geçmiş takvim yok)

## Özet

| Ölçü | Net (maliyetli) | Brüt (mid) |
|---|---|---|
| İşlem | 102 | 102 |
| Kazanma oranı | %24.51 | %24.51 |
| Beklenti (R/işlem) | -0.286 [-0.537; -0.033] | -0.267 |
| Toplam R | -29.1 | -27.2 |
| Profit factor | 0.6297 | 0.6477 |
| En büyük düşüş (R) | 30.1176 | 28.2013 |
| PnL ($, sabit lot) | -8498.15 | — |

## Rastgele yön tabanı

Net (taban da aynı maliyeti öder): rastgele yön beklentisi -0.122R; fark -0.164R [-0.385; +0.058] (takvim günü bloklu bootstrap).
Brüt (maliyetsiz): fark -0.164R [-0.385; +0.058].

## Maliyet duyarlılığı (net beklenti, R)

×1.0: -0.286 · ×1.5: -0.295 · ×2.0: -0.304

## Sembol kırılımı (net)

| Sembol | n | Kazanma | Beklenti | Toplam R |
|---|---|---|---|---|
| EURUSD | 25 | %20.0 | -0.424 | -10.6 |
| GBPUSD | 19 | %31.58 | -0.080 | -1.5 |
| NAS100 | 22 | %31.82 | -0.063 | -1.4 |
| USDJPY | 17 | %11.76 | -0.663 | -11.3 |
| XAUUSD | 19 | %26.32 | -0.229 | -4.3 |

## Yıl kırılımı (net)

| Yıl | n | Beklenti | Toplam R |
|---|---|---|---|
| 2025 | 36 | -0.186 | -6.7 |
| 2026 | 66 | -0.340 | -22.4 |

## Engelleme nedenleri

CIRCUIT: 5 · HOLIDAY: 5 · ROLLOVER: 8 · ZONE_USED: 272

Simülatör kontrolü (aynı yön yeniden oynatma ile yön uyumu): 1.0
Döngü sayısı: 74540 · üretilen sinyal: 106
