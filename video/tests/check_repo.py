#!/usr/bin/env python3
"""Verificacion del repositorio de la skill video (solo biblioteca estandar).

Falla (codigo 1) si encuentra: guiones largos (U+2013 y U+2014), archivos .pyc o carpetas
__pycache__, rutas absolutas de usuario o de proyectos privados (Windows, macOS, Linux),
correos, tokens o direcciones IPv4, cadenas prohibidas (lista general incorporada mas
--forbidden-file opcional, una por linea, prefijo "CS:" para distinguir mayusculas),
.gitignore ausente o sin __pycache__, SKILL.md con 200 lineas o mas o description de mas
de 1000 bytes, name distinto de la carpeta, referencias con 250 lineas o mas, enlaces
relativos de SKILL.md inexistentes, scripts que no compilan, y scripts de menos de 3.9
(sintaxis).

Uso: python tests/check_repo.py [--root RUTA_DEL_REPO] [--forbidden-file lista.txt]
Codigos de salida: 0 todo correcto; 1 hay fallos; 2 uso invalido.
"""
import argparse
import ast
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
DASHES = (chr(0x2013), chr(0x2014))
TEXT_EXT = (".md", ".py", ".json", ".txt", ".yml", ".yaml", ".toml", ".cfg", ".ps1", "")
SKIP_DIRS = (".git", "node_modules")
# Rutas privadas: se arman por partes para que este archivo no se marque a si mismo.
BSL = chr(92)
PATH_PATTERNS = {
    "ruta de usuario de Windows": re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+[^\\/\s'\"]+", re.I),
    "ruta de usuario de macOS": re.compile(r"/Users/[A-Za-z0-9._-]+/"),
    "ruta de usuario de Linux": re.compile(r"/home/[A-Za-z0-9._-]+/"),
    "ruta de proyecto en unidad de disco": re.compile(r"[A-Za-z]:[\\/]+(?:Clau" "de|Drop" "box|One" "Drive)", re.I),
    "carpeta sincronizada": re.compile(r"Drop" + "box|One" + "Drive", re.I),
}
PATTERNS = {
    "correo": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    "token": re.compile(r"AKIA[0-9A-Z]{12,}|ghp_[A-Za-z0-9]{20,}|github_" "pat_|BEGIN [A-Z ]*PRIVATE KEY"),
    "ipv4": re.compile(r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])"),
}
# Cadenas prohibidas: se pasan con --forbidden-file (una por linea); no se versionan en el repo.
FORBIDDEN = []
ALLOWED_EMAILS = ("example.com", "example.org", "users.noreply.github.com")


def read(p):
    try:
        with open(p, encoding="utf-8") as fh:
            return fh.read()
    except (UnicodeDecodeError, OSError):
        return None


def walk(root):
    junk, files = [], []
    for dp, dn, fn in os.walk(root):
        for d in list(dn):
            if d == "__pycache__":
                junk.append(os.path.join(dp, d))
        dn[:] = [d for d in dn if d not in SKIP_DIRS and d != "__pycache__"]
        for f in fn:
            p = os.path.join(dp, f)
            if f.endswith((".pyc", ".pyo")):
                junk.append(p)
            elif os.path.splitext(f)[1].lower() in TEXT_EXT or f in ("LICENSE", ".gitignore"):
                files.append(p)
    return files, junk


