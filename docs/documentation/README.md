# Documentación y seguimiento — Funding Finder

**Reto:** AI Agents for Founders Challenge — HETIC 2026
**Fecha límite de envío:** 18 de diciembre de 2026, 17:00 CET
**Última actualización:** 12 de diciembre de 2026
**Rama de trabajo:** `main`
**Estado general:** documentación técnica base creada y verificada, medición real cerrada; quedan entregables de producto (página y video) y datos externos (plan, sesgos, privacidad).

> Este es el único documento en español del paquete de entrega
> (`docs/documentation/`). Los documentos de arquitectura, instalación y divulgación
> de IA están en inglés para que los jueces puedan evaluarlos directamente. Las guías
> y el material interno en español viven fuera de este paquete.
>
> Índice completo: [`docs/README.md`](../README.md). Contiene la fuente canónica de
> cada tema, las cifras del índice fechadas y la separación entre paquete de entrega
> y material interno.

---

## 1. Cómo usar este documento

1. Cada entregable tiene un **estado**, un **archivo** y un **responsable**.
2. Solo se marca `DONE` cuando el entregable está completo y revisado, no cuando
   “ya existe un borrador”.
3. Los datos que no se pueden verificar en el código se marcan como `TODO` con la
   persona que debe aportarlos. **No se inventan métricas, tokens, ahorros de tiempo,
   planes gratuitos ni garantías de privacidad.**
