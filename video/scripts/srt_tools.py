#!/usr/bin/env python3
"""Herramientas para subtítulos SRT/VTT: validar, convertir, desplazar, repartir.

Subcomandos:
  validate  archivo.srt   Revisa CPS, duración, solapes, líneas y caracteres por linea.
  convert   entrada salida  srt <-> vtt (por extensión). Para ASS usar to-ass.
  shift     entrada salida --offset S   Desplaza todos los tiempos (puede ser negativo).
  to-ass    entrada.srt salida.ass --width W --height H   ASS con letra y margen escalados (9:16 incluido).
  from-manifest manifest.json --out salida.srt   SRT con los tiempos reales de cada escena (campo "caption").
  distribute texto.txt --duration S --out salida.srt
                          Reparte las líneas del texto en el tiempo, proporcional a los
                          caracteres de cada línea (una línea de texto = un subtítulo).

Códigos de salida: 0 correcto; 1 la validación encontró problemas; 2 uso o entrada inválida.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import ToolError, check_path, main_guard, fmt_hms  # noqa: E402

TS = re.compile(r"(?:(\d+):)?(\d{1,2}):(\d{2})[,.](\d{1,3})")
ARROW = re.compile(r"^\s*(\S+)\s*-->\s*(\S+)")

DEFAULTS = {"max_cps": 20.0, "min_dur": 1.0, "max_dur": 7.0, "max_lines": 2,
            "max_cpl": 42, "min_gap": 0.0}


def parse_ts(s):
    m = TS.fullmatch(s.strip())
    if not m:
        raise ValueError("marca de tiempo inválida: %r" % s)
    h, mi, se, ms = m.groups()
    return int(h or 0) * 3600 + int(mi) * 60 + int(se) + int(ms.ljust(3, "0")) / 1000.0


def fmt_srt(t, sep=","):
    t = max(0.0, t)
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return "%02d:%02d:%02d%s%03d" % (h, m, s, sep, ms)


def read_text(path):
    path = check_path(path, must_exist=True, label="subtítulo")
    with open(path, "rb") as f:
        raw = f.read()
    for enc in ("utf-8-sig", "utf-16", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeError:
            continue
    raise ToolError("codificación no reconocida: %s" % path)


def parse_cues(text):
    """Devuelve lista de dicts {index, start, end, text, line}. Admite SRT y VTT."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    cues = []
    blocks = re.split(r"\n[ \t]*\n+", text.strip("\n"))
    for b in blocks:
        lines = b.split("\n")
        if not lines or lines[0].strip().upper().startswith(("WEBVTT", "NOTE", "STYLE")):
            continue
        idx = None
        i = 0
        if not ARROW.match(lines[0]) and len(lines) > 1:
            idx = lines[0].strip()
            i = 1
        if i >= len(lines):
            continue
        m = ARROW.match(lines[i])
        if not m:
            raise ValueError("bloque sin línea de tiempos: %r" % b[:60])
        cues.append({"index": idx, "start": parse_ts(m.group(1)),
                     "end": parse_ts(m.group(2)),
                     "text": "\n".join(lines[i + 1:])})
    return cues


def strip_tags(s):
    return re.sub(r"<[^>]+>|\{\\[^}]*\}", "", s)


