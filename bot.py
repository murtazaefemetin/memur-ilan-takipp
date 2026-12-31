import os, json, requests, hashlib, re, html
from datetime import datetime, timedelta
from urllib.parse import urljoin
from bs4 import BeautifulSoup

GORULEN_DOSYA = "gorulenler.json"
ILANLAR_DOSYA = "ilanlar.json"
DURUM_DOSYA = "durum.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Accept-Language": "tr-TR,tr;q=0.9",
    "Accept": "application/json, text/plain, */*"
}

def rg_url(offset=0):
    d = datetime.now() - timedelta(days=offset)
    return f"https://www.resmigazete.gov.tr/eskiler/{d.year}/{d.month}/{d.year}{d.month:02d}{d.day:02d}.htm"

KAYNAKLAR = [
    ("ilan.gov.tr", "https://www.ilan.gov.tr/ilan/kategori/2/resmi-ilanlar", "ilan.gov.tr"),
    ("Resmi Gazete (Bugun)", rg_url(0), "resmigazete.gov.tr"),
    ("Resmi Gazete (Dun)", rg_url(1), "resmigazete.gov.tr"),
    ("Jandarma Duyurular", "https://www.jandarma.gov.tr/duyurular", "jandarma.gov.tr"),
    ("MSB Personel Temin", "https://personeltemin.msb.gov.tr/", "msb.gov.tr"),
    ("Sahil Guvenlik", "https://www.sg.gov.tr/", "sg.gov.tr"),
    ("ISKUR Duyurular", "https://www.iskur.gov.tr/kurumsal/bilgilendirme/duyurular/", "iskur.gov.tr"),
]

YASAKLI = [
    "gazetesi", "gazete", "haber", "manşet", "son dakika", "burç", "hava durumu",
    "maaş", "bordro", "ek gösterge", "emekli", "vergi", "zam", "indirim",
    "sınav soruları", "soru kitapçığı", "cevap anahtarı", "sonuçları", "formu",
    "toplu personel bildirim", "atama listesi", "yerleştirme sonuçları",
    "silah ruhsat", "ruhsat", "jasbis", "malul", "yaralanan", "terörle mücadele",
    "başvuru aşamaları", "başvuru süreci", "süreci hakkında", "geçici 20", "3713"
]

# İlan sayılması için metinde geçmesi gereken güçlü kelimeler
ALIM_KELIMELERI = [
    "alım", "alimi", "alımı", "alacak", "alınacak", "alınacaktır",
    "temini", "istihdam", "personel", "memur", "subay", "astsubay",
    "uzman erbaş", "uzman çavuş", "pilot", "tekniker", "teknisyen",
    "mühendis", "sözleşmeli", "kadro", "kontenjan"
]

