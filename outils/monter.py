#!/usr/bin/env python3
"""
Outil de montage automatique de la chaîne.

    python3 outils/monter.py nouvelle "001-abandonner-au-bout-de-3-jours"
    python3 outils/monter.py lecture  videos/001-...   # texte à lire + liste des images
    python3 outils/monter.py video    videos/001-...   # vidéo longue 16:9
    python3 outils/monter.py shorts   videos/001-...   # Shorts 9:16
    python3 outils/monter.py tout     videos/001-...   # vidéo + shorts

Dossier d'une vidéo :
    script.md          le script (format décrit dans docs/format-script.md)
    audio/voix.*       ton enregistrement (wav, m4a, mp3...)
    images/NN.jpg|png|mp4   un visuel par scène (NN = numéro de scène, 01, 02...)
    rushes/            tes propres plans en vrac (voir outils/rushes.py), appelés avec « > plan: »
    rendu/             ce que l'outil produit
"""
from __future__ import annotations

import argparse
import difflib
import json
import math
import multiprocessing as mp
import random
import re
import shutil
import subprocess
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

try:  # photos HEIC d'iPhone
    from pillow_heif import register_heif_opener
    register_heif_opener()
    HEIC_OK = True
except ImportError:
    HEIC_OK = False

RACINE = Path(__file__).resolve().parent.parent
POLICES = RACINE / "polices"
FPS = 30
FORMATS = {"long": (1920, 1080), "short": (1080, 1920)}
EXT_IMAGES = (".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif")
EXT_VIDEOS = (".mp4", ".mov", ".webm", ".mkv", ".m4v", ".3gp")
EFFETS = ("zoom_in", "zoom_out", "pan_gauche", "pan_droite", "monte", "descend", "fixe")
# Étalonnage « cinéma sombre » appliqué à tous les plans
ETALONNAGE = "eq=contrast=1.04:saturation=1.05"  # léger : on garde le rendu naturel des plans filmés


# ---------------------------------------------------------------- utilitaires
def run(cmd: list[str], quiet: bool = True) -> subprocess.CompletedProcess:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.stderr.write("\n".join(r.stderr.splitlines()[-25:]) + "\n")
        raise SystemExit(f"Échec de la commande : {' '.join(cmd[:6])} ...")
    return r


def duree_media(path: Path) -> float:
    r = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", str(path)])
    return float(r.stdout.strip())


def sonder_video(path: Path) -> dict:
    """Durée, taille affichée (rotation du téléphone comprise), fps et HDR d'une vidéo."""
    r = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
             "stream=width,height,r_frame_rate,color_transfer,codec_name:stream_tags=rotate"
             ":stream_side_data=rotation:format=duration", "-of", "json", str(path)])
    d = json.loads(r.stdout)
    st = (d.get("streams") or [{}])[0]
    rot = 0
    try:
        rot = int(float(st.get("tags", {}).get("rotate", 0)))
    except ValueError:
        pass
    for sd in st.get("side_data_list", []) or []:
        if "rotation" in sd:
            rot = int(float(sd["rotation"]))
    w, h = int(st.get("width", 0)), int(st.get("height", 0))
    if abs(rot) % 180 == 90:
        w, h = h, w
    num, _, den = (st.get("r_frame_rate") or "30/1").partition("/")
    fps = float(num) / float(den or 1) if float(den or 1) else 30.0
    return {"duree": float(d.get("format", {}).get("duration", 0) or 0), "largeur": w, "hauteur": h,
            "rotation": rot, "fps": fps, "codec": st.get("codec_name", "?"),
            "hdr": st.get("color_transfer") in ("arib-std-b67", "smpte2084")}


def orientation(w: int, h: int) -> str:
    if not w or not h:
        return "?"
    r = w / h
    return "horizontale" if r > 1.15 else "verticale" if r < 0.87 else "carrée"


def normaliser(mot: str) -> str:
    mot = unicodedata.normalize("NFD", mot.lower())
    mot = "".join(c for c in mot if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]", "", mot)


def info(msg: str) -> None:
    print(f"▸ {msg}", flush=True)


# ---------------------------------------------------------------- script
@dataclass
class Scene:
    n: int
    texte: str
    visuel: str = ""
    effet: str = ""
    image: str = ""
    impact: bool = False
    debut_clip: float = 0.0
    plan: str = ""       # fichier de rushes/ (tes propres plans)
    cadrage: float = 0.5  # image large dans un Short : point gardé au centre (0 = gauche, 1 = droite)
    cadrage_y: float = 0.42  # Shorts manga : hauteur gardée au centre quand on resserre
    fort: str = ""       # Shorts manga : mots à mettre en gros (« envie, avances »)
    texte_pos: str = ""  # Shorts manga : place des sous-titres (haut, milieu, bas)
    compteur: str = ""   # ex. « JOUR 3/30 », badge incrusté en haut à gauche
    t0: float = 0.0
    t1: float = 0.0
    mots: list = field(default_factory=list)  # [(mot, t0, t1)]


@dataclass
class Short:
    de: int
    a: int
    titre: str


