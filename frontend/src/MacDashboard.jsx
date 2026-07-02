/*
React Dashboard - Backend'e Polling ile Bağlanan Frontend
=============================================================
backend_canli_oranlar.py'nin sunduğu /api/oranlar/guncel
endpoint'ini her 30 saniyede bir sorgular ve gösterir.

Kurulum:
npm install (proje zaten React ise ek paket gerekmez)

Kullanım:
<MacDashboard apiUrl="http://localhost:8000" />
*/

import { useState, useEffect, useCallback } from "react";

const POLLING_ARALIGI_MS = 30000; // 30 saniye

export default function MacDashboard({ apiUrl = "http://localhost:8000" }) {
  const [veri, setVeri] = useState(null);
  const [hata, setHata] = useState(null);
  const [yukleniyor, setYukleniyor] = useState(true);
  const [sonGuncelleme, setSonGuncelleme] = useState(null);

  const veriCek = useCallback(async () => {
    try {
      const res = await fetch(`${apiUrl}/api/oranlar/guncel`);
      if (!res.ok) {
        throw new Error(`Sunucu hatası: ${res.status}`);
      }
      const json = await res.json();
      setVeri(json);
      setHata(null);
      setSonGuncelleme(new Date());
    } catch (err) {
      // Hata durumunda eski veriyi ekranda tutuyoruz, sessizce boş göstermiyoruz
      setHata(err.message);
    } finally {
      setYukleniyor(false);
    }
  }, [apiUrl]);

  useEffect(() => {
    veriCek(); // İlk yüklemede hemen çek
    const interval = setInterval(veriCek, POLLING_ARALIGI_MS);
    return () => clearInterval(interval);
  }, [veriCek]);

  if (yukleniyor) {
    return <DurumMesaji tip="yukleniyor" />;
  }

  if (hata && !veri) {
    return <DurumMesaji tip="hata" mesaj={hata} />;
  }

  return (
    <div style={{ maxWidth: 720, margin: "0 auto", padding: "1rem" }}>
      <UstBilgi
        kalanKota={veri?.kalan_api_kota}
        sonGuncelleme={sonGuncelleme}
        hata={hata}
        aktifPazarlar={veri?.aktif_pazarlar}
      />

      <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        {veri?.maclar?.length === 0 && (
          <p style={{ color: "#888", textAlign: "center", padding: "2rem 0" }}>
            Şu anda gösterilecek maç bulunmuyor.
          </p>
        )}
        {veri?.maclar?.map((mac) => (
          <MacKarti key={mac.mac_id} mac={mac} />
        ))}
      </div>
    </div>
  );
}

function UstBilgi({ kalanKota, sonGuncelleme, hata, aktifPazarlar }) {
  return (
    <div
      style={{
        display: "flex",
        justifyContent: "space-between",
        alignItems: "center",
        marginBottom: "1rem",
        fontSize: 13,
        color: "#666",
      }}
    >
      <span>
        {sonGuncelleme
          ? `Son güncelleme: ${sonGuncelleme.toLocaleTimeString("tr-TR")}`
          : "Güncelleniyor..."}
        {hata && (
          <span style={{ color: "#c0392b", marginLeft: 8 }}>
            (bağlantı sorunu, eski veri gösteriliyor)
          </span>
        )}
      </span>
      <span>
        {aktifPazarlar?.length > 0 && (
          <span style={{ marginRight: 12 }}>
            pazarlar: {aktifPazarlar.join(", ")}
          </span>
        )}
        {kalanKota !== null && kalanKota !== undefined && `kota: ${kalanKota}`}
      </span>
    </div>
  );
}

function DurumMesaji({ tip, mesaj }) {
  const metin =
    tip === "yukleniyor"
      ? "Veriler yükleniyor..."
      : `Veri alınamadı: ${mesaj}`;
  return (
    <div style={{ textAlign: "center", padding: "3rem 1rem", color: "#666" }}>
      {metin}
    </div>
  );
}

