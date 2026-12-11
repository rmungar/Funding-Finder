import html
from datetime import date

from catalog import COUNTRIES
from i18n import LANG


_MONTHS = {
    "en": ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
           "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
    "fr": ("janv.", "févr.", "mars", "avr.", "mai", "juin",
           "juil.", "août", "sept.", "oct.", "nov.", "déc."),
}

_CARD = (
    "border:1px solid var(--border-color-primary, #c5d7f0);"
    "border-radius:16px;padding:18px 20px;margin:0 0 14px;"
    "background:var(--background-fill-secondary, #eaf2ff);"
    "box-shadow:var(--shadow-drop, 0 1px 2px rgba(30,64,175,.06));"
)


def _clean(value):
    """Collapse whitespace and escape untrusted text for the HTML output."""
    return html.escape(" ".join(str(value or "").split()), quote=True)


def _notice(text):
    return (
        '<div style="border:1px solid var(--border-color-primary, #c5d7f0);'
        'border-radius:14px;padding:16px 18px;'
        'background:var(--background-fill-secondary, #eaf2ff);'
        'color:var(--body-text-color-subdued, #5d7493);font-size:.95rem;">'
        f"{_clean(text)}</div>"
    )


def _loading(t):
    return (
        '<div style="display:flex;align-items:center;gap:10px;'
        'border:1px solid var(--color-accent, #2563eb);'
        'border-radius:14px;padding:16px 18px;'
        'background:var(--color-accent-soft, #dbeafe);'
        'color:var(--color-accent, #1d4ed8);font-size:.95rem;">'
        '<span style="font-size:1.15rem;">⏳</span>'
        f'<span>{_clean(t["searching"])}</span></div>'
    )


def _display_date(stamp, lang):
    """Locale-independent date, e.g. ``11 Dec 2026``."""
    try:
        value = date.fromisoformat(str(stamp)[:10])
    except (TypeError, ValueError):
        return ""
    return f"{value.day} {_MONTHS[lang][value.month - 1]} {value.year}"


def _country_label(code, lang):
    row = COUNTRIES.get(code)
    return row[lang] if row else _clean(code)


def _status(meta):
    """``open``/``closed`` when the metadata can tell, otherwise ``None``."""
    if meta.get("is_open") is False:
        return "closed"
    deadline = meta.get("deadline")
    if deadline:
        try:
            if date.fromisoformat(str(deadline)[:10]) < date.today():
                return "closed"
        except (TypeError, ValueError):
            pass
    return "open" if meta.get("is_open") is True else None


def _badge(status, t):
    if not status:
        return ""
    background, color = {
        "open": ("var(--color-success-soft, #dcfce7)", "var(--color-success, #166534)"),
        "closed": ("var(--color-error-soft, #fee2e2)", "var(--color-error, #991b1b)"),
    }[status]
    label = t["open_badge"] if status == "open" else t["closed_badge"]
    return (
        f'<span style="background:{background};color:{color};border-radius:999px;'
        'padding:4px 10px;font-size:.75rem;font-weight:600;white-space:nowrap;">'
        f"{label}</span>"
    )


def _chip(text):
    return (
        '<span style="display:inline-block;'
        'background:var(--background-fill-primary, #f4f8ff);'
        'color:var(--body-text-color-subdued, #5d7493);'
        'border:1px solid var(--border-color-primary, #c5d7f0);'
        'border-radius:0;padding:5px 10px;font-size:.8rem;margin:0 6px 6px 0;">'
        f"{text}</span>"
    )


# Labels written by ``dataset.document_text``.  Header fields are already shown
# as chips, so drop them; narrative labels are stripped but their text is kept.
_DROP_LABELS = (
    "convocatoria:", "organismo:", "tipo:", "estado:", "plazo de solicitud:",
    "importe:", "sectores:", "beneficiarios:", "ámbito geográfico:",
)
_STRIP_LABELS = (
    "resumen:", "descripción:", "bases reguladoras:", "condiciones de la ayuda:",
    "operaciones elegibles:", "periodo de solicitud:",
)


def _snippet(doc, limit=280):
    body = []
    for raw in str(doc or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        folded = line.casefold()
        if folded.startswith(_DROP_LABELS):
            continue
        for label in _STRIP_LABELS:
            if folded.startswith(label):
                line = line[len(label):].strip()
                break
        if line:
            body.append(line)
    text = " ".join(body)
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0] + "…"
    return _clean(text)


def _card(pair, lang):
    doc, meta = pair
    t = LANG[lang]
    title = _clean(meta.get("title") or t["untitled"])
    organization = _clean(meta.get("organization") or "")
    country = _country_label(meta.get("country"), lang)
    amount = _clean(meta.get("amount_text") or "")
    deadline = _display_date(meta.get("deadline"), lang)

    chips = []
    if organization:
        chips.append(_chip(f"{_clean(t['funder_label'])}: {organization}"))
    if country:
        chips.append(_chip(country))
    if amount:
        chips.append(_chip(f"{_clean(t['amount_label'])}: {amount}"))
    if deadline:
        chips.append(_chip(f"{_clean(t['deadline_label'])}: {deadline}"))

    url = str(meta.get("url") or "")
    link = ""
    if url.startswith(("http://", "https://")):
        link = (
            f'<a href="{html.escape(url, quote=True)}" target="_blank" '
            'rel="noopener noreferrer" style="display:inline-block;margin-top:12px;'
            'background:var(--button-primary-background-fill, #2563eb);'
            'color:var(--button-primary-text-color, #ffffff);text-decoration:none;'
            'border-radius:10px;padding:9px 14px;font-size:.85rem;font-weight:600;">'
            f"{_clean(t['view_call'])} →</a>"
        )

    chip_row = ""
    if chips:
        chip_row = f'<div style="margin:12px 0 4px;">{"".join(chips)}</div>'

    snippet = _snippet(doc)
    excerpt = ""
    if snippet:
        excerpt = (
            '<p style="margin:8px 0 0;color:var(--body-text-color-subdued, #5d7493);'
            'font-size:.9rem;line-height:1.5;">'
            f"{snippet}</p>"
        )

    return (
        f'<div style="{_CARD}">'
        '<div style="display:flex;justify-content:space-between;gap:12px;'
        'align-items:flex-start;">'
        '<div style="font-size:1.05rem;font-weight:700;line-height:1.35;'
        f'color:var(--body-text-color, #173354);">{title}</div>'
        f"{_badge(_status(meta), t)}"
        "</div>"
        f"{chip_row}"
        f"{excerpt}"
        f"{link}"
        "</div>"
    )


def render_results(pairs, lang):
    """HTML cards, one container per opportunity."""
    t = LANG[lang]
    header = (
        '<div style="font-size:.9rem;font-weight:600;'
        'color:var(--body-text-color-subdued, #5d7493);margin:0 0 12px;">'
        f"{_clean(t['results_found'].format(n=len(pairs)))}</div>"
    )
    cards = "".join(_card(pair, lang) for pair in pairs)
    return f"<div>{header}{cards}</div>"
