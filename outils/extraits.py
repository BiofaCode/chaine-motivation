#!/usr/bin/env python3
"""Trie et découpe les vidéos envoyées en vrac par l'utilisateur.

  python3 outils/extraits.py voir  fichier.mp4 [...]            -> planche numérotée des plans (à côté du fichier)
  python3 outils/extraits.py coupe fichier.mp4 7 videos/X/extraits/01.mp4 [décalage en s]

« voir » repère les changements de plan, ignore ceux de moins de 0,8 s et retire les bandes noires.
« coupe » extrait le plan choisi (5 s maximum), sans le son.
"""
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

from PIL import Image, ImageDraw


def ff(*args) -> str:
    r = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", *map(str, args)], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(r.stderr[-800:])
    return r.stderr


def analyser(f: Path) -> dict:
    cache = f.with_name(f.stem + "_plans.json")
    if cache.exists() and cache.stat().st_mtime > f.stat().st_mtime:
        return json.loads(cache.read_text())
    duree = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                                 capture_output=True, text=True, check=True).stdout)
    log = ff("-i", f, "-vf", "scale=320:-2,select='gt(scene,0.15)',showinfo", "-an", "-f", "null", "-")
    coupes = [0.0, *(float(x) for x in re.findall(r"pts_time:([\d.]+)", log)), duree]
    plans = [(round(a + 0.05, 2), round(b - 0.05, 2)) for a, b in zip(coupes, coupes[1:]) if b - a >= 0.8]
    bandes = Counter()
    for k in range(1, 9):  # cadre utile, mesuré à 8 endroits
        m = re.findall(r"crop=(\d+:\d+:\d+:\d+)", ff("-ss", duree * k / 9, "-i", f, "-t", 1, "-vf", "cropdetect=24:2:0",
                                                       "-an", "-f", "null", "-"))
        if m:
            bandes[m[-1]] += 1
    # le plus grand cadre parmi ceux vus au moins deux fois : une scène sombre ne doit pas rogner l'image
    vus = [c for c, n in bandes.items() if n >= 2] or list(bandes)
    cadre = max(vus, key=lambda c: int(c.split(":")[0]) * int(c.split(":")[1])) if vus else ""
    d = {"cadre": cadre, "plans": plans}
    cache.write_text(json.dumps(d))
    return d


def voir(f: Path) -> None:
    d = analyser(f)
    crop = f"crop={d['cadre']}," if d["cadre"] else ""
    l, h, cols = 320, 180, 6
    for page in range(0, len(d["plans"]), 48):
        lot = d["plans"][page:page + 48]
        planche = Image.new("RGB", (cols * l, -(-len(lot) // cols) * (h + 18)))
        dessin = ImageDraw.Draw(planche)
        for i, (a, b) in enumerate(lot):
            brut = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{(a + b) / 2:.2f}", "-i", str(f), "-frames:v", "1",
                                   "-vf", f"{crop}scale={l}:{h}:force_original_aspect_ratio=decrease,pad={l}:{h}:-1:-1",
                                   "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
            x, y = i % cols * l, i // cols * (h + 18)
            if len(brut) == l * h * 3:
                planche.paste(Image.frombytes("RGB", (l, h), brut), (x, y + 18))
            dessin.text((x + 4, y + 3), f"{page + i + 1}   {a:.1f}s   ({b - a:.1f}s)", fill="white")
        sortie = f.with_name(f"{f.stem}_plans_{page // 48 + 1}.jpg")
        planche.save(sortie, quality=88)
        print(f"→ {sortie}")
    print(f"{len(d['plans'])} plans dans {f.name}")


def coupe(f: Path, n: int, sortie: Path, decalage: float = 0.0) -> None:
    d = analyser(f)
    if not 1 <= n <= len(d["plans"]):
        raise SystemExit(f"Plan {n} inconnu : {f.name} en a {len(d['plans'])}")
    a, b = d["plans"][n - 1]
    a += decalage
    if b - a < 0.3:
        raise SystemExit("Décalage trop grand pour ce plan")
    sortie.parent.mkdir(parents=True, exist_ok=True)
    ff("-y", "-ss", f"{a:.3f}", "-i", f, "-t", f"{min(b - a, 5):.3f}", *(["-vf", f"crop={d['cadre']}"] if d["cadre"] else []),
       "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", sortie)
    print(f"✅ {sortie}  ({min(b - a, 5):.1f}s)")


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "voir":
        for x in sys.argv[2:]:
            voir(Path(x))
    elif len(sys.argv) in (5, 6) and sys.argv[1] == "coupe":
        coupe(Path(sys.argv[2]), int(sys.argv[3]), Path(sys.argv[4]), *(float(x) for x in sys.argv[5:]))
    else:
        raise SystemExit(__doc__)
