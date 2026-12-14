"""Exact metadata filters, retrieval and the LLM prompt."""

from catalog import BENEFICIARIES, CANDIDATES, COUNTRIES, SECTORS, TOP_K, TYPES
from i18n import LANG


def where_clause(country, funding_type, only_open):
    clauses = []
    if country != "any":
        clauses.append({"country": country})
    if funding_type != "any":
        clauses.append({"opportunity_type_norm": {"$in": list(TYPES[funding_type]["values"])}})
    # EU records have no is_open field: the filter would drop all 248 of them.
    if only_open and country != "EU":
        clauses.append({"is_open": True})
    if not clauses:
        return None
    return clauses[0] if len(clauses) == 1 else {"$and": clauses}


def matches(text, key, table):
    if key == "any":
        return True
    return any(needle in (text or "") for needle in table[key]["needles"])


def query_text(country, sector, funding_type):
    """English query string: the embedding model is multilingual, the query is not."""
    what = TYPES[funding_type]["en"] if funding_type != "any" else "Public funding"
    who = SECTORS[sector]["en"] if sector != "any" else "small business"
    where = {"ES": "in Spain", "FR": "in France", "EU": "in the European Union"}.get(country, "")
    return f"{what} for {who} projects {where}".strip()


def retrieve(collection, country, sector, beneficiary, funding_type, only_open, text=None):
    res = collection.query(
        query_texts=[text or query_text(country, sector, funding_type)],
        n_results=CANDIDATES,
        where=where_clause(country, funding_type, only_open),
        include=["documents", "metadatas"],
    )
    pairs, seen = [], set()
    for doc, meta in zip(res["documents"][0], res["metadatas"][0]):
        oid = meta.get("opportunity_id")
        if oid in seen:
            continue
        if not matches(meta.get("sectors_norm"), sector, SECTORS):
            continue
        if not matches(meta.get("beneficiaries_norm"), beneficiary, BENEFICIARIES):
            continue
        seen.add(oid)
        pairs.append((doc, meta))
        if len(pairs) == TOP_K:
            break
    return pairs


def context_block(pairs):
    blocks = []
    for i, (doc, meta) in enumerate(pairs, 1):
        facts = [
            meta.get("organization"),
            meta.get("country"),
            f"deadline {meta['deadline']}" if meta.get("deadline") else None,
            f"up to {meta['amount_text']}" if meta.get("amount_text") else None,
        ]
        header = " · ".join(str(f) for f in facts if f)
        blocks.append(f"[{i}] {meta.get('title', '')}\n{header}\nURL: {meta.get('url', '')}\n{doc}")
    return "\n\n".join(blocks)


def make_prompt(lang, country, sector, beneficiary, funding_type, pairs):
    t = LANG[lang]
    return f"""You are a funding advisor. Use ONLY the numbered context below.
Applicant profile:
- Country: {COUNTRIES[country][lang] if country != "any" else t["any"]}
- Sector: {SECTORS[sector][lang] if sector != "any" else t["any"]}
- Applicant: {BENEFICIARIES[beneficiary][lang] if beneficiary != "any" else t["any"]}
- Requested funding type: {TYPES[funding_type][lang] if funding_type != "any" else t["any"]}

CONTEXT:
{context_block(pairs)}

Rules:
- You must answer in the same natural language as the applicant profile and question.
- Do not answer in the language of the source data or the UI if it differs.
- Detect the user's language from the complete question and profile text.
- Recommend at most 4 opportunities, best fit first.
- For each one give: name, funder, who is eligible, amount and deadline when present, and the URL.
- Cite the context fragment number, e.g. [2].
- If nothing fits, say so. Never invent a programme, an amount or a URL.
- Tell the user to verify deadlines and eligibility with the official source."""


def make_chat_prompt(lang, question, pairs):
    t = LANG[lang]
    return f"""You answer questions about public funding using ONLY the numbered context below.
QUESTION:
{question}

CONTEXT:
{context_block(pairs)}

Rules:
- Answer the question directly and cite fragments like [2].
- Answer in the same natural language as QUESTION. Do not switch to the language
  of the context or interface; if a question mixes languages, use its primary language.
- Give names, funders, amounts, deadlines and URLs only when they appear in the context.
- If a deadline is in the past, say the call is closed.
- If the context does not answer the question, say so. Never invent a programme, an amount or a URL.
- End with a reminder to verify deadlines and eligibility with the official source."""


def ask(client, model, lang, prompt):
    try:
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=8000,
        )
    except Exception as exc:
        return LANG[lang]["llm_error"].format(err=type(exc).__name__)

    message = response.choices[0].message
    if message.content:
        return message.content
    # Free OpenRouter models are mostly reasoning models: with a small budget
    # they spend it all thinking and return empty content (finish_reason=length).
    choice = response.choices[0]
    print(f"empty answer: model={response.model} finish={choice.finish_reason} usage={response.usage}")
    return LANG[lang]["empty"]
