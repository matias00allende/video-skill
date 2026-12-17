# Generación con IA: imágenes y video

Leyenda: [E] práctica real o prueba ejecutada; [F] fuente externa (URL, consultada 2026-12-15); [P] pendiente de validar.

## 1. Qué respalda la experiencia y qué no

- [E] Hay experiencia real con **imágenes generadas por IA** (personajes consistentes, hojas de sprites, stickers, mapas ilustrados) y con **motion graphics deterministas**, voz sintética y música sintetizada.
- No hay experiencia acumulada con **video generado por IA** (texto a video, imagen a video). Todo lo de la sección 4 es [F] o [P]: úsalo como hipótesis de trabajo y valida cada resultado.

## 2. El panorama cambia: no fijes nombres de modelos

A fines de 2026 varios servicios conocidos de video e imagen se cerraron o se reemplazaron en pocos meses. Ejemplos históricos con fecha (no son recomendaciones): la API de video y los modelos de la familia `sora-2` de un proveedor se cerraron el 2026-09-24 [F: https://developers.openai.com/api/docs/guides/video-generation]; los modelos Veo 3.1 Preview de otro proveedor se descontinuaron el 2026-10-22 [F: https://aistudio.google.com/docs/video]; un modelo de imagen se cerró el 2026-10-23 [F: https://developers.openai.com/api/docs/models/gpt-image-1]. Por eso:

1. **No copies nombres de modelos de esta skill ni de tu memoria.** Descubre qué hay disponible hoy: lista de modelos de la API del proveedor, documentación oficial, página de modelos/deprecaciones, o `ffmpeg`/herramienta local según el caso.
2. **Pregunta al usuario** qué servicio y plan tiene (cuenta, créditos, términos comerciales, GPU local) antes de proponer uno.
3. **Registra** modelo, versión exacta, fecha, seed, parámetros y prompt en el manifiesto (sección 5) y guarda la respuesta cruda del proveedor.
4. **Comprueba términos de uso** de ese servicio para el uso previsto (comercial, personas, voces) [P].
5. Si el servicio desaparece, el manifiesto permite reproducir la intención con otro.

## 3. Imágenes con IA

[E] Reglas probadas en producción de imágenes:

- **Un generador por trabajador y extracción inmediata:** al recibir una imagen, muévela fuera de la carpeta donde el generador la dejó, extrae y revisa de inmediato; conserva la fuente generada y el prompt; mantén un estado por pieza (`state.json`) para reanudar sin regenerar.
- **Referencias con rol explícito:** en el prompt di para qué sirve cada imagen de referencia ("guía geométrica principal", "solo estilo, no copiar la composición"). Incluye una lista de anclas geométricas y una lista de exclusiones (sin etiquetas, sin interfaz, sin logos, sin personas) y declara la prioridad ("disposición espacial veraz; estilo secundario").
- **Una guía de plantilla solo para espaciado** ("no copiar las líneas") más una imagen base de identidad cuando se generan varias poses.
- **Fondo de croma** (magenta puro) para recortar, o transparencia nativa si el servicio la entrega (ver `consistencia.md`).
- **Resolución:** un sprite de 192 px agrandado unas 3,7 veces para video se ve blando. Si va a video, genera a mayor resolución desde el inicio.
- **Texto y logos dentro de la imagen: no.** Se componen después (`consistencia.md`).
- **Revisión visual independiente** sobre fondo claro y oscuro; recorre las poses cuadro a cuadro [E].
- Un entorno de agente puede no tener herramienta de generación de imágenes. Compruébalo; si falta, di que falta en lugar de simular, y pide al usuario que genere y entregue los archivos [E].

## 4. Video generativo (texto a video, imagen a video)

Lo que dice la documentación pública consultada [F, fecha 2026-12-15; recomprobar]:

- Duración típica por clip entre 3 y 20 s según proveedor; algunos entregan audio nativo; algunos admiten referencias múltiples o fotogramas clave (inicio/fin) [F: https://lumalabs.ai/api, https://docs.dev.runwayml.com/guides/models/, https://aistudio.google.com/docs/video].
- Agregadores ofrecen decenas de modelos de terceros con precio en créditos [F: https://docs.dev.runwayml.com/guides/pricing/].
- Local con pesos abiertos: hay modelos de licencia permisiva y otros con licencia propia o restricciones comerciales; requieren GPU de gran memoria (en la documentación de un modelo abierto, 24 GB de VRAM para 720p de unos 5 s; los modelos grandes piden 80 GB) [F: https://github.com/Wan-Video/Wan2.2, https://github.com/Lightricks/LTX-Video, https://github.com/Tencent-Hunyuan/HunyuanVideo-1.5]. Sin GPU compatible, usa un servicio. En Mac el soporte local existe pero su rendimiento en video es [P].
- Un clip largo se arma encadenando clips y la identidad deriva entre ellos [P: método estándar, sin respaldo propio].

Criterio para elegir video generativo:

| Usa cuando | Evita cuando |
|---|---|
| Necesitas un plano atmosférico corto (paisaje, textura, fondo en movimiento) | Hay texto, cifras, logos o interfaz legible en el plano |
| La tolerancia a imperfección es alta y se puede repetir la toma | Debe haber continuidad exacta de un personaje en varias tomas |
| No hay presupuesto de producción real | Hay personas reales identificables, menores o voces ajenas (ver `seguridad-y-derechos.md`) |
| El plano dura menos de unos 10 s [P] | El resultado debe ser reproducible bit a bit |

Alternativas deterministas que suelen servir mejor: animar una imagen aprobada con `zoompan` y `xfade` (`montaje-y-posproduccion.md`), motion graphics en HTML, grabación de pantalla.

### Flujo imagen a video

1. Genera y aprueba la imagen de primer fotograma (identidad, encuadre, relación de aspecto de la entrega).
2. Escribe el prompt de movimiento: qué se mueve, cómo, cámara (fija, paneo lento), qué NO debe cambiar (rostro, logos, texto).
3. Genera varias variantes con seed distinto; guarda todas.
4. Valida cada clip (sección 6) y descarta; no "arregles" con el siguiente prompt si el defecto es de identidad.
5. Normaliza el clip al proyecto (fps, resolución, pix_fmt) con ffmpeg antes de montarlo.

## 5. Manifiesto de generación

Un archivo (JSON) por proyecto, una entrada por pieza generada. Campos mínimos:

```json
{
  "id": "plano-03",
  "tipo": "imagen|video|audio",
  "servicio": "(nombre del proveedor o 'local')",
  "modelo": "(identificador exacto devuelto por la API)",
  "version": "(versión o fecha del modelo)",
  "fecha": "2026-12-15",
  "seed": 12345,
  "parametros": {"duracion_s": 5, "resolucion": "1920x1080", "fps": 24},
  "prompt": "(texto exacto)",
  "prompt_negativo": "",
  "referencias": [{"archivo": "ref1.png", "rol": "identidad", "sha256": "..."}],
  "salida": {"archivo": "plano-03_v2.mp4", "sha256": "..."},
  "estado": "generado|aprobado|descartado",
  "revision": {"quien": "", "fecha": "", "notas": ""},
  "licencia_terminos": "(enlace a los términos vigentes ese día)"
}
```

`make_video.py` copia el bloque `meta` del manifiesto de montaje al archivo `<salida>.build.json`; guarda allí o enlaza este manifiesto. Calcula SHA-256 con `python -c "import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" archivo`.

## 6. Qué verificar en cada clip o imagen generados

Mira fotogramas reales (`scripts/frames.py`, `scripts/contact_sheet.py`) y, en personas o texto, revisa a 0,25x. Lista completa en `validacion.md`. Mínimo:

- Identidad estable (rostro, ropa, color) en todo el clip y entre clips.
- Manos y dedos, dientes, objetos que aparecen o se funden (morphing).
- Texto deformado, logos inventados, marcas de agua o firmas del servicio.
- Fondo que cambia entre cortes, parpadeo de textura o de luz.
- Física imposible (objetos que atraviesan otros, miradas desviadas).
- Resolución, fps y relación de aspecto reales (ffprobe), no los pedidos.
- `scripts/identity_check.py` da una señal burda de deriva contra una imagen de referencia; no reemplaza la inspección visual.

## 7. Costos y control

- Define de antemano un presupuesto de generaciones o de créditos y un número máximo de reintentos por plano.
- Genera primero en baja resolución o duración mínima si el servicio lo permite [P].
- Registra el costo real en el manifiesto; no dependas de memoria.
- Los servicios en la nube reciben tus referencias: no subas material con personas identificables, menores o datos sensibles sin base legal (`seguridad-y-derechos.md`).