def lire_script(dossier: Path) -> tuple[str, list[Scene], list[Short]]:
    """Format : chaque ligne '- texte' est une scène parlée ; les lignes '> clé: valeur'
    qui suivent la décrivent (visuel, effet, image, plan, impact, debut, compteur).
    En tête : 'short: 3-12 | Titre du short' et 'compteur: JOUR 1/30'."""
    titre, scenes, shorts, compteur_tete = dossier.name, [], [], ""
    for ligne in (dossier / "script.md").read_text(encoding="utf-8").splitlines():
        s = ligne.strip()
        if s.startswith("# ") and titre == dossier.name:
            titre = s[2:].strip()
        elif s.lower().startswith("short:"):
            m = re.match(r"short:\s*(\d+)\s*-\s*(\d+)\s*\|?\s*(.*)", s, re.I)
            if m:
                shorts.append(Short(int(m[1]), int(m[2]), m[3].strip()))
        elif s.lower().startswith("compteur:") and not scenes:
            compteur_tete = s.split(":", 1)[1].strip()
        elif s.startswith("- "):
            scenes.append(Scene(n=len(scenes) + 1, texte=s[2:].strip()))
        elif s.startswith(">") and scenes:
            m = re.match(r">\s*(\w+)\s*:\s*(.*)", s)
            if not m:
                continue
            cle, val, sc = m[1].lower(), m[2].strip(), scenes[-1]
            if cle == "visuel":
                sc.visuel = val
            elif cle == "effet":
                sc.effet = val
            elif cle == "image":
                sc.image = val
            elif cle == "plan":
                sc.plan = val
            elif cle == "cadrage":
                v = [min(max(float(x), 0.0), 1.0) for x in val.split()]  # « 0.6 » ou « 0.6 0.75 » (horizontal, vertical)
                sc.cadrage, sc.cadrage_y = v[0], v[1] if len(v) > 1 else sc.cadrage_y
            elif cle == "fort":
                sc.fort = val
            elif cle == "texte":
                sc.texte_pos = val.lower()
            elif cle == "compteur":
                sc.compteur = val
            elif cle == "impact":
                sc.impact = val.lower() in ("oui", "yes", "1", "true", "")
            elif cle == "debut":
                sc.debut_clip = float(val.replace(",", "."))
    if not scenes:
        raise SystemExit("Aucune scène trouvée : les phrases à lire doivent commencer par '- '.")
    courant = compteur_tete  # un « > compteur: » vaut pour sa scène et les suivantes
    for sc in scenes:
        if sc.effet not in EFFETS and sc.effet != "case":  # « case » : montage manga
            sc.effet = random.Random(sc.n).choice(EFFETS[:6])
        if sc.compteur:
            courant = "" if sc.compteur.lower() in ("non", "aucun", "off") else sc.compteur
        sc.compteur = courant
    return titre, scenes, shorts


def est_perso(sc: Scene) -> bool:
    """Scène prévue avec un plan filmé par toi (« > plan: » ou visuel « PERSO: »)."""
    return bool(sc.plan) or sc.visuel.upper().startswith("PERSO:")


def _chercher(dossier_: Path, nom: str) -> Path | None:
    """Trouve un fichier par son nom, sans tenir compte des majuscules ni de l'extension .heic convertie."""
    p = dossier_ / nom
    if p.exists():
        return p
    if not dossier_.is_dir():
        return None
    nom_l = nom.lower()
    for f in dossier_.iterdir():
        if f.name.lower() == nom_l:
            return f
    return None


def trouver_media(dossier: Path, sc: Scene) -> Path | None:
    imgs = dossier / "images"
    if sc.plan:
        return _chercher(dossier / "rushes", sc.plan)
    if sc.image:
        p = (imgs / sc.image).resolve()
        return p if p.exists() else _chercher(imgs, sc.image)
    for ext in EXT_VIDEOS + EXT_IMAGES:  # un extrait vidéo passe avant une image
        for nom in (f"{sc.n:02d}{ext}", f"{sc.n}{ext}", f"{sc.n:03d}{ext}"):
            if (imgs / nom).exists():
                return imgs / nom
    return None


# ---------------------------------------------------------------- audio
def resserrer_pauses(x: np.ndarray, sr: int, garde: float = 0.42, seuil_db: float = -38.0) -> np.ndarray:
    """Ramène les pauses trop longues à « garde » secondes (rythme plus serré), sans toucher aux mots."""
    pas = sr // 100
    n = len(x) // pas
    rms = np.sqrt(np.mean(x[:n * pas].reshape(n, pas) ** 2, axis=1) + 1e-12)
    parle = np.flatnonzero(20 * np.log10(rms) > seuil_db)
    if not len(parle):
        return x
    fondu, morceaux = pas, []
    rampe = np.linspace(0, 1, fondu, dtype=np.float32)
    debut = max(parle[0] - 10, 0)
    bornes = []
    for a, b in zip(parle[:-1], parle[1:]):
        if (b - a) / 100 > garde + 0.08:  # on garde plus après le mot (fin douce) qu'avant le suivant
            bornes.append((debut, a + int(garde * 60)))
            debut = b - int(garde * 40)
    bornes.append((debut, min(parle[-1] + 30, n)))
    for a, b in bornes:
        m = x[a * pas:b * pas].copy()
        if len(m) > 2 * fondu:
            m[:fondu] *= rampe
            m[-fondu:] *= rampe[::-1]
        morceaux.append(m)
    return np.concatenate(morceaux)


