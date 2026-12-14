# Evidencias de ejecución

Este directorio reúne los perfiles de ejemplo usados para demostrar que el agente
resuelve **tres peticiones útiles distintas**. Los perfiles son datos sintéticos de
demostración: no contienen datos personales ni secretos.

## Ejecuciones registradas

| Petición | Perfil | Ejecución | Resultado | Uso medido | Traza |
|---|---|---|---|---|---|
| 1. Pyme hotelera rural | [`perfil-hotel.json`](perfil-hotel.json) | `caf433b5` (12 dic 2026) | 10 oportunidades, 41 criterios: 9 `met`, 32 `unclear`, 0 `not_met` | 26 peticiones, 106.461 tokens, 0,00 USD, 329,5 s | [`JSON`](trazas/caf433b5.json) · [`MD`](trazas/caf433b5.md) |
| 2. Startup de IA para subvenciones | [`perfil-startup-ia.json`](perfil-startup-ia.json) | `f7f8b59f` (9 dic 2026) | 4 oportunidades incluidas; 1 `met`, 3 `unclear`, 0 `not_met` | Sin llamadas de chat (modo determinista) | [`JSON`](trazas/f7f8b59f.json) · [`MD`](trazas/f7f8b59f.md) |
| 3. Cooperativa agrícola ecológica | [`perfil-agro.json`](perfil-agro.json) | `5f5fad05` (14 dic 2026) | 6 oportunidades, 27 criterios: 7 `met`, 20 `unclear`, 0 `not_met` | 21 peticiones, 73.927 tokens; comparación determinista tras respuesta vacía del modelo | [`JSON`](trazas/5f5fad05.json) · [`MD`](trazas/5f5fad05.md) |

Las copias de `trazas/` no contienen claves, correos ni rutas absolutas: solo el perfil
sintético, las oportunidades públicas, las evidencias, las decisiones humanas y el uso
de modelos.

## Qué contiene cada traza

Cada ejecución genera un `RunState` JSON y un informe Markdown en `data/runs/`
(ignorado por git). El JSON conserva:

- el perfil de entrada;
- las oportunidades recuperadas y sus criterios;
- la evidencia textual y la URL de cada criterio;
- las decisiones humanas (`accept`, `edit`, `reject`, `add`, `confirm`) con su
  justificación y marca de tiempo;
- las peticiones, tokens y modelos usados;
- los estados de recuperación, extracción, comparación e índice;
- los errores y la ruta del informe.

El informe Markdown es la vista legible. La copia local de una ejecución se puede
inspeccionar con:

```bash
python -m json.tool data/runs/<run_id>.json
```

## Cómo reproducir una petición

```bash
python -m agent.cli run --profile docs/documentation/evidence/perfil-agro.json --strict-rag
```

Notas:

- La ejecución completa requiere el índice RAG y una clave gratuita de OpenRouter.
- Sin clave, el pipeline funciona con el *fallback* determinista, pero no recupera el
  corpus real.
- Los tiempos y tokens dependen del modelo gratuito, de la caché y del número de
  oportunidades (`RAG_AGENT_RESULT_LIMIT`).
- Estas trazas son registros de ejecución del propio agente. **No se ha integrado
  Langfuse**; si la evaluación exige una plataforma de observabilidad externa, hay que
  añadirla y volver a capturar las trazas.
