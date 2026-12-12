# Documentation — Funding Finder

Index of everything under `docs/`. There are three kinds of documents here:
the **submission package** (what judges read), the **technical guides**, and
**internal material** kept for traceability. Start with the submission package.

## Reading order (judges and reviewers)

1. [`../README.md`](../README.md) — what the project is and how to run the CLI.
2. [`documentation/README.md`](documentation/README.md) — Spanish submission tracker: status, owners, risks and final checklist.
3. [`documentation/ARCHITECTURE.md`](documentation/ARCHITECTURE.md) — verified pipeline, human checkpoint, RAG and known risks.
4. [`documentation/SETUP.md`](documentation/SETUP.md) — install, headless CLI, tests and optional RAG.
5. [`documentation/AI_DISCLOSURE.md`](documentation/AI_DISCLOSURE.md) — models, providers, gaps, human judgment and responsible AI.
6. [`rag.md`](rag.md) — RAG layer: corpus, index build, retrieval, cost control and troubleshooting.

## Canonical sources

When two documents disagree, these win:

| Topic | Canonical document |
|---|---|
| Implemented architecture and known risks | [`documentation/ARCHITECTURE.md`](documentation/ARCHITECTURE.md) |
| Setup and local usage | [`documentation/SETUP.md`](documentation/SETUP.md) |
| Runtime models and AI disclosure | [`documentation/AI_DISCLOSURE.md`](documentation/AI_DISCLOSURE.md) |
| Measured calls, tokens and wall-clock time | [`documentation/measurements/`](documentation/measurements/) |
| RAG internals | [`rag.md`](rag.md) |
| AI tools used to build the project | [`ai_log.md`](ai_log.md) |

## Index snapshots (dated numbers)

The repository has built the index more than once: an earlier local Qwen build
and the published remote-embedding index. Their opportunity and chunk counts
differ, so do not mix them. The canonical, dated table and the explanation live
in [`rag.md` § Index snapshots](rag.md#index-snapshots).

`python -m src.rag.cli stats` is the authority for the index installed on your
machine. The dropdown catalogue in
[`../filtros-desplegables-oportunidades.md`](../filtros-desplegables-oportunidades.md)
is a dated snapshot of the published index.

## Language policy

- **English:** technical documents, so judges can evaluate them directly.
- **Spanish:** the submission tracker in `documentation/`, the derived RAG guide
  and the dropdown catalogue.
- The root `README.md` is in English; `Instrucciones.md` is a Spanish quickstart.

## Document map

### Submission package — `documentation/`

| File | Language | Purpose |
|---|---|---|
| [`documentation/README.md`](documentation/README.md) | ES | Status tracker, work split, risks and final checklist. |
| [`documentation/ARCHITECTURE.md`](documentation/ARCHITECTURE.md) | EN | What the code actually implements, with diagrams. |
| [`documentation/SETUP.md`](documentation/SETUP.md) | EN | Reproducible install and usage. |
| [`documentation/AI_DISCLOSURE.md`](documentation/AI_DISCLOSURE.md) | EN | Models, AI-assisted building, human judgment, responsible AI. |
| [`documentation/measurements/`](documentation/measurements/) | EN | Measured calls, tokens and wall-clock time, plus the script that reproduces the run. |

### Technical guides and disclosure records

| File | Language | Purpose |
|---|---|---|
| [`rag.md`](rag.md) | EN | Canonical RAG guide. |
| [`rag-funcionamiento-local-vs-remoto.md`](rag-funcionamiento-local-vs-remoto.md) | ES | Derived Spanish summary of the RAG; `rag.md` is canonical. |
| [`ai_log.md`](ai_log.md) | EN | Per-session log of AI tools and models. |
| [`AI Manifest.md`](AI%20Manifest.md) | EN | Summary tables of building and runtime models. |
| [`funding-finder-flow.html`](funding-finder-flow.html) | EN | Visual flow diagram (open in a browser). |

### Internal material (not part of the submission package)

These are planning and reference documents from the design phase. They are kept
for traceability and do not describe the shipped behaviour.

| File | Purpose |
|---|---|
| [`Summary.md`](Summary.md) | Challenge brief. |
| [`AI Agents for Founders Challenge Project Plan.md`](AI%20Agents%20for%20Founders%20Challenge%20Project%20Plan.md) | Project plan (EN). |
| [`Reto AI Agents for Founders plan del proyecto.md`](Reto%20AI%20Agents%20for%20Founders%20plan%20del%20proyecto.md) | Project plan (ES). |
| [`Cinco ideas de solución para el reto AI Agents for Founders.md`](Cinco%20ideas%20de%20soluci%C3%B3n%20para%20el%20reto%20AI%20Agents%20for%20Founders.md) | Ideation notes (ES). |
| [`Build guide step by step for the AI agent.md`](Build%20guide%20step%20by%20step%20for%20the%20AI%20agent.md) | Generic build guide (EN). |

Related files outside this folder:

- [`../filtros-desplegables-oportunidades.md`](../filtros-desplegables-oportunidades.md) — dated catalogue of dropdown values extracted from the index.
- [`../Instrucciones.md`](../Instrucciones.md) — Spanish quickstart for the data-ingestion scripts.
