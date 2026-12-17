# Montaje y posproducción

Leyenda: [E] práctica real o prueba ejecutada (`tests/run_tests.py`, FFmpeg 9.1); [F] fuente externa; [P] pendiente de validar. Los comandos usan `ffmpeg` con `-hide_banner -loglevel error -y` omitido por brevedad.

## 1. Producir las escenas

### Motion graphics deterministas [E]

Cada escena es una **función del tiempo** `render(t)` (HTML + canvas o SVG). Un script abre la página con un navegador sin interfaz (Playwright), fija `t` y captura un PNG por fotograma; `ffmpeg -framerate 30 -i frame_%05d.png` los une.

- Reanudable: omite fotogramas ya existentes. Paralelo: varios procesos por rango de fotogramas (con unos 18 procesos el render tardó del orden de 3 veces la duración del video).
- Antes del render completo, renderiza **stills** de tiempos clave y mira los cortes entre escenas (`scripts/frames.py`).
- Datos en un JSON único; fuentes fijas y del sistema (no dependas de red); viewport y `deviceScaleFactor` fijos.
- Los fotogramas intermedios ocupan decenas de GB: bórralos tras montar.
- **Remotion** (React + TypeScript) hace lo mismo con más estructura: `Series` para escenas, `setCodec('h264')`, `setCrf(18)`, fuentes del sistema, póster con `remotion still`. Fija versiones exactas. **Su licencia exige pago a empresas de más de 3 empleados** [F: https://github.com/remotion-dev/remotion/blob/main/LICENSE.md]: avisa al usuario y ofrece HTML + Playwright + FFmpeg como alternativa sin licencia especial. `setVideoImageFormat('jpeg')` produce `yuvj420p` (rango completo): conviértelo a `yuv420p` al entregar [E].
- En Windows, `MAX_PATH` (~260 caracteres) hace fallar al navegador de Remotion: renderiza en una copia de ruta corta y no ejecutes `npm install` dentro de carpetas sincronizadas [E].
- Escenas literales de terminal: ventana con semáforo, prompt, comandos reales y salida; barra de progreso global; fondo claro u oscuro según el medio [E].

### Grabación de pantalla reproducible [E]

- Sirve el frontend real en local y simula solo la API (intercepta `fetch`/XHR con datos ficticios). Nada contra producción, nada con la sesión de una persona.
- Cursor dibujado con onda al clic; dedo en móvil. CDP screencast en JPEG calidad 94, 30 fps constantes reconstruidos desde las marcas de tiempo; si el hueco máximo entre cuadros supera 0,5 s, repite la toma.
- Pausas de lectura de 0,8 a 1,5 s y desplazamientos de 0,6 a 1,0 s.
- Resolución móvil: el modo móvil puede ignorar el factor de escala y entregar 390x844 en vez de 780x1688; comprueba con `probe_video.py` [E].
- Una toma de unos 36 s se aceleró cerca de 1,2x para ajustarse a 30 s: en el límite del margen aceptable (ver abajo) [E].

### Imágenes y clips con IA o de archivo

Normalízalos al formato del proyecto antes de montar (sección 4). Anima imágenes fijas con zoom lento (sección 4.3): es determinista y suele verse mejor que un clip generado.

## 2. Ritmo y composición

- Planos de 2 a 6 s en explicativos; cambia cada 3 a 8 s en formatos cortos [P: regla de oficio]. Corta en la pausa del habla o en la acción.
- Una transición por proyecto como norma [E: patrón observado en ediciones previas]; que `fade` o el corte seco rindan más que otros efectos es criterio de oficio [P]. Evita mezclar cinco estilos.
- Continuidad: no cruzar el eje (180 grados), dirección de pantalla consistente, coincidencia por forma o movimiento [P].
- Zona segura de texto: 5 a 10 % en cada borde [P]; subtítulos en franja reservada (`audio-y-subtitulos.md`).
- Un mensaje por escena; escena nueva entra 0,7 s antes de que termine la anterior con transición coincidente [E].
- Sin chrome duplicado: si el video va dentro de una diapositiva o página que ya tiene título y fondo, no repitas portada, barra ni intro [E].
- Primer cuadro del video = copia de la diapositiva anterior (exportada a la misma resolución) para que el salto sea invisible [E].

## 3. Color

- Entrega SDR en BT.709, rango limitado (tv) [F: https://support.google.com/youtube/answer/1722171 recomienda BT.709 para SDR]. Etiqueta los tres campos con `-vf "...,setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv"` (más los flags `-colorspace/-color_primaries/-color_trc`). **Solo los flags no bastan:** en FFmpeg 9.1 escriben únicamente la matriz (`bt709,unknown,unknown`); con `setparams` quedan `bt709,bt709,bt709` [E: probado; `qc_video.py` exige los tres].
- **Etiquetar no convierte.** Imágenes RGB y capturas deben convertirse con la matriz correcta: `scale=out_color_matrix=bt709:out_range=tv,format=yuv420p` (lo hace `make_video.py`; `tests/run_tests.py` verifica que un rojo 200,40,40 vuelve como 197,37,36) [E].
- Tonos de entrada `yuvj420p` (rango completo) conviértelos con `scale=out_range=tv,format=yuv420p` [E: observado en ffprobe; efecto en reproductores no probado].
- LUT 3D con el filtro `lut3d` [P].

## 4. Recetas ffmpeg probadas [E]

Todas se ejecutaron en FFmpeg 9.1; las de `tests/run_tests.py` se repiten en cada corrida.

### 4.1 Encode web (H.264 yuv420p + faststart)

```
ffmpeg -i in.mp4 -vf "setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv" \
  -c:v libx264 -preset slow -crf 18 -profile:v high -pix_fmt yuv420p \
  -colorspace bt709 -color_primaries bt709 -color_trc bt709 \
  -c:a aac -b:a 192k -ar 48000 -movflags +faststart out.mp4
```
CRF 16-17 y `-preset slow` para master; CRF 24-27 y `-preset medium` para copia liviana (unas 15 veces menos peso en un caso) [E]. CRF 18 como regla general y 23 para borrador: [P].

### 4.2 Escalado y relleno a 16:9, 9:16 y 1:1 (sin deformar)

```
# 16:9 con barras
-vf "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1"
# 9:16 con barras (para recortar en vez de rellenar: increase + crop=1080:1920)
-vf "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1"
# 1:1 recortando al centro
-vf "scale=1080:1080:force_original_aspect_ratio=increase,crop=1080:1080,setsar=1"
```

### 4.3 Zoom lento sobre una imagen (zoompan con escalado previo)

```
ffmpeg -i img.png -vf "scale=3840:2160:force_original_aspect_ratio=increase,crop=3840:2160,\
zoompan=z='min(zoom+0.0005,1.13)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=150:s=1920x1080:fps=30,format=yuv420p" -t 5 out.mp4
```
Escala al doble (o más) de la salida antes de `zoompan`: con la imagen a tamaño final el zoom salta de píxel en píxel y tiembla [E: método; razón inferida]. `d` = fotogramas totales (150 = 5 s a 30 fps); no pongas `-loop 1` en la entrada.

### 4.4 Transición xfade

```
ffmpeg -i a.mp4 -i b.mp4 -filter_complex \
"[0:v]scale=1280:720,setsar=1,fps=30,format=yuv420p[a];[1:v]scale=1280:720,setsar=1,fps=30,format=yuv420p[b];\
[a][b]xfade=transition=fade:duration=0.5:offset=<duración_de_a - 0.5>[v]" -map "[v]" out.mp4
```
Ambas entradas deben tener mismo tamaño, fps, `pix_fmt` y base de tiempo. La duración total es suma - duración de la transición. Nombres de transición válidos entre otros: `fade`, `fadeblack`, `dissolve`, `wipeleft`, `slideleft`, `circleopen`, `radial`.

### 4.5 Concatenar

- Recodificando (siempre seguro): filtro `concat` tras normalizar tamaño, fps, SAR y `aresample=48000` de cada entrada: `[a][ca][b][cb]concat=n=2:v=1:a=1[v][o]`.
- Sin recodificar (solo si todos los archivos tienen exactamente los mismos códecs y parámetros): lista `file 'a.mp4'` por línea y `ffmpeg -f concat -safe 0 -i lista.txt -c copy out.mp4`. Rutas de la lista solo de confianza.

### 4.6 Texto en pantalla (drawtext desde archivo)

```
ffmpeg -i in.mp4 -vf "drawtext=textfile=titulo.txt:fontfile=font.ttf:fontsize=48:fontcolor=white:\
box=1:boxcolor=black@0.5:boxborderw=12:x=(w-text_w)/2:y=h-text_h-80:expansion=none" out.mp4
```
`textfile` admite tildes y saltos de línea y **evita que texto no confiable se interprete como filtro**; `expansion=none` impide que `%{...}` se ejecute (probado: el texto `%{pts} $(x) '"` se dibuja literal). Copia la fuente a la carpeta de trabajo con nombre simple. Activar por tiempo: `enable='between(t,2,6)'`.

### 4.7 Subtítulos quemados y suaves

Ver `audio-y-subtitulos.md` (ASS con `force_style`; `mov_text` para MP4 suave).

### 4.8 Cambiar la velocidad

```
# todo el clip a 1,25x
ffmpeg -i in.mp4 -filter:v "setpts=PTS/1.25" -filter:a "atempo=1.25" out.mp4
# solo un tramo (2 a 4 s a media velocidad), video y audio, unido con concat
[0:v]trim=0:2,setpts=PTS-STARTPTS[v1];[0:v]trim=2:4,setpts=2*(PTS-STARTPTS)[v2];[0:v]trim=4:6,setpts=PTS-STARTPTS[v3];
[0:a]atrim=0:2,asetpts=PTS-STARTPTS[a1];[0:a]atrim=2:4,asetpts=PTS-STARTPTS,atempo=0.5[a2];[0:a]atrim=4:6,asetpts=PTS-STARTPTS[a3];
[v1][a1][v2][a2][v3][a3]concat=n=3:v=1:a=1[v][a]
# ajustar un clip a la duración de su voz: estirar y congelar el último cuadro
-vf "setpts=1.1*(PTS-STARTPTS),tpad=stop_mode=clone:stop_duration=1"
```
`atempo` acepta 0,5 a 100 por filtro en 9.1 (fuera de rango falla con `out of range`); para compatibilidad con builds antiguos encadena pasos entre 0,5 y 2,0 [E: probado en 9.1]. Con audio y sobre un video ya hecho usa `scripts/edit_video.py speed` (probado con 1,25x, 3x y 0,4x, verifica la duración y remapea subtítulos). Más de 15-18 % se nota [E].

### 4.9 Recortar y sustituir audio

```
ffmpeg -ss 1 -t 3 -i in.mp4 -c:v libx264 -pix_fmt yuv420p -c:a aac -ar 48000 -movflags +faststart recorte.mp4
ffmpeg -i video.mp4 -i nuevo.wav -map 0:v -map 1:a -c:v copy -c:a aac -ar 48000 -shortest out.mp4
```
`-ss` antes de `-i` busca rápido; con recodificación el corte es exacto. Con `-c copy` el corte cae en el fotograma clave anterior.

### 4.10 Fotogramas y hoja de contactos

```
ffmpeg -ss 12.5 -i in.mp4 -frames:v 1 frame.png            # un fotograma
ffmpeg -i in.mp4 -vf "fps=1/5" f_%04d.png                   # uno cada 5 s
ffmpeg -i in.mp4 -vf "fps=1/5,scale=320:-1,tile=4x3:padding=4" -frames:v 1 hoja.png
```
`scripts/frames.py` y `scripts/contact_sheet.py` hacen lo mismo con rótulos de tiempo.

### 4.11 Detectores para validar (una pasada)

```
ffmpeg -i in.mp4 -vf "freezedetect=n=-60dB:d=2,blackdetect=d=1:pix_th=0.1" \
  -af "silencedetect=n=-50dB:d=2.5,ebur128=peak=true:framelog=quiet,volumedetect" -f null -
```
Lee los resultados en stderr. `qc_video.py` automatiza esto.

### 4.12 Fps constante desde grabaciones variables

`-fps_mode cfr -r 30` o `-vf fps=30`. `-vsync` fue sustituido por `-fps_mode` y ya no existe en FFmpeg 9.1 (error `Unrecognized option 'vsync'`); `make_video.py` pregunta a ffmpeg si conoce `-fps_mode` en vez de adivinar por la versión (los builds `N-...` de git cuentan como recientes) [E: probado en 9.1; las versiones 6 y 7 no se probaron].

### 4.13 Aceleración por hardware

Los encoders `h264_nvenc` (NVIDIA), `h264_videotoolbox` (macOS), `h264_amf` (AMD) y `h264_qsv` (Intel) existen en muchos builds; que estén compilados no prueba que haya GPU compatible [P]. Úsalos solo para borradores y verifica con un clip corto; la entrega final va con `libx264`.

## 5. `make_video.py` y su manifiesto

```
python scripts/make_video.py manifest.json --dry-run     # linea de tiempo y filtergraph
python scripts/make_video.py manifest.json --preview     # proxy 640x360 en <nombre>_preview.mp4 (nunca pisa el final)
python scripts/make_video.py manifest.json --out final.mp4 [--overwrite] [--timeout 3600]
```

Esquema (campos entre corchetes opcionales; rutas relativas, sin `..` y dentro de la carpeta del manifiesto salvo `--allow-outside`; el esquema completo está en `python scripts/make_video.py --help`):

```json
{
  "output": {"file": "final.mp4", "width": 1920, "height": 1080, "fps": 30, "crf": 20, "preset": "medium"},
  "defaults": {"duration": 3, "transition": "fade", "transition_duration": 0.5, "audio_pad": 0.4, "on_audio_overrun": "extend"},
  "scenes": [
    {"id": "intro", "image": "a.png", "audio": "voz1.wav", "caption": "Texto del subtítulo", "text": "Título", "kenburns": true},
    {"id": "demo", "clip": "b.mp4", "trim": [2, 9], "duration": 6, "fit_speed": true, "transition": "slideleft"}
  ],
  "audio": {"music": "m.wav", "music_volume": 0.15, "ducking": true, "normalize_lufs": -16, "silent_track": false},
  "subtitles": {"srt": "subs.srt", "burn": true, "language": "spa", "font": "Arial", "size_pct": 3.5, "margin_pct": 5},
  "meta": {"cualquier": "dato a conservar (modelo, seed, prompt)"}
}
```

Contrato de tiempo: una escena con audio dura `max(duración declarada, transición + audio + audio_pad)`; si lo declarado no alcanza se extiende y se avisa por escrito (o falla con `on_audio_overrun: "error"`). `defaults.duration` aplica a escenas sin audio. La locución arranca al terminar la transición de entrada, así que dos locuciones consecutivas no se solapan. Transición de entrada, la primera se ignora; las transiciones se solapan, así que el total es la suma menos las transiciones. `fit_speed` ajusta el clip hasta +-18 % y completa con último cuadro o recorte. Se descarta el audio de los clips (se avisa) y un clip HDR se convierte sin mapeo de tonos (se avisa).

Salida: H.264 yuv420p BT.709 con las tres etiquetas, AAC 48 kHz, faststart. Se escribe a `.partial` y se renombra al terminar; no se reemplaza una salida existente sin `--overwrite`; avance por stderr (`ffmpeg -progress`); `--timeout` limita el render. `<salida>.build.json` guarda versión de FFmpeg, SHA-256 de entradas, inicio y fin de cada escena y de su audio, avisos y `meta`.

**Subtítulos con los tiempos de cada escena:** `python scripts/srt_tools.py from-manifest manifest.json --out subs.srt` (usa `caption` de cada escena y la ventana real de su voz, con transiciones). **Control de cumplimiento:** `scripts/check_compliance.py manifest.json final.mp4 [--transcript t.srt]`. **Cortes bruscos:** `scripts/cuts_check.py final.mp4`.

## 6. Orden recomendado de operaciones

1. Normaliza cada fuente (resolución, fps, SAR, pix_fmt) a un formato común. 2. Monta y transiciona. 3. Texto y subtítulos. 4. Mezcla de audio y normalización de sonoridad. 5. Encode final único (evita recodificar varias veces). 6. `qc_video.py`.
