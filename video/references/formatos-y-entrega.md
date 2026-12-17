# Formatos y entrega

Leyenda: [E] práctica real o prueba ejecutada; [F] fuente externa (URL, consultada 2026-12-15); [P] pendiente de validar. Las especificaciones de plataformas caducan: confirma en la página oficial del destino antes de entregar.

## 1. Perfil de entrega por defecto (compatible casi en cualquier parte)

| Parámetro | Valor | Marca |
|---|---|---|
| Contenedor | MP4 con `moov` al inicio (`-movflags +faststart`) | [F: https://support.google.com/youtube/answer/1722171] [E] |
| Video | H.264 (libx264), perfil High, progresivo, `yuv420p`, píxeles cuadrados (SAR 1:1) | [F] mismo enlace; [E] |
| Color | SDR BT.709, rango limitado | [F] mismo enlace |
| Fps | Constante; conserva el de origen; 30 por defecto en pantalla/gráficos, 24/25 en narrativo | [E] / [P] |
| Audio | AAC-LC estéreo, 48 kHz; 192 kbps como práctica (YouTube recomienda 384 kbps para su subida) | [E] / [F] |
| Dimensiones | Pares (requisito de `yuv420p`) | [E] |
| Calidad | Master: CRF 16-17, `-preset slow`. Copia liviana: CRF 24-27 | [E] |
| Subtítulos | Quemados si el destino no los soporta; además SRT/VTT aparte para accesibilidad | [E] |

Bitrates de referencia de YouTube para SDR de 24-30 fps: 1080p 8 Mbps, 720p 5 Mbps, 4K 35-45 Mbps; mantener la tasa de cuadros de origen; GOP cerrado de medio segundo y 2 B-frames consecutivos [F: https://support.google.com/youtube/answer/1722171]. Con CRF no hace falta fijar bitrate; si el destino exige un tope, usa `-maxrate` y `-bufsize` [P].

## 2. Relaciones de aspecto

| Destino | Aspecto | Resolución habitual |
|---|---|---|
| Web, sala, diapositiva de pantalla completa | 16:9 | 1920x1080 (o 1280x720) |
| Vertical (móvil, historias) | 9:16 | 1080x1920 |
| Feed cuadrado | 1:1 | 1080x1080 |
| Franja dentro de una diapositiva o página | A medida | p. ej. 1920x870 sin encabezado ni intro [E] |

Valores de 4:5 para feeds y topes de duración por plataforma: [P]. Reencuadra sin deformar con `scale=...:force_original_aspect_ratio=decrease,pad=...` (relleno) o `increase,crop=...` (recorte) (`montaje-y-posproduccion.md`, 4.2). Un video para un hueco concreto de una página o diapositiva se diseña a esa medida desde el inicio [E].

## 3. Especificaciones por plataforma

- **YouTube:** ver sección 1 [F, verificada].
- **Instagram, TikTok, LinkedIn, otras redes y plataformas de cursos:** las páginas oficiales no se pudieron leer al preparar esta skill [P]. No inventes límites: pide al usuario la especificación vigente o léela de la página oficial el mismo día, y registra enlace y fecha en el manifiesto de entrega.
- Plataformas recomprimen: entrega a calidad alta (CRF 18 o menos) y no subas una copia ya comprimida más de una vez [P].

## 4. Sonoridad de entrega

Objetivo por destino (ver `audio-y-subtitulos.md`): -23 LUFS para televisión (EBU R128, true peak <= -1 dBTP) [F: https://tech.ebu.ch/publications/r128]; -16 LUFS para web y móvil, -14 para música y streaming como referencia habitual [P]. Mide con `qc_video.py --profile web|streaming|broadcast`.

## 5. Archivos derivados

- **Copia liviana** para insertar en documentos (1280x720, CRF 24-27, AAC 128 kbps, `+faststart`): unas 15 veces menos peso en un caso [E].
- **Póster:** un fotograma del master: `ffmpeg -ss 5 -i master.mp4 -frames:v 1 poster.png` [E].
- **Subtítulos** `.srt` y `.vtt` aparte; **guion de oratoria** si lo narra una persona en vivo [E].
- **Hoja de contactos** y reporte de `qc_video.py --json` como evidencia de la entrega.
- **GIF o animación corta:** [P] no cubierto por pruebas de esta skill.

## 6. Video dentro de una presentación

- Coloca el video con su póster; formatos seguros: MP4 H.264 yuv420p + AAC. Probar la reproducción en la aplicación real (autoplay, tiempos): no se verificó en la experiencia salvo en casos puntuales [E].
- Si reemplazas un video en un PPTX con `python-pptx`, el nodo `<p:timing>` de la animación queda huérfano y PowerPoint rechaza el archivo completo con un mensaje genérico mientras `python-pptx` lo abre sin error: elimina el `<p:video>` huérfano, las relaciones y los medios sin uso y verifica abriendo con la aplicación [E]. Ver la skill de presentaciones si existe.
- No regeneres con el script una presentación que la persona editó a mano: reemplaza en sitio sobre una copia con respaldo [E].
- La imagen del primer cuadro puede ser un clon de la diapositiva anterior para una transición invisible [E].

## 7. Lista de entrega

- [ ] `qc_video.py` sin fallos (o avisos justificados por escrito).
- [ ] Fotogramas clave mirados (inicio, cortes, final, subtítulos más largos).
- [ ] Nombre de archivo con versión y fecha; el master no se sobrescribe.
- [ ] Derechos y etiquetado de contenido sintético resueltos (`seguridad-y-derechos.md`).
- [ ] Qué no se verificó (audio a oído, estética) dicho en la entrega.
