---
title: SMC / OB / FVG Kaynak Doğrulaması (26.11.2026)
created: 2026-11-26
type: research
tags: [kaynak, dogrulama, smc, orderblock, fvg, literatur]
---

# SMC / OB / FVG Kaynak Doğrulaması

- durum:: dogrulandi
- katman:: arastirma
- ilgili:: [[01_Mimari/SMC_Simulasyon_Mimarisi]], [[SMC_Uygunluk_Denetimi_OB_FVG_2026-11-25]], [[Arastirma_SLTP_ve_Strateji_Bosluklari_2026-11-25]]

## Ana sonuç
Bağımsız ve titiz testlerin hiçbiri OB/FVG/SMC'nin **öğretildiği haliyle** maliyetlerden sonra sağlam bir kenar ürettiğini göstermedi. "Piyasada geçerliliği kanıtlanmış" diyebileceğimiz şey kurallar değil, **tanımlar** (ICT, LuxAlgo, smc kütüphanesi) ve **test yöntemi**dir (rastgele taban, walk-forward, holdout, maliyet, çoklu test düzeltmesi).

## Önceki araştırma dosyalarındaki iddialar (`araştırma/Claude|Gemini`)
| İddia | Durum | Not |
|---|---|---|
| %58–68 kazanma, PF 1,9–2,4, aylık %6–12 (`STRATEJI_VE_SISTEM_MIMARISI.md`) | ❌ Kaynaksız | Bağımsız testlerin tümüyle çelişiyor; hedef olarak kullanılmamalı |
| CE/MT geri çekilme girişi beklentisi +0,11R | ❌ Kaynaksız | Bizim testte MT limit −0,24/−0,28R; eXpeed MT kuralını desteklemiyor |
| Taylor (2026) "OB/FVG trend rejimine bağlı" | ⚠️ Yanlış aktarım | Makale var (arXiv:2610.35887) ama AMD modelini test ediyor, OB/FVG'yi değil |
| MoAbdullahi "FVG tap-and-reject +0,07R" | ⚠️ Eksik | In-sample, n=29, anlamsız; OOS (2017–2022) **−0,498R** |
| Vossebuerger "108 konfigürasyonda pozitif yok" | ✅ | GitHub + SSRN 6410578/6700099 |
| JonusNattapong %85,4 kazanma | ⚠️ | Kendi yayımladığı model kartı, in-sample; kanıt değil |
| Agarwal (2023) PO3 21 yıl pozitif | ❌ | Yalnızca Scribd'de öğrenci projesi; doğrulanamadı |
| "Test (2024) %53,39 PF 1,26" | ❌ | Kaynak yok |
| Osler (2003, 2005), Brunnermeier & Pedersen (2005) | ✅ | Hakemli; stop kümelenmesi ve kaskadları destekliyor (likidite fikri), OB/FVG kurallarını değil |
| Önceki araştırma dosyalarında URL | ❌ | Dosyalarda doğrudan bağlantı yok; atıflar elle doğrulandı |

## Doğrulanmış ampirik kaynaklar
| Kaynak | Kapsam | Bulgu |
|---|---|---|
| eXpeed Research Lab, *ICT Order Blocks* — expeed.co.jp/ict-order-blocks-an-empirical-test/ | 5 sembol, M1 2012–2026, OOS 2012–2018 | OB tanımı önceden sabit. Ölçülebilir kısım "önceki yerel uçlarda küçük tepki"; renk, MT ve FVG şartı bir şey eklemiyor; MT ihlali kuralı tutmuyor |
| Vossebuerger, SSRN 6700099 + GitHub po3-ict-backtesting | 6 enstrüman, M30 2007–2025 | Sharpe −3,89…−0,35; sürtünmesiz +0,81 (EURUSD), perakende maliyetle sıfır |
| backtestingmax, *Order Block* | 10 piyasa × 3 TF, 2020–2025 | 30 testin 3'ü kârlı, hepsi H4; maliyet öncesi −0,002R, sonrası −0,125R |
| forextester, *264,541 FVG* | 5 enstrüman, 3 TF | FVG dolumu %81,9; eşlenik kontrol seviyesi %86,4; işlemler şans düzeyinde |
| nordman-algorithms, *38,114 FVG dönüşü* | ES/NQ/6E/6A | Rastgele seviyeden yalnızca 5–15 dk daha iyi, 1 saatte yok; maliyeti karşılamıyor; touch dolumu sonucu şişiriyor |
| harshatangirala/smc-ict-research | S&P 500 günlük 2010–2026, 44 LuxAlgo kavramı | 0/44 eşlenik rastgele girişi geçemedi |
| statoasis, *648 backtest* | SPY/QQQ/DIA/IWM günlük | Hiçbiri anlamlı değil; en iyisi OB t=1,22 |
| kruegeralgorithms | 10 piyasa, M5/M15, 2015–2022 + holdout | Retest girişi anlık girişten iyi değil; en iyi varyant başarısız retestte ters işlem (t=2,02) |
| Mahadzva, SSRN 7430998 | G10 FX gün içi, walk-forward + holdout | Süpürmeler **devamı** öngörüyor (65/66); EURUSD H1 CHoCH+FVG **ters** işlem p=0,019, holdout PF 1,50 |
| Taylor, arXiv:2610.35887 | NQ 15m 2022–2026 | AMD sinyali trend rejimi dışında yön bilgisi taşımıyor (trendle uyumlu %62–71, ters %25–30) |
| MoAbdullahi/smc-backtest | 4 sembol M5 2022–2026 + OOS | IS: OB +0,113R (n=15), FVG +0,07R; OOS çöktü |

## Tanım referansları (simülatörde kanonik)
- **LuxAlgo SMC** (TradingView açık kaynak): iç/dış yapı, OB, EQH/EQL, FVG otomatik eşik, Premium/Discount.
- **joshyattridge/smart-money-concepts** (MIT): FVG, swing, BOS/CHoCH, OB, likidite. Uyarı: swing tespiti `shift(-n)` ile gelecek mumlara bakıyor; doğrudan kullanılırsa lookahead olur.
- **eXpeed OB tanımı**: önceden sabitlenmiş, karşılaştırılabilir referans (ters renk, 12 mum uç, kapanışla doğrulama, uzak kenar sonraki mumun süpürmesini kapsar, gap dolumu açılıştan).
- **ICT (Huddleston)**: birincil kaynak yazılı spesifikasyon değil (video); tanımlar LuxAlgo/eXpeed üzerinden sabitlenir.

## Mimariye etkisi
Bkz. [[01_Mimari/SMC_Simulasyon_Mimarisi]]: kanonik tanımlar + rastgele taban + kanıt kapısı. Test edilecek hipotezler: H4 OB, trend uyumu, süpürme-devam, CHoCH+FVG fade.
