#!/usr/bin/env python3
"""Informe legible (o JSON) de un archivo de video/audio con ffprobe.

Muestra contenedor, duración, codecs, resolución, SAR, fps (y si es constante),
pix_fmt, espacio de color, audio (canales, frecuencia), faststart y subtitulos.

Códigos de salida: 0 = informe generado; 2 = archivo ilegible o uso inválido.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import (check_path, ffprobe_json, video_stream, audio_stream, parse_rate,  # noqa: E402
                     to_float, check_faststart, main_guard)


def summarize(path):
    j = ffprobe_json(path)
    fmt = j.get("format", {})
    v, a = video_stream(j), audio_stream(j)
    rep = {
        "file": path,
        "format": fmt.get("format_name"),
        "duration_s": to_float(fmt.get("duration")),
        "size_bytes": to_float(fmt.get("size")),
        "bit_rate": to_float(fmt.get("bit_rate")),
        "faststart": check_faststart(path),
        "video": None, "audio": None,
        "subtitle_streams": [s.get("codec_name") for s in j["streams"] if s.get("codec_type") == "subtitle"],
        "other_streams": [s.get("codec_type") for s in j["streams"]
                          if s.get("codec_type") not in ("video", "audio", "subtitle")],
    }
    if v:
        r, avg = parse_rate(v.get("r_frame_rate")), parse_rate(v.get("avg_frame_rate"))
        const = None
        if r and avg:
            const = abs(r - avg) / r < 0.005
        w, h = v.get("width"), v.get("height")
        rep["video"] = {
            "codec": v.get("codec_name"), "profile": v.get("profile"), "pix_fmt": v.get("pix_fmt"),
            "width": w, "height": h, "sar": v.get("sample_aspect_ratio", "1:1"),
            "dar": v.get("display_aspect_ratio"),
            "r_frame_rate": r, "avg_frame_rate": avg, "constant_fps": const,
            "duration_s": to_float(v.get("duration")),
            "color_range": v.get("color_range"), "color_space": v.get("color_space"),
            "color_transfer": v.get("color_transfer"), "color_primaries": v.get("color_primaries"),
            "rotation": next((sd.get("rotation") for sd in v.get("side_data_list", []) if "rotation" in sd), None),
            "bit_rate": to_float(v.get("bit_rate")),
        }
    if a:
        rep["audio"] = {
            "codec": a.get("codec_name"), "channels": a.get("channels"),
            "layout": a.get("channel_layout"), "sample_rate": to_float(a.get("sample_rate")),
            "duration_s": to_float(a.get("duration")), "bit_rate": to_float(a.get("bit_rate")),
        }
    return rep


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    rep = summarize(check_path(a.file, must_exist=True, label="archivo"))
    if a.json:
        print(json.dumps(rep, indent=2, ensure_ascii=False))
        return 0
    f = lambda x, n=2: "?" if x is None else ("%.*f" % (n, x))
    print("Archivo:   %s" % rep["file"])
    print("Contenedor: %s | duración %s s | %s MB | faststart: %s" % (
        rep["format"], f(rep["duration_s"]), f((rep["size_bytes"] or 0) / 1e6, 1), rep["faststart"]))
    v = rep["video"]
    if v:
        print("Video:     %s %s %s %sx%s SAR %s | %s fps (%s) | rango %s, matriz %s, primarios %s, trc %s | giro %s" % (
            v["codec"], v["profile"], v["pix_fmt"], v["width"], v["height"], v["sar"],
            f(v["avg_frame_rate"]), "constante" if v["constant_fps"] else
            ("VARIABLE" if v["constant_fps"] is False else "?"),
            v["color_range"], v["color_space"], v["color_primaries"], v["color_transfer"], v["rotation"]))
    else:
        print("Video:     (sin pista de video)")
    au = rep["audio"]
    if au:
        print("Audio:     %s %s canales (%s) %s Hz | duración pista %s s" % (
            au["codec"], au["channels"], au["layout"], f(au["sample_rate"], 0), f(au["duration_s"])))
    else:
        print("Audio:     (sin pista de audio)")
    if rep["subtitle_streams"]:
        print("Subtitulos incrustados: %s" % ", ".join(rep["subtitle_streams"]))
    return 0


if __name__ == "__main__":
    main_guard(main)
