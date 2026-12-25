"""Montage « manga » des Shorts : coupes rapides, cases qui glissent, traits de vitesse, sous-titres mot par mot.

Utilisé par monter.py quand videos/X/manga/ contient des images (NN.jpg, NNb.jpg… : voir images.py --manga).
Dans le script :  « > impact: oui » = flash négatif + traits de vitesse + secousse
                  « > effet: case » = la 2e image arrive en case par-dessus la 1re
                  « > fort: envie, avances » = mots en gros et en rouge
"""
from __future__ import annotations

import math
import multiprocessing as mp
import random
import re
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1080, 1920, 30
MARGE = 1.16  # réserve autour du cadre pour les mouvements


CLIPS, FIXES = (".mp4", ".mov", ".webm", ".mkv", ".m4v"), (".jpg", ".jpeg", ".png", ".webp")


def images_de(dossier: Path, n: int) -> list[Path]:
    """Visuels de la phrase n : tes extraits (extraits/05.mp4, 05b.png…) passent avant les vraies planches libres (planches/), puis les images générées (manga/)."""
    for nom in ("extraits", "planches", "manga"):
        fs = [f for f in sorted((dossier / nom).glob("*")) if re.fullmatch(rf"0*{n}[a-z]?", f.stem.lower())
              and f.suffix.lower() in CLIPS + FIXES]
        if fs:
            return fs
    return []


def source(p: dict, seulement: int | None = None):
    """Fonction i -> image du plan (fixe, ou image i d'un clip ; la dernière reste affichée si le clip est trop court)."""
    f = Path(p["img"])
    if f.suffix.lower() in FIXES:
        im = Image.open(f).convert("L")
        if f.parent.name == "manga":  # faux bords de page dessinés par l'IA
            im = im.crop((int(im.width * .045), int(im.height * .035), int(im.width * .955), int(im.height * .985)))
        base = encrer(im, p["zoom"], p["cx"], p["cy"], dessin=f.parent.name == "planches")
        return lambda i: base
    h = 1280
    l, ht = (int(x) for x in subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x",
         str(f)], capture_output=True, text=True, check=True).stdout.strip().split("x")[:2])
    w = round(h * l / ht / 2) * 2
    debut, nb = p["debut"], p["images"]
    if seulement is not None:
        debut, nb = debut + seulement / FPS, 1
    brut = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{debut:.3f}", "-i", str(f), "-vf",
                           f"fps={FPS},scale={w}:{h},format=gray", "-frames:v", str(nb), "-f", "rawvideo", "-"],
                          capture_output=True, check=True).stdout
    n = len(brut) // (w * h)
    if not n:
        raise SystemExit(f"Extrait trop court ou illisible : {f.name} (il faut une image à {debut:.1f} s)")
    vues = np.frombuffer(brut[:n * w * h], np.uint8).reshape(n, h, w)
    return lambda i: encrer(Image.fromarray(vues[min(i, n - 1) if seulement is None else 0]), p["zoom"], p["cx"], p["cy"])


def encrer(im: Image.Image, zoom: float = 1.0, cx: float = 0.5, cy: float = 0.42, dessin: bool = False) -> Image.Image:
    """Agrandit puis durcit l'image : noirs pleins, blancs purs, bords nets, trame fine dans les gris."""
    bw, bh = int(W * MARGE), int(H * MARGE)
    s = max(bw / im.width, bh / im.height) * zoom
    im = im.resize((math.ceil(im.width * s), math.ceil(im.height * s)), Image.LANCZOS)
    x = int(min(max(im.width * cx - bw / 2, 0), im.width - bw))
    y = int(min(max(im.height * cy - bh / 2, 0), im.height - bh)) if zoom > 1 else (im.height - bh) // 2
    im = im.crop((x, y, x + bw, y + bh)).filter(ImageFilter.UnsharpMask(5, 130, 2))
    a = np.asarray(im, np.float32) / 255
    if dessin:  # vraie planche : déjà encrée et tramée, on renforce juste un peu le contraste
        a = np.clip((a - 0.05) / 0.88, 0, 1)
        return Image.fromarray((a * 255).astype(np.uint8))
    a = np.clip((a - 0.08) / 0.75, 0, 1)
    moy = float(a.mean())
    if moy < 0.46:  # image trop bouchée : on remonte les gris sans toucher aux noirs
        a = a ** max(0.55, math.log(0.46) / math.log(max(moy, 0.05)))
    a = a * a * (3 - 2 * a)
    yy, xx = np.mgrid[0:bh, 0:bw].astype(np.float32)
    k = math.pi / 9 / math.sqrt(2)
    trame = np.cos((xx + yy) * k) * np.cos((xx - yy) * k)  # points à 45°
    gris = np.clip(1 - np.abs(a - 0.5) / 0.33, 0, 1)
    a = np.clip(a + trame * gris * 0.22, 0, 1)
    return Image.fromarray((a * 255).astype(np.uint8))


