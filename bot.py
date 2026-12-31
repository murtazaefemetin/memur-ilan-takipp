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

def tr_lower(s):
    if not s:
        return ""
    s = s.replace("İ", "i").replace("I", "i").replace("ı", "i")
    s = s.replace("Ş", "s").replace("ş", "s").replace("Ğ", "g").replace("ğ", "g")
    s = s.replace("Ü", "u").replace("ü", "u").replace("Ö", "o").replace("ö", "o")
    s = s.replace("Ç", "c").replace("ç", "c")
    return s.lower()

def rg_url(offset=0):
    d = datetime.now() - timedelta(days=offset)
    return f"https://www.resmigazete.gov.tr/eskiler/{d.year}/{d.month}/{d.year}{d.month:02d}{d.day:02d}.htm"

KAYNAKLAR = [
    ("Kariyer Kapisi (RSS)", "https://kariyerkapisi.gov.tr/rss", "kariyerkapisi.gov.tr"),
    ("Kamu Ilanlari SBB", "https://kamuilan.sbb.gov.tr/", "kamuilan.sbb.gov.tr"),
    ("ISKUR", "https://www.iskur.gov.tr/", "iskur.gov.tr"),
    ("CSB Yerel Yonetimler", "https://yerelyonetimler.csb.gov.tr/duyurular", "yerelyonetimler.csb.gov.tr"),
    ("Jandarma Duyurular", "https://www.jandarma.gov.tr/duyurular", "jandarma.gov.tr"),
    ("MSB Personel Temin", "https://personeltemin.msb.gov.tr/", "msb.gov.tr"),
    ("Sahil Guvenlik", "https://www.sg.gov.tr/", "sg.gov.tr"),
    ("Resmi Gazete (Bugun)", rg_url(0), "resmigazete.gov.tr"),
    ("Resmi Gazete (Dun)", rg_url(1), "resmigazete.gov.tr"),
    ("ilan.gov.tr", "https://www.ilan.gov.tr/ilan/kategori/2/resmi-ilanlar", "ilan.gov.tr"),
    ("Kadro Atlasi", "https://kadroatlasi.com.tr/ilan", "kadroatlasi.com.tr"),
]

YASAKLI = [
    "gazetesi", "gazete", "haber", "manset", "son dakika", "burc", "hava durumu",
    "maas", "bordro", "ek gosterge", "emekli", "vergi", "zam", "indirim",
    "sinav sorulari", "soru kitapcigi", "cevap anahtari", "sinav sonuclari",
    "sonuclari", "sonuc belgesi", "formu", "toplu personel bildirim",
    "atama listesi", "yerlestirme sonuclari", "silah ruhsat", "ruhsat",
    "jasbis", "malul", "yaralanan", "terorle mucadele", "basvuru asamalari",
    "basvuru sureci", "gecici 20", "3713",
    "ihale", "ihalesi", "zeyilname", "sartname", "teklif", "dns", "guvenlik cozumu",
    "ozel istihdam burolari", "yonetmelik", "genelge", "kurul karari", "mevzuat",
    "kamu memur alim", "kurum disi kamu isci alim", "populer kurum disi"
]

TAM_YASAKLI_BASLIKLAR = {
    "personel temini", "kamu memur alimi", "kamu memur alimi ilanlari",
    "is ilanlari", "duyurular", "ilanlar"
}

