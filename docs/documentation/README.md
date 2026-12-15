# Documentación y seguimiento — Funding Finder

**Reto:** AI Agents for Founders Challenge — HETIC 2026
**Fecha límite de envío:** 18 de diciembre de 2026, 23:00 CET (17:00 EST en Devpost). Objetivo interno: 17:00 CET.
**Última actualización:** 15 de diciembre de 2026
**Rama de trabajo:** `main`
**Estado general:** documentación técnica base creada y verificada, medición real cerrada; quedan entregables de producto (página) y datos externos (acceso al Space y retención del proveedor).

> Este es el único documento en español del paquete de entrega
> (`docs/documentation/`). Los documentos de arquitectura, instalación y divulgación
> de IA están en inglés para que los jueces puedan evaluarlos directamente.
>
> Índice completo y fuente canónica de cada tema: [`README.md`](../../README.md).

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
- Tests: `python -m pytest -q` → **85 passed**.
- Smoke test: `python scripts/smoke_test.py` → **Walking skeleton OK**.
- Documentación técnica nueva: arquitectura, instalación y divulgación de IA.
- UI de Gradio (`app.py`) que ejecuta el mismo agente que la CLI, con checkpoint
  humano y criterios con evidencia (13 dic).
- Diagramas Mermaid exportados a SVG y PNG (12 dic) en
  [`docs/documentation/diagrams/`](diagrams/).
- Medición real de una ejecución completa (12 dic): 26 peticiones, 106.461 tokens,
  0,00 USD y 329,5 s con caché frío; evidencia en
  [`docs/documentation/measurements/`](measurements/).
- Informe de tiempo ahorrado (15 dic): “después” medido (329,5 s) y “antes” estimado
  por desglose de pasos (381 min), con el checkpoint humano dentro del cálculo;
  ahorro del 95,4 %. Ver [`TIME_SAVED.md`](TIME_SAVED.md).
- Bug de importación de `agent/llm.py` corregido y suite en verde (85 tests, smoke test OK).
- Modelo gratuito caducado (`particle-1:free`) sustituido por
  `muse-ember-1.1:free` + fallback `nemotron-3.5-super-vl:free`.
- Limpieza de documentación (12 dic): índice en el README raíz,
  cifras del índice fechadas y referencia al modelo de pago eliminada de la
  documentación pública.

### Lo que falta para poder enviar

