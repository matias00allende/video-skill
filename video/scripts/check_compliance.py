#!/usr/bin/env python3
"""Cumplimiento del guion: compara lo planeado en el manifiesto contra el video ensamblado.

Comprobaciones (todas sin red):
  1. La duración del video coincide con la línea de tiempo del manifiesto.
  2. Cada escena cae dentro del video y, si tiene audio, hay señal de voz en su ventana.
  3. Con --transcript (SRT o texto de una transcripción del video final): el texto dicho en
     la ventana de cada escena se compara con su 'narration' (o 'caption') del manifiesto;
     similitud de palabras (difflib) bajo --min-similarity marca la escena.
  4. Con --transcribe: genera esa transcripción con el módulo whisper SI está instalado
     (no se instala nada; si falta, se informa). Un modelo no descargado puede requerir red
     la primera vez: úselo con el modelo ya presente (--model).

Lo que no hay transcripción para verificar se declara como NO VERIFICADO. La
transcripción automática también se equivoca (nombres propios, siglas, cifras): un
marcado es una señal para escuchar esa escena, no una prueba.

Códigos de salida: 0 = sin diferencias; 1 = hay escenas o duraciones que no cumplen;
2 = uso inválido.
"""
import argparse
import difflib
import json
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import ToolError, check_path, find_bin, run, media_duration, main_guard  # noqa: E402
import make_video  # noqa: E402
import srt_tools  # noqa: E402


def norm_words(text):
    t = unicodedata.normalize("NFKD", text.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.findall(r"[a-z0-9]+", t)


def window_mean_db(video, t0, t1):
    rc, _, err = run([find_bin("ffmpeg"), "-hide_banner", "-nostats", "-ss", "%.3f" % t0, "-t", "%.3f" % max(0.1, t1 - t0),
                      "-i", video, "-vn", "-af", "volumedetect", "-f", "null", "-"], timeout=300)
    m = re.search(r"mean_volume: (-?[\d.]+|-inf) dB", err)
    return float(m.group(1)) if m and m.group(1) != "-inf" else -91.0


def cues_in_window(cues, t0, t1):
    return " ".join(c["text"] for c in cues if c["end"] > t0 and c["start"] < t1)


def load_transcript(path):
    txt = srt_tools.read_text(path)
    if "-->" in txt:
        return srt_tools.parse_cues(txt)
    return [{"start": 0.0, "end": 1e9, "text": txt}]


def whisper_cues(video, model):
    try:
        import whisper
    except ImportError:
        raise ToolError("--transcribe requiere el módulo whisper (no instalado; no se instala automáticamente)")
    m = whisper.load_model(model)
    r = m.transcribe(video, language="es", temperature=0.0, condition_on_previous_text=False)
    return [{"start": s["start"], "end": s["end"], "text": s["text"]} for s in r["segments"]]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("manifest")
    ap.add_argument("video", help="video ensamblado a comprobar")
    ap.add_argument("--transcript", help="SRT o texto con la transcripción del video final")
    ap.add_argument("--transcribe", action="store_true", help="transcribir con whisper si está instalado")
    ap.add_argument("--model", default="small", help="modelo whisper (defecto small)")
    ap.add_argument("--min-similarity", dest="min_sim", type=float, default=0.75)
    ap.add_argument("--duration-tol", dest="dtol", type=float, default=0.25)
    ap.add_argument("--min-voice-db", dest="min_db", type=float, default=-50.0)
    ap.add_argument("--allow-outside", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    pl = make_video.load_manifest(a.manifest, allow_outside=a.allow_outside)
    video = check_path(a.video, must_exist=True, label="video")
    vdur = media_duration(video)
    rows, fails = [], 0
    ok = abs(vdur - pl["total"]) <= a.dtol
    rows.append({"check": "duracion_total", "ok": ok, "detail": "video %.2f s, manifiesto %.2f s" % (vdur, pl["total"])})
    fails += 0 if ok else 1
    cues = None
    if a.transcript:
        cues = load_transcript(check_path(a.transcript, must_exist=True, label="transcripción"))
    elif a.transcribe:
        cues = whisper_cues(video, a.model)
    for sc, raw in zip(pl["scenes"], pl["raw"]["scenes"]):
        row = {"check": "escena " + sc["id"], "ok": True, "detail": []}
        if sc["end"] > vdur + a.dtol:
            row["ok"] = False
            row["detail"].append("termina en %.2f s, después del fin del video (%.2f s)" % (sc["end"], vdur))
        if sc["audio"] and sc["end"] <= vdur + a.dtol:
            db = window_mean_db(video, sc["audio_start"], sc["audio_start"] + sc["adur"])
            if db < a.min_db:
                row["ok"] = False
                row["detail"].append("sin voz en su ventana (nivel medio %.1f dB)" % db)
            else:
                row["detail"].append("voz presente (%.1f dB)" % db)
        expected = raw.get("narration") or raw.get("caption")
        if isinstance(expected, list):
            expected = " ".join(str(x) for x in expected)
        if expected and cues is not None:
            if sc["audio"]:
                t0, t1 = sc["audio_start"] - 0.3, sc["audio_start"] + sc["adur"] + 0.3
            else:
                t0, t1 = sc["start"], sc["end"]
            said = cues_in_window(cues, t0, t1) if cues[0]["end"] < 1e8 else cues[0]["text"]
            ratio = difflib.SequenceMatcher(None, norm_words(expected), norm_words(said)).ratio()
            row["similarity"] = round(ratio, 3)
            if ratio < a.min_sim:
                row["ok"] = False
                row["detail"].append("texto distinto del guion (similitud %.2f < %.2f)" % (ratio, a.min_sim))
            else:
                row["detail"].append("texto coincide (%.2f)" % ratio)
        elif expected:
            row["detail"].append("NO VERIFICADO: texto dicho (sin transcripción)")
        fails += 0 if row["ok"] else 1
        row["detail"] = "; ".join(row["detail"])
        rows.append(row)
    if a.json:
        print(json.dumps({"ok": fails == 0, "checks": rows}, indent=2, ensure_ascii=False))
    else:
        for r in rows:
            print("[%s] %-18s %s" % ("PASS" if r["ok"] else "FAIL", r["check"], r["detail"]))
        print("\n%d diferencias." % fails)
    return 1 if fails else 0


if __name__ == "__main__":
    main_guard(main)
