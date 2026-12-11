#!/usr/bin/python3
"""Kartın 3 boyutlu görünümü için sahne verisini üretir.

    /usr/bin/python3 -I sahne.py <kart.kicad_pcb> <3B model klasörü> <ara klasör> <çıktı.html> <başlık>

Ara klasöre şunları yazar:
    sahne.json   kart ölçüsü, delikler, parça yerleşimi ve parça modelleri (üçgen ağları)
    ust.png      üst yüzün rengi   (lehim maskesi, bakır, kalaylı pedler, serigrafi; delikler saydam)
    alt.png      alt yüzün rengi
    ust_y.png    üst yüzün yüzey haritası (R: yükseklik, G: pürüzlülük, B: metallik)
    alt_y.png    alt yüzün yüzey haritası
ve bunları goruntuleyici.js ile birlikte tek bir HTML dosyasına gömer. HTML dosyası kendi
başına çalışır: başka dosyaya, kitaplığa ya da internet bağlantısına gerek duymaz.

Parça modelleri KiCad'in kendi 3B kitaplığından (kicad-packages3d, .wrl) okunur. Kitaplık
depoya konmaz; klasörü ikinci parametre olarak verilir. Kitaplıkta modeli bulunmayan parçalar
için aşağıdaki YERINE ve ELLE tablolarına bakılır; hiçbirinde yoksa parça çizilmez ve
adı "eksik" listesine yazılır.

Dokular KiCad'in katman çizimlerinden (kicad-cli pdf) üretilir; yani pedler, yollar, bakır
alanlar ve serigrafi üretim dosyalarındakiyle aynıdır. Renkler (yeşil maske, kalaylı ped,
beyaz serigrafi) üretimde seçilen seçeneğe göre değişir; burada en yaygın olanı çizilir.
"""
import base64
import json
import math
import os
import re
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import pcbnew

PXMM = 25                      # doku çözünürlüğü, piksel/mm
WRL_BIRIM = 2.54               # KiCad .wrl modellerinde 1 birim = 0,1 inç

# Kitaplıkta bulunmayan modelin yerine kullanılacak, gövdesi aynı olan model
YERINE = {
    "Package_SO.3dshapes/SOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.95x4.9mm_Mask2.71x3.4mm":
        "Package_SO.3dshapes/SOIC-8_3.9x4.9mm_P1.27mm",
}

# Yüzey renkleri (doğrusal olmayan sRGB, 0-255)
RENK = {
    "maske":       (10, 74, 38),      # lehim maskesi, altında bakır yok
    "maske_bakir": (24, 112, 54),     # lehim maskesi, altında bakır var
    "kalay":       (206, 206, 200),   # maskesi açık bakır (HASL / kalay kaplama)
    "fr4":         (176, 158, 104),   # maskesi açık, bakırsız yüzey
    "serigrafi":   (236, 236, 228),
    "delik":       (22, 30, 22),
}


def mm(v):
    return pcbnew.ToMM(v)


# ---------------------------------------------------------------- parça modelleri

def wrl_oku(yol):
    """KiCad .wrl dosyasını okur: {malzeme adı: özellikler}, [(malzeme, noktalar, üçgenler)]"""
    with open(yol, encoding="utf-8", errors="replace") as f:
        metin = f.read()
    malz = {}
    for m in re.finditer(r"material\s+DEF\s+(\S+)\s+Material\s*\{([^}]*)\}", metin):
        oz = {}
        for ad, deger in re.findall(r"(\w+)\s+([-\d.eE ]+)", m.group(2)):
            oz[ad] = [float(x) for x in deger.split()]
        malz[m.group(1)] = oz
    sekil = []
    desen = re.compile(
        r"coordIndex\s*\[([^\]]*)\]\s*coord\s+Coordinate\s*\{\s*point\s*\[([^\]]*)\]"
        r"\s*\}\s*\}\s*appearance\s+Appearance\s*\{\s*material\s+USE\s+(\S+)\s*\}")
    for m in desen.finditer(metin):
        ind = [int(x) for x in m.group(1).replace(",", " ").split()]
        nok = np.array([float(x) for x in m.group(2).replace(",", " ").split()],
                       dtype=np.float64).reshape(-1, 3) * WRL_BIRIM
        ucgen, cokgen = [], []
        for i in ind + [-1]:
            if i < 0:
                for k in range(1, len(cokgen) - 1):
                    ucgen.append((cokgen[0], cokgen[k], cokgen[k + 1]))
                cokgen = []
            else:
                cokgen.append(i)
        if ucgen:
            sekil.append((m.group(3), nok, np.array(ucgen, dtype=np.int64)))
    return malz, sekil