def preparer_audio(dossier: Path) -> Path:
    sources = [p for p in sorted((dossier / "audio").glob("voix.*")) if "propre" not in p.name]
    if not sources:
        raise SystemExit(f"Pas d'audio : dépose ton enregistrement dans {dossier}/audio/voix.m4a (ou .wav/.mp3)")
    src, sortie = sources[0], dossier / "rendu" / "voix_propre.wav"
    sortie.parent.mkdir(exist_ok=True)
    if sortie.exists() and sortie.stat().st_mtime > src.stat().st_mtime:
        return sortie
    info(f"Nettoyage de la voix ({src.name}) : coupe-bas, débruitage, compression, volume YouTube")
    # niveau d'origine -> gain fixe, pour que les seuils marchent aussi avec une voix enregistrée doucement
    mesure = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-i", str(src), "-af", "ebur128", "-f", "null", "-"],
                            capture_output=True, text=True).stderr
    niveau = re.findall(r"I:\s+(-?[\d.]+) LUFS", mesure)
    gain = min(max(-20 - float(niveau[-1]), -20), 30) if niveau else 0
    sr = 48000
    brut = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(src), "-af",
                           f"highpass=f=80,volume={gain:.1f}dB,alimiter=limit=0.95:level=0",
                           "-f", "f32le", "-ac", "1", "-ar", str(sr), "-"], capture_output=True, check=True).stdout
    serre = resserrer_pauses(np.frombuffer(brut, dtype=np.float32), sr)
    filtres = ("afftdn=nr=6:nf=-50,"
               # voix : un peu de grave (chaleur), moins de « boîte », plus de présence, sifflantes adoucies
               "equalizer=f=130:t=q:w=1:g=2.5,equalizer=f=380:t=q:w=1.2:g=-2.5,equalizer=f=3500:t=q:w=1:g=2.5,deesser=i=0.3,"
               "acompressor=threshold=-20dB:ratio=2.2:attack=12:release=120:makeup=1.5,"
               "loudnorm=I=-12.5:TP=-1.5:LRA=7,alimiter=limit=0.9:level=0")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "-",
                    "-af", filtres, "-ar", str(sr), "-ac", "1", str(sortie)], input=serre.tobytes(), check=True)
    return sortie


def silences(audio: Path) -> list[float]:
    r = subprocess.run(["ffmpeg", "-i", str(audio), "-af", "silencedetect=n=-35dB:d=0.25",
                        "-f", "null", "-"], capture_output=True, text=True)
    debuts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", r.stderr)]
    fins = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r.stderr)]
    return [(a + b) / 2 for a, b in zip(debuts, fins)]


def transcrire(audio: Path, cache: Path) -> list[tuple[str, float, float]] | None:
    if cache.exists() and cache.stat().st_mtime > audio.stat().st_mtime:
        return [tuple(x) for x in json.loads(cache.read_text())]
    try:
        import os
        os.environ.setdefault("HF_HUB_DISABLE_XET", "1")  # téléchargement classique (le serveur Xet peut être bloqué)
        from faster_whisper import WhisperModel
        info("Transcription mot à mot (Whisper)…")
        modele = WhisperModel("small", device="cpu", compute_type="int8")
        # Décodage par ffmpeg : le lecteur interne de faster-whisper casse avec PyAV 19
        brut = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(audio), "-f", "f32le", "-ac", "1",
                               "-ar", "16000", "-"], capture_output=True, check=True).stdout
        segs, _ = modele.transcribe(np.frombuffer(brut, dtype=np.float32), language="fr",
                                    word_timestamps=True, vad_filter=True)
        mots = []
        for w in (w for s in segs for w in s.words):
            t = w.word.strip()
            if mots and t[:1] in "'’-" and t:  # Whisper coupe « d'avoir » en « d » + « 'avoir »
                mots[-1] = (mots[-1][0] + t, mots[-1][1], w.end)
            else:
                mots.append((t, w.start, w.end))
        cache.write_text(json.dumps(mots, ensure_ascii=False))
        return mots
    except Exception as e:  # modèle indisponible (réseau) -> mode approximatif
        info(f"Whisper indisponible ({type(e).__name__}) : synchro approximative sur les pauses de la voix")
        return None


def synchroniser(scenes: list[Scene], audio: Path, dossier: Path) -> float:
    total = duree_media(audio)
    tokens = []  # (scene_idx, mot affiché, mot normalisé)
    for i, sc in enumerate(scenes):
        for m in sc.texte.split():
            tokens.append((i, m, normaliser(m)))
    temps: list[tuple[float, float] | None] = [None] * len(tokens)

    asr = transcrire(audio, dossier / "rendu" / "transcription.json")
    if asr:
        a_norm = [normaliser(w) for w, _, _ in asr]
        sm = difflib.SequenceMatcher(None, [t[2] for t in tokens], a_norm, autojunk=False)
        for bloc in sm.get_matching_blocks():
            for k in range(bloc.size):
                _, t0, t1 = asr[bloc.b + k]
                temps[bloc.a + k] = (t0, t1)
    else:
        # Répartition proportionnelle au nombre de lettres, recalée sur les pauses
        pauses = silences(audio)
        poids = [max(len(t[2]), 1) + 2 for t in tokens]
        cumul, acc = [], 0
        for p in poids:
            cumul.append(acc)
            acc += p
        for k in range(len(tokens)):
            temps[k] = (cumul[k] / acc * total, (cumul[k] + poids[k]) / acc * total)
        for i in range(1, len(scenes)):
            k = next(j for j, t in enumerate(tokens) if t[0] == i)
            t = temps[k][0]
            proches = [p for p in pauses if abs(p - t) < 1.5]
            if proches:
                cible = min(proches, key=lambda p: abs(p - t))
                decal = cible - t
                # décale la scène i et ce qui suit, puis on réétale plus bas
                for j in range(k, len(tokens)):
                    temps[j] = (temps[j][0] + decal, temps[j][1] + decal)
        temps = [(max(0, min(a, total)), max(0, min(b, total))) for a, b in temps]

    # Interpolation des mots non reconnus
    connus = [k for k, t in enumerate(temps) if t]
    if not connus:
        raise SystemExit("Impossible d'aligner le script sur l'audio : vérifie que tu as lu le bon script.")
    for k in range(len(tokens)):
        if temps[k] is None:
            avant = max((j for j in connus if j < k), default=None)
            apres = min((j for j in connus if j > k), default=None)
            ta = temps[avant][1] if avant is not None else 0.0
            tb = temps[apres][0] if apres is not None else total
            ia = avant if avant is not None else -1
            ib = apres if apres is not None else len(tokens)
            f0, f1 = (k - ia) / (ib - ia), (k - ia + 1) / (ib - ia)
            temps[k] = (ta + (tb - ta) * f0 * 0.98, ta + (tb - ta) * f1 * 0.98)

    for i, sc in enumerate(scenes):
        ks = [k for k, t in enumerate(tokens) if t[0] == i]
        sc.mots = [(tokens[k][1], temps[k][0], temps[k][1]) for k in ks]
        sc.t0 = 0.0 if i == 0 else sc.mots[0][1] - 0.08
    for i, sc in enumerate(scenes):
        sc.t1 = scenes[i + 1].t0 if i + 1 < len(scenes) else total
        if sc.t1 - sc.t0 < 0.4:
            sc.t1 = sc.t0 + 0.4
    return total


