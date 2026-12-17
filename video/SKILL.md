---
name: video
description: >-
  Invocar ANTES de crear, editar, montar, validar o exportar un video: guion y storyboard, motion
  graphics, grabación de pantalla, voz en off, música, subtítulos, mezcla y normalización de
  audio, montaje con ffmpeg, formatos 16:9, 9:16 y 1:1, clips o imágenes con IA generativa y
  control de calidad del archivo final. Disparadores: "haz un video", "corta/une/acelera este
  mp4", "subtítulos", "voz en off", "LUFS", "ffmpeg", "motion graphic", "reel", "el audio va
  desfasado", "exporta para YouTube o TikTok". No usar solo para transcribir audio a texto, ni
  para presentaciones PPTX.
license: MIT
compatibility: Requiere FFmpeg y ffprobe en PATH y Python 3.9 o superior. Pillow y numpy son opcionales (hoja de contactos con rótulos y control de identidad). Sin red salvo que se pida un servicio de IA. Probado solo en Windows 11 con FFmpeg 9.1 y Python 3.14; FFmpeg 6 y 7, Python 3.9 a 3.13, macOS y Linux no se ejecutaron.
---

# Video

Reúne criterio y herramientas para hacer video; no ordena hacerlo. Aplica cuando la tarea toca el formato: planear, producir, editar, entregar o validar. Si solo hay que pasar audio a texto, usa la herramienta de transcripción y no esta skill.

## Preguntas que conviene hacer antes de producir

Pregunta solo lo que falte; no repitas lo ya dicho.

1. Propósito y decisión que debe provocar el video; audiencia y dónde se reproduce (sala, web, móvil, redes, dentro de una presentación).
2. Duración tope y presupuesto de tiempo (abajo). Formato: 16:9, 9:16 o 1:1.
3. Voz y subtítulos: idioma, voz humana o sintética, quién autoriza voces e imágenes de personas.
4. Material disponible y derechos: logos, fotos, música, tipografías, capturas.
5. **Literal o conceptual**, sobre todo si el tema es un procedimiento técnico: ¿se muestra lo real (terminal, código, pantalla, comandos exactos) o una explicación abstracta con diagramas? Con un procedimiento ejecutable, lo habitual es literal para lo ejecutable y diagrama solo para lo que no es pantalla. Rehacer un video entero por esta duda costó más que preguntarla [E].

## Presupuesto de tiempo como contrato

Fijar un tope por tramo antes de grabar o generar ayuda a no rehacer. Una voz sintética en español dio unas 2,3 palabras por segundo en un caso medido [E, ejemplo de una voz]: cuenta palabras, pero mide la duración real con ffprobe. El montaje acelera o frena un clip hasta unos 15-18 % sin que se note en lo observado [E]; más allá conviene recortar o reescribir. Cada frase nueva cambia la duración: lee las duraciones de los audios con ffprobe en vez de escribirlas a mano [E]. Guarda las variantes con sufijo (`_corto`) en lugar de sobrescribir.

## Cómo elegir el camino

| Necesidad | Camino | Cuándo evitarlo |
|---|---|---|
| Explicación técnica, cifras, interfaz | Motion graphic determinista (HTML + Playwright o Remotion) o `make_video.py` con imágenes | Si se quieren actores o paisajes reales |
| Mostrar un sistema real | Grabación de pantalla reproducible (datos ficticios, API simulada) | Con datos reales o la sesión de una persona |
| Material ya existente | Edición con ffmpeg (`edit_video.py`: recortar, velocidad de un tramo con audio) | Si hay que cambiar el contenido y no el formato |
| Ilustración o personaje | Imágenes con IA + composición propia de logos | Si exige exactitud de marca o texto dentro de la imagen |
| Plano generado (clip) | Video con IA generativa, como recurso corto | Texto legible, cifras, logos, manos en primer plano, continuidad entre planos |

Lo determinista se repite, se corrige por partes y se versiona. El video generativo no es determinista, es caro de corregir y su panorama cambia (varios servicios se cerraron en 2026): no fijes nombres de modelo; descubre qué hay, regístralo con versión y seed y valida cada clip (`references/generacion-ia.md`).

## Bucle de trabajo

