#!/usr/bin/env python3
"""Ensambla un video desde un manifiesto JSON de escenas (imágenes o clips + audio).

Cada escena es una imagen o un clip, con audio de narración opcional, texto en
pantalla opcional, duración y transición de entrada. El script calcula la línea de
tiempo, construye el filtergraph (que va por archivo, no por línea de comandos),
mezcla narración y música (con ducking opcional), quema o incrusta subtítulos,
codifica H.264 yuv420p BT.709 con faststart y escribe <salida>.build.json con la
versión de FFmpeg, los hashes de las entradas y el manifiesto usado.

Es determinista: mismo manifiesto + mismas entradas + misma versión de FFmpeg =
mismo resultado. Todo texto del manifiesto se pasa a FFmpeg por archivo (nunca
interpolado en el filtergraph). Seguridad: las rutas del manifiesto (recursos y
salida) deben ser relativas, sin '..' y quedar dentro de su carpeta salvo
--allow-outside; no se sobrescribe una salida existente sin --overwrite; --preview
escribe <nombre>_preview.mp4; el archivo se escribe como .partial y se renombra al
terminar (un archivo final existente siempre está completo). stdin de ffmpeg está
aislado (-nostdin). El avance se imprime por stderr y --timeout limita el render.

Esquema (campos opcionales entre []):
{
  "output": {"file": "salida.mp4", ["width": 1920, "height": 1080, "fps": 30,
             "crf": 20, "preset": "medium", "audio_bitrate": "192k"]},
  "defaults": {["duration": 3.0, "transition": "fade", "transition_duration": 0.5,
               "fit": "pad"|"crop", "background": "black", "audio_pad": 0.4,
               "on_audio_overrun": "extend"|"error", "font": "ruta.ttf", "text_position": "bottom"]},
  "scenes": [
    {["id": "s1",] "image": "a.png"  |  "clip": "b.mp4",
     ["duration": 4.0,]            # declarada o defaults.duration
     ["audio": "voz1.wav",]        # narración
     ["audio_offset": 0.0,]
     ["caption": "texto" | ["línea 1", "línea 2"],]  # para srt_tools from-manifest
     ["text": "Titulo", "text_position": "bottom|center|top",]
     ["transition": "fade|cut|wipeleft|slideleft|...", "transition_duration": 0.5,]  # de ENTRADA
     ["kenburns": true, "zoom_max": 1.12,]            # solo imagen: zoom lento
     ["trim": [inicio, fin], "speed": 1.0, "fit_speed": false]   # solo clip
    }
  ],
  ["audio": {"music": "m.wav", "music_volume": 0.15, "ducking": true,
             "silent_track": false, "normalize_lufs": -16}],
  ["subtitles": {"srt": "subs.srt", "burn": true, "language": "spa",
                 "font": "Arial", "size_pct": 3.5, "margin_pct": 5}],
  ["meta": {...}]    # libre: modelo, versión, seed, prompt (se copia al .build.json)
}
Duración de una escena con audio = max(duración declarada, transición + audio_offset +
audio + audio_pad). Si lo declarado es menor se extiende y se avisa (o falla con
on_audio_overrun=error). La locución empieza al terminar la transición de entrada, así
que dos locuciones consecutivas no se solapan. Subtítulos: el ASS se genera a la
resolución de salida (letra 3,5 % del lado menor; margen 5 % horizontal y 14 % vertical).
Límites: el audio de los clips de entrada se descarta (se avisa); un clip HDR se
convierte sin mapeo de tonos (se avisa); la transición de entrada de la primera
escena se ignora.

Códigos de salida: 0 = video creado; 1 = FFmpeg falló; 2 = manifiesto o uso inválido.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import textwrap

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import (ToolError, check_path, find_bin, run_progress, ffmpeg_version, fps_mode_args,  # noqa: E402
                     ffmpeg_filter_has_option, ffprobe_json, video_stream, audio_stream,
                     media_duration, run_filter_script, replace_file, main_guard)
import srt_tools  # noqa: E402
import normalize_audio  # noqa: E402

TRANSITIONS = {"fade", "fadeblack", "fadewhite", "dissolve", "wipeleft", "wiperight", "wipeup", "wipedown",
               "slideleft", "slideright", "slideup", "slidedown", "circleopen", "circleclose", "pixelize",
               "radial", "smoothleft", "smoothright", "smoothup", "smoothdown"}
FONT_CANDIDATES = [
    "C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/segoeui.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf"]
COLOR_RE = re.compile(r"^(#|0x)?[A-Za-z0-9]{3,12}$")


def _num(v, name, lo, hi):
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ToolError("%s debe ser numerico" % name)
    if not (lo <= f <= hi):
        raise ToolError("%s fuera de rango (%s a %s)" % (name, lo, hi))
    return f


def resolve_path(base, p, allow_outside, label):
    """Ruta de un recurso del manifiesto. Sin --allow-outside se rechazan rutas absolutas y con '..'."""
    if not isinstance(p, str):
        raise ToolError("%s: ruta inválida" % label)
    parts = re.split(r"[\\/]+", p)
    if not allow_outside and (os.path.isabs(p) or re.match(r"^[A-Za-z]:", p) or ".." in parts):
        raise ToolError("%s: las rutas absolutas o con '..' requieren --allow-outside: %s" % (label, p))
    full = check_path(p if os.path.isabs(p) else os.path.join(base, p), must_exist=True, label=label)
    if not allow_outside and not inside(base, full):
        raise ToolError("%s apunta fuera de la carpeta del manifiesto (use --allow-outside): %s" % (label, p))
    return full


def inside(base, full):
    rb, rf = os.path.realpath(base), os.path.realpath(full)
    try:
        return os.path.commonpath([rb, rf]) == rb
    except ValueError:
        return False


def find_font(cfgfont, base, allow_outside):
    if cfgfont:
        return resolve_path(base, cfgfont, allow_outside, "font")
    for c in FONT_CANDIDATES:
        if os.path.exists(c):
            return c
    return None


def stream_info(path):
    j = ffprobe_json(path)
    return video_stream(j), audio_stream(j)


def load_manifest(path, allow_outside=False, need_srt=True):
    mpath = check_path(path, must_exist=True, label="manifiesto")
    base = os.path.dirname(mpath)
    with open(mpath, "r", encoding="utf-8-sig") as f:
        man = json.load(f)
    if not isinstance(man, dict) or not isinstance(man.get("scenes"), list) or not man["scenes"]:
        raise ToolError("el manifiesto necesita un objeto con 'scenes' (lista con al menos una escena)")
    for k in ("output", "defaults", "audio"):
        if k in man and not isinstance(man[k], dict):
            raise ToolError("'%s' debe ser un objeto" % k)
    if "subtitles" in man and not isinstance(man["subtitles"], dict):
        raise ToolError("'subtitles' debe ser un objeto")
    out = man.get("output", {})
    d = man.get("defaults", {})
    warnings = []
    W, H = int(_num(out.get("width", 1280), "width", 64, 7680)), int(_num(out.get("height", 720), "height", 64, 4320))
    if W % 2 or H % 2:
        raise ToolError("width y height deben ser pares (yuv420p)")
    cfg = {"W": W, "H": H, "fps": _num(out.get("fps", 30), "fps", 1, 120), "crf": int(_num(out.get("crf", 20), "crf", 0, 51)),
           "preset": out.get("preset", "medium"), "abr": out.get("audio_bitrate", "192k")}
    if cfg["preset"] not in {"ultrafast", "superfast", "veryfast", "faster", "fast", "medium", "slow", "slower", "veryslow"}:
        raise ToolError("preset invalido")
    if not re.fullmatch(r"\d{2,3}k", str(cfg["abr"])):
        raise ToolError("audio_bitrate invalido (ej. 192k)")
    bg = str(d.get("background", "black"))
    if not COLOR_RE.match(bg):
        raise ToolError("background invalido")
    cfg["bg"] = bg
    cfg["fit"] = d.get("fit", "pad")
    if cfg["fit"] not in ("pad", "crop"):
        raise ToolError("fit debe ser pad o crop")
    overrun = d.get("on_audio_overrun", "extend")
    if overrun not in ("extend", "error"):
        raise ToolError("defaults.on_audio_overrun debe ser extend o error")
    pad = _num(d.get("audio_pad", 0.4), "audio_pad", 0, 10)
    declared_default = _num(d["duration"], "defaults.duration", 0.2, 3600) if "duration" in d else None
    scenes, start_next, prev_d = [], 0.0, None
    for i, s in enumerate(man["scenes"]):
        lab = "escena %d" % (i + 1)
        if not isinstance(s, dict):
            raise ToolError("%s: debe ser un objeto" % lab)
        if ("image" in s) == ("clip" in s):
            raise ToolError("%s: indique exactamente uno de 'image' o 'clip'" % lab)
        sc = {"id": str(s.get("id", "s%d" % (i + 1))), "kind": "image" if "image" in s else "clip"}
        sc["path"] = resolve_path(base, s.get("image") or s.get("clip"), allow_outside, lab)
        sc["audio"] = resolve_path(base, s["audio"], allow_outside, lab + " audio") if s.get("audio") else None
        adur = media_duration(sc["audio"]) if sc["audio"] else None
        sc["speed"] = _num(s.get("speed", 1.0), "speed", 0.1, 8)
        sc["trim"] = None
        sc["fit_speed"] = bool(s.get("fit_speed", False))
        natural = None
        if sc["kind"] == "clip":
            cdur = media_duration(sc["path"])
            t0, t1 = 0.0, cdur
            if s.get("trim"):
                if not (isinstance(s["trim"], list) and len(s["trim"]) == 2):
                    raise ToolError("%s: trim debe ser [inicio, fin]" % lab)
                t0, t1 = _num(s["trim"][0], "trim inicio", 0, cdur), _num(s["trim"][1], "trim fin", 0, cdur + 0.01)
                if t1 <= t0:
                    raise ToolError("%s: trim fin <= inicio" % lab)
            sc["trim"] = (t0, t1)
            natural = (t1 - t0) / sc["speed"]
            cv, ca = stream_info(sc["path"])
            if ca is not None and not sc["audio"]:
                warnings.append("%s: el clip trae audio propio y se descarta (use 'audio' por escena)" % lab)
            if cv and cv.get("color_transfer") in ("smpte2084", "arib-std-b67"):
                warnings.append("%s: el clip es HDR (%s); se convierte a BT.709 sin mapeo de tonos y puede verse desvaído" % (lab, cv["color_transfer"]))
        tr = s.get("transition", d.get("transition", "fade"))
        td_req = _num(s.get("transition_duration", d.get("transition_duration", 0.5)), "transition_duration", 0, 10)
        if i == 0 or tr in ("cut", "none") or td_req == 0:
            tr, td_req = "cut", 0.0
        elif tr not in TRANSITIONS:
            raise ToolError("%s: transicion desconocida '%s' (use: cut, %s)" % (lab, tr, ", ".join(sorted(TRANSITIONS))))
        sc["audio_offset"] = _num(s.get("audio_offset", 0.0), "audio_offset", 0, 60)
        declared = _num(s["duration"], "duration", 0.2, 3600) if "duration" in s else declared_default
        if adur is not None:
            need = td_req + sc["audio_offset"] + adur + pad
            base_d = declared if declared is not None else (natural if natural is not None else need)
            dur = max(base_d, need)
            if declared is not None and need > declared + 0.01:
                msg = ("%s: duración declarada %.2f s menor que audio + pausa (%.2f s); %s"
                       % (lab, declared, need, "se extiende" if overrun == "extend" else "error por on_audio_overrun=error"))
                if overrun == "error":
                    raise ToolError(msg)
                warnings.append(msg)
        elif declared is not None:
            dur = declared
        elif natural is not None:
            dur = natural
        else:
            dur = 3.0
        if sc["kind"] == "clip" and sc["fit_speed"]:
            ratio = (sc["trim"][1] - sc["trim"][0]) / dur
            lo, hi = 1 - 0.18, 1 + 0.18
            sc["speed"] = min(max(ratio, lo), hi)
            if sc["speed"] != ratio:
                sc["fit_note"] = "velocidad limitada a %.2fx (pedía %.2fx); se completa con último cuadro o recorte" % (sc["speed"], ratio)
        sc["d"] = dur
        td = 0.0
        if td_req:
            td = min(td_req, prev_d / 2.0 - 0.02, dur / 2.0 - 0.02)
            if td <= 0.05:
                tr, td = "cut", 0.0
        sc["tr"], sc["td"] = tr, td
        sc["start"] = 0.0 if i == 0 else start_next - td
        start_next = sc["start"] + dur
        sc["end"] = start_next
        sc["adur"] = adur
        sc["audio_start"] = sc["start"] + td + sc["audio_offset"]
        sc["text"] = str(s["text"]) if s.get("text") else None
        sc["text_pos"] = s.get("text_position", d.get("text_position", "bottom"))
        if sc["text_pos"] not in ("bottom", "center", "top"):
            raise ToolError("%s: text_position invalido" % lab)
        sc["kenburns"] = bool(s.get("kenburns", False)) and sc["kind"] == "image"
        sc["zoom_max"] = _num(s.get("zoom_max", 1.12), "zoom_max", 1.01, 2.0)
        scenes.append(sc)
        prev_d = dur
    for i, sc in enumerate(scenes):
        sc["td_next"] = scenes[i + 1]["td"] if i + 1 < len(scenes) else 0.0
    prev_end = None
    for sc in scenes:
        if sc["audio"]:
            if prev_end is not None and sc["audio_start"] < prev_end - 0.01:
                warnings.append("%s: la locución empieza %.2f s antes de que termine la anterior" % (sc["id"], prev_end - sc["audio_start"]))
            prev_end = sc["audio_start"] + sc["adur"]
    total = scenes[-1]["end"]
    aud = man.get("audio", {})
    a = {"music": resolve_path(base, aud["music"], allow_outside, "music") if aud.get("music") else None,
         "mv": _num(aud.get("music_volume", 0.15), "music_volume", 0, 4), "duck": bool(aud.get("ducking", True)),
         "silent": bool(aud.get("silent_track", False)),
         "lufs": _num(aud["normalize_lufs"], "normalize_lufs", -40, -5) if aud.get("normalize_lufs") is not None else None}
    if a["lufs"] is not None and not (a["music"] or any(sc["audio"] for sc in scenes)):
        raise ToolError("normalize_lufs requiere audio real (locuciones o música); con silent_track o sin audio no hay nada que normalizar")
    sub = man.get("subtitles")
    if sub:
        if "srt" not in sub:
            raise ToolError("subtitles necesita la clave 'srt'")
        sub = {"srt": (resolve_path(base, sub["srt"], allow_outside, "srt") if need_srt else str(sub["srt"])), "burn": bool(sub.get("burn", True)),
               "lang": str(sub.get("language", "spa")), "font": str(sub.get("font", "Arial")),
               "size_pct": sub.get("size_pct"), "margin_pct": sub.get("margin_pct")}
        if not re.fullmatch(r"[a-z]{3}", sub["lang"]):
            raise ToolError("subtitles.language debe ser codigo de 3 letras")
        if not re.fullmatch(r"[A-Za-z0-9 _-]{1,40}", sub["font"]):
            raise ToolError("subtitles.font no permitido")
        for k in ("size_pct", "margin_pct"):
            if sub[k] is not None:
                sub[k] = _num(sub[k], "subtitles." + k, 0.5, 40)
    cfg["font"] = d.get("font")
    return {"base": base, "manifest": mpath, "cfg": cfg, "scenes": scenes, "total": total, "audio": a,
            "subs": sub, "out_file": out.get("file"), "meta": man.get("meta"), "raw": man, "warnings": warnings}


def scene_windows(manifest_path, allow_outside=True):
    """(inicio, duracion) de cada escena en la linea de tiempo final."""
    pl = load_manifest(manifest_path, allow_outside)
    return [(s["start"], s["d"]) for s in pl["scenes"]]


def vfmt(cfg):
    return "scale=out_color_matrix=bt709:out_range=tv:flags=lanczos,format=yuv420p"


SARFIX = "scale=trunc(iw*sar/2)*2:ih:flags=lanczos,setsar=1"


def img_path(path, workdir, i):
    """El demuxer de imágenes interpreta % y comodines en el nombre: se copia a un nombre seguro."""
    if re.search(r"[%*?\[\]]", os.path.basename(path)):
        dst = os.path.join(workdir, "img_%d%s" % (i, os.path.splitext(path)[1].lower()))
        shutil.copyfile(path, dst)
        return dst
    return path


def build_graph(pl, workdir, font_name):
    cfg, sc, W, H, F = pl["cfg"], pl["scenes"], pl["cfg"]["W"], pl["cfg"]["H"], pl["cfg"]["fps"]
    inputs, g = [], []
    for i, s in enumerate(sc):
        if s["kind"] == "image":
            if s["kenburns"]:
                inputs += ["-i", img_path(s["path"], workdir, i)]
            else:
                inputs += ["-loop", "1", "-framerate", "%g" % F, "-t", "%.3f" % s["d"], "-i", img_path(s["path"], workdir, i)]
        else:
            inputs += ["-i", s["path"]]
    n_in = len(sc)
    for i, s in enumerate(sc):
        if cfg["fit"] == "crop":
            fit = "scale=%d:%d:force_original_aspect_ratio=increase:flags=lanczos,crop=%d:%d" % (W, H, W, H)
        else:
            fit = ("scale=%d:%d:force_original_aspect_ratio=decrease:flags=lanczos,"
                   "pad=%d:%d:(ow-iw)/2:(oh-ih)/2:color=%s" % (W, H, W, H, cfg["bg"]))
        if s["kind"] == "image" and s["kenburns"]:
            nfr = max(2, int(round(s["d"] * F)))
            inc = (s["zoom_max"] - 1.0) / nfr
            chain = ("scale=%d:%d:force_original_aspect_ratio=increase:flags=lanczos,crop=%d:%d,"
                     "zoompan=z='min(zoom+%.6f,%.3f)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=%d:s=%dx%d:fps=%g,"
                     "setsar=1,%s,setpts=PTS-STARTPTS" % (2 * W, 2 * H, 2 * W, 2 * H, inc, s["zoom_max"], nfr, W, H, F, vfmt(cfg)))
        elif s["kind"] == "image":
            chain = "%s,%s,setsar=1,fps=%g,%s,setpts=PTS-STARTPTS" % (SARFIX, fit, F, vfmt(cfg))
        else:
            t0, t1 = s["trim"]
            chain = ("trim=start=%.3f:end=%.3f,setpts=(PTS-STARTPTS)/%.5f,%s,%s,setsar=1,fps=%g,%s,"
                     "tpad=stop_mode=clone:stop_duration=%.3f,trim=duration=%.3f,setpts=PTS-STARTPTS"
                     % (t0, t1, s["speed"], SARFIX, fit, F, vfmt(cfg), s["d"], s["d"]))
        g.append("[%d:v]%s[v%d]" % (i, chain, i))
    acc = "v0"
    for i in range(1, len(sc)):
        s = sc[i]
        if s["tr"] == "cut":
            g.append("[%s][v%d]concat=n=2:v=1:a=0[x%d]" % (acc, i, i))
        else:
            g.append("[%s][v%d]xfade=transition=%s:duration=%.3f:offset=%.3f[x%d]" % (acc, i, s["tr"], s["td"], s["start"], i))
        acc = "x%d" % i
    # texto en pantalla (siempre desde archivo)
    fsize = max(14, int(round(H * 0.045)))
    cpl = max(12, int(W / (fsize * 0.55) * 0.85))
    texts = []
    for i, s in enumerate(sc):
        if not s["text"]:
            continue
        tf = "txt_%d.txt" % i
        with open(os.path.join(workdir, tf), "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(textwrap.fill(p, cpl) for p in s["text"].split("\n")))
        nxt = sc[i + 1]["td"] if i + 1 < len(sc) else 0.0
        a0, a1 = s["start"] + s["td"], s["end"] - nxt
        y = {"bottom": "h-text_h-h*0.10", "center": "(h-text_h)/2", "top": "h*0.08"}[s["text_pos"]]
        texts.append("drawtext=textfile=%s:fontfile=%s:fontsize=%d:fontcolor=white:box=1:boxcolor=black@0.55:"
                     "boxborderw=14:x=(w-text_w)/2:y=%s:expansion=none:enable='between(t,%.3f,%.3f)'"
                     % (tf, font_name, fsize, y, a0, a1))
    if texts:
        g.append("[%s]%s[tx]" % (acc, ",".join(texts)))
        acc = "tx"
    if pl["subs"] and pl["subs"]["burn"]:
        g.append("[%s]subtitles=filename=subs.ass[sb]" % acc)
        acc = "sb"
    g.append("[%s]setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv[vout]" % acc)
    # audio
    a = pl["audio"]
    nm = "normalize=0:" if ffmpeg_filter_has_option("amix", "normalize") else ""
    if not nm:
        pl["warnings"].append("este ffmpeg no tiene amix normalize=0: la mezcla de pistas puede bajar de nivel")
    anames, k = [], n_in
    for i, s in enumerate(sc):
        if s["audio"]:
            inputs += ["-i", s["audio"]]
            ms = int(round(s["audio_start"] * 1000))
            g.append("[%d:a]aresample=48000,aformat=channel_layouts=stereo,adelay=%d|%d[n%d]" % (k, ms, ms, i))
            anames.append("[n%d]" % i)
            k += 1
    narr = None
    if anames:
        if len(anames) == 1:
            narr = anames[0]
        else:
            g.append("%samix=inputs=%d:%sduration=longest[nar]" % ("".join(anames), len(anames), nm))
            narr = "[nar]"
    final = None
    if a["music"]:
        inputs += ["-stream_loop", "-1", "-i", a["music"]]
        g.append("[%d:a]aresample=48000,aformat=channel_layouts=stereo,volume=%.3f,atrim=0:%.3f,asetpts=PTS-STARTPTS[mus]"
                 % (k, a["mv"], pl["total"]))
        k += 1
        if narr and a["duck"]:
            g.append("%sapad=whole_dur=%.3f,asplit=2[na][nb]" % (narr, pl["total"]))
            g.append("[mus][nb]sidechaincompress=threshold=0.03:ratio=10:attack=20:release=500[duck]")
            g.append("[na][duck]amix=inputs=2:%sduration=longest[mix]" % nm)
            final = "[mix]"
        elif narr:
            g.append("%s[mus]amix=inputs=2:%sduration=longest[mix]" % (narr, nm))
            final = "[mix]"
        else:
            final = "[mus]"
    elif narr:
        final = narr
    if final:
        g.append("%sapad=whole_dur=%.3f,atrim=0:%.3f[aout]" % (final, pl["total"], pl["total"]))
    elif a["silent"]:
        inputs += ["-f", "lavfi", "-t", "%.3f" % pl["total"], "-i", "anullsrc=r=48000:cl=stereo"]
        g.append("[%d:a]anull[aout]" % k)
        final = "x"
    return inputs, ";\n".join(g), bool(final), k


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def default_preview_name(path):
    root, ext = os.path.splitext(path)
    return root + "_preview" + ext


def resolve_output(pl, out_arg, preview, dry_run, allow_outside, overwrite):
    if out_arg:
        out = check_path(out_arg, label="salida")
    elif pl["out_file"]:
        if not isinstance(pl["out_file"], str):
            raise ToolError("output.file debe ser texto")
        out = check_path(os.path.join(pl["base"], pl["out_file"]), label="salida")
        if preview:
            out = default_preview_name(out)
    elif dry_run:
        return None
    else:
        raise ToolError("indique --out o output.file en el manifiesto")
    if os.path.splitext(out)[1].lower() not in (".mp4", ".mov", ".m4v"):
        raise ToolError("la salida debe ser .mp4, .mov o .m4v")
    if not allow_outside and not inside(pl["base"], os.path.dirname(out)):
        raise ToolError("la salida queda fuera de la carpeta del manifiesto (use --allow-outside): %s" % out)
    if not dry_run and not overwrite:
        for p in (out, out + ".build.json"):
            if os.path.exists(p):
                raise ToolError("ya existe %s (use --overwrite para reemplazarlo)" % p)
    return out


def assemble(manifest, out_arg, allow_outside=False, dry_run=False, keep=False, preview=False, overwrite=False,
             timeout=3600):
    pl = load_manifest(manifest, allow_outside)
    if preview:
        land = pl["cfg"]["W"] >= pl["cfg"]["H"]
        pl["cfg"].update({"W": 640 if land else 360, "H": 360 if land else 640, "crf": 30, "preset": "ultrafast"})
    out = resolve_output(pl, out_arg, preview, dry_run, allow_outside, overwrite)
    wd = tempfile.mkdtemp(prefix="mkvid_")
    partial = pre = None
    try:
        font_name = None
        if any(s["text"] for s in pl["scenes"]):
            font = find_font(pl["cfg"].get("font"), pl["base"], allow_outside)
            if not font:
                raise ToolError("hay texto en pantalla pero no se encontró una fuente; indique defaults.font con un .ttf")
            font_name = "font" + os.path.splitext(font)[1].lower()
            shutil.copyfile(font, os.path.join(wd, font_name))
        if pl["subs"]:
            shutil.copyfile(pl["subs"]["srt"], os.path.join(wd, "subs.srt"))
            if pl["subs"]["burn"]:
                cues = srt_tools.parse_cues(srt_tools.read_text(pl["subs"]["srt"]))
                with open(os.path.join(wd, "subs.ass"), "w", encoding="utf-8", newline="\n") as f:
                    f.write(srt_tools.cues_to_ass(cues, pl["cfg"]["W"], pl["cfg"]["H"], pl["subs"]["font"],
                                                  pl["subs"]["size_pct"], pl["subs"]["margin_pct"]))
        inputs, graph, has_audio, k = build_graph(pl, wd, font_name)
        cfg = pl["cfg"]
        pre_in = ["-i", "subs.srt"] if (pl["subs"] and not pl["subs"]["burn"]) else []
        sub_idx = inputs.count("-i")
        head = [find_bin("ffmpeg"), "-hide_banner", "-nostats", "-y"] + safe_inputs(inputs) + pre_in
        tail = ["-map", "[vout]"]
        if has_audio:
            tail += ["-map", "[aout]"]
        if pre_in:
            tail += ["-map", "%d:0" % sub_idx]
        tail += ["-c:v", "libx264", "-preset", cfg["preset"], "-crf", str(cfg["crf"]), "-profile:v", "high",
                 "-pix_fmt", "yuv420p", "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709",
                 "-color_trc", "bt709"] + fps_mode_args()
        if has_audio:
            tail += ["-c:a", "aac", "-b:a", cfg["abr"], "-ar", "48000"]
        if pre_in:
            tail += ["-c:s", "mov_text", "-metadata:s:s:0", "language=%s" % pl["subs"]["lang"]]
        if dry_run:
            print("# filtergraph (-/filter_complex):\n" + graph)
            print("\n# comando (la salida real es un archivo .partial que se renombra al terminar):\n"
                  + " ".join(head + ["-/filter_complex", "<graph>"] + tail + ["-t", "%.3f" % pl["total"], "<salida>"]))
            print("\n# duración total calculada: %.3f s" % pl["total"])
            for w in pl["warnings"]:
                print("aviso: " + w)
            return pl, None
        root, ext = os.path.splitext(out)
        partial = root + ".partial" + ext
        pre = root + ".pre" + ext if pl["audio"]["lufs"] is not None else None
        enc_target = pre or partial
        tail += ["-movflags", "+faststart", "-t", "%.3f" % pl["total"], enc_target]

        def runner(cmd):
            return run_progress(cmd, total_s=pl["total"], cwd=wd, timeout=timeout, label=os.path.basename(out))

        rc, _, err, cmd = run_filter_script(head, graph, tail, runner=runner)
        if rc != 0:
            raise ToolError("ffmpeg falló (rc=%d): %s" % (rc, err.strip()[-1200:]))
        if pre:
            normalize_audio.normalize(pre, partial, target=pl["audio"]["lufs"], tp=-1.5, abr=cfg["abr"], overwrite=True)
        replace_file(partial, out)
        partial = None
        log = {"tool": "make_video.py", "ffmpeg": ffmpeg_version(), "output": os.path.basename(out),
               "duration_expected_s": round(pl["total"], 3),
               "inputs": {os.path.basename(p): sha256(p) for p in sorted({s["path"] for s in pl["scenes"]} |
                         {s["audio"] for s in pl["scenes"] if s["audio"]})},
               "scenes": [{"id": s["id"], "kind": s["kind"], "start": round(s["start"], 3), "end": round(s["end"], 3),
                           "duration": round(s["d"], 3), "transition": s["tr"],
                           "audio_start": round(s["audio_start"], 3) if s["audio"] else None,
                           "audio_end": round(s["audio_start"] + s["adur"], 3) if s["audio"] else None,
                           "note": s.get("fit_note")} for s in pl["scenes"]],
               "warnings": pl["warnings"], "meta": pl["meta"], "manifest": pl["raw"]}
        with open(out + ".build.json", "w", encoding="utf-8") as f:
            json.dump(log, f, indent=2, ensure_ascii=False)
        return pl, out
    finally:
        for p in (partial, pre):
            if p and os.path.exists(p):
                try:
                    os.remove(p)
                except OSError:
                    pass
        if not keep:
            shutil.rmtree(wd, ignore_errors=True)


def safe_inputs(inputs):
    """Antepone -protocol_whitelist file,pipe a cada entrada de archivo (no a las de lavfi)."""
    res, i = [], 0
    while i < len(inputs):
        if inputs[i] == "-i" and i + 1 < len(inputs) and not (i >= 2 and inputs[i - 2] == "-f" and inputs[i - 1] == "lavfi"):
            res += ["-protocol_whitelist", "file,pipe", "-i", inputs[i + 1]]
            i += 2
        else:
            res.append(inputs[i])
            i += 1
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("manifest")
    ap.add_argument("--out", help="archivo de salida (por defecto output.file del manifiesto; con --preview, <nombre>_preview)")
    ap.add_argument("--overwrite", action="store_true", help="permitir reemplazar una salida existente")
    ap.add_argument("--allow-outside", action="store_true", help="permitir rutas absolutas, con '..' o fuera de la carpeta del manifiesto")
    ap.add_argument("--dry-run", action="store_true", help="solo mostrar línea de tiempo, filtergraph, comando y avisos")
    ap.add_argument("--preview", action="store_true", help="proxy rápido 640x360, crf 30, preset ultrafast (nunca pisa el entregable)")
    ap.add_argument("--timeout", type=float, default=3600, help="segundos máximos para el render (defecto 3600)")
    ap.add_argument("--keep-workdir", action="store_true")
    a = ap.parse_args()
    try:
        pl, out = assemble(a.manifest, a.out, a.allow_outside, a.dry_run, a.keep_workdir, a.preview, a.overwrite, a.timeout)
    except ToolError as e:
        if str(e).startswith("ffmpeg falló"):
            print("error: %s" % e, file=sys.stderr)
            return 1
        raise
    if not a.dry_run:
        print("video creado: %s (%.2f s esperados)" % (out, pl["total"]))
        for s in pl["scenes"]:
            if s.get("fit_note"):
                print("aviso escena %s: %s" % (s["id"], s["fit_note"]))
        for w in pl["warnings"]:
            print("aviso: " + w)
    return 0


if __name__ == "__main__":
    main_guard(main)
