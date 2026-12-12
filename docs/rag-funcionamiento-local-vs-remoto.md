# RAG de Funding Finder: qué se hace en local, qué sale a Internet y cómo ahorrar peticiones a OpenRouter

> Documento explicativo del funcionamiento real del RAG implementado en `src/rag/` y de su integración con el agente (`agent/`). El objetivo es dejar claro **qué cómputo ocurre en tu máquina**, **qué cruza la red**, **cuántas peticiones consume cada operación** y **qué se puede mover a local o resolver sin ningún modelo de IA** para no gastar la cuota de OpenRouter.
>
> **Guía derivada.** Este documento resume [`rag.md`](rag.md), que es la fuente
> canónica. Verificado el 2026-12-11; si hay discrepancia, manda `rag.md`. Las
> cifras de chunks son snapshots fechados: ver
> [`README.md` § Index snapshots](README.md#index-snapshots-dated-numbers).

---

## 1. Resumen en 30 segundos

| Fase | Qué ocurre | ¿Sale a Internet? | ¿Usa un modelo de IA? |
|---|---|---|---|
| Descarga del corpus | Se baja el parquet de Hugging Face | Sí (solo la primera vez, luego caché) | No |
| Normalización + chunking | Limpieza, metadatos, troceado | No | No |
| Embeddings del corpus | Vectorizar el corpus (~43k chunks con el build local de Qwen; ~31,5k en el índice publicado) | **Solo si `RAG_EMBEDDING_BACKEND=openrouter`** | Sí (modelo de embeddings) |
| Almacenamiento | Chroma persistente en `data/rag_index/` | No | No |
| Búsqueda | Filtros + vector + BM25 + RRF | Solo el embedding de la consulta si el backend es remoto | Solo el embedding |
| Extracción de requisitos | Texto → criterios estructurados | Sí si hay `RAG_LLM_MODEL` | Sí (LLM) |
| Matching perfil ↔ criterios | Veredictos `met` / `unclear` / `not_met` | Sí si hay `RAG_LLM_MODEL` | Sí (LLM) |
| Respuesta final RAG | Respuesta redactada con citas | Sí si hay `RAG_LLM_MODEL` | Sí (LLM) |
| Informe / checkpoint / export | Markdown + JSON | No | No |

**Idea clave:** el RAG no necesita un LLM para *recuperar*. La recuperación (filtros, vectores, BM25, fusión) es 100 % local. El LLM solo se usa para tres cosas: **embeddings** (opcional, ya hay alternativa local), **extracción estructurada** y **matching**, y **redacción de la respuesta**.

---

## 2. Piezas del sistema

### Capa RAG (`src/rag/`)

| Archivo | Responsabilidad | Dónde se ejecuta |
|---|---|---|
| `config.py` | Lee todas las variables `RAG_*` en tiempo de llamada | Local |
| `dataset.py` | Descarga el parquet, normaliza registros, calcula metadatos, `is_active`, fechas y cantidades | Descarga remota / procesamiento local |
| `chunking.py` | Trocea cada convocatoria en ventanas de 256 tokens con solape de 32 | Local |
| `embeddings.py` | `Embedder` (Qwen local con `sentence-transformers`) o `RemoteEmbedder` (OpenRouter) | Local o remoto según backend |
| `store.py` | Colección Chroma persistente con distancia coseno | Local |
| `retriever.py` | Búsqueda vectorial + BM25 + fusión RRF + post-filtros | Local |
| `filters.py` | Extrae filtros exactos de la pregunta con reglas/regex, **sin LLM** | Local |
| `generator.py` | Prompt grounded a LiteLLM + fallback extractivo determinista | Remoto o local |
| `service.py` | Orquesta `search()` / `ask()` / `stats()` / `doctor()` | Local (salvo llamadas al modelo) |
| `ingest.py` | Pipeline parquet → chunks → embeddings → Chroma + manifest | Local (salvo descarga/embeddings remotos) |
| `cli.py` | `ingest`, `search`, `ask`, `stats`, `doctor` | Local |

### Capa agente (`agent/`)

| Archivo | Responsabilidad | Dónde se ejecuta |
|---|---|---|
| `rag_bridge.py` | Convierte los hits del RAG en `Opportunity` y agrupa chunks por convocatoria | Local |
| `extraction.py` | Extrae criterios/documentos/plazo/importe. LLM validado o fallback determinista | Remoto o local |
| `matching.py` | Compara criterios con el perfil. LLM validado o reglas deterministas | Remoto o local |
| `pipeline.py` | `retrieve → extract → matching → checkpoint_1 → draft → export` | Local (salvo pasos LLM) |
| `llm.py` | Wrapper LiteLLM: JSON, validación Pydantic, 1 reintento de reparación, contador de uso | Remoto o local |

---

## 3. Flujo 1 — Construcción del índice (`ingest`)

Comando típico:

```powershell
python -m src.rag.cli ingest --rebuild
```

### Paso a paso

1. **Descarga del parquet** (`dataset.resolve_parquet`).
   - Fuente: Hugging Face `Funding-finder/Funding_Finder_Dataset`.
   - Se guarda en `data/rag_cache/` y se reutiliza en siguientes ejecuciones.
   - **Remoto, pero no es OpenRouter** y no usa IA.

2. **Normalización** (`iter_opportunities` + `_row_to_opportunity`).
   - Tipado, limpieza, defaults de país/geografía por fuente.
   - Cálculo de `is_active` (cerrada, expirada, `is_stale`).
   - Metadatos derivados: `amount_value`, `deadline_ordinal`, `location_*`, `sector_*`, `beneficiary_*`, etc.
   - **Local, sin IA.**

3. **Chunking** (`chunk_opportunity`).
   - Si el registro cabe en 256 tokens → 1 chunk.
   - Si no, se parte por secciones con 32 tokens de solape y se repite la cabecera (`Convocatoria`, `Organismo`, `Plazo`, `Importe`…) en cada ventana.
   - Con backend local se usa el tokenizer de Qwen; con backend OpenRouter se usa `RegexTokenizer` (aproximado).
   - **Local, sin IA.**

4. **Embeddings** (`build_embedder`).
   - `RAG_EMBEDDING_BACKEND=local` → `Qwen/Qwen3-Embedding-0.6B` en `sentence-transformers`. **0 peticiones a OpenRouter.**
   - `RAG_EMBEDDING_BACKEND=openrouter` → peticiones por lotes a OpenRouter. **Sí consume cuota.**
   - El corpus completo son ~21.375 filas y ~42.852 chunks con el tokenizer de Qwen en el build local del 27 nov (~31,5k en el índice publicado del 11 dic, que usa el tokenizer regex). El coste en peticiones depende del tamaño de lote:

   | Backend | `RAG_EMBEDDING_BATCH_SIZE` | Peticiones aproximadas del corpus completo |
   |---|---|---|
   | `local` | N/A | **0** |
   | `openrouter` | 1024 (por defecto) | ~31–42 |
   | `openrouter` | 2048 | ~16–21 |

5. **Almacenamiento** (`VectorStore.upsert`).
   - Chroma persistente en `data/rag_index/` con distancia coseno.
   - **Local.**

6. **Manifest** (`_write_manifest`).
   - `manifest.json` con modelo, dimensión, chunks, fecha, versión de metadatos.
   - **Local.**

### Coste de un `ingest --rebuild`

- Con la configuración actual del repo (**embeddings locales**): **0 peticiones a OpenRouter**, pero coste de CPU/GPU.
- Con embeddings remotos: ~31–42 peticiones con el lote por defecto, es decir, **casi toda la cuota diaria gratuita** (50/día) en una sola ingesta.

> Nota de rendimiento: con CPU, Qwen3-Embedding-0.6B tarda del orden de 6–7 s por chunk; el corpus completo puede tardar días. Con CUDA (RTX 3060) baja a ~23 minutos. Por eso el `.env` actual usa backend local con `RAG_EMBEDDING_DEVICE=auto`.

---

## 4. Flujo 2 — Consulta (`search` / `ask`)

### `search`

1. **Filtros automáticos** (`filters.extract_filters`).
   - País, fuente, estado, idioma, tipo, sector, beneficiario, ubicación, importe.
   - Basado en tablas de sinónimos, regex y `normalize_key` (sin acentos).
   - **Local, sin IA.** Nunca se usa un LLM para interpretar la pregunta.

2. **Embedding de la consulta** (`retriever._vector_search` → `embedder.encode_query`).
   - Local o remoto según backend.

3. **Búsqueda vectorial** en Chroma con el `where` exacto.
   - **Local.**

4. **Búsqueda BM25** sobre todo el corpus (se carga en memoria la primera vez).
   - **Local.**

5. **Fusión RRF** (Reciprocal Rank Fusion) de ambas listas.
   - **Local.**

6. **Post-filtros** (`contains` / `contains_any`) y descarte de convocatorias expiradas.
   - **Local.**

### `ask` = `search` + generación

7. **Generación** (`generator.generate`).
   - Si `RAG_LLM_MODEL` está vacío o falla: **respuesta extractiva determinista** con las convocatorias recuperadas, plazos, importes y enlaces.
   - Si hay modelo: **1 petición de chat** a OpenRouter/LiteLLM.
   - **Remoto solo si hay modelo.**

### Coste de un `ask`

| Configuración | Peticiones a OpenRouter |
|---|---|
| Embeddings locales + sin LLM | **0** |
| Embeddings locales + LLM | **1** (chat) |
| Embeddings remotos + LLM | **2** (1 embedding + 1 chat) |
| Embeddings remotos + sin LLM | **1** (embedding) |

---

## 5. Flujo 3 — Pipeline del agente (`RAG_AGENT_ENABLED=1`)

Orden real (`agent/pipeline.py`):

```text
retrieve → extract → matching → checkpoint_1 → draft → export
```

### `retrieve`

- Crea `RagService`, comprueba `stats()` y `available()`.
- `build_opportunities()`:
  - Construye una query natural a partir del perfil (`description`, `sector`, `stage`, `location`, `budget`).
  - `service.search(query, k=limit*5, filter_fallback=True)`.
  - Agrupa chunks por `opportunity_id` (máximo `RAG_AGENT_RESULT_LIMIT`, por defecto 10).
  - Por **cada** convocatoria llama a `extract_requirements()`.
- Después llama a `answer_for_profile()` → `service.ask()` para generar la sección "Respuesta RAG".

### `extract`

- Si el paso `retrieve` ya cargó oportunidades reales, **no hace nada**.
- Si no hay datos RAG, carga 3 convocatorias mock.

### `matching`

- Por **cada** convocatoria, convierte sus criterios a `ExtractedRequirements` y llama a `match_criteria()`.
- Aplica guardas: un `met` sin evidencia se degrada a `unclear`.

### `checkpoint_1`, `draft`, `export`

- Pausa para revisión humana, genera el shortlist y escribe Markdown + JSON en `data/runs/`.
- **100 % local, sin IA.**

### Coste de una ejecución del agente

Sea `N = RAG_AGENT_RESULT_LIMIT` (por defecto 10):

| Operación | Peticiones de chat | Peticiones de embedding |
|---|---|---|
| `build_opportunities` → búsqueda | 0 | 1 (o hasta 3 si se relajan filtros) |
| Extracción por convocatoria | **N** | 0 |
| Matching por convocatoria | **N** | 0 |
| `answer_for_profile` → `ask` | **1** | 1 (o hasta 3 con relajación) |
| Reintento de reparación JSON | +1 por respuesta inválida | 0 |
| **Total típico con LLM** | **2N + 1 ≈ 21** | 2–6 |

Con la configuración actual (embeddings locales), las peticiones de embedding son 0 y el coste real es **~21 peticiones de chat por ejecución**. En la cuota gratuita de 50/día, **dos ejecuciones y media agotan el día**. Cada reintento de reparación suma una petición más.

Si se desactiva el LLM (`RAG_LLM_MODEL=`), el coste es **0 peticiones** y se usan extracción, matching y respuesta deterministas.

---

## 6. Qué sale exactamente a Internet

### Sale

| Destino | Cuándo | Para qué | ¿OpenRouter? |
|---|---|---|---|
| `huggingface.co` | `ingest` (primera vez o `--force-download`) | Descargar el parquet del corpus | No |
| OpenRouter `/embeddings` | `ingest` y cada `search`/`ask` **solo si** `RAG_EMBEDDING_BACKEND=openrouter` | Vectorizar chunks y consultas | Sí |
| OpenRouter `/chat/completions` | Si `RAG_LLM_MODEL` no está vacío | Respuesta final, extracción, matching | Sí |
| APIs públicas (BDNS, EU, FR) | Pipeline de ingesta semanal (`run_weekly.py`), **no el RAG** | Traer convocatorias nuevas | No |

### No sale (se queda en local)

- Descarga y lectura del parquet una vez cacheado.
- Normalización, deduplicación, cálculo de metadatos y `is_active`.
- Chunking y tokenización (con backend local).
- Construcción y consulta de Chroma.
- Construcción y consulta de BM25.
- Fusión RRF y post-filtros.
- Extracción de filtros desde la pregunta.
- Extracción determinista de requisitos.
- Matching determinista.
- Respuesta extractiva.
- Checkpoint humano, generación del informe y exportación.

---

## 7. Configuración actual de este repositorio

Leyendo el `.env` (sin exponer la clave):

```dotenv
RAG_EMBEDDING_BACKEND=local
RAG_EMBEDDING_MODEL=Qwen/Qwen3-Embedding-0.6B
RAG_EMBEDDING_DEVICE=auto
RAG_LLM_MODEL=openrouter/meta/muse-ember-1.1:free
RAG_LLM_FALLBACK_MODEL=openrouter/nvidia/nemotron-3.5-super-vl:free
RAG_LLM_MAX_TOKENS=3000
RAG_AGENT_ENABLED=1
RAG_AGENT_RESULT_LIMIT=10
RAG_TOP_K=5
RAG_CANDIDATE_K=20
RAG_USE_RRF=1
```

Implicaciones:

- **Los embeddings ya son locales**: la ingesta y cada búsqueda no gastan OpenRouter. El build local del 27 nov (42.852 chunks, dimensión 1024) se construyó con Qwen; el índice publicado del 11 dic usa embeddings remotos y 2048 dimensiones, así que no son intercambiables.
- **El LLM sí es remoto**: respuesta final, extracción y matching consumen la cuota gratuita.
- **El agente está activado**: cada ejecución completa hace ~21 peticiones de chat con el límite por defecto.

> Si se cambia el modelo de embeddings hay que reconstruir el índice (`ingest --rebuild`): los vectores no son portables entre modelos. `stats`/`doctor` lo detectan y avisan.

---

## 8. Presupuesto de peticiones a OpenRouter

La cuota gratuita de OpenRouter es compartida entre embeddings y chat: **20 peticiones/minuto y 50/día** mientras no se hayan comprado 10 $ en créditos; después pasa a **1.000/día**.

| Escenario | Peticiones por ejecución del agente |
|---|---|
| Local embeddings + LLM (config actual) | ~21 chat |
| Local embeddings + LLM, `RAG_AGENT_RESULT_LIMIT=5` | ~11 chat |
| Local embeddings + sin LLM | **0** |
| Embeddings remotos + LLM | ~21 chat + ~2–6 embeddings |
| Embeddings remotos + sin LLM | ~2–6 embeddings |

Comandos que **no** gastan cuota con la configuración actual:

```powershell
python -m src.rag.cli stats
python -m src.rag.cli doctor --no-probe
python scripts/rag_smoke_test.py --unit-only
python scripts/rag_eval.py --unit-only
python -m pytest -q
```

`doctor` sin `--no-probe` hace una búsqueda de prueba; con embeddings remotos costaría 1 petición.

---

## 9. Qué se puede hacer en local o sin IA para ahorrar peticiones

### 9.1 Ya implementado y gratuito (no requiere cambios)

1. **Embeddings locales** (`RAG_EMBEDDING_BACKEND=local`).
   - Elimina todas las peticiones de embeddings, tanto de ingesta como de búsqueda.
   - Es la configuración actual.
   - Coste: CPU/GPU y disco. Con GPU es rápido; con CPU el `ingest` completo es lento.

2. **Extracción determinista** (`RAG_LLM_MODEL` vacío).
   - `agent/extraction.py` conserva frases con indicios de elegibilidad (`requisito`, `condición`, `debe`, `beneficiario`, `elegible`, `solicitante`, `excluido`, etc.), extrae documentos, plazos y cantidades con regex.
   - No inventa requisitos: si no hay frase clara, devuelve lista vacía.

3. **Matching determinista** (`agent/matching.py`).
   - Reglas para ubicación, etapa, límite financiero, número de fundadores, forma jurídica, financiación pública previa, TRL y sector.
   - `met` solo con evidencia y dato del perfil; `not_met` solo con contradicción explícita; el resto `unclear`.

4. **Respuesta extractiva** (`generator._extractive_answer`).
   - Lista las convocatorias recuperadas con plazo, importe, sectores, enlace y extracto.
   - Es la respuesta por defecto si no hay modelo o si el modelo falla.

5. **Filtros exactos sin LLM** (`filters.py`).
   - La interpretación de país, sector, beneficiario, ubicación, importe y plazo es puramente determinista.

6. **BM25 + vectorial + RRF**.
   - Toda la recuperación híbrida es local.

**Modo “0 peticiones a OpenRouter” ya disponible:**

```dotenv
RAG_EMBEDDING_BACKEND=local
RAG_LLM_MODEL=
```

Con esto el pipeline completo funciona con extracción, matching y respuesta deterministas. La contrapartida es menor cobertura semántica al interpretar requisitos ambiguos; el diseño ya asume que esos casos quedan en `unclear`.

### 9.2 Mejoras recomendadas, ordenadas por ahorro y esfuerzo

| # | Acción | Ahorro | Esfuerzo | Comentario |
|---|---|---|---|---|
| 1 | Vaciar `RAG_LLM_MODEL` | **100 %** de peticiones de chat | Nulo (config) | Usa extracción/matching/respuesta deterministas. Calidad más conservadora. |
| 2 | Cachear extracción y matching por convocatoria | De ~2N a ~0 en ejecuciones repetidas | Medio | Clave: `opportunity_id` + hash del texto + modelo. El corpus cambia semanalmente; la caché puede guardarse en `data/cache/`. Hoy no existe. |
| 3 | No generar `rag_answer` en modo agente | 1 chat + 1 embedding por ejecución | Bajo | El informe ya tiene el checklist; la sección “Respuesta RAG” es redundante. Requiere un flag o separar el modelo de respuesta. |
| 4 | Hacer **un solo** `matching` para todas las convocatorias | De N a 1 chat | Medio | Concatenar criterios de varias convocatorias en un único prompt JSON. Cuidado con el límite de contexto y con la validación por `criterion_id`. |
| 5 | Reducir `RAG_AGENT_RESULT_LIMIT` | Lineal con N | Nulo (config) | Pasar de 10 a 5 reduce ~21 → ~11 peticiones. |
| 6 | Separar modelos por etapa (`EXTRACTION`, `MATCHING`, `ANSWER`) | Permite dejar LLM solo donde aporta | Bajo/Medio | Hoy `RAG_LLM_MODEL` se comparte en los tres pasos. |
| 7 | LLM local vía Ollama / LM Studio | **100 %** de chat fuera de OpenRouter | Medio (hardware) | Ya soportado con `RAG_LLM_API_BASE`. Ejemplo: `RAG_LLM_MODEL=openai/mi-modelo`, `RAG_LLM_API_BASE=http://127.0.0.1:11434/v1`, `RAG_LLM_API_KEY=not-needed`. |
| 8 | Reutilizar el embedding de la consulta entre relajaciones de filtros | 1–2 embeddings por búsqueda | Bajo | En `service.search_with_filters`, cada candidato relajado vuelve a llamar a `encode_query`. Con backend remoto eso son peticiones extra. Con local no afecta a OpenRouter. |
| 9 | Ingestar solo convocatorias activas (`ingest --active-only`) | Menos chunks y menos lotes | Nulo (flag ya existe) | Solo relevante si se usan embeddings remotos. |
| 10 | Cachear respuestas de `ask` por pregunta normalizada | Repeticiones → 0 | Bajo/Medio | Útil en demos o preguntas frecuentes. |

### 9.3 Arquitectura “sin OpenRouter” (todo local)

Combinación posible:

```dotenv
RAG_EMBEDDING_BACKEND=local
RAG_EMBEDDING_MODEL=Qwen/Qwen3-Embedding-0.6B
RAG_LLM_MODEL=
# o un LLM local:
# RAG_LLM_MODEL=openai/qwen2.5-7b-instruct
# RAG_LLM_API_BASE=http://127.0.0.1:11434/v1
# RAG_LLM_API_KEY=not-needed
```

Resultado:

- Ingesta: 0 peticiones a OpenRouter.
- Búsqueda: 0 peticiones a OpenRouter.
- Extracción/matching/respuesta: 0 peticiones a OpenRouter.
- Todo el cómputo pesado queda en la máquina.

La calidad depende de:

- La cobertura del corpus y de los metadatos (no del LLM).
- La calidad del texto de cada convocatoria.
- Lo conservador que sea el extractor determinista.

El propio proyecto está diseñado para que esto sea aceptable: el RAG es una **ayuda de lectura**, no una decisión de elegibilidad.

---

## 10. Cómo medir y verificar el consumo

1. **Ver el uso acumulado de una ejecución del agente**:
   - `agent.cli` imprime `llm_calls` y tokens al final.
   - El estado (`data/runs/<run_id>.json`) guarda `usage.calls`, `usage.tokens` y `usage.models`.

2. **Comprobar la salud del índice sin gastar cuota**:

   ```powershell
   python -m src.rag.cli stats
   python -m src.rag.cli doctor --no-probe
   ```

3. **Ejecutar la evaluación sin modelo ni red**:

   ```powershell
   python scripts/rag_eval.py --unit-only
   python scripts/rag_smoke_test.py --unit-only
   python -m pytest -q
   ```

4. **Forzar el modo determinista para comparar calidad**:

   ```powershell
   $env:RAG_LLM_MODEL=""
   python -m agent.cli run --profile profile.json --strict-rag
   ```

5. **Volver al modo LLM**:

   ```powershell
   $env:RAG_LLM_MODEL="openrouter/meta/muse-ember-1.1:free"
   ```

---

## 11. Tabla de decisión rápida

| Quiero… | Configuración | Peticiones OpenRouter por ejecución |
|---|---|---|
| Máxima calidad y me sobra cuota | Embeddings remotos + LLM | ~21 chat + embeddings |
| Calidad razonable sin gastar embeddings | Embeddings locales + LLM (actual) | ~21 chat |
| Reducir a la mitad sin tocar código | Embeddings locales + LLM + `RAG_AGENT_RESULT_LIMIT=5` | ~11 chat |
| Cero peticiones, sin instalar nada | Embeddings locales + `RAG_LLM_MODEL=` | **0** |
| Cero peticiones con LLM local | Embeddings locales + Ollama/LM Studio | **0** (OpenRouter) |
| Solo explorar el corpus | `search` o `ask` con `RAG_LLM_MODEL=` | **0** con embeddings locales |

---

## 12. Avisos y errores típicos

- **Cambiar de modelo de embeddings invalida el índice.** Hay que ejecutar `ingest --rebuild`. `stats`/`doctor` avisan si el manifiesto no coincide.
- **El índice actual está construido con Qwen local (1024 dimensiones).** Si se pone un backend remoto con otro modelo, las distancias no son comparables.
- **La cuota gratuita es compartida** entre embeddings y chat; una ingesta remota puede dejar el día sin margen.
- **Un fallo del LLM no rompe el pipeline**: se usa la respuesta extractiva o el fallback determinista, y queda registrado en `rag_error`, `extraction_error` o `matching_error`.
- **El matching determinista es conservador**: devolverá `unclear` en muchos casos. Es intencional; el proyecto prohíbe afirmar que una startup cumple los requisitos.
- **`doctor` sin `--no-probe`** hace una búsqueda de prueba y, con embeddings remotos, consume una petición.
- **`RAG_FILTER_FALLBACK` / `filter_fallback=True`** puede repetir la búsqueda con filtros más amplios. Con embeddings remotos, cada intento vuelve a vectorizar la consulta.

---

## 13. Conclusión

- El RAG ya está diseñado para funcionar **sin depender de un LLM para recuperar**: filtros, Chroma, BM25, RRF y el informe son locales y deterministas.
- La configuración actual **ya ahorra todos los embeddings remotos** usando Qwen local.
- El gasto real de OpenRouter viene de **tres pasos del agente**: extracción (N), matching (N) y respuesta final (1). Con `RAG_LLM_MODEL=` se eliminan los tres y el sistema sigue siendo funcional y trazable.
- Las mejoras de mayor impacto y menor esfuerzo son: **vaciar `RAG_LLM_MODEL`** o **bajar `RAG_AGENT_RESULT_LIMIT`**; la mejora de mayor impacto a medio plazo es **cachear extracción y matching** por convocatoria.

---

### Referencias rápidas

- Guía original del RAG: [`docs/rag.md`](rag.md)
- Configuración: [`src/rag/config.py`](../src/rag/config.py)
- Ingesta: [`src/rag/ingest.py`](../src/rag/ingest.py)
- Recuperación: [`src/rag/retriever.py`](../src/rag/retriever.py)
- Filtros sin LLM: [`src/rag/filters.py`](../src/rag/filters.py)
- Extracción: [`agent/extraction.py`](../agent/extraction.py)
- Matching: [`agent/matching.py`](../agent/matching.py)
- Pipeline: [`agent/pipeline.py`](../agent/pipeline.py)
