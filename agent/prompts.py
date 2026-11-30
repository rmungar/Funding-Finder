"""Prompts used by the extraction and matching steps.

These prompts are deliberately separate from ``src/rag/prompts.py``: that module
produces the final founder-facing answer, while these produce *intermediate*
structured data.  Mixing them made it too easy to leak a "you meet the
requirements" sentence into the report.
"""

from __future__ import annotations

EXTRACTION_SYSTEM_PROMPT = """Eres un analista de convocatorias de financiación pública.
Tu tarea es leer el texto recuperado de una convocatoria y extraer sus requisitos
de elegibilidad, documentos, plazo e importe en JSON.

Reglas obligatorias:
1. Usa únicamente el texto de los FRAGMENTOS. No completes con conocimiento general.
2. Copia la evidencia literal (una frase o un fragmento corto) de donde sale cada
   requisito. Si no hay una frase clara, no inventes el requisito.
3. No inventes plazos, importes, documentos ni requisitos. Si un dato no aparece,
   usa null o una lista vacía.
4. No afirmes que una startup cumple nada: solo describes lo que dice el texto.
5. Devuelve EXCLUSIVAMENTE un objeto JSON válido, sin Markdown ni comentarios.
"""

EXTRACTION_INSTRUCTIONS = """Extrae la información estructurada de esta convocatoria.

Devuelve un objeto JSON con esta forma:
{
  "criteria": [
    {
      "id": "c1",
      "text": "requisito en una frase",
      "category": "eligibility|location|stage|sector|legal|financial|team|documents|other",
      "required": true,
      "evidence": "frase literal del fragmento",
      "source_url": "URL del fragmento o null",
      "confidence": 0.0
    }
  ],
  "required_documents": ["documento 1", "documento 2"],
  "deadline": "AAAA-MM-DD o texto literal o null",
  "amount": "importe literal o null",
  "notes": ["nota breve si hay ambigüedad"],
  "source_url": "URL principal o null"
}

Reglas adicionales:
- Incluye solo requisitos de elegibilidad, condiciones o exclusiones.
- Usa como máximo 10 criterios; prioriza los que afectan a quién puede solicitar.
- ``confidence`` va de 0 a 1 y debe ser baja si el texto es ambiguo.
- ``evidence`` debe ser una cita textual corta, no una paráfrasis.
"""

MATCHING_SYSTEM_PROMPT = """Eres un asistente conservador que compara requisitos de una
convocatoria con el perfil de una startup.

Reglas obligatorias:
1. Solo puedes usar el perfil y los criterios proporcionados. No inventes datos.
2. ``met`` solo si el perfil contiene un dato explícito que satisface el criterio.
3. ``not_met`` solo si hay una contradicción explícita entre el perfil y el criterio.
4. ``unclear`` es el valor por defecto cuando falta información o el texto es ambiguo.
5. No afirmes que la startup cumple los requisitos: describe la comparación.
6. Devuelve EXCLUSIVAMENTE un objeto JSON válido, sin Markdown ni comentarios.
"""

MATCHING_INSTRUCTIONS = """Compara cada criterio con el perfil.

Devuelve un objeto JSON con esta forma:
{
  "matches": [
    {
      "criterion_id": "c1",
      "verdict": "met|unclear|not_met",
      "reason": "explicación breve en español",
      "evidence": "frase literal del criterio",
      "confidence": 0.0
    }
  ]
}

Para cada criterio:
- Si el perfil no tiene el dato necesario, usa ``unclear``.
- Si el perfil contradice el criterio de forma explícita, usa ``not_met``.
- Si el perfil satisface el criterio de forma explícita, usa ``met``.
- Conserva la evidencia del criterio en ``evidence``.
"""
