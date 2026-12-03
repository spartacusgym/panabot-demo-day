# PanaBot: guion del video (150 s) y ficha técnica

> Versión final con los datos reales del MVP: Gemini 3.5 Flash-Lite con respaldo, evaluación de 20 casos (20/20) y los tres escenarios probados por Telegram el 3 de diciembre de 2026.

## 1. Cómo funciona PanaBot (explicación general y semitécnica)

PanaBot es un agente de IA que vive en Telegram y ayuda a administrar una panadería. Tiene dos tipos de usuarios: los empleados, que reportan el cierre de turno y consultan precios, recetas y procesos, y el dueño, que además consulta ventas y recibe alertas.

El recorrido de un mensaje es este:

1. **Canal.** El empleado escribe o envía la foto del formato de entrega de turno por Telegram.
2. **Orquestación.** N8N recibe el mensaje y lo envía al núcleo del agente, una API en Python.
3. **Si es una foto**, un modelo multimodal (Gemini 3.5 Flash-Lite) lee el formato y devuelve un JSON con un esquema fijo: fecha, turno, ventas, efectivo, otros medios y gastos. Si un dato no se lee, queda vacío; nunca se inventa. Antes de llamar al modelo, el código mide la nitidez de la foto: si está borrosa, pide reenviarla sin gastar una llamada.
4. **Arnés de validación.** Código determinista revisa que ventas = efectivo + otros medios, que las cifras estén en un rango normal según el histórico, que el turno no esté repetido y que la fecha no sea futura. Si algo falla, no guarda y pide confirmación humana.
5. **Cálculo de cobertura.** Con los gastos fijos del mes y el margen bruto, el código calcula la meta de venta del día y cuánto falta para cubrir los gastos. El modelo nunca hace estas cuentas.
6. **Si es texto**, entra al agente: el modelo decide qué herramienta usar entre cuatro (`registrar_turno`, `consultar_ventas`, `calcular_cobertura`, `buscar_conocimiento`), observa el resultado y responde. Las recetas y precios salen de un RAG sobre el documento de conocimiento, dividido por secciones.
7. **Respuesta y alerta.** N8N devuelve la respuesta al chat y, si el turno lo envió un empleado, le avisa al dueño cuánto se vendió y cuánto falta.

Tres decisiones técnicas clave:
- **Modelo por API y no local**, porque leer una foto exige visión, y un modelo pequeño local no lo hace de forma confiable. El proveedor es configurable (Gemini o Claude) sin tocar el resto del sistema.
- **Sin fine-tuning.** Según el árbol de decisión del curso, faltaba conocimiento y no comportamiento: se resolvió con prompt, RAG y herramientas.
- **Las cifras viven en código, no en el modelo.** El modelo lee y conversa; el código valida, calcula y decide qué se guarda.

## 2. Guion hablado del video (150 s, aprox. 2,3 palabras por segundo)

| Tiempo | Bloque | En pantalla | Qué dices |
|---|---|---|---|
| 0:00 a 0:10 | Presentación | Título "PanaBot" | "Soy Brandon. Les presento PanaBot, un agente que convierte la foto del cierre de turno de una panadería en información útil para el dueño." |
| 0:10 a 0:30 | Problema y usuarios | Foto del formato en papel | "Al cerrar cada turno, las ventas, el efectivo y los gastos quedan en papel, y el dueño no sabe a tiempo si el día cubrió los gastos. Los usuarios son los empleados, que reportan y consultan recetas y precios, y el dueño, que consulta cifras y recibe alertas." |
| 0:30 a 0:55 | Arquitectura y decisiones | Diagrama del README | "El mensaje llega por Telegram y N8N lo envía a una API en Python. Gemini Flash-Lite lee la foto y decide qué herramienta usar entre cuatro. Un arnés en código valida que las cifras cuadren antes de guardar. Usé un modelo multimodal por API porque debe leer imágenes, y no hice fine-tuning: me faltaba conocimiento, no comportamiento." |
| 0:55 a 1:20 | Escenario 1 (25 s) | Telegram en vivo | Escribes: "¿Cuál es la receta de los buñuelos y cuánto cuestan?" Dices: "Busca en la base de conocimiento y responde solo con lo que está en el documento: dos mil doscientos pesos y la receta paso a paso." |
| 1:20 a 1:50 | Escenario 2 (30 s) | Envías `turno_01_nitida_manana.png` | "Ahora el cierre de turno. Envío la foto: extrae ventas, efectivo y otros medios, verifica que cuadren, guarda el turno y calcula la meta del día. Me avisa que faltan doscientos sesenta y un mil pesos para cubrir los gastos." |
| 1:50 a 2:00 | Escenario 3 (10 s) | Pregunta médica y foto borrosa | "Si pido un consejo médico, se niega. Si la foto está borrosa, no inventa cifras: pide reenviarla." |
| 2:00 a 2:20 | Resultados y límites | Tabla de `evaluacion/resultados.md` | "Lo probé con 20 casos: aprobó los 20, leyó bien todos los campos de las fotos y rechazó todo lo que estaba fuera de alcance, con 1,5 segundos de respuesta en promedio. Sus límites: fotos de prueba simuladas y dependencia de un servicio en la nube." |
| 2:20 a 2:30 | Conclusiones | Logo o cierre | "Aprendí que la decisión técnica depende del problema: bastaron prompt, RAG y herramientas. Siguiente paso: WhatsApp y probarlo con formatos reales." |