# ---------------------------------------------------------------- visuels
def police(taille: int, nom: str = "Anton-Regular.ttf") -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(str(POLICES / nom), taille)
    except OSError:
        return ImageFont.truetype("DejaVuSans-Bold.ttf", taille)


def carte_provisoire(sc: Scene, W: int, H: int) -> Image.Image:
    """Visuel provisoire quand l'image de la scène manque encore."""
    rng = random.Random(sc.n)
    teinte = rng.choice([(20, 24, 48), (40, 12, 18), (12, 30, 34), (30, 20, 40)])
    img = Image.new("RGB", (W, H), teinte)
    d = ImageDraw.Draw(img)
    for r in range(max(W, H), 0, -12):  # halo radial
        c = tuple(min(255, int(v + (1 - r / max(W, H)) * 60)) for v in teinte)
        d.ellipse([W / 2 - r, H / 2 - r * 0.7, W / 2 + r, H / 2 + r * 0.7], fill=c)
    d.text((W * 0.12, H * 0.08), f"SCÈNE {sc.n:02d}", font=police(int(H * 0.07)), fill=(255, 200, 60))
    lignes, ligne = [], ""
    for mot in (re.sub(r"^\s*(GEN|PERSO)\s*:\s*", "", sc.visuel, flags=re.I) or sc.texte).split():
        if len(ligne + mot) > (28 if W > H else 14):
            lignes.append(ligne)
            ligne = ""
        ligne += mot + " "
    lignes.append(ligne)
    f = police(int(H * 0.045), "Montserrat-ExtraBold.ttf")
    for j, l in enumerate(lignes[:6]):
        d.text((W * 0.12, H * 0.22 + j * H * 0.065), l.strip(), font=f, fill=(235, 235, 235))
    bas = f"plan perso : rushes/{sc.plan}" if sc.plan else (
        "plan perso à filmer" if est_perso(sc) else "à fournir : images/%02d.jpg" % sc.n)
    d.text((W * 0.12, H * 0.88), bas, font=police(int(H * 0.035), "Montserrat-ExtraBold.ttf"), fill=(150, 150, 150))
    return img


def couvrir(img: Image.Image, W: int, H: int, marge: float, cadrage: float = 0.5) -> Image.Image:
    """Redimensionne pour remplir W*marge x H*marge, en gardant le point « cadrage » le plus au centre possible."""
    img = img.convert("RGB")
    Wm, Hm = int(W * marge), int(H * marge)
    s = max(Wm / img.width, Hm / img.height)
    img = img.resize((math.ceil(img.width * s), math.ceil(img.height * s)), Image.LANCZOS)
    x = int(min(max(img.width * cadrage - Wm / 2, 0), img.width - Wm))
    y = (img.height - Hm) // 2
    return img.crop((x, y, x + Wm, y + Hm))


def filtre_video(media: Path, sc: Scene, W: int, H: int, d: float) -> str:
    """Graphe ffmpeg d'un plan vidéo : plein cadre (un plan horizontal est recadré au centre dans un Short),
    sauf un plan vertical dans la vidéo 16:9 -> plan entier au centre sur fond flouté.
    Puis léger glissement de caméra (Ken Burns), flash si impact, étalonnage."""
    info_v = sonder_video(media)
    w, h = info_v["largeur"] or W, info_v["hauteur"] or H
    tete = f"fps={FPS},setsar=1"
    if info_v["hdr"]:  # vidéo HDR d'iPhone : retour en couleurs normales (sinon image délavée)
        tete = ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=hable:desat=0,"
                "zscale=t=bt709:m=bt709:r=tv,format=yuv420p," + tete)
    m = 1.06  # marge pour le glissement
    Wm, Hm = int(W * m) // 2 * 2, int(H * m) // 2 * 2
    portrait_src, portrait_cible = w < h, W < H
    if portrait_src and not portrait_cible and orientation(w, h) != "carrée":
        avant = f"scale=-2:{Hm}"  # plan vertical dans la vidéo 16:9 : plan entier en hauteur
        corps = (f"[0:v]{tete},split=2[f][a];"
                 f"[f]scale={Wm}:{Hm}:force_original_aspect_ratio=increase,crop={Wm}:{Hm},"
                 f"gblur=sigma=30,eq=brightness=-0.22:saturation=0.8[fond];"
                 f"[a]{avant}[net];[fond][net]overlay=(W-w)/2:(H-h)/2[c]")
    else:
        corps = f"[0:v]{tete},scale={Wm}:{Hm}:force_original_aspect_ratio=increase,crop={Wm}:{Hm}[c]"
    # glissement lent d'un coin vers l'autre (sens selon la scène), sans saccade de zoom
    sens = sc.n % 4
    fx = f"(t/{d:.3f})" if sens in (0, 1) else f"(1-t/{d:.3f})"
    fy = f"(t/{d:.3f})" if sens in (0, 2) else f"(1-t/{d:.3f})"
    flash = ",fade=t=in:st=0:d=0.18:color=white" if sc.impact else ""
    return (f"{corps};[c]tpad=stop_mode=clone:stop_duration={d:.2f},"
            f"crop={W}:{H}:x='(iw-ow)*{fx}':y='(ih-oh)*{fy}'{flash},{ETALONNAGE},format=yuv420p[v]")