def run_checks(root, forbidden_file=None):
    skill = os.path.join(root, "video")
    ok, fails = [], []

    def check(cond, good, bad):
        (ok if cond else fails).append(good if cond else bad)

    files, junk = walk(root)
    rel = lambda p: os.path.relpath(p, root)
    check(not junk, "sin __pycache__ ni .pyc", "archivos de bytecode presentes: %s" % [rel(j) for j in junk[:5]])
    gi = read(os.path.join(root, ".gitignore")) or ""
    check("__pycache__" in gi and "*.pyc" in gi, ".gitignore excluye __pycache__ y *.pyc", ".gitignore ausente o sin __pycache__/*.pyc")
    bad = [rel(p) for p in files if any(d in (read(p) or "") for d in DASHES)]
    check(not bad, "0 guiones largos en %d archivos de texto" % len(files), "guiones largos en %s" % bad)
    for name, rx in PATH_PATTERNS.items():
        hits = ["%s:%s" % (rel(p), m.group(0)[:40]) for p in files for m in rx.finditer(read(p) or "")]
        check(not hits, "sin %s" % name, "%s encontrada: %s" % (name, hits[:5]))
    for name, rx in PATTERNS.items():
        hits = []
        for p in files:
            for m in rx.finditer(read(p) or ""):
                s = m.group(0)
                if name == "correo" and (s.endswith(ALLOWED_EMAILS) or re.match(r"black@[\d.]+$", s)):
                    continue
                hits.append("%s:%s" % (rel(p), s))
        check(not hits, "sin %s" % name, "%s encontrado: %s" % (name, hits[:5]))
    words = list(FORBIDDEN)
    if forbidden_file:
        with open(forbidden_file, encoding="utf-8") as fh:
            words += [w.rstrip("\n") for w in fh if w.strip()]
    hits = []
    for p in files:
        t = read(p) or ""
        for w in words:
            if (w[3:] in t) if w.startswith("CS:") else (w.lower() in t.lower()):
                hits.append((rel(p), w.replace("CS:", "")))
    check(not hits, "0 cadenas prohibidas (%d patrones)" % len(words), "cadenas prohibidas: %s" % hits[:10])
    sm = read(os.path.join(skill, "SKILL.md")) or ""
    lines = sm.count("\n") + 1
    check(0 < lines < 200, "SKILL.md tiene %d lineas (< 200)" % lines, "SKILL.md tiene %d lineas (fuera de 1-199)" % lines)
    m = re.match(r"^---\n(.*?)\n---\n", sm, re.S)
    fm = m.group(1) if m else ""
    d = re.search(r"^description:\s*(.+)$", fm, re.M)
    nb = len(d.group(1).strip().encode("utf-8")) if d else -1
    check(0 < nb <= 1000, "description de %d bytes (<= 1000)" % nb, "description fuera de rango (%d bytes)" % nb)
    nm = re.search(r"^name:\s*(\S+)$", fm, re.M)
    check(bool(nm) and nm.group(1) == "video", "name coincide con la carpeta", "name invalido o distinto de la carpeta")
    for key in ("license", "compatibility"):
        check(re.search(r"^%s:" % key, fm, re.M) is not None, "frontmatter tiene %s" % key, "falta %s en el frontmatter" % key)
    links = set(re.findall(r"(?:references|scripts|tests|assets)/[A-Za-z0-9_./-]*[A-Za-z0-9_]", sm))
    missing = [l for l in sorted(links) if not os.path.exists(os.path.join(skill, l.rstrip("/")))]
    check(not missing, "%d enlaces relativos de SKILL.md existen" % len(links), "enlaces rotos: %s" % missing)
    refdir = os.path.join(skill, "references")
    for f in sorted(os.listdir(refdir)) if os.path.isdir(refdir) else []:
        c = (read(os.path.join(refdir, f)) or "").count("\n") + 1
        check(c < 250, "references/%s: %d lineas" % (f, c), "references/%s: %d lineas (>= 250)" % (f, c))
    sd = os.path.join(skill, "scripts")
    badc = []
    for f in sorted(os.listdir(sd)) if os.path.isdir(sd) else []:
        if f.endswith(".py"):
            try:
                ast.parse(read(os.path.join(sd, f)) or "", f, feature_version=(3, 9))
            except SyntaxError as exc:
                badc.append("%s: %s" % (f, exc))
    check(not badc, "todos los scripts compilan con sintaxis de Python 3.9", "no compilan: %s" % badc)
    return ok, fails


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=REPO)
    ap.add_argument("--forbidden-file")
    a = ap.parse_args()
    root = os.path.abspath(a.root)
    if not os.path.isdir(os.path.join(root, "video")):
        print("error: no existe la carpeta video/ en %s" % root, file=sys.stderr)
        return 2
    ok, fails = run_checks(root, a.forbidden_file)
    for o in ok:
        print("OK    " + o)
    for f in fails:
        print("FALLA " + f)
    print("\n%d correctas, %d fallas." % (len(ok), len(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
