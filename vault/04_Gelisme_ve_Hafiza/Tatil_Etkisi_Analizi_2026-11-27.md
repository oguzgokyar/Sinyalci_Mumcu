---
title: Tatil Etkisi Analizi
created: 2026-11-27
type: analiz
tags: [tatil, risk, backtest, haber]
durum:: canlıda aktif (27.11, kullanıcı kararı, risk tercihi); E14 örneklem içi kabul, holdout belirsiz
katman:: karar-filtresi
---

# Tatil Etkisi Analizi (27.11.2026)

## Soru
Sistem tatil günlerinde işlem açıyor mu, açıyorsa sonucu ne?

## Kod gerçeği
- Canlı motorda tatil kuralı **yok**. Yeni işlemi yalnızca rollover penceresi (20:50–21:15 UTC), haber karartması, devre kesici, bayat veri ve bölge tekilliği durduruyor.
- Haber takvimi (ForexFactory) tatilleri `impact: "Holiday"` olarak veriyor (ör. `Bank Holiday · USD · 2026-11-26`). `NewsGuard.load_from_calendar_events` bilinmeyen etkiyi `LOW`'a çeviriyor (`src/ml/news_guard.py:67-73`), karartma da yalnızca `HIGH` için çalıştığından **tatil bilgisi sistemde var ama yok sayılıyor**.
- FF yalnızca içinde bulunulan haftayı verir. Backtest için geçmiş tatil kaynağı yok, bu yüzden kural tabanlı ve deterministik bir takvim gerekir (`holidays`/`exchange_calendars` paketleri kurulu değil).

## Canlı kanıt — 26.11.2026 ABD Şükran Günü
| # | Sembol | Giriş UTC | UTC günü kuralı | NY günü kuralı | Sonuç | PnL $ |
|---|---|---|---|---|---|---|
| 96 | USDJPY SELL | 26.11 00:00 | engel | — | SL | −220,00 |
| 97 | XAUUSD BUY | 26.11 02:21 | engel | — | SL | −301,90 |
| 98 | NAS100 BUY | 26.11 05:32 | engel | engel | SL | −50,73 |
| 99 | XAUUSD SELL | 26.11 06:16 | engel | engel | SL | −302,85 |
| 100 | EURUSD BUY | 26.11 07:45 | engel | engel | SL | −218,00 |
| 101 | GBPUSD BUY | 26.11 09:22 | engel | engel | SL | −202,00 |
| 102 | XAUUSD SELL | 26.11 10:18 | engel | engel | SL | −307,65 |
| 103 | NAS100 BUY | 26.11 12:41 | engel | engel | SL | −51,49 |
| 104 | XAUUSD BUY | 26.11 14:31 | engel | engel | SL | −339,35 |
| 105 | NAS100 BUY | 27.11 01:10 | — | engel | TP | +100,00 |
| 107 | XAUUSD BUY | 27.11 01:57 | — | engel | TP | +600,00 |

- 26.11'de (UTC günü) açılan 9 işlemin **9'u da SL**: −1.993,97 $. UTC günü kuralı bunların hepsini engellerdi.
- NY yerel günü kuralı #96/#97'yi kaçırır, 27.11 sabahının iki kazananını (#105, #107) da engeller: net −772,07 $.

## Backtest kanıtı — BASE_FAST (2023-01 → 2026-07, 6350 işlem, net R)
Tatil = sembolün ilgili para biriminin (USD için XAU/NAS dahil; GBP, EUR/TARGET2, JPY) tam tatili, UTC takvim günü.

| Grup | n | E[R] | %95 GA (gün bloklu) | Toplam R | Kazanma |
|---|---|---|---|---|---|
| Normal gün | 6053 | −0,068 | [−0,107; −0,031] | −411,1 | %33 |
| **Tam tatil** | **168** | **−0,429** | **[−0,646; −0,200]** | **−72,1** | **%21** |
| Erken kapanış (Kara Cuma, 24.12, 3.7) | 45 | +0,292 | [−0,234; +0,937] | +13,1 | %44 |
| Yıl sonu penceresi (24.12–02.01) | 84 | +0,134 | [−0,186; +0,459] | +11,3 | %39 |

- Tatil GA'sının üst sınırı (−0,200), normal günün alt sınırının (−0,107) altında: fark anlamlı. İşlemlerin %2,6'sı toplam zararın %16'sını üretiyor.
- Beş sembolün beşinde de tatil beklentisi normal günden kötü (−0,29 … −0,60R).
- En kötüler: MLK (n=30, −0,54), Şükran (−0,74), Başkanlar (−0,70), Anma Günü (−0,40), İngiltere/Japonya tatilleri. Juneteenth (+0,23) ve 4 Temmuz (−0,05) istisna.
- Erken kapanış ve yıl sonu penceresi **pozitif ama belirsiz**; bunları engellemek için kanıt yok.
- Tatil ertesi gün: n=177, −0,091 (normal ile aynı).