def kutu(x0, y0, z0, x1, y1, z1):
    """Eksenlere paralel kutu: noktalar ve üçgenler"""
    n = np.array([[x, y, z] for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)], dtype=np.float64)
    u = np.array([[0, 2, 1], [1, 2, 3], [4, 5, 6], [5, 7, 6], [0, 1, 4], [1, 5, 4],
                  [2, 6, 3], [3, 6, 7], [0, 4, 2], [2, 4, 6], [1, 3, 5], [3, 7, 5]], dtype=np.int64)
    return n, u


def sigorta_yuvasi():
    """ATO bıçak sigorta yuvası ve takılı 20 A sigorta. Kitaplıkta modeli yok; ayak izinin
    gövde çerçevesinden (5,9 x 19,9 mm) ve standart ATO sigorta ölçülerinden elle çizildi.
    Ayak izi koordinatlarında: 1 numaralı ayak (0,0), 2 numaralı ayak (9,2 , 0)."""
    malz = {
        "YUVA": {"diffuseColor": [0.06, 0.06, 0.065], "shininess": [0.25]},
        "SIGORTA": {"diffuseColor": [0.93, 0.78, 0.10], "shininess": [0.6], "transparency": [0.25]},
        "BICAK": {"diffuseColor": [0.80, 0.80, 0.78], "shininess": [0.8], "metal": [1.0]},
    }
    s = []
    # yuva: dış gövde, ortasında sigorta yarığı (dört duvar + taban)
    x0, x1, y0, y1, h = -5.35, 14.55, -4.15, 1.75, 8.0
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    d = 0.9                                   # duvar kalınlığı
    s.append(("YUVA", *kutu(x0, y0, 0.0, x1, y1, 2.0)))
    s.append(("YUVA", *kutu(x0, y0, 2.0, x1, y0 + d, h)))
    s.append(("YUVA", *kutu(x0, y1 - d, 2.0, x1, y1, h)))
    s.append(("YUVA", *kutu(x0, y0 + d, 2.0, x0 + d, y1 - d, h)))
    s.append(("YUVA", *kutu(x1 - d, y0 + d, 2.0, x1, y1 - d, h)))
    # sigorta gövdesi 19,1 x 5,1 mm; yuvadan 9 mm kadar taşar
    s.append(("SIGORTA", *kutu(cx - 9.0, cy - 1.9, 4.0, cx + 9.0, cy + 1.9, 15.5)))
    s.append(("SIGORTA", *kutu(cx - 9.55, cy - 2.55, 13.5, cx + 9.55, cy + 2.55, 17.0)))
    for bx in (cx - 5.0, cx + 5.0):           # bıçaklar ve üstteki ölçüm noktaları
        s.append(("BICAK", *kutu(bx - 2.6, cy - 0.33, 2.0, bx + 2.6, cy + 0.33, 14.0)))
        s.append(("BICAK", *kutu(bx - 0.8, cy - 0.35, 17.0, bx + 0.8, cy + 0.35, 17.15)))
    for px in (0.0, 9.2):                     # lehim ayakları (kartın altına çıkar)
        s.append(("BICAK", *kutu(px - 0.6, -0.25, -3.2, px + 0.6, 0.25, 0.0)))
    return malz, s


def silindir_x(x0, x1, cy, cz, r, n=28):
    """Ekseni x yönünde olan silindir (iki ucu kapalı): noktalar ve üçgenler"""
    nok, ucg = [], []
    for x in (x0, x1):
        for k in range(n):
            a = 2 * math.pi * k / n
            nok.append([x, cy + r * math.cos(a), cz + r * math.sin(a)])
    nok += [[x0, cy, cz], [x1, cy, cz]]
    for k in range(n):
        k2 = (k + 1) % n
        ucg += [[k, k2, n + k], [k2, n + k2, n + k], [2 * n, k2, k], [2 * n + 1, n + k, n + k2]]
    return np.array(nok, dtype=np.float64), np.array(ucg, dtype=np.int64)


