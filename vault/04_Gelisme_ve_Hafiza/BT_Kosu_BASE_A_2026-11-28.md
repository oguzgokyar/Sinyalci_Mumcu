---
title: Backtest koşusu BASE/A
created: 2026-11-28
type: backtest
tags: [backtest, rapor]
---

# Backtest koşusu BASE/A

- kosu_id:: 18
- donem:: 2023-01-01 → 2026-08-01 · semboller: XAUUSD, EURUSD, GBPUSD, USDJPY, NAS100
- mod:: 5 dk karar sıklığı
- haber_filtresi:: yok (geçmiş takvim yok)

## Özet

| Ölçü | Net (maliyetli) | Brüt (mid) |
|---|---|---|
| İşlem | 8346 | 8346 |
| Kazanma oranı | %32.88 | %32.88 |
| Beklenti (R/işlem) | -0.065 [-0.096; -0.034] | -0.023 |
| Toplam R | -543.9 | -191.8 |
| Profit factor | 0.9081 | 0.9662 |
| En büyük düşüş (R) | 555.5951 | 210.7431 |
| PnL ($, sabit lot) | -40125.82 | — |

## Rastgele yön tabanı

Rastgele yön beklentisi +0.009R; fark -0.074R [-0.102; -0.044] (takvim günü bloklu bootstrap).

## Maliyet duyarlılığı (net beklenti, R)

×1.0: -0.065 · ×1.5: -0.086 · ×2.0: -0.107

## Sembol kırılımı (net)

| Sembol | n | Kazanma | Beklenti | Toplam R |
|---|---|---|---|---|
| EURUSD | 1261 | %32.99 | -0.037 | -46.2 |
| GBPUSD | 1652 | %30.81 | -0.118 | -194.4 |
| NAS100 | 2135 | %33.63 | -0.028 | -60.6 |
| USDJPY | 1205 | %34.02 | +0.001 | +1.0 |
| XAUUSD | 2093 | %33.01 | -0.116 | -243.7 |

## Yıl kırılımı (net)

| Yıl | n | Beklenti | Toplam R |
|---|---|---|---|
| 2023 | 1990 | -0.058 | -115.1 |
| 2024 | 2185 | -0.093 | -202.2 |
| 2025 | 2690 | -0.036 | -97.1 |
| 2026 | 1481 | -0.087 | -129.4 |

## Engelleme nedenleri

CIRCUIT: 2381 · FEED_STALE: 282 · HOLIDAY: 11042 · MARKET_CLOSED: 5303 · NO_LIVE_PRICE: 4057 · ROLLOVER: 2765 · ZONE_USED: 108544

Simülatör kontrolü (aynı yön yeniden oynatma ile yön uyumu): 1.0
Döngü sayısı: 266144 · üretilen sinyal: 37742