def rendre_scene(args: tuple) -> Path:
    media, sc_dict, W, H, sortie = args
    sc = Scene(**{k: v for k, v in sc_dict.items() if k != "mots"})
    d = max(sc.t1 - sc.t0, 0.4)
    n_img = max(1, round(d * FPS))
    enc = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS)]

    if media and media.suffix.lower() in EXT_VIDEOS:
        run(["ffmpeg", "-y", "-ss", str(sc.debut_clip), "-i", str(media), "-t", f"{n_img / FPS:.3f}",
             "-filter_complex", filtre_video(media, sc, W, H, d), "-map", "[v]", "-an", *enc, str(sortie)])
        return sortie

    marge = 1.18
    source = ImageOps.exif_transpose(Image.open(media)) if media else carte_provisoire(sc, W, H)
    base = couvrir(source, W, H, marge, sc.cadrage)
    Wb, Hb = base.size
    rng = random.Random(sc.n * 7)
    proc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                             "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-vf", ETALONNAGE, *enc, str(sortie)],
                            stdin=subprocess.PIPE)
    for i in range(n_img):
        p = i / max(n_img - 1, 1)
        p = p * p * (3 - 2 * p) * 0.6 + p * 0.4  # mouvement doux
        z0, z1 = {"zoom_in": (1.0, 1.15), "zoom_out": (1.15, 1.0)}.get(sc.effet, (1.08, 1.08))
        if sc.effet == "fixe":
            z0 = z1 = 1.02
        z = z0 + (z1 - z0) * p
        cw = Wb / z
        ch = Hb / z
        libre_x, libre_y = Wb - cw, Hb - ch
        fx, fy = 0.5, 0.5
        if sc.effet == "pan_gauche":
            fx = 1 - p
        elif sc.effet == "pan_droite":
            fx = p
        elif sc.effet == "monte":
            fy = 1 - p
        elif sc.effet == "descend":
            fy = p
        x, y = libre_x * fx, libre_y * fy
        if sc.impact and i < FPS * 0.35:  # tremblement d'impact
            force = (1 - i / (FPS * 0.35)) * W * 0.012
            x = min(max(0, x + rng.uniform(-force, force)), libre_x)
            y = min(max(0, y + rng.uniform(-force, force)), libre_y)
        # transformation affine sous-pixel = mouvement fluide sans saccade
        cadre = base.transform((W, H), Image.AFFINE, (cw / W, 0, x, 0, ch / H, y), resample=Image.BICUBIC)
        if sc.impact and i < 4:  # flash blanc
            cadre = Image.blend(cadre, Image.new("RGB", (W, H), (255, 255, 255)), 0.85 - i * 0.2)
        proc.stdin.write(cadre.tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise SystemExit(f"Échec du rendu de la scène {sc.n}")
    return sortie


def rendre_plans(dossier: Path, scenes: list[Scene], fmt: str, travail: Path) -> Path:
    W, H = FORMATS[fmt]
    travail.mkdir(parents=True, exist_ok=True)
    taches, manquantes = [], []
    for sc in scenes:
        media = trouver_media(dossier, sc)
        if media is None:
            manquantes.append(sc.n)
        d = {k: v for k, v in sc.__dict__.items() if k != "mots"}
        taches.append((media, d, W, H, travail / f"plan_{sc.n:03d}.mp4"))
    if manquantes:
        info(f"{len(manquantes)} visuel(s) manquant(s) → cartes provisoires : scènes {manquantes}")
    info(f"Rendu de {len(taches)} plans en {W}x{H}…")
    with mp.Pool(max(1, mp.cpu_count())) as pool:
        plans = pool.map(rendre_scene, taches)
    liste = travail / "plans.txt"
    liste.write_text("".join(f"file '{p.name}'\n" for p in plans))
    muette = travail / "video_muette.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(liste), "-c", "copy", str(muette)])
    return muette


# ---------------------------------------------------------------- sous-titres
def ass_temps(t: float) -> str:
    t = max(t, 0)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def ecrire_sous_titres(scenes: list[Scene], fmt: str, sortie: Path, decalage: float = 0.0) -> None:
    W, H = FORMATS[fmt]
    taille, marge_v, align = (62, 90, 2) if fmt == "long" else (76, 560, 2)
    entete = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Mot,Montserrat Thin ExtraBold,{taille},&H00FFFFFF,&H00FFFFFF,&H64000000,&H78000000,0,0,0,0,100,100,0,0,1,2,2,{align},90,90,{marge_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lignes = []
    for sc in scenes:
        mots = sc.mots
        # groupes de 1 à 3 mots, coupés sur la ponctuation
        groupes, g = [], []
        for m in mots:
            if g and len(" ".join(w for w, _, _ in g + [m])) > (20 if fmt == "short" else 38):
                groupes.append(g)  # une seule ligne à l'écran
                g = []
            g.append(m)
            if len(g) == (4 if fmt == "short" else 6) or re.search(r"[.,!?;:…]$", m[0]):
                groupes.append(g)
                g = []
        if g:
            groupes.append(g)
        for gi, g in enumerate(groupes):
            fin_groupe = groupes[gi + 1][0][1] if gi + 1 < len(groupes) else sc.t1
            fin_groupe = min(fin_groupe, g[-1][2] + 0.6)
            if fin_groupe > g[0][1]:
                texte = " ".join(w for w, _, _ in g)
                lignes.append(f"Dialogue: 0,{ass_temps(g[0][1] - decalage)},{ass_temps(fin_groupe - decalage)},Mot,,0,0,0,,{texte}")
    sortie.write_text(entete + "\n".join(lignes) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- compteur « JOUR X/30 »
def badge_compteur(texte: str, fmt: str, sortie: Path) -> Path:
    """Compteur discret : texte blanc avec une ombre douce, sans cadre."""
    f = police(40 if fmt == "long" else 50, "Montserrat-ExtraBold.ttf")
    w, h = int(f.getlength(texte)) + 40, int(f.size * 1.3) + 40
    ombre = Image.new("L", (w, h), 0)
    ImageDraw.Draw(ombre).text((20, 20), texte, font=f, fill=190)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    img.putalpha(ombre.filter(ImageFilter.GaussianBlur(6)))
    ImageDraw.Draw(img).text((20, 20), texte, font=f, fill=(255, 255, 255, 255))
    img.save(sortie)
    return sortie


def badges_pour(scenes: list[Scene], fmt: str, dossier_tmp: Path) -> list[tuple[Path, float, float]]:
    """Regroupe les scènes consécutives qui ont le même compteur : (image du badge, début, fin)."""
    segments: list[list] = []
    for sc in scenes:
        if not sc.compteur:
            continue
        if segments and segments[-1][0] == sc.compteur and abs(segments[-1][2] - sc.t0) < 0.05:
            segments[-1][2] = sc.t1
        else:
            segments.append([sc.compteur, sc.t0, sc.t1])
    dossier_tmp.mkdir(parents=True, exist_ok=True)
    sortie = []
    for k, (txt, a, b) in enumerate(segments):
        png = badge_compteur(txt, fmt, dossier_tmp / f"badge_{fmt}_{k:02d}.png")
        sortie.append((png, max(a, 0.0), b))
    return sortie


# ---------------------------------------------------------------- bruitages
def sfx_par_defaut() -> dict[str, Path]:
    """Génère des bruitages simples et libres de droits s'il n'y en a pas dans sfx/."""
    dossier = RACINE / "sfx"
    dossier.mkdir(exist_ok=True)
    sr = 48000
    fichiers = {"whoosh": dossier / "whoosh.wav", "impact": dossier / "impact.wav"}
    if not fichiers["whoosh"].exists():
        t = np.linspace(0, 0.7, int(sr * 0.7), endpoint=False)
        bruit = np.random.default_rng(1).normal(0, 1, t.size)
        env = np.sin(np.pi * t / 0.7) ** 2
        # filtre passe-bande glissant approximé par lissage variable
        sortie, prec = np.zeros_like(bruit), 0.0
        for i, v in enumerate(bruit):
            a = 0.02 + 0.25 * (i / bruit.size)
            prec = prec + a * (v - prec)
            sortie[i] = prec
        ecrire_wav(fichiers["whoosh"], sortie * env, sr)
    if not fichiers["impact"].exists():
        t = np.linspace(0, 1.2, int(sr * 1.2), endpoint=False)
        freq = 70 * np.exp(-t * 2.5) + 38
        boom = np.sin(2 * np.pi * np.cumsum(freq) / sr) * np.exp(-t * 3.2)
        clic = np.random.default_rng(2).normal(0, 1, t.size) * np.exp(-t * 60) * 0.5
        ecrire_wav(fichiers["impact"], boom + clic, sr)
    return fichiers


def ecrire_wav(path: Path, signal: np.ndarray, sr: int) -> None:
    import wave
    s = signal / (np.max(np.abs(signal)) + 1e-9) * 0.9
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((s * 32767).astype(np.int16).tobytes())


def musique_de_fond(dossier: Path) -> Path | None:
    for p in [*sorted((dossier / "audio").glob("musique.*")), *sorted((RACINE / "musique").glob("*.*"))]:
        if p.suffix.lower() in (".mp3", ".wav", ".m4a", ".ogg", ".flac"):
            return p
    return None


# ---------------------------------------------------------------- assemblage
def assembler(muette: Path, voix: Path, scenes: list[Scene], ass: Path, sortie: Path,
              musique: Path | None, debut_audio: float = 0.0, duree: float | None = None,
              badges: list[tuple[Path, float, float]] | None = None, fmt: str = "long",
              bruits: list[tuple[float, str, float]] | None = None, brouillon: bool = False) -> None:
    sfx = sfx_par_defaut()
    entrees = ["-i", str(muette), "-ss", f"{debut_audio:.3f}"]
    if duree:
        entrees += ["-t", f"{duree:.3f}"]
    entrees += ["-i", str(voix)]
    graphe, mix = ["[1:a]aformat=channel_layouts=stereo,volume=1.0[voix]"], ["[voixd]"]
    idx = 2
    if musique:
        entrees += ["-stream_loop", "-1", "-i", str(musique)]
        graphe.append(f"[{idx}:a]aformat=channel_layouts=stereo,volume=0.22[mus]")
        graphe.append("[voix]asplit=2[voixd][voixsc]")
        graphe.append("[mus][voixsc]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[musd]")
        mix.append("[musd]")
        idx += 1
    else:
        graphe[-1] = graphe[-1].replace("[voix]", "[voixd]")
    # bruitage seulement sur les scènes marquées « > impact: oui »
    if bruits is None:
        bruits = [(sc.t0 - (0 if fmt == "short" else debut_audio), "impact", 0.55) for sc in scenes if sc.impact]
    for t, nom, vol in bruits:
        if t < 0:
            continue
        entrees += ["-i", str(sfx[nom])]
        ms = int(max(t - (0.35 if nom == "whoosh" else 0), 0) * 1000)
        graphe.append(f"[{idx}:a]aformat=channel_layouts=stereo,volume={vol},adelay={ms}|{ms}[s{idx}]")
        mix.append(f"[s{idx}]")
        idx += 1
    graphe.append(f"{''.join(mix)}amix=inputs={len(mix)}:duration=first:normalize=0,alimiter=limit=0.95[a]")
    flux = "[0:v]"
    W, H = FORMATS[fmt]
    bx, by = (40, 36) if fmt == "long" else (48, int(H * 0.11))  # sous la barre de recherche des Shorts
    for j, (png, a, b) in enumerate(badges or []):
        entrees += ["-i", str(png)]
        graphe.append(f"{flux}[{idx}:v]overlay={bx}:{by}:enable='between(t,{a:.3f},{b:.3f})'[vb{j}]")
        flux = f"[vb{j}]"
        idx += 1
    graphe.append(f"{flux}ass='{ass.as_posix()}':fontsdir='{POLICES.as_posix()}'{',scale=720:-2' if brouillon else ''}[v]")
    run(["ffmpeg", "-y", *entrees, "-filter_complex", ";".join(graphe), "-map", "[v]", "-map", "[a]",
         "-c:v", "libx264", "-preset", "veryfast" if brouillon else "medium", "-crf", "23" if brouillon else "19",
         "-maxrate", "3M" if brouillon else "10M", "-bufsize", "6M" if brouillon else "20M", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(sortie)])


def planche_controle(video: Path, scenes: list[Scene], sortie: Path, decalage: float = 0.0) -> None:
    """Planche d'images (milieu de chaque scène) pour vérifier le montage d'un coup d'œil."""
    vignettes = []
    tmp = sortie.parent / "_ctrl.jpg"
    for sc in scenes[:48]:
        t = (sc.t0 + sc.t1) / 2 - decalage
        run(["ffmpeg", "-y", "-ss", f"{max(t, 0):.2f}", "-i", str(video), "-frames:v", "1",
             "-vf", "scale=480:-2", str(tmp)])
        vignettes.append(Image.open(tmp).copy())
    tmp.unlink(missing_ok=True)
    if not vignettes:
        return
    w, h = vignettes[0].size
    cols = 6 if w > h else 8
    rows = math.ceil(len(vignettes) / cols)
    planche = Image.new("RGB", (cols * w, rows * h), (0, 0, 0))
    for k, v in enumerate(vignettes):
        planche.paste(v, ((k % cols) * w, (k // cols) * h))
    planche.save(sortie, quality=85)


# ---------------------------------------------------------------- commandes
def cmd_nouvelle(nom: str) -> None:
    d = RACINE / "videos" / nom
    if d.exists():
        raise SystemExit(f"{d} existe déjà")
    for sous in ("images", "audio", "rushes", "rendu"):
        (d / sous).mkdir(parents=True)
    shutil.copy(RACINE / "docs" / "modele-script.md", d / "script.md")
    print(f"Créé : {d}")


def cmd_lecture(dossier: Path) -> None:
    titre, scenes, _ = lire_script(dossier)
    (dossier / "rendu").mkdir(exist_ok=True)
    texte = "\n\n".join(sc.texte for sc in scenes)
    (dossier / "rendu" / "texte_a_lire.txt").write_text(f"{titre}\n\n{texte}\n", encoding="utf-8")
    lignes = [f"# Visuels à trouver — {titre}\n", "| Fichier | Type | Effet | Visuel recherché | Phrase |",
              "|---|---|---|---|---|"]
    for sc in scenes:
        ok = "✅" if trouver_media(dossier, sc) else "⬜"
        fichier = f"rushes/{sc.plan}" if sc.plan else (sc.image or f"{sc.n:02d}.jpg")
        genre = "🎥 perso" if est_perso(sc) else "🖼️ générée"
        lignes.append(f"| {ok} {fichier} | {genre} | {sc.effet}{' 💥' if sc.impact else ''} | {sc.visuel} | {sc.texte[:70]} |")
    (dossier / "rendu" / "visuels.md").write_text("\n".join(lignes) + "\n", encoding="utf-8")
    mots = len(texte.split())
    print(f"{len(scenes)} scènes, {mots} mots ≈ {mots / 150:.1f} min de voix")
    print(f"→ {dossier}/rendu/texte_a_lire.txt   (à lire au micro)")
    print(f"→ {dossier}/rendu/visuels.md         (liste des images)")


def preparer(dossier: Path):
    titre, scenes, shorts = lire_script(dossier)
    voix = preparer_audio(dossier)
    total = synchroniser(scenes, voix, dossier)
    info(f"{len(scenes)} scènes synchronisées sur {total / 60:.1f} min de voix")
    return titre, scenes, shorts, voix


def preparer_brouillon(dossier: Path):
    """Sans enregistrement : durée des mots estimée et voix muette, pour juger images et rythme avant d'enregistrer."""
    titre, scenes, shorts = lire_script(dossier)
    t = 0.15
    for sc in scenes:
        sc.t0, sc.mots = max(t - 0.08, 0.0), []
        for m in sc.texte.split():
            d = 0.13 + 0.042 * len(normaliser(m))
            sc.mots.append((m, t, t + d))
            t += d + (0.42 if m[-1] in ".!?…" else 0.22 if m[-1] in ",;:" else 0.03)
    for a, b in zip(scenes, scenes[1:]):
        a.t1 = b.t0
    scenes[-1].t1 = t
    voix = dossier / "rendu" / "voix_muette.wav"
    voix.parent.mkdir(exist_ok=True)
    ecrire_wav(voix, np.zeros(int(t * 48000), dtype=np.float32), 48000)
    return titre, scenes, shorts, voix


def cmd_etat() -> None:
    """Où en est chaque vidéo, et la prochaine chose à faire."""
    import manga
    for d in sorted((RACINE / "videos").iterdir()):
        if not (d / "script.md").exists():
            continue
        titre, scenes, _ = lire_script(d)
        court = d.name.startswith("s")
        voix = [p for p in (d / "audio").glob("voix.*") if "propre" not in p.name]
        manque = [sc.n for sc in scenes if not (manga.images_de(d, sc.n) if court else trouver_media(d, sc))]
        rendu = d / "rendu" / ("short_01.mp4" if court else f"{d.name}.mp4")
        publie = (d / "publication.md").exists()
        if manque:
            suite = f"visuels à trouver pour {len(manque)} phrases"
        elif not voix:
            suite = "TOI : enregistrer la voix"
        elif not rendu.exists() or rendu.stat().st_mtime < voix[0].stat().st_mtime:
            suite = f"lancer le montage (monter.py {'shorts' if court else 'tout'} videos/{d.name})"
        elif not publie:
            suite = "écrire publication.md"
        else:
            suite = "TOI : regarder, valider, publier"
        ok = lambda x: "✅" if x else "⬜"
        print(f"\n{titre}  [{d.name}]\n  script ✅  visuels {len(scenes) - len(manque)}/{len(scenes)}  voix {ok(voix)}  "
              f"montage {ok(rendu.exists())}  textes {ok(publie)}\n  → {suite}")


def cmd_video(dossier: Path, prep=None) -> None:
    titre, scenes, _, voix = prep or preparer(dossier)
    rendu = dossier / "rendu"
    muette = rendre_plans(dossier, scenes, "long", rendu / "_travail_long")
    ass = rendu / "sous_titres_long.ass"
    ecrire_sous_titres(scenes, "long", ass)
    sortie = rendu / f"{dossier.name}.mp4"
    info("Assemblage : voix + musique + bruitages + sous-titres…")
    assembler(muette, voix, scenes, ass, sortie, musique_de_fond(dossier),
              badges=badges_pour(scenes, "long", rendu / "_travail_long"), fmt="long")
    planche_controle(sortie, scenes, rendu / "controle_long.jpg")
    shutil.rmtree(rendu / "_travail_long", ignore_errors=True)
    print(f"✅ Vidéo : {sortie}  ({duree_media(sortie) / 60:.1f} min)")


def cmd_shorts(dossier: Path, prep=None, nom: str = "short") -> None:
    titre, scenes, shorts, voix = prep or preparer(dossier)
    if not shorts:
        print("Aucun short défini : ajoute 'short: 3-12 | Titre' en tête du script.")
        return
    rendu = dossier / "rendu"
    for k, sh in enumerate(shorts, 1):
        sel = [sc for sc in scenes if sh.de <= sc.n <= sh.a]
        if not sel:
            continue
        debut, fin = sel[0].t0, sel[-1].t1
        if sel[-1] is not scenes[-1]:
            fin = sel[-1].mots[-1][2] + 0.5  # coupe juste après la dernière phrase
        decal = [Scene(**{**sc.__dict__, "t0": sc.t0 - debut, "t1": min(sc.t1, fin) - debut,
                          "mots": [(m, a - debut, b - debut) for m, a, b in sc.mots]}) for sc in sel]
        decal[0].t0 = 0.0
        if fin - debut > 180:
            info(f"⚠ Short {k} dure {fin - debut:.0f}s : YouTube limite les Shorts à 3 min (idéal : moins de 60 s)")
        travail, bruits = rendu / f"_travail_short{k}", None
        ass = rendu / f"sous_titres_short{k}.ass"
        if any((dossier / d).glob("[0-9]*") for d in ("manga", "planches", "extraits")):
            import manga
            muette, bruits = manga.rendre_tout(dossier, decal, travail)
            credit = dossier / "planches" / "credit.txt"
            manga.sous_titres(decal, ass, credit.read_text(encoding="utf-8").strip() if credit.exists() else "")
        else:
            muette = rendre_plans(dossier, decal, "short", travail)
            ecrire_sous_titres(decal, "short", ass)
        sortie = rendu / f"{nom}_{k:02d}.mp4"
        assembler(muette, voix, decal, ass, sortie, musique_de_fond(dossier), debut, fin - debut,
                  badges=badges_pour(decal, "short", rendu / f"_travail_short{k}"), fmt="short", bruits=bruits,
                  brouillon=nom == "brouillon")
        planche_controle(sortie, decal, rendu / f"controle_{nom}{k}.jpg")
        shutil.rmtree(rendu / f"_travail_short{k}", ignore_errors=True)
        print(f"✅ Short {k} « {sh.titre} » : {sortie}  ({duree_media(sortie):.0f}s)")


def main() -> None:
    ap = argparse.ArgumentParser(description="Montage automatique de la chaîne")
    ap.add_argument("commande", choices=["etat", "nouvelle", "lecture", "brouillon", "video", "shorts", "tout"])
    ap.add_argument("cible", nargs="?", default="", help="nom de la nouvelle vidéo, ou dossier videos/NNN-...")
    a = ap.parse_args()
    if a.commande == "etat":
        return cmd_etat()
    if not a.cible:
        ap.error("indique le dossier de la vidéo")
    if a.commande == "nouvelle":
        return cmd_nouvelle(a.cible)
    dossier = Path(a.cible).resolve()
    if not (dossier / "script.md").exists():
        raise SystemExit(f"Pas de script.md dans {dossier}")
    if a.commande == "lecture":
        return cmd_lecture(dossier)
    if a.commande == "brouillon":
        return cmd_shorts(dossier, preparer_brouillon(dossier), nom="brouillon")
    prep = preparer(dossier)
    if a.commande in ("video", "tout"):
        cmd_video(dossier, prep)
    if a.commande in ("shorts", "tout"):
        cmd_shorts(dossier, prep)


if __name__ == "__main__":
    main()
