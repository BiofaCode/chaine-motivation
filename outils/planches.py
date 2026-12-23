#!/usr/bin/env python3
"""Découpe de vraies planches de « Give My Regards to Black Jack » (Shuho Sato, réutilisation libre) pour un Short.

1. Télécharger les tomes voulus (un à la fois) sur https://densho810.com/free/ et extraire 001bj.pdf, 003bj.pdf…
2. Écrire videos/X/planches.json : {"01": [tome, page du PDF, [gauche, haut, droite, bas]], "01b": …} (pages de 1414 x 2000)
3. python3 outils/planches.py videos/X dossier-des-pdf   -> videos/X/planches/01.png…

Ne pas utiliser (paroles de chansons protégées) : tome 2 p. 35, 54, 150, 151, 153 ; tome 7 p. 192 ; tome 11 p. 77.
Ces numéros sont ceux du livre : la page du PDF peut être décalée. Le crédit est obligatoire (voir CREDITS.md).
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

CREDIT = "Give My Regards to Black Jack — SHUHO SATO"


def page(pdf: Path, n: int) -> Image.Image:
    with tempfile.TemporaryDirectory() as t:
        subprocess.run(["pdfimages", "-j", "-f", str(n), "-l", str(n), str(pdf), f"{t}/p"], check=True)
        return Image.open(max(Path(t).iterdir(), key=lambda f: f.stat().st_size)).convert("L")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    video, pdfs = Path(sys.argv[1]), Path(sys.argv[2])
    sortie = video / "planches"
    sortie.mkdir(exist_ok=True)
    for nom, (tome, n, boite) in json.loads((video / "planches.json").read_text(encoding="utf-8")).items():
        page(next(pdfs.rglob(f"{tome:03d}bj.pdf")), n).crop(boite).save(sortie / f"{nom}.png")
    (sortie / "credit.txt").write_text(CREDIT + "\n", encoding="utf-8")
    print(f"✅ {len(list(sortie.glob('*.png')))} planches dans {sortie}")
