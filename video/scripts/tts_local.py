#!/usr/bin/env python3
"""Voz en off con el sintetizador del propio sistema (sin red, sin instalar nada).

  tts_local.py --list-voices
  tts_local.py guion.txt --outdir voz [--voice NOMBRE] [--rate N] [--prefix voz] [--sample-rate 48000]

Lee un guion de texto (UTF-8, una línea = una locución; las líneas vacías se omiten) y
escribe voz01.wav, voz02.wav, ... Cada archivo corresponde a una escena: sus duraciones se
leen luego con ffprobe (make_video.py lo hace) y fijan la duración de la escena.

  Windows : System.Speech (SAPI) vía PowerShell. Probado en Windows 11. Las voces
            instaladas dependen del equipo (a menudo solo es-ES y en-US); la salida
            nativa es WAV 22.050 Hz mono, se remuestrea con ffmpeg a --sample-rate.
  macOS   : comando `say` (NO EJECUTADO en este equipo; implementado según su documentación).
  Otros   : sin sintetizador del sistema; ver references/audio-y-subtitulos.md (Piper,
            Kokoro u otros TTS abiertos, [F]/[P]).

La calidad de estas voces es de borrador. Una voz sintética se rotula como tal cuando
puede confundirse con una persona (references/seguridad-y-derechos.md).

Códigos de salida: 0 = todo sintetizado; 1 = falló alguna locución; 2 = uso inválido o sin
sintetizador disponible.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import ToolError, check_path, find_bin, run, main_guard  # noqa: E402

PS_LIST = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
           "$s.GetInstalledVoices() | ForEach-Object { $_.VoiceInfo.Name + ' | ' + $_.VoiceInfo.Culture.Name }; $s.Dispose()")
PS_SPEAK = ("[Console]::OutputEncoding = [Text.Encoding]::UTF8; Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "if ($env:TTS_VOICE) { $s.SelectVoice($env:TTS_VOICE) }; "
            "if ($env:TTS_RATE) { $s.Rate = [int]$env:TTS_RATE }; "
            "$lines = [IO.File]::ReadAllLines($env:TTS_IN, [Text.Encoding]::UTF8); $i = 0; "
            "foreach ($l in $lines) { if ($l.Trim().Length -eq 0) { continue }; $i++; "
            "$p = Join-Path $env:TTS_OUT ($env:TTS_PREFIX + $i.ToString('00') + '.raw.wav'); "
            "$s.SetOutputToWaveFile($p); $s.Speak($l); $s.SetOutputToNull() }; $s.Dispose(); Write-Output $i")
VOICE_RE = re.compile(r"^[\w .()-]{1,80}$", re.U)


def powershell():
    return shutil.which("powershell") or shutil.which("pwsh")


def list_voices():
    if sys.platform == "win32" and powershell():
        rc, out, err = run([powershell(), "-NoProfile", "-NonInteractive", "-Command", PS_LIST], timeout=60)
        if rc != 0:
            raise ToolError("no se pudieron listar las voces: %s" % err.strip()[-300:])
        print(out.strip())
        return 0
    if sys.platform == "darwin" and shutil.which("say"):
        rc, out, _ = run(["say", "-v", "?"], timeout=30)
        print(out.strip())
        return 0
    raise ToolError("no hay sintetizador del sistema en esta plataforma; use Piper o Kokoro (references/audio-y-subtitulos.md)")


def resample(raw, final, sr):
    rc, _, err = run([find_bin("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y", "-i", raw, "-ar", str(sr), "-ac", "1", final], timeout=120)
    if rc != 0:
        raise ToolError("ffmpeg no pudo remuestrear %s: %s" % (raw, err.strip()[-200:]))
    os.remove(raw)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("script", nargs="?", help="guion de texto, una locución por línea")
    ap.add_argument("--outdir")
    ap.add_argument("--list-voices", action="store_true")
    ap.add_argument("--voice", help="nombre exacto de la voz (ver --list-voices)")
    ap.add_argument("--rate", type=int, help="velocidad SAPI de -10 a 10 (macOS: palabras por minuto)")
    ap.add_argument("--prefix", default="voz")
    ap.add_argument("--sample-rate", dest="sr", type=int, default=48000)
    a = ap.parse_args()
    if a.list_voices:
        return list_voices()
    if not a.script or not a.outdir:
        ap.error("se requieren el guion y --outdir (o --list-voices)")
    if a.voice and not VOICE_RE.match(a.voice):
        raise ToolError("nombre de voz no permitido")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,20}", a.prefix):
        raise ToolError("--prefix inválido")
    if a.rate is not None and not (-10 <= a.rate <= 400):
        raise ToolError("--rate fuera de rango")
    script = check_path(a.script, must_exist=True, label="guion")
    outdir = check_path(a.outdir, label="carpeta de salida")
    os.makedirs(outdir, exist_ok=True)
    with open(script, "r", encoding="utf-8-sig") as f:
        lines = [l.strip() for l in f if l.strip()]
    if not lines:
        raise ToolError("el guion no tiene líneas")
    if sys.platform == "win32" and powershell():
        env = dict(os.environ, TTS_IN=script, TTS_OUT=outdir, TTS_PREFIX=a.prefix, TTS_VOICE=a.voice or "",
                   TTS_RATE="" if a.rate is None else str(a.rate))
        r = subprocess.run([powershell(), "-NoProfile", "-NonInteractive", "-Command", PS_SPEAK], env=env,
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=600)
        if r.returncode != 0:
            print("error: SAPI falló: %s" % r.stderr.decode("utf-8", "replace").strip()[-400:], file=sys.stderr)
            return 1
        failed = 0
        for i in range(1, len(lines) + 1):
            raw = os.path.join(outdir, "%s%02d.raw.wav" % (a.prefix, i))
            if os.path.exists(raw):
                resample(raw, os.path.join(outdir, "%s%02d.wav" % (a.prefix, i)), a.sr)
            else:
                failed += 1
        print("%d locuciones escritas en %s (%d fallidas)" % (len(lines) - failed, outdir, failed))
        return 1 if failed else 0
    if sys.platform == "darwin" and shutil.which("say"):
        failed = 0
        for i, l in enumerate(lines, 1):
            aiff = os.path.join(outdir, "%s%02d.aiff" % (a.prefix, i))
            cmd = ["say", "-o", aiff] + (["-v", a.voice] if a.voice else []) + (["-r", str(a.rate)] if a.rate else []) + ["--", l]
            rc, _, _ = run(cmd, timeout=120)
            if rc != 0:
                failed += 1
                continue
            resample(aiff, os.path.join(outdir, "%s%02d.wav" % (a.prefix, i)), a.sr)
        print("%d locuciones escritas en %s (%d fallidas) [macOS: no ejecutado en el equipo de desarrollo]" % (len(lines) - failed, outdir, failed))
        return 1 if failed else 0
    raise ToolError("no hay sintetizador del sistema; use Piper o Kokoro (references/audio-y-subtitulos.md)")


if __name__ == "__main__":
    main_guard(main)
