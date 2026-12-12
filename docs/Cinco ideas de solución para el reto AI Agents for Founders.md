# Cinco ideas de solución para el reto AI Agents for Founders

> **Documento interno de ideación (nov 2026).** No forma parte del paquete de
> entrega. La idea elegida y su implementación están en
> [`documentation/ARCHITECTURE.md`](documentation/ARCHITECTURE.md). Índice:
> [`README.md`](README.md).

Nov 8, 2026 · @Raul

## Introducción

Cinco posibles soluciones para el reto, con una mezcla de niveles de riesgo. Cada una incluye qué hace, cuál sería el checkpoint humano, sus limitaciones, qué tan común es, los sumideros de tiempo más probables y casos de uso.

Las valoraciones de "qué tan común es" son juicios propios basados en el tipo de proyectos que suelen aparecer en hackatones de IA, no datos de ediciones anteriores de este reto.

## 1. Sintetizador de entrevistas con clientes

**Qué hace:** el fundador sube transcripciones o notas de entrevistas. El agente las agrupa en temas, vincula cada tema con citas literales y señala dónde los entrevistados se contradijeron. También puede revisar el guion de entrevista para detectar preguntas sesgadas.

**Checkpoint humano:** el fundador acepta, fusiona, divide o rechaza cada tema, y marca qué ideas cree realmente.

**Limitaciones:** los modelos gratuitos pequeños tienen dificultades con transcripciones largas, así que hace falta dividirlas en fragmentos. La exactitud de las citas debe verificarse en código. Solo ve lo que el fundador recogió, así que no puede decirte a quién no has entrevistado.

**Qué tan común es:** bastante común. "Resumir reuniones y entrevistas" es de lo primero que construye la gente.

**Sumideros de tiempo:** los formatos de transcripción (el audio queda fuera salvo que añadas transcripción gratuita), mantener estables los temas entre ejecuciones y crear un conjunto de pruebas con entrevistas realistas.

**Casos de uso:** descubrimiento de clientes, investigación de usuarios antes de un pivote, validación en fase pre-semilla.

## 2. Probador de supuestos

**Qué hace:** el fundador describe la idea. El agente extrae los supuestos implícitos (cliente, problema, disposición a pagar, canal), propone cuáles son los más arriesgados, busca primero evidencia en contra, con fuentes, y sugiere la prueba real más barata.

**Checkpoint humano:** dos. El fundador ordena los supuestos y luego da un veredicto con una justificación escrita para cada uno.

**Limitaciones:** la calidad de la búsqueda web lo limita, y los modelos gratuitos pueden producir supuestos genéricos. "No se encontró evidencia" puede confundirse con "es falso". No sustituye hablar con clientes.

**Qué tan común es:** moderadamente poco común. Muchos equipos construyen "validadores de ideas", pero pocos los diseñan para llevar la contraria al fundador.

**Sumideros de tiempo:** conseguir que la búsqueda devuelva contraevidencia real, la verificación de fuentes y juzgar la calidad de los resultados sin una verdad de referencia.

**Casos de uso:** ideación, descubrimiento temprano de clientes, decidir qué probar primero.

## 3. Seguimiento de cambios de la competencia

**Qué hace:** el fundador enumera a sus competidores. El agente revisa sus páginas de precios, registros de cambios y ofertas de empleo, detecta cambios y redacta un informe semanal sobre qué cambió y por qué podría importar.

**Checkpoint humano:** el fundador marca qué cambios importan y decide cómo responder. El agente nunca actúa por su cuenta.

**Limitaciones:** muchos sitios bloquean el scraping o cargan el contenido con JavaScript. Detectar un cambio es fácil, pero juzgar si importa es difícil. Necesita ejecuciones programadas, que son incómodas en alojamiento gratuito.

**Qué tan común es:** muy común. Es un proyecto estándar de "monitorizar y resumir".

**Sumideros de tiempo:** la fiabilidad del scraping, el ruido (la mayoría de los cambios en una página son irrelevantes) y mostrar una semana de datos dentro de un vídeo de 3 minutos. El scraping también conlleva riesgo con los términos de servicio.

**Casos de uso:** salida al mercado, decisiones de precios, actualizaciones para inversores.

## 4. Sparring de preguntas de inversores

**Qué hace:** el fundador sube una presentación y algunos documentos de apoyo. El agente genera las preguntas más duras que podría hacer un inversor, cada una vinculada a la diapositiva o afirmación exacta que la provoca. El fundador escribe una respuesta y el agente la critica: ¿es concreta?, ¿coincide con los documentos?, ¿qué evidencia falta?

**Checkpoint humano:** el fundador escribe y revisa las respuestas, y decide qué debilidades corregir antes de presentar.

**Limitaciones:** el principal modo de fallo son las preguntas genéricas. El agente no tiene conocimiento real de inversores, así que debe presentar las preguntas como práctica y no como predicción. Criticar respuestas exige más capacidad de la que tiene un modelo pequeño.

**Qué tan común es:** poco común como ensayo interactivo, aunque el "feedback sobre pitch decks" sí es común.

**Sumideros de tiempo:** conseguir que las preguntas sean específicas de los documentos, el diseño de la interacción del bucle de práctica y el análisis de las presentaciones. Una buena demo es fácil de montar, pero evaluar la calidad es difícil.

**Casos de uso:** preparación para inversores, práctica para el demo day, solicitudes a aceleradoras.

## 5. Buscador de convocatorias de financiación

**Qué hace:** el fundador describe la startup y su fase. El agente busca convocatorias públicas (subvenciones, aceleradoras, concursos), lee los requisitos de elegibilidad y produce una lista corta con una checklist por convocatoria: qué criterios se cumplen, cuáles no están claros y qué documentos hacen falta.

**Checkpoint humano:** el fundador confirma la lectura de elegibilidad de cada convocatoria y decide a cuáles presentarse. El agente nunca debe afirmar que "cumples los requisitos".

**Limitaciones:** las convocatorias cambian y se cierran, por lo que los datos obsoletos son un riesgo real. El texto de elegibilidad suele ser ambiguo o estar en distintos idiomas y formatos. Solo es tan bueno como las fuentes a las que puedas acceder de forma legal y fiable.

**Qué tan común es:** poco común, y ahí está parte de su atractivo, aunque se solapa con las herramientas de "buscador de subvenciones".

**Sumideros de tiempo:** encontrar fuentes de datos gratuitas y fiables, el scraping y el análisis de PDF, mantener los datos al día y verificar los plazos. El trabajo pesado con datos puede devorar el calendario.

**Casos de uso:** financiación temprana, fundadores estudiantes, financiación no dilutiva.

## Comparativa y recomendación

| Idea | Dificultad de construcción | Encaje con modelos gratuitos | Facilidad de medir el ahorro de tiempo | Ángulo de pensamiento crítico | Alojamiento para jueces |
| --- | --- | --- | --- | --- | --- |
| Sintetizador de entrevistas | Media | Media | Alta | Alto | Fácil |
| Probador de supuestos | Media | Media | Media | Muy alto | Fácil |
| Seguimiento de la competencia | Media-alta | Alto | Alta | Medio | Más difícil (programación, scraping) |
| Sparring de inversores | Media | Bajo-medio | Media | Muy alto | Fácil |
| Buscador de convocatorias | Alta | Medio | Alta | Medio | Medio |

**Recomendación:** si buscas el premio al pensamiento crítico con el menor riesgo técnico, elige la 1 o la 2. La 4 es la más memorable en una demo, pero la más arriesgada en calidad. La 3 y la 5 son las más seguras en ahorro de tiempo medible, pero tienen la infraestructura de datos más pesada.
