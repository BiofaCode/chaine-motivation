#!/usr/bin/env python3
"""Génère l'identité visuelle de la chaîne (BIOFA et FABS)."""
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

R = Path(__file__).resolve().parent.parent
POL = R / "polices"
OUT = R / "branding"
NOIR = (11, 11, 13)
OR = (255, 215, 0)
BLANC = (242, 240, 235)
GRIS = (150, 148, 142)
ROUGE = (225, 35, 45)


def anton(t):
    return ImageFont.truetype(str(POL / "Anton-Regular.ttf"), t)


def mont(t):
    return ImageFont.truetype(str(POL / "Montserrat-ExtraBold.ttf"), t)


def fond(W, H, grain=6, vignette=0.55, seed=1):
    """Fond quasi noir, grain fin, vignette douce."""
    rng = np.random.default_rng(seed)
    base = np.zeros((H, W, 3), np.float32) + np.array(NOIR, np.float32)
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt(((x - W / 2) / (W / 2)) ** 2 + ((y - H / 2) / (H / 2)) ** 2)
    lum = 1 + 0.9 * np.clip(1 - d, 0, 1) ** 2  # léger halo central, pas une lueur
    base *= lum[..., None]
    base *= (1 - vignette * np.clip(d - 0.6, 0, 1))[..., None]
    base += rng.normal(0, grain, (H, W, 1))
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8))


def texte_espace(d, xy, txt, font, fill, espace, anchor="mm"):
    """Dessine un texte avec un espacement de lettres, centré sur xy."""
    largeurs = [d.textlength(c, font=font) for c in txt]
    total = sum(largeurs) + espace * (len(txt) - 1)
    x0 = xy[0] - total / 2 if anchor[0] == "m" else xy[0]
    x = x0
    for c, w in zip(txt, largeurs):
        d.text((x, xy[1]), c, font=font, fill=fill, anchor="l" + anchor[1])
        x += w + espace
    return x0, x - espace  # bornes horizontales


def barre(d, x, y, w, h, prog, label=None, f=None):
    """Signature : barre de progression dorée « JOUR X/30 »."""
    d.rectangle([x, y, x + w, y + h], fill=(48, 46, 42))
    d.rectangle([x, y, x + w * prog, y + h], fill=OR)
    if label:
        d.text((x + w + h * 3, y + h / 2), label, font=f, fill=GRIS, anchor="lm")


# ---------------------------------------------------------------- logos
def logo(nom, mot, monogramme):
    S = 800
    im = fond(S, S, grain=5, vignette=0.2, seed=3)
    d = ImageDraw.Draw(im)
    if monogramme:
        f = anton(560)
        d.text((S / 2 - 30, S / 2 + 10), mot[0], font=f, fill=BLANC, anchor="mm")
        bb = d.textbbox((S / 2 - 30, S / 2 + 10), mot[0], font=f, anchor="mm")
        r = 46  # point doré, la signature
        cx, cy = bb[2] + r + 18, bb[3] - r
        d.rectangle([cx - r, cy - r, cx + r, cy + r], fill=OR)
    else:
        f = anton(290)
        d.text((S / 2, S / 2 - 20), mot, font=f, fill=BLANC, anchor="mm")
        bb = d.textbbox((S / 2, S / 2 - 20), mot, font=f, anchor="mm")
        d.rectangle([bb[0], bb[3] + 34, bb[0] + (bb[2] - bb[0]) * 0.4, bb[3] + 58], fill=OR)
    im.save(OUT / nom / "logo.png")
    return im


