# Reto AI Agents for Founders: plan del proyecto

> **Documento interno de planificación (nov 2026).** No forma parte del paquete de
> entrega y algunas ideas cambiaron durante el desarrollo. El comportamiento
> implementado está en
> [`documentation/ARCHITECTURE.md`](documentation/ARCHITECTURE.md). Índice de la
> documentación: [`README.md`](README.md).

Nov 7, 2026 · @Raul

## 1. Qué nos dicen los requisitos

Tienes unas 6 semanas: 9 días antes del lanzamiento del 16 de noviembre y unas 4,5 semanas de periodo de envío hasta el límite del 18 de diciembre a las 17:00 CET. El resumen no incluye criterios de evaluación, así que consulta la página de Devpost. Hasta entonces, asume que los requisitos funcionan como la rúbrica: tiempo ahorrado, criterio humano, transparencia, acceso equitativo e IA responsable.

- **Los entregables valen la mitad de la nota.** Hay 9 elementos de envío (vídeo, diagrama de arquitectura, declaración de IA, informe de tiempo ahorrado y más). Trátalos como paquetes de trabajo, no como un añadido final.
- **Estrecho gana a amplio.** El enunciado dice "un paso concreto". Un agente afilado para una sola tarea superará a un "copiloto para fundadores" que lo hace todo mal.
- **El checkpoint humano debe ser una función central.** Diséñalo dentro del producto, porque es el diferenciador que el reto premia explícitamente.
- **Usar solo modelos gratuitos es una restricción de diseño.** Los límites de uso y los modelos más débiles condicionan la arquitectura, y debes gestionarlos con elegancia.
- **Los jueces deben poder probarlo gratis.** Es la forma más habitual de fallar, porque una clave de API compartida agota su cuota.

## 2. Elegir la idea (esta semana)

Elige con cuatro criterios: la tarea es dolorosa y frecuente, el resultado es verificable, existe un antes/después medible y funciona con modelos gratuitos.

| Idea | Tarea | Checkpoint humano | Por qué encaja |
| --- | --- | --- | --- |
| Seguimiento de competidores | Vigila webs, precios y registros de cambios de la competencia y redacta un informe semanal de diferencias | El fundador confirma qué cambios importan y qué hacer | Fácil citar fuentes, ahorro de tiempo claro |
| Preparación y síntesis de descubrimiento de clientes | Genera guiones de entrevista y agrupa las transcripciones en temas e ideas respaldadas por evidencia | El fundador aprueba las preguntas y valida o rechaza cada tema | Fuerte ángulo de pensamiento crítico: puede señalar preguntas sesgadas y mostrar evidencia contraria |
| Constructor de listas de leads | Convierte la descripción del cliente ideal en una lista de prospectos con fuentes y puntuación, más borradores de mensajes | El fundador revisa la lista y aprueba cada mensaje antes de enviarlo | Muy medible (horas por 50 leads) |
| Agente de preparación para inversores | Construye una lista de inversores objetivo con datos públicos, la ajusta a tu fase y redacta un dosier a medida | El fundador elige los inversores y aprueba el enfoque del pitch | Concreto, pero con menos usuarios potenciales |
| Probador de supuestos | Toma una idea de negocio, extrae los supuestos más arriesgados y busca evidencia que los contradiga | El fundador ordena los supuestos y decide qué probar | Encaja mejor con el lema "la IA libera a los fundadores para pensar" |

**Recomendación:** síntesis de descubrimiento de clientes o el probador de supuestos. Son los más fáciles de defender en la sección de Criterio Humano, porque el agente señala y cuestiona mientras la persona decide. Además necesitan pocos datos externos, así que evitas el scraping y los problemas de APIs. El seguimiento de competidores es la opción más segura en tiempo ahorrado medible.

Elige una antes del 10 de noviembre y escribe un enunciado del problema de una frase. Por ejemplo: "Los fundadores tardan unas 6 horas en convertir 5 entrevistas en conclusiones. Nuestro agente lo hace en 20 minutos más un paso de revisión."

## 3. Opciones de arquitectura

La opción A, un pipeline por etapas con puertas de aprobación, es el punto de partida recomendado.

### Opción A: pipeline por etapas con puerta de aprobación (recomendada)

1. Entrada
2. Extraer o planificar
3. **Checkpoint humano 1**
4. Recuperar y analizar, con fuentes
5. Redactar
6. **Checkpoint humano 2**
7. Exportar

- Python más LangGraph (su función de interrupción y reanudación está pensada para human-in-the-loop), o una máquina de estados sencilla si quieres menos dependencias.
- Interfaz en Streamlit o Gradio, con botones de aprobar, editar y rechazar.
- Alojado gratis en Hugging Face Spaces o Streamlit Community Cloud.

### Opción B: flujo no-code o low-code (n8n autoalojado o similar)

- Lo más rápido de construir, y una exportación del flujo cumple con el envío. La puerta humana es un formulario o un nodo de aprobación.
- Más débil en interfaz propia, visualización de evidencias y pruebas. El autoalojamiento gratuito también complica el acceso de los jueces.

### Opción C: multiagente (investigador, crítico, redactor)

- Impresiona, pero multiplica las llamadas y el uso de tokens, lo que perjudica en planes gratuitos. Úsala solo si una pasada del crítico mejora claramente el resultado.
- Versión económica: un generador y después un verificador que contrasta cada afirmación con su fuente.

### Capa de modelos (solo gratuitos)

