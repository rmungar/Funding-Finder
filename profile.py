"""Turn an uploaded document into a short search query.

The document is untrusted input: it never gets to choose what the app does,
it is only summarised into one English sentence used as the Chroma query.
"""

import os

MAX_BYTES = 5 * 1024 * 1024
MAX_CHARS = 20_000
MAX_PAGES = 15


def read_document(path):
    """Plain text of a PDF/TXT file. Raises ValueError with an i18n key."""
    if os.path.getsize(path) > MAX_BYTES:
        raise ValueError("file_too_big")

    if str(path).lower().endswith(".pdf"):
        from pypdf import PdfReader  # only needed for PDFs

        reader = PdfReader(path)
        text = "\n".join((page.extract_text() or "") for page in reader.pages[:MAX_PAGES])
    else:
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read(MAX_CHARS)

    text = " ".join(text.split())
    if not text:
        raise ValueError("file_empty")
    return text[:MAX_CHARS]


def summarize(client, model, text):
    """One short English sentence describing the funding need in the document."""
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": (
            "Rewrite this document as ONE English sentence suitable as a search query "
            "for public funding opportunities. Keep the country, sector, activity and "
            "amount when present. Answer with the sentence only, no preamble.\n\n"
            f"DOCUMENT:\n{text}"
        )}],
        max_tokens=8000,
    )
    content = (response.choices[0].message.content or "").strip()
    # Free reasoning models can spend the budget thinking and return nothing:
    # fall back to the document itself so the search still has a query.
    return content or text[:500]
