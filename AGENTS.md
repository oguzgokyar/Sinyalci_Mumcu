# Sinyalci Mumcu — Ajan Geliştirme ve Obsidian Hafıza Protokolü

Bu dosya, Sinyalci Mumcu projesinde çalışan tüm Hermes Agent, Codex ve AI oturumları için bağlayıcı talimattır.

---

## 1. Canlı Proje Hafızası (Obsidian Vault)
Projenin tüm mimari yapısı, port haritası, SMC algoritmik motoru, veri akışları, risk limitleri ve test raporları `vault/` dizininde ve merkezi Obsidian kasasında tutulur:
- **Proje İçi Dizin:** `/opt/data/Sinyalci_Mumcu/vault/`
- **Merkezi Obsidian Kasası:** `/opt/data/obsidian_vault/sinyalci_mumcu`
- **Ana İndeks:** `vault/00_Index.md`
- **Format:** Obsidian Markdown, Dataview inline alanları (`durum:: ...`, `katman:: ...`) ve `[[Wikilink]]` bağlantıları.

---

## 2. Her Sohbette Zorunlu Hafıza Döngüsü (Self-Updating Protocol)

Her Hermes oturumu aşağıdaki 3 aşamalı döngüyü işletmekle yükümlüdür:

### 1. İşe Başlarken (Context Alma & Doğrulama)
- İlgili alanda (ör. SMC motoru, WebSocket kotasyonu, PnL hesabı, UI bileşeni) kod değiştirmeden önce `vault/` altındaki ilgili mimari dokümanı ve `04_Gelisme_ve_Hafiza/` altındaki geçmiş çözümleri oku (`read_file` veya `search_files`).
- Asla varsayımlarla veya eski sürümlerin kopyalarıyla hareket etme; kasanın güncel mimarisini esas al.

### 2. Geliştirme Sırasında (İnvariant & Test Zorunluluğu)
- Yapılan değişiklikler için `tests/` altında TDD testlerini çalıştır (`.venv/bin/pytest tests/`).
- Hiçbir geliştirme testleri yeşile dönmeden "tamamlandı" sayılamaz.
- Forex (100.000 birim), Altın (100 oz) ve Endeks (1 kontrat) PnL ve risk çarpanlarını kesinlikle bozma (`calculate_trade_metrics`).

### 3. İş Bittiğinde (Otomatik Obsidian Senkronizasyonu)
Kullanıcıya nihai yanıt dönmeden önce:
1. **Mimari Güncelleme:** Yeni bir endpoint, WebSocket olayı, strateji adımı veya modül eklendiyse ilgili `vault/01_Mimari/`, `vault/02_Cekirdek_Moduller/` veya `vault/03_AI_ve_Filtreler/` dosyasını güncelle.
2. **Hata Çözüm & Öğrenilen Dersler:** Çözülen bir bug, performans darboğazı veya veri akış problemi varsa `vault/04_Gelisme_ve_Hafiza/` altına atomik bir döküm ekle veya ilgili dosyayı güncelle.
3. **Test Raporu:** `vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md` dosyasındaki test sayısını (`toplam_test:: X_passed`) ve test edilen modül listesini güncelle.
4. **Ana İndeks & Dataview:** Yeni dosya açıldıysa `vault/00_Index.md` içine `[[...]]` wikilinkini ekle.

---

## 3. Asla İhlal Edilmeyecek Temel Kurallar (Invariants)
1. **Canlı Akış & WebSocket Önceliği:** Piyasa verisi ve açık pozisyon PnL'i için her zaman taze sub-second WebSocket tick'i (`get_realtime_price`) esas alınır. Eski tarama önbelleğine güvenilmez.
2. **Devre Kesici Ayrımı:** Günlük devre kesici devreye girdiğinde açık pozisyonların SL/TP yönetimi ve screener radar taraması durdurulamaz; sadece yeni işlem açılışı kilitlenir.
3. **SignalR Ping Kalp Atışı:** `biquote_ws.py` istemcisinde 15 saniyelik ping loop (`{"type": 6}\x1e`) ve alias haritalaması (`NAS100` $\leftrightarrow$ `USTEC`) daima devrede kalmalıdır.
4. **Tek Gerçek Kaynak:** Sinyalci projesinin tek güncel ve aktif versiyonu `/opt/data/Sinyalci_Mumcu` (ve üretim worktree'si `/opt/data/Sinyalci`) dir.
