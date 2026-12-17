#!/usr/bin/env python3
"""Detecta cortes de escena y avisa de saltos bruscos de luminancia o de nivel de audio.

Método (solo ffmpeg/ffprobe y biblioteca estándar):
  - Cortes: filtro select='gt(scene,UMBRAL)' (puntaje de cambio de escena de ffmpeg).
  - Luminancia: signalstats (YAVG medio) del fotograma anterior y del posterior al corte.
  - Audio: nivel RMS (dB) en 0,25 s antes y después del corte, sobre audio mono a 8 kHz.
Marca un corte si el salto de luminancia supera --max-luma-jump (0-255) o el de audio
supera --max-audio-jump (dB). Un corte brusco puede ser intencional: la salida es una lista
de puntos a mirar, no un veredicto. Los umbrales por defecto son valores de oficio sin
fuente primaria ([P]). Las transiciones graduales (fundidos) no se detectan como cortes.

Códigos de salida: 0 = ningún corte marcado; 1 = hay cortes marcados; 2 = uso inválido.
"""
import argparse
import array
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import ToolError, check_path, find_bin, run, run_bytes, ffprobe_json, audio_stream, main_guard  # noqa: E402


def detect_cuts(path, thr, timeout):
    rc, out, err = run([find_bin("ffmpeg"), "-hide_banner", "-nostats", "-i", path, "-an", "-vf",
                        "select='gt(scene,%s)',metadata=print:file=-" % thr, "-f", "null", "-"], timeout=timeout)
    if rc != 0:
        raise ToolError("ffmpeg falló al detectar cortes: %s" % err.strip()[-300:])
    cuts, t = [], None
    for line in out.splitlines():
        m = re.search(r"pts_time:([\d.]+)", line)
        if m:
            t = float(m.group(1))
        m = re.search(r"lavfi\.scene_score=([\d.]+)", line)
        if m and t is not None:
            cuts.append((t, float(m.group(1))))
    return cuts


def luma_series(path, timeout):
    rc, out, err = run([find_bin("ffmpeg"), "-hide_banner", "-nostats", "-i", path, "-an", "-vf",
                        "signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-", "-f", "null", "-"], timeout=timeout)
    if rc != 0:
        raise ToolError("ffmpeg falló en signalstats: %s" % err.strip()[-300:])
    series, t = [], None
    for line in out.splitlines():
        m = re.search(r"pts_time:([\d.]+)", line)
        if m:
            t = float(m.group(1))
        m = re.search(r"YAVG=([\d.]+)", line)
        if m and t is not None:
            series.append((t, float(m.group(1))))
    return series


def audio_samples(path, timeout, sr=8000):
    rc, data, err = run_bytes([find_bin("ffmpeg"), "-hide_banner", "-loglevel", "error", "-i", path, "-vn", "-ac", "1",
                               "-ar", str(sr), "-f", "s16le", "-"], timeout=timeout)
    if rc != 0:
        raise ToolError("ffmpeg falló al extraer audio: %s" % err.strip()[-300:])
    arr = array.array("h")
    arr.frombytes(data[: len(data) - (len(data) % 2)])
    if sys.byteorder == "big":
        arr.byteswap()
    return arr, sr


def rms_db(arr, i0, i1):
    i0, i1 = max(0, i0), min(len(arr), i1)
    if i1 - i0 < 8:
        return None
    ss = sum(x * x for x in arr[i0:i1]) / float(i1 - i0)
    return -91.0 if ss <= 0 else max(-91.0, 20 * math.log10(math.sqrt(ss) / 32768.0))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--scene-threshold", dest="thr", type=float, default=0.3, help="puntaje de escena 0-1 (defecto 0.3)")
    ap.add_argument("--max-luma-jump", dest="luma", type=float, default=60.0)
    ap.add_argument("--max-audio-jump", dest="adb", type=float, default=12.0)
    ap.add_argument("--window", type=float, default=0.25, help="ventana de audio en s a cada lado del corte")
    ap.add_argument("--timeout", type=float, default=900)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if not (0 < a.thr < 1):
        raise ToolError("--scene-threshold debe estar entre 0 y 1")
    video = check_path(a.video, must_exist=True, label="video")
    cuts = detect_cuts(video, a.thr, a.timeout)
    luma = luma_series(video, a.timeout) if cuts else []
    has_audio = audio_stream(ffprobe_json(video)) is not None
    arr = sr = None
    if cuts and has_audio:
        arr, sr = audio_samples(video, a.timeout)
    rows, flagged = [], 0
    for t, score in cuts:
        before = [y for tt, y in luma if tt < t - 1e-6]
        after = [y for tt, y in luma if tt >= t - 1e-6]
        dl = abs(after[0] - before[-1]) if before and after else None
        da = None
        if arr is not None:
            b = rms_db(arr, int((t - a.window) * sr), int(t * sr))
            c = rms_db(arr, int(t * sr), int((t + a.window) * sr))
            da = abs(c - b) if b is not None and c is not None else None
        reasons = []
        if dl is not None and dl > a.luma:
            reasons.append("salto de luminancia %.0f" % dl)
        if da is not None and da > a.adb:
            reasons.append("salto de audio %.1f dB" % da)
        flagged += 1 if reasons else 0
        rows.append({"time": round(t, 3), "scene_score": round(score, 3), "luma_jump": None if dl is None else round(dl, 1),
                     "audio_jump_db": None if da is None else round(da, 1), "flagged": bool(reasons), "reasons": reasons})
    if a.json:
        print(json.dumps({"cuts": rows, "flagged": flagged}, indent=2))
    else:
        if not rows:
            print("ningún corte detectado con umbral %.2f (los fundidos graduales no cuentan como corte)" % a.thr)
        for r in rows:
            print("%8.3f s  escena %.2f  luma %s  audio %s dB  %s" % (
                r["time"], r["scene_score"], r["luma_jump"], r["audio_jump_db"], ("<- " + "; ".join(r["reasons"])) if r["flagged"] else ""))
        print("%d cortes, %d marcados. Un corte brusco puede ser intencional: mira esos puntos (frames.py)." % (len(rows), flagged))
    return 1 if flagged else 0


if __name__ == "__main__":
    main_guard(main)
