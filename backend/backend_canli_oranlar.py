"""
FastAPI Backend - Canlı Oran + Tahmin Takip Sistemi (API-Football / api-sports.io sürümü)
=============================================================================================
dashboard.api-football.com üzerinden alınan key ile DOĞRUDAN (RapidAPI'siz)
API-Football verisine erişir. Periyodik olarak:
1. Yaklaşan maçların listesini (/fixtures?next=N),
2. Her maç için API'nin kendi istatistiksel model tahminini (/predictions),
3. Her maç için bookmaker'ların ortalama piyasa oranlarını (/odds)
çeker, birleştirir, veritabanında saklar ve frontend'in sorgulayabileceği
endpoint'ler sunar.

API-Football, kulüp liglerinin yanı sıra Dünya Kupası gibi milli takım
turnuvalarını da kapsar.

ÖNEMLİ - KOTA UYARISI:
Her güncelleme döngüsünde 1 (fixtures) + N*2 (her maç için predictions +
odds) istek yapılır. Ücretsiz plan genelde günde 100 istek sınırlıdır. Bu
yüzden:
- MAKS_MAC_SAYISI ile işlenecek maç sayısını sınırla (varsayılan 5)
- GUNCELLEME_ARALIGI_DAKIKA'yı kotana göre yeterince büyük tut

Gerekli kütüphaneler:
pip install fastapi uvicorn apscheduler requests sqlalchemy python-dotenv --break-system-packages

Çalıştırma:
uvicorn backend_canli_oranlar:app --reload
"""

import os
import requests
from datetime import datetime
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import create_engine, Column, String, Float, DateTime, Integer
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker


# ============================================
# AYARLAR
# ============================================
load_dotenv()

API_KEY = os.getenv("APISPORTS_KEY")
if not API_KEY or API_KEY == "buraya_kendi_apisports_keyini_yaz":
    print("UYARI: APISPORTS_KEY ayarlanmamış. .env dosyasını kontrol et.")

# api-sports.io'nun kendi sitesinden alınan key ile DOĞRUDAN erişim.
# (RapidAPI üzerinden gidiyorsan bunun yerine RAPIDAPI_KEY + farklı header/URL gerekir.)
API_BASE_URL = "https://v3.football.api-sports.io"

MAKS_MAC_SAYISI = int(os.getenv("MAKS_MAC_SAYISI", "10"))
GUNCELLEME_ARALIGI_DAKIKA = int(os.getenv("GUNCELLEME_ARALIGI_DAKIKA", "60"))
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:3000")
LIG_ID = os.getenv("LIG_ID", "")  # boş = tüm ligler/turnuvalar, ör. "1" (Dünya Kupası)
KALAN_KOTA = {"deger": None}


# ============================================
# VERİTABANI
# ============================================
Base = declarative_base()
engine = create_engine("sqlite:///tahminler.db", connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine)


class TahminKaydi(Base):
    __tablename__ = "tahminler"

    id = Column(Integer, primary_key=True, autoincrement=True)
    mac_id = Column(String, unique=True, index=True)
    ev_takim = Column(String)
    deplasman_takim = Column(String)
    lig = Column(String, nullable=True)
    baslangic_zamani = Column(DateTime, nullable=True)

    ms_1_olasilik = Column(Float, nullable=True)
    ms_x_olasilik = Column(Float, nullable=True)
    ms_2_olasilik = Column(Float, nullable=True)
    ms_1_oran = Column(Float, nullable=True)
    ms_x_oran = Column(Float, nullable=True)
    ms_2_oran = Column(Float, nullable=True)

    ust_2_5_oran = Column(Float, nullable=True)
    kg_var_oran = Column(Float, nullable=True)

    guncelleme_zamani = Column(DateTime, default=datetime.utcnow)


Base.metadata.create_all(bind=engine)


# ============================================
# VERİ ÇEKME MANTIĞI
# ============================================
def api_headers():
    return {"x-apisports-key": API_KEY}