1. **Entorno:** `python scripts/detect_env.py` (ffmpeg, versión, filtros, Pillow, voces locales). No asumas GPU.
2. **Preproducción:** propósito, guion con tiempos, storyboard, plan técnico y manifiesto. Para crear de cero, lee `references/preproduccion.md` y `references/direccion-artistica.md`; conviene mostrar el guion antes de producir.
3. **Producción en proxy:** fotogramas sueltos (`scripts/frames.py`) y una versión rápida (`make_video.py --preview`); mirar los cortes antes del render completo [E]. Voz de borrador: `scripts/tts_local.py`.
4. **Posproducción:** `make_video.py`, `normalize_audio.py`, subtítulos con `srt_tools.py` (`from-manifest`, `to-ass`), ediciones con `edit_video.py`.
5. **Validación:** `qc_video.py video.mp4 --srt subs.srt`, `cuts_check.py`, `check_compliance.py` y mirar fotogramas reales (`contact_sheet.py`, `frames.py`).
6. **Entrega:** parámetros según destino (`references/formatos-y-entrega.md`).

## Invariantes y criterios por defecto

Invariantes de seguridad e integridad (no se relajan sin decirlo):
- No sobrescribir fuentes ni lo aprobado; hash (SHA-256) de lo aprobado [E]. `make_video.py` tampoco reemplaza una salida existente sin `--overwrite` ni escribe fuera de la carpeta del manifiesto sin `--allow-outside`.
- Texto no confiable nunca va dentro de un filtergraph: `drawtext` con `textfile` y `expansion=none`, subtítulos por archivo, ffmpeg con lista de argumentos y sin stdin (`references/seguridad-y-derechos.md`).
- Nada se da por bueno sin ejecutar la comprobación después del último cambio; un archivo que existe no es un archivo correcto.
- Sin datos reales de infraestructura, personas, menores ni voces ajenas sin autorización escrita; datos ficticios o dominios reservados [E].
- Logos oficiales: se componen, no se generan (`references/consistencia.md`). Contenido sintético: etiquetarlo y no quitar marcas de procedencia.
- Rotular lo ilustrativo dentro del video ("Simulación con datos ficticios") [E].

Criterios por defecto (se pueden cambiar con razón): manifiesto de escenas con modelo, versión, seed y prompt (`<salida>.build.json`); trabajar en proxies; preferir lo determinista; una familia visual por pieza.

## Validar y corregir sin ayuda

Tras cada render, `qc_video.py` (0 correcto, 1 hallazgos, 2 uso inválido; `--json` para leerlo en máquina). Si un chequeo falla: leer el detalle (tiempo y causa), corregir en la fuente y no sobre el archivo final, cambiar una cosa a la vez y repetir lo afectado. Tres iteraciones es una pauta práctica, no una ley: si persiste, informar qué falló y qué se probó. Un umbral solo se relaja (`--warn`, `--max-freeze`) cuando el defecto es intencional y queda dicho.

**Lo que ninguna herramienta de esta skill verifica** y debe declararse: estética y legibilidad reales, artefactos sutiles de IA, sincronía labial, pronunciación, exactitud del contenido y cómo suena la mezcla. Si nadie escuchó el audio, decir "verificado solo con medidores" [E].

## Referencias (cargar lo necesario)

- `references/preproduccion.md` - propósito, guion, storyboard, plan técnico, delegar.
- `references/direccion-artistica.md` - estilo, paleta, familias visuales, legibilidad.
- `references/camara-y-composicion.md` - planos, movimientos, composición, continuidad, ritmo.
- `references/generacion-ia.md` - imágenes y video con IA, manifiesto, qué verificar.
- `references/consistencia.md` - personajes, objetos, marcas y logos, croma, hashes.
- `references/audio-y-subtitulos.md` - voz, música, mezcla, loudness, SRT/VTT/ASS, 9:16.
- `references/montaje-y-posproduccion.md` - esquema del manifiesto, recetas ffmpeg probadas.
- `references/formatos-y-entrega.md` - resolución, fps, códecs, plataformas.
- `references/validacion.md` - checklist técnico y artístico, artefactos de IA, prueba de activación.
- `references/seguridad-y-derechos.md` - consentimiento, etiquetado, licencias, inyección.
- `references/herramientas-y-entorno.md` - matriz de herramientas, versiones probadas, licencias.
- `references/lecciones.md` - errores y aprendizajes con su motivo.

Marcas: [E] respaldado por práctica real o por una prueba ejecutada (`tests/run_tests.py`); [F] fuente externa con URL y fecha; [P] pendiente de validar.

## Scripts (Python 3.9+, solo ffmpeg/ffprobe y biblioteca estándar)

`detect_env.py`, `probe_video.py`, `qc_video.py`, `make_video.py`, `edit_video.py`, `normalize_audio.py`, `srt_tools.py`, `tts_local.py`, `frames.py`, `contact_sheet.py`, `cuts_check.py`, `check_compliance.py`, `identity_check.py` (señal burda). Todos aceptan `--help`. Pruebas: `python tests/run_tests.py` y `python tests/check_repo.py`.
