"""Utilidades compartidas por los scripts de la skill video.

Solo biblioteca estándar. Sin shell=True, sin red. Códigos de salida de los
scripts: 0 = correcto, 1 = hallazgos o fallo de la operación, 2 = uso o
entrada inválida (rutas, argumentos, dependencias faltantes).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

EXIT_OK, EXIT_FAIL, EXIT_USAGE = 0, 1, 2


class ToolError(Exception):
    """Error de uso o de entorno (se traduce a código de salida 2)."""


def check_path(p, must_exist=False, label="ruta"):
    """Valida una ruta: sin caracteres de control, sin NUL; devuelve ruta absoluta.

    La ruta absoluta nunca empieza por '-', así que no puede leerse como opción.
    """
    s = os.fspath(p)
    if not s.strip():
        raise ToolError("%s vacia" % label)
    if any(ord(c) < 32 or ord(c) == 127 for c in s):
        raise ToolError("%s contiene caracteres de control" % label)
    s = os.path.abspath(s)
    if must_exist and not os.path.exists(s):
        raise ToolError("%s no existe: %s" % (label, s))
    return s


def find_bin(name):
    path = shutil.which(name)
    if not path:
        raise ToolError("no se encontró '%s' en PATH (instalar FFmpeg)" % name)
    return path


def _is_ffmpeg(exe):
    b = os.path.basename(exe).lower()
    return b.startswith("ffmpeg") and not b.startswith("ffmpeg-")


def with_nostdin(args):
    """Inserta -nostdin justo despues del ejecutable ffmpeg (evita que una 'q' en stdin corte el proceso)."""
    args = list(args)
    if args and _is_ffmpeg(args[0]) and "-nostdin" not in args:
        args.insert(1, "-nostdin")
    return args


def run(args, cwd=None, timeout=None, check=False):
    """Ejecuta un comando como lista de argumentos. Devuelve (rc, stdout, stderr).

    stdin queda aislado (DEVNULL) y ffmpeg recibe -nostdin. timeout en segundos
    (None = sin limite); si vence se mata el proceso y rc = 124.
    """
    if not isinstance(args, (list, tuple)):
        raise TypeError("args debe ser lista")
    args = with_nostdin(args)
    try:
        r = subprocess.run(
            args, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=timeout, shell=False)
    except subprocess.TimeoutExpired:
        return 124, "", "timeout (%s s)" % timeout
    out = r.stdout.decode("utf-8", "replace")
    err = r.stderr.decode("utf-8", "replace")
    if check and r.returncode != 0:
        raise ToolError("falló %s: %s" % (os.path.basename(args[0]), err.strip()[-800:]))
    return r.returncode, out, err


def run_bytes(args, timeout=None):
    """Como run pero devuelve (rc, stdout_bytes, stderr_texto); para datos binarios (audio crudo)."""
    args = with_nostdin(args)
    try:
        r = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=timeout, shell=False)
    except subprocess.TimeoutExpired:
        return 124, b"", "timeout (%s s)" % timeout
    return r.returncode, r.stdout, r.stderr.decode("utf-8", "replace")


def run_progress(args, total_s=None, cwd=None, timeout=None, label="ffmpeg"):
    """Como run, pero muestra el avance por stderr usando -progress de ffmpeg.

    Devuelve (rc, stderr_de_ffmpeg). El avance se imprime como 'progreso: NN %'
    como maximo cada 5 s. stdout de ffmpeg se usa solo para el protocolo -progress.
    """
    import tempfile
    import time
    args = with_nostdin(args)
    args = [args[0], "-progress", "pipe:1", "-nostats"] + args[1:]
    errf = tempfile.TemporaryFile()
    t0 = time.time()
    last = 0.0
    try:
        p = subprocess.Popen(args, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=errf, shell=False)
        for raw in p.stdout:
            line = raw.decode("utf-8", "replace").strip()
            if timeout and time.time() - t0 > timeout:
                p.kill()
                p.wait()
                errf.seek(0)
                return 124, "timeout (%s s)\n" % timeout + errf.read().decode("utf-8", "replace")
            if line.startswith("out_time_us=") and total_s:
                try:
                    done = int(line.split("=", 1)[1]) / 1e6
                except ValueError:
                    continue
                if time.time() - last >= 5:
                    last = time.time()
                    print("progreso: %d %% (%s)" % (min(100, int(100 * done / total_s)), label), file=sys.stderr)
        p.wait()
        errf.seek(0)
        return p.returncode, errf.read().decode("utf-8", "replace")
    finally:
        errf.close()


_CAPS = {}


def ffmpeg_version():
    rc, out, _ = run([find_bin("ffmpeg"), "-hide_banner", "-version"])
    m = re.search(r"ffmpeg version (\S+)", out)
    return m.group(1) if m else "desconocida"


def ffmpeg_major(version=None):
    """Numero mayor de version; los builds de git ('N-12345-g...', 'git-...') se tratan como recientes (999)."""
    v = version if version is not None else ffmpeg_version()
    m = re.match(r"(?:n|N)?(\d+)(?:\.|$|-[a-z])", v) if v[:1].isdigit() or v[:1] in "nN" and v[1:2].isdigit() else None
    if m:
        return int(m.group(1))
    if v.startswith(("N-", "git-")):
        return 999
    return 0


def ffmpeg_has_option(opt):
    """True si 'ffmpeg -h full' lista la opcion (p. ej. '-fps_mode'). Resultado en cache."""
    key = "opt:" + opt
    if key not in _CAPS:
        rc, out, err = run([find_bin("ffmpeg"), "-hide_banner", "-h", "full"])
        _CAPS[key] = re.search(r"^-%s(\[|\s)" % re.escape(opt.lstrip("-")), out + err, re.M) is not None
    return _CAPS[key]


def ffmpeg_filter_has_option(filt, opt):
    key = "f:%s:%s" % (filt, opt)
    if key not in _CAPS:
        rc, out, err = run([find_bin("ffmpeg"), "-hide_banner", "-h", "filter=" + filt])
        _CAPS[key] = (" " + opt + " ") in (out + err)
    return _CAPS[key]


def fps_mode_args():
    """['-fps_mode','cfr'] si el build lo soporta; si no, ['-vsync','cfr']."""
    return ["-fps_mode", "cfr"] if ffmpeg_has_option("-fps_mode") else ["-vsync", "cfr"]


def ffprobe_json(path):
    path = check_path(path, must_exist=True, label="archivo")
    rc, out, err = run([find_bin("ffprobe"), "-v", "error", "-show_format",
                        "-show_streams", "-of", "json", path])
    if rc != 0:
        raise ToolError("ffprobe no pudo leer %s: %s" % (path, err.strip()[-400:]))
    return json.loads(out)


def to_float(v, default=None):
    try:
        f = float(v)
        return f if f == f else default
    except (TypeError, ValueError):
        return default


def parse_rate(s):
    """'30000/1001' -> 29.97; devuelve None si no válido."""
    if not s or s in ("0/0", "N/A"):
        return None
    if "/" in s:
        a, _, b = s.partition("/")
        a, b = to_float(a), to_float(b)
        if not a or not b:
            return None
        return a / b
    return to_float(s)


def media_duration(path):
    """Duración en segundos (formato; si falta, la mayor de las pistas)."""
    j = ffprobe_json(path)
    d = to_float(j.get("format", {}).get("duration"))
    if d is None:
        ds = [to_float(s.get("duration"), 0.0) for s in j.get("streams", [])]
        d = max(ds) if ds else None
    if d is None:
        raise ToolError("no se pudo leer la duración de %s" % path)
    return d


def video_stream(j):
    for s in j.get("streams", []):
        if s.get("codec_type") == "video" and s.get("disposition", {}).get("attached_pic") != 1:
            return s
    return None


def audio_stream(j):
    for s in j.get("streams", []):
        if s.get("codec_type") == "audio":
            return s
    return None


def check_faststart(path):
    """True si el atom 'moov' aparece antes que 'mdat' (MP4/MOV). None si no aplica."""
    path = check_path(path, must_exist=True)
    try:
        with open(path, "rb") as f:
            pos = 0
            size_total = os.path.getsize(path)
            while pos < size_total:
                f.seek(pos)
                hdr = f.read(16)
                if len(hdr) < 8:
                    return None
                size = int.from_bytes(hdr[:4], "big")
                typ = hdr[4:8]
                if size == 1 and len(hdr) >= 16:
                    size = int.from_bytes(hdr[8:16], "big")
                elif size == 0:
                    size = size_total - pos
                if typ == b"moov":
                    return True
                if typ == b"mdat":
                    return False
                if size < 8:
                    return None
                pos += size
    except OSError:
        return None
    return None


def _esc(s, extra):
    return "".join(("\\" + c) if (c in "\\'" or c in extra) else c for c in s)


def esc_filter_value(s):
    """Escapa un valor para usarlo SIN comillas como valor de opción de un filtro.

    Aplica los dos niveles de escape de FFmpeg (valor de opción: \\ ' : y
    filtergraph: \\ ' [ ] , ;). Las barras invertidas de Windows pasan a barras
    normales antes. Preferir pasar archivos con ruta relativa y cwd controlado
    (ver make_video.py); esta función es la via de respaldo y esta probada con
    nombres con espacios, comas, corchetes y apostrofes (tests/run_tests.py).
    """
    s = s.replace("\\", "/")
    return _esc(_esc(s, ":"), "[],;")


def run_filter_script(args_before, graph_text, args_after, cwd=None, timeout=None, runner=None):
    """Ejecuta ffmpeg con el filtergraph pasado por archivo.

    FFmpeg 7+ usa '-/filter_complex archivo'; las versiones previas usan
    '-filter_complex_script'. Se prueba la primera y se cae a la segunda
    (la segunda solo se probo contra el mensaje de error; ver README).
    runner(cmd) -> (rc, stderr) permite mostrar progreso; por defecto usa run().
    Devuelve (rc, stdout, stderr, cmd).
    """
    fd, gpath = tempfile.mkstemp(suffix=".txt", prefix="graph_")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(graph_text)
        for opt in ("-/filter_complex", "-filter_complex_script"):
            cmd = list(args_before) + [opt, gpath] + list(args_after)
            if runner:
                rc, err = runner(cmd)
                out = ""
            else:
                rc, out, err = run(cmd, cwd=cwd, timeout=timeout)
            unknown = "Unrecognized option '/filter_complex'" in err
            if rc != 0 and unknown and opt == "-/filter_complex":
                continue
            return rc, out, err, cmd
        return rc, out, err, cmd
    finally:
        try:
            os.remove(gpath)
        except OSError:
            pass


def replace_file(src, dst, tries=20, delay=0.5):
    """os.replace con reintentos: en carpetas sincronizadas o con antivirus el archivo recien escrito puede estar bloqueado un instante."""
    import time
    for i in range(tries):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(delay)


def emit(obj, as_json):
    if as_json:
        print(json.dumps(obj, indent=2, ensure_ascii=False))


def need_module(name, pip_name=None):
    try:
        return __import__(name)
    except ImportError:
        raise ToolError("falta el módulo opcional '%s' (pip install --user %s)" %
                        (name, pip_name or name))


def fmt_hms(t):
    t = max(0.0, float(t))
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t - h * 3600 - m * 60
    return "%02d:%02d:%06.3f" % (h, m, s)


def main_guard(fn):
    """Envuelve main(): ToolError y entradas mal formadas -> codigo 2; stdout/stderr en UTF-8."""
    import json as _json
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    try:
        rc = fn()
    except ToolError as e:
        print("error: %s" % e, file=sys.stderr)
        rc = EXIT_USAGE
    except _json.JSONDecodeError as e:
        print("error: JSON inválido: %s" % e, file=sys.stderr)
        rc = EXIT_USAGE
    except KeyError as e:
        print("error: entrada mal formada, falta la clave %s" % e, file=sys.stderr)
        rc = EXIT_USAGE
    except (ValueError, TypeError, AttributeError) as e:
        print("error: entrada mal formada: %s" % e, file=sys.stderr)
        rc = EXIT_USAGE
    except KeyboardInterrupt:
        rc = 130
    sys.exit(rc)