def tup_sigorta():
    """6,3 x 32 mm seramik tüp sigorta ve iki kart klipsi. Kitaplıkta modeli yok; ayak izinden ve standart
    sigorta ölçülerinden elle çizildi. Ayak izi koordinatlarında ayaklar x = 0 / 7,62 / 26,59 / 34,21 mm'de."""
    malz = {
        "SERAMIK": {"diffuseColor": [0.93, 0.91, 0.86], "shininess": [0.35]},
        "KAPAK": {"diffuseColor": [0.82, 0.82, 0.80], "shininess": [0.85], "metal": [1.0]},
        "KLIPS": {"diffuseColor": [0.74, 0.74, 0.72], "shininess": [0.7], "metal": [1.0]},
    }
    s = []
    cx, cz, r = 17.105, 4.3, 3.175
    s.append(("SERAMIK", *silindir_x(cx - 10.0, cx + 10.0, 0.0, cz, r - 0.15)))
    for x0, x1 in ((cx - 16.0, cx - 10.0), (cx + 10.0, cx + 16.0)):
        s.append(("KAPAK", *silindir_x(x0, x1, 0.0, cz, r)))
    for x0, x1 in ((-1.1, 8.7), (25.5, 35.3)):            # klips: taban + iki yay duvarı
        s.append(("KLIPS", *kutu(x0, -3.9, 0.0, x1, 3.9, 0.5)))
        s.append(("KLIPS", *kutu(x0, -3.9, 0.5, x1, -3.35, 7.4)))
        s.append(("KLIPS", *kutu(x0, 3.35, 0.5, x1, 3.9, 7.4)))
    for px in (0.0, 7.62, 26.59, 34.21):                  # lehim ayakları (kartın altına çıkar)
        s.append(("KLIPS", *kutu(px - 0.8, -0.3, -3.0, px + 0.8, 0.3, 0.0)))
    return malz, s


def yatay_direnc():
    """Yatay takılan 7 W tel sargılı direnç (Vishay AC07: çap 7,5 mm, boy 26 mm), büküm bacaklı: gövde ekseni karttan
    8 mm yukarıda durur (Vishay 28730, sayfa 10). Kitaplıkta modeli yok; ayak izinden ve üretici ölçülerinden elle
    çizildi. Ayak izi koordinatlarında ayaklar x = 0 ve x = 33 mm'de."""
    malz = {
        "GOVDE": {"diffuseColor": [0.60, 0.64, 0.58], "shininess": [0.2]},
        "TEL": {"diffuseColor": [0.80, 0.80, 0.78], "shininess": [0.8], "metal": [1.0]},
    }
    s = []
    z = 8.0
    s.append(("GOVDE", *silindir_x(3.5, 29.5, 0.0, z, 3.75)))
    for x0, x1 in ((3.0, 3.5), (29.5, 30.0)):                                # uç kapakları (kaplamanın inceldiği yer)
        s.append(("GOVDE", *silindir_x(x0, x1, 0.0, z, 2.6)))
    for px, x0, x1 in ((0.0, 0.0, 3.0), (33.0, 30.0, 33.0)):
        s.append(("TEL", *kutu(px - 0.4, -0.4, -3.0, px + 0.4, 0.4, z + 0.4)))  # ayak
        s.append(("TEL", *kutu(x0, -0.4, z - 0.4, x1, 0.4, z + 0.4)))           # gövdeye giden yatay parça
    return malz, s