ALIM_KELIMELERI = [
    "alim", "alimi", "temini", "personel", "memur", "subay", "astsubay",
    "uzman erbas", "uzman cavus", "pilot", "tekniker", "teknisyen", "muhendis",
    "sozlesmeli", "kadro", "kontenjan", "basvuru kilavuzu", "istihdam",
    "devlet memuru", "aciktan", "kariyer"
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
    l = tr_lower(link)
    if any(x in l for x in ["news.google", "gazete", "haber", "millet", "sozcu", "hurriyet", "mynet"]):
        return False
    return (".gov.tr" in l) or (".edu.tr" in l) or ("kariyerkapisi" in l) or ("iskur" in l) or ("kadroatlasi" in l)

def birim_bul(metin):
    m = tr_lower(metin)
    if "iskur" in m or "4/c" in m or "surekli isci" in m or "toplum yararina" in m:
        return "İŞKUR / Kamu İşçi Alımları"
    if "belediye" in m or "zabita" in m or "itfaiye" in m or "yerel yonetim" in m:
        return "Belediyeler ve Yerel Yönetimler"
    if "universite" in m or "rektorluk" in m or "akademik" in m:
        return "Üniversiteler"
    if ("msb" in m or "jandarma" in m or "sahil guvenlik" in m or "emniyet" in m
        or "askeri" in m or "subay" in m or "astsubay" in m or "uzman erbas" in m or "pilot" in m):
        return "Askeri ve Güvenlik"
    if "saglik" in m or "hastane" in m or "hemsire" in m or "tabip" in m:
        return "Sağlık Kuruluşları"
    if "kit" in m or "tcdd" in m or "botas" in m or "tubitak" in m or "euas" in m or "ttk" in m or "dhmi" in m:
        return "KİT ve Bağlı Ortaklıklar"
    return "Bakanlık ve Kamu Kurumları"

def uygun_mu(baslik, link):
    b = tr_lower(baslik)
    if b in TAM_YASAKLI_BASLIKLAR:
        return False
    if any(y in b for y in YASAKLI):
        return False
    if not any(k in b for k in ALIM_KELIMELERI):
        return False
    return resmi_linki_mi(link)

def rss_ilanlari_cek(ad, url, alan_adi):
    ilanlar = []
    try:
        r = requests.get(url, headers=HEADERS, timeout=15)
        if r.status_code != 200:
            return [], r.status_code
        soup = BeautifulSoup(r.content, "xml")
        for item in soup.find_all("item")[:50]:
            baslik = temiz_metin(item.title.get_text() if item.title else "")
            href = item.link.get_text().strip() if item.link else ""
            if not href:
                continue
            if not resmi_linki_mi(href):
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
                "pdfUrl": "",
                "ozet": f"{ad} resmi duyurusu (RSS). Şartlar için bağlantıyı açın.",
                "tarih": datetime.now().isoformat()
            })
        return ilanlar, 200
    except Exception as e:
        print(f"{ad} RSS hata: {e}")
        return [], str(e)

def html_ilanlari_cek(ad, url, alan_adi):
    ilanlar = []
    try:
        r = requests.get(url, headers=HEADERS, timeout=12)
        if r.status_code != 200:
            return [], r.status_code
        soup = BeautifulSoup(r.text, "html.parser")
        adaylar = []
        for a in soup.find_all("a", href=True):
            baslik = temiz_metin(a.get_text(" "))
            href = urljoin(url, a["href"].strip())
            adaylar.append((baslik, href))

        if "resmigazete.gov.tr" in alan_adi:
            altlar = []
            for b, h in adaylar:
                bl, hl = tr_lower(b), tr_lower(h)
                if ("ilan" in bl or "ilan" in hl) and h not in altlar and (h.endswith(".htm") or h.endswith(".pdf")):
                    if h != url:
                        altlar.append(h)
            for alt in altlar[:6]:
                try:
                    r2 = requests.get(alt, headers=HEADERS, timeout=12)
                    if r2.status_code == 200:
                        s2 = BeautifulSoup(r2.text, "html.parser")
                        for a2 in s2.find_all("a", href=True):
                            adaylar.append((temiz_metin(a2.get_text(" ")), urljoin(alt, a2["href"].strip())))
                except Exception:
                    pass

        if "ilan.gov.tr" in alan_adi:
            for m in re.finditer(r'https?://www\.ilan\.gov\.tr/ilan/[^\s"\'<>]+', r.text):
                h = m.group(0)
                slug = h.rstrip("/").split("/")[-1].replace("-", " ")
                adaylar.append((slug[:120], h))

        for baslik, href in adaylar:
            if len(baslik) < 12 or not resmi_linki_mi(href):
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

def main():
    mevcut = yukle(ILANLAR_DOSYA, [])
    gorulen = set(yukle(GORULEN_DOSYA, []))
    ilanlar = []
    for i in mevcut:
        b = i.get("baslik", "")
        l = i.get("link", "")
        if uygun_mu(b, l):
            i["birim"] = birim_bul(b + " " + i.get("kurum", ""))
            ilanlar.append(i)
            gorulen.add(i["id"])

    durumlar = []
    yeni = 0

    for ad, url, alan_adi in KAYNAKLAR:
        if "rss" in ad.lower():
            bulunan, kod = rss_ilanlari_cek(ad, url, alan_adi)
        else:
            bulunan, kod = html_ilanlari_cek(ad, url, alan_adi)

        durumlar.append({
            "ad": ad,
            "durum": "ok" if kod == 200 else "hata",
            "kod": kod,
            "sonTarama": datetime.now().isoformat()
        })
        for ilan in bulunan:
            if ilan["id"] not in gorulen:
                gorulen.add(ilan["id"])
                ilanlar.insert(0, ilan)
                yeni += 1

    kaydet(GORULEN_DOSYA, list(gorulen))
    kaydet(ILANLAR_DOSYA, ilanlar[:200])
    kaydet(DURUM_DOSYA, durumlar)
    print(f"Tarama bitti. Yeni ilan: {yeni}, Toplam: {len(ilanlar)}")

if __name__ == "__main__":
    main()
