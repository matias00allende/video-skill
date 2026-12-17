#!/usr/bin/env python3
"""Extrae fotogramas de un video para inspección visual.

Modos (excluyentes):
  --times 1.5,10,42.2    instantes exactos en segundos
  --every 5              un fotograma cada N segundos
  --count 12             N fotogramas repartidos de forma pareja
  --manifest m.json      el punto medio de cada escena de un manifiesto de make_video.py

Usar para revisar con los propios ojos (de la IA o de una persona) antes de dar un
video por bueno: cortes, texto cortado, zonas seguras, artefactos, datos reales.
Escribe frame_NNNN_tSS.mmm.png (o .jpg) y lista las rutas. Con --json emite JSON.

Códigos de salida: 0 = todo extraído; 1 = algún fotograma falló; 2 = uso inválido.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import (ToolError, check_path, find_bin, run, media_duration, main_guard)  # noqa: E402


def extract_frame(video, t, out, width=None, fmt="png"):
    """Extrae un fotograma en t segundos. Devuelve True si se creo el archivo."""
    cmd = [find_bin("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y", "-ss", "%.3f" % t,
           "-i", video, "-frames:v", "1", "-an", "-sn"]
    if width:
        cmd += ["-vf", "scale=%d:-2:flags=lanczos" % width]
    if fmt == "jpg":
        cmd += ["-q:v", "2"]
    cmd.append(out)
    rc, _, _ = run(cmd)
    return rc == 0 and os.path.exists(out) and os.path.getsize(out) > 0


def times_for(duration, args, manifest_times=None):
    eps = 0.05
    if manifest_times is not None:
        ts = manifest_times
    elif args.times:
        ts = [float(x) for x in args.times.split(",") if x.strip()]
    elif args.every:
        if args.every <= 0:
            raise ToolError("--every debe ser positivo")
        ts, t = [], 0.0
        while t < duration - eps:
            ts.append(t)
            t += args.every
    else:
        n = args.count or 12
        if n < 1 or n > 500:
            raise ToolError("--count fuera de rango (1-500)")
        ts = [duration * (i + 0.5) / n for i in range(n)]
    return [min(max(0.0, t), max(0.0, duration - eps)) for t in ts]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--outdir", required=True, help="carpeta de salida (se crea si no existe)")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--times")
    g.add_argument("--every", type=float)
    g.add_argument("--count", type=int)
    g.add_argument("--manifest")
    ap.add_argument("--width", type=int, help="escalar a este ancho (px), conserva proporcion")
    ap.add_argument("--format", choices=["png", "jpg"], default="png")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    video = check_path(a.video, must_exist=True, label="video")
    outdir = check_path(a.outdir, label="carpeta de salida")
    os.makedirs(outdir, exist_ok=True)
    dur = media_duration(video)
    mt = None
    if a.manifest:
        import make_video
        mt = [s + d / 2.0 for s, d in make_video.scene_windows(a.manifest)]
    ts = times_for(dur, a, mt)
    res, failed = [], 0
    for i, t in enumerate(ts, 1):
        out = os.path.join(outdir, "frame_%04d_t%09.3f.%s" % (i, t, a.format))
        ok = extract_frame(video, t, out, a.width, a.format)
        failed += 0 if ok else 1
        res.append({"time": round(t, 3), "file": out if ok else None, "ok": ok})
    if a.json:
        print(json.dumps({"video": video, "duration": dur, "frames": res}, indent=2))
    else:
        for r in res:
            print("%8.3f s  %s" % (r["time"], r["file"] or "FALLO"))
    return 1 if failed else 0


if __name__ == "__main__":
    main_guard(main)
