#!/usr/bin/env python3
"""Identité « carnet » : papier ligné, feutre bleu, bâtons rouges qui comptent les jours.

    python3 branding/carnet.py                      logo, filigrane, bannière, modèle de miniature
    python3 branding/carnet.py miniature PHOTO "JOUR 3|ET TU LÂCHES" SORTIE.png [--jours 3] [--nom biofa]
"""
import argparse
import math
import random
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

R = Path(__file__).resolve().parent.parent
OUT = R / "branding"
PAPIER, LIGNE, ENCRE, ROUGE = (243, 236, 220), (178, 199, 214), (29, 42, 107), (200, 50, 43)
NOMS = {"biofa": ("BIOFA", "BF"), "fabs": ("FABS", "FABS")}  # nom écrit, texte du logo
SAFE = (507, 508, 2053, 931)  # zone de la bannière visible sur tous les écrans


def feutre(t):
    return ImageFont.truetype(str(R / "polices/PermanentMarker-Regular.ttf"), int(t))


def stylo(t):
    return ImageFont.truetype(str(R / "polices/Caveat-Bold.ttf"), int(t))


def papier(W, H, pas, marge=None, seed=1, ep=None, depart=None):
    """Feuille lignée, avec un très léger grain."""
    g = np.random.default_rng(seed).normal(0, 2.2, (H, W, 1))
    im = Image.fromarray(np.clip(np.array(PAPIER) + g, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    ep = ep or max(1, round(pas / 26))
    for y in range(int(depart if depart is not None else pas), H, int(pas)):
        d.line([(0, y), (W, y)], fill=LIGNE, width=ep)
    if marge:
        d.line([(marge, 0), (marge, H)], fill=(226, 150, 142), width=ep)
    return im


def ecrit(im, xy, txt, police, couleur, angle=0.0):
    """Texte centré sur xy, légèrement penché comme à la main."""
    x0, y0, x1, y1 = police.getbbox(txt)
    c = Image.new("L", (x1 - x0 + 40, y1 - y0 + 40), 0)
    ImageDraw.Draw(c).text((20 - x0, 20 - y0), txt, font=police, fill=255)
    c = c.rotate(angle, expand=True, resample=Image.BICUBIC)
    im.paste(Image.new("RGB", c.size, couleur), (int(xy[0] - c.width / 2), int(xy[1] - c.height / 2)), c)


def largeur_batons(n, h):
    q, r = divmod(n, 5)
    return q * h * 1.35 + (r * h * 0.24 if r else -h * 0.35)


def batons(im, x, y, n, h, couleur=ROUGE, seed=4):
    """n jours comptés par paquets de cinq (le cinquième barre les quatre premiers)."""
    k, rnd = 3, random.Random(seed)
    W, H = int(largeur_batons(n, h) + h), int(h * 1.5)
    c = Image.new("L", (W * k, H * k), 0)
    d = ImageDraw.Draw(c)
    ep = max(2, int(h * 0.085 * k))

    def trait(a, b):
        d.line([a, b], fill=255, width=ep)
        for px, py in (a, b):
            d.ellipse([px - ep / 2, py - ep / 2, px + ep / 2, py + ep / 2], fill=255)

    for i in range(n):
        x0 = (h * 0.25 + (i // 5) * h * 1.35) * k
        y0 = h * 0.25 * k
        j = lambda a: rnd.uniform(-a, a) * h * k
        if i % 5 < 4:
            xx = x0 + (i % 5) * h * 0.24 * k
            trait((xx + j(.025), y0 + j(.04)), (xx + j(.025), y0 + h * k + j(.04)))
        else:
            trait((x0 - h * .16 * k, y0 + h * .8 * k), (x0 + h * .9 * k, y0 + h * .24 * k + j(.04)))
    c = c.resize((W, H), Image.LANCZOS)
    im.paste(Image.new("RGB", c.size, couleur), (int(x - h * .25), int(y - h * .25)), c)


def logo(nom):
    S, txt = 800, NOMS[nom][1]
    im = papier(S, S, 114, ep=6, seed=3, depart=60)
    t = 470
    while feutre(t).getlength(txt) > (600 if len(txt) < 3 else 640):
        t -= 5
    ecrit(im, (S / 2, S / 2), txt, feutre(t), ENCRE, 7)
    im.save(OUT / nom / "logo.png")
    f = im.resize((600, 600), Image.LANCZOS).convert("RGBA")
    m = Image.new("L", (600, 600), 0)
    ImageDraw.Draw(m).ellipse([4, 4, 595, 595], fill=255)
    f.putalpha(m)
    f.resize((150, 150), Image.LANCZOS).save(OUT / nom / "filigrane.png")
    return im


def banniere(nom):
    W, H = 2560, 1440
    im = papier(W, H, 72, marge=400, seed=5, depart=SAFE[1] - 7 * 72 + 30)
    x0 = SAFE[0] + 40
    f = feutre(230)
    mot = NOMS[nom][0]
    ecrit(im, (x0 + f.getlength(mot) / 2, SAFE[1] + 150), mot, f, ENCRE, 2.5)
    s = stylo(84)
    ligne = "job, école, agence, sport. je note tout ici."
    ecrit(im, (x0 + s.getlength(ligne) / 2, SAFE[1] + 334), ligne, s, ENCRE)
    h = 86  # 30 bâtons : les 30 jours du défi
    larg = largeur_batons(15, h)
    for k in range(2):
        batons(im, SAFE[2] - 50 - larg, SAFE[1] + 48 + k * 122, 15, h, seed=4 + k)
    im.save(OUT / nom / "banniere.png")
    return im


def feuille(lignes, jours, l_max=640, t_max=250):
    """Morceau de page déchirée qui porte le titre : chaque ligne prend toute la largeur."""
    polices = []
    for x in lignes:
        t = t_max
        while feutre(t).getlength(x) > l_max - 90:
            t -= 3
        polices.append((feutre(t), t))
    w = int(max(f.getlength(x) for x, (f, _) in zip(lignes, polices)) + 90)
    haut = [int(t * 1.02) for _, t in polices]
    h = sum(haut) + 60 + (120 if jours else 0)
    im = papier(w, h, 54, seed=8, ep=3)
    y = 34
    for i, (x, (f, _)) in enumerate(zip(lignes, polices)):
        ecrit(im, (45 + f.getlength(x) / 2, y + haut[i] / 2), x, f, ENCRE if i < len(lignes) - 1 or len(lignes) == 1 else ROUGE, 1)
        y += haut[i]
    if jours:
        hb = 80
        while largeur_batons(jours, hb) > w - 90:
            hb -= 2
        batons(im, 56, h - 118, jours, hb)
    rnd, bord = random.Random(2), []  # bas de page déchiré
    for x in range(0, w + 14, 14):
        bord.append((x, h - 4 - rnd.uniform(0, 15)))
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).polygon([(0, 0), (w, 0)] + bord[::-1], fill=255)
    im.putalpha(m)
    return im


def miniature(nom, photo, texte, sortie, jours=0):
    W, H = 1280, 720
    if photo:
        p = Image.open(photo).convert("RGB")
        s = max(W / p.width, H / p.height) * 1.22  # zoom calé à gauche : le sujet part à droite du papier
        p = p.resize((math.ceil(p.width * s), math.ceil(p.height * s)), Image.LANCZOS)
        im = p.crop((0, (p.height - H) // 3, W, (p.height - H) // 3 + H))
    else:
        im = Image.new("RGB", (W, H), (126, 134, 138))
        ecrit(im, (1000, 360), "ta photo ici", stylo(80), (240, 240, 240))
    f = feuille(texte, jours).rotate(3, expand=True, resample=Image.BICUBIC)
    x, y = 46, (H - f.height) // 2
    ombre = Image.new("L", (W, H), 0)
    ombre.paste(f.getchannel("A").point(lambda v: v * 0.55), (x + 8, y + 14))
    im.paste((0, 0, 0), (0, 0), ombre.filter(ImageFilter.GaussianBlur(14)))
    im.paste(f, (x, y), f)
    im.save(sortie)
    return im


def page_short(titre, sortie):
    """Page de carnet 9:16 : titre écrit en haut, trou au centre où passe l'image, « scotchée » de travers."""
    W, H, k = 1080, 1920, 2
    im = papier(W, H, 64, marge=70, seed=6, depart=40)
    colle = "\u2060"  # garde « 60 % » ou « prêt ? » sur la même ligne
    for c in "%?!:;":
        titre = titre.replace(" " + c, colle + c)
    mots, choix = titre.split(), []
    for n in (1, 2, 3):  # coupe la plus équilibrée qui donne le plus gros texte
        if n > len(mots):
            break
        coupes = [[titre]] if n == 1 else (
            [[" ".join(mots[:i]), " ".join(mots[i:])] for i in range(1, len(mots))] if n == 2 else
            [[" ".join(mots[:i]), " ".join(mots[i:j]), " ".join(mots[j:])]
             for i in range(1, len(mots)) for j in range(i + 1, len(mots))])
        for c in coupes:
            c = [x.replace(colle, " ") for x in c]
            t = min(130, int(235 / n / 1.05), *(int(100 * 890 / feutre(100).getlength(x)) for x in c))
            choix.append((t, -n, c))
    t, _, lignes = max(choix)
    f, pas = feutre(t), t * 1.05
    for i, x in enumerate(lignes):
        ecrit(im, (110 + f.getlength(x) / 2, 345 + pas * (i - (len(lignes) - 1) / 2)), x, f, ENCRE, 1.5)
    trou = Image.new("L", (W * k, H * k), 0)
    ImageDraw.Draw(trou).rectangle([70 * k, 520 * k, (W - 70) * k, 1400 * k], fill=255)
    trou = trou.rotate(-1.5, center=(W * k / 2, H * k / 2), resample=Image.BICUBIC).resize((W, H), Image.LANCZOS)
    ombre = trou.filter(ImageFilter.GaussianBlur(12)).point(lambda v: int(v * 0.45))
    im.paste((60, 50, 40), (0, 0), ombre)
    im.putalpha(trou.point(lambda v: 255 - v))
    for x, y, a in ((95, 520, 42), (985, 545, -44), (985, 1398, 40)):  # morceaux de scotch
        s = Image.new("RGBA", (170, 52), (236, 222, 176, 215)).rotate(a, expand=True, resample=Image.BICUBIC)
        im.alpha_composite(s, (max(0, min(W - s.width, x - s.width // 2)), y - s.height // 2))
    im.save(sortie)
    return sortie


def planche(noms):
    pl = Image.new("RGB", (2000, 1130 * len(noms)), (255, 255, 255))
    for k, nom in enumerate(noms):
        y, lg = 1130 * k, Image.open(OUT / nom / "logo.png")
        fil = Image.open(OUT / nom / "filigrane.png")
        m = Image.new("L", (1200, 1200), 0)
        ImageDraw.Draw(m).ellipse([0, 0, 1199, 1199], fill=255)
        x = 40
        for s in (300, 98, 48):
            pl.paste(lg.resize((s, s), Image.LANCZOS), (x, y + 40), m.resize((s, s), Image.LANCZOS))
            x += s + 30
        b = Image.open(OUT / nom / "banniere.png")
        pl.paste(b.resize((1240, 698), Image.LANCZOS), (720, y + 40))
        pl.paste(b.crop(SAFE).resize((1240, 339), Image.LANCZOS), (720, y + 762))
        for i, n in enumerate(("miniature-001.png", "miniature-modele.png")):
            pl.paste(Image.open(OUT / nom / n).resize((640, 360), Image.LANCZOS), (40, y + 378 + i * 374))
    pl.save(OUT / "apercu.png")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", nargs="?", choices=["miniature"])
    ap.add_argument("reste", nargs="*")
    ap.add_argument("--jours", type=int, default=0)
    ap.add_argument("--nom", default="biofa", choices=NOMS)
    a = ap.parse_args()
    if a.action == "miniature":
        photo, texte, sortie = a.reste
        miniature(a.nom, photo, texte.split("|"), sortie, a.jours)
        return
    for nom in NOMS:
        logo(nom)
        banniere(nom)
        miniature(nom, None, ["TON TITRE", "ICI"], OUT / nom / "miniature-modele.png", 3)
        photo = next((R / "videos").glob("001-*/images/59.*"))
        miniature(nom, photo, ["JOUR 3", "ET TU LÂCHES"], OUT / nom / "miniature-001.png", 3)
    planche(list(NOMS))


if __name__ == "__main__":
    main()