def validate(cues, max_cps, min_dur, max_dur, max_lines, max_cpl, min_gap=0.0):
    issues = []

    def add(n, code, msg):
        issues.append({"cue": n, "code": code, "message": msg})

    prev_end = None
    for n, c in enumerate(cues, 1):
        dur = c["end"] - c["start"]
        txt = strip_tags(c["text"])
        lines = [l for l in txt.split("\n") if l.strip()]
        chars = len(txt.replace("\n", ""))
        if dur <= 0:
            add(n, "duracion_no_positiva", "fin <= inicio (%s -> %s)" % (fmt_srt(c["start"]), fmt_srt(c["end"])))
            continue
        if not txt.strip():
            add(n, "vacio", "subtítulo sin texto")
        if dur < min_dur:
            add(n, "duracion_corta", "dura %.2f s (mínimo %.2f)" % (dur, min_dur))
        if dur > max_dur:
            add(n, "duracion_larga", "dura %.2f s (máximo %.2f)" % (dur, max_dur))
        cps = chars / dur
        if cps > max_cps:
            add(n, "cps_alto", "%.1f caracteres/s (máximo %.1f)" % (cps, max_cps))
        if len(lines) > max_lines:
            add(n, "demasiadas_lineas", "%d líneas (máximo %d)" % (len(lines), max_lines))
        for l in lines:
            if len(l) > max_cpl:
                add(n, "linea_larga", "línea de %d caracteres (máximo %d)" % (len(l), max_cpl))
                break
        if prev_end is not None:
            if c["start"] < prev_end - 1e-6:
                add(n, "solape", "empieza %.3f s antes de que termine el anterior" % (prev_end - c["start"]))
            elif c["start"] - prev_end < min_gap - 1e-6:
                add(n, "hueco_corto", "hueco de %.3f s (mínimo %.3f)" % (c["start"] - prev_end, min_gap))
        prev_end = c["end"]
    return issues


def write_srt(cues, path):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for i, c in enumerate(cues, 1):
            f.write("%d\n%s --> %s\n%s\n\n" % (i, fmt_srt(c["start"]), fmt_srt(c["end"]), c["text"]))


def write_vtt(cues, path):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("WEBVTT\n\n")
        for c in cues:
            f.write("%s --> %s\n%s\n\n" % (fmt_srt(c["start"], "."), fmt_srt(c["end"], "."), c["text"]))


def split_long(text, width):
    """Parte una línea larga en dos líneas, en el espacio o coma más cercano al centro."""
    if len(text) <= width:
        return text
    mid = len(text) // 2
    best = None
    for m in re.finditer(r"[ ,]", text):
        k = m.start() + (1 if text[m.start()] == "," else 0)
        if best is None or abs(k - mid) < abs(best - mid):
            best = k
    if best is None:
        return text
    return (text[:best].strip() + "\n" + text[best:].strip())



