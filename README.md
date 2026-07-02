# Maç Tahmin & Oran Dashboard

RapidAPI üzerindeki **API-Football** kaynağını periyodik olarak çekip, hem
API'nin kendi istatistiksel model tahminini hem de bookmaker'ların piyasa
oranlarını yan yana gösteren, aradaki farkı ("value") işaretleyen bir
dashboard. Dünya Kupası dahil geniş turnuva/lig kapsamı vardır.

```
mac-oranlari-dashboard/
├── backend/
│   ├── backend_canli_oranlar.py   # FastAPI sunucu, API'den veri çeker, DB'ye yazar
│   ├── requirements.txt
│   └── .env.example
└── frontend/
    ├── src/
    │   ├── MacDashboard.jsx       # Ana dashboard component'i
    │   ├── App.jsx
    │   └── main.jsx
    ├── package.json
    ├── vite.config.js
    ├── index.html
    └── .env.example
```

## 1) API-Football key'ini al (RapidAPI DEĞİL, doğrudan)

1. https://dashboard.api-football.com adresinde ücretsiz kayıt ol
2. Giriş yaptıktan sonra dashboard'da/profilinde bir **API Key** göreceksin
3. Bu key'i `.env` dosyasındaki `APISPORTS_KEY` alanına yapıştır

**Not:** Bu, RapidAPI üzerinden değil, api-sports.io'nun kendi sitesi
üzerinden doğrudan erişim. Farklı bir header (`x-apisports-key`) ve farklı
bir adres (`v3.football.api-sports.io`) kullanır — backend kodu buna göre
ayarlı.

## 2) Kota matematiği (çok önemli)

Ücretsiz plan **günde 100 istek** ile sınırlı. Her güncelleme döngüsünde:

```
1 istek (yaklaşan maçlar) + MAKS_MAC_SAYISI × 2 istek (her maç için tahmin + oran)
```

`.env`'deki varsayılanlar (`MAKS_MAC_SAYISI=5`, `GUNCELLEME_ARALIGI_DAKIKA=180`)
günde yaklaşık 8-9 döngüye denk gelir ve kotayı aşmaz. Bu sayıları
büyütürsen kotan günün ortasında biter ve o günün geri kalanında veri
güncellenmez (sistem çökmez, sadece eski veriyi göstermeye devam eder).

## 3) Backend kurulumu

```bash
cd backend
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

`.env` dosyası zaten hazır — sadece `APISPORTS_KEY` değerinin doğru
olduğundan emin ol.

`LIG_ID=1` olarak ayarlı (Dünya Kupası 2026). Başka bir turnuvaya/lige
geçmek istersen ID'yi değiştir (Premier League=39 gibi), ya da tüm
turnuvaları görmek için `LIG_ID=` (boş) bırak.

### Backend'i çalıştır

```bash
uvicorn backend_canli_oranlar:app --reload
```

Test etmek için: `http://localhost:8000/api/oranlar/guncel`

## 4) Frontend kurulumu

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

Tarayıcıda `http://localhost:3000` adresini aç.

## Notlar

- Backend SQLite (`tahminler.db`) kullanır.
- API-Football'un `/predictions` endpoint'i Üst/Alt 2.5 ve KG Var için ayrı
  bir olasılık yüzdesi vermiyor (sadece MS 1/X/2), bu yüzden dashboard'da
  o satırlar için sadece piyasa oranı görünür, "value" hesaplanmaz.
- `/odds` endpoint'i şu an ilk bulunan bookmaker'ı kullanıyor; istersen
  `oran_cek()` fonksiyonunu birden fazla bookmaker'ın ortalamasını alacak
  şekilde genişletebiliriz.
- Bu araç, API'nin model olasılığı ile piyasa oranı arasındaki farkı
  gösterir; bu bir yatırım/bahis tavsiyesi değildir.
