#!/usr/bin/env python3
"""
Inventaire de tes plans « en vrac » pour les attribuer aux scènes du script.

    python3 outils/rushes.py videos/NNN-sujet

Lit videos/NNN-sujet/rushes/ (vidéos et photos du téléphone, noms quelconques) et produit :
    rushes/_index.md          tableau : n°, fichier, type, durée, orientation, résolution, description
    rushes/_planche_01.jpg…   planches de vignettes (3 instants par vidéo) numérotées

Les photos HEIC d'iPhone sont converties en JPG à côté de l'original (si pillow-heif est installé).
Les descriptions déjà écrites dans _index.md sont conservées quand on relance l'outil.
Dans le script, un plan s'appelle avec « > plan: IMG_1234.MOV » (et « > debut: 3.5 » si besoin).
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

sys.path.insert(0, str(Path(__file__).parent))
from monter import EXT_IMAGES, EXT_VIDEOS, HEIC_OK, orientation, police, sonder_video  # noqa: E402

PAR_PLANCHE = 8
CELL_W, CELL_H, ETIQ = 360, 240, 34


def vignette_video(path: Path, t: float) -> Image.Image | None:
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", str(path), "-frames:v", "1",
                        "-vf", f"scale={CELL_W}:{CELL_H}:force_original_aspect_ratio=decrease",
                        "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True)
    if r.returncode != 0 or not r.stdout:
        return None
    import io
    return Image.open(io.BytesIO(r.stdout)).convert("RGB")


def cellule(img: Image.Image | None, legende: str) -> Image.Image:
    c = Image.new("RGB", (CELL_W, CELL_H), (24, 24, 28))
    if img:
        img = img.copy()
        img.thumbnail((CELL_W, CELL_H))
        c.paste(img, ((CELL_W - img.width) // 2, (CELL_H - img.height) // 2))
    d = ImageDraw.Draw(c)
    d.rectangle([0, CELL_H - 26, 90, CELL_H], fill=(0, 0, 0))
    d.text((6, CELL_H - 25), legende, font=police(20), fill=(255, 210, 60))
    return c


def anciennes_descriptions(index: Path) -> dict[str, str]:
    if not index.exists():
        return {}
    desc = {}
    for ligne in index.read_text(encoding="utf-8").splitlines():
        cols = [c.strip() for c in ligne.strip().strip("|").split("|")]
        if len(cols) >= 7 and cols[0].isdigit():
            desc[cols[1].strip("`")] = cols[6]
    return desc


def main() -> None:
    ap = argparse.ArgumentParser(description="Inventaire des rushes d'une vidéo")
    ap.add_argument("dossier")
    a = ap.parse_args()
    rushes = Path(a.dossier).resolve() / "rushes"
    if not rushes.is_dir():
        raise SystemExit(f"Pas de dossier {rushes} : crée-le et mets-y tes plans.")

    # Conversion des HEIC en JPG (une fois)
    for f in sorted(rushes.iterdir()):
        if f.suffix.lower() in (".heic", ".heif"):
            jpg = f.with_suffix(".jpg")
            if HEIC_OK and not jpg.exists():
                ImageOps.exif_transpose(Image.open(f)).convert("RGB").save(jpg, quality=92)
                print(f"  HEIC converti : {f.name} → {jpg.name}")
            elif not HEIC_OK:
                print(f"  ⚠ {f.name} : installe pillow-heif pour lire les HEIC (pip install pillow-heif)")

    fichiers = [f for f in sorted(rushes.iterdir(), key=lambda p: p.name.lower())
                if not f.name.startswith(("_", ".")) and f.is_file()
                and f.suffix.lower() in EXT_VIDEOS + EXT_IMAGES
                and not (f.suffix.lower() in (".heic", ".heif") and f.with_suffix(".jpg").exists())]
    if not fichiers:
        raise SystemExit(f"Aucun plan dans {rushes}")

    desc = anciennes_descriptions(rushes / "_index.md")
    for vieille in rushes.glob("_planche_*.jpg"):
        vieille.unlink()
    lignes = ["# Rushes — inventaire", "",
              "Remplis la colonne Description (ou laisse Claude la remplir en regardant les planches).",
              "Dans le script : `> plan: NOM_DU_FICHIER` (+ `> debut: 3.5` pour commencer plus loin).", "",
              "| N° | Fichier | Type | Durée | Orientation | Résolution | Description |",
              "|---|---|---|---|---|---|---|"]
    rangees = []
    total_video = 0.0
    for n, f in enumerate(fichiers, 1):
        if f.suffix.lower() in EXT_VIDEOS:
            try:
                iv = sonder_video(f)
            except SystemExit:
                print(f"  ⚠ {f.name} : illisible, ignoré")
                continue
            dur = iv["duree"]
            total_video += dur
            instants = [dur * x for x in (0.15, 0.5, 0.85)] if dur > 0.5 else [0.0]
            cells = [cellule(vignette_video(f, t), f"{t:4.1f} s") for t in instants]
            hdr = " HDR" if iv["hdr"] else ""
            rot = f" (rot. {iv['rotation']}°)" if iv["rotation"] else ""
            genre, duree_txt = f"vidéo {iv['codec']}{hdr}", f"{dur:.1f} s"
            ori = orientation(iv["largeur"], iv["hauteur"]) + rot
            res = f"{iv['largeur']}×{iv['hauteur']} @{iv['fps']:.0f} fps"
        else:
            try:
                img = ImageOps.exif_transpose(Image.open(f)).convert("RGB")
            except Exception:
                print(f"  ⚠ {f.name} : image illisible, ignorée")
                continue
            cells = [cellule(img, "photo")]
            genre, duree_txt = "photo", "—"
            ori, res = orientation(img.width, img.height), f"{img.width}×{img.height}"
        lignes.append(f"| {n} | `{f.name}` | {genre} | {duree_txt} | {ori} | {res} | {desc.get(f.name, '')} |")
        rangees.append((n, f.name, f"{genre} · {duree_txt} · {ori}", cells))

    # Planches : une rangée par fichier (n°, nom, infos + 3 vignettes)
    larg = 3 * CELL_W + 4 * 6
    for p in range(0, len(rangees), PAR_PLANCHE):
        bloc = rangees[p:p + PAR_PLANCHE]
        planche = Image.new("RGB", (larg, len(bloc) * (CELL_H + ETIQ + 8)), (8, 8, 10))
        d = ImageDraw.Draw(planche)
        for i, (n, nom, infos, cells) in enumerate(bloc):
            y = i * (CELL_H + ETIQ + 8)
            d.text((8, y + 4), f"#{n}  {nom}", font=police(24), fill=(255, 255, 255))
            d.text((8 + int(police(24).getlength(f'#{n}  {nom}')) + 20, y + 8), infos,
                   font=police(20, "Montserrat-ExtraBold.ttf"), fill=(170, 170, 170))
            for j, c in enumerate(cells):
                planche.paste(c, (6 + j * (CELL_W + 6), y + ETIQ))
        sortie = rushes / f"_planche_{p // PAR_PLANCHE + 1:02d}.jpg"
        planche.save(sortie, quality=85)

    (rushes / "_index.md").write_text("\n".join(lignes) + "\n", encoding="utf-8")
    print(f"{len(rangees)} plan(s), {total_video / 60:.1f} min de vidéo")
    print(f"→ {rushes}/_index.md")
    print(f"→ {rushes}/_planche_01.jpg … ({(len(rangees) - 1) // PAR_PLANCHE + 1} planche(s))")


if __name__ == "__main__":
    main()
