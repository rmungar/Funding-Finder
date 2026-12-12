# Exported architecture diagrams

Static exports of the Mermaid diagrams in
[`../ARCHITECTURE.md`](../ARCHITECTURE.md), generated on **2026-12-12** for the
Devpost submission.

| Diagram | Source | Vector | Raster |
|---|---|---|---|
| System at a glance | [`system-planes.mmd`](system-planes.mmd) | [`system-planes.svg`](system-planes.svg) | [`system-planes.png`](system-planes.png) |
| Runtime pipeline | [`runtime-pipeline.mmd`](runtime-pipeline.mmd) | [`runtime-pipeline.svg`](runtime-pipeline.svg) | [`runtime-pipeline.png`](runtime-pipeline.png) |
| Human checkpoint | [`human-checkpoint.mmd`](human-checkpoint.mmd) | [`human-checkpoint.svg`](human-checkpoint.svg) | [`human-checkpoint.png`](human-checkpoint.png) |
| RAG retrieval flow | [`rag-retrieval.mmd`](rag-retrieval.mmd) | [`rag-retrieval.svg`](rag-retrieval.svg) | [`rag-retrieval.png`](rag-retrieval.png) |

Use the **SVG** in Devpost when the platform accepts vector files: it stays sharp
when zoomed. Use the **PNG** as a fallback in slides, forms or platforms that only
accept raster images.

## Regenerate

The `.mmd` files are the editable sources. If you change a diagram in
`ARCHITECTURE.md`, update the matching `.mmd` file and re-export with Mermaid CLI:

```bash
npx -y @mermaid-js/mermaid-cli \
  -i docs/documentation/diagrams/system-planes.mmd \
  -o docs/documentation/diagrams/system-planes.svg \
  -b transparent

npx -y @mermaid-js/mermaid-cli \
  -i docs/documentation/diagrams/system-planes.mmd \
  -o docs/documentation/diagrams/system-planes.png \
  -b white --size 2400
```

Repeat for `runtime-pipeline`, `human-checkpoint` and `rag-retrieval`.

Mermaid CLI downloads a headless browser on first use. If the machine already has
one, pass its path with `-p puppeteer-config.json` to avoid a second download.