def filigrane(nom, mot, monogramme):
    S = 150
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([2, 2, S - 3, S - 3], fill=(11, 11, 13, 230))
    if monogramme:
        f = anton(96)
        d.text((S / 2 - 8, S / 2 + 2), mot[0], font=f, fill=BLANC + (255,), anchor="mm")
        bb = d.textbbox((S / 2 - 8, S / 2 + 2), mot[0], font=f, anchor="mm")
        r = 8
        d.rectangle([bb[2] + 4, bb[3] - 2 * r, bb[2] + 4 + 2 * r, bb[3]], fill=OR + (255,))
    else:
        f = anton(54)
        d.text((S / 2, S / 2 - 6), mot, font=f, fill=BLANC + (255,), anchor="mm")
        bb = d.textbbox((S / 2, S / 2 - 6), mot, font=f, anchor="mm")
        d.rectangle([bb[0], bb[3] + 8, bb[0] + (bb[2] - bb[0]) * 0.4, bb[3] + 13], fill=OR + (255,))
    im.save(OUT / nom / "filigrane.png")


# ---------------------------------------------------------------- bannière
SAFE = (507, 508, 2053, 931)  # zone visible sur tous les écrans (1546x423)


def banniere(nom, mot):
    W, H = 2560, 1440
    im = fond(W, H, grain=6, vignette=0.6, seed=5)
    d = ImageDraw.Draw(im)
    cx = W / 2
    # nom en lettres espacées
    x0, x1 = texte_espace(d, (cx - 20, SAFE[1] + 120), mot, anton(200), BLANC, 34)
    r = 16
    d.rectangle([x1 + 22, SAFE[1] + 120 + 66 - 2 * r, x1 + 22 + 2 * r, SAFE[1] + 120 + 66], fill=OR)
    d.text((cx, SAFE[1] + 258), "JOB. ÉCOLE. BUSINESS. SPORT.", font=mont(44), fill=BLANC, anchor="mm")
    # signature : un trait sur toute la largeur, 30 graduations = 30 jours, les 3 premières dorées
    yt = SAFE[1] + 325
    d.rectangle([0, yt, W, yt + 2], fill=(52, 50, 46))
    pas = 1546 / 29
    for k in range(30):
        x = SAFE[0] + k * pas
        doree = k < 3
        h = 22 if doree else 14
        d.rectangle([x - 2, yt + 1 - h / 2, x + 2, yt + 1 + h / 2], fill=OR if doree else (78, 76, 70))
    d.text((cx, SAFE[1] + 378), "JE DOCUMENTE TOUT  ·  UNE VIDÉO CHAQUE SEMAINE", font=mont(26), fill=GRIS, anchor="mm")
    im.save(OUT / nom / "banniere.png")
    return im


