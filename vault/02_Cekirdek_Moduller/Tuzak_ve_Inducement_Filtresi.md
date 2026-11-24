---
title: Tuzak ve İnducement (IDM) Filtresi
created: 2026-11-24
type: module
tags: [inducement, idm, photon, phantom, tuzak, sweep]
---

# Tuzak ve İnducement (IDM) Filtresi

- katman:: filtre
- durum:: taslak_onaylandi
- kaynak:: Photon_Trading_ve_Phantom_Trading

## 1. İnducement (IDM) Nedir?
Piyasada Break of Structure (BOS) oluştuktan sonra, perakende tüccarları aceleyle işleme sokmak için kurumsal algoritmalar tarafından bırakılan sahte likidite tepe/dip seviyesidir.
- Fiyat yeni bir tepe/dip yaptıktan sonra geri çekilmenin başladığı İLK iç salınım noktası **İnducement (IDM)** olarak adlandırılır.

## 2. Altın Kural: İlk Order Block Her Zaman Tuzaktır!
- **Kural:** BOS oluştuktan sonra, fiyat IDM seviyesini süpürmeden (sweep) önce karşılaşılan ilk "bariz" Order Block **TUZAKTIR (Trap OB)**.
- Perakende SMC yatırımcıları bu ilk bloğa limit emir atar.
- Kurumsal emirler ise IDM'yi delip bu perakende stoplarını süpürdükten sonra alttaki **Extreme POI** veya **Decisional POI** seviyesinde devreye girer.

```
       [Swing High]
           /\
          /  \  <-- Geri çekilme başladı
         /    \
        /     (IDM Tepe/Dip)  <-- BİRİNCİ İÇ SALINIM
       /        \
      /       [TRAP OB]       <-- BU BLOK %80 TUZAKTIR! (EMİR ATILMAZ)
     /            \   (Sweep!)
    /              \   ▼
[Extreme OB] ───────┴─────────> [GERÇEK GİRİŞ BÖLGESİ]
```

## 3. Extreme vs. Decisional POI Ayrımı
1. **Extreme POI (Uç Bölge):** İlgili swing bacağını başlatan en dip/tepe noktadaki OB. Her zaman en yüksek olasılıklı bölgedir çünkü arkasında süpürülecek başka likidite kalmamıştır.
2. **Decisional POI (Karar Bölgesi):** Kırılımı başlatan ara bölge. **YALNIZCA VE YALNIZCA** öncesinde bariz bir likidite süpürmüşse VEYA önünde temiz bir Inducement bırakmışsa geçerlidir. Aksi takdirde doğrudan tuzaktır.

## 4. Bot İnfaz Kuralı
- Bot, tespit ettiği bir OB'yi POI listesine eklerken boolean kontrol uygular:
  `has_swept_liquidity == True` VEYA `is_extreme_level == True` VEYA `idm_swept == True`.
- Bu üç şarttan en az biri sağlanmıyorsa blok doğrudan `TRAP` olarak etiketlenir ve pas geçilir.

## İlgili Notlar
- [[02_Cekirdek_Moduller/SMC_Algoritmik_Motor]] — Temel formüller.
- [[04_Gelisme_ve_Hafiza/5_Buyuk_Otorite_Metodoloji_Matrisi]] — Photon ve Phantom metodolojisi.
- [[04_Gelisme_ve_Hafiza/Quant_ve_Topluluk_Tuzaklari]] — Neden çıplak OB'ler %50 vurur?
