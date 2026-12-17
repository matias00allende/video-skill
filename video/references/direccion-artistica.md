# Dirección artística

Leyenda: [E] práctica real o prueba ejecutada; [F] fuente externa; [P] pendiente de validar (criterio de oficio, sin fuente primaria consultada). La dirección artística decide cómo se ve y suena el video; se fija antes de producir y se comprueba contra el storyboard.

## 1. Fijar el estilo antes de generar o animar

Escribe una ficha de una página, aprobada por quien responde por la marca o el mensaje:

| Elemento | Qué decidir | Ejemplo de respuesta |
|---|---|---|
| Propósito emocional | Qué debe sentir quien lo ve (confianza, urgencia, calma) | "Confianza técnica, sin dramatismo" |
| Familia visual | Una sola por pieza (ver sección 2) | Educativo claro |
| Paleta | 1 fondo, 1 texto, 1 acento, 1-2 de estado (éxito, riesgo), con valores hexadecimales | Fondo `#F6F7F9`, texto `#0B2545`, acento `#F2B950` [E: familia observada] |
| Tipografía | 1 familia para titulares y 1 monoespaciada para código; fuentes del sistema o con licencia | Sans del sistema + monoespaciada |
| Forma y movimiento | Esquinas, sombras, velocidad y curva de las animaciones | Movimientos de 0,3 a 0,6 s con suavizado de entrada y salida [P] |
| Sonido | Voz, música (o ninguna), efectos | Voz sintetizada, música sintetizada suave |
| Prohibiciones | Lo que no debe aparecer | Sin tarjetas tipo diapositiva en un procedimiento técnico [E] |

Referencias visuales: 2 a 4 imágenes o fotogramas de piezas que se parezcan al resultado buscado, con la nota de qué se toma de cada una (paleta, ritmo, composición). No copies una obra concreta; extrae principios.

## 2. Familias visuales observadas [E]

- **Institucional oscuro:** fondo azul noche con degradado y puntos sutiles, texto blanco, acento ámbar o naranja, azul eléctrico para progreso y rojo coral para peligro; titulares sans grandes con una palabra clave en color de acento. Funciona en sala con proyector.
- **Educativo claro:** fondo casi blanco, azul profundo para texto y títulos, grises neutros, un acento amarillo suave, verde para éxito y rojo para riesgo; sans del sistema y una monoespaciada para terminal; terminal oscura con semáforo de ventana y barra de progreso global. Funciona para tutoriales técnicos y dentro de otros documentos.
- **Apertura emocional:** ilustración vectorial plana, personas o personajes animados, escenas coloridas, como máximo cuatro mensajes por escena y una frase final con marca y dirección.

Elige una; mezclar familias en una pieza se lee como falta de dirección [P].

## 3. Qué evitar (rechazos observados) [E]

- Tarjetas e íconos tipo diapositiva para explicar un procedimiento que se puede mostrar en pantalla real.
- Mosaico de varias pantallas a la vez.
- Fondo abstracto donde el público esperaba un lugar o mapa reconocible.
- Modelos 3D procedurales de personajes sin una prueba previa aprobada.
- Chrome duplicado (portada, barra y título) cuando el video va dentro de un documento que ya los trae.
- Estética genérica de plantilla: mismas tarjetas grises con barra de color, sin ninguna decisión propia. Revisa que haya al menos una elección de forma, color o movimiento justificada por el mensaje [P].

## 4. Legibilidad y accesibilidad visual

- Contraste de texto sobre fondo de al menos 4,5:1 para texto normal (criterio WCAG 1.4.3, no leído en esta sesión: verifica en la fuente oficial antes de citar) [P].
- Tamaño de texto mínimo según el dispositivo destino: lo que se lee en un monitor no se lee en un móvil; en vertical el texto ocupa menos de la mitad del ancho de lo que parece [P]. Comprueba con un fotograma a tamaño real del destino.
- No transmitas información solo por color (rojo/verde): agrega forma, texto o posición [P].
- Evita destellos de más de tres por segundo (WCAG 2.3.1, no leído) [P].
- Subtítulos: franja reservada, contraste alto, máximo dos líneas (`audio-y-subtitulos.md`).

## 5. Personajes y mascotas

Decide pronto si habrá un presentador animado: un personaje 2D articulado reutilizable es más controlable que generar cada plano (`consistencia.md`). Define su voz (tono, velocidad) y sus huecos de silencio si lo narra una persona en vivo [E]. Una voz de personaje se obtiene transformando una voz base (tono y formante), no se promete un acento que el servicio no tiene [E].

## 6. Cómo comprobar la dirección

- Cada escena se contrasta con la ficha: ¿paleta, tipografía y movimiento coinciden?
- Pasa la hoja de contactos (`scripts/contact_sheet.py`): ¿parece una sola pieza?
- Una persona ajena a la producción mira 3 fotogramas sin contexto y dice de qué trata y qué familia ve [P].
- Lo que no se puede verificar sin ojos humanos (gusto, tono, identidad) se declara (`validacion.md`).
