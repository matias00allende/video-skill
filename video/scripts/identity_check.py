#!/usr/bin/env python3
"""Señal burda de deriva visual entre fotogramas y una imagen de referencia.

Compara cada fotograma (de un video o de una carpeta de imágenes) contra una imagen
de referencia con tres medidas propias y sin modelos de IA:
  - dHash (hash de diferencias, 64 bits) y aHash (hash de promedio): distancia de
    Hamming 0-64 (0 = igual; más alto = más distinto en estructura/luminancia).
  - Histograma de color grueso (8 bins por canal): similitud 0-1 por interseccion.
También mide la deriva respecto del primer fotograma.

LIMITES (importante): es una señal burda. No reconoce rostros, personajes, logos ni
texto. Cambios legítimos de pose, plano, fondo o iluminación también suben la
distancia, y un personaje mal dibujado con los mismos colores puede pasar.
NO reemplaza la inspección visual de los fotogramas. Calibrar los umbrales
corriendo primero el script sobre material ya aprobado. Requiere Pillow.

Códigos de salida: 0 = sin fotogramas marcados; 1 = hay fotogramas marcados como
deriva; 2 = uso inválido o falta Pillow.
"""
import argparse
import glob
import json
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import ToolError, check_path, media_duration, main_guard  # noqa: E402
from frames import extract_frame  # noqa: E402

IMG_EXT = (".png", ".jpg", ".jpeg", ".webp", ".bmp")


def load_pil():
    try:
        from PIL import Image
        return Image
    except ImportError:
        raise ToolError("identity_check requiere Pillow (pip install --user Pillow)")


def crop_region(im, region):
    if not region:
        return im
    x, y, w, h = region
    W, H = im.size
    return im.crop((int(x * W), int(y * H), int((x + w) * W), int((y + h) * H)))


def to_rgb(Image, im):
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))  # alfa sobre blanco
        bg.alpha_composite(im)
        im = bg
    return im.convert("RGB")


def bits_to_int(bits):
    v = 0
    for b in bits:
        v = (v << 1) | (1 if b else 0)
    return v


def dhash(Image, im):
    g = im.convert("L").resize((9, 8), Image.LANCZOS)
    px = list(g.tobytes())
    return bits_to_int(px[r * 9 + c] > px[r * 9 + c + 1] for r in range(8) for c in range(8))


def ahash(Image, im):
    g = im.convert("L").resize((8, 8), Image.LANCZOS)
    px = list(g.tobytes())
    mean = sum(px) / 64.0
    return bits_to_int(p > mean for p in px)


def hist(Image, im):
    h = im.resize((64, 64), Image.BILINEAR).histogram()  # 768 valores
    vec = []
    for ch in range(3):
        for b in range(8):
            vec.append(sum(h[ch * 256 + b * 32: ch * 256 + (b + 1) * 32]))
    tot = float(sum(vec)) or 1.0
    return [v / tot for v in vec]


def hamming(a, b):
    return bin(a ^ b).count("1")


def hist_sim(a, b):
    return sum(min(x, y) for x, y in zip(a, b))


def signature(Image, im, region):
    im = crop_region(to_rgb(Image, im), region)
    return {"d": dhash(Image, im), "a": ahash(Image, im), "h": hist(Image, im)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", help="video o carpeta con imágenes")
    ap.add_argument("--reference", required=True, help="imagen de referencia")
    ap.add_argument("--count", type=int, default=12, help="fotogramas a muestrear si es video (defecto 12)")
    ap.add_argument("--region", help="x,y,w,h como fracciones 0-1 (se aplica a referencia y fotogramas)")
    ap.add_argument("--max-dhash", dest="max_dhash", type=int, default=22, help="distancia dHash máxima (defecto 22)")
    ap.add_argument("--min-hist", dest="min_hist", type=float, default=0.55, help="similitud mínima de histograma (defecto 0.55)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    Image = load_pil()
    region = None
    if a.region:
        region = [float(x) for x in a.region.split(",")]
        if len(region) != 4 or any(v < 0 or v > 1 for v in region) or region[2] <= 0 or region[3] <= 0:
            raise ToolError("--region debe ser x,y,w,h entre 0 y 1")
    src = check_path(a.source, must_exist=True, label="fuente")
    ref_path = check_path(a.reference, must_exist=True, label="referencia")
    ref = signature(Image, Image.open(ref_path), region)
    tmp = None
    items = []
    try:
        if os.path.isdir(src):
            files = sorted(p for p in glob.glob(os.path.join(src, "*")) if p.lower().endswith(IMG_EXT))
            if not files:
                raise ToolError("la carpeta no contiene imágenes")
            items = [(os.path.basename(f), f) for f in files]
        else:
            dur = media_duration(src)
            n = max(2, min(a.count, 200))
            tmp = tempfile.mkdtemp(prefix="idc_")
            for i in range(n):
                t = max(0.0, min(dur - 0.05, dur * (i + 0.5) / n))
                f = os.path.join(tmp, "f_%03d.png" % i)
                if extract_frame(src, t, f, width=320):
                    items.append(("t=%.2fs" % t, f))
        rows, first = [], None
        for label, f in items:
            sig = signature(Image, Image.open(f), region)
            if first is None:
                first = sig
            dd, da, hs = hamming(sig["d"], ref["d"]), hamming(sig["a"], ref["a"]), hist_sim(sig["h"], ref["h"])
            drift = hamming(sig["d"], first["d"])
            flagged = dd > a.max_dhash or hs < a.min_hist
            rows.append({"frame": label, "dhash_vs_ref": dd, "ahash_vs_ref": da, "hist_sim_vs_ref": round(hs, 3),
                         "dhash_vs_first": drift, "flagged": flagged})
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
    flagged = [r for r in rows if r["flagged"]]
    summary = {"frames": len(rows), "flagged": len(flagged),
               "max_dhash": max((r["dhash_vs_ref"] for r in rows), default=None),
               "min_hist": min((r["hist_sim_vs_ref"] for r in rows), default=None),
               "thresholds": {"max_dhash": a.max_dhash, "min_hist": a.min_hist},
               "warning": "Señal burda: no reconoce personajes ni logos ni texto; no sustituye la inspección visual."}
    if a.json:
        print(json.dumps({"summary": summary, "rows": rows}, indent=2))
    else:
        print("%-22s %9s %9s %9s %10s" % ("fotograma", "dHash/ref", "aHash/ref", "hist/ref", "dHash/1ro"))
        for r in rows:
            print("%-22s %9d %9d %9.3f %10d %s" % (r["frame"], r["dhash_vs_ref"], r["ahash_vs_ref"],
                                                    r["hist_sim_vs_ref"], r["dhash_vs_first"],
                                                    "<- DERIVA?" if r["flagged"] else ""))
        print("\n%d de %d fotogramas marcados (dHash > %d o histograma < %.2f)." % (
            len(flagged), len(rows), a.max_dhash, a.min_hist))
        print(summary["warning"])
    return 1 if flagged else 0


if __name__ == "__main__":
    main_guard(main)
