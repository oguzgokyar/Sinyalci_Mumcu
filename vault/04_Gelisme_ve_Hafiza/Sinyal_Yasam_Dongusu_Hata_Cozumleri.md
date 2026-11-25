---
title: Sinyal Yaşam Döngüsü — Hata Çözümleri ve Kod/Kasa Uyumsuzlukları
created: 2026-11-24
updated: 2026-11-24
type: memory
tags: [sinyal, ttl, bugfix, troubleshooting, konfigurasyon, test]
---

# Sinyal Yaşam Döngüsü — Hata Çözümleri ve Kod/Kasa Uyumsuzlukları

- durum:: tamamlandi
- etki_alani:: [src/storage/db_manager.py, src/execution/autopilot_engine.py, src/api/routes.py, src/api/main.py]
- ders:: kasa_koddan_geride_olabilir_kodla_dogrula

## 1. Çözülen Hatalar

### A. Bayat ACTIVE sinyal yeni sinyali yutuyordu
- **Belirti:** Aynı sembol ve yönde saatler önce üretilmiş bir ACTIVE sinyal varken yeni sinyal kaydedilmiyor, `record_signal` eski kaydın id'sini (ve eski `entry_price`'ı) döndürüyordu.
- **Kök neden:** Koddaki yorumda "son 1 saat" yazıyordu ama sorguda zaman koşulu yoktu.
- **Çözüm:** Mükerrer kontrolü sadece süresi dolmamış kaydı dikkate alır; süresi dolmuş kayıt önce `EXPIRED/TTL_EXPIRED` yapılır.

### B. Otopilotun açtığı işlem sinyali kapatmıyordu
- **Kök neden:** `run_cycle` işlem kaydederken sinyali `EXECUTED` olarak işaretlemiyordu; sinyal ACTIVE kalıp A hatasını kalıcı hale getiriyordu.
- **Çözüm:** `record_trade` sonrasında `update_signal_status(sig_id, "EXECUTED")`.

### C. Elle uygulamada bayat fiyatla dolum
- **Kök neden:** `POST /signals/{id}/execute` sinyalde kayıtlı `entry_price` ile işlem açıyordu; 2 saatlik sinyal artık var olmayan fiyattan dolum yazıyordu (invariant #1 ihlali).
- **Çözüm:** Canlı tick zorunlu (`NO_LIVE_PRICE`), geçerlilik kontrolü (`SIGNAL_INVALID` / `confirm_required`), giriş canlı fiyattan.

### D. Karar fonksiyonlarında önbellek fiyatı
- `get_realtime_price` 4. adımda screener radar önbelleğine, 5. adımda giriş fiyatına geri dönüyordu. Gösterim için kabul edilebilir, karar için değil.
- **Çözüm:** `allow_cache=False` parametresi; sinyal değerlendirmesi ve elle uygulama bu modu kullanır.

## 2. Kod ile Kasanın Uyuşmadığı Noktalar (Doğrulandı)
- [[01_Mimari/Dinamik_Konfigurasyon_ve_HotReload]] notundaki Observer kaydı, Fernet şifreleme ve SQLite↔YAML çift yönlü senkron kodda **yok**. `SettingsManager` yalnız `config/app_settings.json` okuyup yazar; bu dosyayı `GET /settings` dışında hiçbir motor okumaz → `PUT /settings` motora aktarılmaz.
- `save_settings`, maskeli değerleri yalnız broker şifresi, LLM anahtarı ve Telegram token'ı için geri çözer. TwelveData, Finnhub, Discord ve takvim anahtarları maskeli GET→PUT döngüsünde `"••••abcd"` olarak dosyaya yazılabilir (**açık risk, düzeltilmedi**).
- Strateji sekmesindeki "Strateji Yapılandırması (Canlı Hot-Reload)" formu motora etki etmez; Min. Skor ve FVG ATR alanları kaydedilmez (**açık, düzeltilmedi**).
- `POST /control/pause` sadece `routes.is_bot_paused` bayrağını değiştirir; `main.py` arka plan döngüsü bu bayrağa bakmaz → "Duraklat" otopilotu durdurmaz (**açık, düzeltilmedi**).
- `state_machine.py` (11 aşamalı FSM) hiçbir yerden çağrılmıyor; otopilot kendi basit IN_POSITION → RISK_FREE akışını kullanıyor.
- Bu yüzden sinyal yaşam döngüsü ayarları çalışan tek ayar yoluna taşındı: `system_kv` + motor alanına doğrudan atama (`/operations/wallet/config` ile aynı kalıp).

## 3. Test Ortamı Notları
- Hermes ortamında `PYTHONPATH` py3.14 site-packages'a ayarlı; testler `PYTHONPATH=. .venv/bin/pytest tests -q` ile çalıştırılmalı (aksi halde 20 toplama hatası).
- Mevcut API testleri (`test_api.py`, `test_new_endpoints.py`) `routes` modülündeki gerçek `data/sinyalci.db` nesnesini kullanır. Yeni API testleri `monkeypatch.setattr(routes, "db", ...)` ve `routes.autopilot_engine` ile geçici DB kullanır.
- Rollover penceresi (20:50–21:15 UTC) `run_cycle`'da yeni sinyalleri atlar; otopilot testleri `is_in_rollover_window`'u yamalamalıdır, yoksa saate bağlı olarak kırmızıya düşer.

## İlgili Notlar
- [[02_Cekirdek_Moduller/Sinyal_Yasam_Dongusu_TTL]]
- [[04_Gelisme_ve_Hafiza/Canli_Piyasa_Verisi_ve_PnL_Hata_Cozumleri]]
- [[04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu]]