function MacKarti({ mac }) {
  const { ev_takim, deplasman_takim, lig, baslangic_zamani, oranlar, model_olasiliklari, value } = mac;

  // En yüksek pozitif value'yu bul (varsa) - kartı öne çıkarmak için
  const gecerliValuelar = Object.values(value || {}).filter((v) => v !== null && v !== undefined);
  const enIyiValue = gecerliValuelar.length ? Math.max(...gecerliValuelar) : null;
  const valueliMi = enIyiValue !== null && enIyiValue > 0;

  return (
    <div
      style={{
        border: valueliMi ? "2px solid #27ae60" : "0.5px solid #ddd",
        borderRadius: 12,
        padding: "1rem 1.25rem",
        background: "#fff",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
        <span style={{ fontWeight: 500 }}>
          {ev_takim} <span style={{ color: "#999", fontWeight: 400 }}>vs</span> {deplasman_takim}
        </span>
        {valueliMi && (
          <span
            style={{
              fontSize: 12,
              padding: "2px 8px",
              borderRadius: 6,
              background: "#eafaf1",
              color: "#1e8449",
            }}
          >
            değerli bahis
          </span>
        )}
      </div>

      {(lig || baslangic_zamani) && (
        <div style={{ fontSize: 12, color: "#999", marginBottom: 10 }}>
          {lig}
          {lig && baslangic_zamani && " · "}
          {baslangic_zamani && new Date(baslangic_zamani).toLocaleString("tr-TR")}
        </div>
      )}

      <OranKarsilastirma oranlar={oranlar} modelOlasiliklari={model_olasiliklari} value={value} />
    </div>
  );
}

function OranKarsilastirma({ oranlar, modelOlasiliklari, value }) {
  const tumSatirlar = [
    { etiket: "MS 1", oran: oranlar.ms_1, model: modelOlasiliklari.ms_1, value: value.ms_1 },
    { etiket: "MS X", oran: oranlar.ms_x, model: modelOlasiliklari.ms_x, value: value.ms_x },
    { etiket: "MS 2", oran: oranlar.ms_2, model: modelOlasiliklari.ms_2, value: value.ms_2 },
    { etiket: "Üst 2.5", oran: oranlar.ust_2_5, model: modelOlasiliklari.ust_2_5, value: value.ust_2_5 },
    { etiket: "KG Var", oran: oranlar.kg_var, model: modelOlasiliklari.kg_var, value: value.kg_var },
  ];

  // Aboneliğinde olmayan pazarlar için hem oran hem model boş gelir; onları gösterme
  const satirlar = tumSatirlar.filter(
    (s) => (s.oran !== null && s.oran !== undefined) || (s.model !== null && s.model !== undefined)
  );

  if (satirlar.length === 0) {
    return (
      <p style={{ fontSize: 13, color: "#999", margin: 0 }}>
        Bu maç için veri bulunamadı.
      </p>
    );
  }

  return (
    <table style={{ width: "100%", fontSize: 13, borderCollapse: "collapse" }}>
      <thead>
        <tr style={{ color: "#999", textAlign: "left" }}>
          <th style={{ fontWeight: 400, padding: "4px 0" }}>Pazar</th>
          <th style={{ fontWeight: 400, padding: "4px 0" }}>Piyasa oranı</th>
          <th style={{ fontWeight: 400, padding: "4px 0" }}>Model olasılığı</th>
          <th style={{ fontWeight: 400, padding: "4px 0" }}>Fark</th>
        </tr>
      </thead>
      <tbody>
        {satirlar.map((s) => (
          <tr key={s.etiket}>
            <td style={{ padding: "4px 0" }}>{s.etiket}</td>
            <td style={{ padding: "4px 0" }}>{s.oran?.toFixed(2) ?? "-"}</td>
            <td style={{ padding: "4px 0" }}>{s.model !== null ? `%${s.model}` : "-"}</td>
            <td
              style={{
                padding: "4px 0",
                color: s.value > 0 ? "#1e8449" : s.value < 0 ? "#c0392b" : "#999",
                fontWeight: 500,
              }}
            >
              {s.value !== null && s.value !== undefined ? `${s.value > 0 ? "+" : ""}${s.value}` : "-"}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
