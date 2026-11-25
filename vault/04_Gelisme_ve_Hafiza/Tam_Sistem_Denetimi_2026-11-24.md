---
title: Tam Sistem Denetimi (6 Ajan) — 24.11.2026
created: 2026-11-24
updated: 2026-11-24
type: memory
tags: [denetim, pnl, test, guvenlik, devre_kesici, yeniden_giris]
---

# Tam Sistem Denetimi (6 Ajan) — 24.11.2026

- durum:: bulgular_dogrulandi_duzeltme_bekliyor
- plan:: .hermes/plans/2026-11-24_233000-tam-sistem-denetimi-ve-duzeltme.md
- ders:: testler_canli_db_ye_dokunamaz

## 1. En Önemli Ders: Testler Canlı Kasayı Kapatıyordu
`tests/test_api.py::test_control_pause_and_panic_close`, `src/api/routes.py` içindeki modül düzeyindeki gerçek `db` nesnesiyle (`data/sinyalci.db`) `POST /control/panic_close` çağırır. Sonuçları:
- Canlı açık işlemler exit=entry, pnl=0 ile kapanır.
- Soğuma yalnız test sürecinin belleğine yazılır → canlı sunucu birkaç saniye içinde aynı sembolleri yeniden açar.

Hermes `state.db` mesaj zamanlarıyla eşleştirme: bugünkü 20 PANIC_CLOSE/WALLET_RESET anından 15'i bir pytest çalıştırmasının bitişinden 1.6–3.3 sn önce. 20:45:04 olayı (XAUUSD #49 ≈ +$216 kârdayken 0 yazıldı; GBPUSD/NAS100 14 sn sonra yeniden açıldı) bir ajan oturumunun test çalıştırmasıdır.
**Kural:** İzolasyon düzeltilene kadar `tests/test_api.py` ve `tests/test_new_endpoints.py` canlı sunucu açıkken çalıştırılmamalı.

## 2. Doğrulanan Diğer Kritik Bulgular
- `panic_close` / `reset_wallet` PnL'i 0 yazar (kâr ve zarar silinir).
- "Günlük" devre kesici tüm zamanların son 200 işleminin PnL'ini kullanır → 24.11'de −$1,526.79 ile aktif ve kendiliğinden açılmaz.
- Bakiye ve win-rate `get_closed_trades(limit=200)` ile hesaplanır; `reset_wallet` geçmişi sıfırlamaz. Raporlanan win-rate %1.9, gerçek ≈ %12.5.
- API kimlik doğrulamasız ve `allow_origins=["*"]`.
- `close_trade` `status='OPEN'` koşulu taşımaz.
- SL/BE/TP2 sonrası soğuma yok. Elle uygulama hiçbir giriş korumasından geçmez.
- SL/TP 18 sn'de bir kontrol edilir ve anlık fiyattan dolar → BE zarara döner (#16 −$49.8).
- TP1'de kısmi kâr yok. USTEC WS aboneliğinde yok. Otopilotun NewsGuard'ı boş.
- UI sinyal kartı $ çarpanları yanlış.

## 3. Ajan Raporları (scratch)
`/opt/data/cache/scratch/sinyalci_audit/01..06_*.md`

## İlgili Notlar
- [[04_Gelisme_ve_Hafiza/Sinyal_Yasam_Dongusu_Hata_Cozumleri]]
- [[04_Gelisme_ve_Hafiza/Canli_Piyasa_Verisi_ve_PnL_Hata_Cozumleri]]
- [[02_Cekirdek_Moduller/Risk_ve_Yurutme_Motoru]]
- [[04_Gelisme_ve_Hafiza/Gelistirme_Kurallari_ve_Invariantlar]]
