# Preproducción

Leyenda: [E] respaldado por práctica real o por una prueba ejecutada de esta skill; [F] fuente externa (URL y fecha); [P] pendiente de validar.

## 1. Propósito, audiencia y contexto

Antes del guion responde por escrito, en cinco líneas:

1. **Qué debe pasar después de verlo** (decidir, aprender un procedimiento, confiar, comprar). Sin esa frase no hay criterio para cortar.
2. **Quién lo ve y con qué conocimiento previo.**
3. **Dónde se reproduce.** Sala con sonido, móvil sin sonido, dentro de otro documento (ahí no necesita título ni intro: el documento ya los trae) [E].
4. **Cuánto dura como máximo.** Es un tope contractual (ver SKILL.md).
5. **Quién narra.** Voz en off, expositor en vivo o sin voz. Si lo narra una persona en vivo, entrega un guion de oratoria con marcas de tiempo y deja huecos de silencio de pocos segundos para improvisar [E].

## 2. Literal o conceptual

Para un procedimiento técnico ya documentado (laboratorio, tutorial, runbook):

- **Literal:** terminal, consola o interfaz reales con los comandos exactos, escritos tal como aparecen en la fuente. Es lo que suele esperar quien conoce el tema [E].
- **Conceptual:** diagramas, tarjetas, íconos para ideas que no son una pantalla (una cadena de eventos, una tabla de componentes, riesgos).
- **Híbrido práctico (por defecto):** pantalla real para lo ejecutable; diagrama solo para lo que no tiene pantalla [E].

Una versión conceptual de un procedimiento técnico fue rechazada y hubo que rehacerla completa con terminal real (más escenas y más del doble de duración) [E]. Pregunta antes de la primera escena. Lee la fuente ya existente (diapositivas, laboratorio, documentación) y alinea terminología, orden y comandos; no reinventes la narrativa [E].

## 3. Guion

Estructura mínima para piezas de 30 s a 5 min:

| Bloque | Función | Orientación de tiempo [P] |
|---|---|---|
| Gancho | Qué ganará quien siga viendo | 3 a 8 s |
| Desarrollo | 3 a 5 mensajes, uno por escena | el resto |
| Cierre | Resumen o llamada a la acción única | 5 a 10 s |

- Un mensaje por escena; como máximo cuatro mensajes por pantalla en piezas emotivas [E].
- Escribe para el oído: frases cortas, cifras que se puedan decir ("dos mil ciento cincuenta y uno" se escribe distinto de "2.151"; usa un diccionario de pronunciación para la voz y deja el texto original en el subtítulo) [E].
- Cada cifra, fecha o nombre del guion lleva su fuente. Si no la tiene, se quita: una cifra sin respaldo se retiró de un video ya terminado [E].
- Estados honestos: "ilustración basada en la ficha", "simulación con datos ficticios", "tiempos ilustrativos" [E].

Formato de guion (tabla, una fila por escena):

```
id | tiempo ini-fin | imagen/acción | locución exacta | texto en pantalla | recursos (archivo, licencia)
```

## 4. Storyboard

- Un boceto o descripción por escena, con la relación de aspecto de la entrega. Para video con motion graphics, los "stills" (un fotograma por escena) hacen de storyboard y se revisan antes de renderizar todo [E].
- Reserva franjas: subtítulos abajo (por ejemplo, ninguna escena puede poner texto bajo y=965 en un lienzo de 1080 [E]); en vertical, evita el tercio inferior y la franja derecha por la interfaz de la plataforma [P].
- Entre escenas: la escena nueva entra mientras la anterior termina (por ejemplo 0,7 s de solape) y la transición de entrada coincide con la de salida [E].
- Datos en un archivo único (JSON) que alimente escenas y guion, para cambiar una cifra en un solo lugar [E].

## 5. Plan técnico

Decide y deja por escrito:

- **Resolución y fps** (ver `formatos-y-entrega.md`). Un solo fps en todo el proyecto.
- **Camino de producción** por escena (determinista, grabación, imagen IA, clip IA) y herramienta (`herramientas-y-entorno.md`).
- **Audio:** voz (humana, sintética local, servicio), música (sintetizada propia o con licencia registrada), mezcla y objetivo de sonoridad.
- **Idiomas y subtítulos:** quemados o archivo aparte; bilingüe si procede. Las traducciones sin revisión de un hablante nativo se declaran como tales [E].
- **Presupuesto de tiempo por tramo** y plan B para recortar (qué escenas se omiten primero) [E].
- **Dónde vive el proyecto:** ruta corta y fuera de carpetas sincronizadas si hay `node_modules` o miles de fotogramas. En Windows, rutas de más de ~260 caracteres hacen fallar al navegador sin interfaz de Remotion/Playwright [E]. Los fotogramas intermedios pueden ocupar decenas de GB: se borran tras montar [E].
- **Manifiesto** (`make_video.py`, esquema en `montaje-y-posproduccion.md`): una lista de escenas con rutas, duraciones y audio; el montaje queda reproducible.

## 6. Reutilizar antes de construir

1. ¿Hay material grabado, capturas, diapositivas, logos oficiales, música propia? Úsalos.
2. ¿Hay un motor de escenas ya hecho (HTML con `render(t)`, componentes de terminal)? Reutilízalo.
3. Solo entonces genera.

## 7. Delegar a otros agentes o personas

Un brief común reduce errores [E]. Incluye: objetivo y duración tope, entregables con nombres exactos, esquema del guion (JSON), reglas de datos ficticios, fidelidad de la interfaz, calidad mínima de toma, qué no tocar. Después verifica: un agente informó "sin solapamiento" cuando sí lo había y otro se bloqueó al revisar demasiadas capturas (limita a 1 o 2 fotogramas por revisión) [E]. Delegar una tarea mecánica solo vale si verificar el resultado es más barato que hacerla.

## 8. Lista de salida de preproducción

- [ ] Propósito, audiencia y destino escritos.
- [ ] Literal o conceptual respondido.
- [ ] Guion con tiempos y duración dentro del tope.
- [ ] Storyboard o stills aprobados.
- [ ] Plan técnico y manifiesto creados.
- [ ] Derechos y autorizaciones de voces, imágenes y música registrados (`seguridad-y-derechos.md`).