def yukle(dosya, varsayilan):
    if os.path.exists(dosya):
        try:
            with open(dosya, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return varsayilan
    return varsayilan

def kaydet(dosya, veri):
    with open(dosya, "w", encoding="utf-8") as f:
        json.dump(veri, f, ensure_ascii=False, indent=2)

def temiz_metin(s):
    if not s:
        return ""
    s = html.unescape(s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s

def resmi_linki_mi(link):
    if not link:
        return False
    l = link.lower()
    if any(x in l for x in ["news.google", "gazete", "haber", "millet", "sözcü", "hürriyet", "mynet"]):
        return False
    return (".gov.tr" in l) or (".edu.tr" in l) or ("kariyerkapisi" in l) or ("iskur" in l)

def birim_bul(metin):
    m = metin.lower()
    if "işkur" in m or "iskur" in m or "4/c" in m or "sürekli işçi" in m:
        return "İŞKUR / Kamu İşçi Alımları"
    if "belediye" in m or "zabıta" in m or "itfaiye" in m or "yerel yönetim" in m:
        return "Belediyeler ve Yerel Yönetimler"
    if "üniversite" in m or "rektörlük" in m or "akademik" in m:
        return "Üniversiteler"
    if "msb" in m or "jandarma" in m or "sahil güvenlik" in m or "emniyet" in m or "askeri" in m or "subay" in m or "astsubay" in m or "uzman erbaş" in m or "pilot" in m:
        return "Askeri ve Güvenlik"
    if "sağlık" in m or "hastane" in m or "hemşire" in m or "tabip" in m:
        return "Sağlık Kuruluşları"
    if "kit" in m or "tcdd" in m or "botaş" in m or "tubitak" in m or "eüaş" in m or "ttk" in m or "dhmı" in m:
        return "KİT ve Bağlı Ortaklıklar"
    return "Bakanlık ve Kamu Kurumları"

def uygun_mu(baslik, link):
    m = (baslik or "").lower()
    if any(y in m for y in YASAKLI):
        return False
    if not any(k in m for k in ALIM_KELIMELERI):
        return False
    return resmi_linki_mi(link)

def html_ilanlari_cek(ad, url, alan_adi):
    ilanlar = []
    try:
        r = requests.get(url, headers=HEADERS, timeout=15)
        if r.status_code != 200:
            return [], r.status_code
        soup = BeautifulSoup(r.text, "html.parser")
        for a in soup.find_all("a", href=True):
            baslik = temiz_metin(a.get_text(" "))
            href = urljoin(url, a["href"].strip())
            if len(baslik) < 16 or not resmi_linki_mi(href):
                continue
            if not uygun_mu(baslik, href):
                continue
            ilan_id = hashlib.md5(href.encode("utf-8")).hexdigest()
            ilanlar.append({
                "id": ilan_id,
                "baslik": baslik[:160],
                "kurum": ad,
                "birim": birim_bul(baslik + " " + ad),
                "kaynak": alan_adi,
                "link": href,
                "basvuruUrl": href,
                "pdfUrl": href if href.lower().endswith(".pdf") else "",
                "ozet": f"{ad} resmi duyurusu. Şartlar ve belge için bağlantıyı açın.",
                "tarih": datetime.now().isoformat()
            })
        return ilanlar, 200
    except Exception as e:
        print(f"{ad} hata: {e}")
        return [], str(e)

def kariyer_kapisi_api_cek():
    endpoints = [
        ("https://api.kariyerkapisi.gov.tr/api/ilan/GetIseAlimPage", "POST"),
        ("https://api.kariyerkapisi.gov.tr/api/ilan/GetIseAlimList", "POST"),
        ("https://api.kariyerkapisi.gov.tr/api/ilan/GetIlanList", "POST"),
        ("https://api.kariyerkapisi.gov.tr/api/ilan/GetIseAlimPage", "GET"),
    ]
    payloadlar = [
        {"pageNumber": 1, "pageSize": 100},
        {"pageIndex": 1, "pageSize": 100},
        {"PageNumber": 1, "PageSize": 100},
        {"PageIndex": 1, "PageSize": 100},
        {"draw": 1, "start": 0, "length": 100},
        {"searchText": "", "page": 1, "pageSize": 100},
        {}
    ]
    api_headers = dict(HEADERS)
    api_headers.update({
        "Origin": "https://kariyerkapisi.cbiko.gov.tr",
        "Referer": "https://kariyerkapisi.cbiko.gov.tr/",
        "Content-Type": "application/json"
    })

    son_detay = ""
    for url, method in endpoints:
        for payload in payloadlar:
            try:
                if method == "POST":
                    r = requests.post(url, json=payload, headers=api_headers, timeout=15)
                else:
                    r = requests.get(url, headers=api_headers, timeout=15)
                if r.status_code != 200:
                    son_detay = f"{url} HTTP {r.status_code}"
                    continue
                try:
                    veri = r.json()
                except Exception:
                    son_detay = f"{url} JSON degil: {r.text[:200]}"
                    continue

                kayitlar = []
                def topla(obj):
                    if isinstance(obj, dict):
                        keys = {str(k).lower() for k in obj.keys()}
                        vals = " ".join(str(v).lower() for v in obj.values() if isinstance(v, (str, int)))
                        if any(x in keys for x in ["ilanid", "ilanadi", "ilanbaslik", "baslik", "title", "kurumadi", "kurum", "pozisyon", "unvan"]):
                            if any(t in vals for t in ["alım", "personel", "memur", "subay", "astsubay", "tekniker", "teknisyen", "mühendis", "sözleşmeli", "kadro", "temini", "ilan"]):
                                kayitlar.append(obj)
                        for v in obj.values():
                            topla(v)
                    elif isinstance(obj, list):
                        for v in obj:
                            topla(v)
                topla(veri)

                if not kayitlar:
                    son_detay = f"{url} 200 ama kayit yok. Ornek: {str(veri)[:200]}"
                    continue

                sonuc = []
                for k in kayitlar[:100]:
                    kl = {str(kk).lower(): vv for kk, vv in k.items()}
                    baslik = str(kl.get("ilanadi") or kl.get("ilanbaslik") or kl.get("baslik") or kl.get("title") or kl.get("unvan") or kl.get("pozisyon") or "").strip()
                    kurum = str(kl.get("kurumadi") or kl.get("kurum") or kl.get("kurumunvan") or "Kariyer Kapısı").strip()
                    ilan_id_raw = str(kl.get("ilanid") or kl.get("id") or baslik)
                    if not baslik:
                        continue
                    link = f"https://kariyerkapisi.cbiko.gov.tr/ilan/{ilan_id_raw}"
                    sonuc.append({
                        "id": hashlib.md5(link.encode("utf-8")).hexdigest(),
                        "baslik": baslik[:160],
                        "kurum": kurum,
                        "birim": birim_bul(kurum + " " + baslik),
                        "kaynak": "kariyerkapisi.cbiko.gov.tr",
                        "link": link,
                        "basvuruUrl": link,
                        "pdfUrl": "",
                        "ozet": f"Kariyer Kapısı resmi ilanı ({kurum}). Detay ve şartlar için bağlantıyı açın.",
                        "tarih": datetime.now().isoformat()
                    })
                return sonuc, 200, "OK"
            except Exception as e:
                son_detay = str(e)
                continue
    return [], 403, son_detay[:300]

def main():
    mevcut = yukle(ILANLAR_DOSYA, [])
    gorulen = set(yukle(GORULEN_DOSYA, []))
    ilanlar = []
    for i in mevcut:
        if i.get("link") and uygun_mu(i.get("baslik", ""), i.get("link", "")):
            ilanlar.append(i)
            gorulen.add(i["id"])

    durumlar = []
    yeni = 0

    kk_ilanlar, kk_kod, kk_detay = kariyer_kapisi_api_cek()
    durumlar.append({
        "ad": "Kariyer Kapisi API",
        "durum": "ok" if kk_kod == 200 else "hata",
        "kod": kk_kod,
        "detay": kk_detay,
        "sonTarama": datetime.now().isoformat()
    })
    for ilan in kk_ilanlar:
        if ilan["id"] not in gorulen:
            gorulen.add(ilan["id"])
            ilanlar.insert(0, ilan)
            yeni += 1

    for ad, url, alan_adi in KAYNAKLAR:
        bulunan, kod = html_ilanlari_cek(ad, url, alan_adi)
        durumlar.append({"ad": ad, "durum": "ok" if kod == 200 else "hata", "kod": kod, "sonTarama": datetime.now().isoformat()})
        for ilan in bulunan:
            if ilan["id"] not in gorulen:
                gorulen.add(ilan["id"])
                ilanlar.insert(0, ilan)
                yeni += 1

    kaydet(GORULEN_DOSYA, list(gorulen))
    kaydet(ILANLAR_DOSYA, ilanlar[:150])
    kaydet(DURUM_DOSYA, durumlar)
    print(f"Tarama bitti. Yeni ilan: {yeni}, Toplam: {len(ilanlar)}")

if __name__ == "__main__":
    main()
