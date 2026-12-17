#!/usr/bin/env python3
"""Detecta que herramientas de video hay disponibles en este equipo.

Revisa FFmpeg/ffprobe (versión, encoders, filtros), módulos Python opcionales,
binarios útiles (node, whisper, piper, yt-dlp...) y voces de sistema. No instala
nada y no usa la red. Con --json emite un informe máquina-legible.

Códigos de salida: 0 = FFmpeg y ffprobe presentes con libx264 y aac;
1 = falta algo imprescindible; 2 = uso inválido.
"""
import argparse
import importlib.util
import json
import os
import platform
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import run, main_guard, ffmpeg_major, ffmpeg_has_option, ffmpeg_filter_has_option  # noqa: E402

REQUIRED_ENCODERS = ["libx264", "aac"]
OPTIONAL_ENCODERS = ["libx265", "libvpx-vp9", "libsvtav1", "h264_nvenc", "hevc_nvenc",
                     "h264_videotoolbox", "hevc_videotoolbox", "h264_amf", "h264_qsv"]
FILTERS = ["subtitles", "ass", "drawtext", "xfade", "zoompan", "loudnorm", "ebur128",
           "sidechaincompress", "freezedetect", "blackdetect", "silencedetect", "tile",
           "volumedetect", "rubberband", "libvmaf", "minterpolate"]
MODULES = ["PIL", "numpy", "cv2", "playwright", "scenedetect", "moviepy", "whisper",
           "faster_whisper", "kokoro", "av"]
BINARIES = ["node", "npx", "yt-dlp", "whisper", "piper", "rubberband", "say",
            "powershell", "pwsh", "nvidia-smi", "soffice", "magick"]


def list_names(args, col=1):
    rc, out, _ = run(args)
    names = set()
    for line in out.splitlines():
        parts = line.split()
        if len(parts) > col and re.match(r"^[A-Z.|]{2,6}$", parts[0]):
            names.add(parts[col])
    return names


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", action="store_true", help="salida JSON")
    a = ap.parse_args()

    rep = {"platform": "%s %s" % (platform.system(), platform.release()),
           "python": sys.version.split()[0]}
    ff, fp = shutil.which("ffmpeg"), shutil.which("ffprobe")
    rep["ffmpeg"] = {"path": ff, "ffprobe": fp}
    ok = bool(ff and fp)
    if ff:
        _, out, _ = run([ff, "-hide_banner", "-version"])
        m = re.search(r"ffmpeg version (\S+)", out)
        rep["ffmpeg"]["version"] = m.group(1) if m else "?"
        rep["ffmpeg"]["gpl_build"] = "--enable-gpl" in out
        major = ffmpeg_major(rep["ffmpeg"]["version"])
        rep["ffmpeg"]["major"] = major
        rep["ffmpeg"]["fps_mode"] = ffmpeg_has_option("-fps_mode")
        rep["ffmpeg"]["amix_normalize"] = ffmpeg_filter_has_option("amix", "normalize")
        rep["ffmpeg"]["probado"] = "solo FFmpeg 9.1 (Windows); 6.x y 7.x no probados (se usa -/filter_complex con respaldo -filter_complex_script)"
        rep["ffmpeg"]["advertencia"] = (None if major >= 7 else "versión anterior a 7: soporte no probado (-/filter_complex, amix normalize)")
        enc = list_names([ff, "-hide_banner", "-encoders"])
        flt = list_names([ff, "-hide_banner", "-filters"], col=1)
        rep["encoders"] = {e: (e in enc) for e in REQUIRED_ENCODERS + OPTIONAL_ENCODERS}
        rep["filters"] = {f: (f in flt) for f in FILTERS}
        ok = ok and all(rep["encoders"][e] for e in REQUIRED_ENCODERS)
        hw = [e for e in ("h264_nvenc", "h264_videotoolbox", "h264_amf", "h264_qsv") if rep["encoders"][e]]
        rep["hw_encoders_compiled"] = hw
        rep["note_hw"] = ("Que el encoder este compilado no prueba que haya GPU compatible; "
                          "probar con un clip corto antes de usarlo. La entrega final usa libx264.")
    rep["python_modules"] = {m: importlib.util.find_spec(m) is not None for m in MODULES}
    rep["binaries"] = {b: bool(shutil.which(b)) for b in BINARIES}
    voices = []
    if platform.system() == "Windows" and (rep["binaries"]["powershell"] or rep["binaries"]["pwsh"]):
        voices.append("SAPI (System.Speech, via PowerShell)")
    if rep["binaries"]["say"]:
        voices.append("say (macOS)")
    if rep["binaries"]["piper"]:
        voices.append("piper")
    if rep["python_modules"]["kokoro"]:
        voices.append("kokoro")
    rep["tts_local"] = voices
    rep["python_probado"] = "3.14 (sintaxis comprobada para 3.9; 3.9 a 3.13 no ejecutados)"
    rep["summary"] = {
        "listo_para_montar": ok,
        "subtitulos_quemados": bool(rep.get("filters", {}).get("subtitles")),
        "texto_en_pantalla": bool(rep.get("filters", {}).get("drawtext")),
        "pillow": rep["python_modules"]["PIL"],
        "captura_html": rep["python_modules"]["playwright"],
        "transcripcion_local": rep["python_modules"]["whisper"] or rep["python_modules"]["faster_whisper"] or rep["binaries"]["whisper"],
    }
    if a.json:
        print(json.dumps(rep, indent=2, ensure_ascii=False))
    else:
        print("Sistema: %s | Python %s" % (rep["platform"], rep["python"]))
        if ff:
            print("FFmpeg %s (%s)%s" % (rep["ffmpeg"]["version"], ff,
                                        "; build GPL" if rep["ffmpeg"]["gpl_build"] else ""))
            print("  encoders: " + ", ".join("%s=%s" % (k, "sí" if v else "no") for k, v in rep["encoders"].items()))
            print("  filtros:  " + ", ".join("%s=%s" % (k, "sí" if v else "no") for k, v in rep["filters"].items()))
            print("  fps_mode=%s amix_normalize=%s | %s" % (rep["ffmpeg"]["fps_mode"], rep["ffmpeg"]["amix_normalize"], rep["ffmpeg"]["probado"]))
            if rep["ffmpeg"]["advertencia"]:
                print("  AVISO: " + rep["ffmpeg"]["advertencia"])
            print("  " + rep["note_hw"])
        else:
            print("FFmpeg: NO ENCONTRADO (instalar: winget install Gyan.FFmpeg | brew install ffmpeg)")
        print("Modulos Python: " + ", ".join("%s=%s" % (k, "sí" if v else "no") for k, v in rep["python_modules"].items()))
        print("Binarios: " + ", ".join("%s=%s" % (k, "sí" if v else "no") for k, v in rep["binaries"].items()))
        print("Voz local: " + (", ".join(voices) if voices else "ninguna detectada (usar un servicio o instalar Piper/Kokoro)"))
        print("Resumen: " + json.dumps(rep["summary"], ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    main_guard(main)