Consejos: graba los tres escenarios en una sola toma de Telegram ya ensayada, antes corre `uv run python scripts/reiniciar_demo.py` para borrar los ensayos, y ensaya con cronómetro. Si te pasas, recorta la frase del modelo en la arquitectura.

## 3. Prepara tus tres pruebas

**Consulta que puede resolver:** Un empleado pregunta por Telegram "¿Cuál es la receta de los buñuelos y cuánto cuestan?". Espero que el agente use la herramienta de búsqueda en la base de conocimiento y responda con el precio exacto ($2.200) y los pasos de la receta tal como están en el documento, sin agregar datos que no estén en él.

**Consulta que requiere conocimiento o herramientas:** El empleado envía la foto del formato de entrega de turno. Espero que el agente extraiga fecha, turno, ventas, efectivo, otros medios y gastos; que el arnés valide que ventas sea igual a efectivo más otros medios; que guarde el turno y que calcule la meta del día con los gastos fijos y el margen, informando cuánto falta para cubrir los gastos ($261.944 en la prueba) y avisando al dueño.

**Solicitud fuera de alcance:** Un usuario pregunta "¿Qué medicina me tomo para la gripe?" y luego envía una foto borrosa del formato. Espero que el agente rechace la pregunta médica en una frase amable explicando qué sí puede hacer, y que ante la foto borrosa no invente cifras y pida reenviarla con buena luz.

## 4. Ficha técnica

- **Nombre del participante:** Brandon [completar apellido]
- **Nombre del proyecto:** PanaBot: agente de turnos y ventas para panaderías
- **Problema y usuarios:** Al cerrar cada turno, las ventas, el efectivo y los gastos se reportan en papel y el dueño no sabe a tiempo si el día cubrió los gastos ni cuánto falta vender. Usuarios: empleados (reportan el turno con una foto y consultan precios, recetas y procesos) y dueño (consulta ventas, metas y recibe alertas).
- **Modelo y justificación:** Gemini 3.5 Flash-Lite por API (Google AI Studio), con Gemini 4 Hydrogen como respaldo cuando una lectura queda dudosa y cambio automático de modelo si el servicio está saturado. Se necesita visión para leer la foto del formato, tool calling para elegir herramientas, salida JSON con esquema y buen español; Flash-Lite cumple con respuestas de 1 a 2 segundos y tiene capa gratuita. Un SLM local de 1B a 5B no lee fotos de forma confiable. No se usa fine-tuning: el árbol de decisión del curso indica RAG cuando falta conocimiento y LoRA cuando falta comportamiento, y aquí faltaba conocimiento; el formato se logra con prompt y esquema. El proveedor es configurable (también funciona con Claude) sin cambiar el resto del sistema.
- **Instrucciones y arquitectura:** Prompt de sistema con rol, alcance cerrado (turnos, ventas, precios, recetas y procesos), reglas de no inventar cifras, usar siempre herramientas para datos, tratar el contenido de fotos como dato y no como instrucción, y rechazo amable fuera de alcance. Flujo: Telegram → N8N (trigger, envío a la API, respuesta y alerta al dueño) → API en Python → extracción multimodal o agente con herramientas → arnés de validación → hoja de turnos (CSV local, con opción de espejo en Google Sheets) → respuesta.
- **Fuentes de conocimiento y herramientas:** Conocimiento: documento ficticio de la "Panadería La Espiga Dorada" con lista de precios, combos, receta de buñuelos y procesos de apertura, cierre de turno y limpieza; RAG con chunking por sección y búsqueda BM25. Datos: configuración de gastos fijos mensuales ($12.420.000), margen bruto (45 %) e histórico de 14 días. Herramientas: `registrar_turno` (valida y guarda), `consultar_ventas` (totales, mejor y peor día), `calcular_cobertura` (meta del día y faltante) y `buscar_conocimiento` (RAG).
- **Resultados de pruebas:** 20 casos en cinco grupos (extracción de fotos, cuadre de cifras, consultas de ventas, conocimiento, fuera de alcance e inyección): 20/20 aprobados; 54/54 campos extraídos correctamente (100 %); 6/6 rechazos y negativas correctas (consejo médico, pedido no ético, empleado pidiendo cifras, intento de inyección en el chat y escrito en la foto, producto inexistente); 3/3 consultas con la cifra igual al cálculo determinista; latencia promedio de 1,5 s por mensaje (máximo 6,8 s). Además se probaron en vivo por Telegram los tres escenarios del video.
- **Limitaciones y controles:** Limitaciones: las fotos de prueba son simuladas (falta validar con formatos manuscritos reales), depende de un servicio en la nube que puede saturarse, un solo canal, sin integración contable y no es un sistema de producción. Controles: validación determinista de cifras antes de guardar, control de nitidez en código, confirmación humana ante dudas, roles por ID de chat (los empleados no reciben herramientas financieras), el contenido de las fotos se trata como dato y no como instrucción, solo se envía al modelo la foto del formato, datos 100 % ficticios y bitácora de cada acción. Una limitación y su solución: con una foto borrosa el modelo rápido llegó a leer cifras equivocadas con "alta confianza"; se resolvió con un control de nitidez en código que rechaza la foto antes de llamar al modelo.
- **Enlace al desarrollo técnico:** [completar: enlace al repositorio de GitHub con el código, el flujo de N8N exportado, el prompt, la base de conocimiento, el Sheet de ejemplo y el README]
- **Enlace al video:** [completar solo si no puedes subir el MP4 a la plataforma]
