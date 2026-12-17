#!/usr/bin/env python3
"""Control de calidad automatizado de un video terminado.

Mide con ffprobe y ffmpeg (una sola pasada de análisis) y compara contra umbrales
configurables: contenedor, códec, pix_fmt, fps constante, resolución y relación de
aspecto, desfase de duración entre video y audio, faststart, tramos congelados
(freezedetect), negros (blackdetect), silencios (silencedetect), sonoridad
integrada y true peak (ebur128), clipping (volumedetect), canales, frecuencia de
muestreo y, si se entrega --srt, calidad de los subtitulos.

NO verifica lo que requiere ojos u oídos humanos: estética, artefactos de IA,
sincronía labial, pronunciación, que el contenido sea correcto. El informe lo
declara al final.

Perfiles: web (-16 LUFS +-1,5 LU, TP <= -1 dBTP), streaming (-14), broadcast
(-23 +-0,5, EBU R128). Cualquier umbral se sobrescribe con flags o --config JSON.

Códigos de salida: 0 = sin fallos; 1 = al menos un chequeo falló (o aviso con
--strict); 2 = uso inválido o archivo ilegible.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import (ToolError, check_path, find_bin, run, ffprobe_json, video_stream,  # noqa: E402
                     audio_stream, parse_rate, to_float, check_faststart, main_guard)
import srt_tools  # noqa: E402

PROFILES = {
    "web": {"lufs": -16.0, "lufs_tol": 1.5, "tp_max": -1.0},
    "streaming": {"lufs": -14.0, "lufs_tol": 1.5, "tp_max": -1.0},
    "broadcast": {"lufs": -23.0, "lufs_tol": 0.5, "tp_max": -1.0},
}
BASE = {
    "profile": "web", "max_av_diff": 0.10, "max_freeze": 2.0, "freeze_noise_db": -60.0,
    "max_black": 1.0, "black_pix_th": 0.10, "max_silence": 2.5, "silence_db": -50.0,
    "fps": None, "width": None, "height": None, "aspect": None,
    "sample_rate": 48000, "channels": None, "require_audio": True, "require_faststart": True,
    "clip_db": -0.1, "timeout": 1800, "max_cps": 20.0, "min_dur": 1.0, "max_dur": 7.0, "max_lines": 2, "max_cpl": 42,
}
NOT_VERIFIED = ("No verificado por esta herramienta (requiere ojos y oídos humanos): estética y "
                "legibilidad real, artefactos de IA, sincronía labial, pronunciación, exactitud del "
                "contenido, que la música y la voz suenen bien.")


class Report:
    def __init__(self, warn_names):
        self.items = []
        self.warn_names = set(warn_names)

    def add(self, name, status, value, detail=""):
        if status == "fail" and name in self.warn_names:
            status = "warn"
        self.items.append({"check": name, "status": status, "value": value, "detail": detail})

    def has(self, status):
        return any(i["status"] == status for i in self.items)



def decode_errors(path, timeout):
    """Cuenta lineas de error del decodificador (ffmpeg -v error -i f -f null -)."""
    rc, _, err = run([find_bin("ffmpeg"), "-hide_banner", "-v", "error", "-i", path, "-f", "null", "-"], timeout=timeout)
    lines = [l for l in err.splitlines() if l.strip()]
    return rc, lines


def pts_irregularity(path, timeout):
    """Variacion real de los tiempos de presentacion: (n_fotogramas, mediana_dt, huecos_anormales)."""
    rc, out, _ = run([find_bin("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time",
                      "-of", "csv=p=0", path], timeout=timeout)
    ts = sorted(float(x) for x in out.split() if re.fullmatch(r"-?\d+(\.\d+)?", x))
    if len(ts) < 10:
        return len(ts), None, 0
    dts = [b - a for a, b in zip(ts, ts[1:])]
    med = sorted(dts)[len(dts) // 2]
    if med <= 0:
        return len(ts), None, 0
    odd = sum(1 for d in dts if d > 1.5 * med or d < 0.5 * med)
    return len(ts), med, odd


def analyze(path, cfg, has_v, has_a):
    """Una pasada de ffmpeg con los detectores; devuelve dict de mediciones crudas."""
    ff = find_bin("ffmpeg")
    cmd = [ff, "-hide_banner", "-nostats", "-loglevel", "info", "-i", path]
    if has_v:
        cmd += ["-vf", "freezedetect=n=%sdB:d=%s,blackdetect=d=%s:pix_th=%s" % (
            cfg["freeze_noise_db"], cfg["max_freeze"], cfg["max_black"], cfg["black_pix_th"])]
    if has_a:
        cmd += ["-af", "silencedetect=n=%sdB:d=%s,ebur128=peak=true:framelog=quiet,volumedetect" % (
            cfg["silence_db"], cfg["max_silence"])]
    cmd += ["-f", "null", "-"]
    rc, _, err = run(cmd, timeout=cfg["timeout"])
    if rc != 0:
        raise ToolError("ffmpeg falló al analizar: %s" % err.strip()[-500:])
    m = {"freeze": [], "black": [], "silence": []}
    starts = re.findall(r"freeze_start: (-?[\d.]+)", err)
    durs = re.findall(r"freeze_duration: ([\d.]+)", err)
    for i, s in enumerate(starts):
        m["freeze"].append((float(s), float(durs[i]) if i < len(durs) else None))
    for mm in re.finditer(r"black_start:([\d.]+) black_end:([\d.]+) black_duration:([\d.]+)", err):
        m["black"].append((float(mm.group(1)), float(mm.group(3))))
    sst = re.findall(r"silence_start: (-?[\d.]+)", err)
    sen = re.findall(r"silence_end: (-?[\d.]+) \| silence_duration: ([\d.]+)", err)
    for i, s in enumerate(sst):
        m["silence"].append((float(s), float(sen[i][1]) if i < len(sen) else None))
    summ = err.rsplit("Summary:", 1)
    if len(summ) == 2:
        t = summ[1]
        mi = re.search(r"I:\s+(-?[\d.]+|-inf) LUFS", t)
        mp = re.search(r"Peak:\s+(-?[\d.]+|-inf) dBFS", t)
        ml = re.search(r"LRA:\s+([\d.]+) LU", t)
        m["lufs"] = to_float(mi.group(1)) if mi else None
        m["tp"] = to_float(mp.group(1)) if mp else None
        m["lra"] = to_float(ml.group(1)) if ml else None
    mv = re.search(r"max_volume: (-?[\d.]+) dB", err)
    m["max_volume"] = to_float(mv.group(1)) if mv else None
    h0 = re.search(r"histogram_0db: (\d+)", err)
    m["samples_0db"] = int(h0.group(1)) if h0 else 0
    return m


def run_qc(path, cfg, srt=None, warn_names=()):
    path = check_path(path, must_exist=True, label="video")
    j = ffprobe_json(path)
    fmt = j.get("format", {})
    v, a = video_stream(j), audio_stream(j)
    rep = Report(warn_names)
    fmt_name = fmt.get("format_name", "")
    dur = to_float(fmt.get("duration"), 0.0)

    rep.add("container", "pass" if ("mp4" in fmt_name or "mov" in fmt_name) else "fail", fmt_name,
            "se espera MP4/MOV para entrega web")
    if not v:
        rep.add("video_stream", "fail", None, "sin pista de video")
    else:
        rep.add("video_codec", "pass" if v.get("codec_name") == "h264" else "fail", v.get("codec_name"),
                "se espera h264 para máxima compatibilidad")
        rep.add("pix_fmt", "pass" if v.get("pix_fmt") == "yuv420p" else "fail", v.get("pix_fmt"),
                "se espera yuv420p (reproduce en navegadores y moviles)")
        r, avg = parse_rate(v.get("r_frame_rate")), parse_rate(v.get("avg_frame_rate"))
        n_pk, med, odd = pts_irregularity(path, cfg["timeout"])
        if med is not None:
            rep.add("fps_constant", "pass" if odd == 0 else "fail", round(1 / med, 3),
                    "%d huecos de tiempo irregulares en %d fotogramas (r=%s, avg=%s)" % (odd, n_pk, r and round(r, 3), avg and round(avg, 3)))
        elif r and avg:
            rep.add("fps_constant", "pass" if abs(r - avg) / r < 0.005 else "fail", round(avg, 3),
                    "r_frame_rate=%.3f avg_frame_rate=%.3f (pocos fotogramas para medir)" % (r, avg))
        else:
            rep.add("fps_constant", "warn", None, "no se pudo determinar")
        if cfg["fps"] and avg:
            rep.add("fps_expected", "pass" if abs(avg - cfg["fps"]) < 0.05 else "fail", round(avg, 3),
                    "esperado %s" % cfg["fps"])
        w, h = v.get("width"), v.get("height")
        rot = next((sd.get("rotation") for sd in v.get("side_data_list", []) if "rotation" in sd), 0) or 0
        if abs(int(rot)) % 180 == 90:
            w, h = h, w
        res_ok = (w % 2 == 0 and h % 2 == 0)
        if cfg["width"] and cfg["height"]:
            res_ok = res_ok and (w, h) == (cfg["width"], cfg["height"])
        rep.add("resolution", "pass" if res_ok else "fail", "%sx%s" % (w, h),
                "dimensiones pares%s" % ("; esperado %sx%s" % (cfg["width"], cfg["height"]) if cfg["width"] else ""))
        if cfg["aspect"]:
            try:
                aw, ah = [float(x) for x in cfg["aspect"].split(":")]
            except ValueError:
                raise ToolError("--aspect debe tener la forma 16:9")
            rep.add("aspect", "pass" if abs(w / h - aw / ah) / (aw / ah) < 0.01 else "fail",
                    round(w / h, 4), "esperado %s" % cfg["aspect"])
        sar = v.get("sample_aspect_ratio", "1:1")
        rep.add("sar", "pass" if sar in ("1:1", "0:1", None) else "fail", sar, "píxeles cuadrados (SAR 1:1)")
        tags = (v.get("color_space"), v.get("color_primaries"), v.get("color_transfer"))
        trc = v.get("color_transfer")
        if trc in ("smpte2084", "arib-std-b67"):
            rep.add("color_tags", "fail", "/".join(str(t) for t in tags),
                    "transferencia HDR (%s): esta herramienta valida entrega SDR BT.709; revisar mapeo de tonos" % trc)
        elif all(t == "bt709" for t in tags):
            rep.add("color_tags", "pass", "bt709/bt709/bt709", "matriz, primarios y transferencia etiquetados")
        else:
            rep.add("color_tags", "fail", "/".join(str(t) for t in tags),
                    "se exigen los tres campos en bt709 (matriz/primarios/transferencia); falta alguno (usar setparams)")
    n_audio = sum(1 for x in j.get("streams", []) if x.get("codec_type") == "audio")
    if n_audio > 1:
        rep.add("audio_tracks", "warn", n_audio, "hay %d pistas de audio: solo se analiza la primera" % n_audio)
    if a:
        rep.add("audio_codec", "pass" if a.get("codec_name") in ("aac", "mp3", "opus") else "warn",
                a.get("codec_name"), "AAC recomendado")
        sr = to_float(a.get("sample_rate"))
        rep.add("sample_rate", "pass" if sr == cfg["sample_rate"] else "warn", sr,
                "esperado %s Hz (loudnorm puede dejar 192000: fijar -ar)" % cfg["sample_rate"])
        ch = a.get("channels")
        if cfg["channels"]:
            rep.add("channels", "pass" if ch == cfg["channels"] else "fail", ch, "esperado %s" % cfg["channels"])
        else:
            rep.add("channels", "pass" if ch in (1, 2) else "warn", ch, "1 o 2 canales")
    elif cfg["require_audio"]:
        rep.add("audio_present", "fail", None, "sin pista de audio (use --no-require-audio si es intencional)")
    if v and a:
        dv, da = to_float(v.get("duration"), dur), to_float(a.get("duration"), dur)
        diff = abs(dv - da)
        rep.add("duration_av", "pass" if diff <= cfg["max_av_diff"] else "fail", round(diff, 3),
                "video %.3f s, audio %.3f s (máximo %.2f)" % (dv, da, cfg["max_av_diff"]))
    fs = check_faststart(path)
    if fs is None:
        rep.add("faststart", "skip", None, "no aplica o no se pudo leer")
    else:
        rep.add("faststart", "pass" if fs else ("fail" if cfg["require_faststart"] else "warn"), fs,
                "moov al inicio permite reproducir mientras descarga (-movflags +faststart)")

    drc, dlines = decode_errors(path, cfg["timeout"])
    rep.add("decode_errors", "fail" if (dlines or drc != 0) else "pass", len(dlines),
            ("; ".join(dlines[:3])[:300]) if dlines else "el decodificador no reporta errores")
    m = analyze(path, cfg, bool(v), bool(a))
    if v:
        bad = [(s, d) for s, d in m["freeze"]]
        rep.add("freeze", "fail" if bad else "pass", len(bad),
                "; ".join("desde %.2f s%s" % (s, " por %.2f s" % d if d else " hasta el final") for s, d in bad[:5])
                or "sin tramos congelados >= %.1f s" % cfg["max_freeze"])
        bl = m["black"]
        rep.add("black", "fail" if bl else "pass", len(bl),
                "; ".join("desde %.2f s por %.2f s" % x for x in bl[:5]) or "sin negros >= %.1f s" % cfg["max_black"])
    if a:
        si = m["silence"]
        rep.add("silence", "fail" if si else "pass", len(si),
                "; ".join("desde %.2f s%s" % (s, " por %.2f s" % d if d else " hasta el final") for s, d in si[:5])
                or "sin silencios >= %.1f s" % cfg["max_silence"])
        lu = m.get("lufs")
        if dur < 0.4:
            rep.add("loudness", "warn", None, "clip de menos de 0,4 s: ebur128 no puede medir")
        elif lu is None:
            rep.add("loudness", "warn", None, "no se pudo medir")
        else:
            ok = abs(lu - cfg["lufs"]) <= cfg["lufs_tol"]
            rep.add("loudness", "pass" if ok else "fail", lu,
                    "objetivo %.1f LUFS +-%.1f LU; LRA %s LU" % (cfg["lufs"], cfg["lufs_tol"], m.get("lra")))
        tp = m.get("tp")
        if tp is not None and dur >= 0.4:
            rep.add("true_peak", "pass" if tp <= cfg["tp_max"] else "fail", tp, "máximo %.1f dBTP" % cfg["tp_max"])
        mv = m.get("max_volume")
        clip = (mv is not None and mv >= cfg["clip_db"]) or m.get("samples_0db", 0) > 0
        rep.add("clipping", "fail" if clip else "pass", mv,
                "pico de muestra %s dB; muestras a 0 dB: %s" % (mv, m.get("samples_0db", 0)))
    if srt:
        cues = srt_tools.parse_cues(srt_tools.read_text(srt))
        iss = srt_tools.validate(cues, cfg["max_cps"], cfg["min_dur"], cfg["max_dur"], cfg["max_lines"], cfg["max_cpl"])
        rep.add("subtitles", "fail" if iss else "pass", len(cues),
                "; ".join("#%d %s" % (i["cue"], i["code"]) for i in iss[:6]) + (" ..." if len(iss) > 6 else "")
                if iss else "%d subtítulos sin problemas" % len(cues))
        if cues and dur and cues[-1]["end"] > dur + 0.5:
            rep.add("subtitles_range", "fail", round(cues[-1]["end"], 2),
                    "el último subtítulo termina después del video (%.2f s)" % dur)
    return rep, m, j


def build_cfg(a):
    user = {}
    if a.config:
        with open(check_path(a.config, must_exist=True, label="config"), "r", encoding="utf-8") as f:
            user = json.load(f)
    cfg = dict(BASE)
    cfg["profile"] = a.profile or user.get("profile") or BASE["profile"]
    if cfg["profile"] not in PROFILES:
        raise ToolError("perfil desconocido: %s" % cfg["profile"])
    cfg.update(PROFILES[cfg["profile"]])
    cfg.update(user)
    for k in ("lufs", "lufs_tol", "tp_max", "fps", "width", "height", "aspect", "max_av_diff", "max_freeze",
              "max_black", "max_silence", "silence_db", "sample_rate", "channels", "max_cps", "min_dur",
              "max_dur", "max_lines", "max_cpl"):
        val = getattr(a, k, None)
        if val is not None:
            cfg[k] = val
    if a.timeout:
        cfg["timeout"] = a.timeout
    if a.no_require_audio:
        cfg["require_audio"] = False
    if a.no_faststart_required:
        cfg["require_faststart"] = False
    return cfg


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--profile", choices=sorted(PROFILES))
    ap.add_argument("--config", help="JSON con umbrales (mismas claves que los flags, con guion bajo)")
    ap.add_argument("--srt", help="archivo SRT a validar junto al video")
    ap.add_argument("--lufs", type=float, help="sonoridad integrada objetivo")
    ap.add_argument("--lufs-tol", dest="lufs_tol", type=float)
    ap.add_argument("--tp-max", dest="tp_max", type=float, help="true peak máximo en dBTP")
    ap.add_argument("--fps", type=float)
    ap.add_argument("--width", type=int)
    ap.add_argument("--height", type=int)
    ap.add_argument("--aspect", help="ej. 16:9, 9:16, 1:1")
    ap.add_argument("--max-av-diff", dest="max_av_diff", type=float)
    ap.add_argument("--max-freeze", dest="max_freeze", type=float, help="s de imagen congelada tolerados")
    ap.add_argument("--max-black", dest="max_black", type=float)
    ap.add_argument("--max-silence", dest="max_silence", type=float)
    ap.add_argument("--silence-db", dest="silence_db", type=float)
    ap.add_argument("--sample-rate", dest="sample_rate", type=int)
    ap.add_argument("--channels", type=int)
    ap.add_argument("--max-cps", dest="max_cps", type=float)
    ap.add_argument("--min-dur", dest="min_dur", type=float)
    ap.add_argument("--max-dur", dest="max_dur", type=float)
    ap.add_argument("--max-lines", dest="max_lines", type=int)
    ap.add_argument("--max-cpl", dest="max_cpl", type=int)
    ap.add_argument("--timeout", type=float, help="segundos maximos por llamada a ffmpeg/ffprobe (defecto 1800)")
    ap.add_argument("--no-require-audio", action="store_true")
    ap.add_argument("--no-faststart-required", action="store_true")
    ap.add_argument("--warn", default="", help="chequeos (separados por coma) que bajan de fallo a aviso, ej. freeze,black")
    ap.add_argument("--strict", action="store_true", help="los avisos también dan código 1")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    cfg = build_cfg(a)
    rep, m, j = run_qc(a.file, cfg, srt=a.srt, warn_names=[x for x in a.warn.split(",") if x])
    fail = rep.has("fail") or (a.strict and rep.has("warn"))
    if a.json:
        print(json.dumps({"file": a.file, "ok": not fail, "thresholds": cfg, "checks": rep.items,
                          "not_verified": NOT_VERIFIED}, indent=2, ensure_ascii=False))
    else:
        for i in rep.items:
            print("[%s] %-14s %s  %s" % (i["status"].upper().ljust(4), i["check"], i["value"], i["detail"]))
        print("\nResultado: %s (%d fallos, %d avisos)" % (
            "FALLA" if fail else "APRUEBA", sum(i["status"] == "fail" for i in rep.items),
            sum(i["status"] == "warn" for i in rep.items)))
        print(NOT_VERIFIED)
        print("Nota: los umbrales de sonoridad, CPS, duración de subtítulos y congelado/negro/silencio son "
              "valores de oficio sin fuente primaria ([P]); ajústalos al destino con --config o los flags.")
    return 1 if fail else 0


if __name__ == "__main__":
    main_guard(main)
