# Lecciones

Leyenda: [E] práctica real o prueba ejecutada. Cada lección lleva su motivo; todas están generalizadas.

## Planificación

1. **Pregunta "literal o conceptual" antes de la primera escena.** Un procedimiento técnico mostrado con tarjetas e íconos fue rechazado: el espectador quería ver terminal y código reales. Se rehízo con más escenas y más del doble de duración. Motivo: quien conoce el tema reconoce lo ajeno a la práctica [E].
2. **Híbrido por defecto:** terminal real para lo ejecutable, diagrama solo para lo que no es pantalla [E].
3. **Lee la fuente docente** (diapositivas, laboratorio) y alinea terminología, orden y comandos; no reinventes la narrativa [E].
4. **Presupuesto de tiempo = contrato.** Una demo superó su tope de duración; se recortó omitiendo tramos y acortando voces hasta cumplirlo con holgura. Guarda cada variante con sufijo y un interruptor de modo (qué tramos omitir) en lugar de editar a mano [E].
5. **Un video dentro de una diapositiva no repite portada ni título.** Un video 16:9 con encabezado dentro de una franja se rehízo a la medida del hueco y sin intro; piezas con "diapositiva dentro de diapositiva" se acortaron quitando el marco duplicado [E].
6. **No mostrar el mosaico de varias pantallas a la vez** si el público debe seguir una: se descartó el mosaico y se volvió a un montaje secuencial [E].

## Producción

7. **Escena = función del tiempo.** Hace el render reanudable, paralelizable y revisable por stills [E].
8. **Mira stills y cortes antes del render completo.** Capas mal ordenadas (iconos sobre títulos, confeti sobre texto, etiquetas sobre personas) se arreglan reordenando capas, no a ojo en el final [E].
9. **Datos en un JSON único** y estados honestos dentro del video ("simulación con datos ficticios", "tiempos ilustrativos"). Una simulación presentada como producción fue un error a corregir [E].
10. **Cifras sin respaldo se retiran.** Se reemplazaron cifras aproximadas por las exactas de la planilla de origen y se quitó una sin fuente [E].
11. **Dominios y datos reales en pantalla** fueron un error en una pieza de charla: reemplazar por dominios reservados y datos de ejemplo [E].
12. **Marcas comerciales** nombradas en voz y subtítulos: pedido de quitarlas; revisa también lo que aparece dentro de capturas [E].
13. **Personas y niños en fotos:** sin autorización de imagen, se descartan; una apertura se rehízo [E].
14. **Un modelo 3D procedural de una mascota fue rechazado por su aspecto** (sin pelo real, articulaciones visibles); se volvió a cuadros 2D articulados. Antes de invertir en una técnica nueva, muestra una prueba de una pose [E].
15. **Un fondo de mapa abstracto "se veía horrible":** se recreó la captura real con estilo ilustrado generado por el usuario [E].

## Técnica

16. **`MAX_PATH` en Windows:** herramientas de Node/Chromium fallan con rutas de más de ~260 caracteres; renderiza en ruta corta y no ejecutes `npm install` en carpetas sincronizadas [E].
17. **`yuvj420p` (rango completo) vs `yuv420p`:** las capturas por screencast y la salida JPEG de Remotion salen en `yuvj420p`; el montaje final fuerza `yuv420p`. Que `yuvj420p` cause problemas de compatibilidad no se probó [E].
18. **`loudnorm` deja el audio a una tasa alta (96/192 kHz):** fija `-ar 48000` después y mide [E].
19. **Cualquier cambio de frase cambia la duración:** los tiempos de escena, mezcla y subtítulos dependían de tres archivos. Lee duraciones de los audios por código [E].
20. **Música cortada por una cadena lateral más corta** (ducking): el silencio fue detectado por `silencedetect`; aplica `apad` a la voz antes del `sidechaincompress` [E: prueba de esta skill].
21. **Texto con acentos y símbolos en `drawtext`:** usa `textfile`; evita `text=` con contenido variable [E].
22. **`python-pptx add_movie` deja un nodo `<p:timing>` huérfano** al reemplazar un video: PowerPoint rechaza el archivo con un mensaje genérico mientras la librería lo abre sin error. Limpia timing, relaciones y medios, y verifica abriendo la aplicación [E].
23. **Presentaciones editadas a mano no se regeneran con el script:** reemplaza en sitio sobre copia con respaldo [E].
24. **La grabación de pantalla móvil puede ignorar el factor de escala** (por ejemplo 390x844 en vez de 780x1688): comprueba la resolución real de cada toma [E].
25. **Un hueco de más de 0,5 s entre cuadros de un screencast** se nota: repite la toma [E].

## Audio y subtítulos

26. **El audio casi nunca se escuchó** en varios videos; se validó con medidores y se anotó como pendiente. Declara siempre qué no se verificó a oído [E].
27. **Voz sintética:** algunos servicios no ofrecen el acento regional ni la edad buscados; para un personaje se probaron varias variantes y se usó una transformación de tono y formante. Cachea por hash del texto y usa un diccionario de pronunciación [E].
28. **Subtítulos:** reparto por caracteres afinado con las pausas reales; no partir cifras con punto decimal; reserva la franja inferior; dos líneas como máximo [E].
29. **Traducciones sin revisión nativa** se declaran como tales [E].
30. **Whisper repite el `initial_prompt` genérico:** se retranscribieron cientos de segmentos sin prompt. La diarización automática dio decenas de hablantes y se descartó; atribuye voces solo con evidencia [E].
31. **Citas verificadas por código** contra el audio, con sesión y minuto [E].

## Imágenes con IA

32. **Los logos oficiales se componen, no se generan:** un lote con logos generados se descartó [E].
33. **Croma magenta y despill una sola vez;** umbral de croma calibrado según el generador [E].
34. **Hashes que protegen lo aprobado** y cambio controlado de los maestros [E].
35. **Un generador por trabajador, extracción inmediata y estado por pieza** para reanudar [E].
36. **Resolución de sprites:** agrandar celdas pequeñas para video suaviza; genera a mayor resolución si va a video [E].
37. **Revisión visual independiente sobre fondo claro y oscuro,** cuadro a cuadro [E].
38. **El entorno de agente puede no tener generación de imágenes:** compruébalo y pide los archivos al usuario en vez de simular [E].

## Delegación y entorno

39. **Un brief común** para delegar produce resultados consistentes, pero un agente colapsó con "Prompt is too long" al revisar demasiadas capturas y otro informó "sin solapamiento" cuando sí había: limita el alcance (1 o 2 fotogramas por revisión) y verifica [E].
40. **Tras migrar de equipo, ejecuta la comprobación** de `whisper`, `yt-dlp` y `ffmpeg`; no los des por instalados [E].
41. **Una capacidad "instalada" que no se ejecutó no cuenta.** Prueba con un clip de 2 s [E].
42. **Panorama de modelos de video con IA:** varios servicios se cerraron en pocos meses de 2026; por eso la skill no fija nombres y exige manifiesto con versión y seed (`generacion-ia.md`) [F: URLs en ese archivo].
43. **El stdin de ffmpeg debe aislarse:** una `q` en la entrada estándar truncó un render y se declaró correcto; ahora `stdin=DEVNULL` y `-nostdin` [E: reproducido en la revisión].
44. **Una etiqueta no es una conversión ni una garantía:** los flags de color solo escribían la matriz en FFmpeg 9.1; se exige y comprueba el conjunto con `setparams` [E].
45. **La salida parcial no es la final:** el video se escribe como `.partial` y se renombra; un archivo que "existe" mientras se escribe daba falsos positivos [E: prueba de uso].