def smd_govde(en, boy, yukseklik, nokta=None):
    """Bacaksız (QFN benzeri) kılıf: siyah gövde, üstünde 1 numaralı bacağı gösteren nokta. Ölçüler mm."""
    def uret():
        malz = {
            "GOVDE": {"diffuseColor": [0.10, 0.10, 0.11], "shininess": [0.3]},
            "NOKTA": {"diffuseColor": [0.75, 0.75, 0.75], "shininess": [0.2]},
        }
        s = [("GOVDE", *kutu(-en / 2, -boy / 2, 0.02, en / 2, boy / 2, yukseklik))]
        if nokta:
            x, y = nokta
            s.append(("NOKTA", *kutu(x - 0.2, y - 0.2, yukseklik, x + 0.2, y + 0.2, yukseklik + 0.02)))
        return malz, s
    return uret


ELLE = {"Fuse.3dshapes/Fuseholder_Blade_ATO_Littelfuse_Pudenz_2_Pin": sigorta_yuvasi,
        # TI WQFN-36 (REE) 4 x 5 x 0,8 mm ve 5 x 6 x 1 mm güç MOSFET'i: kitaplıkta modelleri yok, gövde kutusu çizilir
        "bldc_surucu.3dshapes/WQFN-36-1EP_4x5mm_P0.4mm_EP2.7x3.7mm_TI-REE": smd_govde(4.0, 5.0, 0.8, (-1.4, 1.9)),
        "Package_TO_SOT_SMD.3dshapes/TDSON-8-1": smd_govde(6.0, 5.0, 1.0, (-2.3, 1.9)),
        "bldc_surucu.3dshapes/R_Vishay_AC07_Yatay_P33.0mm": yatay_direnc,
        "Fuse.3dshapes/Fuseholder_Clip-6.3x32mm_Littelfuse_122_Inline_P34.21x7.62mm_D2.54mm_Horizontal": tup_sigorta}


def b64(dizi, tip):
    return base64.b64encode(np.ascontiguousarray(dizi, dtype=tip).tobytes()).decode("ascii")


def normal_hesapla(nok, ucg, kirisim=0.5):
    """Köşe normalleri: aynı noktayı paylaşan ve aralarındaki açı 'kirisim' radyandan küçük
    olan yüzlerin normalleri birleştirilir (yuvarlak yüzeyler pürüzsüz, kenarlar keskin).
    Döndürür: (üçgen sayısı x 3 x 3) noktalar ve normaller."""
    p = nok[ucg]                                              # (m, 3, 3)
    fn = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])       # alanla ağırlıklı yüz normali
    boy = np.linalg.norm(fn, axis=1)
    iyi = boy > 1e-12
    p, fn, boy, ucg = p[iyi], fn[iyi], boy[iyi], ucg[iyi]
    fnu = fn / boy[:, None]
    _, kimlik = np.unique(np.round(nok, 4), axis=0, return_inverse=True)
    kose_v = kimlik.reshape(-1)[ucg].reshape(-1)              # her köşenin kaynaklı nokta numarası
    kose_f = np.repeat(np.arange(len(ucg)), 3)
    sira = np.argsort(kose_v, kind="stable")
    sinir = np.flatnonzero(np.diff(kose_v[sira])) + 1
    nor = np.zeros((len(ucg) * 3, 3))
    esik = np.cos(kirisim)
    for grup in np.split(sira, sinir):
        f = kose_f[grup]
        yakin = fnu[f] @ fnu[f].T >= esik                     # (k, k)
        nor[grup] = yakin @ fn[f]
    nor /= np.maximum(np.linalg.norm(nor, axis=1), 1e-12)[:, None]
    return p, nor.reshape(-1, 3, 3)


def model_paketle(malz, sekil):
    """Aynı malzemeli şekilleri tek ağda birleştirir, normalleri hesaplar"""
    grup = {}
    for ad, nok, ucg in sekil:
        g = grup.setdefault(ad, {"n": [], "u": [], "say": 0})
        g["n"].append(nok)
        g["u"].append(ucg + g["say"])
        g["say"] += len(nok)
    ag = []
    for ad, g in grup.items():
        p, nor = normal_hesapla(np.concatenate(g["n"]), np.concatenate(g["u"]))
        ag.append({"malzeme": ad, "nokta": b64(p, "<f4"), "normal": b64(np.round(nor * 127), "i1"),
                   "ucgen_say": int(len(p))})
    kullanilan = {a["malzeme"] for a in ag}
    return {"ag": ag}, {k: v for k, v in malz.items() if k in kullanilan}