def ass_time(t):
    cs = int(round(max(0.0, t) * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s_, cs = divmod(cs, 100)
    return "%d:%02d:%02d.%02d" % (h, m, s_, cs)


ASS_COLOR = re.compile(r"^&H[0-9A-Fa-f]{8}$")
FONT_RE = re.compile(r"^[A-Za-z0-9 _-]{1,40}$")


def ass_metrics(width, height, size_pct=None, margin_pct=None):
    """Tamano de letra y margen inferior en pixeles segun la resolucion.

    Tamano = 3,5 % del lado menor (en 1080x1920 y en 1920x1080 da ~38 px); margen inferior
    = 5 % del alto en horizontal y 14 % en vertical, para librar la interfaz de las
    plataformas (valor de oficio, [P]). Probado visualmente en 16:9 y 9:16 (tests).
    """
    base = min(width, height)
    size = int(round(base * (size_pct if size_pct else 3.5) / 100.0))
    vertical = height > width
    margin = int(round(height * (margin_pct if margin_pct else (14.0 if vertical else 5.0)) / 100.0))
    return max(10, size), max(0, margin)


def cues_to_ass(cues, width, height, font="Arial", size_pct=None, margin_pct=None,
                primary="&H00FFFFFF", back="&H99000000"):
    if not (FONT_RE.match(font) and ASS_COLOR.match(primary) and ASS_COLOR.match(back)):
        raise ToolError("fuente o color ASS no permitidos")
    size, margin = ass_metrics(width, height, size_pct, margin_pct)
    side = int(round(width * 0.06))
    head = ("[Script Info]\nScriptType: v4.00+\nPlayResX: %d\nPlayResY: %d\nWrapStyle: 0\nScaledBorderAndShadow: yes\n\n"
            "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
            "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
            "Style: Default,%s,%d,%s,&H000000FF,&H00000000,%s,0,0,0,0,100,100,0,0,3,%d,0,2,%d,%d,%d,1\n\n"
            "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
            % (width, height, font, size, primary, back, max(1, size // 8), side, side, margin))
    body = []
    for c in cues:
        txt = strip_tags(c["text"]).replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", "\\N")
        body.append("Dialogue: 0,%s,%s,Default,,0,0,0,,%s" % (ass_time(c["start"]), ass_time(c["end"]), txt))
    return head + "\n".join(body) + "\n"


def cmd_to_ass(a):
    cues = parse_cues(read_text(a.src))
    dst = check_path(a.dst)
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        f.write(cues_to_ass(cues, a.width, a.height, a.font, a.size_pct, a.margin_pct))
    sz, mg = ass_metrics(a.width, a.height, a.size_pct, a.margin_pct)
    print("escrito %s (%dx%d, letra %d px, margen inferior %d px)" % (dst, a.width, a.height, sz, mg))
    return 0


def scene_caption_lines(scene_raw):
    cap = scene_raw.get("caption")
    if cap is None:
        return []
    if isinstance(cap, str):
        cap = [cap]
    return [str(x).strip() for x in cap if str(x).strip()]


def cmd_from_manifest(a):
    import make_video
    pl = make_video.load_manifest(a.manifest, allow_outside=a.allow_outside, need_srt=False)
    cues = []
    for sc, raw in zip(pl["scenes"], pl["raw"]["scenes"]):
        lines = scene_caption_lines(raw)
        if not lines:
            continue
        nxt = sc.get("td_next", 0.0)
        if sc["audio"]:
            t0 = sc["audio_start"]
            t1 = sc["audio_start"] + sc["adur"]
        else:
            t0, t1 = sc["start"] + sc["td"], sc["end"] - nxt
        total = float(sum(len(l) for l in lines))
        t = t0
        for l in lines:
            d = (t1 - t0) * len(l) / total
            cues.append({"start": t, "end": max(t + 0.05, t + d - a.gap), "text": split_long(l, a.max_cpl)})
            t += d
    if not cues:
        raise ToolError("ninguna escena tiene 'caption' (texto o lista de textos) en el manifiesto")
    dst = check_path(a.out)
    write_srt(cues, dst)
    issues = validate(cues, DEFAULTS["max_cps"], DEFAULTS["min_dur"], DEFAULTS["max_dur"], DEFAULTS["max_lines"], a.max_cpl)
    print("escrito %s (%d subtítulos, %d avisos de legibilidad)" % (dst, len(cues), len(issues)))
    return 0


def map_cues(cues, fn, tmax=None):
    """Aplica una funcion de mapeo de tiempo; descarta los que quedan fuera [0, tmax]."""
    out = []
    for c in cues:
        s_, e_ = fn(c["start"]), fn(c["end"])
        if e_ <= 0 or (tmax is not None and s_ >= tmax):
            continue
        out.append(dict(c, start=max(0.0, s_), end=e_ if tmax is None else min(e_, tmax)))
    return out


def cmd_validate(a):
    cues = parse_cues(read_text(a.file))
    issues = validate(cues, a.max_cps, a.min_dur, a.max_dur, a.max_lines, a.max_cpl, a.min_gap)
    if a.json:
        print(json.dumps({"file": a.file, "cues": len(cues), "ok": not issues, "issues": issues},
                         indent=2, ensure_ascii=False))
    else:
        print("%d subtítulos, %d problemas" % (len(cues), len(issues)))
        for i in issues:
            print("  #%d %s: %s" % (i["cue"], i["code"], i["message"]))
    return 1 if issues else 0


def cmd_convert(a):
    src = check_path(a.src, must_exist=True)
    dst = check_path(a.dst)
    cues = parse_cues(read_text(src))
    ext = os.path.splitext(dst)[1].lower()
    if ext == ".srt":
        write_srt(cues, dst)
    elif ext == ".vtt":
        write_vtt(cues, dst)
    else:
        raise ToolError("salida debe ser .srt o .vtt (para ASS usar ffmpeg, ver references/audio-y-subtitulos.md)")
    print("escrito %s (%d subtítulos)" % (dst, len(cues)))
    return 0


def cmd_shift(a):
    cues = parse_cues(read_text(a.src))
    for c in cues:
        c["start"] = max(0.0, c["start"] + a.offset)
        c["end"] = max(0.0, c["end"] + a.offset)
    dst = check_path(a.dst)
    (write_vtt if dst.lower().endswith(".vtt") else write_srt)(cues, dst)
    print("escrito %s" % dst)
    return 0


def cmd_distribute(a):
    src = read_text(a.text)
    lines = [l.strip() for l in src.replace("\r", "").split("\n") if l.strip()]
    if not lines:
        raise ToolError("el texto no tiene líneas")
    if a.duration <= 0:
        raise ToolError("--duration debe ser positivo")
    usable = a.duration - a.start
    if usable <= 0:
        raise ToolError("--start debe ser menor que --duration")
    total_chars = sum(len(l) for l in lines)
    t = a.start
    cues = []
    for l in lines:
        d = usable * len(l) / total_chars
        end = t + d
        cues.append({"start": t, "end": max(t + 0.05, end - a.gap), "text": split_long(l, a.max_cpl)})
        t = end
    dst = check_path(a.out)
    write_srt(cues, dst)
    print("escrito %s (%d subtítulos, %s)" % (dst, len(cues), fmt_hms(a.duration)))
    return 0


def build_parser():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate", help="validar un SRT/VTT")
    v.add_argument("file")
    v.add_argument("--max-cps", type=float, default=DEFAULTS["max_cps"])
    v.add_argument("--min-dur", type=float, default=DEFAULTS["min_dur"])
    v.add_argument("--max-dur", type=float, default=DEFAULTS["max_dur"])
    v.add_argument("--max-lines", type=int, default=DEFAULTS["max_lines"])
    v.add_argument("--max-cpl", type=int, default=DEFAULTS["max_cpl"])
    v.add_argument("--min-gap", type=float, default=DEFAULTS["min_gap"])
    v.add_argument("--json", action="store_true")
    v.set_defaults(fn=cmd_validate)
    c = sub.add_parser("convert", help="srt <-> vtt")
    c.add_argument("src")
    c.add_argument("dst")
    c.set_defaults(fn=cmd_convert)
    s = sub.add_parser("shift", help="desplazar tiempos")
    s.add_argument("src")
    s.add_argument("dst")
    s.add_argument("--offset", type=float, required=True, help="segundos (puede ser negativo)")
    s.set_defaults(fn=cmd_shift)
    d = sub.add_parser("distribute", help="repartir líneas de texto en el tiempo")
    d.add_argument("text")
    d.add_argument("--duration", type=float, required=True, help="duración total en segundos")
    d.add_argument("--start", type=float, default=0.0)
    d.add_argument("--gap", type=float, default=0.08, help="hueco entre subtítulos (s)")
    d.add_argument("--max-cpl", type=int, default=42)
    d.add_argument("--out", required=True)
    d.set_defaults(fn=cmd_distribute)
    t = sub.add_parser("to-ass", help="SRT -> ASS con letra y margen escalados a la resolucion")
    t.add_argument("src")
    t.add_argument("dst")
    t.add_argument("--width", type=int, required=True)
    t.add_argument("--height", type=int, required=True)
    t.add_argument("--font", default="Arial")
    t.add_argument("--size-pct", dest="size_pct", type=float, help="tamano de letra en %% del lado menor (defecto 3.5)")
    t.add_argument("--margin-pct", dest="margin_pct", type=float, help="margen inferior en %% del alto (defecto 5 horizontal, 14 vertical)")
    t.set_defaults(fn=cmd_to_ass)
    m = sub.add_parser("from-manifest", help="generar SRT con los tiempos de cada escena del manifiesto (campo 'caption')")
    m.add_argument("manifest")
    m.add_argument("--out", required=True)
    m.add_argument("--gap", type=float, default=0.08)
    m.add_argument("--max-cpl", type=int, default=42)
    m.add_argument("--allow-outside", action="store_true")
    m.set_defaults(fn=cmd_from_manifest)
    return p


def main():
    a = build_parser().parse_args()
    try:
        return a.fn(a)
    except ValueError as e:
        raise ToolError(str(e))


if __name__ == "__main__":
    main_guard(main)
