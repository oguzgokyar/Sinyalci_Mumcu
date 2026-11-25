# Sinyalci Mumcu Mimari Analizi ve Canlı Fiyat / SL-TP Hızlı İcra Planı

> **Hedef:** `https://fvg.atolyehanem.com` (Sinyalci Mumcu) projesinde:
> 1. Canlı açık pozisyon kartlarındaki `SL: NaN` ve `TP: NaN` hatasını kalıcı gidermek.
> 2. Fiyatların ve açık işlemlerin 4-10 saniye donuk kalmasını engelleyip **saniyelik (1s) akıcı canlı akışa** kavuşturmak.
> 3. Biquote veri çekişini senkron `urllib` blokajından asenkron bağlantı havuzuna (`httpx`) geçirerek arka plan kilitlenmelerini sıfırlamak.

---

## 1. Mimari ve Kök Neden Analizi

### A. SL / TP Değerlerinin `NaN` Görünmesi
* **Backend Modeli (`PaperPosition`):** `/api/v1/positions` uç noktası verileri şu anahtarlarla dönmektedir:
  * `entry_price`: Sayısal değer (Örn: `26208.3`)
  * `sl`: Stop Loss (Örn: `26258.3`)
  * `tp1`: Take Profit 1 (Örn: `26108.3`)
  * `tp2`: Take Profit 2 (Örn: `26008.3`)
* **Frontend Hatası (`ui/index.html:954-955`):**
  * Kod doğrudan `p.stop_loss` ve `p.take_profit` alanlarını aramaktadır.
  * Bu alanlar `undefined` olduğu için `Number(undefined).toFixed(5)` ekrana **`NaN`** basmaktadır.
  * Ayrıca NAS100 ve Altın için `toFixed(5)` yerine enstrümana uygun `toFixed(2)` kullanılmalıdır.

### B. Sayfadaki Fiyat Donması ve Gecikmeler
1. **Frontend Polling Gecikmesi (`ui/index.html:1895`):**
   * Açık pozisyonlar HTTP polling ile her **10 saniyede bir** (`setInterval(fetchPositions, 10000)`) çekilmektedir. Bu yüzden PnL ve fiyatlar 10 saniye donmaktadır.
2. **Backend Ticker Gecikmesi (`main.py:27`):**
   * `background_market_ticker` döngüsü her **4 saniyede bir** (`await asyncio.sleep(4)`) çalışmaktadır.
3. **Senkron Blokaj Darboğazı (`live_feed.py:68`):**
   * Biquote barları `urllib.request.urlopen` ile senkron çekilmektedir. H4, H1, M15 ve DXY için arka arkaya 4 adet senkron HTTP isteği `asyncio.to_thread` üzerinden yapılsa da ağ beklemesi döngüyü yavaşlatmaktadır.
4. **WebSocket'te Pozisyon Olayı Yokluğu:**
   * WebSocket üzerinden yalnızca aktif grafik sembolü için `market_tick` gönderilmekte; açık pozisyonların canlı PnL ve güncel fiyatları WebSocket'ten yayınlanmamaktadır.

---

## 2. Geliştirme Planı (Adım Adım)

### Görev 1: Frontend SL/TP Render ve Hassasiyet Düzeltmesi
* **Dosya:** `/opt/data/Sinyalci_Mumcu/ui/index.html` (Satır ~942-962)
* **Yapılacak:**
  * `p.stop_loss` yerine `(p.sl ?? p.stop_loss)` bağlanacak.
  * `p.take_profit` yerine `(p.tp1 ?? p.take_profit)` bağlanacak.
  * Fiyat formatlaması:
    ```javascript
    const decimals = (p.symbol.includes('XAU') || p.symbol.includes('NAS') || p.symbol.includes('TEC') || p.symbol.includes('US30')) ? 2 : 5;
    ```
* **Doğrulama:** NAS100 pozisyonlarında `SL: 26258.30` ve `TP: 26108.30` değerlerinin ekranda net görünmesi.

### Görev 2: Hızlı Anlık Fiyat Altyapısı (Biquote Snapshot / Fast Ticker)
* **Dosya:** `/opt/data/Sinyalci_Mumcu/src/ingestion/live_feed.py`
* **Yapılacak:**
  * Biquote'un anlık kotasyon uç noktası (`https://biquote.io/api/{symbol}`) kullanılarak 50 bar çekmek yerine sadece anlık fiyatı getiren mikro fonksiyon eklenecek:
    * `NAS100` için `USTEC` alias'ı otomatik çözülecek.
  * `httpx.AsyncClient` bağlantı havuzu oluşturulacak.

### Görev 3: Backend Saniyelik Canlı Ticker ve WebSocket Pozisyon Push
* **Dosya:** `/opt/data/Sinyalci_Mumcu/src/api/main.py`
* **Yapılacak:**
  * `background_market_ticker` döngüsü 1 saniyelik mikro adıma (`await asyncio.sleep(1.0)`) dönüştürülecek:
    * Her saniye: Aktif sembolün anlık kotasyonu çekilip `market_tick` olarak WebSocket'ten iletilecek.
    * Her saniye: Açık pozisyonların güncel piyasa fiyatı ve canlı PnL'i `positions_tick` olarak WebSocket'ten broadcast edilecek.
    * Ağır SMC / H1 hesaplamaları ve Screener taramaları arka planda her 5-10 saniyede bir çalışacak (ana fiyat akışını bloke etmeyecek).

### Görev 4: Frontend Canlı Saniyelik WebSocket Dinleyicisi
* **Dosya:** `/opt/data/Sinyalci_Mumcu/ui/index.html`
* **Yapılacak:**
  * `ws.onmessage` içerisine `positions_tick` dinleyicisi eklenecek:
    * Açık işlemler kartı DOM'da her saniye yeni HTTP isteği atmadan canlı güncellenecek.
  * Üretilen sinyaller ve açık işlemler tablosu WebSocket'ten gelen canlı fiyatla kâr/zararını saniyelik güncelleyecek.
  * Yedek polling aralığı 10 saniyeden 2 saniyeye çekilecek.

### Görev 5: Test ve Doğrulama
* **Adımlar:**
  * `pytest tests/ -v` çalıştırılarak tüm birim testlerinin geçtiği doğrulanacak.
  * `Sinyalci_Mumcu` servisi yeniden başlatılacak.
  * WebSocket dinleyici scripti ile canlı `positions_tick` ve `market_tick` akışının 1 saniyede bir geldiği test edilecek.
  * Arayüzde SL/TP ve canlı fiyatların akışı doğrulanacak.