# ---------------------------------------------------------------- kart dokuları

def katman_ciz(pcb, katman, gecici, w, h):
    """Bir katmanı siyah-beyaz çizdirir; 0..1 arası kapsama dizisi döndürür (1 = dolu)"""
    pdf = os.path.join(gecici, katman.replace(".", "_") + ".pdf")
    subprocess.run(["kicad-cli", "pcb", "export", "pdf", "--black-and-white", "--drill-shape-opt", "0",
                    "-l", katman, "-o", pdf, pcb], check=True, capture_output=True)
    kok = pdf[:-4]
    subprocess.run(["pdftoppm", "-r", str(PXMM * 25.4), "-x", "0", "-y", "0", "-W", str(w), "-H", str(h),
                    "-gray", "-singlefile", pdf, kok], check=True, capture_output=True)
    return 1.0 - np.asarray(Image.open(kok + ".pgm"), dtype=np.float32) / 255.0


def doku_uret(pcb, yuz, W, H, vialar, delikler, gecici, cikti, ad):
    w, h = round(W * PXMM), round(H * PXMM)
    bakir = katman_ciz(pcb, yuz + ".Cu", gecici, w, h)
    acik = katman_ciz(pcb, yuz + ".Mask", gecici, w, h)
    seri = katman_ciz(pcb, yuz + ".SilkS", gecici, w, h) * (1.0 - acik)

    def r(adi):
        return np.array(RENK[adi], dtype=np.float32)

    def kar(a, b, t):
        return a + (b - a) * t[..., None]

    renk = kar(np.broadcast_to(r("maske"), (h, w, 3)), r("maske_bakir"), bakir)
    renk = kar(renk, kar(np.broadcast_to(r("fr4"), (h, w, 3)), r("kalay"), bakir), acik)
    renk = kar(renk, r("serigrafi"), seri)

    metal = bakir * acik
    puruz = 0.38 + 0.42 * seri + 0.10 * acik * (1 - bakir) - 0.06 * metal
    # yükseklik: bakır maskenin altında kabarık durur; ped üstündeki maske boşluğu çukurdur
    yuk = 0.35 + 0.45 * bakir - 0.25 * acik + 0.12 * seri
    yuk_g = Image.fromarray(np.uint8(np.clip(yuk, 0, 1) * 255)).filter(ImageFilter.GaussianBlur(0.8))

    g_renk = Image.fromarray(np.uint8(np.clip(renk, 0, 255)))
    g_y = Image.merge("RGB", (yuk_g, Image.fromarray(np.uint8(np.clip(puruz, 0, 1) * 255)),
                              Image.fromarray(np.uint8(np.clip(metal, 0, 1) * 255))))
    # geçiş (via) delikleri dokuya çizilir; daha büyük delikler gerçek deliktir
    c1, c2 = ImageDraw.Draw(g_renk), ImageDraw.Draw(g_y)
    for x, y, cap in vialar:
        kutu_px = [(x - cap / 2) * PXMM, (y - cap / 2) * PXMM, (x + cap / 2) * PXMM, (y + cap / 2) * PXMM]
        c1.ellipse(kutu_px, fill=RENK["delik"])
        c2.ellipse(kutu_px, fill=(0, 230, 0))
    # ayak ve montaj delikleri: 4 kat büyük çizilip küçültülür (kenarı yumuşak olsun diye)
    saydam = Image.new("L", (w * 2, h * 2), 255)
    c3 = ImageDraw.Draw(saydam)
    for d in delikler:
        r_ = d["cap"] / 2
        c3.ellipse([(d["x"] - r_) * PXMM * 2, (d["y"] - r_) * PXMM * 2,
                    (d["x"] + r_) * PXMM * 2, (d["y"] + r_) * PXMM * 2], fill=0)
    g_renk.putalpha(saydam.resize((w, h), Image.LANCZOS))
    g_renk.save(os.path.join(cikti, ad + ".png"), optimize=True)
    g_y.save(os.path.join(cikti, ad + "_y.png"), optimize=True)


# ---------------------------------------------------------------- HTML dosyası