# ---------------------------------------------------------------- miniature
def miniature(nom, mot, photo=None, texte=("TON", "TITRE"), barre_rouge=False, sortie="miniature-modele.png", sous=None):
    W, H = 1280, 720
    im = fond(W, H, grain=5, vignette=0.5, seed=9)
    d = ImageDraw.Draw(im)
    zx = 600  # zone photo : moitié gauche, fondue dans le noir
    if photo:
        p = Image.open(photo).convert("RGB")
        s = max(zx / p.width, H / p.height) * 1.0
        p = p.resize((int(p.width * s) + 1, int(p.height * s) + 1), Image.LANCZOS)
        p = p.crop(((p.width - zx) // 2, (p.height - H) // 2, (p.width - zx) // 2 + zx, (p.height - H) // 2 + H))
        xs = np.linspace(0, 1, zx)  # opaque jusqu'à 55 %, puis fondu vers le noir
        a = np.clip((1 - xs) / 0.45, 0, 1) ** 1.5 * 255
        masque = Image.fromarray(np.tile(a, (H, 1)).astype(np.uint8))
        im.paste(p, (0, 0), masque)
    else:
        for k in range(0, H, 24):  # zone pointillée « ta photo ici »
            d.line([(zx, k), (zx, k + 12)], fill=(80, 80, 80), width=3)
        d.text((zx / 2, H / 2), "PLAN / PHOTO", font=mont(34), fill=(95, 95, 95), anchor="mm")
        d.text((zx / 2, H / 2 + 44), "ici", font=mont(26), fill=(80, 80, 80), anchor="mm")
    # gros texte à droite (2-3 mots)
    tx = 660
    y = {1: 210, 2: 150}.get(len(texte), 110)
    for i, ligne in enumerate(texte):
        f = anton(200 if len(ligne) <= 6 else 170)
        couleur = OR if i == len(texte) - 1 and not barre_rouge else BLANC
        d.text((tx, y), ligne, font=f, fill=couleur, anchor="lt")
        bb = d.textbbox((tx, y), ligne, font=f, anchor="lt")
        if barre_rouge and i == len(texte) - 1:
            d.line([(bb[0] - 10, bb[3] - 25), (bb[2] + 10, bb[1] + 35)], fill=ROUGE, width=20)
        y = bb[3] + 30
    if sous:
        d.text((tx, y + 6), sous, font=mont(36), fill=GRIS, anchor="lt")
    # signature : barre de progression + nom discret
    barre(d, tx, H - 70, 300, 10, 0.1)
    d.text((W - 40, H - 65), mot, font=anton(40), fill=(120, 118, 112), anchor="rm")
    im.save(OUT / nom / sortie)
    return im


# ---------------------------------------------------------------- planche
def rond(im, S):
    im = im.resize((S, S), Image.LANCZOS).convert("RGBA")
    m = Image.new("L", (S * 4, S * 4), 0)
    ImageDraw.Draw(m).ellipse([0, 0, S * 4 - 1, S * 4 - 1], fill=255)
    im.putalpha(m.resize((S, S), Image.LANCZOS))
    return im


def planche(rendus):
    W, H = 2400, 1500
    pl = Image.new("RGB", (W, H), (30, 30, 32))
    d = ImageDraw.Draw(pl)
    for k, (nom, lg, bn, mn) in enumerate(rendus):
        x0 = k * W // 2
        d.text((x0 + 40, 30), nom.upper(), font=anton(70), fill=BLANC)
        pl.paste(rond(lg, 300), (x0 + 40, 130), rond(lg, 300))
        r48 = rond(lg, 48)
        pl.paste(r48, (x0 + 380, 382), r48)
        d.text((x0 + 440, 395), "48 px", font=mont(22), fill=GRIS)
        r96 = rond(lg, 96)
        pl.paste(r96, (x0 + 380, 250), r96)
        b = bn.resize((1120, 630), Image.LANCZOS)
        db = ImageDraw.Draw(b)
        s = 1120 / 2560
        sx0, sy0, sx1, sy1 = [v * s for v in SAFE]
        for t in range(int(sx0), int(sx1), 14):
            db.line([(t, sy0), (t + 7, sy0)], fill=(0, 200, 255), width=2)
            db.line([(t, sy1), (t + 7, sy1)], fill=(0, 200, 255), width=2)
        for t in range(int(sy0), int(sy1), 14):
            db.line([(sx0, t), (sx0, t + 7)], fill=(0, 200, 255), width=2)
            db.line([(sx1, t), (sx1, t + 7)], fill=(0, 200, 255), width=2)
        pl.paste(b, (x0 + 40, 470))
        pl.paste(mn.resize((560, 315), Image.LANCZOS), (x0 + 40, 1130))
        d.text((x0 + 620, 1140), "bannière : pointillés bleus\n= zone visible partout\n\nminiature vidéo 001", font=mont(24), fill=GRIS)
    pl.save(OUT / "apercu.png")


if __name__ == "__main__":
    photo = R / "videos/001-abandonner-au-bout-de-3-jours/images/06.jpg"
    rendus = []
    for nom, mot, mono in (("biofa", "BIOFA", True), ("fabs", "FABS", False)):
        lg = logo(nom, mot, mono)
        filigrane(nom, mot, mono)
        bn = banniere(nom, mot)
        miniature(nom, mot)
        mn = miniature(nom, mot, photo, ("JOUR 3",), True, "miniature-001.png", "TU LÂCHES. POURQUOI ?")
        rendus.append((nom, lg, bn, mn))
    planche(rendus)
    print("ok")
