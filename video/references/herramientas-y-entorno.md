# Herramientas y entorno

Leyenda: [E] práctica real o prueba ejecutada; [F] fuente externa (URL, consultada 2026-12-15); [P] pendiente de validar. Versiones y licencias cambian: recomprueba antes de fijarlas. Antes de instalar algo, confirma con un comando de solo lectura (`pip index versions <paquete>`, `npm view <paquete>`) que el nombre exacto existe en el registro oficial.

## 1. Primero detecta, luego elige

`python scripts/detect_env.py [--json]` informa: versión de FFmpeg y si trae `libx264`, `aac`, `subtitles`, `drawtext`, `xfade`, `loudnorm`, `rubberband`, `libvmaf`; módulos de Python (Pillow, numpy, playwright, whisper...); binarios (node, yt-dlp, piper, say, powershell); voces locales. No asumas GPU ni aceleración por hardware: sin GPU NVIDIA, whisper y los modelos corren en CPU y NVENC no sirve [E]. Distingue lo que la IA hace de forma nativa (escribir guion, storyboard, manifiesto, ASS/SRT, scripts) de lo que requiere una herramienta (renderizar, codificar, medir, sintetizar voz, generar imágenes o video).

## 2. Matriz de herramientas

| Herramienta | Para qué | Licencia | Mantenimiento (2026-12-15) | Instalación | Veredicto |
|---|---|---|---|---|---|
| FFmpeg 9.1 (CLI) | Todo el montaje, mezcla, encode, análisis | GPL-3.0-or-later según build (LGPL posible según opciones) [F: https://formulae.brew.sh/api/formula/ffmpeg.json] | 9.1 publicada 2026-11-20 [F: https://ffmpeg.org/download.html] | Windows: `winget install Gyan.FFmpeg` [E] (o builds de gyan.dev/BtbN [F]); macOS: `brew install ffmpeg` (incluye x264/x265) [F]; Linux: gestor de paquetes [P] | Usar. Base de la skill |
| Python 3.9+ | Scripts de la skill | PSF | - | python.org o gestor del sistema | Usar |
| Pillow, numpy | Rótulos de hoja de contactos, `identity_check.py` | HPND / BSD [P] | Activos [P] | `pip install --user Pillow numpy` [E] | Opcionales |
| HTML + Playwright + FFmpeg | Motion graphics deterministas | Playwright Apache-2.0 [P] | Activo [P] | `pip install playwright` y `playwright install chromium` [P] | Usar; sin licencia especial |
| Remotion | Motion graphics en React/TypeScript | **Licencia propia: gratis para individuos, empresas de hasta 3 empleados, sin fines de lucro y evaluación; empresas de más de 3 empleados requieren licencia de pago** [F: https://github.com/remotion-dev/remotion/blob/main/LICENSE.md] | Muy activo (v4.0.550, 2026-12-14) [F: https://github.com/remotion-dev/remotion/releases] | Node + `npm`; fija versión exacta [E] | Usar solo si el usuario acepta la licencia; si no, HTML + Playwright |
| MoviePy 2.x | Scripts simples | MIT [P] | v2.2.1, 2025-05-21 [F: https://github.com/Zulko/moviepy/releases] | `pip install moviepy` | Alternativa; la 2.x rompió la API de 1.x [P] |
| Manim Community | Animación matemática | MIT [P] | v0.22.1, 2026-10-27 [F: https://github.com/ManimCommunity/manim/releases] | `pip install manim` | Solo para animación matemática/técnica |
| Motion Canvas | Animación programática | MIT [P] | Última versión 2024-12-14 [F: https://github.com/motion-canvas/motion-canvas/releases] | npm | Descartar para trabajo nuevo (riesgo de abandono) |
| Editly | Edición declarativa sobre FFmpeg | MIT [P] | Solo release candidate (2025-01-19) [F: https://github.com/mifi/editly/releases] | npm | Alternativa con cautela |
| PyAV | Leer fotogramas desde Python | BSD-3-Clause [P] | v19.1.0, 2026-12-12 [F: https://github.com/PyAV-Org/PyAV/releases] | `pip install av` | Opcional |
| OpenCV | Análisis (SSIM, template matching) | Apache-2.0 [P] | Activo [P] | `pip install opencv-python` | Opcional; no para componer |
| PySceneDetect | Detección de escenas | BSD-3-Clause [F: https://github.com/Breakthrough/PySceneDetect] | v0.7.4 (2026-12-05) [F] | `pip install scenedetect` | Opcional |
| Blender | Animación 3D por script | GPL | Activo [P] | blender.org | Costoso y arriesgado para personajes; probar una pose antes [E] |
| faster-whisper / whisper | Transcripción local | MIT [P] | faster-whisper v1.2.1; openai-whisper v20250625 [F: https://github.com/SYSTRAN/faster-whisper/releases, https://github.com/openai/whisper/releases] | `pip install faster-whisper` o `openai-whisper` | Usar para subtítulos y alineación |
| whisperX | Tiempos por palabra y diarización | BSD [P] | v3.8.6 (2026-05-25) [F: https://github.com/m-bain/whisperX/releases] | pip | Opcional |
| yt-dlp | Descargar medios (solo con derecho) | Unlicense [P] | Activo [P] | `pip install yt-dlp` | Solo material propio o con permiso |
| TTS del sistema (SAPI, `say`) | Voz de borrador | del sistema | - | ya instalados | Pruebas y borradores [E] |
| Kokoro | TTS local | Apache-2.0 [F: https://github.com/hexgrad/kokoro] | [P] | `pip install kokoro` + modelo | Opción local |
| Piper | TTS local offline | GPL (repo vigente) [F: https://github.com/OHF-Voice/piper1-gpl/releases] | v1.9.2, 2026-12-15 [F] | ruedas por plataforma | Opción local |
| Coqui TTS (fork Idiap) | TTS local | Código MPL-2.0; modelo XTTS con licencia CPML restrictiva [F: https://github.com/idiap/coqui-ai-TTS] | Fork mantenido | pip | Leer CPML antes de uso comercial |
| edge-tts | TTS en línea no oficial | GPL-3.0 [F: https://github.com/rany2/edge-tts] | Fallas documentadas | pip | **Descartar para entregables** |
| Amazon Polly | TTS en la nube | Servicio de pago [F: https://aws.amazon.com/polly/pricing/] | Servicio | cuenta AWS | Opción si ya hay cuenta; revisar términos [P] |
| ComfyUI | Flujos locales de imagen/video con IA | GPL-3.0 [F: https://github.com/Comfy-Org/ComfyUI] | v0.49.0 (2026-12-15) [F] | Escritorio para Windows (GPU NVIDIA o AMD) y macOS 13+ Apple Silicon [F: https://docs.comfy.org/installation/desktop/windows] | Solo con GPU adecuada |
| Modelos de video abiertos | Texto/imagen a video local | Varía: Apache-2.0, licencias propias o con restricciones [F: repos de cada modelo] | Cambia rápido | por modelo | Lee la licencia del modelo vigente [P] |
| Servicios de video IA en la nube | Clips generados | Comerciales | Panorama volátil; varios cerrados en 2026 [F: `generacion-ia.md`] | cuenta del servicio | Ver `generacion-ia.md`; no fijar nombres |
| Shotstack y similares | Edición como servicio | Comercial | [P] | API | Descartar por defecto (costo, datos en la nube) |
| Clipchamp u otros editores de escritorio | Edición manual | Propietaria | - | - | Válidos para el usuario; no automatizables desde la skill [E] |

Cuidado con skills y repositorios de terceros para video (instalables por `npx`/`git`): su contenido no se auditó. Antes de instalar o copiar cualquiera, revisa procedencia, fija el commit, revisa permisos y telemetría [P: existen repositorios de terceros con licencia MIT, no revisados].

## 3. Instalación por sistema

**Windows 11** (verificado): `winget install Gyan.FFmpeg`; abrir una terminal nueva y comprobar `ffmpeg -version` y `ffprobe -version` [E]. Python desde python.org o la tienda; `pip install --user Pillow numpy` [E]. Voz del sistema: PowerShell + `System.Speech` [E].

**macOS** (no ejecutado en este equipo): `brew install ffmpeg` [F]; voz `say`; encoders `h264_videotoolbox`/`hevc_videotoolbox` existen en builds de macOS [P]. Etiqueta HEVC para Apple con `-tag:v hvc1` [P].

**Linux** [P]: `apt install ffmpeg` o equivalente; verifica que el build traiga `libx264`, `libass` y `libfreetype` con `detect_env.py`.

**Tras migrar de equipo**, comprueba ejecutando (no asumas) que `ffmpeg`, `ffprobe`, `whisper` y `yt-dlp` existen [E].

## 4. Remotion: advertencia de licencia y alternativa

Antes de proponerlo, pregunta cuántas personas tiene la organización y si es uso comercial. Si supera 3 empleados, necesita licencia de pago [F]. Alternativa sin licencia especial: página HTML con reloj controlado (`window.setTime(t)`), Playwright captura PNG por fotograma, FFmpeg los une [E: ver `montaje-y-posproduccion.md`]. Riesgos del enfoque: lento, depende de las fuentes instaladas, animaciones CSS no deterministas si no se controlan.

## 5. Rutas y sincronización

- Windows: rutas largas hacen fallar a herramientas basadas en Node/Chromium; trabaja en una ruta corta y copia el resultado [E].
- No instales dependencias de Node dentro de carpetas sincronizadas con la nube [E].
- Cada herramienta nueva se prueba con un clip de 2 s antes de usarla en un proyecto largo.

## 6. Versiones probadas

Probado: FFmpeg 9.1 (build de gyan.dev) y Python 3.14 en Windows 11. **No probado:** FFmpeg 6.x y 7.x (la skill usa `-/filter_complex`, disponible desde la 7.0 según el registro de cambios, con respaldo `-filter_complex_script`; `amix normalize=0` y `-fps_mode` se detectan por capacidad), Python 3.9 a 3.13 (solo se comprobó la sintaxis para 3.9), macOS y Linux. `detect_env.py` informa versión y capacidades y avisa si FFmpeg es anterior a 7.

## 7. Delegación

Subagentes para tareas mecánicas (listar, ejecutar scripts, extraer fotogramas): delega solo si el costo de delegar más verificar es menor que hacerlo directo; verifica contra una fuente de verdad (listado en disco, ffprobe, conteo esperado) [E].