SABLON = """<!doctype html>
<html lang="tr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">
<title>@BASLIK@</title>
<style>
html,body{margin:0;height:100%;overflow:hidden;background:#e9ecef;font:14px/1.35 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:#1c2126}
canvas{position:fixed;inset:0;width:100%;height:100%;display:block;touch-action:none;cursor:grab}
#ust{position:fixed;left:10px;top:10px;right:10px;display:flex;flex-wrap:wrap;gap:6px;align-items:center;pointer-events:none}
#ust b{font-size:15px;margin-right:6px;background:rgba(255,255,255,.82);padding:5px 9px;border-radius:7px}
#ust button{pointer-events:auto;font:inherit;padding:6px 11px;border:1px solid #b9c0c7;border-radius:7px;background:rgba(255,255,255,.92);color:inherit;cursor:pointer}
#ust button:active,#ust button.secili{background:#1c2126;color:#fff;border-color:#1c2126}
#alt{position:fixed;left:10px;right:10px;bottom:10px;display:flex;justify-content:space-between;gap:10px;align-items:flex-end;pointer-events:none}
#parca{background:#1c2126;color:#fff;padding:6px 11px;border-radius:7px;font-weight:600;visibility:hidden}
#ipucu{background:rgba(255,255,255,.82);padding:5px 9px;border-radius:7px;font-size:12px;color:#49525b;text-align:right}
body.cekim #ust,body.cekim #alt{display:none}
</style>
</head>
<body>
<canvas id="c"></canvas>
<div id="ust"><b>@BASLIK@</b>
<button data-g="genel">Genel</button><button data-g="ust">Üstten</button><button data-g="alt">Alttan</button>
<button data-g="guc">Güç girişi</button><button data-g="surucu">Sürücü katı</button><button data-g="mcu">Denetleyici</button>
<button id="parcalar" class="secili">Parçalar</button></div>
<div id="alt"><div id="parca"></div>
<div id="ipucu">Sürükle: döndür · iki parmak ya da tekerlek: yakınlaş · sağ tuş / iki parmak: kaydır · parçaya dokun: adını gör<br>
Parça modelleri: KiCad 3B kitaplığı (CC BY-SA 4.0). Renkler ve kaplama üretim seçimine göre değişir.</div></div>
<script id="sahne" type="application/json">@SAHNE@</script>
<script>var DOKU=@DOKU@;</script>
<script>
@KOD@
</script>
</body>
</html>
"""