- Planes gratuitos de APIs comerciales (Gemini, Mistral, Groq, modelos gratuitos de OpenRouter), o modelos de pesos abiertos (Llama, Qwen, Mistral, Gemma) en local con Ollama o alojados en un servicio de inferencia gratuito.
- Usa un **envoltorio agnóstico del proveedor** (LiteLLM o una clase propia) para cambiar de modelo cuando cambie una cuota o un modelo. Los límites gratuitos cambian a menudo, así que verifica los actuales antes de decidir.
- Añade una **cadena de respaldo**: modelo principal, luego otro proveedor, luego un modelo local pequeño.
- Deja que los jueces **peguen su propia clave de API gratuita**, o ofrece un modo demo con ejecuciones pregrabadas. Nunca publiques tu clave.

### Patrones de fiabilidad

- Salidas estructuradas (esquemas JSON) con validación y reintento.
- Cada afirmación lleva un campo `source` (una URL, o una cita de la transcripción con marca de tiempo), que la interfaz muestra a su lado.
- Caché, además de procesamiento por lotes o por fragmentos para respetar los límites de uso.
- Un registro de ejecución con llamadas y tokens por ejecución, que necesitas de todos modos para la Declaración de IA.

### Recuperación de información

DuckDuckGo o SearXNG para búsqueda, un plan gratuito de Tavily si lo necesitas, y embeddings locales (sentence-transformers) con un almacén vectorial sencillo (Chroma o FAISS) para documentos.

## 4. Proceso de desarrollo y calendario

Envía el 17 de diciembre, un día antes del límite del 18 de diciembre a las 17:00 CET.

| Fechas | Fase | Resultado |
| --- | --- | --- |
| 7-15 nov | Descubrir | Idea elegida. 3-5 entrevistas cortas con fundadores reales sobre el problema. Medición base con cronómetro de la tarea manual (tu "antes"). Prueba técnica: probar 2-3 modelos gratuitos con una entrada de ejemplo. |
| 16-22 nov | Esqueleto funcional | Flujo completo de extremo a extremo con una interfaz básica, incluido un checkpoint humano operativo, aunque la calidad sea irregular. Repositorio creado, con `.env` fuera de git. |
| 23 nov-4 dic | Calidad y funciones clave | Iteración de prompts sobre un pequeño conjunto de pruebas, visualización de fuentes, cadena de respaldo, gestión de errores, caché. Crear 5-10 casos de prueba con resultados esperados. |
| 5-10 dic | Evaluar y medir | Que 3-5 fundadores o estudiantes lo usen. Registrar el tiempo ahorrado y anotar casos de fallo y observaciones de sesgo (alimentan la sección de IA Responsable). Desplegar el enlace público y probarlo como lo haría un desconocido. |
| 11-15 dic | Empaquetar | Diagrama de arquitectura, README con instrucciones de instalación, Declaración de IA, Informe de Tiempo Ahorrado, secciones de Criterio Humano e IA Responsable, y después el vídeo de demo. |
| 16-17 dic | Margen y envío | Enviar el 17 de dic. Revisión final de secretos en el repositorio y el vídeo. |

Declara desde el primer día el uso de IA para programar llevando un registro sencillo de qué herramientas usaste y para qué. Anota también cada modelo que pruebes, ya que la declaración exige el plan usado y los tokens o llamadas por ejecución.

## 5. Lista de entregables (empieza pronto)

- [ ] **Página del proyecto (en inglés):** problema, solución, cómo funciona
- [ ] **Vídeo de demo (3 min máx.):** una ejecución completa que incluya el checkpoint humano. Guionízalo como problema, ejecución del agente, la persona cambia o rechaza algo, resultado
- [ ] **Acceso para pruebas:** enlace desplegado, con una vía gratuita para los jueces
- [ ] **Repositorio público:** instrucciones de instalación y sin secretos
- [ ] **Diagrama de arquitectura:** flujo, modelos, flujo de datos y dónde interviene la persona
- [ ] **Declaración de IA:** cada modelo y herramienta, su función, el plan gratuito o de pesos abiertos, y llamadas o tokens por ejecución
- [ ] **Informe de tiempo ahorrado:** antes y después, medido con personas reales si es posible
- [ ] **Sección de Criterio Humano:** qué hace el agente, qué decide la persona y por qué no debería automatizarse
- [ ] **Sección de IA Responsable:** datos usados, privacidad, limitaciones, sesgos, casos de fallo

## 6. Errores que evitar y próximos pasos

- **Cuota agotada durante la evaluación.** Añade un modo demo y soporte para que cada juez use su propia clave.
- **Ahorro de tiempo inventado.** Mide ejecuciones reales y, si estimas, muestra el método.
- **Un checkpoint humano de cartón piedra.** Si la persona solo puede pulsar "OK", cuenta poco. Haz que edite, ordene o cuestione algo.
- **Resultados no verificables.** Muestra las fuentes junto a cada afirmación y di "fuente no encontrada" en lugar de dejar que el modelo adivine.
- **Exceso de alcance.** Recorta funciones, no documentación.
- **Uso de pago oculto.** Una sola llamada de pago accidental durante las pruebas puede suponer la descalificación. Revisa la facturación de cada proveedor y usa claves con límite de gasto en cero.

### Próximos pasos

- [ ] Elegir una idea y escribir el enunciado del problema en una frase (antes del 10 de nov)
- [ ] Arquitectura detallada y diagrama para la idea elegida
- [ ] Plan de prompts y de evaluación
- [ ] Estructura del repositorio y tareas del primer sprint
- [ ] Borradores de las secciones del envío
