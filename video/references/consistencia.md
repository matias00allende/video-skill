# Consistencia: personajes, objetos, marcas y logos

Leyenda: [E] práctica real o prueba ejecutada; [F] fuente externa; [P] pendiente de validar. Aplica a imágenes y a video generados o dibujados.

## 1. Principio

La IA generativa produce variaciones, no copias. Para que un personaje, un objeto o una marca se vean iguales en todo el producto hay que (a) fijar una referencia canónica, (b) generar con esa referencia como insumo, (c) componer fuera del generador lo que debe ser exacto (logos, texto, cifras) y (d) proteger con hashes lo ya aprobado [E].

## 2. Referencias canónicas

1. **Hoja de identidad:** una imagen base aprobada por la persona responsable de la marca o del personaje (frente, perfil, paleta con valores hexadecimales, proporciones, accesorios fijos).
2. **Contrato visual escrito:** lista de lo que no cambia (colores, accesorios, proporciones) y de lo que sí (pose, expresión), y lista de prohibiciones (sin texto, sin logos, sin marcas de agua) [E].
3. **Se versiona:** `identidad_v1.png` con su SHA-256 en un archivo de línea base. Cambiarla es un cambio controlado: solo por una mejora solicitada, tras toda la validación y con ambos hashes registrados [E].
4. **Cada generación recibe tres insumos** cuando el servicio lo permite: la referencia del personaje, una guía de espaciado o de plantilla marcada "solo para espaciado, no copiar las líneas" y la imagen base de identidad [E].

## 3. Personajes entre poses o planos

- Genera por **filas o tiras** (una acción por tira) con el mismo conjunto de insumos; extrae cada cuadro por componentes conectados y arma una hoja con celdas de tamaño fijo [E].
- Una mascota 2D articulada y reutilizable es más controlable que generar cada plano; un modelo 3D procedural generado por script sin pelo real ni articulaciones cuidadas fue rechazado por su aspecto. Antes de invertir en 3D, muestra una prueba de una pose [E].
- Cuando se anima en video, mantén el tamaño de celda original o regenera a mayor resolución: el agrandado suaviza [E].
- Revisión por ejes de mirada o de dirección: los cuatro cardinales son obligatorios y las diagonales pueden aceptarse con advertencia [E].
- Para clips generados con IA, la identidad deriva entre tomas: usa imagen de referencia y primer fotograma fijo, mantén planos cortos y valida cada uno (`validacion.md`) [P].

## 4. Objetos y escenarios

- Un mapa o plano ilustrado fiel a una captura real se pide con roles explícitos para cada referencia (una guía geométrica principal, una solo de estilo), anclas geométricas, exclusiones y prioridad "disposición espacial veraz; estilo secundario". El resultado es una recreación ilustrada y se rotula como no georreferenciada [E].
- Si una captura de un servicio de mapas aparece como fondo, revisa sus términos de uso; una opción segura es una ilustración propia [E].
- No dejes que el generador invente patentes, matrículas, rostros reconocibles ni texto legible; confirma que no los reproduce [E].

## 5. Marcas y logos: no se generan, se componen

[E] Un lote de imágenes con logos generados quedó descartado por logos incorrectos. El método que funcionó:

1. Pide al generador **superficies despejadas** (pecho de una prenda, una pantalla en blanco, un cartel vacío).
2. **Compón el logo oficial** después, desde el archivo maestro, con transformación de perspectiva y remuestreo LANCZOS, sin engrosar ni reconstruir; recorta a los píxeles de la superficie.
3. Verifica con script que **cero píxeles cambiaron fuera de la capa del logo**.
4. Si la superficie está tapada o deformada, **deja el elemento sin marca** antes que forzar una ubicación falsa.
5. Guarda los maestros de logo y su hash en la línea base; el script de composición aborta si cambian.

Los logos siguen la guía de uso de su titular (zona de respeto, tamaño mínimo, fondos permitidos). Las marcas comerciales de terceros que aparezcan dentro de capturas reales: decide con el cliente si se muestran, y revisa los fotogramas, no solo el guion [E].

## 6. Recorte de fondo: croma y despill

- Pide **fondo de croma magenta puro (#FF00FF)** si el servicio no entrega transparencia [E].
- Extrae por croma con un umbral calibrado (96 funcionó; 150 cuando el generador insistió en un gradiente magenta) o por componentes conectados [E].
- **Despill una sola vez por candidato, nunca antes y después:** aplicarlo dos veces degrada los bordes [E].
- Valida con script: cero residuo RGB en píxeles transparentes y cero halo (fringe) sobre fondo claro y oscuro [E].
- Otros colores de croma (verde, azul) funcionan igual en principio; elige el que no esté en el personaje [P].

## 7. Hashes que protegen lo aprobado

```
python - <<'PY'
import hashlib, json, pathlib, sys
base = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in pathlib.Path("aprobados").glob("*")}
pathlib.Path("linea_base.json").write_text(json.dumps(base, indent=2))
PY
```

- La línea base se compara antes de cada lote: si cambió un archivo protegido, el proceso aborta [E].
- Los archivos aprobados no se editan in situ: se copian, se modifican y se promueven con nuevo hash tras validar.
- Un documento editado a mano por una persona no se regenera con el script: si hay que cambiarlo, se parchea en sitio sobre una copia con respaldo [E].

## 8. Bitácora de generación

Una línea por intento, aunque falle (ver el esquema de manifiesto en `generacion-ia.md`). Agrega:

- Qué defecto hubo y qué se cambió en el prompt o en los insumos.
- Quién aprobó y cuándo.
- El hash de entrada y de salida.

Es lo que permite reanudar sin regenerar, justificar una decisión y reproducir con otro servicio si el actual desaparece [E].

## 9. Controles automáticos y sus límites

`scripts/identity_check.py` compara fotogramas contra una referencia con dHash, aHash e histograma de color. Es una señal burda: sirve para encontrar fotogramas sospechosos entre cientos, no para aprobar identidad. Calibra los umbrales sobre material ya aprobado; un cambio legítimo de pose o fondo también sube la distancia. Para identidad real hace falta un humano (o, si el proyecto lo justifica, un modelo de embeddings con umbral calibrado por proyecto [P]).
