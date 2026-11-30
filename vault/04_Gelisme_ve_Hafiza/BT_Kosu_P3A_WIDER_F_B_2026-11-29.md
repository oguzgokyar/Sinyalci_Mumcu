---
title: Backtest koşusu P3A_WIDER_F/B
created: 2026-11-29
type: backtest
tags: [backtest, rapor]
---

# Backtest koşusu P3A_WIDER_F/B

- kosu_id:: 32
- donem:: 2023-01-01 → 2026-08-01 · semboller: XAUUSD, EURUSD, GBPUSD, USDJPY, NAS100
- mod:: hızlı (H1 kapanışı) · yalnızca kapanmış mum
- haber_filtresi:: yok (geçmiş takvim yok)

## Özet

| Ölçü | Net (maliyetli) | Brüt (mid) |
|---|---|---|
| İşlem | 402 | 402 |
| Kazanma oranı | %36.32 | %36.32 |
| Beklenti (R/işlem) | +0.070 [-0.066; +0.213] | +0.085 |
| Toplam R | +28.2 | +34.2 |
| Profit factor | 1.1078 | 1.1326 |
| En büyük düşüş (R) | 17.8683 | 17.2197 |
| PnL ($, sabit lot) | 17393.03 | — |

## Rastgele yön tabanı

Net (taban da aynı maliyeti öder): rastgele yön beklentisi -0.000R; fark +0.070R [-0.049; +0.194] (takvim günü bloklu bootstrap).
Brüt (maliyetsiz): fark +0.070R [-0.049; +0.194].

## Maliyet duyarlılığı (net beklenti, R)

×1.0: +0.070 · ×1.5: +0.063 · ×2.0: +0.055

## Sembol kırılımı (net)

| Sembol | n | Kazanma | Beklenti | Toplam R |
|---|---|---|---|---|
| EURUSD | 93 | %30.11 | -0.119 | -11.1 |
| GBPUSD | 90 | %38.89 | +0.150 | +13.5 |
| NAS100 | 65 | %36.92 | +0.094 | +6.1 |
| USDJPY | 68 | %33.82 | +0.007 | +0.5 |
| XAUUSD | 86 | %41.86 | +0.223 | +19.2 |

## Yıl kırılımı (net)

| Yıl | n | Beklenti | Toplam R |
|---|---|---|---|
| 2023 | 96 | +0.099 | +9.5 |
| 2024 | 127 | +0.022 | +2.9 |
| 2025 | 114 | +0.083 | +9.5 |
| 2026 | 65 | +0.098 | +6.3 |

## Engelleme nedenleri

HOLIDAY: 17 · MARKET_CLOSED: 9 · NO_LIVE_PRICE: 8 · ROLLOVER: 10 · ZONE_USED: 23

Simülatör kontrolü (aynı yön yeniden oynatma ile yön uyumu): 0.995
Döngü sayısı: 22188 · üretilen sinyal: 475
