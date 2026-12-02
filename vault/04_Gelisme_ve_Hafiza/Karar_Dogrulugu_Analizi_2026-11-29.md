# Karar doğruluğu analizi — mevcut zincir (2026-11-29)
durum:: analiz (kod değişmedi)
katman:: strateji
veri:: BASE koşu 18, 8128 işlem (2023-01 → 2026-07), M1 yolu; keşif 2023–24 / doğrulama 2025–26.07
betikler:: `araştırma/Hermes Araştırma/karar_dogrulugu_2026-11-29/` (autopsy.py, analyze.py, analyze.out)

Simülatör uyumu: aynı yön yeniden simülasyon = Lab sonucu %98,7.

## Teşhis
- **Yön isabeti yok:** girişten 1/4/24 saat sonra işlem yönünde getiri ≈ 0 ATR (−0,008 / −0,049 / −0,061); doğru yönde %48,2–48,9.
- **Bugünkü yön rastgeleden kötü, ters yön rastgeleden iyi — iki yarıda da:** bugünkü − rastgele −0,038 / −0,028R; ters − rastgele +0,022 / +0,023R (GA'lar sıfırı kesiyor). Trend yönünde geri çekilme girişleri kısa vadede hafif ters gidiyor (kısa vade ortalamaya dönüş izi).
- Aynı giriş anlarında başka yön kuralları: H4 yapı yönü −0,058 / −0,060 (SMC v2 sonucuyla tutarlı), 20 gün momentum −0,052 / +0,007, 5 gün −0,040 / −0,051.
- Stop/ATR medyan 1,13 (p10 0,43, p90 1,98): sabit pip stop volatiliteye göre 5 kat oynuyor.
- Kaybedenlerin %57,5'i 24 saatte önce +1R görmüş; yön bilgisi olmadığı için bu rastgele yürüyüşte beklenene yakın (bilgi değil).

## İki yarıda da aynı yönde olan dilimler (net R, keşif / doğrulama)
| Dilim | Keşif | Doğrulama |
|---|---|---|
| Stop ≥ 2 ATR | +0,070 (520) | +0,218 [+0,020; +0,412] (257) — rastgele de +0,084 → kısmen rejim |
| Düşük volatilite (<%33) | −0,027 | −0,018 |
| Cuma | −0,133 | −0,188 — gün içi Cuma −0,21, hafta sonuna taşınan +0,09 |
| Sembolün günlük 3.+ işlemi | −0,123 | −0,106 |
| 12–16 UTC | −0,091 | −0,087 |
| GBPUSD | −0,103 | −0,131 |
| H4 ile uyumlu | −0,086 | −0,076 (ters: −0,055 / −0,001) |

Keşifte seçilen paket (Cuma yok + sembol/gün ≤ 2 + 12–16 UTC yok), doğrulamada statik süzmeyle: −0,054 → **+0,010 [−0,057; +0,075]**, n 4171 → 1891. Yol bağımlılığı (cooldown, kilit) yok sayıldı → Lab'de ölçülmeli.
Çoklu test: ~40 hücreye bakıldı, %5'te ~2 yanlış pozitif beklenir; liste yalnızca iki yarıda tutarlı olanlar.

## Dış kanıt (doğrulandı)
- Moskowitz, Ooi, Pedersen (JFE 2012) — zaman serisi momentumu 58 vadeli üründe (döviz dahil) **1–12 ay** ufkunda; saatlik işlemlere doğrudan uymaz (bizde 20 gün momentum ≈ rastgele).
- Menkhoff, Sarno, Schmeling, Schrimpf (BIS WP 366, 2011) — kesitsel döviz momentumu yılda %10'a kadar, ama işlem maliyeti ve arbitraj sınırları nedeniyle kolay kullanılamıyor.
- Krohn, Mueller, Whelan (Bank of Canada SWP 2021-48) — büyük fixing saatleri etrafında sistematik gün içi **ters dönüşler** (fix öncesi USD değerlenir, sonrası değer kaybeder) → kısa vade ortalamaya dönüş bulgumuzla uyumlu.
- Bailey & López de Prado (JPM 2014) — Deflated Sharpe: çok deneme yapılınca seçim yanlılığı düzeltilmeli.
- Joubert (JFDS 2022), López de Prado (2018) — meta-etiketleme: birincil sinyalin al/alma kararını ikincil modelle süzmek (kesinliği artırır, yön üretmez).

## Öneri sırası (ölçüm önce)
1. Lab raporuna **yön isabeti** (1/4/24 sa yönlü ATR getirisi, rastgele ve ters kola göre) ve toplam deneme sayısıyla düzeltilmiş eşik.
2. Ön kayıtlı deney: stop = k × ATR (sabit pip yerine), k ∈ {1,5; 2}.
3. Ön kayıtlı deney: zaman/sıklık paketi (Cuma gün içi yok, sembol/gün ≤ 2, 12–16 UTC yok).
4. Ön kayıtlı deney: SMC likidite süpürmesi + CHoCH ters dönüş girişi (veri: trend devamı girişleri kaybediyor, ters taraf rastgeleden iyi).
5. Sonra: meta-etiketleme (purged walk-forward); haber arşivi biriktirilip backtest'e eklenmesi.
Bağlantılar: [[04_Gelisme_ve_Hafiza/BT_SMC2_1Y_2026-11-29]], [[04_Gelisme_ve_Hafiza/Kiyas_Mevcut_Zincir_vs_SMC_v2_2026-11-29]]
