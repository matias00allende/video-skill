#!/usr/bin/env python3
"""Genera una hoja de contactos (grilla de fotogramas) de un video en una sola imagen.

Permite revisar el ritmo, los cortes y la continuidad de un vistazo. Con Pillow
instalado rotula cada celda con su tiempo; sin Pillow usa el filtro tile de
FFmpeg (sin rótulos). La hoja es una ayuda de inspección: no sustituye mirar los
fotogramas relevantes a tamaño completo (frames.py).

Códigos de salida: 0 = hoja creada; 1 = no se pudo crear; 2 = uso inválido.
"""
import argparse
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import (ToolError, check_path, find_bin, run, media_duration, fmt_hms, main_guard)  # noqa: E402
from frames import extract_frame  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--out", required=True, help="imagen de salida (.png o .jpg)")
    ap.add_argument("--cols", type=int, default=4)
    ap.add_argument("--rows", type=int, default=3)
    ap.add_argument("--cell-width", dest="cell_w", type=int, default=320)
    ap.add_argument("--overwrite", action="store_true", help="permitir reemplazar la salida si existe")
    ap.add_argument("--engine", choices=["auto", "pillow", "ffmpeg"], default="auto")
    a = ap.parse_args()
    if not (1 <= a.cols <= 12 and 1 <= a.rows <= 12 and 64 <= a.cell_w <= 1280):
        raise ToolError("--cols/--rows (1-12) o --cell-width (64-1280) fuera de rango")
    video = check_path(a.video, must_exist=True, label="video")
    out = check_path(a.out, label="salida")
    if os.path.exists(out) and not a.overwrite:
        raise ToolError("ya existe %s (use --overwrite)" % out)
    dur = media_duration(video)
    n = a.cols * a.rows
    times = [max(0.0, min(dur - 0.05, dur * (i + 0.5) / n)) for i in range(n)]
    try:
        import PIL.Image  # noqa: F401
        have_pil = True
    except ImportError:
        have_pil = False
    engine = a.engine if a.engine != "auto" else ("pillow" if have_pil else "ffmpeg")
    if engine == "pillow" and not have_pil:
        raise ToolError("--engine pillow requiere Pillow (pip install --user Pillow)")
    tmp = tempfile.mkdtemp(prefix="cs_")
    try:
        files = []
        for i, t in enumerate(times):
            f = os.path.join(tmp, "f_%03d.png" % (i + 1))
            if extract_frame(video, t, f, width=a.cell_w):
                nf = os.path.join(tmp, "g_%03d.png" % (len(files) + 1))  # secuencia sin huecos para el motor ffmpeg
                os.replace(f, nf)
                files.append((nf, t))
        if not files:
            print("no se pudo extraer ningún fotograma", file=sys.stderr)
            return 1
        if engine == "pillow":
            from PIL import Image, ImageDraw
            first = Image.open(files[0][0])
            cw, ch = first.size
            pad = 18
            sheet = Image.new("RGB", (a.cols * cw, a.rows * (ch + pad)), (24, 24, 24))
            d = ImageDraw.Draw(sheet)
            for k, (f, t) in enumerate(files):
                im = Image.open(f).convert("RGB")
                x, y = (k % a.cols) * cw, (k // a.cols) * (ch + pad)
                sheet.paste(im, (x, y + pad))
                d.text((x + 4, y + 3), fmt_hms(t)[:-4], fill=(235, 235, 235))
            sheet.save(out)
        else:
            rc, _, err = run([find_bin("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y", "-framerate", "1",
                              "-i", os.path.join(tmp, "g_%03d.png"), "-vf",
                              "tile=%dx%d:padding=4:color=black" % (a.cols, a.rows), "-frames:v", "1", out])
            if rc != 0:
                print("ffmpeg tile falló: %s" % err.strip()[-300:], file=sys.stderr)
                return 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("hoja de contactos: %s (%d fotogramas, motor %s)" % (out, len(files), engine))
    return 0


if __name__ == "__main__":
    main_guard(main)