def plans(dossier: Path, scenes) -> list[dict]:
    """Découpe chaque phrase en plans, coupés sur le début d'un mot."""
    sortie, sens = [], ["gauche", "punch", "haut", "punch", "droite", "punch"]
    k = 0
    for sc in scenes:
        fs = images_de(dossier, sc.n)
        if not fs:
            raise SystemExit(f"Il manque l'image manga de la phrase {sc.n} (python3 outils/images.py {dossier} --manga)")
        duree = sc.t1 - sc.t0
        vues = [(f, 1.0) for f in fs]
        while len(vues) < min(3, max(2, round(duree / 1.5))):  # pas assez d'images : on resserre le cadre
            vues.append((fs[len(vues) % len(fs)], 1.45 if len(vues) % 2 else 1.75))
        coupes = [sc.t0]
        for j in range(1, len(vues)):
            cible = sc.t0 + duree * j / len(vues)
            choix = [(abs(t - cible) - (0.45 if re.search(r"[.,!?;:]$", sc.mots[i][0]) else 0), t)
                     for i, (_, t, _) in enumerate(sc.mots[1:]) if t > coupes[-1] + 0.45 and t < sc.t1 - 0.4]
            if choix:
                coupes.append(min(choix)[1])
        for j, t in enumerate(coupes):
            f, z = vues[j]
            fin = coupes[j + 1] if j + 1 < len(coupes) else sc.t1
            if j == 0:
                entree = "flash" if sc.impact else sens[k % len(sens)]
            else:
                entree = "case" if sc.effet == "case" and z == 1 else "coupe" if z > 1 else "punch"
            sortie.append(dict(t0=t, t1=fin, img=str(f), zoom=z, entree=entree, cx=sc.cadrage, cy=sc.cadrage_y, n=k,
                               impact=sc.impact and j == 0,
                               debut=sc.debut_clip + t - sc.t0))
            k += 1
    return sortie


def vitesse(graine: int) -> tuple[Image.Image, Image.Image]:
    """Traits de vitesse vers le centre : (dessin, masque)."""
    r = random.Random(graine)
    enc, m = Image.new("L", (W, H), 0), Image.new("L", (W, H), 0)
    de, dm = ImageDraw.Draw(enc), ImageDraw.Draw(m)
    cx, cy, R = W / 2, H * 0.44, 1300
    for _ in range(95):
        a, l = r.uniform(0, 2 * math.pi), r.uniform(0.004, 0.02)
        ex = 1 + 0.55 * abs(math.sin(a))  # ovale plus haut que large
        r0 = r.uniform(430, 760) * ex
        p = [(cx + R * math.cos(a - l), cy + R * math.sin(a - l)), (cx + R * math.cos(a + l), cy + R * math.sin(a + l)),
             (cx + r0 * math.cos(a), cy + r0 * math.sin(a))]
        de.polygon(p, fill=255 if r.random() < 0.45 else 0)
        dm.polygon(p, fill=255)
    return enc, m


def cadrer(base: Image.Image, z: float, dx: float = 0, dy: float = 0) -> Image.Image:
    bw, bh = base.size
    cw, ch = W / z, H / z
    x = min(max((bw - cw) / 2 + dx, 0), bw - cw)
    y = min(max((bh - ch) / 2 + dy, 0), bh - ch)
    return base.transform((W, H), Image.AFFINE, (cw / W, 0, x, 0, ch / H, y), resample=Image.BICUBIC)


