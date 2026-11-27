---
title: İşlem Analizi — 26–27.11.2026 (2 gün, #96–#107)
created: 2026-11-27
type: memory
tags: [analiz, gunluk, sl_atr, skor, ob, devre_kesici, mimari]
---

# İşlem Analizi — 26–27.11.2026 (27.11 11:36 UTC itibarıyla)

- durum:: bulgular_dogrulandi_karar_bekliyor
- katman:: yurutme
- donem:: TSİ 26.11 (25.11 21:00 UTC) → 27.11 14:36 TSİ
- net:: 12 işlem; kapanan 11 (2 TP / 9 SL); realize −1.293,97 $ (≈ −5,1R, −0,46R/işlem); açık #106 +173 $
- kod_surumu:: a65840a (A1–A8), süreç 26.11 00:17 UTC'den beri; B fazı planı uygulanmadı
- ilgili:: [[Islem_Analizi_2026-11-26]], [[Acil_Duzeltmeler_2026-11-26]], [[Arastirma_SLTP_ve_Strateji_Bosluklari_2026-11-25]], [[SMC_Uygunluk_Denetimi_OB_FVG_2026-11-25]]

## İşlemler
| # | Sembol | Yön | TSİ | Skor | SL/ATR | Giriş–bölge (ATR) | SL konumu | Süre | Sonuç $ |
|---|---|---|---|---|---|---|---|---|---|
| 96 | USDJPY | SELL | 26.11 03:00 | 75 | 1,61 | içeride | arkasında | 34 s | −220,00 |
| 97 | XAUUSD | BUY | 26.11 05:21 | 75 | 0,17 | 0,17 | **önünde** | 2 dk | −301,90 |
| 98 | NAS100 | BUY | 26.11 08:32 | 75 | 0,20 | 0,02 | içinde | 13 dk | −50,73 |
| 99 | XAUUSD | SELL | 26.11 09:16 | 75 | 0,17 | 0,43 | **önünde** | 3 dk | −302,85 |
| 100 | EURUSD | BUY | 26.11 10:45 | 85 | 2,28 | 1,22 | içinde | 25,5 s | −218,00 |
| 101 | GBPUSD | BUY | 26.11 12:22 | 75 | 1,98 | 0,06 | arkasında | 15,5 s | −202,00 |
| 102 | XAUUSD | SELL | 26.11 13:18 | 75 | 0,21 | 0,23 | **önünde** | 62 dk | −307,65 |
| 103 | NAS100 | BUY | 26.11 15:41 | 75 | 0,38 | 0,47 | **önünde** | 18 dk | −51,49 |
| 104 | XAUUSD | BUY | 26.11 17:31 | 90 | 0,30 | 0,15 | içinde | 52 dk | −339,35 |
| 105 | NAS100 | BUY | 27.11 04:10 | 90 | 0,52 | 0,47 | içinde | 17 dk | **+100,00** |
| 106 | GBPUSD | BUY | 27.11 04:46 | 85 | 2,07 | 0,14 | arkasında | açık | +173 (yüzen) |
| 107 | XAUUSD | BUY | 27.11 04:57 | 100 | 0,52 | 1,22 | **önünde** | 5 dk | **+600,00** |

ATR = H1 ATR14 (girişten önce kapanmış mumlar). "Önünde" = SL giriş ile OB arasında; fiyat bölgeye dönünce stop olur.

## Çalışanlar
- Canlı mid girişi (A2): bayat fiyatla anında stop döngüsü yok.
- Devre kesici 26.11 15:23:38'de (#104 SL sonrası, −1.611 $ yüzen dahil) tetiklendi; 21:00 UTC'ye kadar yeni işlem açılmadı, açık işlemler yönetilmeye devam etti (invariant #2).
- Bölge hafızası (A7): 11 bölge kaydı, aynı anahtarla ikinci giriş yok.
- `daily_pnl` defteri iki günü doğru kaydetti (26.11 −1.353,97; 27.11 +60,00).
- Haber: pencerede yüksek etkili olay yok; kaynak taze.

## Sorunlar (mekanizma ile)
1. **XAU/NAS stopları gürültünün içinde.** SL/ATR ≤ 0,38 olan 7 işlemin 7'si zarar; 0,52 olan 2 işlemin 2'si kâr. Sabit 6 $ / 50 puan (`autopilot_engine.py:733-744`).
2. **SL bölgenin önünde (5/12).** Stop OB'ye dönüşte tetikleniyor; 4'ü zarar. SL bölgeden bağımsız hesaplanıyor.
3. **Riskler eşit değil.** XAU 300 $, FX ≈ 200 $, NAS 50 $ (`:777`). İki günün sonucu fiilen XAU'nun sonucu (−651,75 $).
4. **Açık risk devre kesicide yok.** 26.11 girişlerinin toplam maliyeti −1.993,97 $ (limit −1.500 $'ın 1,33 katı); 3 zarar ertesi günün defterine yazıldı. Açık stop riski sayılsaydı #102 ve #104 engellenirdi (+647 $).
5. **YENİ — OB olmadan 75 puan.** 20 trend + 15 EMA + 15 RSI + 15 FVG + 10 displacement = 75 (`screener_engine.py:124-190`). 2 günde 11 sinyal OB'siz ≥75 oldu; yalnızca sembolde açık pozisyon olduğu için işleme dönmedi.
6. **YENİ — Displacement yönsüz, FVG konumsuz.** `has_disp` son 3 mumda herhangi yönde gövde kopuşu (+10, `:118`); FVG puanı fiyatın FVG'ye göre konumuna bakmadan "aynı yönde aktif FVG var" (+15, `:178-185`).
7. **YENİ — EMA10 geri çekilme eşiği yüzdesel (%0,8).** EURUSD'de ≈ 88 pip ≈ 9 ATR → fiilen her zaman doğru; 12 işlemin 11'i bu +15'i aldı (`:125-133`).
8. **YENİ — Oluşan mumla OB/kırılım (repaint).** `detect_structure_and_obs` kırılımı `closes[i]` ile, oluşan mum dahil kontrol ediyor (`structure_engine.py:89-94`). 4 işlemde (97, 99, 102, 106) OB mumu bir önceki mum; "test" kırılım mumunun kendisi. Sinyallerin 50/113'ü `SETUP_INVALIDATED`; USDJPY 01:39–01:50 arası BUY/SELL dört kez yön değiştirdi.
9. **YENİ — Bölge tekilliği tam anahtar eşleşmesine bağlı.** #106, 55 dk önce SL olan #101'in bölgesiyle ≈ %70 örtüşen bölgeye girdi (anahtar farklı: OB sınırları/created_at kaydı). `ob.mitigated` hiç set edilmiyor; puanlama yalnızca `active_obs[-1]`'e bakıyor.
10. **FX hedefi gerçekçi değil.** TP 40 pip ≈ 4–4,5 ATR; kaybeden FX işlemlerinin MFE'si 0,5–0,7R, 15–34 saat taşındı.
11. **Açık pozisyonlu sembolde sinyal üretimi.** Sinyal, `open_symbols` kontrolünden önce kaydediliyor (`autopilot_engine.py:753` vs `:770`). 26.11 14:38–23:42 EUR/GBP her saat yeni sinyal üretti, hepsi EXPIRED.
12. **YENİ — Kazanma oranı metriği yanlış.** `win_rate = wins / tüm kapanışlar` (`autopilot_engine.py:553`); 105 kapanışın 58'i 0 PnL (panik/sıfırlama) → %9,5 görünüyor, gerçek %21,3 (10/47).
13. **Trend devamı kaçıyor (tasarım).** 27.11 02:00 sonrası XAU +87 (7,6 ATR), NAS +370 (3,8 ATR); sistem yalnızca geri çekilme + RSI tavanı arıyor ve TP1'de tam kapatıyor (#107 87'nin 12'sini aldı). Hata değil; Lab'da ölçülecek.
14. **HTF yön yok.** XAU SELL #99/#102 yükselen H4 hareketine karşı açıldı (24 s MAE 17–20R). n=2.

## What-if (11 kapanan, 5m/1h, aynı mumda SL önce; simülatör uyumu 10/11)
| Senaryo | Sonuç | Not |
|---|---|---|
| Gerçek | −5,1R / −1.293,97 $ | — |
| Ters yön (aynı geometri) | ≈ −1R (3 TP, 7 SL, 2 açık) | Yön hatası yok, yön kenarı da yok |
| Yapısal SL (uzak kenar ± 0,25 ATR), 2R | +3R (4 TP, 5 SL, 2 açık) | 0,5–2,0 ATR bandıyla #100/#107 elenir → +1R. Gürültü düzeyi (n=11) |
| Açık risk dahil devre kesici (K-B7) | +647 $ (#102, #104 engellenir) | Yol bağımlı hesap |
| Seans 07–16 UTC (K-B2) | +176 $ net | **Kazanan iki işlem (01 UTC) de engellenir**; 26.11'deki "Asya = zarar" bulgusu tersine döndü |
| Bölge yakınlığı 0,25 ATR (K-B5) | −128 $ (daha kötü) | 3 zararı ve **iki kazananı** engeller |
| RSI tavanı v1.1 (K-B6) | +50,73 $ | Yalnızca #98 |

Sonuç (n=11, kanıt değil): verinin en net desteklediği aday açık risk dahil devre kesici; yapısal SL geometri tutarlılığı sağlar ama kanıt değildir; seans ve bölge yakınlığı filtreleri bu iki günde zararlı ya da nötr.

## Sonraki adım
> **27.11 güncelleme (kullanıcı düzeltmesi):** Önceki plan dosyaları (B fazı, Lab) onaylanmış veya bekletilen işler değildir; bu nottaki adaylar da karar değildir. Önce backtest altyapısı kurulacak: `.hermes/plans/2026-11-27_123000-backtest-mimarisi.md`. Buradaki bütün maddeler o planın §6 aday kataloğunda (E01–E15) tek değişkenli A/B ile ölçülecek; uygulanacaklar ölçümden sonra seçilecek.
