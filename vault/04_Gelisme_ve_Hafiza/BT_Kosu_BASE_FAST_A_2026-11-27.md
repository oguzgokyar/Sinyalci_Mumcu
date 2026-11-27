---
title: Backtest koşusu BASE_FAST/A
created: 2026-11-27
type: backtest
tags: [backtest, rapor]
---

# Backtest koşusu BASE_FAST/A

- kosu_id:: 3
- donem:: 2023-01-01 → 2026-08-01 · semboller: XAUUSD, EURUSD, GBPUSD, USDJPY, NAS100
- mod:: hızlı (H1 kapanışı)
- haber_filtresi:: yok (geçmiş takvim yok)

## Özet

| Ölçü | Net (maliyetli) | Brüt (mid) |
|---|---|---|
| İşlem | 6350 | 6350 |
| Kazanma oranı | %32.52 | %32.52 |
| Beklenti (R/işlem) | -0.072 [-0.110; -0.036] | -0.035 |
| Toplam R | -458.8 | -220.2 |
| Profit factor | 0.8983 | 0.9494 |
| En büyük düşüş (R) | 469.0526 | 231.2257 |
| PnL ($, sabit lot) | -56834.86 | — |

## Rastgele yön tabanı

Rastgele yön beklentisi +0.010R; fark -0.082R [-0.117; -0.050] (takvim günü bloklu bootstrap).

## Maliyet duyarlılığı (net beklenti, R)

×1.0: -0.072 · ×1.5: -0.091 · ×2.0: -0.110

## Sembol kırılımı (net)

| Sembol | n | Kazanma | Beklenti | Toplam R |
|---|---|---|---|---|
| EURUSD | 1044 | %33.52 | -0.021 | -22.1 |
| GBPUSD | 1266 | %31.83 | -0.085 | -107.2 |
| NAS100 | 1491 | %33.94 | -0.024 | -36.4 |
| USDJPY | 1041 | %31.7 | -0.069 | -71.9 |
| XAUUSD | 1508 | %31.56 | -0.147 | -221.2 |

## Yıl kırılımı (net)

| Yıl | n | Beklenti | Toplam R |
|---|---|---|---|
| 2023 | 1562 | -0.060 | -94.6 |
| 2024 | 1684 | -0.086 | -144.0 |
| 2025 | 2027 | -0.047 | -95.8 |
| 2026 | 1077 | -0.116 | -124.5 |

## Engelleme nedenleri

CIRCUIT: 115 · ZONE_USED: 8038

Simülatör kontrolü (aynı yön yeniden oynatma ile yön uyumu): 1.0
Döngü sayısı: 22188 · üretilen sinyal: 14410
