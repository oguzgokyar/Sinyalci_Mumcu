---
title: Backtest koşusu E02_CLEAN_F/B
created: 2026-11-29
type: backtest
tags: [backtest, rapor]
---

# Backtest koşusu E02_CLEAN_F/B

- kosu_id:: 29
- donem:: 2023-01-01 → 2026-08-01 · semboller: XAUUSD, EURUSD, GBPUSD, USDJPY, NAS100
- mod:: hızlı (H1 kapanışı) · yalnızca kapanmış mum
- haber_filtresi:: yok (geçmiş takvim yok)

## Özet

| Ölçü | Net (maliyetli) | Brüt (mid) |
|---|---|---|
| İşlem | 1169 | 1169 |
| Kazanma oranı | %31.74 | %31.74 |
| Beklenti (R/işlem) | -0.103 [-0.186; -0.018] | -0.061 |
| Toplam R | -120.3 | -71.3 |
| Profit factor | 0.858 | 0.9123 |
| En büyük düşüş (R) | 132.121 | 95.5805 |
| PnL ($, sabit lot) | -10964.42 | — |

## Rastgele yön tabanı

Net (taban da aynı maliyeti öder): rastgele yön beklentisi -0.086R; fark -0.017R [-0.087; +0.054] (takvim günü bloklu bootstrap).
Brüt (maliyetsiz): fark -0.017R [-0.087; +0.054].

## Maliyet duyarlılığı (net beklenti, R)

×1.0: -0.103 · ×1.5: -0.124 · ×2.0: -0.145

## Sembol kırılımı (net)

| Sembol | n | Kazanma | Beklenti | Toplam R |
|---|---|---|---|---|
| EURUSD | 184 | %36.96 | +0.078 | +14.3 |
| GBPUSD | 178 | %32.58 | -0.072 | -12.8 |
| NAS100 | 322 | %28.88 | -0.171 | -54.9 |
| USDJPY | 197 | %34.01 | +0.003 | +0.5 |
| XAUUSD | 288 | %29.51 | -0.234 | -67.5 |

## Yıl kırılımı (net)

| Yıl | n | Beklenti | Toplam R |
|---|---|---|---|
| 2023 | 368 | +0.012 | +4.5 |
| 2024 | 321 | -0.159 | -50.9 |
| 2025 | 320 | -0.165 | -52.8 |
| 2026 | 160 | -0.132 | -21.1 |

## Engelleme nedenleri

HOLIDAY: 435 · MARKET_CLOSED: 209 · NO_LIVE_PRICE: 34 · ROLLOVER: 213 · ZONE_USED: 6387

Simülatör kontrolü (aynı yön yeniden oynatma ile yön uyumu): 1.0
Döngü sayısı: 22188 · üretilen sinyal: 1351