def _api_get(endpoint, params):
    """Ortak GET isteği, hata yönetimi ve kota takibiyle."""
    try:
        response = requests.get(
            f"{API_BASE_URL}/{endpoint}", headers=api_headers(), params=params, timeout=10
        )
        KALAN_KOTA["deger"] = response.headers.get("x-ratelimit-requests-remaining")

        if response.status_code == 403:
            print(f"[{datetime.utcnow()}] UYARI: '{endpoint}' için erişim yok (403)")
            return None
        if response.status_code == 429:
            print(f"[{datetime.utcnow()}] UYARI: Kota aşıldı (429), bu döngü atlanıyor")
            return None

        response.raise_for_status()
        data = response.json()

        if data.get("errors"):
            print(f"[{datetime.utcnow()}] API hatası ({endpoint}): {data['errors']}")

        return data.get("response", [])

    except requests.exceptions.Timeout:
        print(f"[{datetime.utcnow()}] HATA: '{endpoint}' zaman aşımına uğradı")
        return None
    except Exception as e:
        print(f"[{datetime.utcnow()}] BEKLENMEYEN HATA ({endpoint}): {e}")
        return None


def yaklasan_maclari_getir():
    """
    Bugünkü (ve LIG_ID belirtilmişse o lige ait) maçları getirir.

    NOT: Ücretsiz plan '/fixtures?next=N' parametresini desteklemiyor
    ("Free plans do not have access to the Next parameter" hatası döner).
    Bu yüzden 'date' parametresiyle günü sorguluyoruz, sonra henüz
    başlamamış maçları MAKS_MAC_SAYISI ile sınırlayıp döndürüyoruz.
    """
    bugun = datetime.utcnow().strftime("%Y-%m-%d")
    params = {"date": bugun}
    if LIG_ID:
        params["league"] = LIG_ID
        params["season"] = datetime.utcnow().year

    tum_maclar = _api_get("fixtures", params) or []

    simdi = datetime.utcnow()
    henuz_baslamayanlar = []
    for mac in tum_maclar:
        baslangic = _tarih_parse(mac.get("fixture", {}).get("date"))
        if baslangic is None or baslangic >= simdi:
            henuz_baslamayanlar.append(mac)

    henuz_baslamayanlar.sort(key=lambda m: m.get("fixture", {}).get("date") or "")
    return henuz_baslamayanlar[:MAKS_MAC_SAYISI]


def tahmin_cek(mac_id):
    """API-Football'un kendi model tahminini (bookmaker oranlarından bağımsız) çeker."""
    veri = _api_get("predictions", {"fixture": mac_id})
    if not veri:
        return None

    try:
        yuzdeler = veri[0]["predictions"]["percent"]
        return {
            "1": _yuzde_parse(yuzdeler.get("home")),
            "X": _yuzde_parse(yuzdeler.get("draw")),
            "2": _yuzde_parse(yuzdeler.get("away")),
        }
    except (KeyError, IndexError, TypeError):
        return None


def _yuzde_parse(deger):
    """API'nin '53%' formatındaki string değerini 0.53'e çevirir."""
    if not deger:
        return None
    try:
        return float(str(deger).replace("%", "").strip()) / 100
    except ValueError:
        return None


def oran_deger_bul(values, aranan):
    """Bookmaker'ın 'values' listesinden aranan seçeneğin oranını bulur."""
    for v in values or []:
        if v.get("value", "").lower() == aranan.lower():
            try:
                return float(v.get("odd"))
            except (TypeError, ValueError):
                return None
    return None


