---
title: GitHub güncel çalışma ağacı snapshot doğrulaması
created: 2026-12-09
type: memory
tags: [git, snapshot, testler]
---

# Güncel çalışma ağacı — GitHub snapshot

- durum:: snapshot_hazirlandi
- katman:: surumleme
- test_sonucu:: 837_passed_10_failed

Kullanıcı mevcut en güncel projenin GitHub'a gönderilmesini istedi. Uygulama kodu bu oturumda değiştirilmedi; mevcut kod, testler, planlar, araştırma çıktıları, UI dosyaları ve vault notları snapshot kapsamındadır. Git tarafından yok sayılan veri, log ve sanal ortam dosyaları dahil değildir.

## Mevcut commit edilmemiş kodun kapsamı

- `src/backtest/identity.py`: frozen referans, kaynak özeti ve izinli aday farkı yardımcıları; `RunSpec` referans alanları. Bu yardımcıların tüm API/runner yollarına entegrasyonunun tamamlandığı iddia edilmez.
- `src/execution/backtest_view_service.py`: koşu metadatası önbellekteki işlem verisinden önce doğrulanır; silinmiş koşu eski önbellekten geri gelmez.
- İlgili testler: `tests/backtest/test_reference_identity.py`, `tests/test_bt_deleted_links.py`, `tests/test_signals_bt_view.py`.

## Doğrulama ve sınırlamalar

`PYTHONPATH=. .venv/bin/python -m pytest tests/ -q`: **837 passed, 10 failed, 2 warnings**, 87,84 saniye.

10 hata `tests/test_signal_api.py` içinde; manuel giriş yolu `entry_shield_block(..., clock.now())` nedeniyle çalıştırmanın 21:00 UTC rollover penceresinde `ROLLOVER` döndürüyor. Saat bağımlılığı bu oturumda düzeltilmedi; tam paket yeşil değildir. İlk doğrudan pytest çağrısındaki `src` import sorunu proje kökü PYTHONPATH ile çözülerek gerçek paket sonucu alındı.

`git diff --check` geçti. Yeni metin dosyaları yaygın özel anahtar/token ve sabit credential ataması kalıpları için tarandı; eşleşme bulunmadı. Bu sınırlı tarama eksiksiz güvenlik denetimi değildir. Canlı ayar, veritabanı ve servis yeniden başlatma işlemi yapılmadı.

GitHub CLI kurulu değil; mevcut origin SSH erişimi `git fetch origin` ile doğrulandı. Gönderim sonrası uzak `refs/heads/master` commit kimliği ile yerel HEAD eşitliği ayrıca kontrol edilmelidir.

[[04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu]]
