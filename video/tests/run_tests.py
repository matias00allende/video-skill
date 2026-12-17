#!/usr/bin/env python3
"""Pruebas automatizadas de la skill video con material 100% sintético.

Genera con FFmpeg (lavfi) imágenes, clips, tonos y, si el sistema lo permite, voz
sintética (Windows: System.Speech via PowerShell; macOS: say; si no, tono).
Ensambla un video con make_video.py, lo pasa por qc_video.py, genera hoja de
contactos y fotogramas, normaliza audio y planta defectos que qc debe detectar
(silencio, congelado, negro, volumen alto con true peak, SRT con solapes y CPS,
pix_fmt incorrecto). Prueba también edición de material existente (recortar,
cambiar la velocidad de un tramo, concatenar, sustituir audio, reencuadrar).

Uso:  python run_tests.py [--workdir CARPETA] [--keep]
Salida: 0 si no hay fallos (las pruebas con dependencia ausente se omiten con
aviso); 1 si alguna falla; 2 si falta FFmpeg.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback

sys.dont_write_bytecode = True  # las pruebas no deben dejar __pycache__ en el repositorio
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"  # tampoco los procesos hijos
HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
sys.path.insert(0, SCRIPTS)

import _common  # noqa: E402
import make_video  # noqa: E402
import qc_video  # noqa: E402
import srt_tools  # noqa: E402
import normalize_audio  # noqa: E402

RESULTS = []


def record(name, status, detail=""):
    RESULTS.append((name, status, detail))
    print("[%s] %s%s" % (status, name, (" - " + detail) if detail else ""))


def check(name, cond, detail=""):
    record(name, "PASS" if cond else "FAIL", detail)
    return bool(cond)


def skip(name, why):
    record(name, "SKIP", why)


def ff(*args):
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"] + list(args)
    r = subprocess.run(_common.with_nostdin(cmd), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg falló: %s\n%s" % (" ".join(cmd), r.stderr.decode("utf-8", "replace")[-600:]))


def dur(path):
    return _common.media_duration(path)


def script(name, *args):
    """Ejecuta un script de la skill como CLI. Devuelve (rc, stdout, stderr)."""
    return _common.run([sys.executable, os.path.join(SCRIPTS, name)] + list(args))


def synth_speech(path, text):
    """Voz del sistema si existe; devuelve True si es voz real, False si es tono."""
    try:
        if sys.platform == "win32" and shutil.which("powershell"):
            wav = path + ".sapi.wav"
            env = dict(os.environ, TTS_OUT=wav, TTS_TEXT=text)
            ps = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                  "$s.SetOutputToWaveFile($env:TTS_OUT); $s.Speak($env:TTS_TEXT); $s.Dispose()")
            r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], env=env,
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
            if r.returncode == 0 and os.path.exists(wav) and os.path.getsize(wav) > 1000:
                ff("-i", wav, "-ar", "48000", "-ac", "1", path)
                return True
        elif sys.platform == "darwin" and shutil.which("say"):
            aiff = path + ".aiff"
            subprocess.run(["say", "-o", aiff, text], check=True, timeout=60, stdin=subprocess.DEVNULL)
            ff("-i", aiff, "-ar", "48000", "-ac", "1", path)
            return True
    except Exception:
        pass
    ff("-f", "lavfi", "-i", "sine=f=220:d=2.6", "-af", "tremolo=f=4:d=0.6", "-ar", "48000", "-ac", "1", path)
    return False


def make_baseline(path, seconds=6, vsize="320x180", pix="yuv420p", audio_filter=None, video_chain=None,
                  extra_audio="sine=f=440", faststart=True):
    """Video sano de referencia: movimiento continuo y tono a ~-16 LUFS."""
    vsrc = "testsrc2=s=%s:r=30:d=%d" % (vsize, seconds)
    af = audio_filter if audio_filter is not None else "volume=5.8dB"
    args = ["-f", "lavfi", "-i", vsrc, "-f", "lavfi", "-i", "%s:d=%d" % (extra_audio, seconds)]
    tags = "setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv"
    args += ["-vf", (video_chain + "," + tags) if video_chain else tags]
    args += ["-af", af, "-c:v", "libx264", "-pix_fmt", pix, "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2",
             "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-shortest"]
    if faststart:
        args += ["-movflags", "+faststart"]
    ff(*(args + [path]))


def qc(path, **kw):
    cfg = dict(qc_video.BASE)
    cfg.update(qc_video.PROFILES["web"])
    cfg.update(kw.pop("cfg", {}))
    rep, m, j = qc_video.run_qc(path, cfg, **kw)
    return {i["check"]: i for i in rep.items}, rep


def failed(items):
    return sorted(k for k, v in items.items() if v["status"] == "fail")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workdir")
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args()
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        print("falta ffmpeg/ffprobe en PATH", file=sys.stderr)
        return 2
    if a.workdir:  # subcarpeta propia: nunca se borra nada ajeno dentro de --workdir
        wd = os.path.join(os.path.abspath(a.workdir), "video_skill_tests")
        shutil.rmtree(wd, ignore_errors=True)
        os.makedirs(wd)
    else:
        wd = tempfile.mkdtemp(prefix="video_skill_tests_")
    t0 = time.time()
    try:
        run_all(wd)
    except Exception:
        traceback.print_exc()
        record("ejecución de la suite", "FAIL", "excepcion no controlada")
    finally:
        if not a.keep:
            shutil.rmtree(wd, ignore_errors=True)
    n = {s: sum(1 for r in RESULTS if r[1] == s) for s in ("PASS", "FAIL", "SKIP")}
    print("\n== %d PASS, %d FAIL, %d SKIP en %.1f s (ffmpeg %s) ==" % (n["PASS"], n["FAIL"], n["SKIP"], time.time() - t0,
                                                                     _common.ffmpeg_version()))
    return 1 if n["FAIL"] else 0


def run_all(wd):
    # ---------------------------------------------------------------- CLIs y entorno
    for s in ("detect_env.py", "probe_video.py", "qc_video.py", "contact_sheet.py", "frames.py", "identity_check.py",
              "normalize_audio.py", "make_video.py", "srt_tools.py", "edit_video.py", "tts_local.py",
              "check_compliance.py", "cuts_check.py", "check_repo.py"):
        rc, out, err = _common.run([sys.executable, os.path.join(HERE if s == "check_repo.py" else SCRIPTS, s), "--help"])
        check("--help de %s" % s, rc == 0 and "usage" in out.lower(), "rc=%d" % rc)
    rc, out, _ = script("detect_env.py", "--json")
    env = json.loads(out)
    check("detect_env reporta libx264, aac y filtros clave", rc == 0 and env["encoders"]["libx264"]
          and all(env["filters"][f] for f in ("xfade", "loudnorm", "subtitles", "drawtext")), "rc=%d" % rc)
    rc, out, err = script("probe_video.py", os.path.join(wd, "no_existe.mp4"))
    check("probe_video: archivo inexistente -> código 2", rc == 2, "rc=%d" % rc)
    rc, out, err = script("probe_video.py", "--archivo-con-control\x07")
    check("rutas con caracteres de control se rechazan", rc == 2, "rc=%d" % rc)

    # ---------------------------------------------------------------- material sintético
    asset = os.path.join(wd, "assets")
    os.makedirs(asset)
    P = lambda n: os.path.join(asset, n)
    ff("-f", "lavfi", "-i", "testsrc2=s=640x360", "-frames:v", "1", P("img1.png"))
    ff("-f", "lavfi", "-i", "smptebars=s=640x480", "-frames:v", "1", P("img2.png"))
    ff("-f", "lavfi", "-i", "mandelbrot=s=640x360", "-frames:v", "1", P("img3.png"))
    shutil.copyfile(P("img3.png"), P("img3 %d [x].png"))  # nombre con % y corchetes (el demuxer de imágenes lo interpretaría)
    ff("-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=4", "-c:v", "libx264", "-pix_fmt", "yuv420p", P("clip.mp4"))
    ff("-f", "lavfi", "-i", "sine=f=200:d=12", "-ar", "48000", P("music.wav"))
    real1 = synth_speech(P("voz1.wav"), "Esta es una prueba sintética del montaje.")
    real2 = synth_speech(P("voz2.wav"), "Segunda escena de la prueba.")
    record("voz sintética del sistema", "PASS" if real1 else "SKIP",
           "voz real" if real1 else "sin voz del sistema: se usa un tono modulado")
    lines = "Primera línea del subtítulo de prueba.\nSegunda línea, un poco más larga que la anterior.\nTercera y última."
    with open(P("guion.txt"), "w", encoding="utf-8") as f:
        f.write(lines)

    # ---------------------------------------------------------------- srt_tools
    rc, out, _ = script("srt_tools.py", "distribute", P("guion.txt"), "--duration", "7.8", "--out", P("subs.srt"))
    check("srt_tools distribute crea SRT", rc == 0 and os.path.exists(P("subs.srt")))
    rc, out, _ = script("srt_tools.py", "validate", P("subs.srt"))
    check("srt_tools validate acepta SRT sano", rc == 0, out.strip().splitlines()[0] if out else "")
    rc, _, _ = script("srt_tools.py", "convert", P("subs.srt"), P("subs.vtt"))
    cues_vtt = srt_tools.parse_cues(srt_tools.read_text(P("subs.vtt")))
    check("srt_tools convert srt->vtt conserva los subtítulos", rc == 0 and len(cues_vtt) == 3)
    script("srt_tools.py", "shift", P("subs.srt"), P("shifted.srt"), "--offset", "1.5")
    sh = srt_tools.parse_cues(srt_tools.read_text(P("shifted.srt")))
    base = srt_tools.parse_cues(srt_tools.read_text(P("subs.srt")))
    check("srt_tools shift desplaza 1.5 s", abs(sh[0]["start"] - base[0]["start"] - 1.5) < 0.01)
    bad_srt = P("malo.srt")
    with open(bad_srt, "w", encoding="utf-8") as f:
        f.write("1\n00:00:00,000 --> 00:00:02,000\nHola\n\n"
                "2\n00:00:01,500 --> 00:00:03,000\nSe solapa con el anterior\n\n"
                "3\n00:00:03,100 --> 00:00:03,600\nEste subtítulo tiene demasiado texto para durar solo medio segundo en pantalla\n")
    rc, out, _ = script("srt_tools.py", "validate", bad_srt, "--json")
    codes = {i["code"] for i in json.loads(out)["issues"]}
    check("SRT defectuoso: solape, CPS y línea larga detectados",
          rc == 1 and {"solape", "cps_alto", "linea_larga"} <= codes, ",".join(sorted(codes)))

    # ---------------------------------------------------------------- make_video: ensamblado
    man = {
        "output": {"file": "demo.mp4", "width": 640, "height": 360, "fps": 30, "crf": 24, "preset": "veryfast"},
        "defaults": {"transition": "fade", "transition_duration": 0.4},
        "scenes": [
            {"id": "intro", "image": "assets/img1.png", "audio": "assets/voz1.wav", "kenburns": True,
             "text": "Titulo: 100% \"prueba\" 'x' %{pts} $(no) ; [a]"},
            {"id": "mapa", "image": "assets/img3 %d [x].png", "duration": 2.5, "kenburns": True, "transition": "slideleft"},
            {"id": "clip", "clip": "assets/clip.mp4", "audio": "assets/voz2.wav", "trim": [0, 3], "text": "Clip",
             "transition": "wipeleft"},
        ],
        "audio": {"music": "assets/music.wav", "music_volume": 0.2, "ducking": True, "normalize_lufs": -16},
        "subtitles": {"srt": "assets/subs.srt", "burn": True},
        "meta": {"modelo": "ninguno (material sintético)", "seed": 0},
    }
    mpath = os.path.join(wd, "manifest.json")
    with open(mpath, "w", encoding="utf-8") as f:
        json.dump(man, f, indent=2)
    out = os.path.join(wd, "demo.mp4")
    rc, o, e = script("make_video.py", mpath, "--dry-run")
    check("make_video --dry-run muestra el filtergraph sin generar archivo", rc == 0 and "xfade" in o and not os.path.exists(out))
    rc, o, e = script("make_video.py", mpath)
    ok = check("make_video ensambla el video", rc == 0 and os.path.exists(out), (e or o).strip()[-300:])
    if ok:
        pl = make_video.load_manifest(mpath)
        d = dur(out)
        check("duración del video = línea de tiempo calculada (+-0.15 s)", abs(d - pl["total"]) < 0.15,
              "%.2f vs %.2f" % (d, pl["total"]))
        items, rep = qc(out, cfg={"lufs_tol": 1.5}, srt=P("subs.srt"))
        check("qc_video aprueba el video ensamblado", not failed(items),
              ", ".join("%s=%s" % (k, items[k]["value"]) for k in failed(items)))
        check("ensamblado: yuv420p, 640x360, 30 fps, faststart, 48 kHz",
              items["pix_fmt"]["status"] == "pass" and items["resolution"]["value"] == "640x360"
              and items["faststart"]["status"] == "pass" and items["sample_rate"]["status"] == "pass")
        check("se escribio el registro .build.json con hashes y meta",
              os.path.exists(out + ".build.json") and json.load(open(out + ".build.json"))["meta"]["seed"] == 0)
        rc, o, _ = script("contact_sheet.py", out, "--out", os.path.join(wd, "hoja.png"), "--cols", "4", "--rows", "2")
        check("contact_sheet genera la hoja", rc == 0 and os.path.getsize(os.path.join(wd, "hoja.png")) > 2000, o.strip())
        rc, o, _ = script("contact_sheet.py", out, "--out", os.path.join(wd, "hoja2.png"), "--engine", "ffmpeg")
        check("contact_sheet con motor ffmpeg (sin Pillow)", rc == 0 and os.path.exists(os.path.join(wd, "hoja2.png")))
        rc, o, _ = script("frames.py", out, "--outdir", os.path.join(wd, "fr"), "--times", "0.5,3,5", "--json")
        fr = json.loads(o)["frames"] if rc == 0 else []
        check("frames.py extrae 3 fotogramas en tiempos exactos", len(fr) == 3 and all(x["ok"] for x in fr))
        rc, o, _ = script("frames.py", out, "--outdir", os.path.join(wd, "fr2"), "--manifest", mpath, "--json")
        check("frames.py --manifest extrae el punto medio de cada escena",
              rc == 0 and len(json.loads(o)["frames"]) == 3, o.strip()[:120] if rc else "")
        try:
            import PIL  # noqa: F401
            have_pil = True
        except ImportError:
            have_pil = False
        if have_pil:
            rc, o, _ = script("identity_check.py", out, "--reference", fr[0]["file"], "--count", "5", "--max-dhash", "64", "--min-hist", "0")
            check("identity_check corre sobre el video (umbrales abiertos -> 0)", rc == 0, o.strip().splitlines()[-1] if o else "")
        else:
            skip("identity_check", "Pillow no instalado")
    # texto malicioso: no ejecuto expansion (si hubiera expansion el pts se renderizaria; aqui basta que no rompa el grafo)
    check("texto con comillas, %{...}, $() y corchetes no rompe el filtergraph", ok)

    # ---------------------------------------------------------------- contrato de tiempo y rutas
    bad = dict(man)
    bad["scenes"] = [{"image": "assets/img1.png", "audio": "assets/voz1.wav", "duration": 0.5}]
    bp = os.path.join(wd, "corto.json")
    json.dump(bad, open(bp, "w"))
    rc, o, e = script("make_video.py", bp, "--dry-run")
    check("audio mas largo que la escena declarada: se extiende y avisa (0 y aviso)", rc == 0 and "se extiende" in o, o.strip()[-160:])
    bad["defaults"] = {"on_audio_overrun": "error"}
    json.dump(bad, open(bp, "w"))
    rc, o, e = script("make_video.py", bp, "--dry-run")
    check("on_audio_overrun=error falla con codigo 2", rc == 2 and "audio" in e, e.strip()[-120:])
    out_man = dict(man)
    out_man["scenes"] = [{"image": "../fuera.png"}]
    op = os.path.join(wd, "fuera.json")
    json.dump(out_man, open(op, "w"))
    open(os.path.join(os.path.dirname(wd), "fuera.png"), "wb").close() if False else None
    rc, _, e = script("make_video.py", op, "--dry-run")
    check("ruta con .. fuera de la carpeta del manifiesto se rechaza (código 2)", rc == 2 and "allow-outside" in e, e.strip()[-120:])

    # color: BT.709 correcto (solo con Pillow)
    try:
        from PIL import Image
        ff("-f", "lavfi", "-i", "color=c=0xC82828:s=640x360", "-frames:v", "1", P("rojo.png"))
        cm = {"output": {"file": "rojo.mp4", "width": 640, "height": 360, "fps": 30, "preset": "veryfast"},
              "scenes": [{"image": "assets/rojo.png", "duration": 1.0}], "audio": {"silent_track": True}}
        cp = os.path.join(wd, "color.json")
        json.dump(cm, open(cp, "w"))
        rc, _, e = script("make_video.py", cp)
        ff("-i", os.path.join(wd, "rojo.mp4"), "-ss", "0.5", "-frames:v", "1", os.path.join(wd, "rojo_dec.png"))
        px = Image.open(os.path.join(wd, "rojo_dec.png")).convert("RGB").getpixel((320, 180))
        check("color: rojo 200,40,40 sobrevive al encode BT.709 (+-10)", rc == 0 and all(abs(x - y) <= 10 for x, y in zip(px, (200, 40, 40))),
              "pixel=%s" % (px,))
    except ImportError:
        skip("prueba de color BT.709", "Pillow no instalado")

    # subtitulos suaves, proxy y velocidad ajustada
    sm = {"output": {"file": "suave.mp4", "width": 640, "height": 360, "fps": 30, "preset": "veryfast"},
          "scenes": [{"image": "assets/img1.png", "duration": 2.0},
                     {"clip": "assets/clip.mp4", "trim": [0, 3], "duration": 2.5, "fit_speed": True, "transition": "cut"}],
          "audio": {"silent_track": True},
          "subtitles": {"srt": "assets/subs.srt", "burn": False, "language": "spa"}}
    sp_ = os.path.join(wd, "suave.json")
    json.dump(sm, open(sp_, "w"))
    rc, o, e = script("make_video.py", sp_)
    jj = _common.ffprobe_json(os.path.join(wd, "suave.mp4")) if rc == 0 else {"streams": []}
    kinds = [x.get("codec_type") for x in jj["streams"]]
    check("make_video: subtitulos suaves (mov_text), pista de audio silenciosa y fit_speed",
          rc == 0 and "subtitle" in kinds and "audio" in kinds and abs(dur(os.path.join(wd, "suave.mp4")) - 4.5) < 0.2,
          "rc=%d streams=%s" % (rc, kinds))
    rc, o, e = script("make_video.py", sp_, "--preview", "--out", os.path.join(wd, "proxy.mp4"))
    check("make_video muestra avance por stderr", rc == 0 and "progreso:" in e, e.strip()[-80:])
    v = _common.video_stream(_common.ffprobe_json(os.path.join(wd, "proxy.mp4"))) if rc == 0 else {}
    check("make_video --preview con --out genera proxy 640x360", rc == 0 and (v.get("width"), v.get("height")) == (640, 360), "rc=%d" % rc)
    rc, o, e = script("qc_video.py", os.path.join(wd, "suave.mp4"), "--width", "640", "--height", "360", "--aspect", "16:9",
                      "--fps", "30", "--no-require-audio", "--lufs-tol", "100", "--json")
    items_ = {i["check"]: i["status"] for i in json.loads(o)["checks"]}
    check("qc_video: resolucion, aspecto y fps esperados se verifican", items_.get("resolution") == "pass"
          and items_.get("aspect") == "pass" and items_.get("fps_expected") == "pass", str(items_.get("fps_expected")))
    rc, o, e = script("qc_video.py", os.path.join(wd, "suave.mp4"), "--aspect", "9:16", "--lufs-tol", "100")
    check("qc_video: aspecto distinto del esperado falla", rc == 1 and "aspect" in o)

    # identity_check: deriva plantada
    try:
        import PIL  # noqa: F401
        os.makedirs(os.path.join(wd, "carpeta_id"))
        shutil.copyfile(P("img1.png"), os.path.join(wd, "carpeta_id", "igual.png"))
        ff("-f", "lavfi", "-i", "color=c=0xC82828:s=640x360", "-frames:v", "1", os.path.join(wd, "carpeta_id", "distinta.png"))
        rc, o, _ = script("identity_check.py", os.path.join(wd, "carpeta_id"), "--reference", P("img1.png"), "--json")
        rows = {r["frame"]: r["flagged"] for r in json.loads(o)["rows"]}
        check("identity_check: marca la imagen distinta y no la igual", rc == 1 and rows.get("distinta.png") and not rows.get("igual.png"), str(rows))
    except ImportError:
        skip("identity_check con deriva plantada", "Pillow no instalado")

    # detect_env sin ffmpeg en PATH
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "detect_env.py")], env=dict(os.environ, PATH=os.path.dirname(sys.executable)),
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    check("detect_env sin ffmpeg en PATH devuelve 1 y lo dice", r.returncode == 1 and b"NO ENCONTRADO" in r.stdout, "rc=%d" % r.returncode)

    # ---------------------------------------------------------------- normalización de audio
    ff("-f", "lavfi", "-i", "sine=f=300:d=8,volume=14dB", "-ar", "44100", P("fuerte.wav"))
    r = normalize_audio.normalize(P("fuerte.wav"), os.path.join(wd, "norm.wav"), target=-16.0, tp=-1.5)
    check("normalize_audio: -16 LUFS +-1 y 48 kHz tras loudnorm", abs(r["output"]["I"] + 16) <= 1.0 and r["sample_rate"] == 48000,
          "I=%s sr=%s (entrada I=%s)" % (r["output"]["I"], r["sample_rate"], r["input"]["I"]))
    check("normalize_audio: true peak <= -1.2 dBTP", r["output"]["TP"] <= -1.2, "TP=%s" % r["output"]["TP"])
    rc, o, _ = script("normalize_audio.py", P("fuerte.wav"), os.path.join(wd, "norm2.wav"), "--target", "-23", "--json")
    check("normalize_audio CLI a -23 LUFS (EBU)", rc == 0 and abs(json.loads(o)["output"]["I"] + 23) <= 1.0)

    # ---------------------------------------------------------------- defectos plantados
    good = os.path.join(wd, "sano.mp4")
    make_baseline(good)
    items, _ = qc(good, cfg={"lufs_tol": 1.5})
    check("línea base sana: qc sin fallos", not failed(items), ", ".join("%s=%s" % (k, items[k]["value"]) for k in failed(items)))

    d1 = os.path.join(wd, "d_silencio.mp4")
    make_baseline(d1, audio_filter="volume=5.8dB,volume=enable='between(t,1,5)':volume=0")
    items, _ = qc(d1, cfg={"lufs_tol": 6})
    check("defecto: silencio largo detectado", items["silence"]["status"] == "fail", items["silence"]["detail"])

    d2 = os.path.join(wd, "d_congelado.mp4")
    ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=30:d=2", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=30:d=0.04",
       "-f", "lavfi", "-i", "sine=f=440:d=7,volume=5.8dB", "-filter_complex",
       "[1:v]loop=loop=-1:size=1,trim=duration=5,setpts=PTS-STARTPTS[fz];[0:v][fz]concat=n=2:v=1:a=0,format=yuv420p[v]",
       "-map", "[v]", "-map", "2:a", "-c:v", "libx264", "-c:a", "aac", "-ar", "48000", "-shortest", "-movflags", "+faststart", d2)
    items, _ = qc(d2, cfg={"lufs_tol": 6})
    check("defecto: tramo congelado detectado", items["freeze"]["status"] == "fail", items["freeze"]["detail"])

    d3 = os.path.join(wd, "d_negro.mp4")
    ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=30:d=3", "-f", "lavfi", "-i", "color=c=black:s=320x180:r=30:d=3",
       "-f", "lavfi", "-i", "testsrc2=s=320x180:r=30:d=3", "-f", "lavfi", "-i", "sine=f=440:d=9,volume=5.8dB",
       "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0,format=yuv420p[v]", "-map", "[v]", "-map", "3:a",
       "-c:v", "libx264", "-c:a", "aac", "-ar", "48000", "-shortest", "-movflags", "+faststart", d3)
    items, _ = qc(d3, cfg={"lufs_tol": 6})
    check("defecto: tramo negro detectado", items["black"]["status"] == "fail", items["black"]["detail"])

    d4 = os.path.join(wd, "d_fuerte.mp4")
    make_baseline(d4, audio_filter="pan=stereo|c0=c0|c1=c0,volume=17.6dB")
    items, _ = qc(d4)
    check("defecto: volumen alto detectado (loudness y true peak)",
          items["loudness"]["status"] == "fail" and items["true_peak"]["status"] == "fail",
          "I=%s TP=%s" % (items["loudness"]["value"], items["true_peak"]["value"]))

    d4b = os.path.join(wd, "d_clip.mp4")
    make_baseline(d4b, audio_filter="pan=stereo|c0=c0|c1=c0,volume=30dB,alimiter=limit=1:level=0")
    items, _ = qc(d4b)
    check("defecto: clipping detectado", items["clipping"]["status"] == "fail", "max=%s" % items["clipping"]["value"])

    d5 = os.path.join(wd, "d_pixfmt.mp4")
    make_baseline(d5, pix="yuv444p")
    items, _ = qc(d5, cfg={"lufs_tol": 6})
    check("defecto: pix_fmt distinto de yuv420p detectado", items["pix_fmt"]["status"] == "fail", str(items["pix_fmt"]["value"]))

    d6 = os.path.join(wd, "d_faststart.mp4")
    make_baseline(d6, faststart=False)
    items, _ = qc(d6, cfg={"lufs_tol": 6})
    check("defecto: sin faststart detectado", items["faststart"]["status"] == "fail")

    d7 = os.path.join(wd, "d_vfr.mp4")
    ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=30:d=6", "-f", "lavfi", "-i", "sine=f=440:d=6,volume=5.8dB",
       "-vf", "select='gt(random(1),0.5)'", "-fps_mode", "passthrough",
       "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", "-movflags", "+faststart", d7)
    items, _ = qc(d7, cfg={"lufs_tol": 20})
    check("defecto: fps variable detectado", items["fps_constant"]["status"] == "fail", items["fps_constant"]["detail"])

    d8 = os.path.join(wd, "d_av.mp4")
    ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=30:d=6", "-f", "lavfi", "-i", "sine=f=440:d=3,volume=5.8dB",
       "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", "-movflags", "+faststart", d8)
    items, _ = qc(d8, cfg={"lufs_tol": 6})
    check("defecto: audio más corto que el video (desfase A/V) detectado", items["duration_av"]["status"] == "fail",
          items["duration_av"]["detail"])

    items, _ = qc(good, cfg={"lufs_tol": 1.5}, srt=bad_srt)
    check("defecto: SRT defectuoso hace fallar el qc del video", items["subtitles"]["status"] == "fail", items["subtitles"]["detail"])
    rc, o, _ = script("qc_video.py", d1, "--json")
    check("qc_video CLI: código 1 y JSON válido ante defectos", rc == 1 and json.loads(o)["ok"] is False)
    rc, o, _ = script("qc_video.py", good, "--lufs-tol", "1.5")
    check("qc_video CLI: código 0 con el video sano", rc == 0, o.strip().splitlines()[-2] if o.strip() else "")
    rc, o, _ = script("qc_video.py", d1, "--lufs-tol", "6", "--warn", "silence")
    check("qc_video --warn baja el silencio de fallo a aviso", rc == 0, "rc=%d" % rc)

    # ---------------------------------------------------------------- edición de material existente
    src = os.path.join(wd, "fuente.mp4")
    make_baseline(src, seconds=6)
    tr = os.path.join(wd, "recorte.mp4")
    ff("-ss", "1", "-t", "3", "-i", src, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", "-movflags", "+faststart", tr)
    check("editar: recortar 3 s desde el segundo 1", abs(dur(tr) - 3.0) < 0.12, "%.3f s" % dur(tr))
    sp = os.path.join(wd, "velocidad.mp4")
    ff("-i", src, "-filter_complex",
       "[0:v]trim=0:2,setpts=PTS-STARTPTS[v1];[0:v]trim=2:4,setpts=2*(PTS-STARTPTS)[v2];[0:v]trim=4:6,setpts=PTS-STARTPTS[v3];"
       "[0:a]atrim=0:2,asetpts=PTS-STARTPTS[a1];[0:a]atrim=2:4,asetpts=PTS-STARTPTS,atempo=0.5[a2];"
       "[0:a]atrim=4:6,asetpts=PTS-STARTPTS[a3];[v1][a1][v2][a2][v3][a3]concat=n=3:v=1:a=1[v][a]",
       "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", sp)
    check("editar: tramo 2-4 s a media velocidad -> 8 s", abs(dur(sp) - 8.0) < 0.2, "%.3f s" % dur(sp))
    cc = os.path.join(wd, "concat.mp4")
    ff("-i", tr, "-i", sp, "-filter_complex",
       "[0:v]scale=320:180,setsar=1,fps=30,format=yuv420p[a];[1:v]scale=320:180,setsar=1,fps=30,format=yuv420p[b];"
       "[0:a]aresample=48000[c];[1:a]aresample=48000[d];[a][c][b][d]concat=n=2:v=1:a=1[v][o]",
       "-map", "[v]", "-map", "[o]", "-c:v", "libx264", "-c:a", "aac", "-ar", "48000", cc)
    check("editar: concatenar = suma de duraciones", abs(dur(cc) - (dur(tr) + dur(sp))) < 0.2, "%.3f s" % dur(cc))
    xf = os.path.join(wd, "xfade.mp4")
    ff("-i", tr, "-i", sp, "-filter_complex",
       "[0:v]scale=320:180,setsar=1,fps=30,format=yuv420p[a];[1:v]scale=320:180,setsar=1,fps=30,format=yuv420p[b];"
       "[a][b]xfade=transition=fade:duration=0.5:offset=2.5[v]", "-map", "[v]", "-c:v", "libx264", "-pix_fmt", "yuv420p", xf)
    check("editar: xfade de 0.5 s acorta la suma en 0.5 s", abs(dur(xf) - (dur(tr) + dur(sp) - 0.5)) < 0.15, "%.3f s" % dur(xf))
    na = os.path.join(wd, "nuevo_audio.mp4")
    ff("-i", src, "-i", P("music.wav"), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-ar", "48000", "-shortest",
       "-movflags", "+faststart", na)
    j = _common.ffprobe_json(na)
    check("editar: sustituir audio sin recodificar video", abs(dur(na) - 6.0) < 0.15 and _common.video_stream(j)["codec_name"] == "h264"
          and _common.audio_stream(j) is not None, "%.3f s" % dur(na))
    for name, vf, w, h in (("vertical", "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1", 1080, 1920),
                           ("cuadrado", "scale=1080:1080:force_original_aspect_ratio=increase,crop=1080:1080,setsar=1", 1080, 1080),
                           ("panoramico", "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1", 1920, 1080)):
        o = os.path.join(wd, name + ".mp4")
        ff("-i", src, "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "copy", o)
        v = _common.video_stream(_common.ffprobe_json(o))
        check("editar: reencuadre %s %dx%d" % (name, w, h), (v["width"], v["height"]) == (w, h), "%sx%s" % (v["width"], v["height"]))

    # ---------------------------------------------------------------- escape de rutas en filtros
    tricky = os.path.join(wd, "carpeta con espacios, [x] y 'comilla'")
    os.makedirs(tricky)
    sub = os.path.join(tricky, "s.srt")
    shutil.copyfile(P("subs.srt"), sub)
    vf = "subtitles=filename=%s" % _common.esc_filter_value(sub)
    r = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", good, "-vf", vf, "-t", "1", os.path.join(wd, "esc.mp4")],
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    check("esc_filter_value: subtitles con ruta con espacios, comas, corchetes y apostrofes",
          r.returncode == 0 and os.path.exists(os.path.join(wd, "esc.mp4")), r.stderr.decode("utf-8", "replace")[-200:])

    # ================================================================ regresiones de la ronda 0.2.0
    try:
        import PIL  # noqa: F401
        have_pil = True
    except ImportError:
        have_pil = False
    mk = lambda name, obj: (json.dump(obj, open(os.path.join(wd, name), "w", encoding="utf-8"), ensure_ascii=False), os.path.join(wd, name))[1]
    base_out = {"width": 640, "height": 360, "fps": 30, "preset": "veryfast"}

    # A1: stdin con 'q' no corta el render (antes truncaba en silencio)
    m1 = mk("a1.json", {"output": dict(base_out, file="a1.mp4"), "scenes": [{"image": "assets/img1.png", "duration": 2.0},
                                                                              {"image": "assets/img2.png", "duration": 2.0, "kenburns": True}]})
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "make_video.py"), m1], input=b"qqqq\n" * 50,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    d1 = dur(os.path.join(wd, "a1.mp4")) if r.returncode == 0 else -1
    check("A1: una 'q' en stdin no trunca el video (duración = 3.50 s +-0.1)", abs(d1 - 3.5) < 0.1, "rc=%d dur=%.3f" % (r.returncode, d1))
    check("A1: with_nostdin añade -nostdin a ffmpeg y no a otros", _common.with_nostdin(["ffmpeg", "-i", "x"])[1] == "-nostdin"
          and "-nostdin" not in _common.with_nostdin(["ffprobe", "x"]))
    check("A18/archivos parciales: no quedan .partial ni .pre tras el render", not [f for f in os.listdir(wd) if ".partial" in f or ".pre." in f])

    # A2: archivo corrupto
    cor = os.path.join(wd, "corrupto.mp4")
    data = bytearray(open(good, "rb").read())
    mid = len(data) // 2
    data[mid:mid + 3000] = os.urandom(3000)
    open(cor, "wb").write(bytes(data))
    rc, o, e = script("qc_video.py", cor, "--lufs-tol", "100", "--max-freeze", "100", "--json")
    items_c = {i["check"]: i["status"] for i in json.loads(o)["checks"]} if o.strip().startswith("{") else {}
    check("A2: qc_video falla un archivo con errores de decodificación", rc == 1 and items_c.get("decode_errors") == "fail", "rc=%d %s" % (rc, items_c.get("decode_errors")))

    # A3: etiquetas BT.709 completas
    items, _ = qc(good, cfg={"lufs_tol": 1.5})
    check("A3: el baseline con setparams trae los tres campos bt709", items["color_tags"]["status"] == "pass", str(items["color_tags"]["value"]))
    if ok:
        check("A3: make_video etiqueta bt709/bt709/bt709", qc(out, cfg={"lufs_tol": 1.5}, srt=P("subs.srt"))[0]["color_tags"]["status"] == "pass")
    old_tag = os.path.join(wd, "etiqueta_vieja.mp4")
    ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=30:d=2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-colorspace", "bt709",
       "-color_primaries", "bt709", "-color_trc", "bt709", old_tag)
    vt = _common.video_stream(_common.ffprobe_json(old_tag))
    if (vt.get("color_primaries"), vt.get("color_transfer")) == ("bt709", "bt709"):
        skip("A3: la receta sin setparams deja etiquetas incompletas", "este FFmpeg ya escribe las tres etiquetas")
    else:
        items, _ = qc(old_tag, cfg={"lufs_tol": 100}, warn_names=())
        check("A3: qc exige los tres campos (receta sin setparams falla)", items["color_tags"]["status"] == "fail", str(items["color_tags"]["value"]))
    hdr = os.path.join(wd, "hdr.mp4")
    ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=30:d=2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-colorspace", "bt2020nc",
       "-color_primaries", "bt2020", "-color_trc", "smpte2084", hdr)
    items, _ = qc(hdr, cfg={"lufs_tol": 100}, warn_names=())
    check("A10: transferencia HDR (PQ) se marca como fallo de color_tags", items["color_tags"]["status"] == "fail", str(items["color_tags"]["value"]))

    # A4: salida dentro de la carpeta, sin sobrescribir sin --overwrite
    sub_dir = os.path.join(wd, "proj")
    os.makedirs(sub_dir, exist_ok=True)
    shutil.copyfile(P("img1.png"), os.path.join(sub_dir, "i.png"))
    esc_m = mk("proj/esc.json", {"output": dict(base_out, file="../ESCAPED.mp4"), "scenes": [{"image": "i.png", "duration": 1.0}]})
    rc, o, e = script("make_video.py", esc_m)
    check("A4: output.file con .. no escapa de la carpeta (código 2, nada creado)", rc == 2 and not os.path.exists(os.path.join(wd, "ESCAPED.mp4")), e.strip()[-100:])
    ok_m = mk("proj/ok.json", {"output": dict(base_out, file="ok.mp4"), "scenes": [{"image": "i.png", "duration": 1.0}]})
    rc, o, e = script("make_video.py", ok_m, "--out", os.path.join(wd, "fuera_out.mp4"))
    check("A4: --out fuera de la carpeta se rechaza sin --allow-outside", rc == 2 and not os.path.exists(os.path.join(wd, "fuera_out.mp4")), e.strip()[-100:])
    rc1, _, _ = script("make_video.py", ok_m)
    t_first = os.path.getmtime(os.path.join(sub_dir, "ok.mp4"))
    rc2, o2, e2 = script("make_video.py", ok_m)
    check("A4: no sobrescribe una salida existente sin --overwrite", rc1 == 0 and rc2 == 2 and "overwrite" in e2 and os.path.getmtime(os.path.join(sub_dir, "ok.mp4")) == t_first, e2.strip()[-100:])
    rc3, _, _ = script("make_video.py", ok_m, "--overwrite")
    check("A4: --overwrite permite reemplazar", rc3 == 0)
    abs_m = mk("proj/abs.json", {"output": dict(base_out, file="abs.mp4"), "scenes": [{"image": os.path.join(wd, "assets", "img1.png"), "duration": 1.0}]})
    rc, o, e = script("make_video.py", abs_m, "--dry-run")
    check("A4: ruta absoluta en el manifiesto exige --allow-outside", rc == 2 and "allow-outside" in e, e.strip()[-100:])
    rc, o, e = script("make_video.py", abs_m, "--dry-run", "--allow-outside")
    check("A4: con --allow-outside la ruta absoluta se acepta", rc == 0)

    # A5: preview no pisa el entregable
    size_before = os.path.getsize(os.path.join(sub_dir, "ok.mp4"))
    rc, o, e = script("make_video.py", ok_m, "--preview")
    check("A5: --preview escribe ok_preview.mp4 y no toca ok.mp4", rc == 0 and os.path.exists(os.path.join(sub_dir, "ok_preview.mp4"))
          and os.path.getsize(os.path.join(sub_dir, "ok.mp4")) == size_before, e.strip()[-100:])

    # A6: locuciones consecutivas no se solapan; defaults.duration se respeta
    m6 = mk("a6.json", {"output": dict(base_out, file="a6.mp4"), "defaults": {"duration": 9.0},
                        "scenes": [{"id": "x", "image": "assets/img1.png", "audio": "assets/voz1.wav"},
                                   {"id": "y", "image": "assets/img2.png", "audio": "assets/voz2.wav"},
                                   {"id": "z", "image": "assets/img1.png"}]})
    rc, o, e = script("make_video.py", m6)
    bj = json.load(open(os.path.join(wd, "a6.mp4.build.json"), encoding="utf-8"))["scenes"]
    check("A6: voz de la escena 2 empieza después de que termina la 1", rc == 0 and bj[1]["audio_start"] >= bj[0]["audio_end"] - 0.01,
          "fin1=%s ini2=%s" % (bj[0]["audio_end"], bj[1]["audio_start"]))
    check("defaults.duration se respeta (escena sin audio dura 9 s; con audio, max(9, audio+pausa))", abs(bj[2]["duration"] - 9.0) < 0.01 and bj[0]["duration"] >= 9.0, str([b["duration"] for b in bj]))
    check("A6: el aviso explícito aparece solo si la duración declarada no alcanza", "se extiende" not in o)

    # A7: versiones de ffmpeg
    check("A7: versiones git 'N-...' se tratan como recientes y las numéricas se leen",
          [_common.ffmpeg_major(v) for v in ("N-117123-g1a2b3c4d5e", "git-2026-12-01-abcdef", "9.1-full_build", "7.1.1", "n6.1.2")] == [999, 999, 9, 7, 6])
    check("A7: fps_mode_args detecta la opción por el propio ffmpeg", _common.fps_mode_args()[0] in ("-fps_mode", "-vsync"))

    # A8, A14, A15: SRT/VTT
    ws = os.path.join(wd, "ws.srt")
    open(ws, "w", encoding="utf-8").write("1\n00:00:00,000 --> 00:00:01,500\nUno\n \n2\n00:00:02,000 --> 00:00:03,500\nDos\n")
    check("A8: separador de solo espacios no fusiona subtítulos", len(srt_tools.parse_cues(srt_tools.read_text(ws))) == 2)
    rc, o, e = script("srt_tools.py", "distribute", P("guion.txt"), "--duration", "2", "--start", "3", "--out", os.path.join(wd, "d.srt"))
    check("A14: distribute con --start >= --duration se rechaza (código 2)", rc == 2)
    vtt = os.path.join(wd, "sh.vtt")
    open(vtt, "w", encoding="utf-8").write("WEBVTT\n\n00:01.000 --> 00:03.000\nHola\n")
    check("A15: VTT sin horas se acepta", abs(srt_tools.parse_cues(srt_tools.read_text(vtt))[0]["start"] - 1.0) < 1e-6)

    # A9: SAR anamórfico
    if have_pil:
        from PIL import Image
        ff("-f", "lavfi", "-i", "smptebars=s=240x180:r=30:d=2", "-vf", "setsar=4/3", "-c:v", "libx264", "-pix_fmt", "yuv420p", os.path.join(asset, "anam.mp4"))
        m9 = mk("a9.json", {"output": dict(base_out, file="a9.mp4"), "scenes": [{"clip": "assets/anam.mp4"}]})
        rc, o, e = script("make_video.py", m9)
        ff("-i", os.path.join(wd, "a9.mp4"), "-ss", "0.5", "-frames:v", "1", os.path.join(wd, "a9.png"))
        px = Image.open(os.path.join(wd, "a9.png")).convert("L").getpixel((10, 180))
        check("A9: clip con SAR 4:3 ocupa todo el ancho 16:9 (no queda pillarbox)", rc == 0 and px > 40, "luma en x=10: %s" % px)
    else:
        skip("A9: SAR anamórfico", "Pillow no instalado")

    # A10: varias pistas de audio y giro
    two = os.path.join(wd, "dos_audios.mp4")
    ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=30:d=3", "-f", "lavfi", "-i", "sine=f=440:d=3,volume=5.8dB", "-f", "lavfi", "-i", "anoisesrc=d=3:a=1.0",
       "-map", "0:v", "-map", "1:a", "-map", "2:a", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", "-movflags", "+faststart", two)
    items, _ = qc(two, cfg={"lufs_tol": 100}, warn_names=())
    check("A10: varias pistas de audio generan aviso audio_tracks", items.get("audio_tracks", {}).get("status") == "warn")
    rot = os.path.join(wd, "girado.mp4")
    r_ = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-display_rotation:v", "90", "-i", good, "-c", "copy", rot],
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)
    if r_.returncode == 0 and (_common.video_stream(_common.ffprobe_json(rot)).get("side_data_list") or [{}])[0].get("rotation"):
        items, _ = qc(rot, cfg={"lufs_tol": 100, "aspect": "9:16"}, warn_names=())
        check("A10: la rotación se aplica al comprobar el aspecto 9:16", items["aspect"]["status"] == "pass", str(items["aspect"]["value"]))
    else:
        skip("A10: giro", "este FFmpeg no pudo etiquetar rotación")

    # A11: normalize_lufs sin audio
    m11 = mk("a11.json", {"output": dict(base_out, file="a11.mp4"), "scenes": [{"image": "assets/img1.png", "duration": 1.0}],
                          "audio": {"normalize_lufs": -16}})
    rc, o, e = script("make_video.py", m11)
    check("A11: normalize_lufs sin audio real -> código 2 y sin .pre huérfano", rc == 2 and not [f for f in os.listdir(wd) if f.startswith("a11") and f != "a11.json"], e.strip()[-100:])

    # A12: entradas mal formadas -> código 2
    bads = {"json_roto": "{ no es json", "raiz_lista": "[1,2]", "output_texto": '{"output":"x.mp4","scenes":[{"image":"assets/img1.png"}]}',
            "subs_sin_srt": '{"scenes":[{"image":"assets/img1.png"}],"subtitles":{"burn":true}}'}
    codes = {}
    for k, txt in bads.items():
        pth = os.path.join(wd, "mal_%s.json" % k)
        open(pth, "w", encoding="utf-8").write(txt)
        codes[k] = script("make_video.py", pth, "--dry-run")[0]
    check("A12: manifiestos mal formados terminan en 2, no con traceback", set(codes.values()) == {2}, str(codes))
    cfgbad = os.path.join(wd, "cfg_roto.json")
    open(cfgbad, "w").write("{")
    c1 = script("qc_video.py", good, "--config", cfgbad)[0]
    c2 = script("qc_video.py", good, "--aspect", "abc", "--lufs-tol", "100")[0]
    c3 = script("frames.py", good, "--outdir", os.path.join(wd, "frx"), "--times", "abc")[0]
    check("A12: --config roto, --aspect abc y --times abc terminan en 2", (c1, c2, c3) == (2, 2, 2), str((c1, c2, c3)))

    # A13: dry-run sin output.file
    m13 = mk("a13.json", {"scenes": [{"image": "assets/img1.png", "duration": 1.0}]})
    check("A13: --dry-run funciona sin output.file", script("make_video.py", m13, "--dry-run")[0] == 0)

    # A16: clip muy corto
    short = os.path.join(wd, "corto.mp4")
    make_baseline(short, seconds=1)
    ff("-i", short, "-t", "0.3", "-c", "copy", os.path.join(wd, "c03.mp4"))
    items, _ = qc(os.path.join(wd, "c03.mp4"), cfg={"lufs_tol": 1.5}, warn_names=())
    check("A16: clip de 0,3 s no falla por sonoridad (aviso)", items["loudness"]["status"] == "warn", items["loudness"]["status"])

    # A17: fps variable sutil
    vfr = os.path.join(wd, "vfr_sutil.mp4")
    ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=30:d=12", "-f", "lavfi", "-i", "sine=f=440:d=12,volume=5.8dB", "-vf", "select='mod(n,250)',setparams=colorspace=bt709",
       "-fps_mode", "passthrough", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", vfr)
    items, _ = qc(vfr, cfg={"lufs_tol": 100}, warn_names=())
    check("A17: un fotograma perdido cada 250 se detecta como fps no constante", items["fps_constant"]["status"] == "fail", items["fps_constant"]["detail"])

    # timeouts configurables
    rc, o, e = script("qc_video.py", good, "--timeout", "0.001")
    check("timeout configurable: qc_video --timeout 0.001 termina con error claro", rc != 0 and "timeout" in (o + e).lower(), "rc=%d" % rc)

    # A18: check_repo falla ante pyc y rutas privadas
    repo_root = os.path.dirname(os.path.dirname(HERE))
    rc, o, e = _common.run([sys.executable, "-B", os.path.join(HERE, "check_repo.py"), "--root", repo_root])
    check("check_repo aprueba el repositorio real", rc == 0, o.strip().splitlines()[-1] if o.strip() else e[-100:])
    fake = os.path.join(wd, "fake_repo")
    shutil.copytree(repo_root, fake, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".git"))
    pyc_dir = os.path.join(fake, "video", "scripts", "__pycache__")
    os.makedirs(pyc_dir)
    open(os.path.join(pyc_dir, "x.cpython-314.pyc"), "wb").write(b"\0")
    rc, o, e = _common.run([sys.executable, "-B", os.path.join(HERE, "check_repo.py"), "--root", fake])
    check("A18: check_repo FALLA ante un .pyc", rc == 1 and "bytecode" in o, o.strip().splitlines()[-1])
    shutil.rmtree(pyc_dir)
    priv = "C:" + chr(92) + "Users" + chr(92) + "persona" + chr(92) + "carpeta"
    with open(os.path.join(fake, "video", "references", "lecciones.md"), "a", encoding="utf-8") as fh:
        fh.write("\nruta " + priv + "\n")
    rc, o, e = _common.run([sys.executable, "-B", os.path.join(HERE, "check_repo.py"), "--root", fake])
    check("A18: check_repo FALLA ante una ruta privada de usuario", rc == 1 and "ruta de usuario" in o, o.strip().splitlines()[-1])
    with open(os.path.join(fake, "video", "references", "lecciones.md"), "a", encoding="utf-8") as fh:
        fh.write("\nuna raya " + chr(0x2014) + " larga\n")
    rc, o, e = _common.run([sys.executable, "-B", os.path.join(HERE, "check_repo.py"), "--root", fake])
    check("check_repo FALLA ante un guion largo", rc == 1 and "guiones largos" in o)

    # ================================================================ funciones nuevas
    # srt_tools from-manifest
    mc = mk("cap.json", {"output": dict(base_out, file="cap.mp4"),
                         "scenes": [{"id": "a", "image": "assets/img1.png", "audio": "assets/voz1.wav", "caption": ["Primera frase corta.", "Segunda frase de la misma escena."],
                                     "narration": "Esta es una prueba sintetica del montaje."},
                                    {"id": "b", "image": "assets/img2.png", "audio": "assets/voz2.wav", "caption": "Segunda escena.", "transition": "wipeleft",
                                     "narration": "Segunda escena de la prueba."}]})
    rc, o, e = script("srt_tools.py", "from-manifest", mc, "--out", os.path.join(wd, "cap.srt"))
    cues = srt_tools.parse_cues(srt_tools.read_text(os.path.join(wd, "cap.srt"))) if rc == 0 else []
    rc2, _, e2 = script("make_video.py", mc)
    sc_ = json.load(open(os.path.join(wd, "cap.mp4.build.json"), encoding="utf-8"))["scenes"]
    within = len(cues) == 3 and sc_[0]["audio_start"] - 0.01 <= cues[0]["start"] and cues[1]["end"] <= sc_[0]["audio_end"] + 0.01 \
        and sc_[1]["audio_start"] - 0.01 <= cues[2]["start"] and cues[2]["end"] <= sc_[1]["audio_end"] + 0.01
    check("from-manifest: subtítulos dentro de la ventana de la voz de cada escena (con transición)", rc == 0 and rc2 == 0 and within,
          "%s | %s" % ([(round(c["start"], 2), round(c["end"], 2)) for c in cues], [(s["audio_start"], s["audio_end"]) for s in sc_]))
    # to-ass escalado a 9:16
    rc, o, e = script("srt_tools.py", "to-ass", os.path.join(wd, "cap.srt"), os.path.join(wd, "v.ass"), "--width", "1080", "--height", "1920")
    ass = open(os.path.join(wd, "v.ass"), encoding="utf-8").read()
    rc_h, _, _ = script("srt_tools.py", "to-ass", os.path.join(wd, "cap.srt"), os.path.join(wd, "h.ass"), "--width", "1920", "--height", "1080")
    ass_h = open(os.path.join(wd, "h.ass"), encoding="utf-8").read()
    check("to-ass 9:16: PlayRes 1080x1920, letra 38 px y margen inferior 269 px", "PlayResY: 1920" in ass and ",38," in ass and ",269," in ass)
    check("to-ass 16:9: letra 38 px y margen inferior 54 px", "PlayResY: 1080" in ass_h and ",38," in ass_h and ",54," in ass_h)
    vm = mk("vert.json", {"output": {"file": "vert.mp4", "width": 360, "height": 640, "fps": 30, "preset": "veryfast"},
                          "scenes": [{"image": "assets/img1.png", "audio": "assets/voz1.wav", "caption": "Texto vertical de prueba para la escena."}],
                          "audio": {"normalize_lufs": -16}, "subtitles": {"srt": "vert.srt", "burn": True}})
    script("srt_tools.py", "from-manifest", vm, "--out", os.path.join(wd, "vert.srt"))
    rc, o, e = script("make_video.py", vm)
    items, _ = qc(os.path.join(wd, "vert.mp4"), cfg={"aspect": "9:16", "lufs_tol": 1.5}, srt=os.path.join(wd, "vert.srt"), warn_names=("subtitles",)) if rc == 0 else ({}, None)
    check("subtítulos quemados en vertical 9:16: video creado y aspecto 9:16", rc == 0 and items.get("aspect", {}).get("status") == "pass", (e or o).strip()[-100:])

    # edit_video: velocidad de un tramo con audio y remapeo de subtítulos
    sp1 = os.path.join(wd, "sp125.mp4")
    srt_in = os.path.join(wd, "orig.srt")
    open(srt_in, "w", encoding="utf-8").write("1\n00:00:00,500 --> 00:00:01,500\nAntes\n\n2\n00:00:02,500 --> 00:00:03,500\nEn el tramo\n\n3\n00:00:05,000 --> 00:00:05,900\nDespués\n")
    rc, o, e = script("edit_video.py", "speed", src, sp1, "--from", "2", "--to", "4", "--factor", "1.25", "--srt-in", srt_in, "--srt-out", os.path.join(wd, "sp.srt"))
    mj = _common.ffprobe_json(sp1) if rc == 0 else {"streams": []}
    mapped = srt_tools.parse_cues(srt_tools.read_text(os.path.join(wd, "sp.srt"))) if rc == 0 else []
    check("edit_video speed 1.25x en 2-4 s CON audio: duración 5.600 s verificada y audio presente", rc == 0 and abs(dur(sp1) - 5.6) < 0.15 and _common.audio_stream(mj) is not None, o.strip()[-120:])
    check("edit_video: subtítulos remapeados (5.0 s pasa a 4.6 s)", len(mapped) == 3 and abs(mapped[2]["start"] - 4.6) < 0.01, str([round(c["start"], 2) for c in mapped]))
    sp3 = os.path.join(wd, "sp3.mp4")
    rc, o, e = script("edit_video.py", "speed", src, sp3, "--from", "1", "--to", "5", "--factor", "3")
    check("edit_video speed 3x (atempo encadenado 2.0 y 1.5): 6-4+4/3 = 3.333 s", rc == 0 and abs(dur(sp3) - 3.333) < 0.15, o.strip()[-100:])
    sp04 = os.path.join(wd, "sp04.mp4")
    rc, o, e = script("edit_video.py", "speed", src, sp04, "--from", "0", "--to", "2", "--factor", "0.4")
    check("edit_video speed 0.4x (atempo encadenado) : 6-2+5 = 9 s", rc == 0 and abs(dur(sp04) - 9.0) < 0.2, o.strip()[-100:])
    rc, o, e = script("edit_video.py", "speed", src, sp04, "--from", "0", "--to", "2", "--factor", "0.4")
    check("edit_video no sobrescribe sin --overwrite (código 2)", rc == 2)
    tr2 = os.path.join(wd, "trim2.mp4")
    rc, o, e = script("edit_video.py", "trim", src, tr2, "--start", "1.5", "--end", "4.5", "--srt-in", srt_in, "--srt-out", os.path.join(wd, "trim.srt"))
    tc = srt_tools.parse_cues(srt_tools.read_text(os.path.join(wd, "trim.srt"))) if rc == 0 else []
    check("edit_video trim 1.5-4.5: 3.000 s; subtítulos fuera del tramo se descartan y el de 2.5 s pasa a 1.0 s", rc == 0 and abs(dur(tr2) - 3.0) < 0.12 and len(tc) == 1 and abs(tc[0]["start"] - 1.0) < 0.01, o.strip()[-100:])

    # tts_local
    if sys.platform == "win32" and shutil.which("powershell"):
        with open(os.path.join(wd, "guion_tts.txt"), "w", encoding="utf-8") as fh:
            fh.write("Primera locución con tilde y ñ.\n\nSegunda locución.\n")
        rc, o, e = script("tts_local.py", os.path.join(wd, "guion_tts.txt"), "--outdir", os.path.join(wd, "tts"))
        okt = rc == 0 and all(os.path.exists(os.path.join(wd, "tts", "voz%02d.wav" % i)) for i in (1, 2))
        srt_ = _common.audio_stream(_common.ffprobe_json(os.path.join(wd, "tts", "voz01.wav"))) if okt else {}
        check("tts_local (SAPI): 2 locuciones, WAV a 48 kHz y duración > 0.5 s", okt and srt_.get("sample_rate") == "48000" and dur(os.path.join(wd, "tts", "voz01.wav")) > 0.5, o.strip()[-100:])
        rc, o, e = script("tts_local.py", "--list-voices")
        check("tts_local --list-voices lista voces con su cultura", rc == 0 and "|" in o, o.strip()[:80])
    else:
        skip("tts_local", "solo se probó SAPI en Windows; macOS (`say`) está implementado y NO se ejecutó")

    # check_compliance
    rc, o, e = script("check_compliance.py", mc, os.path.join(wd, "cap.mp4"))
    check("check_compliance sin transcripción: duración y voz OK y declara NO VERIFICADO el texto", rc == 0 and "NO VERIFICADO" in o, o.strip()[-160:])
    tr_ok = os.path.join(wd, "trans_ok.srt")
    open(tr_ok, "w", encoding="utf-8").write("1\n00:00:00,000 --> 00:00:03,000\nEsta es una prueba sintética del montaje.\n\n2\n00:00:03,500 --> 00:00:06,500\nSegunda escena de la prueba.\n")
    pl_c = make_video.load_manifest(mc)
    # reubicar la transcripción en las ventanas reales de la voz
    t0a, t0b = pl_c["scenes"][0]["audio_start"], pl_c["scenes"][1]["audio_start"]
    open(tr_ok, "w", encoding="utf-8").write("1\n%s --> %s\nEsta es una prueba sintética del montaje.\n\n2\n%s --> %s\nSegunda escena de la prueba.\n" % (
        srt_tools.fmt_srt(t0a), srt_tools.fmt_srt(t0a + 2.0), srt_tools.fmt_srt(t0b), srt_tools.fmt_srt(t0b + 2.0)))
    rc, o, e = script("check_compliance.py", mc, os.path.join(wd, "cap.mp4"), "--transcript", tr_ok)
    check("check_compliance con transcripción fiel: sin diferencias", rc == 0, o.strip()[-160:])
    tr_bad = os.path.join(wd, "trans_mala.srt")
    open(tr_bad, "w", encoding="utf-8").write(open(tr_ok, encoding="utf-8").read().replace("Segunda escena de la prueba.", "Un texto totalmente distinto que nadie escribio."))
    rc, o, e = script("check_compliance.py", mc, os.path.join(wd, "cap.mp4"), "--transcript", tr_bad)
    check("check_compliance marca la escena cuyo texto dicho difiere del guion", rc == 1 and "texto distinto" in o, o.strip()[-160:])
    rc, o, e = script("check_compliance.py", mc, os.path.join(wd, "c03.mp4"))
    check("check_compliance marca un video más corto que el manifiesto", rc == 1 and "duracion_total" in o, o.strip()[:120])

    # cuts_check
    cut = os.path.join(wd, "corte_brusco.mp4")
    ff("-f", "lavfi", "-i", "smptebars=s=320x180:r=30:d=3", "-f", "lavfi", "-i", "color=c=0x101010:s=320x180:r=30:d=3", "-f", "lavfi", "-i", "sine=f=440:d=3,volume=-25dB",
       "-f", "lavfi", "-i", "sine=f=440:d=3,volume=0dB", "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0,format=yuv420p[v];[2:a][3:a]concat=n=2:v=0:a=1[a]",
       "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-c:a", "aac", cut)
    rc, o, e = script("cuts_check.py", cut, "--json")
    cj = json.loads(o) if o.strip().startswith("{") else {"cuts": []}
    check("cuts_check: detecta el corte brusco a 3.0 s con salto de luminancia y de audio", rc == 1 and len(cj["cuts"]) == 1 and abs(cj["cuts"][0]["time"] - 3.0) < 0.1
          and len(cj["cuts"][0]["reasons"]) == 2, str(cj["cuts"]))
    rc, o, e = script("cuts_check.py", good)
    check("cuts_check: un video sin cortes devuelve 0", rc == 0 and "ningún corte" in o, o.strip()[:100])


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        try:
            _s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    sys.exit(main())
