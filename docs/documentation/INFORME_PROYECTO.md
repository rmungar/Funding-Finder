# Funding Finder — Informe del proyecto

**Asignatura:** MIA · 26–27 — Proyecto 1: Un asistente para una empresa<br>
**Opción elegida:** C — *AI Agents for Founders Challenge* (HETIC, París)<br>
**Equipo:** Raúl Muñoz, Carlos Fraidias, Eduardo Sumariva y Eloy Ruiz<br>
**Repositorio:** <https://github.com/rmungar/Funding-Finder><br>
**Agente desplegado:** <https://huggingface.co/spaces/carlosfr05/Funding_Finder><br>
**Vídeo de funcionamiento:** <https://youtu.be/tq4lZwoIO9w><br>
**Página del proyecto (Devpost):** <https://devpost.com/software/funding-finder><br>
**Fecha del informe:** 15 de diciembre de 2026

> Este documento es el entregable en castellano para la asignatura. Explica qué uso
> hace el agente del procesamiento del lenguaje natural, por qué es útil en el caso
> elegido, qué decisiones quedan en manos de una persona y cuál es la arquitectura
> técnica. Los documentos técnicos complementarios están en inglés:
> [`ARCHITECTURE.md`](ARCHITECTURE.md), [`SETUP.md`](SETUP.md) y
> [`AI_DISCLOSURE.md`](AI_DISCLOSURE.md).

---

## Índice