def html_yaz(sahne, ara, html):
    burasi = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(burasi, "goruntuleyici.js"), encoding="utf-8") as f:
        kod = f.read()
    doku = {}
    for ad in ("ust", "ust_y", "alt", "alt_y"):
        with open(os.path.join(ara, ad + ".png"), "rb") as f:
            doku[ad] = "data:image/png;base64," + base64.b64encode(f.read()).decode("ascii")
    baslik = sahne["kart"]["baslik"] + " – 3B görünüm"
    cikti = SABLON.replace("@BASLIK@", baslik)
    cikti = cikti.replace("@SAHNE@", json.dumps(sahne, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
    cikti = cikti.replace("@DOKU@", json.dumps(doku))
    assert "</script" not in kod
    cikti = cikti.replace("@KOD@", kod)
    os.makedirs(os.path.dirname(os.path.abspath(html)), exist_ok=True)
    with open(html, "w", encoding="utf-8") as f:
        f.write(cikti)


# ---------------------------------------------------------------- ana akış

def main():
    pcb, model_kok, cikti, html, baslik = sys.argv[1:6]
    os.makedirs(cikti, exist_ok=True)
    kart = pcbnew.LoadBoard(pcb)
    kenar = kart.GetBoardEdgesBoundingBox()
    cizgi = max(mm(d.GetWidth()) for d in kart.GetDrawings() if d.GetLayer() == pcbnew.Edge_Cuts)
    W = round(mm(kenar.GetWidth()) - cizgi, 3)
    H = round(mm(kenar.GetHeight()) - cizgi, 3)
    x0 = mm(kenar.GetX()) + cizgi / 2
    y0 = mm(kenar.GetY()) + cizgi / 2
    assert abs(x0) < 1e-6 and abs(y0) < 1e-6, "kartın sol üst köşesi (0,0) olmalı"

    delik, via = [], []
    for fp in kart.GetFootprints():
        for p in fp.Pads():
            if p.GetDrillSize().x > 0:
                delik.append({"x": mm(p.GetPosition().x), "y": mm(p.GetPosition().y),
                              "cap": mm(p.GetDrillSize().x),
                              "kapli": p.GetAttribute() != pcbnew.PAD_ATTRIB_NPTH})
    for t in kart.GetTracks():
        if t.GetClass() == "PCB_VIA":
            via.append((mm(t.GetPosition().x), mm(t.GetPosition().y), mm(t.GetDrillValue())))

    modeller, malzemeler, parcalar, eksik = {}, {}, [], []
    for fp in sorted(kart.GetFootprints(), key=lambda f: f.GetReference()):
        if fp.GetAttributes() & pcbnew.FP_EXCLUDE_FROM_POS_FILES and fp.GetAttributes() & pcbnew.FP_EXCLUDE_FROM_BOM:
            continue                    # takılmayan parça (yalnız pedleri var): kartta görünmez
        for m in fp.Models():
            ad = re.sub(r"^\$\{[^}]*\}/", "", m.m_Filename)
            ad = re.sub(r"\.(wrl|step|stp)$", "", ad)
            ad = YERINE.get(ad, ad)
            if ad not in modeller:
                yol = os.path.join(model_kok, ad + ".wrl")
                if ad in ELLE:
                    malz, sekil = ELLE[ad]()
                elif os.path.isfile(yol):
                    malz, sekil = wrl_oku(yol)
                else:
                    modeller[ad] = None
                    eksik.append(ad)
                    continue
                modeller[ad], kullanilan = model_paketle(malz, sekil)
                for k, v in kullanilan.items():
                    malzemeler.setdefault(k, v)
            if modeller[ad] is None:
                continue
            # görüntüleyici yalnızca parçanın konumunu ve açısını uygular; bu kartta hiçbir modelin kendi
            # kayması, dönmesi ya da ölçeği yok ve bütün parçalar üst yüzde - değişirse burada durur
            assert (m.m_Scale.x, m.m_Scale.y, m.m_Scale.z) == (1, 1, 1), fp.GetReference()
            assert (m.m_Offset.x, m.m_Offset.y, m.m_Offset.z) == (0, 0, 0), fp.GetReference()
            assert (m.m_Rotation.x, m.m_Rotation.y, m.m_Rotation.z) == (0, 0, 0), fp.GetReference()
            assert not fp.IsFlipped(), fp.GetReference()
            parcalar.append({
                "ref": fp.GetReference(), "deger": fp.GetValue(), "model": ad,
                "x": mm(fp.GetPosition().x), "y": mm(fp.GetPosition().y),
                "aci": fp.GetOrientationDegrees(),
            })

    with tempfile.TemporaryDirectory() as gecici:
        doku_uret(pcb, "F", W, H, via, delik, gecici, cikti, "ust")
        doku_uret(pcb, "B", W, H, via, delik, gecici, cikti, "alt")

    sahne = {
        "kart": {"en": W, "boy": H, "kalinlik": mm(kart.GetDesignSettings().GetBoardThickness()),
                 "baslik": baslik},
        "delik": delik,
        "parca": parcalar,
        "model": {k: v for k, v in modeller.items() if v},
        "malzeme": malzemeler,
        "eksik": eksik,
    }
    with open(os.path.join(cikti, "sahne.json"), "w", encoding="utf-8") as f:
        json.dump(sahne, f, ensure_ascii=False, separators=(",", ":"))
    ucgen = sum(sum(a["ucgen_say"] for a in sahne["model"][p["model"]]["ag"]) for p in parcalar)
    print(f"kart {W} x {H} mm, {len(parcalar)} parça, {len(sahne['model'])} model, "
          f"{len(delik)} delik, {len(via)} geçiş deliği, {ucgen} üçgen")
    print("modeli olmayan:", ", ".join(eksik) if eksik else "yok")
    html_yaz(sahne, cikti, html)
    print(f"{html}: {os.path.getsize(html) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
