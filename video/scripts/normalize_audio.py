#!/usr/bin/env python3
"""Normaliza la sonoridad de un audio o video con loudnorm en dos pasadas.

Pasada 1 mide (I, TP, LRA, umbral); pasada 2 aplica la corrección con los valores
medidos y linear=true (ganancia lineal, sin compresion dinamica cuando es posible).
Después fija la frecuencia de muestreo (-ar, por defecto 48000: loudnorm deja la
salida en una tasa alta, p. ej. 192000 Hz) y vuelve a medir para verificar.

Si la entrada es un video, la pista de video se copia sin recodificar.

Objetivos habituales: -16 LUFS (web/voz), -14 (streaming), -23 (EBU R128, TV);
true peak <= -1 dBTP. Son referencias, no mandatos: confirmar con la plataforma.

Códigos de salida: 0 = normalizado y verificado dentro de --tolerance;
1 = se generó el archivo pero la medición final queda fuera de tolerancia;
2 = uso inválido, entrada ilegible o sin audio.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import (ToolError, check_path, find_bin, run, ffprobe_json, audio_stream,  # noqa: E402
                     video_stream, to_float, replace_file, main_guard)


def measure_loudness(path):
    rc, _, err = run([find_bin("ffmpeg"), "-hide_banner", "-nostats", "-i", path, "-vn",
                      "-af", "ebur128=peak=true:framelog=quiet", "-f", "null", "-"])
    if rc != 0 or "Summary:" not in err:
        raise ToolError("no se pudo medir la sonoridad: %s" % err.strip()[-300:])
    t = err.rsplit("Summary:", 1)[1]
    g = lambda pat: to_float((re.search(pat, t) or [None, None])[1])
    return {"I": g(r"I:\s+(-?[\d.]+|-inf) LUFS"), "LRA": g(r"LRA:\s+([\d.]+) LU"),
            "TP": g(r"Peak:\s+(-?[\d.]+|-inf) dBFS")}


def parse_loudnorm_json(err):
    blobs = re.findall(r"\{[^{}]*\}", err, re.S)
    for b in reversed(blobs):
        if "input_i" in b:
            return json.loads(b)
    raise ToolError("loudnorm no devolvio mediciones: %s" % err.strip()[-300:])


def output_codec_args(dst, has_video, ar, abr):
    ext = os.path.splitext(dst)[1].lower()
    if has_video:
        if ext not in (".mp4", ".mov", ".m4v", ".mkv"):
            raise ToolError("para video use salida .mp4, .mov o .mkv")
        a = ["-c:v", "copy", "-c:a", "aac", "-b:a", abr]
        if ext in (".mp4", ".mov", ".m4v"):
            a += ["-movflags", "+faststart"]
        return a
    table = {".wav": ["-c:a", "pcm_s16le"], ".flac": ["-c:a", "flac"], ".mp3": ["-c:a", "libmp3lame", "-b:a", abr],
             ".m4a": ["-c:a", "aac", "-b:a", abr], ".aac": ["-c:a", "aac", "-b:a", abr],
             ".ogg": ["-c:a", "libvorbis"], ".opus": ["-c:a", "libopus"]}
    if ext not in table:
        raise ToolError("extension de salida de audio no soportada: %s" % ext)
    return table[ext]


def normalize(src, dst, target=-16.0, tp=-1.5, lra=11.0, ar=48000, abr="192k", overwrite=True):
    src = check_path(src, must_exist=True, label="entrada")
    dst = check_path(dst, label="salida")
    if os.path.normcase(src) == os.path.normcase(dst):
        raise ToolError("la salida no puede ser la misma que la entrada")
    if os.path.exists(dst) and not overwrite:
        raise ToolError("ya existe %s (use --overwrite)" % dst)
    j = ffprobe_json(src)
    if not audio_stream(j):
        raise ToolError("la entrada no tiene pista de audio")
    has_video = video_stream(j) is not None
    ff = find_bin("ffmpeg")
    ln = "loudnorm=I=%s:TP=%s:LRA=%s" % (target, tp, lra)
    rc, _, err = run([ff, "-hide_banner", "-nostats", "-i", src, "-vn", "-af", ln + ":print_format=json",
                      "-f", "null", "-"])
    if rc != 0:
        raise ToolError("pasada 1 falló: %s" % err.strip()[-300:])
    m = parse_loudnorm_json(err)
    if m["input_i"] in ("-inf", "inf"):
        raise ToolError("la entrada es silencio (no se puede normalizar)")
    ln2 = ("%s:measured_I=%s:measured_TP=%s:measured_LRA=%s:measured_thresh=%s:offset=%s:linear=true"
           % (ln, m["input_i"], m["input_tp"], m["input_lra"], m["input_thresh"], m["target_offset"]))
    cmd = [ff, "-hide_banner", "-nostats", "-y", "-i", src]
    if has_video:
        cmd += ["-map", "0:v:0", "-map", "0:a:0"]
    else:
        cmd += ["-vn"]
    root, ext = os.path.splitext(dst)
    partial = root + ".partial" + ext
    cmd += ["-af", ln2, "-ar", str(ar)] + output_codec_args(dst, has_video, ar, abr) + [partial]
    rc, _, err = run(cmd)
    if rc != 0:
        if os.path.exists(partial):
            os.remove(partial)
        raise ToolError("pasada 2 falló: %s" % err.strip()[-300:])
    replace_file(partial, dst)
    after = measure_loudness(dst)
    sr = to_float(audio_stream(ffprobe_json(dst)).get("sample_rate"))
    return {"input": {"I": to_float(m["input_i"]), "TP": to_float(m["input_tp"]), "LRA": to_float(m["input_lra"])},
            "output": after, "sample_rate": sr, "target": target, "true_peak_max": tp, "file": dst}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--target", type=float, default=-16.0, help="LUFS integrados objetivo (defecto -16)")
    ap.add_argument("--tp", type=float, default=-1.5, help="true peak máximo en dBTP (defecto -1.5)")
    ap.add_argument("--lra", type=float, default=11.0)
    ap.add_argument("--ar", type=int, default=48000, help="frecuencia de muestreo de salida (defecto 48000)")
    ap.add_argument("--audio-bitrate", default="192k")
    ap.add_argument("--tolerance", type=float, default=1.0, help="LU de tolerancia para la verificación final")
    ap.add_argument("--overwrite", action="store_true", help="permitir reemplazar la salida si existe")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if not re.fullmatch(r"\d+k?", a.audio_bitrate):
        raise ToolError("--audio-bitrate inválido")
    r = normalize(a.src, a.dst, a.target, a.tp, a.lra, a.ar, a.audio_bitrate, overwrite=a.overwrite)
    ok = r["output"]["I"] is not None and abs(r["output"]["I"] - a.target) <= a.tolerance \
        and r["output"]["TP"] is not None and r["output"]["TP"] <= a.tp + 0.3
    r["ok"] = ok
    if a.json:
        print(json.dumps(r, indent=2))
    else:
        print("Entrada : I=%s LUFS  TP=%s dBTP  LRA=%s LU" % (r["input"]["I"], r["input"]["TP"], r["input"]["LRA"]))
        print("Salida  : I=%s LUFS  TP=%s dBTP  LRA=%s LU  | %s Hz" % (
            r["output"]["I"], r["output"]["TP"], r["output"]["LRA"], r["sample_rate"]))
        print("Objetivo %.1f LUFS +-%.1f, TP <= %.1f: %s" % (a.target, a.tolerance, a.tp, "OK" if ok else "FUERA DE TOLERANCIA"))
    return 0 if ok else 1


if __name__ == "__main__":
    main_guard(main)