1. [Resumen ejecutivo](#1-resumen-ejecutivo)
2. [El problema y la tarea concreta](#2-el-problema-y-la-tarea-concreta)
3. [Qué uso hace el agente del PLN (criterio 3a)](#3-qué-uso-hace-el-agente-del-pln-criterio-3a)
4. [Por qué es útil y cuándo es factible (criterio 3d)](#4-por-qué-es-útil-y-cuándo-es-factible-criterio-3d)
5. [Decisiones que quedan en manos de una persona](#5-decisiones-que-quedan-en-manos-de-una-persona)
6. [Arquitectura del agente](#6-arquitectura-del-agente)
7. [Detalles técnicos](#7-detalles-técnicos)
8. [Trazas, evidencias y tres peticiones de ejemplo](#8-trazas-evidencias-y-tres-peticiones-de-ejemplo)
9. [Modelos gratuitos y uso declarado de IA](#9-modelos-gratuitos-y-uso-declarado-de-ia)
10. [Limitaciones y riesgos](#10-limitaciones-y-riesgos)
11. [Quién hizo cada cosa](#11-quién-hizo-cada-cosa)
12. [Enlaces de entrega](#12-enlaces-de-entrega)

---

## 1. Resumen ejecutivo

**Funding Finder** es un agente que ayuda a una persona fundadora a encontrar
financiación pública no dilutiva. La persona describe su proyecto y su etapa; el
agente busca convocatorias en un corpus de subvenciones, lee sus requisitos de
elegibilidad, los compara con el perfil y devuelve una **lista corta con una
checklist por convocatoria**: qué criterios parecen cumplirse, cuáles son ambiguos,
cuáles no se cumplen, qué documentación hace falta y cuál es el plazo.

El agente **no decide si la persona puede solicitar la ayuda**. Su salida siempre es
una *ayuda de lectura*: cada veredicto conserva la cita textual y la URL de la fuente,
y la decisión de solicitar —o de descartar— una convocatoria es humana. El punto de
control humano (`checkpoint_1`) es una parte del flujo, no un añadido de la interfaz:
la ejecución se detiene y no se genera el informe final hasta que la persona acepta,
edita, rechaza, añade o confirma cada oportunidad.

El proyecto participa en el reto **AI Agents for Founders Challenge (HETIC)** y usa
exclusivamente modelos gratuitos: variantes `:free` de OpenRouter y un modelo de
embeddings de pesos abiertos que puede ejecutarse en local.

### 1.1 Cumplimiento de los requisitos de la opción C

| Requisito | Cómo se cumple | Dónde se demuestra |
|---|---|---|
| Ahorrar tiempo a quien emprende en una tarea concreta | Lista corta + checklist de elegibilidad con evidencia, a partir de un perfil | [El problema y la tarea concreta](#2-el-problema-y-la-tarea-concreta) y [utilidad y factibilidad](#4-por-qué-es-útil-y-cuándo-es-factible-criterio-3d) |
| Mantener a una persona al cargo de las decisiones | `checkpoint_1` con `accept` / `edit` / `reject` / `add` / `confirm`; la solicitud no se automatiza | [Decisiones humanas](#5-decisiones-que-quedan-en-manos-de-una-persona) y [punto de control humano](#63-punto-de-control-humano) |
| Usar solo modelos gratuitos | Variantes `:free` y embeddings de pesos abiertos; fallback sin modelo | [Modelos y proveedores](#71-modelos-y-proveedores) y [modelos gratuitos](#9-modelos-gratuitos-y-uso-declarado-de-ia) |
| Declarar el uso de IA para programar | Registro de herramientas y sesiones | [Uso de IA para construir el proyecto](#92-uso-de-ia-para-construir-el-proyecto) y [`AI_DISCLOSURE.md`](AI_DISCLOSURE.md) |
| Documento en castellano con PLN, utilidad, arquitectura y detalles técnicos | Este informe | Todo el documento |
| Contribución de cada miembro | Tabla y detalle individual por persona | Sección 11 |
| Versión funcional, vídeo y envío | Interfaz Gradio, CLI y Space público; vídeo de 2:10 publicado y página de Devpost | [Interfaz](#73-interfaz), [despliegue](#75-despliegue) y [enlaces de entrega](#12-enlaces-de-entrega) |

---

## 2. El problema y la tarea concreta

### 2.1 El problema

Para una startup o una pyme, encontrar ayudas públicas es un trabajo repetitivo y
fragmentado:

- Las convocatorias están repartidas entre boletines nacionales, autonómicos, fondos
  europeos y webs de programas.
- El texto llega en varios idiomas (castellano, francés, inglés) y en formatos poco
  estructurados (HTML, PDF, tablas).
- Los requisitos de elegibilidad están mezclados con información administrativa y
  usan un lenguaje jurídico ambiguo.
- Los plazos cambian y una convocatoria cerrada puede parecer vigente.
- Leer una sola convocatoria con atención puede llevar entre 20 y 60 minutos; revisar
  diez, una tarde completa.

El coste no es solo el tiempo: una lectura incorrecta puede hacer que una persona
dedique semanas a preparar una solicitud que no era elegible, o que descarte una ayuda
que sí lo era.

Los datos que alimentan el corpus se construyen en [`run_weekly.py`](../../run_weekly.py),
los conectores de [`src/extraction/`](../../src/extraction/) y los modelos de
[`src/dbt/`](../../src/dbt/); la capa de recuperación vive en [`src/rag/`](../../src/rag/).

### 2.2 La tarea que resuelve el agente

Dado un perfil de proyecto (descripción libre, país, sector, etapa, tipo de
financiación y presupuesto), el agente:

1. **Recupera** convocatorias relevantes del índice documental
   ([`src/rag/retriever.py`](../../src/rag/retriever.py),
   [`agent/rag_bridge.py`](../../agent/rag_bridge.py)).
2. **Extrae** de cada convocatoria sus criterios de elegibilidad, documentación,
   plazo e importe, con evidencia textual ([`agent/extraction.py`](../../agent/extraction.py),
   [`agent/prompts.py`](../../agent/prompts.py)).
3. **Compara** cada criterio con el perfil y asigna `met`, `unclear` o `not_met`
   ([`agent/matching.py`](../../agent/matching.py)).
4. **Se detiene** en un punto de control humano (`checkpoint_1_step` en
   [`agent/pipeline.py`](../../agent/pipeline.py)).
5. **Genera** un informe en Markdown y JSON con la lista corta, las checklists y las
   decisiones tomadas (`draft_step` y `export_step` en
   [`agent/pipeline.py`](../../agent/pipeline.py); estado serializable en
   [`agent/state.py`](../../agent/state.py)).

Es, por tanto, una tarea acotada y medible: *pasar de «tengo una descripción de mi
proyecto» a «tengo una lista razonada de convocatorias que merece la pena leer, con
los puntos dudosos señalados»*. No es una tarea de asesoramiento legal ni una
predicción de concesión.

---

## 3. Qué uso hace el agente del PLN (criterio 3a)

El agente usa procesamiento del lenguaje natural en **cinco tareas concretas**. No se
trata de «un chatbot que responde», sino de una cadena en la que cada etapa consume y
produce lenguaje.

### 3.0 Qué entendemos por PLN en este proyecto

El procesamiento del lenguaje natural (PLN) es el conjunto de técnicas que permiten a
un sistema **trabajar con lenguaje humano** —texto libre, documentos, preguntas— en
lugar de con datos ya estructurados. Se suele descomponer en varios niveles, y el
agente usa varios de ellos:

| Nivel | Qué aporta | Dónde aparece en Funding Finder |
|---|---|---|
| **Léxico y morfológico** | Normalizar acentos, mayúsculas, variantes de una palabra | Normalización del perfil y BM25 |
| **Sintáctico** | Segmentar texto, identificar frases y condiciones | Troceado en fragmentos y extracción de criterios |
| **Semántico** | Comparar significados aunque cambien las palabras | Embeddings, recuperación y comparación criterio-perfil |
| **Pragmático** | Interpretar la intención y el contexto de quien escribe | Perfil libre, filtros por país/sector y expresión de dudas |

El agente no «entiende» como una persona: aplica modelos estadísticos y reglas para
producir una representación útil del texto. Por eso el diseño combina modelos con
guardarraíles deterministas y con revisión humana. Esta caracterización es importante:
el valor no está en sustituir el juicio humano, sino en **reducir el coste de leer y
comparar documentos** y en **hacer visible la incertidumbre**.

### 3.1 Comprensión del perfil en lenguaje natural

La persona puede escribir una descripción libre («Pyme hotelera rural que quiere
digitalizar reservas y mejorar la eficiencia energética») y combinar ese texto con
campos estructurados (país, sector, etapa, presupuesto). El agente normaliza ambos
para construir la consulta de recuperación y el contexto de comparación
([`ui/agent_view.py`](../../ui/agent_view.py), función `parse_profile`).

Aquí el PLN aparece en su forma más básica: **comprensión de lenguaje natural (NLU)**
para convertir texto libre en un perfil utilizable, sin obligar a la persona a rellenar
un formulario rígido.

### 3.2 Recuperación semántica de documentos (RAG)

El agente no busca solo por palabras clave. Construye una consulta a partir del perfil
y recupera fragmentos de convocatorias mediante una combinación de:

- **Embeddings multilingües**: representan el perfil y los fragmentos en un espacio
  vectorial; permiten encontrar una convocatoria aunque no comparta las mismas
  palabras que el perfil.
- **BM25**: búsqueda léxica que garantiza que los términos exactos (nombres de
  programas, requisitos, importes) no se pierdan.
- **Fusión de rankings (RRF)**: combina ambas listas en un único ranking.

Esta es la parte de **PLN semántico** del sistema: similitud de significado, no solo
coincidencia de cadenas. El código está en [`src/rag/`](../../src/rag/) y el puente
entre recuperación y agente en [`agent/rag_bridge.py`](../../agent/rag_bridge.py).

### 3.3 Extracción de información estructurada

Los fragmentos recuperados son texto jurídico sin estructura. El agente pide al modelo
que devuelva **JSON validado** con:

- criterios de elegibilidad (máximo 10, priorizando quién puede solicitar),
- categoría de cada criterio (ubicación, etapa, sector, requisito legal, financiero…),
- **cita textual** de la que sale cada criterio,
- documentación requerida, plazo e importe,
- notas sobre ambigüedad.

El *prompt* prohíbe explícitamente inventar datos y exige que la evidencia sea literal
([`agent/prompts.py`](../../agent/prompts.py)). La respuesta se valida con Pydantic y,
si el JSON es inválido, se hace **un reintento de reparación**
([`agent/llm.py`](../../agent/llm.py)). Si no hay modelo disponible, se usa un
extractor determinista basado en señales de elegibilidad
([`agent/extraction.py`](../../agent/extraction.py)).

Esta etapa es **extracción de información (information extraction)**: localizar
entidades, condiciones y relaciones dentro de texto no estructurado y convertirlas en
un esquema.

### 3.4 Comparación criterio-perfil (inferencia textual)

Para cada criterio, el agente debe decidir si el perfil lo satisface. Es una tarea de
**inferencia en lenguaje natural** (*natural language inference* / *textual
entailment*): ¿el texto del perfil implica el cumplimiento del criterio, lo contradice,
o no hay información suficiente?

La decisión se toma con tres etiquetas y una regla conservadora:

| Veredicto | Cuándo se asigna | Qué significa para la persona |
|---|---|---|
| `met` | Hay una evidencia textual explícita **y** el perfil contiene el dato que la satisface | «Según el texto, este criterio parece cumplirse» |
| `unclear` | Falta información, el texto es ambiguo o el criterio mezcla varias condiciones | «Hay que leerlo / confirmarlo» |
| `not_met` | Hay una **contradicción explícita** entre perfil y criterio | «Según el texto, este criterio no se cumple» |

La regla se aplica también en código, no solo en el *prompt*: un `met` sin evidencia se
degrada a `unclear`, y un `not_met` exige contradicción
([`agent/matching.py`](../../agent/matching.py)). Sin modelo, la comparación usa reglas
deterministas por categoría; con modelo, se valida el JSON y se aplican los mismos
guardarraíles.

### 3.5 Generación del informe en lenguaje natural

Finalmente, el agente redacta un informe legible: resumen, oportunidades incluidas y
excluidas, checklists, citas y advertencias. La generación está **anclada en las
fuentes** recuperadas: no se pide al modelo que «opine», sino que organice y explique
evidencia ya extraída. El informe se exporta en Markdown y JSON
([`agent/pipeline.py`](../../agent/pipeline.py), pasos `draft` y `export`).

### 3.6 Por qué no basta con reglas o palabras clave

Un sistema de coincidencia de palabras clave fallaría en los casos que más importan:

- **Paráfrasis**: «empresa de nueva creación» vs. «startup en fase seed».
- **Negación**: «no podrán solicitar…» cambia por completo el significado.
- **Multiidioma**: una convocatoria en francés puede ser relevante para un perfil en
  castellano.
- **Ambigüedad**: «PYME» o «joven empresa innovadora» tienen definiciones legales
  distintas según la convocatoria.
- **Texto largo y ruidoso**: el requisito relevante puede estar en una frase dentro de
  un PDF de veinte páginas.

El PLN no elimina estos problemas, pero permite **recuperar por significado, extraer
con evidencia y expresar la duda** en lugar de dar una respuesta binaria falsa.

---

## 4. Por qué es útil y cuándo es factible (criterio 3d)

### 4.1 Por qué el PLN es útil en este caso

| Tarea | Sin PLN | Con el agente | Archivos en el proyecto |
|---|---|---|---|
| Encontrar convocatorias | Búsqueda manual en varios portales, por palabras clave | Recuperación semántica + léxica sobre un corpus normalizado | [`src/rag/retriever.py`](../../src/rag/retriever.py), [`src/rag/service.py`](../../src/rag/service.py) |
| Leer requisitos | Lectura completa de cada PDF/HTML | Extracción de criterios con cita textual | [`agent/extraction.py`](../../agent/extraction.py), [`agent/prompts.py`](../../agent/prompts.py) |
| Comparar con el perfil | Juicio humano repetido para cada convocatoria | Comparación criterio a criterio con tres veredictos | [`agent/matching.py`](../../agent/matching.py) |
| Detectar dudas | Fácil pasar por alto una condición ambigua | `unclear` explícito y razón de la duda | [`agent/matching.py`](../../agent/matching.py), [`ui/agent_view.py`](../../ui/agent_view.py) |
| Documentar la decisión | Notas dispersas | Informe Markdown/JSON con evidencia y decisiones humanas | [`agent/pipeline.py`](../../agent/pipeline.py), [`agent/state.py`](../../agent/state.py) |

El valor no está en «escribir texto bonito», sino en **reducir el trabajo de lectura y
búsqueda** y en **hacer explícita la incertidumbre**. Eso encaja con el objetivo del
reto: ahorrar tiempo en una tarea concreta y dejar el criterio a la persona.

### 4.2 Cuándo es factible aplicar estas técnicas

El caso es adecuado porque se cumplen estas condiciones:

1. **Hay un corpus digital y accesible**: BDNS (España), *EU Funding & Tenders* y un
   conjunto de ayudas francesas. Sin datos públicos no habría RAG posible. La ingesta
   está en [`run_weekly.py`](../../run_weekly.py), [`src/extraction/`](../../src/extraction/)
   y [`src/dbt/`](../../src/dbt/); la descarga y normalización del parquet publicado,
   en [`src/rag/dataset.py`](../../src/rag/dataset.py). La guía del corpus está en
   [`docs/rag.md`](../rag.md).
2. **El volumen justifica automatizar**: miles de convocatorias; una persona no puede
   leerlas todas. El identificador del dataset publicado se configura en
   [`src/rag/config.py`](../../src/rag/config.py) (`DEFAULT_DATASET_ID`).
3. **La tarea tiene una estructura repetible**: recuperar → extraer → comparar →
   revisar. No es una decisión creativa abierta. El orden de pasos está definido en
   [`agent/pipeline.py`](../../agent/pipeline.py) (`STEP_ORDER`).
4. **El coste de un error es controlable si hay revisión humana**: el agente no envía
   solicitudes ni promete financiación; solo prepara una lectura. La pausa está en
   `checkpoint_1_step` de [`agent/pipeline.py`](../../agent/pipeline.py) y el panel de
   revisión en [`app.py`](../../app.py) y [`ui/agent_view.py`](../../ui/agent_view.py).
5. **Se puede exigir evidencia**: cada criterio debe citar el texto fuente, lo que
   permite auditar la salida. El campo `Criterion.evidence` y `Criterion.source_url`
   están en [`agent/state.py`](../../agent/state.py), y los guardarraíles en
   [`agent/matching.py`](../../agent/matching.py) y [`agent/prompts.py`](../../agent/prompts.py).
6. **Los modelos gratuitos son suficientes**: la tarea no requiere un modelo de
   frontera; requiere instrucciones claras, JSON validado y buenos guardarraíles. La
   configuración por defecto está en [`.env.example`](../../.env.example) y
   [`src/rag/config.py`](../../src/rag/config.py), y el uso declarado en
   [`AI_DISCLOSURE.md`](AI_DISCLOSURE.md).

### 4.3 Cuándo **no** sería factible o conveniente

También conviene explicar los límites, porque forman parte del criterio 3d:

- Si no existiera una fuente pública fiable y actualizada, el agente produciría una
  lista de convocatorias inventadas o caducadas. Los conectores y su caducidad están en
  [`src/extraction/`](../../src/extraction/) y el estado de frescura en
  [`src/rag/config.py`](../../src/rag/config.py).
- Si la decisión exigiera interpretación legal vinculante, un modelo de lenguaje no
  debería sustituir a una persona cualificada. El aviso está en
  [`AI_DISCLOSURE.md`](AI_DISCLOSURE.md) y en el informe que genera
  [`agent/pipeline.py`](../../agent/pipeline.py).
- Si la tarea requiriera tiempo real o interacción con un registro oficial, haría falta
  una integración y un control de acceso que este proyecto no tiene; el pipeline actual
  termina en `export_step` ([`agent/pipeline.py`](../../agent/pipeline.py)) y no incluye
  herramientas de envío.
- Si el idioma o el formato de las convocatorias no estuviera cubierto por el corpus,
  la recuperación sería engañosa: devolvería resultados con apariencia de relevancia.
  Los límites de cobertura están documentados en [`BIAS_AUDIT.md`](BIAS_AUDIT.md) y
  [`docs/rag.md`](../rag.md).
- Si se usara sin punto de control humano, el riesgo de un `met` erróneo sería
  inaceptable. La confirmación obligatoria por oportunidad está en [`app.py`](../../app.py)
  y [`ui/agent_view.py`](../../ui/agent_view.py) (`missing` y `confirm_human_review`).

---

## 5. Decisiones que quedan en manos de una persona

El agente está diseñado para **informar**, no para decidir. La siguiente tabla separa
explícitamente ambas responsabilidades.

| Decisión | Agente | Persona |
|---|---|---|
| Qué convocatorias son relevantes | Propone una lista corta | Confirma, añade o descarta |
| Si un criterio se cumple | Propone `met` / `unclear` / `not_met` con evidencia | Revisa la cita y confirma la lectura |
| Qué documento falta | Extrae la lista de documentación | Decide si puede aportarlo |
| Si el plazo es viable | Muestra el plazo y la fecha de verificación | Comprueba la convocatoria oficial |
| Si merece la pena solicitar | No lo decide | **Decide solicitar o no** |
| Cómo redactar la solicitud | No la redacta | La prepara y la revisa |
| Interpretación legal | No la da | Consulta las bases o a un profesional |

En el proyecto, esta separación se implementa en [`agent/state.py`](../../agent/state.py)
(`RunState`, `HumanDecision`, `DecisionAction`), [`agent/pipeline.py`](../../agent/pipeline.py)
(`checkpoint_1_step`, `submit_human_decisions`), [`app.py`](../../app.py)
(`record_review`, `confirm_human_review`) y [`ui/agent_view.py`](../../ui/agent_view.py)
(`record`, `missing`, `progress`, `decisions`). La CLI equivalente está en
[`agent/cli.py`](../../agent/cli.py), y la evidencia de una revisión humana real en
[`HUMAN_JUDGMENT_EVIDENCE.md`](HUMAN_JUDGMENT_EVIDENCE.md).

El modelo de estado define el punto de control (`checkpoint_1`) con cinco acciones
posibles: `accept`, `edit`, `reject`, `add` y `confirm` (`DecisionAction` en
[`agent/state.py`](../../agent/state.py)). El panel de la interfaz
([`app.py`](../../app.py) y [`ui/agent_view.py`](../../ui/agent_view.py)) ofrece
`accept`, `edit` y `reject` por oportunidad, y una confirmación final que convierte la
revisión en `HumanDecision`. Las decisiones se guardan de forma **append-only** en el
estado de la ejecución (`human_decisions` y `add_decisions` en
[`agent/state.py`](../../agent/state.py)) y se reproducen en el informe
([`agent/pipeline.py`](../../agent/pipeline.py)). La ejecución queda en
`waiting_for_human` hasta que existen decisiones para `checkpoint_1`
(`checkpoint_1_step` en [`agent/pipeline.py`](../../agent/pipeline.py)); no hay forma de
saltarse el control desde la interfaz de producto. La CLI
([`agent/cli.py`](../../agent/cli.py)) tiene `--pause` para detenerse y `_confirm_all`
como modo de auto-confirmación para pruebas, que no es el flujo previsto para la demo.

### 5.1 Guardarraíles que no dependen del modelo

1. **Sin evidencia no hay `met`**: si el modelo afirma `met` sin cita o sin dato en el
   perfil, el código lo degrada a `unclear`. Está implementado en
   [`agent/matching.py`](../../agent/matching.py) (`_guard_llm_matches`).
2. **`not_met` exige contradicción explícita**; la ambigüedad se queda en `unclear`.
   La regla está en [`agent/matching.py`](../../agent/matching.py).
3. **Cada criterio conserva su cita y su URL**: `Criterion.evidence` y
   `Criterion.source_url` en [`agent/state.py`](../../agent/state.py); el pipeline
   rellena la URL desde la oportunidad en [`agent/pipeline.py`](../../agent/pipeline.py).
4. **Fallback determinista** si no hay modelo: el sistema sigue funcionando con reglas
   conservadoras en [`agent/extraction.py`](../../agent/extraction.py) y
   [`agent/matching.py`](../../agent/matching.py).
5. **Aviso fijo en el informe**: es una ayuda de lectura, no una decisión de
   elegibilidad; se añade al Markdown en [`agent/pipeline.py`](../../agent/pipeline.py)
   (`_render_markdown`).
6. **Datos de demostración etiquetados**: las oportunidades sintéticas se marcan como
   tales (`Opportunity.is_mock` en [`agent/state.py`](../../agent/state.py)) y el aviso
   de datos de demostración está en [`agent/pipeline.py`](../../agent/pipeline.py)
   (`MOCK_NOTICE`). No deben usarse para decidir.

---

## 6. Arquitectura del agente

### 6.1 Vista general

El sistema tiene dos planos que se encuentran en el índice documental.

```mermaid
flowchart LR
    subgraph Data["Plano de datos (lote, offline)"]
        A["Fuentes públicas<br/>BDNS · UE · Francia"] --> B["Ingesta<br/>run_weekly.py · src/extraction"]
        B --> C["DuckDB<br/>data/funding.duckdb"]
        C --> D["Modelos dbt<br/>dim_opportunity"]
        D --> E["Parquet publicado<br/>Hugging Face"]
        E --> F["Índice RAG<br/>Chroma + BM25"]
    end

    subgraph Agent["Plano del agente (runtime)"]
        G["Perfil de la persona"] --> H["Pipeline<br/>retrieve → extract → matching"]
        F --> H
        H --> I["Checkpoint humano<br/>checkpoint_1"]
        I --> J["Informe<br/>Markdown + JSON"]
        J --> K["Decisión humana<br/>solicitar o no"]
    end

    F -.->|fragmentos recuperados| H
```

### 6.2 Flujo de ejecución

```mermaid
flowchart TD
    S["Inicio: perfil"] --> R["retrieve<br/>RAG o datos de demo"]
    R --> X["extract<br/>criterios + evidencia"]
    X --> M["matching<br/>met / unclear / not_met"]
    M --> C{"¿Lista corta vacía?"}
    C -->|sí| D["draft<br/>montaje del informe"]
    C -->|no| H["checkpoint_1<br/>waiting_for_human"]
    H -->|"decisiones humanas"| D
    D --> E["export<br/>JSON + Markdown"]
    E --> F["Fin: listo para revisar"]
```

Los pasos están definidos en [`agent/pipeline.py`](../../agent/pipeline.py):

```python
STEP_ORDER = ["retrieve", "extract", "matching", "checkpoint_1", "draft", "export"]
```

| Paso | Responsabilidad | ¿Usa modelo? |
|---|---|---|
| `retrieve` | Cargar oportunidades del índice RAG o datos sintéticos | Solo embeddings |
| `extract` | Extraer criterios, documentos, plazo, importe y evidencia | Chat opcional; fallback determinista |
| `matching` | Comparar criterios con el perfil y aplicar guardarraíles | Chat opcional; puede hacerlo en lote |
| `checkpoint_1` | Pausar hasta que haya decisiones humanas | No |
| `draft` | Montar lista corta, recuentos, exclusiones y avisos | No |
| `export` | Escribir JSON y Markdown | No |

### 6.3 Punto de control humano

```mermaid
sequenceDiagram
    participant P as Persona fundadora
    participant UI as Gradio / CLI
    participant A as Pipeline
    participant S as RunState JSON

    P->>A: run(perfil)
    A->>A: retrieve → extract → matching
    A->>S: status = waiting_for_human
    A-->>P: lista corta + checklists
    P->>UI: revisa oportunidades
    P->>UI: accept / edit / reject / add / confirm
    UI->>S: añade HumanDecision
    P->>UI: confirma y genera informe
    UI->>A: reanuda con las decisiones
    A->>A: draft → export
    A->>S: status = done
    A-->>P: informe Markdown + JSON
```

El punto de control está implementado en `checkpoint_1_step` de
[`agent/pipeline.py`](../../agent/pipeline.py), que deja `state.status =
"waiting_for_human"` mientras no haya decisiones para `checkpoint_1`.
[`agent/state.py`](../../agent/state.py) define `RunState`, `HumanDecision`,
`DecisionAction` y el registro append-only `human_decisions` con `add_decisions` y
`decisions_for`. En la interfaz, [`app.py`](../../app.py) conecta el panel con
`record_review` y `confirm_human_review`, que usan `record`, `missing`, `progress` y
`decisions` de [`ui/agent_view.py`](../../ui/agent_view.py); la confirmación final llama
a `submit_human_decisions` en [`agent/pipeline.py`](../../agent/pipeline.py) y reanuda
el pipeline. `clear_review_rationale` en [`app.py`](../../app.py) limpia la justificación
al cambiar de oportunidad. La CLI [`agent/cli.py`](../../agent/cli.py) expone `--pause`
y `_confirm_all` (solo para ejecuciones headless de prueba). La evidencia de una
revisión real en la interfaz está en
[`HUMAN_JUDGMENT_EVIDENCE.md`](HUMAN_JUDGMENT_EVIDENCE.md) y en las capturas
[`evidence/human-review-reject-01m14s.jpg`](evidence/human-review-reject-01m14s.jpg) y
[`evidence/human-decisions-report-01m22s.jpg`](evidence/human-decisions-report-01m22s.jpg).

### 6.4 Componentes principales

| Componente | Archivo | Función |
|---|---|---|
| Estado serializable | `agent/state.py` | `RunState`, `Opportunity`, `Criterion`, `HumanDecision`, `Usage` |
| Pipeline | `agent/pipeline.py` | Pasos, guardado atómico, pausa/reanudación, informe |
| Extracción | `agent/extraction.py` | Criterios estructurados con evidencia |
| Comparación | `agent/matching.py` | Verdictos y guardarraíles |
| Prompts | `agent/prompts.py` | Instrucciones de extracción y comparación |
| Cliente LLM | `agent/llm.py` | LiteLLM/OpenAI-compatible, JSON validado, reintento, uso |
| Puente RAG | `agent/rag_bridge.py` | Convierte aciertos de recuperación en `Opportunity` |
| Recuperación | `src/rag/` | Chroma, BM25, RRF, filtros, cachés, frescura |
| Ingesta | `run_weekly.py`, `src/extraction/` | BDNS, UE, Francia → DuckDB → dbt → parquet |
| Interfaz | `app.py` | Gradio: perfil, resultados, revisión y chat |
| Revisión | `ui/agent_view.py`, `ui/review.py` | Tarjetas, progreso y decisiones humanas |
| CLI | `agent/cli.py` | `run`, `resume`, `doctor` |

---

## 7. Detalles técnicos

### 7.1 Modelos y proveedores

| Componente | Proveedor | Modelo | Uso | Acceso | Configuración / código |
|---|---|---|---|---|---|
| Chat principal | OpenRouter | `meta/muse-ember-1.1:free` | Extracción, comparación, respuesta RAG | Variante `:free` | [`.env.example`](../../.env.example), [`src/rag/config.py`](../../src/rag/config.py) |
| Chat de respaldo | OpenRouter | `nvidia/nemotron-3.5-super-vl:free` | Si el principal falla o devuelve JSON inválido | Variante `:free` | [`src/rag/config.py`](../../src/rag/config.py), [`agent/llm.py`](../../agent/llm.py) |
| Embeddings remotos | OpenRouter | `nvidia/nemotron-3.5-embed-1b:free` | Consulta y documentos | Variante `:free` | [`src/rag/config.py`](../../src/rag/config.py), [`src/rag/embeddings.py`](../../src/rag/embeddings.py) |
| Embeddings locales | Local | `Qwen/Qwen3-Embedding-0.6B` | Alternativa sin cuota de API | Pesos abiertos | [`src/rag/embeddings.py`](../../src/rag/embeddings.py) |
| Fallback sin modelo | — | Reglas deterministas | Extracción y comparación | Sin coste | [`agent/extraction.py`](../../agent/extraction.py), [`agent/matching.py`](../../agent/matching.py) |

El código es agnóstico de proveedor: [`agent/llm.py`](../../agent/llm.py) usa LiteLLM
contra cualquier endpoint compatible con OpenAI. Los valores por defecto se declaran en
[`.env.example`](../../.env.example) y se leen en [`src/rag/config.py`](../../src/rag/config.py)
(`DEFAULT_REMOTE_EMBEDDING_MODEL`, `DEFAULT_EMBEDDING_MODEL`, `llm_model()` y
`llm_fallback_models()`); los embedders están en [`src/rag/embeddings.py`](../../src/rag/embeddings.py).
No hay un modelo de pago configurado en el repositorio ni en el `.env` documentado. La
configuración por etapas permite desactivar el modelo en una etapa concreta
(`RAG_EXTRACTION_MODEL`, `RAG_MATCHING_MODEL`, `RAG_ANSWER_MODEL`) y el detalle de
proveedores y límites está en [`AI_DISCLOSURE.md`](AI_DISCLOSURE.md).

### 7.2 Capa RAG

| Aspecto | Implementación |
|---|---|
| Corpus | Parquet publicado `Funding-finder/Funding_Finder_Dataset` |
| Troceado | Fragmentos de ~256 tokens con solapamiento de 32 |
| Vector store | Chroma con distancia coseno |
| Búsqueda léxica | BM25 |
| Fusión | Reciprocal Rank Fusion (`RAG_USE_RRF=1`, `k=60`) |
| Filtros | Metadatos exactos (país, sector, tipo, beneficiario) con relajación controlada |
| Frescura | Edad del índice frente a `RAG_INDEX_MAX_AGE_DAYS`; estado `index_status` |
| Cachés | Embeddings de consulta, extracción, comparación y respuestas |
| Comparación en lote | Una petición para toda la lista corta (`RAG_AGENT_BATCH_MATCHING=1`) |

![Recuperación híbrida: embeddings, BM25 y Reciprocal Rank Fusion](diagrams/rag-retrieval.png)

La recuperación combina dos señales porque cada una cubre un fallo de la otra: los
embeddings encuentran paráfrasis y traducciones; BM25 evita perder nombres propios,
importes o requisitos exactos.

### 7.3 Interfaz

La interfaz es una aplicación **Gradio** ([`app.py`](../../app.py)) con tres pestañas.
Está desplegada en <https://huggingface.co/spaces/carlosfr05/Funding_Finder> y el
repositorio es <https://github.com/rmungar/Funding-Finder>; el vídeo de funcionamiento
está en <https://youtu.be/tq4lZwoIO9w>.

- **Search / Búsqueda**: el flujo del agente. La persona escribe el perfil, elige país,
  sector, beneficiario, tipo de financiación y etapa, lanza la búsqueda y revisa las
  tarjetas por oportunidad. Cada criterio muestra su veredicto, su cita y su enlace.
- **Chat**: consulta libre sobre el corpus RAG ([`chat_rag.py`](../../chat_rag.py)).
- **Pipeline**: vista de la ejecución de ingesta/publicación
  ([`pipeline.py`](../../pipeline.py)).

La implementación de la interfaz está en [`app.py`](../../app.py),
[`ui/agent_view.py`](../../ui/agent_view.py), [`ui/styles.py`](../../ui/styles.py),
[`i18n.py`](../../i18n.py) y [`catalog.py`](../../catalog.py). La pestaña de búsqueda es
la que se evalúa para este proyecto. La revisión humana se hace en un panel con
desplegable de oportunidad, acción, justificación y progreso
([`ui/agent_view.py`](../../ui/agent_view.py)). En la interfaz, el informe se genera solo
cuando todas las oportunidades tienen una decisión; en la CLI
([`agent/cli.py`](../../agent/cli.py)), el pipeline exige al menos una decisión para
reanudar, y el modo de auto-confirmación está pensado únicamente para pruebas.

### 7.4 Observabilidad y estados

Cada ejecución se guarda como un `RunState` en JSON y produce un informe Markdown. El
informe incluye un bloque de **calidad de datos** con cuatro estados:

| Campo | Valores | Qué indica |
|---|---|---|
| `rag_status` | `ok`, `error`, `disabled` | Resultado de la recuperación |
| `extraction_status` | `ok`, `fallback`, `error`, `disabled` | Resultado de la extracción |
| `matching_status` | `ok`, `error`, `disabled` | Resultado de la comparación |
| `index_status` | `ok`, `stale`, `error`, `unknown` | Salud y frescura del índice |

Además se registran las peticiones y tokens (`Usage`) y los errores. Esto permite
reconstruir qué pasó en una ejecución y detectar si el agente respondió con datos
reales, con *fallback* o con datos de demostración.

> **Nota de alcance:** la trazabilidad actual se basa en el `RunState` JSON y en el
> informe exportado. No se ha integrado Langfuse en esta versión; por tanto, no se
> afirma que existan trazas en esa plataforma. Las ejecuciones de ejemplo de la
> sección 8 son la evidencia reproducible disponible.

### 7.5 Despliegue

- **Repositorio**: <https://github.com/rmungar/Funding-Finder> — código, tests,
  documentación y scripts de evaluación.
- **Space de Hugging Face**: <https://huggingface.co/spaces/carlosfr05/Funding_Finder>
  ([`app.py`](../../app.py) + [`agent/`](../../agent/) + [`src/rag/`](../../src/rag/) +
  [`ui/`](../../ui/) + [`requirements-space.txt`](../../requirements-space.txt)); el único
  secreto es `OPENROUTER_API_KEY`. El índice se descarga la primera vez desde el
  dataset publicado <https://huggingface.co/datasets/Funding-finder/Funding_Finder_Dataset>.
  El script de sincronización es [`scripts/sync_space.ps1`](../../scripts/sync_space.ps1).
  Comprobado sin cuenta el 15 dic 2026.
- **Local**: `python app.py` o la CLI `python -m agent.cli run --profile ...`; instrucciones
  completas en [`docs/documentation/SETUP.md`](SETUP.md).
- **Tests**: `python -m pytest -q` (99 tests en la última comprobación, 15 dic 2026;
  suite en [`tests/`](../../tests/)).
- **Smoke test**: `python scripts/smoke_test.py`
  ([`scripts/smoke_test.py`](../../scripts/smoke_test.py)).
- **Vídeo de funcionamiento**: <https://youtu.be/tq4lZwoIO9w> (2:10, máximo 3 min).
- **Página del proyecto (Devpost)**: <https://devpost.com/software/funding-finder>.

### 7.6 Pruebas y evaluación

| Comprobación | Comando | Qué cubre |
|---|---|---|
| Suite unitaria | `python -m pytest -q` | Estados, pipeline, extracción, comparación, RAG, UI y CLI |
| Humo de extremo a extremo | `python scripts/smoke_test.py` | Flujo con pausa/reanudación y exportación |
| Calidad del índice | `python scripts/rag_quality_test.py` | Índice, recuperación, filtros y CLI |
| Evaluación reproducible | `python scripts/rag_eval.py --unit-only` | Casos de recuperación, extracción y comparación sin red |
| Salud del sistema | `python -m agent.cli doctor` | Índice, frescura y configuración del modelo |

La evaluación no se limita a «¿responde?»: comprueba que un `met` sin evidencia se
degrada, que un `not_met` exige contradicción y que los estados de *fallback* se
reflejan en el informe. La tasa de `unclear` (32 de 41 criterios en la ejecución
medida) se trata como una señal de honestidad, no como un fallo que haya que ocultar.

---

## 8. Trazas, evidencias y tres peticiones de ejemplo

### 8.1 Qué se conserva de cada ejecución

Cada ejecución deja un JSON con:

- el perfil de entrada,
- las oportunidades recuperadas y sus criterios,
- los veredictos y sus evidencias,
- las decisiones humanas (acción, justificación y marca de tiempo),
- el uso de modelos (peticiones, tokens, modelo),
- los estados de recuperación, extracción, comparación e índice,
- la ruta del informe Markdown.

Ese JSON es la traza reproducible de la ejecución. El informe Markdown es la vista
legible para la persona. Las copias públicas de las tres ejecuciones de ejemplo están en
[`evidence/trazas/`](evidence/trazas/), sin claves ni datos personales.

### 8.2 Tres peticiones de ejemplo

| # | Petición | Perfil | Qué demuestra | Evidencia |
|---|---|---|---|---|
| 1 | «Busca ayudas para una pyme hotelera rural que quiere digitalizar reservas y mejorar la eficiencia energética» | Turismo, Canarias, consolidada, 120.000 € | Recuperación y comparación con un perfil de pyme | Ejecución `caf433b5` (12 dic): 10 oportunidades, 41 criterios, 9 `met`, 32 `unclear`, 0 `not_met`; 26 peticiones, 106.461 tokens, 0,00 USD, 329,5 s |
| 2 | «Busca financiación para una startup que desarrolla un asistente de IA para pymes y subvenciones» | IA/software, Valencia, seed, 250.000 € | Cambio de sector, etapa y comunidad; recuperación semántica | Ejecución `f7f8b59f` (9 dic): 4 oportunidades incluidas tras revisión; 1 `met`, 3 `unclear` |
| 3 | «Busca ayudas para una cooperativa agrícola ecológica que quiere riego eficiente y trazabilidad digital» | Agroalimentario, Andalucía, consolidada, 90.000 € | Tercer dominio y tercera comunidad; generalización y *fallback* controlado | Ejecución `5f5fad05` (14 dic): 6 oportunidades, 27 criterios, 7 `met`, 20 `unclear`, 0 `not_met`; 21 peticiones, 73.927 tokens; la comparación cayó al modo determinista tras una respuesta vacía del modelo |

> **Nota sobre la tercera petición.** Las tres ejecuciones son reales y se conservan
> como `RunState` JSON y como informe Markdown. La tercera ilustra además el
> comportamiento del sistema ante un fallo del modelo gratuito: la respuesta vacía no
> rompe la ejecución; se activa el modo determinista y el informe indica el resultado.
> Para reproducirla:
>
> ```bash
> python -m agent.cli run --profile docs/documentation/evidence/perfil-agro.json --strict-rag
> ```
>
> Los tres perfiles y el resumen de las ejecuciones están en
> [`evidence/`](evidence/). No se deben presentar resultados inventados: la evidencia
> debe ser la ejecución real.

### 8.3 Decisiones humanas registradas

Las tres ejecuciones de ejemplo en `evidence/trazas/` contienen decisiones de tipo
`confirm` para todas las oportunidades: demuestran que el checkpoint y el registro
*append-only* funcionan de extremo a extremo, pero no una revisión crítica.

El vídeo demo publicado ([https://youtu.be/tq4lZwoIO9w](https://youtu.be/tq4lZwoIO9w),
2:10) sí muestra una revisión humana real en la interfaz Gradio: sobre una lista corta de
tres oportunidades, la persona revisora **rechaza** `bdns:934562` con la justificación
“Doesn't match this company's profile.” (≈ 01:12–01:14), **acepta** las otras dos y
**confirma** la revisión para generar el informe final (≈ 01:18–01:22), que incluye la
tabla **Human decisions** con acción, oportunidad y justificación, además del aviso de
que el informe es una ayuda de lectura y no una decisión de elegibilidad. Los detalles y
las capturas están en [`HUMAN_JUDGMENT_EVIDENCE.md`](HUMAN_JUDGMENT_EVIDENCE.md).

> **Nota de transparencia:** en la versión de la interfaz que aparece en el vídeo, el
> campo de justificación conservaba el texto entre oportunidades (por eso las dos filas
> `accept` muestran la misma frase); el rechazo es claro y humano, pero las justificaciones
> de los `accept` no deben leerse como una afirmación de encaje. El comportamiento se
> corrigió después en `app.py` (commit `1e45e3d`, 15 dic 2026).

---

## 9. Modelos gratuitos y uso declarado de IA

### 9.1 Cumplimiento de la política de acceso igualitario

- Todos los modelos de *runtime* son variantes `:free` de OpenRouter o pesos abiertos
  ejecutados en local. La configuración está en [`.env.example`](../../.env.example),
  [`src/rag/config.py`](../../src/rag/config.py) y
  [`src/rag/embeddings.py`](../../src/rag/embeddings.py), y la declaración de modelos
  y proveedores en [`AI_DISCLOSURE.md`](AI_DISCLOSURE.md).
- No se ha configurado ningún modelo de pago en el repositorio ni en
  [`.env.example`](../../.env.example) / [`src/rag/config.py`](../../src/rag/config.py).
- El *fallback* determinista funciona sin ninguna clave en
  [`agent/extraction.py`](../../agent/extraction.py) y
  [`agent/matching.py`](../../agent/matching.py) (`deterministic_match`).
- La cuota gratuita es compartida y limitada; por eso el agente usa cachés
  ([`src/rag/cache.py`](../../src/rag/cache.py)), comparación en lote
  ([`agent/matching.py`](../../agent/matching.py)) y modelos por etapa
  ([`src/rag/config.py`](../../src/rag/config.py)). Las mediciones están en
  [`docs/documentation/measurements/README.md`](measurements/README.md) y
  [`measurements/2026-12-12-usage.json`](measurements/2026-12-12-usage.json); una
  ejecución en frío puede consumir del orden de 26 peticiones.
- El código no puede verificar el plan de la cuenta: el equipo debe confirmar en el
  panel del proveedor que la clave usada es gratuita. Esa comprobación se mantiene
  fuera del repositorio público; el estado declarado está en
  [`AI_DISCLOSURE.md`](AI_DISCLOSURE.md).

### 9.2 Uso de IA para construir el proyecto

El uso de asistentes de IA para escribir código, prompts, tests y documentación está
declarado en [`AI_DISCLOSURE.md`](AI_DISCLOSURE.md) y en el registro cronológico
[`docs/ai_log.md`](../ai_log.md). Herramientas declaradas: Claude Sonnet 5.5 (una
sesión), OpenCode con DeepSeek V4.1 Flash Free (varias sesiones) y GitHub Copilot
(una sesión de revisión documental). Todo el código generado se revisó y se ejecutó
localmente; los comandos de verificación están en [`SETUP.md`](SETUP.md), la suite de
pruebas en [`tests/`](../../tests/) (99 tests) y el *smoke test* en
[`scripts/smoke_test.py`](../../scripts/smoke_test.py). Las mediciones de uso están en
[`docs/documentation/measurements/README.md`](measurements/README.md) y
[`measurements/2026-12-12-usage.json`](measurements/2026-12-12-usage.json).

---

## 10. Limitaciones y riesgos

- **Cobertura geográfica**: España, Francia y la UE. Otras convocatorias no aparecen.
- **Frescura**: el corpus se actualiza por lotes; una convocatoria puede haber
  cambiado o cerrado. El informe muestra la fecha de verificación y el estado del
  índice, pero la fuente oficial manda.
- **Ambigüedad**: el lenguaje jurídico no siempre permite un veredicto. En la ejecución
  medida, 32 de 41 criterios quedaron en `unclear`; eso es honestidad, no un fallo.
- **Modelos gratuitos**: cuota compartida, respuestas vacías o JSON inválido. El
  sistema reintenta, usa un modelo de respaldo o cae al modo determinista.
- **Sesgos**: la auditoría formal está documentada en
  [`BIAS_AUDIT.md`](BIAS_AUDIT.md). Encuentra un corpus muy concentrado en español y
  en convocatorias BDNS (91,51 %), menor calidad de extracción en muestras controladas
  en inglés y limitaciones de cobertura geográfica y sectorial. No se usaron métricas
  demográficas de justicia porque no hay datos demográficos fiables; el proyecto no
  afirma ser imparcial.
- **Privacidad**: el perfil y los fragmentos se envían al proveedor cuando el modelo
  está activo. No hay autenticación ni política de retención; no debe describirse como
  sistema privado o conforme al RGPD.
- **Sin Langfuse**: la observabilidad se limita al `RunState` JSON y al informe
  Markdown; las tres trazas reproducibles están en
  [`evidence/trazas/`](evidence/trazas/). No se ha integrado una plataforma externa de
  observabilidad en esta versión.
- **El Space puede quedar por detrás del repositorio**: la versión pública responde sin
  cuenta con el índice real (probado el 15 dic 2026), pero puede no incluir los últimos
  commits de correcciones menores.

---

## 11. Quién hizo cada cosa

La autoría se ha reconstruido a partir del historial de Git (`git log --author`,
`--name-status`), de los archivos que cada persona tocó y de las notas de coordinación
del equipo. El historial es la fuente principal; las notas solo se han usado para
confirmar el reparto cuando dos personas trabajaron sobre la misma área. No se asigna
ningún porcentaje inventado: se indica qué hizo cada persona y dónde se puede
comprobar.

| Miembro | Área principal | Trabajo concreto | Evidencia |
|---|---|---|---|
| **Raúl Muñoz** | Coordinación, ingesta, workflows y Space | Creó el repositorio; definió con el profesor el uso de OpenRouter `:free`, Gradio en Hugging Face Spaces y GitHub Actions; montó la ingesta semanal (BDNS, UE y Francia), dbt y publicación del parquet; construyó la interfaz Gradio, el checkpoint humano y el Space | 61 commits (`rmungar` + `JP`), `0932e37`, `.github/workflows/`, `run_weekly.py`, `src/dbt/`, `app.py`, `ui/` |
| **Carlos Fraidias** | Interfaz y decisiones de plataforma | Descartó BigQuery con argumentos técnicos y de coste (facturación, caducidad del sandbox y credenciales) y respaldó DuckDB; modularizó la interfaz Gradio en `ui/`; creó el script de sincronización con el Space | `cc78cf7`, `ui/__init__.py`, `ui/results.py`, `ui/styles.py`, `app.py`, `i18n.py`, `scripts/sync_space.ps1` |
| **Eduardo Sumariva** | Esqueleto, documentación y comunicación | Implementó el *walking skeleton* con checkpoint humano; creó el registro de IA y el notebook compartido de coordinación; reestructuró la documentación y detectó incoherencias entre documentos; registró al equipo en Devpost y escribió el guion del vídeo | `d80887d`, `654eff0`, `agent/state.py`, `agent/pipeline.py`, `agent/llm.py`, `app.py`, `scripts/smoke_test.py`, `docs/ai_log.md` |
| **Eloy Ruiz** | Ingesta inicial, RAG, agente, pruebas y documentación | Prototipó la ingesta real con DuckDB y dlt; construyó la capa RAG completa; implementó la extracción de criterios, la comparación con evidencia, las cachés y los reintentos; escribió las pruebas, la documentación técnica, las mediciones y este informe | `08565be`, `dea5313`, `c5dc118`, `ca308bc`, `src/rag/`, `agent/extraction.py`, `agent/matching.py`, `tests/`, `docs/documentation/`, `measurements/` |

### 11.1 Raúl Muñoz — coordinación, datos y producto

- **Puesta en marcha.** Creó el repositorio el 7 de noviembre (commit `0932e37`) e
  invitó al resto del equipo.
- **Decisiones de arquitectura.** Trasladó al profesor las dudas del equipo y fijó el
  marco técnico: modelos gratuitos de OpenRouter, interfaz Gradio desplegada en
  Hugging Face Spaces, ingesta pesada fuera del Space y ejecutada en GitHub Actions,
  sin ningún gasto en tiempo de ejecución.
- **Ingesta y actualización.** Conectores de BDNS (España), fondos europeos y ayudas
  francesas (`src/extraction/`), modelos dbt (`src/dbt/`), orquestación semanal
  (`run_weekly.py`) y workflows `.github/workflows/bdns_weekly.yml` y `Embedder.yml`.
  El corpus se publica como parquet en Hugging Face para que el Space lo consuma sin
  credenciales.
- **Interfaz y revisión humana.** `app.py`, `catalog.py`, `i18n.py`, `pipeline.py`,
  `ui/review.py` y `ui/agent_view.py`: formulario de perfil, tarjetas de
  oportunidades, panel de decisión (`accept` / `edit` / `reject` / `add` / `confirm`)
  e informes descargables. Creó el Space de pruebas y coordinó los merges y el reparto
  de tareas.
- **Evidencia.** Es la persona con más commits del repositorio (57 como `JP` y 4 como
  `rmungar`, con varias identidades de Git). También firma la revisión final del
  workflow de ingesta (`5c09051`).

### 11.2 Carlos Fraidias — interfaz y elección de la plataforma de datos

- **Elección de DuckDB frente a BigQuery.** Analizó el coste y los riesgos de BigQuery
  para este proyecto: cuenta de facturación, caducidad de las tablas del *sandbox* a
  los 60 días, credenciales de servicio y latencia por consulta. Su conclusión —usar
  DuckDB en local y en los workflows— es la que quedó en el repositorio.
- **Modularización de la interfaz.** Separó la interfaz Gradio en módulos
  (`ui/styles.py` para estilos, `ui/results.py` para el renderizado de resultados,
  `ui/__init__.py` como paquete) y adaptó `app.py` e `i18n.py` (commit `cc78cf7`,
  11 de diciembre).
- **Despliegue.** Añadió `scripts/sync_space.ps1`, el script que copia la aplicación
  al Space de Hugging Face. Las versiones posteriores de ese script y del panel de
  revisión las completó Raúl.
- **Verificación.** Comprobó el Space durante el desarrollo y trasladó al equipo los
  fallos de despliegue que encontraba.

### 11.3 Eduardo Sumariva — esqueleto, documentación y materiales de entrega

- **Walking skeleton.** Implementó el primer flujo de extremo a extremo con datos
  simulados: `agent/state.py` (`RunState` serializable), `agent/pipeline.py`
  (máquina de estados con `checkpoint_1`), `agent/llm.py`, `app.py`,
  `scripts/smoke_test.py`, `.env.example` y el registro `docs/ai_log.md`
  (commit `d80887d`, 18 de noviembre). Ese esqueleto fijó la pausa humana que hoy
  sigue en el pipeline.
- **Coordinación documental.** Propuso y mantuvo el notebook compartido para
  centralizar ideas, prompts y decisiones, y creó el índice `docs/README.md`.
- **Revisión de la documentación.** En `654eff0` (12 de diciembre) revisó el paquete
  documental y señaló problemas concretos: metadatos de rama obsoletos, cifras de
  chunks contradictorias entre documentos, duplicación de planes en inglés y español,
  referencias a archivos inexistentes y un manifiesto de IA sin terminar.
- **Entrega y comunicación.** Registró al equipo en Devpost con el código de
  invitación, redactó el guion completo del vídeo de tres minutos y participó en la
  definición del alcance y de la idea.

### 11.4 Eloy Ruiz — ingesta inicial, RAG, agente y evidencia

- **Ingesta inicial.** Montó una primera ingesta real con DuckDB y dlt: BDNS de
  España (6 meses), fondos europeos y ayudas francesas (24 meses), con un modelo de
  datos común. La rama `ingest` llegó a 40.134 oportunidades y 32 pruebas en verde
  (24 de noviembre). Raúl industrializó después ese trabajo en los workflows
  semanales y en la publicación del parquet.
- **Capa RAG.** Construyó `src/rag/`: ingestión y troceado, embeddings, almacén
  vectorial, recuperación híbrida (semántica + BM25), filtros exactos por metadatos,
  generación con fuentes y evaluación (`rag_eval.py`, `rag_smoke_test.py`,
  `rag_quality_test.py`). Documentó el diseño en `docs/rag.md`.
- **Agente.** Implementó `agent/extraction.py` (criterios estructurados),
  `agent/matching.py` (reglas de evidencia: `met` exige cita, `not_met` exige
  contradicción, el resto queda `unclear`), `agent/rag_bridge.py`, `agent/prompts.py`
  y `agent/cli.py`. Añadió cachés, comparación en lote, reintentos, exclusión de
  concesiones directas y validación para evitar falsos positivos; con ello bajó una
  primera ejecución en frío de 21 a 12 peticiones al modelo.
- **Pruebas y evidencia.** Amplió la suite de pruebas (92 al 14 dic 2026; 99 en la versión final), mantuvo el *smoke test*
  del flujo completo, midió llamadas, tokens y tiempo (`measurements/`, ejecución
  `caf433b5`) y documentó tres peticiones reales con sus trazas en `evidence/`.
- **Documentación.** Redactó el paquete `docs/documentation/` (arquitectura, puesta
  en marcha, divulgación de IA y tracker), los diagramas Mermaid/PNG y este informe
  en castellano.

### 11.5 Trabajo compartido

Algunas piezas no tienen un único autor y conviene decirlo: la definición de la idea
y del alcance fue una discusión de los cuatro; la interfaz y el Space los tocaron
Raúl y Carlos; la ingesta la inició Eloy y la industrializó Raúl; y la documentación
la escribieron Eduardo y Eloy con revisiones cruzadas. Los commits identifican al
autor de cada cambio, pero no miden las horas de diseño, prueba y coordinación que hay
detrás.

---

## 12. Enlaces de entrega

| Entregable | Enlace / ubicación | Estado |
|---|---|---|
| Repositorio con código y documentación | <https://github.com/rmungar/Funding-Finder> | Público y disponible |
| Inscripción del equipo en el reto | <https://devpost.com/software/funding-finder> — equipo de 4 miembros | Registrado |
| Este informe en castellano | [docs/documentation/INFORME_PROYECTO.md](https://github.com/rmungar/Funding-Finder/blob/main/docs/documentation/INFORME_PROYECTO.md) | Disponible |
| Agente desplegado (Gradio Space) | <https://huggingface.co/spaces/carlosfr05/Funding_Finder> | Público; probado sin cuenta (15 dic 2026) |
| Instrucciones de instalación y uso local | <https://github.com/rmungar/Funding-Finder/blob/main/docs/documentation/SETUP.md> y <https://github.com/rmungar/Funding-Finder#15-installation-and-usage> | Disponibles |
| Vídeo de funcionamiento (2:10, máx. 3 min) | <https://youtu.be/tq4lZwoIO9w> | Publicado en YouTube (15 dic 2026) |
| Página del proyecto en Devpost | <https://devpost.com/software/funding-finder> | Página del reto HETIC; envío final antes del 18 dic 2026 |
| Arquitectura técnica | [docs/documentation/ARCHITECTURE.md](https://github.com/rmungar/Funding-Finder/blob/main/docs/documentation/ARCHITECTURE.md) | Disponible |
| AI Disclosure Statement | [docs/documentation/AI_DISCLOSURE.md](https://github.com/rmungar/Funding-Finder/blob/main/docs/documentation/AI_DISCLOSURE.md) | Disponible |
| Time-Saved Report | [docs/documentation/TIME_SAVED.md](https://github.com/rmungar/Funding-Finder/blob/main/docs/documentation/TIME_SAVED.md) | Disponible |
| Human Judgment evidence | [docs/documentation/HUMAN_JUDGMENT_EVIDENCE.md](https://github.com/rmungar/Funding-Finder/blob/main/docs/documentation/HUMAN_JUDGMENT_EVIDENCE.md) | Disponible |
| Responsible AI y auditoría de sesgos | [Limitaciones y riesgos](#10-limitaciones-y-riesgos), [Responsible AI en AI_DISCLOSURE.md](https://github.com/rmungar/Funding-Finder/blob/main/docs/documentation/AI_DISCLOSURE.md#5-responsible-ai-section) y [BIAS_AUDIT.md](https://github.com/rmungar/Funding-Finder/blob/main/docs/documentation/BIAS_AUDIT.md) | Disponibles |
| Modelos gratuitos en runtime | [Modelos gratuitos y uso declarado de IA](#9-modelos-gratuitos-y-uso-declarado-de-ia) y [AI_DISCLOSURE.md](https://github.com/rmungar/Funding-Finder/blob/main/docs/documentation/AI_DISCLOSURE.md) | Confirmado por el equipo (15 dic 2026) |

---

## Anexo: correspondencia con la rúbrica de la asignatura

| Criterio | Dónde se responde |
|---|---|
| **3a) Uso del PLN** | [Uso del PLN](#3-qué-uso-hace-el-agente-del-pln-criterio-3a): NLU del perfil, RAG semántico, extracción de información, inferencia textual y generación anclada |
| **3d) Utilidad y factibilidad** | [Utilidad y factibilidad](#4-por-qué-es-útil-y-cuándo-es-factible-criterio-3d): por qué es útil, condiciones de aplicabilidad y casos en los que no lo sería; [decisiones humanas](#5-decisiones-que-quedan-en-manos-de-una-persona): qué queda en manos de la persona |
| **3g) Diseño** | [Arquitectura del agente](#6-arquitectura-del-agente) y [detalles técnicos](#7-detalles-técnicos): arquitectura, pipeline, checkpoint, modelos, RAG, interfaz y observabilidad |
| **3g) Tareas** | [Trazas, evidencias y peticiones de ejemplo](#8-trazas-evidencias-y-tres-peticiones-de-ejemplo): tres peticiones de ejemplo y evidencia de ejecución |
| **3g) Aplicación** | [Componentes principales](#64-componentes-principales) y [detalles de la interfaz](#73-interfaz): interfaz Gradio funcional, CLI y pasos de instalación |

---

*Versión final para la entrega del 15 de diciembre de 2026.*

- **Repositorio:** <https://github.com/rmungar/Funding-Finder>
- **Agente desplegado:** <https://huggingface.co/spaces/carlosfr05/Funding_Finder>
- **Vídeo de funcionamiento:** <https://youtu.be/tq4lZwoIO9w>
- **Página del proyecto en Devpost:** <https://devpost.com/software/funding-finder>
