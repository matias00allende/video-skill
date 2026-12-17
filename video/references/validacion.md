# Validación

Leyenda: [E] práctica real o prueba ejecutada; [F] fuente externa; [P] pendiente de validar. Regla: un video no está validado hasta ejecutar la comprobación **después del último cambio**.

## 1. Procedimiento (siempre en este orden)

1. `python scripts/probe_video.py video.mp4` - qué es el archivo realmente (no lo que se pidió).
2. `python scripts/qc_video.py video.mp4 --srt subs.srt [--profile web] [--fps 30 --aspect 16:9]` - chequeos automáticos con umbrales.
3. `python scripts/contact_sheet.py video.mp4 --out hoja.png` - mira la hoja (ritmo, cortes, continuidad).
4. `python scripts/frames.py video.mp4 --outdir fr --times ...` - mira a tamaño completo los fotogramas de riesgo: inicio, cada corte, el subtítulo más largo, escenas con texto, el final [E].
5. Corrige en la fuente y repite desde el paso 2 solo lo afectado (máx. tres iteraciones; si persiste, informa).
6. Declara qué no se pudo verificar (sección 6).

Mirar fotogramas reales con `-ss` antes de dar un clip por bueno detectó texto cortado, superposiciones y dominios reales visibles en un video [E].

## 2. Checklist técnico (lo automatiza `qc_video.py`)

| Chequeo | Criterio por defecto | Por qué |
|---|---|---|
| Contenedor y códec | MP4/MOV, H.264 | Compatibilidad |
| `pix_fmt` | `yuv420p`, dimensiones pares | Reproduce en navegadores y móviles; `yuv444p`/`yuvj420p` pueden fallar o verse distinto [E: detectado; efecto de `yuvj420p` [P]] |
| Fps | Constante según la variación real de los tiempos de presentación (no basta comparar dos promedios) y el esperado | Un fotograma perdido cada 250 pasaba la comparación de promedios [E] |
| Resolución y aspecto | Esperados; SAR 1:1 | Sin deformación |
| Duración A/V | Diferencia <= 0,10 s | Audio o video cortado |
| Faststart | `moov` antes de `mdat` | Reproducción mientras descarga |
| Errores de decodificación | `ffmpeg -v error -i f -f null -` sin líneas de error | Archivo corrupto o truncado que igual "existe" [E: probado con un MP4 dañado] |
| Etiquetas de color | Matriz, primarios y transferencia en `bt709`; HDR (PQ/HLG) falla | `-colorspace` solo escribe la matriz en 9.1; usa `setparams` [E] |
| Pistas de audio | Aviso si hay más de una (solo se analiza la primera) | Evita aprobar una pista sin mirar la otra [E] |
| Congelado | Sin tramos >= 2 s (`freezedetect`, ruido -60 dB) | Escena trabada o toma fallida |
| Negro | Sin tramos >= 1 s (`blackdetect`) | Render fallido |
| Silencio | Sin tramos >= 2,5 s a -50 dB (`silencedetect`) | Audio perdido (p. ej. música cortada) [E] |
| Sonoridad | Objetivo del perfil +- tolerancia (`ebur128`) | `web` -16 +-1,5; `streaming` -14; `broadcast` -23 +-0,5 |
| True peak | <= -1 dBTP | Evita distorsión al recodificar |
| Clipping | Pico < -0,1 dB y 0 muestras a 0 dB | Saturación |
| Canales y muestreo | 1-2 canales; 48 kHz | `loudnorm` deja tasas altas [E] |
| Subtítulos | Solapes, CPS, duración, líneas, rango | Legibilidad y sincronía |

Los umbrales son configurables (`--config umbrales.json`, flags). Un umbral se relaja solo si el defecto es intencional (p. ej. una diapositiva animada de 5 s: `--max-freeze 6`) y queda dicho. `--warn freeze,black` baja esos chequeos de fallo a aviso. Un video construido con imágenes fijas largas dispara el congelado: es esperable.