def vue(p: dict, base: Image.Image, i: int, n: int) -> Image.Image:
    """Le plan seul à l'image i : arrivée brutale puis dérive lente."""
    u = i / max(n - 1, 1)
    z = 0.90 + 0.09 * u if p["n"] % 2 else 1.0 - 0.09 * u
    e = 2.0 ** (-i / 1.6)  # amortissement rapide
    if p["entree"] in ("punch", "flash"):
        z += 0.38 * e
    elif p["entree"] == "coupe":
        z += 0.10 * e
    dx = (18 if p["n"] % 3 else -18) * (u - 0.5)
    dy = (-22 if p["n"] % 2 else 22) * (u - 0.5)
    if p["impact"] and i < 12:
        r = random.Random(p["n"] * 100 + i)
        f = 34 * (1 - i / 12)
        dx, dy = dx + r.uniform(-f, f), dy + r.uniform(-f, f)
    return cadrer(base, z, dx, dy)


def bord(im: Image.Image, poly, dessous: Image.Image) -> Image.Image:
    """Pose « im » découpée en case (bord blanc + trait noir) sur « dessous »."""
    for ep, coul in ((26, 0), (18, 255)):
        d = ImageDraw.Draw(dessous)
        d.line([*poly, poly[0]], fill=coul, width=ep * 2, joint="curve")
    m = Image.new("L", (W, H), 0)
    ImageDraw.Draw(m).polygon(poly, fill=255)
    dessous.paste(im, (0, 0), m)
    return dessous


def rendre(args) -> Path:
    p, avant, sortie = args
    lire = source(p)
    prec = None
    if avant and p["entree"] in ("gauche", "droite", "haut", "case"):
        nb = avant["images"]
        prec = vue(avant, source(avant, nb - 1)(0), nb - 1, nb)
    n = p["images"]
    proc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}",
                             "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "15",
                             "-pix_fmt", "yuv420p", str(sortie)], stdin=subprocess.PIPE)
    for i in range(n):
        im = vue(p, lire(i), i, n)
        if p["impact"] and i < 16:
            enc, m = vitesse(p["n"] * 50 + i // 2)  # nouveau tirage toutes les 2 images : ça « vibre »
            im.paste(enc, (0, 0), m)
        if p["entree"] == "flash" and i in (0, 1, 4):
            im = Image.eval(im, lambda v: 255 - v)
        if prec is not None:
            e = max(0.0, 1 - i / 6) ** 3  # 1 -> 0 en 6 images
            if p["entree"] == "case":
                y = H * 0.33 + H * 0.72 * e
                bas = Image.new("L", (W, H), 255)  # le visage descend au milieu de la case
                bas.paste(im, (0, int(H * 0.15 + H * 0.72 * e)))
                im = bas
                poly = [(-60, y + 130), (W + 60, y - 130), (W + 60, H + 60), (-60, H + 60)]
                haut = cadrer(prec.resize((int(W * 1.1), int(H * 1.1))), 0.93 + 0.04 * i / n)
                im = bord(im, poly, haut)
            elif e > 0.004:
                if p["entree"] == "haut":
                    y = -H * e
                    poly = [(-60, -60), (W + 60, -60), (W + 60, H + y + 60), (-60, H + y + 200 * e + 60)]
                else:
                    s = 1 if p["entree"] == "gauche" else -1
                    b = W * e if s > 0 else W * (1 - e)
                    poly = ([(b - 140 * e - 40, -60), (W + 60, -60), (W + 60, H + 60), (b + 140 * e - 40, H + 60)] if s > 0 else
                            [(-60, -60), (b + 140 * e + 40, -60), (b - 140 * e + 40, H + 60), (-60, H + 60)])
                im = bord(im, poly, prec.copy())
        proc.stdin.write(im.tobytes())
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError("ffmpeg a échoué")
    return sortie


def rendre_tout(dossier: Path, scenes, travail: Path) -> tuple[Path, list[tuple[float, str, float]]]:
    """Vidéo muette + bruitages (instant, nom, volume)."""
    travail.mkdir(parents=True, exist_ok=True)
    ps = plans(dossier, scenes)
    for a, b in zip(ps, ps[1:] + [None]):  # nombres d'images calés sur le temps global, sans dérive
        a["images"] = max(1, round((b["t0"] if b else a["t1"]) * FPS) - round(a["t0"] * FPS))
    taches = [(p, ps[i - 1] if i else None, travail / f"m_{i:03d}.mp4") for i, p in enumerate(ps)]
    print(f"▸ Montage manga : {len(ps)} plans", flush=True)
    with mp.Pool(mp.cpu_count()) as pool:
        fs = pool.map(rendre, taches, chunksize=1)
    liste = travail / "plans.txt"
    liste.write_text("".join(f"file '{f.name}'\n" for f in fs))
    muette = travail / "video_muette.mp4"
    subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(liste),
                    "-c", "copy", str(muette)], check=True)
    bruits = [(p["t0"], "impact", 0.5) if p["impact"] else (p["t0"], "whoosh", 0.16)
              for p in ps if p["impact"] or p["entree"] in ("gauche", "droite", "haut", "case")]
    return muette, bruits