4. Antes de enviar, revisar la [checklist final](#7-checklist-final-de-envío).

### Estados

| Estado | Significado |
|---|---|
| `DONE` | Completo y verificado. |
| `IN PROGRESS` | Hay trabajo real hecho, pero faltan datos o revisión. |
| `NEEDS REVIEW` | Existe un borrador; otra persona debe validarlo. |
| `TODO` | No empezado o bloqueado por información que falta. |
| `EXTERNAL` | Depende de una acción fuera del repositorio (Devpost, video, Space, cuenta). |

---

## 2. Estado general

### Lo que ya está hecho y verificado

- Pipeline headless real: `retrieve → extract → matching → checkpoint_1 → draft → export`.
- Checkpoint humano con decisiones `accept / edit / reject / add / confirm`.
- Reglas de seguridad en código: `met` solo con evidencia, `not_met` solo con
  contradicción, todo lo demás `unclear`.
- Capa RAG con Chroma + BM25, embeddings remotos o locales, cachés y `doctor`.
- CLI reproducible: `run`, `resume`, `doctor`.
- Tests: `python -m pytest -q` → **84 passed**.
- Smoke test: `python scripts/smoke_test.py` → **Walking skeleton OK**.
- Documentación técnica nueva: arquitectura, instalación y divulgación de IA.
- Diagramas Mermaid exportados a SVG y PNG (12 dic) en
  [`docs/documentation/diagrams/`](diagrams/).
- Medición real de una ejecución completa (12 dic): 26 peticiones, 106.461 tokens,
  0,00 USD y 329,5 s con caché frío; evidencia en
  [`docs/documentation/measurements/`](measurements/).
- Bug de importación de `agent/llm.py` corregido y suite en verde (84 tests, smoke test OK).
- Modelo gratuito caducado (`particle-1:free`) sustituido por
  `muse-ember-1.1:free` + fallback `nemotron-3.5-super-vl:free`.
- Limpieza de documentación (12 dic): índice en [`docs/README.md`](../README.md),
  cifras del índice fechadas y referencia al modelo de pago eliminada de la
  documentación pública.

### Lo que falta para poder enviar

- Verificar planes gratuitos y modelo real usado en la demo.
- Medir el tiempo manual “antes” para el informe de tiempo ahorrado (el “después” ya está medido: 329,5 s).
- Grabar el video de 3 minutos mostrando el checkpoint humano.
- Completar la página de Devpost y la sección de criterio humano.
- Revisar secretos; las referencias públicas a modelos de pago ya se limpiaron (12 dic).
- Verificar que el modelo gratuito documentado sigue disponible (12 dic: `particle-1:free` ya no es gratuito; sustituido por `muse-ember-1.1:free` con fallback `nemotron-3.5-super-vl:free`).

---

## 3. Tabla de seguimiento

| Entregable | Estado | Archivo | Responsable | Qué falta |
|---|---|---|---|---|
| Arquitectura técnica | `DONE` | [`docs/documentation/ARCHITECTURE.md`](ARCHITECTURE.md) | Integrante 2 | Revisión final del equipo; exportar el diagrama Mermaid a imagen para Devpost. |
| Guía de instalación y uso | `DONE` | [`docs/documentation/SETUP.md`](SETUP.md) | Integrante 2 | Probar en una máquina limpia si hay tiempo. |
| Divulgación de IA | `IN PROGRESS` | [`docs/documentation/AI_DISCLOSURE.md`](AI_DISCLOSURE.md) | Integrante 2 | Versión limpia con medición real (12 dic); faltan la confirmación de plan y cerrar privacidad/sesgos, que se siguen en §5. |
| Medición de llamadas y tokens | `DONE` | [`docs/documentation/measurements/`](measurements/) | Integrante 2 | Run `caf433b5`: 26 peticiones, 106.461 tokens, 0,00 USD, 329,5 s, `extraction_status=ok`. Reproducible con `measure_run.py`. |
| Tracker de documentación | `DONE` | `docs/documentation/README.md` | Ambos | Mantenerlo actualizado hasta el envío. |
| README raíz | `NEEDS REVIEW` | [`README.md`](../../README.md) | Integrante 1 | Revisar afirmaciones aspiracionales y enlazar los documentos nuevos. |
| Diagrama de arquitectura (entrega) | `IN PROGRESS` | [`docs/documentation/ARCHITECTURE.md`](ARCHITECTURE.md) + [`diagrams/`](diagrams/) | Integrante 1 | PNG/SVG exportados (12 dic); falta subirlos a Devpost con leyenda legible. |
| Página del proyecto (inglés) | `TODO` | — | Integrante 1 | Redactar problema, solución, cómo funciona y valor para el fundador. |
| Video demo (máx. 3 min) | `TODO` | — | Integrante 1 | Guion, grabación y subida a YouTube/Vimeo; debe mostrar el checkpoint humano. |
| Acceso para pruebas | `EXTERNAL` | Space de Hugging Face | Integrante 2 | Confirmar URL pública, que el Space funcione sin cuenta y que los jueces puedan probarlo gratis. |
| Repositorio público | `NEEDS REVIEW` | repo de GitHub | Ambos | Confirmar que es público, sin secretos y con instrucciones que funcionan. |
| Informe de tiempo ahorrado | `IN PROGRESS` | [`docs/documentation/measurements/`](measurements/) + documento del informe | Integrante 1 + Integrante 2 | “Después” medido (329,5 s); falta el “antes” manual con método y muestra. |
| Sección de criterio humano | `NEEDS REVIEW` | [`docs/documentation/AI_DISCLOSURE.md` §4](AI_DISCLOSURE.md#4-human-judgment-section) | Integrante 1 | Texto final escrito; falta revisión de producto y ejemplos reales de decisiones. |
| Sección de IA responsable | `NEEDS REVIEW` | [`docs/documentation/AI_DISCLOSURE.md` §5](AI_DISCLOSURE.md#5-responsible-ai-section) | Integrante 2 | Datos, privacidad, límites, sesgos y fallos escritos; faltan política de retención y revisión de sesgo. |
| Registro de uso de IA | `NEEDS REVIEW` | [`docs/ai_log.md`](../ai_log.md), [`docs/AI Manifest.md`](../AI%20Manifest.md) | Integrante 1 | Filas y fechas ordenadas y manifiesto completado (12 dic); falta la revisión final de que no falte ninguna herramienta. |
| Limpieza de secretos | `TODO` | repo + video | Integrante 2 | Escanear repo, historial reciente, capturas y video. |
| Verificación de plan gratuito | `TODO` | — | Integrante 2 | Confirmar que todas las claves usadas en runtime son gratuitas o tienen límite de gasto cero. |
| Corrección del bug de `agent/llm.py` | `DONE` | `agent/llm.py` | Integrante 2 | Eliminados el `sys.exit` de importación, el cliente global y la llamada de chat al importar (12 dic); verificado con `py_compile` y la ejecución de medición. |

---

## 4. Reparto de trabajo

### Integrante 1 — Producto, negocio y decisiones humanas

Responsabilidades:

- Definir el problema y el valor para el fundador en una frase.
- Redactar la página del proyecto en inglés.
- Diseñar el guion del video y grabar la demo.
- Completar la sección de **criterio humano**: qué hace el agente, qué decide la
  persona y por qué no se automatiza.
- Definir la línea base del tiempo manual (“antes”) junto con Integrante 2.
- Revisar que el README raíz no prometa funciones que no existen.
- Aportar ejemplos reales de decisiones humanas (editar, rechazar, añadir).

Entregables principales:

- Página de Devpost.
- Video demo.
- Sección de criterio humano.
- README raíz revisado.

### Integrante 2 — Medición, pruebas e IA responsable

Responsabilidades:

- Medir llamadas, tokens y tiempo de ejecución con una corrida real.
- Verificar planes gratuitos, cuotas y modelo real usado.
- Corregir el bug de importación de `agent/llm.py` antes de cualquier medición (`DONE`, 12 dic).
- Ejecutar y documentar la revisión de sesgos y los casos de fallo.
- Revisar privacidad: qué datos salen al proveedor y qué se guarda localmente.
- Mantener tests, CI y la reproducibilidad del setup.
- Escanear secretos en repo y video.

Entregables principales:

- Informe de tiempo ahorrado con método y muestra.
- Divulgación de IA completa.
- Sección de IA responsable completa.
- Evidencia de plan gratuito y de no uso de modelos de pago.

### Ambos

- Revisión cruzada de todos los documentos.
- Prueba final del enlace público como si fueran jueces.
- Envío en Devpost antes del 18 de diciembre a las 17:00 CET.

---

## 5. Información pendiente

| Dato que falta | Para qué se necesita | Quién lo aporta | Dónde se registrará |
|---|---|---|---|
| Plan real y cuota de cada clave | Divulgación de IA / acceso equitativo | Integrante 2 | `docs/documentation/AI_DISCLOSURE.md` §1.1 y §6 |
| Modelo real usado en la demo final | Divulgación de IA | Integrante 1 | `docs/documentation/AI_DISCLOSURE.md` §1 |
| Tiempo manual “antes” | Informe de tiempo ahorrado | Integrante 1 | Documento del informe |
| Número y perfil de personas de prueba | Informe de tiempo ahorrado / IA responsable | Ambos | Documento del informe |
| Licencias y cadencia de las fuentes | IA responsable | Integrante 1 | `docs/documentation/AI_DISCLOSURE.md` §5.1 |
| Política de retención del proveedor | Privacidad | Integrante 2 | `docs/documentation/AI_DISCLOSURE.md` §5.2 |
| Resultado de la revisión de sesgos | IA responsable | Integrante 2 | `docs/documentation/AI_DISCLOSURE.md` §5.4 |
| Confirmación de que el modelo de pago no se usó | Cumplimiento del reto | Integrante 2 | `docs/documentation/AI_DISCLOSURE.md` §6 |
| URL pública del Space y su secreto de modelo | Acceso para pruebas | Integrante 2 | Devpost + README |

---

## 6. Riesgos frente a los criterios del reto

| Criterio | Peso | Evidencia actual | Riesgo / qué falta |
|---|---:|---|---|
| Valor de negocio y tiempo ahorrado | 25% | El agente automatiza búsqueda, extracción y checklist; una ejecución completa está medida (329,5 s, 26 peticiones, 106.461 tokens). | **Medio:** el “después” está medido; falta el “antes” manual para calcular el ahorro. |
| Criterio humano | 20% | Checkpoint real con 5 acciones, decisiones persistidas y reglas que impiden afirmar elegibilidad. | **Medio:** el CLI auto-confirma por defecto; hay que demostrar en el video una revisión humana real. |
| Diseño y fiabilidad del agente | 20% | Pipeline explícito, estados guardados, fallbacks, tests (84) y smoke test. | **Medio:** el bug de importación de `agent/llm.py` ya está corregido; suite (84) y smoke test en verde (12 dic). Falta probar el Space. |
| Frugalidad y acceso | 15% | Uso de modelos gratuitos documentado, cachés, matching por lotes y embeddings locales opcionales. | **Alto:** falta verificar planes/cuotas; la referencia pública al modelo de pago ya se eliminó (12 dic), pero falta confirmar que nunca se usó en una demo. |
| Experiencia de usuario | 10% | CLI claro; el Space de Gradio existe pero no es reproducible desde este repo. | **Medio:** falta probar el Space como juez y documentar el flujo visual. |
| Documentación e IA responsable | 10% | Arquitectura, setup, divulgación y medición creados; tracker en español. | **Medio:** faltan privacidad/retención, revisión de sesgos y confirmar el plan gratuito. |

> Estos riesgos son cualitativos. No son una puntuación estimada ni una predicción del
> jurado.

---

## 7. Checklist final de envío

### Documentación

- [ ] `docs/documentation/ARCHITECTURE.md` revisado por ambos.
- [ ] Diagrama exportado a imagen legible e incluido en Devpost.
- [ ] `docs/documentation/SETUP.md` probado en una máquina limpia (si hay tiempo).
- [ ] `docs/documentation/AI_DISCLOSURE.md` sin `TODO` críticos.
- [ ] `docs/documentation/README.md` actualizado con el estado real del día del envío.
- [ ] README raíz sin promesas de funciones no implementadas.

### Producto y demo

- [ ] Página del proyecto en inglés, con problema, solución y valor.
- [ ] Video de máximo 3 minutos subido a YouTube o Vimeo.
- [ ] El video muestra una ejecución completa y el checkpoint humano.
- [ ] El video muestra una persona editando o rechazando algo, no solo pulsando “OK”.
- [ ] El enlace de pruebas funciona sin cuenta y sin clave propia del juez.
- [ ] El repositorio es público y las instrucciones funcionan.

### Medición y cumplimiento

- [ ] Tiempo “antes” medido con un método explicado.
- [x] Tiempo “después” medido con una ejecución real (329,5 s).
- [x] Llamadas y tokens por ejecución medidos y adjuntos ([`measurements/`](measurements/)).
- [ ] Plan gratuito verificado para todas las claves de runtime.
- [x] Referencia a `openrouter/openai/gpt-4o-mini` eliminada de la documentación pública (12 dic).
- [ ] Confirmado con el equipo que el modelo de pago nunca se usó en una demo o ejecución evaluada.
- [x] Bug de importación de `agent/llm.py` corregido (12 dic).
- [ ] Revisión de sesgos documentada.
- [ ] Privacidad y retención de datos documentadas.
- [ ] Sin claves, tokens ni perfiles privados en repo, docs, capturas o video.
- [ ] Envío realizado antes del 18 de diciembre de 2026, 17:00 CET.

---

## 8. Enlaces rápidos

- [Arquitectura](ARCHITECTURE.md)
- [Instalación y uso](SETUP.md)
- [Divulgación de IA y IA responsable](AI_DISCLOSURE.md)
- [Capa RAG](../rag.md)
- [Registro de uso de IA](../ai_log.md)
- [Resumen de modelos usados](../AI%20Manifest.md)
- [README raíz](../../README.md)
- [Plan del proyecto (inglés)](../AI%20Agents%20for%20Founders%20Challenge%20Project%20Plan.md)
- [Plan del proyecto (español)](../Reto%20AI%20Agents%20for%20Founders%20plan%20del%20proyecto.md)
