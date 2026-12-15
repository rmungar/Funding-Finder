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

El detalle de cada pendiente, con responsable y destino, está en §5; la lista
accionable, en §7.

---

## 3. Tabla de seguimiento

> Los nombres reflejan la autoría de commits relacionados con cada entregable.
> Cuando el historial no permite identificar quién debe completar una tarea
> externa o pendiente, se indica expresamente en la columna de responsable.

| Entregable | Estado | Archivo | Responsable |
|---|---|---|---|
| Arquitectura técnica | `DONE` | [`docs/documentation/ARCHITECTURE.md`](ARCHITECTURE.md) | Eloy Ruiz, Raúl Muñoz y Eduardo Sumariva |
| Guía de instalación y uso | `DONE` | [`docs/documentation/SETUP.md`](SETUP.md) | Raúl Muñoz (automatización del setup), Eloy Ruiz y Eduardo Sumariva (documentación) |
| Divulgación de IA | `DONE` | [`docs/documentation/AI_DISCLOSURE.md`](AI_DISCLOSURE.md) | Eloy Ruiz, Raúl Muñoz y Eduardo Sumariva |
| Medición de llamadas y tokens | `DONE` | [`docs/documentation/measurements/`](measurements/) | Eloy Ruiz |
| Tracker de documentación | `DONE` | `docs/documentation/README.md` | Eloy Ruiz, Carlos Fraidias, Eduardo Sumariva y Raúl Muñoz |
| README raíz | `DONE` | [`README.md`](../../README.md) | Raúl Muñoz, Eloy Ruiz, Eduardo Sumariva y Carlos Fraidias |
| Diagrama de arquitectura (entrega) | `DONE` | [`docs/documentation/ARCHITECTURE.md`](ARCHITECTURE.md) + [`diagrams/`](diagrams/) | Eloy Ruiz |
| Página del proyecto (inglés) | `DONE` | — | Eduardo Sumariva |
| Video demo (máx. 3 min) | `DONE` | — | Eduardo Sumariva (evidencia de criterio humano); Eloy Ruiz (registro de herramientas y atribuciones) |
| Acceso para pruebas | `EXTERNAL` | Space de Hugging Face | Carlos Fraidias, Raúl Muñoz |
| Repositorio público | `DONE` | repo de GitHub | Equipo; la visibilidad no se atribuye a un commit. Creación por Raúl Muñoz |
| Informe de tiempo ahorrado | `DONE` | [`TIME_SAVED.md`](TIME_SAVED.md) + [`measurements/`](measurements/) | Carlos Fraidias (informe); Raúl Muñoz (Revisado) |
| Sección de criterio humano | `DONE` | [`docs/documentation/AI_DISCLOSURE.md` §4](AI_DISCLOSURE.md#4-human-judgment-section) · [`HUMAN_JUDGMENT_EVIDENCE.md`](HUMAN_JUDGMENT_EVIDENCE.md) | Eduardo Sumariva (evidencia); Eloy Ruiz (enlaces y revisión documental) |
| Sección de IA responsable | `DONE` | [`docs/documentation/AI_DISCLOSURE.md` §5](AI_DISCLOSURE.md#5-responsible-ai-section) | Eloy Ruiz |
| Registro de uso de IA | `DONE` | [`docs/ai_log.md`](../ai_log.md) | Eloy Ruiz y Eduardo Sumariva |
| Limpieza de secretos | `DONE` | revisión de API KEY y secretos del repo | Raúl Muñoz |
| Uso gratuito de modelos y herramientas | `DONE` | [`docs/documentation/AI_DISCLOSURE.md`](AI_DISCLOSURE.md) §1.1 y §6 | Equipo (confirmación documentada por Eloy Ruiz) |

---

## 4. Reparto de trabajo

### Raúl Muñoz (`rmungar` / `JP`) — coordinación, datos, workflows y Space

Responsabilidades:

- Coordinar el desarrollo y mantener la ingesta de convocatorias, los modelos dbt y
  los workflows de actualización.
- Mantener la interfaz Gradio y el checkpoint humano, y coordinar el despliegue y
  acceso al Space de pruebas.
- Mantener la automatización del setup, revisar las instrucciones del repositorio y
  realizar la limpieza de secretos asignada en la tabla del punto 3.
- Colaborar en la revisión de arquitectura e instalación.

Entregables principales:

- Guía de instalación y setup reproducible.
- Acceso de pruebas y publicación del corpus.
- Limpieza de secretos y revisión final del repositorio.

### Carlos Fraidias (`carlosfr05`) — interfaz, plataforma y medición de tiempo

Responsabilidades:

- Mantener la modularización de la interfaz Gradio y el script de sincronización con
  Hugging Face Spaces.
- Aportar el informe de tiempo ahorrado y coordinar con Raúl la validación de la
  línea base mediante una persona de prueba.
- Completar la revisión del README y del tracker en los apartados que mantiene.
- Aportar el identificador de modelo de Copilot al registro de uso de IA cuando sea
  verificable.

Entregables principales:

- Informe de tiempo ahorrado.
- Sincronización de la interfaz con el Space y verificación de despliegue.
- Actualización del README y del tracker.

### Eduardo Sumariva (`JuanilloKing`) — esqueleto, documentación y materiales de entrega

Responsabilidades:

- Mantener la documentación de producto y revisar su coherencia con el
  comportamiento implementado.
- Preparar la página del proyecto, el guion y los materiales del vídeo de demo.
- Documentar el checkpoint humano y aportar ejemplos reales de decisiones
  (`edit`, `reject`, `add`).
- Mantener, junto con Eloy, el registro de herramientas de IA usadas en la entrega.

Entregables principales:

- Página del proyecto y materiales de Devpost.
- Guion y vídeo demo con evidencia del criterio humano.
- Revisión documental y registro de uso de IA.

### Eloy Ruiz (`eruizap14`) — RAG, agente, pruebas y documentación técnica

Responsabilidades:

- Mantener la capa RAG, la extracción y comparación de requisitos y sus pruebas.
- Mantener las mediciones reproducibles de llamadas, tokens y tiempo.
- Completar la divulgación de IA y la sección de IA responsable, incluyendo límites,
  sesgos, privacidad y retención del proveedor.
- Colaborar en la documentación de arquitectura, instalación y registro de IA.

Entregables principales:

- Medición de llamadas y tokens.
- Arquitectura técnica, divulgación de IA e IA responsable.
- Pruebas y documentación técnica reproducibles.

### Equipo

- Revisar de forma cruzada los documentos y las afirmaciones del README.
- Probar el enlace público como jueces y confirmar el acceso al Space.
- Completar la entrega en Devpost antes del 18 de diciembre a las 17:00 CET.

---

## 6. Enlaces rápidos

- [Arquitectura](ARCHITECTURE.md)
- [Instalación y uso](SETUP.md)
- [Divulgación de IA y IA responsable](AI_DISCLOSURE.md)
- [Evidencia de criterio humano](HUMAN_JUDGMENT_EVIDENCE.md)
- [Informe de tiempo ahorrado](TIME_SAVED.md)
- [Capa RAG](../rag.md)
- [Registro de uso de IA](../ai_log.md)
- [Índice de documentación](../../README.md)