# ---------------------------------------------------------------- sous-titres
OUTILS = set("""le la les l un une des de du d a à au aux et ou où que qu qui ne n pas c ce c'est est es te t tu toi ton ta tes
je j me m ma mon mes se s sa son ses en y il elle on nous vous dans sur pour par avec sans plus alors quand cette cet même fait""".split())


def _t(t: float) -> str:
    t = max(t, 0)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def sous_titres(scenes, sortie: Path, credit: str = "") -> None:
    """Les mots claquent un par un ; les mots forts passent seuls sur leur ligne, en gros et en rouge."""
    def norm(m):
        return re.sub(r"[^\w'-]", "", m.lower().replace("’", "'")).strip("'-")

    police = ImageFont.truetype(str(Path(__file__).parent.parent / "polices/Anton-Regular.ttf"), 100)

    def echelle(txt, maxi):  # taille la plus grande qui tient dans 900 px (118 en ASS = 78 px réels)
        return min(maxi, int(900 / (police.getlength(txt.upper()) * 0.78 / 100 * 1.0) ))

    def style(nom, coul, contour, ep):
        return f"Style: {nom},Anton,118,{coul},{coul},{contour},&H00000000,0,0,0,0,100,100,1,0,1,{ep},0,5,60,60,0,1"
    tete = "\n".join(["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 2",
                      "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
                      "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
                      "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
                      "Alignment, MarginL, MarginR, MarginV, Encoding",
                      style("Fond", "&H00000000", "&H00000000", 20), style("Mot", "&H00FFFFFF", "&H00000000", 9), "",
                      "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text", ""])
    ev, g_n = [], 0

    def est_fort(m, forts):  # « l'enlever » compte comme « enlever »
        return norm(m) in forts or norm(m).split("'")[-1] in forts

    cap = -police.getbbox("H", anchor="ls")[1] * 0.78 / 100  # hauteur d'une majuscule, en px par unité d'échelle/100

    def evt(couche, t0, t1, st, tags, txt):
        ev.append(f"Dialogue: {couche},{_t(t0)},{_t(t1)},{st},,0,0,0,,{{{tags}}}{txt}")

    def propre(m):
        return re.sub(r"\s*[.,;:]$", "", m).upper()

    for sc in scenes:
        forts = {norm(x) for x in getattr(sc, "fort", "").split(",") if x.strip()}
        groupes, g = [], []
        mots = []
        for m in sc.mots:  # « ? » ou « : » séparé par une espace : on le recolle au mot d'avant
            if mots and not re.search(r"\w", m[0]):
                mots[-1] = (mots[-1][0] + " " + m[0], mots[-1][1], m[2])
            else:
                mots.append(m)
        for m in mots:
            g.append(m)
            fort = est_fort(m[0], forts)
            if fort or len(g) >= 3 or len(" ".join(x[0] for x in g)) > 13 or re.search(r"[.,!?;:…]$", m[0]):
                groupes.append(g)
                g = []
        if g:
            groupes.append(g)
        base = {"haut": 520, "milieu": 960}.get(getattr(sc, "texte_pos", ""), 1375)
        for k, g in enumerate(groupes):
            fin = groupes[k + 1][0][1] if k + 1 < len(groupes) else sc.t1
            fin = min(fin, g[-1][2] + 0.7)
            fort = g[-1] if est_fort(g[-1][0], forts) else None
            normaux = g[:-1] if fort else g
            s_n = echelle(" ".join(propre(x[0]) for x in normaux) or "x", 168)
            s_f = echelle(propre(fort[0]), 235) if fort else 0
            angle = [2.5, -2, 1.5, -3][g_n % 4]
            y = base + [0, -30, 20][g_n % 3]
            g_n += 1
            # la ligne normale garde la même place avant et après l'arrivée du mot fort
            y_n = y - (cap * (s_n + s_f) / 2 + 62 if fort else 0)
            for i, (_, t0, _) in enumerate(normaux):
                t1 = normaux[i + 1][1] if i + 1 < len(normaux) else fin
                if t1 - t0 < 0.02:
                    continue
                for couche, st in ((2, "Fond"), (3, "Mot")):
                    txt = ""
                    for j, (mot, _, _) in enumerate(normaux):
                        tags = rf"\alpha{'&H00&' if j <= i else '&HFF&'}\fscx{s_n}\fscy{s_n}"
                        if j == i:  # le mot qui arrive : trop grand, puis se pose
                            tags += (rf"\fscx{s_n * 1.4:.0f}\fscy{s_n * 1.4:.0f}\t(0,80,\fscx{s_n * .95:.0f}\fscy{s_n * .95:.0f})"
                                     rf"\t(80,140,\fscx{s_n}\fscy{s_n})")
                        txt += (" " if j else "") + "{" + tags + "}" + propre(mot)
                    evt(couche, t0, t1, st, rf"\pos({W // 2},{y_n:.0f})\frz{angle}", txt)
            if not fort:
                continue
            t0, mot = fort[1], propre(fort[0])
            large = police.getlength(mot) * 0.78 * s_f / 100
            g0 = s_f * max(1.12, min(1.6, 1040 / large))  # arrive énorme, sans sortir de l'écran
            coup = (rf"\pos({W // 2},{y})\frz{angle}\fscx{g0:.0f}\fscy{g0:.0f}\t(0,80,\fscx{s_f * .93:.0f}\fscy{s_f * .93:.0f})"
                    rf"\t(80,130,\fscx{s_f}\fscy{s_f})\t(80,120,\frz{angle + 2.5})\t(120,160,\frz{angle - 2})\t(160,210,\frz{angle})")
            if sc.impact:  # moment fort : blanc sur un pavé rouge penché, cerné de noir
                l2, h2, p = int(large / 2 + 46), int(cap * s_f / 2 + 34), 22
                forme = f"m {p} 0 l {2 * l2 + p} 0 {2 * l2 - p} {2 * h2} {-p} {2 * h2}"
                evt(4, t0, fin, "Fond", rf"\an5\pos({W // 2},{y})\frz{angle}\c&H2A12E6&\bord9\3c&H000000&\fscx20\fscy100"
                    rf"\t(0,90,\fscx106)\t(90,140,\fscx100)\p1", forme)
                evt(5, t0, fin, "Mot", coup + r"\bord5", mot)
            else:
                evt(4, t0, fin, "Fond", coup + r"\bord26", mot)
                evt(5, t0, fin, "Mot", coup + r"\c&H2A12E6&\3c&HFFFFFF&", mot)
    if credit:  # mention obligatoire des planches, pendant toute la dernière phrase
        for couche, st, bord in ((6, "Fond", 14), (7, "Mot", 0)):
            ev.append(f"Dialogue: {couche},{_t(scenes[-1].t0)},{_t(scenes[-1].t1)},{st},,0,0,0,,"
                      f"{{\\pos({W // 2},270)\\fnMontserrat\\b1\\fs40\\bord{bord}}}Planches :\\N{credit}")
    sortie.write_text(tete + "\n".join(ev) + "\n", encoding="utf-8")
