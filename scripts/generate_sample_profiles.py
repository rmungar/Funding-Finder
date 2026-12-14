"""Generate synthetic company-profile PDFs for testing the document upload.

The generated files mirror the structure of ``samples/profil-boulangerie.pdf``:
a one-page project profile with company, activity, project, funding need,
figures, search terms and location. They are synthetic demo data.

Usage:
    python scripts/generate_sample_profiles.py
    python scripts/generate_sample_profiles.py --out docs/samples
"""

from __future__ import annotations

import argparse
from pathlib import Path

PAGE_WIDTH = 595
PAGE_HEIGHT = 842
MARGIN_X = 56
TOP_Y = 790
BOTTOM_Y = 56
LINE_WIDTH = 88

PROFILES = [
    {
        "filename": "perfil-hotel-rural-canarias.pdf",
        "lines": [
            "PERFIL DE PROYECTO - HOTEL RURAL",
            "",
            "Empresa: Hotel Rural Los Volcanes S.L., creada en 2012 en La Orotava,",
            "Tenerife, España.",
            "Actividad: hotel rural de 16 habitaciones con restaurante de cocina local,",
            "12 empleados. Sector: turismo y hostelería.",
            "Proyecto: digitalización de reservas y recepción, instalación de placas",
            "solares y mejora del aislamiento térmico del edificio.",
            "Necesidad de financiación: 120 000 EUR.",
            "  - digitalización y eficiencia energética: 75 000 EUR",
            "  - obras de rehabilitación: 45 000 EUR",
            "Facturación 2025: 480 000 EUR. Aportación propia: 30 000 EUR.",
            "",
            "Búsqueda: subvención, préstamo o garantía bancaria para una pyme",
            "turística consolidada. País: España. Región: Canarias.",
        ],
    },
    {
        "filename": "perfil-cooperativa-agroecologica-cordoba.pdf",
        "lines": [
            "PERFIL DE PROYECTO - COOPERATIVA AGROECOLÓGICA",
            "",
            "Entidad: Cooperativa Agroecológica Tierra Viva, fundada en 2011 en",
            "Córdoba, España.",
            "Actividad: producción y comercialización de hortalizas ecológicas, 28 socios",
            "y 14 empleados. Sector: agroalimentario.",
            "Proyecto: instalación de riego eficiente por goteo y sistema de trazabilidad",
            "digital de la producción y de la cadena de suministro.",
            "Necesidad de financiación: 90 000 EUR.",
            "  - sistema de riego eficiente: 55 000 EUR",
            "  - trazabilidad digital: 35 000 EUR",
            "Facturación 2025: 1 250 000 EUR. Financiación propia: 20 000 EUR.",
            "",
            "Búsqueda: subvención pública o préstamo para modernización de explotaciones",
            "agrarias y digitalización. País: España. Región: Andalucía.",
        ],
    },
    {
        "filename": "perfil-startup-ia-valencia.pdf",
        "lines": [
            "PERFIL DE PROYECTO - STARTUP DE INTELIGENCIA ARTIFICIAL",
            "",
            "Empresa: SubvenIA S.L., constituida en 2024 en Valencia, España.",
            "Actividad: asistente de inteligencia artificial que ayuda a pymes a",
            "encontrar y gestionar subvenciones públicas, 6 empleados.",
            "Sector: inteligencia artificial y software.",
            "Fase: seed. Proyecto: lanzamiento comercial y ampliación del equipo",
            "de desarrollo y de producto.",
            "Necesidad de financiación: 250 000 EUR.",
            "  - producto y tecnología: 120 000 EUR",
            "  - contratación de equipo: 80 000 EUR",
            "  - marketing y expansión: 50 000 EUR",
            "Facturación 2025: 45 000 EUR en pilotos. Aportación propia: 25 000 EUR.",
            "",
            "Búsqueda: subvención, préstamo participativo o ayuda pública para una",
            "startup en fase seed. País: España. Comunidad: Comunidad Valenciana.",
        ],
    },
    {
        "filename": "profil-hotel-rural-pyrenees.pdf",
        "lines": [
            "PROFIL DE PROJET - HÔTEL RURAL",
            "",
            "Entreprise : SARL Les Cimes d'Aure, créée en 2015 à Saint-Lary-Soulan,",
            "France.",
            "Activité : hôtel-restaurant rural de 18 chambres, 9 salariés, clientèle",
            "familiale et randonneurs. Secteur : tourisme et hôtellerie.",
            "Projet : rénovation énergétique du bâtiment, installation d'une pompe à",
            "chaleur et digitalisation de la réservation en ligne.",
            "Besoin de financement : 180 000 EUR.",
            "  - travaux d'isolation : 95 000 EUR",
            "  - pompe à chaleur : 45 000 EUR",
            "  - logiciel de réservation : 20 000 EUR",
            "  - accompagnement : 20 000 EUR",
            "Chiffre d'affaires 2025 : 640 000 EUR. Apport : 40 000 EUR.",
            "",
            "Recherche : subvention, prêt bancaire garanti ou crédit d'impôt pour un",
            "hôtel rural. Pays : France. Région : Occitanie.",
        ],
    },
    {
        "filename": "profil-association-culturelle-marseille.pdf",
        "lines": [
            "PROFIL DE PROJET - ASSOCIATION CULTURELLE",
            "",
            "Structure : Association La Fabrique Sonore, association loi 1901 créée",
            "en 2018 à Marseille, France.",
            "Activité : ateliers de musique et de création numérique pour jeunes et",
            "scolaires, 4 salariés et 25 bénévoles. Secteur : culture et éducation.",
            "Projet : ouverture d'un tiers-lieu culturel et achat de matériel de studio",
            "et d'instruments de musique.",
            "Besoin de financement : 75 000 EUR.",
            "  - équipement et instruments : 45 000 EUR",
            "  - travaux d'aménagement : 20 000 EUR",
            "  - fonctionnement du lieu : 10 000 EUR",
            "Budget annuel 2025 : 210 000 EUR. Apport : 8 000 EUR.",
            "",
            "Recherche : subvention publique, mécénat ou appel à projets pour une",
            "association culturelle. Pays : France. Région : Provence-Alpes-Côte d'Azur.",
        ],
    },
    {
        "filename": "perfil-pyme-economia-circular-bilbao.pdf",
        "lines": [
            "PERFIL DE PROYECTO - PYME DE ECONOMÍA CIRCULAR",
            "",
            "Empresa: ReutilizaBiz S.L., pyme creada en 2020 en Bilbao, España.",
            "Actividad: reciclaje de envases industriales y fabricación de embalajes",
            "reutilizables, 22 empleados. Sector: economía circular y medio ambiente.",
            "Proyecto: nueva línea de lavado y acondicionamiento de envases para",
            "ampliar la capacidad de la planta.",
            "Necesidad de financiación: 320 000 EUR.",
            "  - maquinaria de lavado: 230 000 EUR",
            "  - obra civil: 60 000 EUR",
            "  - homologaciones y certificaciones: 30 000 EUR",
            "Facturación 2025: 1 800 000 EUR. Aportación propia: 60 000 EUR.",
            "",
            "Búsqueda: subvención europea o regional para economía circular, préstamo",
            "verde o garantía bancaria. País: España. Región: País Vasco.",
        ],
    },
]


