# video-skill

Skill de [Claude Code](https://docs.claude.com/en/docs/claude-code/skills) y de otros agentes que leen el formato abierto Agent Skills (`SKILL.md`). Da criterio, referencias y herramientas para **planear, producir, montar, subtitular, mezclar y validar video**, y para usar imágenes y video con IA generativa con control. No ordena crear un video: se activa cuando la tarea toca el formato.

Es genérica: no depende de ninguna organización, marca ni proyecto. La técnica que recoge sale de motion graphics deterministas, grabación de pantalla, voz sintética, música sintetizada, montaje con FFmpeg, subtítulos, transcripción con whisper e imágenes generadas con IA. **No incluye experiencia con video generado por IA**: esa parte está marcada como fuente externa o pendiente de validar.

## Contenido

```
video-skill/
  .claude-plugin/plugin.json
  .gitignore
  video/
    SKILL.md                      punto de entrada (menos de 200 líneas)
    references/                   doce referencias por tema, cada una de menos de 250 líneas
    scripts/                      trece herramientas en Python 3.9+ y un módulo común
    tests/run_tests.py            pruebas con material 100 % sintético
    tests/check_repo.py           verificación del repositorio (guiones largos, rutas privadas, pyc, tamaños, enlaces)
  LICENSE  README.md  CHANGELOG.md
```

| Script | Para qué |
|---|---|
| `detect_env.py` | Detecta FFmpeg (versión y capacidades), encoders, filtros, módulos y voces locales |
| `probe_video.py` | Informe legible o JSON de un archivo (códec, fps, color, giro, faststart) |
| `qc_video.py` | Control de calidad con umbrales: formato, errores de decodificación, fps constante real, color BT.709 completo, A/V, congelado, negro, silencio, sonoridad, true peak, clipping, subtítulos |
| `make_video.py` | Ensambla un video desde un manifiesto JSON de escenas; salida segura (dentro de la carpeta, sin pisar, `.partial`, avance y timeout) |
| `edit_video.py` | Recortar y cambiar la velocidad de un tramo CON audio, con verificación de duración y remapeo de subtítulos |
| `normalize_audio.py` | `loudnorm` en dos pasadas con verificación y `-ar 48000` |
| `srt_tools.py` | Validar, convertir, desplazar, repartir, generar desde el manifiesto (`from-manifest`) y convertir a ASS a la resolución real (`to-ass`, 16:9 y 9:16) |
| `tts_local.py` | Voz de borrador con el sintetizador del sistema (SAPI en Windows) |
| `frames.py`, `contact_sheet.py` | Fotogramas y hoja de contactos para inspección visual |
| `cuts_check.py` | Cortes de escena con saltos bruscos de luminancia o de audio |
| `check_compliance.py` | Compara el manifiesto con el video ensamblado y, opcionalmente, con una transcripción |
| `identity_check.py` | Señal burda de deriva visual contra una imagen de referencia; no reemplaza la revisión humana |

Códigos de salida de todos los scripts: 0 correcto, 1 hallazgos o fallo, 2 uso inválido (incluye manifiestos y argumentos mal formados). Sin `shell=True`, stdin de ffmpeg aislado, sin red, sin credenciales.

## Requisitos

- FFmpeg y ffprobe en el PATH (con `libx264`, `aac`, `subtitles`, `drawtext`, `xfade`, `loudnorm`; `python video/scripts/detect_env.py` lo comprueba). Versión probada: 9.1.
- Python 3.9 o superior (probado en 3.14). Biblioteca estándar basta; Pillow y numpy son opcionales (rótulos de la hoja de contactos y `identity_check.py`).
- Opcionales según el trabajo: Playwright (motion graphics por captura de fotogramas), una voz local o un servicio de síntesis, whisper para transcribir, un servicio de IA si se quiere generar imágenes o clips.

## Instalación

Como plugin de Claude Code: clona el repositorio y cárgalo con `claude --plugin-dir ./video-skill` (verificado en este equipo), o instálalo desde el marketplace donde esté publicado (no verificado).

Por copia, solo la carpeta `video/`:

```bash
# Claude Code, Windows (Git Bash)
cp -r video "$USERPROFILE/.claude/skills/video"
# Claude Code, macOS / Linux
cp -r video "$HOME/.claude/skills/video"
# Codex y otros agentes compatibles, dentro de un proyecto
mkdir -p .agents/skills && cp -r video .agents/skills/video
```

Los scripts se invocan por ruta relativa a la carpeta de la skill, por ejemplo `python scripts/qc_video.py video.mp4`.

## Pruebas

```bash
python video/tests/run_tests.py     # funcional, con material sintético y defectos plantados
python video/tests/check_repo.py    # integridad del repositorio; falla ante .pyc, rutas privadas o guiones largos
```

`run_tests.py` genera con FFmpeg imágenes, clips, tonos y (si el sistema lo permite) voz sintética; ensambla, valida, edita, normaliza y planta defectos que `qc_video.py` y las demás herramientas deben detectar. Incluye una prueba de regresión por cada error corregido en 0.2.0. Las pruebas con una dependencia ausente se omiten con aviso.

## Compatibilidad

| Verificado en este equipo (Windows 11, FFmpeg 9.1 de winget, Python 3.14) | No verificado |
|---|---|
| Las 13 herramientas, `run_tests.py` y `check_repo.py` | macOS (`say`, `h264_videotoolbox`, `brew`, fuente de Arial) |
| `libx264`, AAC, `xfade`, `zoompan`, `drawtext` con `textfile`, `subtitles` con ASS, `loudnorm`, `sidechaincompress`, detectores de congelado, negro y silencio, `ebur128`, `tile`, `setparams` | Linux |
| Voz del sistema vía PowerShell `System.Speech` | FFmpeg 6.x y 7.x: se usa `-/filter_complex` (7.0 en adelante) con respaldo `-filter_complex_script`, `-fps_mode` y `amix normalize` se detectan por capacidad, pero no se ejecutó en esas versiones |
| Hoja de contactos con y sin Pillow | Python 3.9 a 3.13 (solo se comprobó la sintaxis para 3.9) |
| Escape de rutas con espacios, comas, corchetes y apóstrofes | Codex y otros agentes (formato estándar, no ejecutado en ellos) |
| | Aceleración por GPU (NVENC, AMF, VideoToolbox, QSV) |
| | Servicios de IA de imagen, video y voz; ComfyUI y modelos locales; whisper (`--transcribe`) |
| Activación en Claude Code: 10 de 10 consultas que debían activarla y 0 de 10 de las parecidas que no (`claude -p`, Sonnet, `--plugin-dir`; una sola ronda de 20 consultas, un solo entorno) | Activación en otros agentes o con otro conjunto de skills instaladas |
| | Reproducción dentro de PowerPoint u otras aplicaciones |

## Límites

- No verifica lo que requiere ojos y oídos: estética, artefactos sutiles de IA, sincronía labial, pronunciación, equilibrio de la mezcla. `qc_video.py` lo declara en cada informe.
- Los umbrales de sonoridad, subtítulos y congelado/negro/silencio son valores de oficio sin fuente primaria ([P]); pueden dar falsos positivos en material legítimo (diapositiva fija larga, fundido desde negro, pausa de locución, cartel de una palabra). Se ajustan con flags o `--config`.
- Un clip HDR se convierte sin mapeo de tonos (se avisa); el audio de los clips de entrada se descarta (se avisa); solo se analiza la primera pista de audio (se avisa).
- `identity_check.py` es una señal burda: no reconoce personajes, logos ni texto. `cuts_check.py` y `check_compliance.py` indican dónde mirar o escuchar, no dan veredicto estético; la transcripción automática también se equivoca.
- La parte de video generado por IA no se respalda con experiencia propia; los servicios y modelos cambian rápido y la skill no fija nombres. Las cifras [F] de proveedores se tomaron de resúmenes de páginas oficiales y no se recontrolaron una a una.
- Las especificaciones de plataformas distintas de YouTube y varias cifras de oficio están marcadas como pendientes de validar.
- Remotion exige licencia de pago a empresas de más de 3 empleados; la skill ofrece HTML + Playwright + FFmpeg como alternativa.

## Autor

GitHub: [matias00allende](https://github.com/matias00allende)

## Licencia

MIT. Ver [LICENSE](LICENSE).
