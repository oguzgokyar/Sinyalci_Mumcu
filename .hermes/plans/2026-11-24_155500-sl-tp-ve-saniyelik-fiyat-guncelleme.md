# Sinyalci Mumcu: Canlı Pozisyonlar SL/TP ve Saniyelik Fiyat Güncelleme Planı

> **Hedef:** `https://fvg.atolyehanem.com` (Sinyalci Mumcu) arayüzünde aktif açık pozisyon kartlarında görülen `NaN` (SL/TP) hatasını gidermek ve fiyat/pozisyon güncellemelerini 4-10 saniyelik donuk durumdan saniyelik akışa yükseltmek.

---

## 1. Tespit Edilen Kök Nedenler (Root Causes)

### A. SL / TP "NaN" Hatası (Frontend Property Uyumsuzluğu)
* **Backend:** `/api/v1/positions` uç noktası `PaperPosition` modelinde alanları `sl`, `tp1`, `tp2` olarak döndürmektedir:
  ```json
  { "id": 11, "symbol": "NAS100", "entry_price": 26208.3, "sl": 26258.3, "tp1": 26108.3, "tp2": 26008.3 }
  ```
* **Frontend (`ui/index.html:953-955`):**
  Arayüzdeki `fetchPositions()` render fonksiyonu var olmayan `stop_loss` ve `take_profit` alanlarını aramaktadır:
  ```javascript
  Number(p.stop_loss).toFixed(5)    // -> undefined -> NaN
  Number(p.take_profit).toFixed(5)  // -> undefined -> NaN
  ```
  Ayrıca endeks/altın hassasiyet kontrolü yapılmadığı için `toFixed(5)` NAS100 ve XAUUSD için de hatalı biçimlendirme üretmektedir.

### B. Fiyatların Yavaş Güncellenmesi ve Donmalar (Backend & WebSocket Mimari Darboğazı)
1. **Frontend Polling Süresi:** `ui/index.html:1895` üzerinde pozisyon tablosu her **10 saniyede bir** (`setInterval(fetchPositions, 10000)`) sorgulanmaktadır.
2. **Backend Ticker Döngüsü (`main.py:27`):** Arka plan piyasa döngüsü `await asyncio.sleep(4)` ile 4 saniyede bir çalışmaktadır.
3. **Senkron Ağ Çağrısı (Bloke Edici HTTP):** `live_feed.py:68` içerisinde Biquote HTTP çağrısı senkron `urllib.request.urlopen` ile yapılmaktadır; bu da döngüde gereksiz gecikme yaratmaktadır.
4. **WebSocket Olayı Eksikliği:** WebSocket üzerinden yalnızca `market_tick` gönderilmekte, açık pozisyonlar ve anlık kâr/zarar (PnL) WebSocket üzerinden push edilmemektedir.

---

## 2. Geliştirme Planı (Adım Adım)

### Görev 1: Frontend SL/TP ve Hassasiyet Düzeltmesi (`ui/index.html`)
* **Dosya:** `/opt/data/Sinyalci_Mumcu/ui/index.html:942-962`
* **Yapılacak:**
  * `p.stop_loss` yerine `(p.sl ?? p.stop_loss)` bağlanacak.
  * `p.take_profit` yerine `(p.tp1 ?? p.take_profit)` bağlanacak.
  * Fiyat formatlaması sembole göre dinamikleştirilecek:
    * NAS100 / US30: 2 ondalık
    * XAUUSD: 2 ondalık
    * Forex (EURUSD/GBPUSD): 5 ondalık
* **Doğrulama:** UI üzerinde SL ve TP değerlerinin `26258.30` ve `26108.30` olarak net okunması.

### Görev 2: WebSocket Canlı Pozisyon Akışı ve Saniyelik Broadcast (`main.py` & `websocket_hub.py`)
* **Dosya:** `/opt/data/Sinyalci_Mumcu/src/api/main.py:15-49`
* **Yapılacak:**
  * Arka plan döngüsündeki `sleep(4)` süresi optimize edilecek (`sleep(1.0)` veya mikro tick).
  * Döngü her saniye çalıştığında `market_tick` ile birlikte açık pozisyonların güncel anlık PnL verisi `positions_tick` olayı olarak tüm bağlı web istemcilerine WebSocket üzerinden gönderilecek.
* **Doğrulama:** Tarayıcının `positions` için sürekli HTTP GET atmak yerine WebSocket'ten saniyelik PnL alması.

### Görev 3: Frontend WebSocket Pozisyon Entegrasyonu (`ui/index.html`)
* **Dosya:** `/opt/data/Sinyalci_Mumcu/ui/index.html:1010-1017`
* **Yapılacak:**
  * `ws.onmessage` içine `positions_tick` dinleyicisi eklenecek; açık pozisyon kartları ve üst bilgi çubukları DOM'da doğrudan saniyelik güncellenecek.
  * Yedek polling aralığı 10 saniyeden 2 saniyeye çekilecek.
* **Doğrulama:** Sayfada NAS100 ve XAUUSD açık pozisyonlarının kâr/zarar ve güncel fiyatlarının her saniye canlı yanıp sönerek aktığının doğrulanması.

### Görev 4: Servis Yeniden Başlatma ve Canlı Sağlık Kontrolü
* **Yapılacak:**
  * `Sinyalci_Mumcu` uvicorn servisi yeniden başlatılacak.
  * `https://fvg.atolyehanem.com/` adresine HTTP GET ve WebSocket testleri uygulanacak.