def oran_cek(mac_id):
    """
    İlk bookmaker'ın MS 1/X/2, Üst/Alt 2.5 ve KG Var/Yok oranlarını çeker.
    (Basitlik için tek bookmaker kullanılıyor; istersen birden fazla
    bookmaker'ın ortalamasını almak üzere genişletilebilir.)
    """
    veri = _api_get("odds", {"fixture": mac_id})
    if not veri:
        return None

    try:
        bookmakers = veri[0].get("bookmakers", [])
        if not bookmakers:
            return None
        bahisler = bookmakers[0].get("bets", [])
    except (KeyError, IndexError, TypeError):
        return None

    sonuc = {"ms_1": None, "ms_x": None, "ms_2": None, "ust_2_5": None, "kg_var": None}

    for bahis in bahisler:
        isim = bahis.get("name", "")
        values = bahis.get("values", [])

        if isim == "Match Winner":
            sonuc["ms_1"] = oran_deger_bul(values, "Home")
            sonuc["ms_x"] = oran_deger_bul(values, "Draw")
            sonuc["ms_2"] = oran_deger_bul(values, "Away")
        elif isim == "Goals Over/Under":
            sonuc["ust_2_5"] = oran_deger_bul(values, "Over 2.5")
        elif isim == "Both Teams Score":
            sonuc["kg_var"] = oran_deger_bul(values, "Yes")

    return sonuc


def _tarih_parse(deger):
    if not deger:
        return None
    try:
        return datetime.fromisoformat(deger.replace("Z", "+00:00")).replace(tzinfo=None)
    except (ValueError, AttributeError):
        return None


def tum_maclari_zenginlestir():
    """
    Yaklaşan maçları getirir, her biri için model tahmini ve piyasa oranını
    ayrı ayrı çeker, birleştirip döner. Bir maç için tahmin/oran gelmezse
    (kota, coverage vb.) o kısım None olarak bırakılır, sistem çökmez.
    """
    maclar = yaklasan_maclari_getir()
    birlesik = {}

    for mac in maclar:
        try:
            mac_id = mac["fixture"]["id"]
            ev_takim = mac["teams"]["home"]["name"]
            deplasman_takim = mac["teams"]["away"]["name"]
            lig = mac["league"]["name"]
            baslangic = mac["fixture"]["date"]
        except (KeyError, TypeError):
            continue

        model = tahmin_cek(mac_id)
        oran = oran_cek(mac_id)

        birlesik[str(mac_id)] = {
            "ev_takim": ev_takim,
            "deplasman_takim": deplasman_takim,
            "lig": lig,
            "baslangic_zamani": baslangic,
            "model": model,
            "oran": oran,
        }

    return birlesik


def veritabanina_kaydet(birlesik_veri):
    if not birlesik_veri:
        return

    db = SessionLocal()
    try:
        for mac_id, mac in birlesik_veri.items():
            kayit = db.query(TahminKaydi).filter(TahminKaydi.mac_id == mac_id).first()
            if kayit is None:
                kayit = TahminKaydi(mac_id=mac_id)
                db.add(kayit)

            kayit.ev_takim = mac.get("ev_takim")
            kayit.deplasman_takim = mac.get("deplasman_takim")
            kayit.lig = mac.get("lig")
            kayit.baslangic_zamani = _tarih_parse(mac.get("baslangic_zamani"))

            model = mac.get("model")
            if model:
                kayit.ms_1_olasilik = model.get("1")
                kayit.ms_x_olasilik = model.get("X")
                kayit.ms_2_olasilik = model.get("2")

            oran = mac.get("oran")
            if oran:
                kayit.ms_1_oran = oran.get("ms_1")
                kayit.ms_x_oran = oran.get("ms_x")
                kayit.ms_2_oran = oran.get("ms_2")
                kayit.ust_2_5_oran = oran.get("ust_2_5")
                kayit.kg_var_oran = oran.get("kg_var")

            kayit.guncelleme_zamani = datetime.utcnow()

        db.commit()
        print(f"[{datetime.utcnow()}] {len(birlesik_veri)} maç güncellendi. "
              f"Kalan kota: {KALAN_KOTA['deger']}")

    except Exception as e:
        db.rollback()
        print(f"[{datetime.utcnow()}] Veritabanı hatası: {e}")
    finally:
        db.close()