## Sınırlar
- Kategoriler önceden konmuş bir hipotezden (tatilde düşük likidite) geliyor, ama kesin tanımlar bu analizde seçildi. Karar ön kayıtlı A/B (E14) ve kilitli dönemle verilecek.
- Ölçüm hızlı modda yapıldı; 5 dk kadanslı BASE ile tekrarlanacak.
- Backtestteki "kapalı piyasada son fiyattan giriş" kusuru (75 işlem, bir kısmı Kutsal Cuma gibi kapalı günler) önce düzeltilmeli.
- Japonya takvimi bu prototipte çekirdek günlerle sınırlı (ekinokslar, Pazartesi'ye kayan tatiller yok).

Plan: `.hermes/plans/2026-11-27_200000-tatil-kalkani.md` (rev2) · Prototip: `/opt/data/cache/scratch/holiday_analysis.py`, `notrade_analysis.py`

## Diğer "işlem açılmamalı" adayları (rev2 taraması, tatil günleri hariç, BH %10)
| Pencere | n | E[R] | p | Karar |
|---|---|---|---|---|
| Haftalık açılış (Paz 17–19 NY) | 48 | −0,445 | 0,073 | zayıf kanıt, bayrak (E14d) |
| EUR/GBP/NAS gece 19–24 NY | 639 | −0,140 | 0,16 | yok (E09 seans adayı) |
| Cuma ≥15:00 NY | 65 | +0,003 | 0,78 | yok |
| Rollover ±30 dk / sonrası | 78 / 135 | −0,03 / −0,12 | 0,85 / 0,65 | yok |
| CME arası ±1 saat (XAU/NAS) | 107 | −0,033 | 0,85 | yok |
| Londra fix ±15 dk | 219 | −0,011 | 0,59 | yok |
| Ay sonu ≥15:00 LDN | 106 | +0,225 | 0,03 (pozitif) | yok |

**Yapısal hatalar (istatistik gerektirmez):**
1. Rollover yasağı yaz saatini bilmiyor: sabit 20:50–21:15 UTC; kışın gerçek rollover 21:50–22:15 UTC'de. 73 işlem gerçek rollover içinde açılmış. Kural `ROLLOVER` 16:50–17:15 NY ile düzeltildi (E18).
2. Kapalı seansta eski fiyattan giriş. Canlıda bayat WS tick'inden sonra REST'teki son fiyata düşülüyor; backtestte de son kapanış kullanılıyordu (6350 işlemin 75'i). Seans takvimiyle `MARKET_CLOSED` (E17) eklendi; backtestte ayrıca P0 düzeltmesi var (5 dk'dan eski fiyat = fiyat yok).

Uygulama: [[02_Cekirdek_Moduller/Risk_ve_Yurutme_Motoru]] §6.

## A/B sonuçları (27.11, hızlı mod, 2023-01 → 2026-07, holdout kapalı)
| Deney | Kural (B kolu) | İşlem A → B | Δ E[R] [%95 GA] | En büyük düşüş A → B | WF Δ>0 | Karar (önceden kayıtlı K8) |
|---|---|---|---|---|---|---|
| [[04_Gelisme_ve_Hafiza/BT_E14_2026-11-27\|E14]] | tam tatil | 6327 → 6171 | +0,009 [+0,001; +0,018] | 464 → 398R | %50 | **kabul** (risk kuralı) |
| [[04_Gelisme_ve_Hafiza/BT_E17_2026-11-27\|E17]] | kapalı seans | 6322 → 6310 | +0,001 [−0,003; +0,005] | 464 → 457R | %75 | belirsiz |
| [[04_Gelisme_ve_Hafiza/BT_E18_2026-11-27\|E18]] | NY saatli rollover | 6331 → 6357 | −0,003 [−0,010; +0,005] | 460 → 477R | %25 | belirsiz |

Yorum:
- E14 tatil işlemlerini (156 adet) çıkarıyor, beklentiyi bozmuyor ve en büyük düşüşü ~%14 azaltıyor. Sıradaki adım: holdout'ta (2026-08 → 11) bir kez doğrulama.
- E17 backtestte neredeyse etkisiz, çünkü P0 düzeltmesi kapalı piyasa girişlerini zaten engelliyor. Canlıdaki asıl risk (bayat WS → REST son fiyatı) backtestte simüle edilmiyor; kural bir doğruluk düzeltmesi olarak nötr ve güvenli.
- E18 kanıtla desteklenmiyor: eski UTC penceresi kışın normal saatleri (15:50–16:15 NY) engelliyordu, yeni pencere gerçek rollover'ı engelliyor; net etki hafif olumsuz. Backtest maliyet modelinin rollover spread sıçramasını ne kadar yakaladığı doğrulanmadı.
- **Holdout (kilitli dönem, 2026-08-01 → 11-27, bir kez açıldı, [[04_Gelisme_ve_Hafiza/BT_E14_Kilitli_2026-11-27|rapor]]):** Δ −0,007R [−0,034; +0,016], işlem 500 → 486, en büyük düşüş 111,0 → 113,1R → **belirsiz** (GA alt sınırı −0,03R toleransının hemen altında, düşüş iyileşmiyor). Kaldırılan 18 işlemin 10'u Labor Day (07.09), 4'ü Şükran (26.11, hepsi SL), 3'ü Japonya (21–22.09). Labor Day'de XAU/USDJPY kazandırdı. Örneklem küçük (83 gün, ~18 tatil işlemi). Veri eksiği: Kasım'da EURUSD tam, diğer 4 sembol yalnız 18–26.11. Holdout E14 için kullanıldı, yeniden açılamaz.
- Sonuç: tatil kalkanı 4 yılda düşüşü azaltıyor, ama kilitli dönemde doğrulanmadı. Canlıda açmak veriyle kanıtlanmış bir iyileştirme değil, risk tercihi olur.
- E17/E18 "correctness" türünde; `scripts/bt.py` bu türü performans kuralıyla değerlendiriyor (tasarım gereği).

## İlgili
[[01_Mimari/Backtest_Lab_Mimarisi]] · [[04_Gelisme_ve_Hafiza/BT_Kosu_BASE_FAST_A_2026-11-27]] · [[04_Gelisme_ve_Hafiza/Islem_Analizi_2026-11-27]] · [[02_Cekirdek_Moduller/Risk_ve_Yurutme_Motoru]]