def _wrap(text: str, width: int = LINE_WIDTH) -> list[str]:
    """Wrap a line while preserving a simple hanging indent for bullets."""
    if not text:
        return [""]
    indent = ""
    body = text
    if text.startswith("  - "):
        indent = "    "
        body = "  - " + text[4:]
    words = body.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = word if not current else f"{current} {word}"
        if current and len(candidate) > width:
            lines.append(current)
            current = indent + word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def _escape_pdf_text(text: str) -> bytes:
    raw = text.encode("cp1252", errors="replace")
    return raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def _page_stream(lines: list[tuple[str, str]]) -> bytes:
    parts: list[bytes] = [b"BT\n"]
    y = TOP_Y
    for kind, text in lines:
        if not text:
            y -= 10
            continue
        font = b"/F2" if kind == "title" else b"/F1"
        size = 14 if kind == "title" else 11
        parts.append(b"1 0 0 1 %d %d Tm\n" % (MARGIN_X, y))
        parts.append(font + b" " + str(size).encode() + b" Tf\n")
        parts.append(b"(" + _escape_pdf_text(text) + b") Tj\n")
        y -= 20 if kind == "title" else 17
    parts.append(b"ET\n")
    return b"".join(parts)


def _build_pdf(lines: list[str]) -> bytes:
    rendered: list[tuple[str, str]] = []
    for i, raw in enumerate(lines):
        kind = "title" if i == 0 else "body"
        for wrapped in _wrap(raw):
            rendered.append((kind, wrapped))
    if rendered:
        rendered.insert(1, ("body", ""))

    pages: list[list[tuple[str, str]]] = []
    current: list[tuple[str, str]] = []
    y = TOP_Y
    for kind, text in rendered:
        if text:
            if y < BOTTOM_Y:
                pages.append(current)
                current = []
                y = TOP_Y
            current.append((kind, text))
            y -= 20 if kind == "title" else 17
        else:
            if y < BOTTOM_Y:
                pages.append(current)
                current = []
                y = TOP_Y
            current.append((kind, ""))
            y -= 10
    if current:
        pages.append(current)

    objects: list[bytes] = []
    # 1 catalog, 2 pages, 3 regular font, 4 bold font
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    kids = " ".join(f"{5 + 2 * i} 0 R" for i in range(len(pages)))
    objects.append(
        (f"<< /Type /Pages /Kids [ {kids} ] /Count {len(pages)} >>").encode()
    )
    objects.append(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
        b"/Encoding /WinAnsiEncoding >>"
    )
    objects.append(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold "
        b"/Encoding /WinAnsiEncoding >>"
    )

    for i, page_lines in enumerate(pages):
        content = _page_stream(page_lines)
        content_id = 6 + 2 * i
        objects.append(
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_WIDTH} {PAGE_HEIGHT}] "
                f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
                f"/Contents {content_id} 0 R >>"
            ).encode()
        )
        objects.append(
            b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n"
            + content + b"endstream"
        )

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for idx, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{idx} 0 obj\n".encode())
        out.extend(obj)
        out.extend(b"\nendobj\n")

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    out.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        out.extend(f"{offset:010d} 00000 n \n".encode())
    out.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode()
    )
    return bytes(out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="docs/samples", help="output directory")
    args = parser.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    for profile in PROFILES:
        path = out_dir / profile["filename"]
        path.write_bytes(_build_pdf(profile["lines"]))
        print(f"Wrote {path}")


if __name__ == "__main__":
    main()