def tahminleri_guncelle_job():
    veri = tum_maclari_zenginlestir()
    veritabanina_kaydet(veri)


# ============================================
# SCHEDULER
# ============================================
scheduler = BackgroundScheduler()
scheduler.add_job(tahminleri_guncelle_job, "interval", minutes=GUNCELLEME_ARALIGI_DAKIKA)


@asynccontextmanager
async def lifespan(app: FastAPI):
    tahminleri_guncelle_job()
    scheduler.start()
    yield
    scheduler.shutdown()


# ============================================
# FASTAPI UYGULAMASI
# ============================================
app = FastAPI(title="Maç Tahmin & Oran API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[FRONTEND_URL],
    allow_methods=["GET"],
    allow_headers=["*"],
)


def value_hesapla(model_olasiligi, oran):
    if model_olasiligi is None or oran is None or oran <= 1:
        return None
    piyasa_olasiligi = 1 / oran
    return round((model_olasiligi - piyasa_olasiligi) * 100, 2)


def mac_verisini_zenginlestir(kayit):
    return {
        "mac_id": kayit.mac_id,
        "ev_takim": kayit.ev_takim,
        "deplasman_takim": kayit.deplasman_takim,
        "lig": kayit.lig,
        "baslangic_zamani": kayit.baslangic_zamani,
        "oranlar": {
            "ms_1": kayit.ms_1_oran,
            "ms_x": kayit.ms_x_oran,
            "ms_2": kayit.ms_2_oran,
            "ust_2_5": kayit.ust_2_5_oran,
            "kg_var": kayit.kg_var_oran,
        },
        "model_olasiliklari": {
            "ms_1": round(kayit.ms_1_olasilik * 100, 2) if kayit.ms_1_olasilik is not None else None,
            "ms_x": round(kayit.ms_x_olasilik * 100, 2) if kayit.ms_x_olasilik is not None else None,
            "ms_2": round(kayit.ms_2_olasilik * 100, 2) if kayit.ms_2_olasilik is not None else None,
            "ust_2_5": None,  # API-Football predictions endpoint'i ayrı bir over/under yüzdesi vermiyor
            "kg_var": None,
        },
        "value": {
            "ms_1": value_hesapla(kayit.ms_1_olasilik, kayit.ms_1_oran),
            "ms_x": value_hesapla(kayit.ms_x_olasilik, kayit.ms_x_oran),
            "ms_2": value_hesapla(kayit.ms_2_olasilik, kayit.ms_2_oran),
            "ust_2_5": None,
            "kg_var": None,
        },
        "guncelleme_zamani": kayit.guncelleme_zamani,
    }


@app.get("/api/oranlar/guncel")
def guncel_oranlari_getir():
    db = SessionLocal()
    try:
        kayitlar = db.query(TahminKaydi).all()
        return {
            "guncelleme_zamani": max(
                (k.guncelleme_zamani for k in kayitlar), default=None
            ),
            "kalan_api_kota": KALAN_KOTA["deger"],
            "aktif_pazarlar": ["classic"],
            "maclar": [mac_verisini_zenginlestir(k) for k in kayitlar],
        }
    finally:
        db.close()


@app.get("/api/oranlar/{mac_id}")
def tek_mac_getir(mac_id: str):
    db = SessionLocal()
    try:
        kayit = db.query(TahminKaydi).filter(TahminKaydi.mac_id == mac_id).first()
        if not kayit:
            raise HTTPException(status_code=404, detail="Maç bulunamadı")
        return mac_verisini_zenginlestir(kayit)
    finally:
        db.close()


@app.get("/api/durum")
def sistem_durumu():
    return {
        "kalan_api_kota": KALAN_KOTA["deger"],
        "guncelleme_araligi_dakika": GUNCELLEME_ARALIGI_DAKIKA,
        "maks_mac_sayisi": MAKS_MAC_SAYISI,
    }
