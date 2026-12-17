# Audio y subtítulos

Leyenda: [E] práctica real o prueba ejecutada (`tests/run_tests.py`); [F] fuente externa (URL, 2026-12-15); [P] pendiente de validar.

## 1. Voz en off

**Opciones**

| Opción | Dato | Marca |
|---|---|---|
| Voz del sistema (Windows `System.Speech`, macOS `say`) | Sin instalación ni red; calidad limitada. Sirve para pruebas y borradores. | [E] |
| Servicio en la nube de síntesis (p. ej. Amazon Polly) | Precios por millón de caracteres: Standard 4, Neural 16, Generative 30, Long-form 100 USD; capa gratuita Standard 5 M/mes | [F: https://aws.amazon.com/polly/pricing/] |
| TTS local Kokoro (Apache-2.0; español, inglés y otros) | Ligero; requiere instalar `kokoro` y el modelo | [F: https://github.com/hexgrad/kokoro] |
| TTS local Piper | Voces offline para Windows, macOS y Linux; el repo vigente tiene licencia GPL (revisar si se empaqueta) | [F: https://github.com/OHF-Voice/piper1-gpl/releases] |
| `edge-tts` | Biblioteca no oficial sobre un servicio en línea de un navegador; sin clave, con fallas documentadas (`NoAudioReceived`), GPL-3.0. **Descartar para entregables**; si se usa, declarar que no es oficial y que puede dejar de funcionar | [F: https://github.com/rany2/edge-tts] |
| ElevenLabs u otro servicio de clonación | Plan gratuito solo no comercial; otorga licencia amplia sobre las grabaciones subidas. Clonar solo voces propias o con consentimiento escrito | [F: https://elevenlabs.io/terms-of-use] |

Límites reales [E]: un servicio de síntesis generativa no ofrecía el acento regional buscado ni una voz adolescente en español; se probaron varias variantes para una voz de personaje y la elegida fue una voz masculina con `rubberband=pitch=1.12:tempo=1.06:formant=shifted` (requiere el filtro `rubberband` en el build de FFmpeg; comprueba con `detect_env.py`).

**Receta de voz local del sistema** (sin red ni instalación) [E: Windows, probado]: `python scripts/tts_local.py --list-voices` y `python scripts/tts_local.py guion.txt --outdir voz [--voice "Nombre exacto"] [--rate 0]` escribe `voz01.wav`, `voz02.wav`... (una línea del guion = una locución, UTF-8). Usa `System.Speech` (SAPI) por PowerShell con el texto y las rutas pasados por archivo y variables de entorno, nunca dentro del comando. Las voces dependen del equipo (aquí solo es-ES y en-US, es decir sin acento latinoamericano); la salida nativa es WAV 22.050 Hz mono y el script la remuestrea a 48 kHz. En macOS usa `say` (implementado, **no ejecutado** en este equipo). Alternativas abiertas, no instaladas ni probadas aquí: Piper y Kokoro ([F] en la tabla), otros TTS locales [P]. Es voz de borrador: rotula como sintética toda voz que pueda confundirse con una persona.

**Prácticas**

- **Caché por hash del texto** (y de la voz y parámetros): no resintetices lo que no cambió; respalda el audio anterior al cambiar una frase [E].
- **Diccionario de pronunciación**: cifras y siglas se sustituyen por su lectura en el texto enviado a la voz ("2.151" como palabras), dejando intacto el texto del subtítulo [E].
- **Ritmo:** una voz y un material medidos dieron unas 2,3 palabras por segundo en español [E: ejemplo de una voz, no regla]. Mide la duración real con ffprobe y úsala para fijar la duración de cada escena (`make_video.py` lo hace: duración = audio + `audio_pad`).
- Genera un archivo por frase o por parte para poder rehacer una sola; recorta silencios de cabeza y cola (`silenceremove`) si hace falta.
- Frecuencia de muestreo: sintetiza a 24 kHz o más; el montaje final queda a 48 kHz.

## 2. Música y efectos

- **Sintetizada propia** (sin licencia de terceros): pad, pluck, bajo, percusión y reverberación por convolución con un impulso de ruido, escritos con numpy; efectos como whoosh, ticks y pulso. Sirve para fondos de motion graphics [E].
- **De terceros:** guarda por cada pista licencia, autor, URL y fecha de descarga. La licencia de un sitio de recursos gratuitos permite uso comercial y modificación pero prohíbe redistribuir el archivo tal cual y ciertos usos engañosos [F: https://pixabay.com/service/license-summary/]. Términos de otras bibliotecas: [P], léelos.
- **Música generada por IA:** términos y derechos de autor sin verificar en esta skill [P]; no la uses en entregas comerciales sin leer los términos del servicio.
- Música sin voz bajo narración: volumen base 10-20 % de la voz y ducking (sección 4).

## 3. Mezcla

Orden: voz limpia -> música a nivel base -> ducking -> suma -> normalización final.

- Voz: paso alto a 70 Hz y normaliza antes de sumar [E].
- Suma de pistas con `amix=...:normalize=0`: por defecto `amix` escala cada entrada según el número de pistas; la opción `normalize=0` (existe en versiones recientes) lo desactiva y tú controlas las ganancias [F: https://ffmpeg.org/ffmpeg-filters.html; probado en FFmpeg 9.1].
- Pico de la mezcla antes de normalizar: deja margen (por ejemplo pico a 0,89 de escala completa) [E].
- Estéreo salvo que el destino pida mono. Un mono pasado a estéreo baja 3 dB por canal: considéralo al medir.

## 4. Ducking (música baja cuando habla la voz)

Con `sidechaincompress` (la voz es la cadena lateral; no reutilices una misma etiqueta dos veces: divide con `asplit`) [E: probado en `make_video.py` y en `tests/run_tests.py`]:

```
ffmpeg -i video.mp4 -i voz.wav -i musica.wav -filter_complex \
 "[1:a]apad=whole_dur=60,asplit=2[v1][v2];\
  [2:a]volume=0.3,atrim=0:60[m];\
  [m][v2]sidechaincompress=threshold=0.03:ratio=10:attack=20:release=500[d];\
  [v1][d]amix=inputs=2:normalize=0:duration=longest[a]" \
 -map 0:v -map "[a]" -c:v copy -c:a aac -ar 48000 -t 60 salida.mp4
```

Pon `apad=whole_dur=<duración>` en la voz: si la voz termina antes, la cadena lateral termina y la música se corta (fallo real detectado por `qc_video.py`: silencio de 4,9 s) [E]. Reducción de música bajo voz típica de 12 a 18 dB [P]; también existe el ducking por envolvente calculada (atenuar 62 % según la envolvente de la voz) [E].

## 5. Sonoridad (loudness)

- Norma de radiodifusión EBU R128: -23 LUFS integrado, tolerancia +-0,5 LU, true peak máximo -1 dBTP (edición v5.0, noviembre 2023) [F: https://tech.ebu.ch/publications/r128].
- Plataformas en línea: referencias habituales -14 LUFS (música/streaming) y -16 LUFS (voz, móvil). No se confirmaron contra la documentación de cada plataforma [P]: confirma el destino.
- Valor usado en práctica para web: `loudnorm=I=-16:TP=-1.5:LRA=11` [E].

`scripts/normalize_audio.py` hace las dos pasadas (mide, aplica con `linear=true`, fija `-ar 48000`, vuelve a medir) y copia el video sin recodificar [E: probado]:

```
python scripts/normalize_audio.py entrada.mp4 salida.mp4 --target -16 --tp -1.5
```

Comandos equivalentes: pasada 1 `-af loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json -f null -`; pasada 2 con `measured_I`, `measured_TP`, `measured_LRA`, `measured_thresh`, `offset` y `linear=true`. **`loudnorm` deja la salida a una frecuencia alta (se observaron 96 kHz y 192 kHz): agrega siempre `-ar 48000` después** [E: probado, verificado con ffprobe].

## 6. Subtítulos: formatos y criterio

| Formato | Uso | Nota |
|---|---|---|
| SRT | Universal, accesibilidad, edición | Texto plano, sin estilos |
| WebVTT | Web (`<track>`) | Estilos limitados |
| ASS/SSA | Quemado con estilo (libass) | Convertir desde SRT con ffmpeg |

Para accesibilidad entrega además un SRT o VTT aparte; los subtítulos de audio pregrabado en medios sincronizados son criterio de nivel A en WCAG 2.2 (1.2.2) y deben incluir diálogo, identificación de hablante y sonidos relevantes [F: https://www.w3.org/WAI/WCAG22/Understanding/captions-prerecorded.html].

Pautas de legibilidad (guía de oficio, sin fuente primaria consultada) [P]: máximo 2 líneas, 35 a 42 caracteres por línea, 15 a 20 caracteres por segundo, duración entre 1 y 6-7 s. Son valores por defecto, no normas: un cartel de una palabra puede durar menos de 1 s con razón. `srt_tools.py validate` y `qc_video.py --srt` las aplican con umbrales configurables (`--max-cps`, `--min-dur`, `--max-dur`, `--max-lines`, `--max-cpl`).

**Reparto de tiempos** [E]: proporcional a los caracteres de cada frase y afinado con las pausas reales de la voz (`silencedetect`). Parte las frases largas en la coma, nunca en el punto decimal ("2.151" no se parte). Para un primer borrador: `python scripts/srt_tools.py distribute guion.txt --duration 60 --out subs.srt` (una línea de texto = un subtítulo).

**Quemados** [E: probado en `make_video.py` y `tests/run_tests.py`]:

```
python scripts/srt_tools.py to-ass subs.srt subs.ass --width 1080 --height 1920   # ASS a la resolución real
ffmpeg -i video.mp4 -vf "subtitles=subs.ass" -c:a copy salida.mp4                 # con ruta relativa y cwd controlado
```

`to-ass` escribe el ASS con `PlayResX/Y` iguales a la resolución del video, así `FontSize` y `MarginV` están en píxeles reales (la conversión directa con ffmpeg usa una escala de 288 líneas de alto: un `FontSize=9` pensado para 16:9 queda enorme en 1920 px de alto y `MarginV=90` es el 31 % del alto). Valores por defecto: letra 3,5 % del lado menor y margen inferior 5 % del alto en horizontal o 14 % en vertical:

| Salida | Letra | Margen inferior |
|---|---|---|
| 1920x1080 (16:9) | 38 px | 54 px |
| 1080x1920 (9:16) | 38 px | 269 px (libra la interfaz de la plataforma; el 14 % es un criterio de oficio [P]) |

Ajusta con `--size-pct` y `--margin-pct`; `BorderStyle=3` dibuja una caja semitransparente. Mira siempre un fotograma del resultado en la resolución de entrega. Pasa el archivo con ruta relativa y `cwd` controlado, o escapa con `esc_filter_value` de `scripts/_common.py` (probado con espacios, comas, corchetes y apóstrofes). En Windows evita rutas con `C:` sin escapar en el filtro.

**Incrustados (no quemados):** `-i subs.srt -map 0 -map 1 -c copy -c:s mov_text -metadata:s:s:0 language=spa` (MP4) [E: probado].

**Franja reservada** [E]: define la zona de subtítulos en el storyboard y no pongas texto ni personajes ahí; aun así un subtítulo de cuatro líneas tapó una tarjeta: limita a dos líneas. En vertical respeta las zonas de la interfaz de la plataforma [P].

**Bilingüe** [E]: línea en el idioma original en blanco y debajo la traducción en un color distinto, algo más pequeña; mantén las traducciones en un archivo de una línea por subtítulo y falla si el número de líneas no coincide con el SRT. Una traducción sin revisión de un hablante nativo se declara como tal.

## 7. Transcripción y alineación (audio a texto)

Si la tarea es solo transcribir, usa la herramienta de transcripción propia del entorno; aquí solo lo necesario para subtitular.

- Parámetros que funcionaron en español, sesiones largas [E]: `faster-whisper large-v3` con GPU `float16`, `beam_size=5`, `word_timestamps=True`, `vad_filter=True` con `min_silence_duration_ms=500`, `temperature=[0.0,0.2,0.4]`, audio leído con `ffmpeg -f f32le -ac 1 -ar 16000`.
- Sin GPU NVIDIA, usa un modelo pequeño (`small`) en CPU y escala si la calidad no basta [E].
- **No uses un `initial_prompt` con vocabulario genérico:** whisper puede repetir el texto guía en tramos cortos; hubo que retranscribir cientos de segmentos sin prompt y con `condition_on_previous_text=False` [E].
- **Diarización no supervisada**: una prueba con modelos pre-entrenados devolvió decenas de hablantes en vez de unos pocos; se descartó. No atribuyas frases a personas con ese método; marca los nombres como inferencias [E].
- Verifica citas textuales por código contra el audio (sesión y minuto); no afirmes lo que no comprobaste [E].
- Alineación forzada de la locución conocida (texto del guion contra su audio) para afinar tiempos: faster-whisper con `word_timestamps`, whisperX (3.8.6 a 2026-05-25) [F: https://github.com/m-bain/whisperX/releases] o stable-ts [P]. Esta skill no los instala ni los ejecuta; con la voz sintetizada por escena los tiempos ya salen de `ffprobe` y `srt_tools.py from-manifest`. Para comprobar que lo dicho coincide con el guion, `scripts/check_compliance.py --transcript` (o `--transcribe` si whisper ya está instalado).
- Privacidad: transcripciones de reuniones no se copian a memorias ni registros; solo metadatos [E].

## 8. Qué no se puede verificar sin oídos

Nivel de voz respecto de la música, claridad de la dicción, pronunciación de siglas, naturalidad, ruidos sutiles. `qc_video.py` mide sonoridad, picos, silencios y clipping; no sustituye una escucha. Si nadie escuchó el audio, declara "verificado solo con medidores" [E].
