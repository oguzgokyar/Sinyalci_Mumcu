# Plan — Sinyaller grafiği: kurulum odaklı görünüm (R3)

rev 2 · 2026-12-06 · durum: uygulandı (onay "başla")
rev 2 değişikliği: Tarayıcı ölçümünde zaman odağı tek başına 80 H4 işlemin 14'ünü kötüleştirdi — LWC, mumlar genişleyince işaret (ok) boşluğunu ~48 px'e büyütüyor. Plana eklendi: seviyeli kayıtta `autoscaleInfoProvider` margins ≤ 20 px (+1 Node testi). Sonuç: kötüleşen 0/160; H4 medyan %29→%45 (plandaki %82 ön-ölçümü işaret boşluğunu hesaba katmıyordu). Bkz. vault `Grafik_Kurulum_Odagi_2026-12-06`.
Ön koşul: R2 (fiyat ekseni otomatik ölçek) çalışma ağacında, **commit edilmedi**. Uygulamadan önce R2 ayrı commit olarak kapatılmalı (temiz taban).

## 1. Sorun
Backtest/Geçmiş kaydı açıldığında grafik bütün mum penceresini (`girişten 85 bar önce … çıkıştan 12 bar sonra`) gösteriyor; LWC otomatik ölçeği bu penceredeki tüm mumlara uyuyor. Pencerede kurulumdan bağımsız büyük bir hareket varsa SL–Giriş–TP bandı ince bir şeride sıkışıyor (örnek: USDJPY #423, bant ekranın %16'sı ≈ 56 px).

## 2. Mevcut davranış (kodda doğrulandı)
- Pencere backend'de sabit: `src/execution/backtest_view_service.py:444-445` (`et − 85 bar`, `xt + 12 bar`), `src/execution/signals_view_service.py:438-442` (aynı mantık, canlı kayıtta `now + 1h`).
- Ön yüz: `ui/signals/signals_chart.js` `renderDetail` → kayıt değişince `resetViewport()` = `autoScale:true` + `timeScale().fitContent()` (R2). Yani her zaman **tüm** pencere gösteriliyor.
- `autoscaleInfoProvider` (`signals_chart.js` ~satır 90) SL/TP1/TP2'yi ölçeğe ekliyor; LWC otomatik ölçeği yalnızca **görünür** mumlara bakar → görünür zaman aralığını daraltmak dikey ölçeği de otomatik daraltır.
- Canlı radar kaydında seviye yok (`signal=None`), odak gereksiz.

## 3. Ölçüm (salt okuma, `/opt/data/cache/scratch/focus_compare.py`, 80'er işlem)
"Pay" = SL..TP1 bandının grafik yüksekliğindeki oranı (390 px grafikte ~350 px çizim alanı).

| Koşu / TF | Bugün medyan | Bugün <%35 | Zaman odağı medyan | Zaman odağı <%35 | Fiyat kelepçesi |
|---|---|---|---|---|---|
| #41 H1 | %77 | 1/80 | %93 | 1/80 | sabit %67, ama mum kırpar |
| #41 H4 | %51 | **13/80** | %82 | 1/80 | %67, sıkışıklarda mumların %17–25'i kırpılır |
| #42 H4 | %54 | 9/80 | %84 | 1/80 | %67 |
| #36 H1 | %62 | 10/80 | %86 | 0/80 | %67 |
| #41 M15 | %92 | 0/80 | — | — | — |

Sonuç:
- Sorun en çok **H4**'te ve bazı H1 koşularında (%11–16 işlem) görülüyor; M15'te yok.
- **Zaman odağı** (kurulum başı − 3 bar … çıkış + 3 bar) bunların neredeyse hepsini çözüyor, hiçbir mumu gizlemiyor.
- Geriye kalan tek tip: hareketin **işlemin kendi içinde** olduğu durum (USDJPY #423: TP sonrası değil, işlem süresince ~5¥ düşüş). Burada zaman odağı %16→%23; yalnızca fiyat kelepçesi düzeltir ama mumları keser (dürüstlük kaybı).

## 4. Çözüm önerisi
### 4.1 Zaman odağı (varsayılan açık)
`signals_chart.js` içinde saf fonksiyon:
```
focusRange(detail, renderedCandles, tf) -> { from: index, to: index } | null
```
- Yalnızca `detail.signal` + `levels.entry/sl/tp1` varsa (bt_trade, history_signal, active_signal, open_order). `live_radar` → `null` (bugünkü davranış).
- Başlangıç: `min(structure.swept_swing_time, choch_ref_time, fvg_start_time, sweep_time, trade.entry_time|signal.created_at)` → bar indeksi − 3.
- Bitiş: `trade.exit_time` → bar indeksi + 3; açık işlem/aktif sinyal → son mum + 2 (sağ boşluk).
- En az 24 bar: kısa işlemlerde aralık sola genişletilir; pencere dışına taşmaz.
- Uygulama: `chart.timeScale().setVisibleLogicalRange({from, to})` (indeks tabanlı; `toChartTime` snapping'ine bağımlı değil), ardından `autoScale:true`.
- Tetikleme R2 kuralıyla aynı: yalnızca kayıt kimliği değişince. Katman aç/kapa kullanıcı zoom'unu korumaya devam eder.

### 4.2 "Odak / Tümü" düğmesi
- Katman çubuğuna `id="sig-layer-focus"` düğmesi (`ui/index.html`, TP2 düğmesinin yanı, anchor `id="sig-layer-tp2"`).
- Durum `SignalsState.layers.focus` (varsayılan `true`, `localStorage`'da kalıcı, `DEFAULT_LAYERS`'a eklenir).
- Bu düğme **istisna**: tıklanınca görünüm hemen yeniden konumlanır (odak ↔ tüm pencere `fitContent`).
- `live_radar` kaydında düğme gizli (`signals_inspector.js` katman stil döngüsündeki `className` yeniden yazımına dikkat; `hidden` korunmalı — skill tuzağı).
- Mevcut "grafiğe çift tık / eksene çift tık" LWC davranışı değişmez.

### 4.3 Kapsam dışı (ayrı karar)
- Fiyat kelepçesi (SL/TP ± max(%25 bant, 1 ATR)): #423 gibi işlemleri düzeltir ama mumları keser. Varsayılan **önerilmez**; bkz. karar D2.
- Backend pencere değişikliği yok (85/12 bar kalır; kullanıcı sola kaydırarak bağlamı görmeye devam eder).
- Kokpit grafiği değişmez (seviye odaklı kayıt yok).

## 5. Korunan yollar
`src/` (backend, karar motoru, BT servisleri), `signals_chart_overlays.js`, `signals_event_context.js`, `autoscaleInfoProvider` mantığı, R2 kimlik anahtarı, Kokpit `fetchLiveMarketData`.

## 6. TDD testleri (`tests/ui_chart_stability.test.cjs`, Node; pytest sarmalayıcı mevcut)
1. `focus range spans setup start minus 3 to exit plus 3 bars` — sahte 100 mumluk BT kaydı, beklenen indeksler.
2. `focus range extends to minimum 24 bars for short trades`
3. `focus range for open order ends at last candle plus right margin`
4. `live radar has no focus range and uses fitContent`
5. `focus applied only on record change, layer toggle keeps zoom` (R2 testini genişletir)
6. `focus toggle off restores full window, on re-focuses` (düğme istisnası)
7. `missing structure times fall back to entry time`
8. pytest UI sözleşmesi: `sig-layer-focus` düğmesi `index.html`'de, `DEFAULT_LAYERS.focus === true`.
Beklenen: 1–7 mevcut kodda RED (fonksiyon yok), uygulamadan sonra GREEN; pytest 651 → 652 (sözleşme testi), Node 29 → 36.

## 7. Kabul kriterleri
- `focus_compare.py` mantığıyla tarayıcıda (CDP) #41 H4 sıkışık 13 işlemin ≥12'sinde bant payı ≥ %35.
- #423 (bilinen istisna) en az bugünkü kadar iyi; hiçbir mum gizlenmez.
- Canlı radar, Kokpit ve M15 görünümü önceki ile aynı.
- Katman toggle → zoom korunur; Odak toggle → anında yeniden konum.
- Masaüstü + 390 px ekran görüntüsü `vision_analyze` ile kontrol; `Runtime.exceptionThrown` yok; `node --check` tüm modüller.
- Full suite yeşil.

## 8. Uygulama sırası
0. R2'yi commit et (onaylı).
1. Testler 1–4, 7 (RED) → `focusRange` + `resetViewport` dalı (GREEN).
2. Testler 5–6, 8 (RED) → `layers.focus`, düğme, inspector görünürlüğü (GREEN).
3. Full suite + CDP ölçüm + ekran görüntüleri.
4. Vault: `04_Gelisme_ve_Hafiza/Grafik_Kurulum_Odagi_2026-12-06.md`, test raporu, `00_Index.md`, `01_Mimari/Sistem_Mimarisi.md`.

Statik dosya değişikliği; sunucu yeniden başlatma gerekmez (tarayıcı yenilemesi yeter).

## 9. Kararlar
| # | Karar | Seçenekler | Önerilen |
|---|---|---|---|
| D1 | Varsayılan görünüm | Odak açık / Tümü açık | **Odak açık** (ölçümle %11–16 sıkışmayı çözer; tek tıkla Tümü) |
| D2 | Fiyat kelepçesi | Yok / Yalnızca odak sonrası pay <%35 ise / Her zaman | **Yok** (mum gizler; tek tük istisna için değmez, kullanıcı eksen sürükleyebilir) |
| D3 | Kenar boşluğu | 3 bar / 5 bar | **3 bar** sol-sağ, en az 24 bar |
| D4 | Odak hangi kayıtlarda | BT + Geçmiş + Açık emir + Aktif sinyal / yalnızca BT | **Hepsi** (seviyesi olan her kayıt; canlı radar hariç) |