Comprobaciones adicionales con FFmpeg [F: filtros existen en https://ffmpeg.org/ffmpeg-filters.html; uso propuesto [P]]: `cropdetect` (bordes negros accidentales), `signalstats` (niveles de luma, parpadeo por diferencia de luminancia entre fotogramas), `ssim`/`psnr` y VMAF (`libvmaf`, si el build lo incluye) para comparar un re-encode contra su master. Detección de escenas: PySceneDetect (BSD-3-Clause) o `select='gt(scene,0.3)'` [F: https://github.com/Breakthrough/PySceneDetect].

Herramientas adicionales de validación (todas con códigos 0/1/2):

- `scripts/cuts_check.py video.mp4` detecta cortes (`select='gt(scene,x)'`) y marca los que traen un salto brusco de luminancia (por defecto 60 sobre 255) o de nivel de audio (12 dB). Umbrales de oficio [P]; un corte brusco puede ser intencional, así que la lista dice dónde mirar. Los fundidos graduales no cuentan como corte.
- `scripts/check_compliance.py manifest.json video.mp4 [--transcript t.srt | --transcribe]` compara lo planeado con lo ensamblado: duración total, ventana y voz de cada escena y, con transcripción, el texto dicho frente a `narration`/`caption`. Sin transcripción declara "NO VERIFICADO" el texto. La transcripción automática también falla (siglas, cifras, nombres): un marcado manda a escuchar esa escena, no la condena.
- `scripts/identity_check.py` (señal burda de deriva) y `scripts/frames.py`/`contact_sheet.py` para mirar.

## 3. Checklist artístico (requiere ojos)

- Mensaje: ¿se entiende sin sonido? ¿una idea por escena? ¿el cierre pide una sola cosa?
- Legibilidad: texto de tamaño suficiente en el dispositivo destino, contraste, zona segura, subtítulos que no tapan información.
- Fidelidad: lo literal es literal (comandos y código exactos); cifras y nombres coinciden con la fuente; lo ilustrativo está rotulado [E].
- Coherencia visual: una familia de estilos, una tipografía, colores de la marca; sin capas mal ordenadas (iconos sobre títulos, confeti sobre texto) [E].
- Continuidad: personajes, vestuario, color y luz entre planos; sin saltos de eje.
- Ritmo: sin tramos muertos ni cortes que corten una palabra; transiciones coherentes.
- Marca y derechos: logos oficiales correctos, sin marcas ajenas visibles por descuido, sin dominios, nombres o datos reales no autorizados [E].
- Audio: voz nítida sobre la música, sin golpes en los cortes, sin respiraciones o clics. Solo se confirma escuchándolo.

## 4. Artefactos típicos de IA generativa [P: lista de oficio; no hay experiencia propia en video generativo]

Revisa con contact sheet y a 0,25x en tomas con personas o texto:

- Manos y dedos de más, fusionados o torcidos; dientes irregulares; ojos que no miran en la misma dirección.
- **Morphing:** objetos que cambian de forma, aparecen o desaparecen; ropa que muta.
- **Texto y logos deformados** o inventados; marcas de agua o firmas del servicio.
- **Deriva de identidad** entre tomas o dentro de una toma larga.
- Fondo que cambia entre cortes; parpadeo de textura o de iluminación entre fotogramas.
- Física imposible; movimiento de cámara incoherente con la escena.
- Voz sintética: ritmo uniforme, pronunciación de cifras o siglas, respiraciones ausentes, cortes entre frases.
- Audio generado con "habla" ininteligible o música que se corta al final.

## 5. Cómo inspeccionar fotogramas con eficiencia

- Una hoja de contactos de 12 a 24 celdas da el ritmo y los cortes; los problemas finos exigen fotogramas a tamaño completo.
- Escoge tiempos: primer y último segundo; ±0,2 s de cada corte; el subtítulo más largo; escenas con texto, rostros o manos; los tramos que `qc_video.py` señale.
- Compara contra el storyboard o los stills aprobados.
- Si delegas la revisión a un agente, acota el alcance (máximo 1 o 2 fotogramas por revisión): uno colapsó con demasiadas capturas y otro informó "sin solapamiento" cuando sí había uno; verifica su informe [E].
- `scripts/identity_check.py` ayuda a encontrar fotogramas sospechosos entre muchos; no aprueba nada por sí solo.

## 6. Lo que no se puede verificar sin ojos u oídos humanos

Estética, gusto, claridad del mensaje, tono, legibilidad real en el dispositivo destino, artefactos sutiles de IA, sincronía labial y de efectos, naturalidad y pronunciación de la voz, equilibrio voz/música, exactitud del contenido y de las traducciones. Cómo declararlo:

> Verificado: formato, duración, fps, sonoridad y true peak, silencios, congelados, negros, subtítulos (salida de `qc_video.py`, fecha). Revisados a ojo: fotogramas en t = ... No verificado: audio a oído, sincronía de la voz, traducción por hablante nativo, estética final.

El audio de varios videos se validó solo con medidores y así se documentó repetidamente; esa honestidad evita falsas garantías [E].

## 7. Reglas de corrección autónoma

- Corrige en la fuente (manifiesto, escena, guion), no con parches sobre el archivo final.
- Una causa por iteración; guarda el estado anterior con sufijo de versión.
- Tras cualquier cambio de frase de la voz, regenera audio, duraciones, subtítulos y mezcla; revisa que `duration_av` y `subtitles` sigan en verde.
- No bajes un umbral para que "pase". Si hay que relajarlo, explícalo.
- Si dos iteraciones no resuelven un defecto de IA (identidad, manos, texto), cambia de camino (imagen aprobada + animación determinista, o composición) en vez de insistir con el prompt.

## 8. Prueba de activación de la skill (procedimiento; no se ejecutó en esta versión)

Mide si el modelo la invoca cuando corresponde y solo entonces:

1. Escribe 20 consultas realistas: 10 que deben activarla (crear un video desde un guion, montar clips con voz, subtitular, normalizar audio, validar un MP4, reencuadrar a 9:16, producir un clip con IA, escribir un storyboard, mezclar música con voz, exportar para web) y 10 "casi aciertos" que no (transcribir un audio a texto sin más, hacer una presentación PPTX, editar una foto, escribir un guion de teatro, convertir un PDF, grabar un podcast sin video, explicar qué es H.264, comprar una cámara, subir un video a una plataforma, resumir una película).
2. Ejecuta cada una en una sesión limpia (con `skill-creator` y su evaluación de descripciones si está disponible, o a mano) y registra si se cargó la skill.
3. Tasa de activación = activadas correctas / 10; tasa de falsos positivos = activadas incorrectas / 10. Si algún grupo falla, ajusta la `description` (disparadores y contradisparadores), mantén el límite de 1000 bytes y repite.
4. Guarda el resultado con fecha, modelo y versión de la skill. Sin esa medición, declara "activación no medida".
