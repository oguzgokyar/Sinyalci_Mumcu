---
title: Ortak SL TP ve Backtest Risk Yapılandırması
created: 2026-12-08
type: memory
tags: [backtest, risk, sl-tp, tdd]
---
# Ortak SL/TP ve Backtest risk yapılandırması

durum:: kodda_test_edildi_yayinlanmadi
katman:: risk_ve_backtest

- Varsayılan `TradeGeometryConfig`: `sl_distance_mult=1`, `tp_r_multiple=2`; KV `trade_geometry_config`. Kasa riski mevcut `paper_risk_pct` tek kaynağında kalır; UI alanı taşınmadı/çoğaltılmadı.
- Ayarlar → Strateji SL/TP kartı: GET/PUT `/api/v1/operations/trade-geometry` (admin). Save gerçek geometri değiştiğinde KV ve bekleyen ACTIVE sinyalleri CONFIG_CHANGED/CANCELLED geçişini tek SQLite transaction'ında yazar. Açık işlemlerin SL/TP/lotu değişmez. Otomatik döngü, manuel execute ve geometri kaydı aynı asyncio kilidini kullanır.
- TP1 tam kapanış; TP2 runner/kısmi çıkış eklenmedi. Kokpit hedef tutarı ve pipeline TP artık etkin değerden üretilir. Fiili stop mesafesi lot/TP/R için kullanılır; yapısal stop bandı son geometride tekrar kontrol edilir. Taban kurulumun mevcut bandı da korunur.
- E08: Risk/SL/TP ailesi etkin. Her ön kayıt `E08-<12 hex>` benzersiz kimlik; eski E08 sonucu/YAML ezilmez. A canlı snapshot, B yalnız geometri/kasa riski farkı; `frozen_kv=true` ile çalıştırma anında güncel canlı KV okunmaz. `RunSpec` CLI/API doğrulaması ortak şemayı kullanır.
- Yeni Strateji formu yalnız SL/TP; Backtest B formu SL çarpanı/TP/kasa riski ve alternatif JSON modu içerir. Backtest canlı KV'ye yazmaz. Sonuç test_info, replay denetimi ve sabit 2R etiketleri yeni geometriye uyarlandı.
- Sınırlar: SL 0,25–4; TP 0,25–10R; yeni risk kayıtları %0,1–2. Mevcut kasa riski otomatik değiştirilmez. Eski RiskStrategyConfig tp1_rr_ratio paper motor için etkin kaynak değildir; bu işte geniş config refaktörü yapılmadı.

## JSON (E08, B kolu ayar farkı)
```json
{
  "trade_geometry_config": "{\"sl_distance_mult\":1.0,\"tp_r_multiple\":1.75}"
}
```
İsteğe bağlı `"paper_risk_pct":"0.5"` eklenebilir. Eklenmezse canlı snapshot riski korunur. JSON modunda nesne değer yerine yukarıdaki JSON string sözleşmesini kullan. Aynı geometri/risk veya ilgisiz alanlar 400 döner.

## Doğrulama
- Başlangıç: PYTHONPATH=. ile 772 passed / 1 mevcut haber karartma varsayımı hatası. Test sabit 45 yerine çalışan NewsGuard değerini doğrulayacak şekilde düzeltildi; canlı ayar değişmedi.
- Son tam paket: **785 pytest passed**, mevcut 2 uyarı. **97 Node passed**. JS syntax kontrolü PASS.
- RED kanıtları: şema/motor 3 fail; API yeni GET 1 fail; E08 ön kayıt 1 fail; form 2 Node fail; wallet/CLI validation 2 fail. Sonrasında GREEN.
- Gerçek Runner sentetik M1 ile A TP2R, B TP1,75R; B TP1_HIT, brüt 1,75R ve muhasebe OK.
- İzole gerçek Chromium: repodaki gerçek JS + form DOM'uyla geometri save/readback ve Backtest payload (TP1,75 / risk%0,5), canlı fixture config değişmezliği PASS. Fixture gerçek job spawn'ını özellikle kapatır; çok yıllı test çalıştırılmadı. Screenshot /opt/data/cache/scratch/sltp-browser.png incelendi; yalın fixture'da uzun kanıt JSON'u yatay taşar, üretim layout kanıtı değildir.
- Canlı API/servis restart/deploy/commit/push yapılmadı. Kullanıcı mevcut değişiklikleri korundu. Backend endpointleri çalışan eski süreçte henüz yok; yayın sonrası kullanılabilir.

[[01_Mimari/Backtest_Lab_Mimarisi]] · [[01_Mimari/Ayarlar_ve_Entegrasyonlar_Mimarisi]] · [[02_Cekirdek_Moduller/Risk_ve_Yurutme_Motoru]]
