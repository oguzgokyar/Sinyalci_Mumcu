# TP1 Tam Kapanış ve 2 sn'lik Pozisyon Yönetimi

durum:: cozuldu
katman:: execution
ilgili:: [[02_Cekirdek_Moduller/Sinyal_Yasam_Dongusu_TTL]] [[04_Gelisme_ve_Hafiza/Canli_Piyasa_Verisi_ve_PnL_Hata_Cozumleri]]

## Belirti
Açık sanal işlemler hedefe (TP) ulaştığı halde kapanmıyordu. 58 işlemde hiç TP kapanışı yoktu (SL_HIT 7, BE_EXIT 2, TP2_RUNNER_HIT 0).

## Kök Neden
1. TP1 pozisyonu kapatmıyor, yalnızca `fsm_state=RISK_FREE` yapıp SL'yi girişe çekiyordu.
2. Kapanış yalnızca `RISK_FREE` iken TP2'de (`tp + (tp-entry)`) oluyordu; elif zinciri yüzünden TP1+TP2 aynı döngüde geçilirse kapanış sonraki döngüye kalıyordu.
3. Yönetim `run_cycle` içinde 18 sn'de bir çalışıyordu; UI ise 2 sn'de yayın yapıyordu (hedef görünür, yönetim görmez).

## Çözüm
- `evaluate_exit(direction, sl, tp, price, fsm)` saf fonksiyonu (`autopilot_engine.py`): SL önce, sonra TP1.
- TP1 -> `TP1_HIT`, **tam kapanış**, çıkış fiyatı = TP seviyesi. SL -> anlık fiyattan (`SL_HIT`; eski RISK_FREE kayıtlar `BE_EXIT`).
- RISK_FREE geçişi ve TP2 runner kaldırıldı (kısmi kapanış DB şeması gerektirir; tek `lot_size`).
- `manage_positions()` `src/api/main.py` 2 sn tick'inde `asyncio.to_thread` ile çağrılır (REST fallback loop'u bloklamasın). Devre kesiciden bağımsızdır (invariant #2).
- `DatabaseManager.close_trade` artık `WHERE status='OPEN'` ve `bool` döner (tick + run_cycle çift kapanış koruması).

## Dersler
- "Hedef" etiketli seviye gerçekten kapanış mı yoksa durum geçişi mi olduğunu kodda doğrula.
- Yönetim döngüsü sıklığı, UI yayın sıklığıyla uyumlu olmalı.
