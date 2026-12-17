#!/usr/bin/env python3
"""Edita un video existente conservando el audio: recortar y cambiar la velocidad de un tramo.

  trim  entrada salida --start S [--end E | --duration D] [--srt-in a.srt --srt-out b.srt]
  speed entrada salida --from A --to B --factor F          [--srt-in a.srt --srt-out b.srt]

trim recodifica (corte exacto, no al fotograma clave). speed acelera o frena SOLO el
tramo A-B (video con setpts, audio con atempo encadenado: cada paso queda entre 0,5 y 2,0
por compatibilidad con builds antiguos) y une las tres partes. Ambos verifican la duración
resultante contra la esperada (tolerancia --tolerance, defecto 0,15 s) y fallan si difiere.
Con --srt-in/--srt-out los subtítulos se corren o remapean para que sigan sincronizados
(un SRT suave queda desfasado tras recortar o cambiar la velocidad).
Salida: H.264 yuv420p BT.709, AAC 48 kHz, faststart; escribe a .partial y renombra; no
sobrescribe sin --overwrite. No toca el archivo de entrada.

Códigos de salida: 0 = correcto y duración verificada; 1 = ffmpeg falló o la duración medida
no coincide; 2 = uso inválido.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import (ToolError, check_path, find_bin, run, ffprobe_json, video_stream, audio_stream,  # noqa: E402
                     media_duration, parse_rate, fps_mode_args, replace_file, main_guard)
import srt_tools  # noqa: E402


def atempo_chain(f):
    """Lista de factores atempo (cada uno en [0.5, 2.0]) cuyo producto es f."""
    if f <= 0:
        raise ToolError("el factor debe ser positivo")
    parts = []
    while f > 2.0 + 1e-9:
        parts.append(2.0)
        f /= 2.0
    while f < 0.5 - 1e-9:
        parts.append(0.5)
        f /= 0.5
    parts.append(f)
    return ",".join("atempo=%.6f" % x for x in parts)


def encode_args(has_audio, fps):
    a = ["-c:v", "libx264", "-preset", "medium", "-crf", "20", "-profile:v", "high", "-pix_fmt", "yuv420p",
         "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"] + fps_mode_args()
    if fps:
        a += ["-r", "%g" % fps]
    if has_audio:
        a += ["-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
    return a + ["-movflags", "+faststart"]


def finish(dst_partial, dst, expected, tol, srt_pairs):
    got = media_duration(dst_partial)
    ok = abs(got - expected) <= tol
    replace_file(dst_partial, dst)
    for fn, args in srt_pairs:
        fn(*args)
    print("duración esperada %.3f s, medida %.3f s: %s" % (expected, got, "OK" if ok else "FUERA DE TOLERANCIA"))
    return 0 if ok else 1


def prepare(a):
    src = check_path(a.src, must_exist=True, label="entrada")
    dst = check_path(a.dst, label="salida")
    if os.path.normcase(os.path.realpath(src)) == os.path.normcase(os.path.realpath(dst)):
        raise ToolError("la salida no puede ser la entrada")
    if os.path.exists(dst) and not a.overwrite:
        raise ToolError("ya existe %s (use --overwrite)" % dst)
    root, ext = os.path.splitext(dst)
    if ext.lower() not in (".mp4", ".mov", ".m4v"):
        raise ToolError("la salida debe ser .mp4, .mov o .m4v")
    j = ffprobe_json(src)
    v, au = video_stream(j), audio_stream(j)
    if not v:
        raise ToolError("la entrada no tiene video")
    return src, dst, root + ".partial" + ext, media_duration(src), au is not None, parse_rate(v.get("avg_frame_rate"))


def srt_job(a, fn, tmax):
    if bool(a.srt_in) != bool(a.srt_out):
        raise ToolError("--srt-in y --srt-out van juntos")
    if not a.srt_in:
        return []

    def do():
        cues = srt_tools.parse_cues(srt_tools.read_text(a.srt_in))
        srt_tools.write_srt(srt_tools.map_cues(cues, fn, tmax), check_path(a.srt_out))
        print("subtítulos remapeados: %s" % a.srt_out)
    return [(lambda: do(), ())]


def cmd_trim(a):
    src, dst, partial, dur, has_a, fps = prepare(a)
    if a.start < 0 or a.start >= dur:
        raise ToolError("--start fuera del video (0 a %.2f s)" % dur)
    if a.end is not None and a.duration is not None:
        raise ToolError("use --end o --duration, no ambos")
    length = (a.end - a.start) if a.end is not None else (a.duration if a.duration is not None else dur - a.start)
    length = min(length, dur - a.start)
    if length <= 0:
        raise ToolError("el tramo resultante no tiene duración")
    cmd = [find_bin("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y", "-ss", "%.3f" % a.start, "-t", "%.3f" % length,
           "-i", src] + encode_args(has_a, fps) + [partial]
    rc, _, err = run(cmd, timeout=a.timeout)
    if rc != 0:
        print("error: ffmpeg falló: %s" % err.strip()[-600:], file=sys.stderr)
        return 1
    return finish(partial, dst, length, a.tolerance, srt_job(a, lambda t: t - a.start, length))


def cmd_speed(a):
    src, dst, partial, dur, has_a, fps = prepare(a)
    A, B, F = a.from_, a.to, a.factor
    if not (0 <= A < B <= dur + 1e-6):
        raise ToolError("--from/--to deben cumplir 0 <= from < to <= %.2f" % dur)
    if F <= 0:
        raise ToolError("--factor debe ser positivo")
    B = min(B, dur)
    segs = []  # (t0, t1, factor)
    if A > 0:
        segs.append((0.0, A, 1.0))
    segs.append((A, B, F))
    if B < dur - 1e-3:
        segs.append((B, None, 1.0))
    g, labels = [], ""
    for i, (t0, t1, f) in enumerate(segs):
        rng = "start=%.3f" % t0 + (":end=%.3f" % t1 if t1 is not None else "")
        g.append("[0:v]trim=%s,setpts=(PTS-STARTPTS)/%.6f[v%d]" % (rng, f, i))
        if has_a:
            ch = "atrim=%s,asetpts=PTS-STARTPTS" % rng + ("," + atempo_chain(f) if abs(f - 1.0) > 1e-9 else "")
            g.append("[0:a]%s[a%d]" % (ch, i))
            labels += "[v%d][a%d]" % (i, i)
        else:
            labels += "[v%d]" % i
    g.append("%sconcat=n=%d:v=1:a=%d[v]%s" % (labels, len(segs), 1 if has_a else 0, "[a]" if has_a else ""))
    from _common import run_filter_script
    head = [find_bin("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y", "-i", src]
    tail = ["-map", "[v]"] + (["-map", "[a]"] if has_a else []) + encode_args(has_a, fps) + [partial]
    rc, _, err, _ = run_filter_script(head, ";\n".join(g), tail, timeout=a.timeout)
    if rc != 0:
        print("error: ffmpeg falló: %s" % err.strip()[-600:], file=sys.stderr)
        return 1
    expected = dur - (B - A) + (B - A) / F

    def fn(t):
        if t <= A:
            return t
        if t <= B:
            return A + (t - A) / F
        return t - (B - A) * (1 - 1.0 / F)
    return finish(partial, dst, expected, a.tolerance, srt_job(a, fn, None))


def build_parser():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp):
        sp.add_argument("src")
        sp.add_argument("dst")
        sp.add_argument("--overwrite", action="store_true")
        sp.add_argument("--tolerance", type=float, default=0.15)
        sp.add_argument("--timeout", type=float, default=3600)
        sp.add_argument("--srt-in", dest="srt_in")
        sp.add_argument("--srt-out", dest="srt_out")
    t = sub.add_parser("trim", help="recortar")
    common(t)
    t.add_argument("--start", type=float, required=True)
    t.add_argument("--end", type=float)
    t.add_argument("--duration", type=float)
    t.set_defaults(fn=cmd_trim)
    s = sub.add_parser("speed", help="cambiar la velocidad de un tramo (con audio)")
    common(s)
    s.add_argument("--from", dest="from_", type=float, required=True)
    s.add_argument("--to", type=float, required=True)
    s.add_argument("--factor", type=float, required=True, help="1.25 = más rápido; 0.5 = mitad de velocidad")
    s.set_defaults(fn=cmd_speed)
    return p


def main():
    a = build_parser().parse_args()
    return a.fn(a)


if __name__ == "__main__":
    main_guard(main)