El detalle de cada pendiente, con responsable y destino, está en
[Información pendiente](#5-información-pendiente); la lista accionable, en
[Checklist final de envío](#7-checklist-final-de-envío).

---

## 3. Tabla de seguimiento

| Entregable | Estado | Archivo | Responsable | Qué falta |
|---|---|---|---|---|
| Arquitectura técnica | `DONE` | [`docs/documentation/ARCHITECTURE.md`](ARCHITECTURE.md) | Integrante 2 | Revisión final del equipo; exportar el diagrama Mermaid a imagen para Devpost. |
| Guía de instalación y uso | `DONE` | [`docs/documentation/SETUP.md`](SETUP.md) | Integrante 2 | Probar en una máquina limpia si hay tiempo. |
| Divulgación de IA | `IN PROGRESS` | [`docs/documentation/AI_DISCLOSURE.md`](AI_DISCLOSURE.md) | Integrante 2 | Confirmación del equipo de uso gratuito/open-weight añadida (15 dic); faltan los IDs exactos del modelo de la demo y de Copilot (no expuesto en la sesión), además de cerrar retención del proveedor. |
| Medición de llamadas y tokens | `DONE` | [`docs/documentation/measurements/`](measurements/) | Integrante 2 | Run `caf433b5`: 26 peticiones, 106.461 tokens, 0,00 USD, 329,5 s, `extraction_status=ok`. Reproducible con `measure_run.py`. |
| Tracker de documentación | `DONE` | `docs/documentation/README.md` | Ambos | Mantenerlo actualizado hasta el envío. |
| README raíz | `NEEDS REVIEW` | [`README.md`](../../README.md) | Integrante 1 | Revisar afirmaciones aspiracionales y enlazar los documentos nuevos. |
| Diagrama de arquitectura (entrega) | `IN PROGRESS` | [`docs/documentation/ARCHITECTURE.md`](ARCHITECTURE.md) + [`diagrams/`](diagrams/) | Integrante 1 | PNG/SVG exportados (12 dic); falta subirlos a Devpost con leyenda legible. |
| Página del proyecto (inglés) | `TODO` | — | Integrante 1 | Redactar problema, solución, cómo funciona y valor para el fundador. |
| Video demo (máx. 3 min) | `TODO` | — | Integrante 1 | Guion, grabación y subida a YouTube/Vimeo; debe mostrar el checkpoint humano. Declarar SpeechGen (voz), Mubert (música) y Higgsfield Magi-2 (grafo final) en la descripción del vídeo; ya están registrados en `docs/ai_log.md`. La música de Mubert exige atribución: incluir `Music generated by Mubert https://mubert.com/render` en la descripción. |
| Acceso para pruebas | `EXTERNAL` | Space de Hugging Face | Integrante 2 | Redesplegar el Space con la nueva UI (`app.py` + `agent/` + `src/rag/` + `requirements-space.txt`) y confirmar URL pública sin cuenta. |
| Repositorio público | `NEEDS REVIEW` | repo de GitHub | Ambos | Confirmar que es público, sin secretos y con instrucciones que funcionan. |
| Informe de tiempo ahorrado | `NEEDS REVIEW` | [`TIME_SAVED.md`](TIME_SAVED.md) + [`measurements/`](measurements/) | Integrante 1 + Integrante 2 | Borrador completo (15 dic): “después” medido y “antes” por desglose de pasos con supuestos explícitos y sensibilidad (±30 %). Falta que Integrante 1 valide los tiempos unitarios y que se confirme la cifra con una persona de prueba. |
| Sección de criterio humano | `NEEDS REVIEW` | [Human judgment section in `docs/documentation/AI_DISCLOSURE.md`](AI_DISCLOSURE.md#4-human-judgment-section) · [`HUMAN_JUDGMENT_EVIDENCE.md`](HUMAN_JUDGMENT_EVIDENCE.md) | Integrante 1 | Archivo de evidencias finalizado con caso real de `reject` en el vídeo demo (01:12–01:22, con rationale y reporte generado). Quedan revisión final de producto y, opcionalmente, publicar el JSON del run o un caso `edit`/`add`; el vídeo además revela que el rationale se conserva entre oportunidades. |
| Sección de IA responsable | `NEEDS REVIEW` | [Responsible AI section in `docs/documentation/AI_DISCLOSURE.md`](AI_DISCLOSURE.md#5-responsible-ai-section) | Integrante 2 | Datos, privacidad, límites y fallos escritos; auditoría de sesgos publicada; falta revisar retención del proveedor. |
| Registro de uso de IA | `NEEDS REVIEW` | [`docs/ai_log.md`](../ai_log.md) | Integrante 1 | Filas y fechas ordenadas (15 dic), incluidas las herramientas del vídeo (SpeechGen, Mubert, Higgsfield Magi-2); falta la revisión final de que no falte ninguna herramienta. |
| Limpieza de secretos | `TODO` | repo + video | Integrante 2 | Escanear repo, historial reciente, capturas y video. |
| Uso gratuito de modelos y herramientas | `DONE` | [`docs/documentation/AI_DISCLOSURE.md`](AI_DISCLOSURE.md) ([Plan used](AI_DISCLOSURE.md#11-plan-used) y [Equal Access AI Policy](AI_DISCLOSURE.md#6-equal-access-ai-policy)) | Equipo | Confirmación del equipo (15 dic): solo free tiers u open-weight; no se usaron planes, modelos o créditos de pago. |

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
- Declaración del equipo: uso de herramientas/modelos gratuitos u open-weight, sin planes ni créditos de pago.

### Ambos

- Revisión cruzada de todos los documentos.
- Prueba final del enlace público como si fueran jueces.
- Envío en Devpost antes del 18 de diciembre a las 17:00 CET.

---

## 5. Información pendiente

| Dato que falta | Para qué se necesita | Quién lo aporta | Dónde se registrará |
|---|---|---|---|
| Modelo real usado en la demo final | Divulgación de IA | Integrante 1 | [`docs/documentation/AI_DISCLOSURE.md` — Runtime models and providers](AI_DISCLOSURE.md#1-runtime-models-and-providers) |
| ID del modelo de Copilot usado en esta sesión | Divulgación de herramientas de IA | Integrante 2 | `docs/ai_log.md` |
| Unidad de tiempo manual validada por una persona de prueba | Informe de tiempo ahorrado / IA responsable | Ambos | [`TIME_SAVED.md`](TIME_SAVED.md) ([The same task at three levels of effort](TIME_SAVED.md#21-the-same-task-at-three-levels-of-effort) y [Assumptions and what would change the number](TIME_SAVED.md#6-assumptions-and-what-would-change-the-number)) |
| Licencias y cadencia de las fuentes | IA responsable | Integrante 1 | [`docs/documentation/AI_DISCLOSURE.md` — Data used](AI_DISCLOSURE.md#51-data-used) |
| Política de retención del proveedor | Privacidad | Integrante 2 | [`docs/documentation/AI_DISCLOSURE.md` — Privacy](AI_DISCLOSURE.md#52-privacy) |
| URL pública del Space y su secreto de modelo | Acceso para pruebas | Integrante 2 | Devpost + README |

---

## 6. Riesgos frente a los criterios del reto

| Criterio | Peso | Evidencia actual | Riesgo / qué falta |
|---|---:|---|---|
| Valor de negocio y tiempo ahorrado | 25% | El agente automatiza búsqueda, extracción y checklist; una ejecución completa está medida (329,5 s, 26 peticiones, 106.461 tokens) y el ahorro está calculado en [`TIME_SAVED.md`](TIME_SAVED.md) (381 min → 17,5 min, 95,4 %). | **Bajo:** el “antes” es una estimación por desglose de pasos, con sensibilidad declarada; falta que una persona de prueba valide los tiempos unitarios. |
| Criterio humano | 20% | Checkpoint real con 5 acciones, decisiones persistidas, reglas que impiden afirmar elegibilidad y vídeo demo con un `reject` humano real con rationale (01:12–01:22, [`HUMAN_JUDGMENT_EVIDENCE.md`](HUMAN_JUDGMENT_EVIDENCE.md)). | **Bajo:** el vídeo ya muestra una revisión humana real; el CLI sigue auto-confirmando por defecto en ejecuciones headless. Conviene corregir que el rationale se conserva entre oportunidades y, si da tiempo, añadir un caso `edit` o `add`. |
| Diseño y fiabilidad del agente | 20% | Pipeline explícito, estados guardados, fallbacks, tests (85) y smoke test. | **Medio:** el bug de importación de `agent/llm.py` ya está corregido; suite (85) y smoke test en verde (12 dic). Falta probar el Space. |
| Frugalidad y acceso | 15% | Uso gratuito/open-weight confirmado por el equipo; cachés, matching por lotes y embeddings locales opcionales. | **Medio:** el código permite configurar cualquier modelo; la política de uso gratuito depende de la configuración operativa. |
| Experiencia de usuario | 10% | CLI clara y UI de Gradio que ejecuta el mismo agente, con checkpoint y veredictos por criterio. | **Medio:** falta redesplegar el Space con `app.py` + `agent/` + `src/rag/` y probarlo como juez. |
| Documentación e IA responsable | 10% | Arquitectura, setup, divulgación, medición y auditoría de sesgos creados; tracker en español. | **Medio:** falta confirmar/documentar la retención del proveedor y completar la revisión final. |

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
- [x] El video muestra una persona rechazando algo con un motivo, no solo pulsando “OK” (vídeo demo 01:12–01:14; ver [`HUMAN_JUDGMENT_EVIDENCE.md`](HUMAN_JUDGMENT_EVIDENCE.md)).
- [ ] El enlace de pruebas funciona sin cuenta y sin clave propia del juez.
- [ ] El repositorio es público y las instrucciones funcionan.
- [ ] El Space redesplegado con la UI del agente responde con el índice real.

### Medición y cumplimiento

- [x] Tiempo “antes” calculado con un método explicado (estimación por desglose de pasos, [`TIME_SAVED.md`](TIME_SAVED.md)).
- [x] Tiempo “después” medido con una ejecución real (329,5 s).
- [x] Llamadas y tokens por ejecución medidos y adjuntos ([`measurements/`](measurements/)).
- [x] El equipo confirma que todos los modelos y herramientas usados fueron gratuitos u open-weight, sin planes ni créditos de pago (15 dic).
- [x] Referencia a `openrouter/openai/gpt-4o-mini` eliminada de la documentación pública (12 dic).
- [x] El equipo confirma que ningún modelo o servicio de pago se usó en la demo o en una ejecución evaluada (15 dic).
- [x] Bug de importación de `agent/llm.py` corregido (12 dic).
- [x] Auditoría formal de sesgos documentada en [`BIAS_AUDIT.md`](BIAS_AUDIT.md).
- [ ] Privacidad y retención de datos documentadas.
- [ ] Sin claves, tokens ni perfiles privados en repo, docs, capturas o video.
- [x] Envío realizado antes del 18 de diciembre de 2026, 17:00 CET (página de Devpost publicada el 15 dic 2026).

---

## 8. Enlaces rápidos

- [Arquitectura](ARCHITECTURE.md)
- [Instalación y uso](SETUP.md)
- [Divulgación de IA y IA responsable](AI_DISCLOSURE.md)
- [Evidencia de criterio humano](HUMAN_JUDGMENT_EVIDENCE.md)
- [Informe de tiempo ahorrado](TIME_SAVED.md)
- [Capa RAG](../rag.md)
- [Registro de uso de IA](../ai_log.md)
- [Índice de documentación](../../README.md)
