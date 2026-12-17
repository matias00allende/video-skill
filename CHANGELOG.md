# Changelog

## 0.2.0 - 2026-12-16

Ronda de correcciones tras una revisión independiente y una prueba de uso por otra IA.

Corregido (cada punto tiene prueba de regresión en `tests/run_tests.py`):
- stdin de ffmpeg sin aislar: una `q` por la entrada estándar truncaba el render con código 0. Ahora `stdin=DEVNULL` y `-nostdin`.
- `qc_video.py` aprobaba archivos con errores de decodificación; ahora falla (`decode_errors`).
- Etiquetas BT.709 incompletas en FFmpeg 9.1 (solo se escribía la matriz): se añade `setparams` y `qc_video.py` exige matriz, primarios y transferencia en `bt709`; HDR (PQ/HLG) falla.
- `make_video.py`: la salida no escapa de la carpeta del manifiesto, rutas absolutas o con `..` requieren `--allow-outside`, no se sobrescribe sin `--overwrite`, `--preview` escribe `<nombre>_preview.mp4`, escritura a `.partial` con renombrado final, avance por stderr y `--timeout`.
- `defaults.duration` se respeta; con audio, duración = max(declarada, transición + audio + pausa) con aviso; las locuciones consecutivas ya no se solapan.
- Detección de versión de FFmpeg por capacidad (`-fps_mode`, `amix normalize`); los builds `N-...` de git se tratan como recientes.
- SRT con separador de solo espacios, `distribute` con `--start` inválido, VTT sin horas, clips de menos de 0,4 s, fps variable sutil (se mide la variación real de los tiempos), SAR anamórfico, rotación y HDR, varias pistas de audio, `normalize_lufs` sin audio, entradas mal formadas (código 2 en lugar de traceback), `--dry-run` sin `output.file`.
- Salida en UTF-8 con reemplazo de caracteres (evita fallos por cp1252); `.gitignore` y sin `__pycache__`/`.pyc` en el repositorio.

Agregado:
- `srt_tools.py from-manifest` (subtítulos con los tiempos reales de cada escena) y `to-ass` (letra y margen escalados a la resolución, 16:9 y 9:16).
- `edit_video.py` (recortar y cambiar la velocidad de un tramo con audio, con verificación de duración y remapeo de SRT), `tts_local.py` (voz del sistema), `cuts_check.py` (cortes bruscos), `check_compliance.py` (cumplimiento del guion), `tests/check_repo.py`.
- Referencias `direccion-artistica.md` y `camara-y-composicion.md`; procedimiento de prueba de activación; versiones probadas declaradas.
- Correcciones de información: recetas con `setparams`, `-vsync`/`-fps_mode`, URL de C2PA y marcas [E]/[P] revisadas.

No corregido (ver README, Límites): FFmpeg 6.x y 7.x, Python 3.9 a 3.13, macOS y Linux sin ejecutar; HDR sin mapeo de tonos; cifras [F] sin recontrol completo; umbrales de oficio [P].

## 0.1.0 - 2026-12-16

Primera versión.

- Skill `video`: criterio de preproducción, producción, posproducción y validación; pregunta previa "literal o conceptual" y presupuesto de tiempo como contrato.
- Diez referencias (preproducción, generación con IA, consistencia, audio y subtítulos, montaje, formatos y entrega, validación, seguridad y derechos, herramientas y entorno, lecciones), con marcas [E]/[F]/[P] por afirmación.
- Scripts en Python 3.9+ que solo requieren FFmpeg/ffprobe y la biblioteca estándar: `detect_env.py`, `probe_video.py`, `qc_video.py`, `make_video.py`, `normalize_audio.py`, `srt_tools.py`, `frames.py`, `contact_sheet.py`, `identity_check.py`.
- Pruebas automatizadas con material sintético (`video/tests/run_tests.py`) con defectos plantados que `qc_video.py` debe detectar.
- Verificado en Windows 11 con FFmpeg 9.1. No ejecutado en macOS ni Linux; sin pruebas de servicios de IA ni de GPU.
