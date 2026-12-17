# Lenguaje de cámara y composición

Leyenda: [E] práctica real o prueba ejecutada; [F] fuente externa; [P] pendiente de validar. Los términos y reglas de esta página son conocimiento general de oficio, sin fuente primaria consultada: úsalos como vocabulario para pedir y revisar planos, no como normas. En motion graphics y grabación de pantalla "cámara" significa el recorte, el zoom y el desplazamiento del encuadre.

## 1. Tipos de plano (vocabulario para el storyboard y los prompts) [P]

| Plano | Qué muestra | Úsalo para |
|---|---|---|
| General | El entorno completo | Ubicar, dar escala |
| Entero o medio | Persona o sistema completo | Acción y contexto |
| Primer plano | Rostro, un panel, una línea de código | Énfasis y detalle |
| Detalle | Un elemento (un botón, una cifra) | Dirigir la atención |
| Contrapicado / picado | Cámara desde abajo / desde arriba | Poder o fragilidad; en pantallas se evita |
| Subjetivo | Lo que ve el personaje o usuario | Procedimientos paso a paso |

En un video técnico, el equivalente: panorama (diagrama), zoom a la zona relevante (recorte de terminal), resaltado de la línea o el botón (círculo, atenuar el resto).

## 2. Movimientos

- **Fijo** por defecto: la quietud comunica orden. Todo movimiento debe tener motivo.
- **Zoom lento (Ken Burns)** sobre imagen fija: 5 a 13 % en 4-6 s; se genera con `zoompan` tras escalar al doble (`montaje-y-posproduccion.md`, 4.3) y con `kenburns` en `make_video.py` [E].
- **Paneo y desplazamiento:** velocidad constante y dirección coherente con la lectura (izquierda a derecha en idiomas que se leen así) [P].
- **Corte al movimiento:** cortar en mitad de una acción oculta el corte; cortar en mitad de una palabra lo delata. `scripts/cuts_check.py` ayuda a encontrar los cortes bruscos [P].
- En video generativo, la cámara se pide en el prompt (fija, paneo lento, dolly) y se valida en el resultado: los movimientos complejos son los que más deforman la imagen [P].

## 3. Composición

- **Regla de los tercios:** coloca el punto de interés en una intersección de la grilla 3x3; el horizonte o la línea principal en un tercio, no al centro [P].
- **Zona segura:** deja 5 a 10 % de margen libre en cada borde [P]. En 9:16, evita el tercio inferior y la franja derecha, que las plataformas cubren con su interfaz [P]; los subtítulos van más arriba que en horizontal (`audio-y-subtitulos.md`).
- **Jerarquía:** un elemento dominante por escena; el tamaño, el contraste y la posición ordenan la lectura. Si todo destaca, nada destaca.
- **Espacio de mirada:** deja aire en la dirección en que mira o se mueve el sujeto [P].
- **Equilibrio y alineación:** alinea a una grilla; las cajas desalineadas por 0,1 in se ven a tamaño completo [P: observado en una prueba de uso, sin medición].
- **Reencuadre 16:9 a 9:16:** no se recorta el centro sin mirar: ubica el interés de cada plano y decide recorte o relleno por escena; las escenas con texto se diseñan por formato (otra zona segura y otra franja de subtítulos) en lugar de reencuadrarse [P: criterio surgido de una prueba de uso].

## 4. Continuidad

- Regla de los 180 grados: no cruces el eje de la acción entre dos planos de una misma conversación [P].
- Dirección de pantalla consistente: quien sale por la derecha entra por la izquierda en el plano siguiente [P].
- Coincidencia por forma, color o movimiento entre planos (match cut) [P].
- Vestuario, objetos, luz y hora del día constantes dentro de una secuencia; con IA generativa, la identidad deriva entre planos (`consistencia.md`).
- Entre escenas de motion graphics: la nueva entra mientras termina la anterior y la transición de entrada coincide con la de salida [E].

## 5. Ritmo

- Planos de 2 a 6 s en explicativos y cambio cada 3 a 8 s en piezas cortas [P]; la voz y la información mandan, no un número.
- La duración de cada plano depende de lo que hay que leer: tiempo de lectura de un texto en pantalla, aproximadamente su lectura en voz alta más una pausa [P]; en pantallas de interfaz, pausas de lectura de 0,8 a 1,5 s antes de actuar [E].
- Varía la duración (un plano largo tras varios cortos marca un cambio de idea) [P].

## 6. Cómo se comprueba

Con la hoja de contactos y fotogramas a tamaño completo: ¿hay un elemento dominante?, ¿el texto está dentro de la zona segura?, ¿el eje y la dirección son coherentes?, ¿hay saltos de tamaño de plano sin motivo? Las dos primeras se miran con `scripts/frames.py`; el resto exige criterio humano.
