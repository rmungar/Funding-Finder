"""Small gazetteer for locations that are not in the structured geography field.

The BDNS source stores ``geography = ["España"]`` for every call, so a query
such as "ayudas en Valencia" cannot be answered with a geography filter even
though the city is in the title or description.  Ingestion scans the record
text with this gazetteer and stores the matched canonical tags as
``location_1..N`` metadata.  Queries use the same canonical tags, so the
retrieval filter is exact instead of semantic.

The list is intentionally curated: countries are handled by the ``country``
field, and French communes are already covered by ``geography``.  This module
only adds Spanish regions/provinces/major cities and the main French regions.
"""

from __future__ import annotations

import re
from typing import Iterable

from .text import normalize_key

# canonical -> aliases (accents and case are normalized by ``normalize_key``)
LOCATION_ALIASES: dict[str, tuple[str, ...]] = {
    # Countries -------------------------------------------------------------
    "espana": ("España", "Spain", "Espanya"),
    "francia": ("France", "Francia"),
    "union europea": ("Unión Europea", "Union Europeenne", "UE", "EU", "Europa", "Europe"),
    # Spanish autonomous communities ---------------------------------------
    "andalucia": ("Andalucía", "Andalusia"),
    "aragon": ("Aragón", "Aragon"),
    "asturias": ("Asturias", "Principado de Asturias"),
    "baleares": ("Baleares", "Islas Baleares", "Illes Balears", "Mallorca", "Menorca", "Ibiza", "Eivissa", "Formentera"),
    "canarias": ("Canarias", "Islas Canarias", "Tenerife", "Gran Canaria", "Lanzarote", "Fuerteventura", "La Palma", "La Gomera", "El Hierro"),
    "cantabria": ("Cantabria",),
    "castilla la mancha": ("Castilla-La Mancha", "Castilla La Mancha"),
    "castilla y leon": ("Castilla y León", "Castilla-León", "Castilla Leon"),
    "cataluna": ("Cataluña", "Catalunya", "Catalonia"),
    "extremadura": ("Extremadura",),
    "galicia": ("Galicia",),
    "la rioja": ("La Rioja", "Rioja"),
    "madrid": ("Madrid", "Comunidad de Madrid"),
    "murcia": ("Murcia", "Región de Murcia", "Region de Murcia"),
    "navarra": ("Navarra", "Comunidad Foral de Navarra"),
    "pais vasco": ("País Vasco", "Pais Vasco", "Euskadi", "Comunidad Autónoma del País Vasco"),
    "comunidad valenciana": (
        "Comunidad Valenciana",
        "Comunitat Valenciana",
        "Comunidad de Valencia",
        "País Valencià",
        "Pais Valencia",
        "Valenciana",
    ),
    # Spanish provinces and major cities -----------------------------------
    "valencia": ("Valencia", "València", "Valencià"),
    "alicante": ("Alicante", "Alacant"),
    "castellon": ("Castellón", "Castello", "Castelló"),
    "barcelona": ("Barcelona",),
    "girona": ("Girona", "Gerona"),
    "lleida": ("Lleida", "Lérida", "Lerida"),
    "tarragona": ("Tarragona",),
    "almeria": ("Almería", "Almeria"),
    "cadiz": ("Cádiz", "Cadiz"),
    "cordoba": ("Córdoba", "Cordoba"),
    "granada": ("Granada",),
    "huelva": ("Huelva",),
    "jaen": ("Jaén", "Jaen"),
    "malaga": ("Málaga", "Malaga"),
    "sevilla": ("Sevilla", "Seville"),
    "huesca": ("Huesca",),
    "teruel": ("Teruel",),
    "zaragoza": ("Zaragoza", "Saragossa"),
    "albacete": ("Albacete",),
    "ciudad real": ("Ciudad Real",),
    "cuenca": ("Cuenca",),
    "guadalajara": ("Guadalajara",),
    "toledo": ("Toledo",),
    "avila": ("Ávila", "Avila"),
    "burgos": ("Burgos",),
    "leon": ("León", "Leon"),
    "palencia": ("Palencia",),
    "salamanca": ("Salamanca",),
    "segovia": ("Segovia",),
    "soria": ("Soria",),
    "valladolid": ("Valladolid",),
    "zamora": ("Zamora",),
    "badajoz": ("Badajoz",),
    "caceres": ("Cáceres", "Caceres"),
    "a coruna": ("A Coruña", "La Coruña", "Coruña", "Coruna"),
    "lugo": ("Lugo",),
    "ourense": ("Ourense", "Orense"),
    "pontevedra": ("Pontevedra",),
    "oviedo": ("Oviedo",),
    "gijon": ("Gijón", "Gijon"),
    "santander": ("Santander",),
    "bilbao": ("Bilbao", "Bilbo"),
    "san sebastian": ("San Sebastián", "San Sebastian", "Donostia"),
    "vitoria": ("Vitoria", "Gasteiz"),
    "pamplona": ("Pamplona", "Iruña", "Iruña"),
    "logrono": ("Logroño", "Logrono"),
    "merida": ("Mérida", "Merida"),
    "cartagena": ("Cartagena",),
    "elche": ("Elche", "Elx"),
    "algeciras": ("Algeciras",),
    "jerez": ("Jerez", "Jerez de la Frontera"),
    "marbella": ("Marbella",),
    "torrevieja": ("Torrevieja",),
    "benidorm": ("Benidorm",),
    "gandia": ("Gandía", "Gandia"),
    "sagunto": ("Sagunto", "Sagunt"),
    "denia": ("Denia", "Dénia"),
    # French regions and major cities --------------------------------------
    "ile de france": ("Île-de-France", "Ile-de-France", "Ile de France", "Paris"),
    "normandie": ("Normandie", "Normandía", "Normandia"),
    "bretagne": ("Bretagne", "Bretaña", "Bretana"),
    "occitanie": ("Occitanie", "Occitania"),
    "hauts de france": ("Hauts-de-France", "Hauts de France"),
    "grand est": ("Grand Est", "Grand-Est"),
    "auvergne rhone alpes": ("Auvergne-Rhône-Alpes", "Auvergne Rhone Alpes"),
    "nouvelle aquitaine": ("Nouvelle-Aquitaine", "Nouvelle Aquitaine"),
    "pays de la loire": ("Pays de la Loire", "Pays-de-la-Loire"),
    "centre val de loire": ("Centre-Val de Loire", "Centre Val de Loire"),
    "bourgogne franche comte": ("Bourgogne-Franche-Comté", "Bourgogne Franche Comte"),
    "provence alpes cote d azur": ("Provence-Alpes-Côte d'Azur", "Provence Alpes Cote d'Azur", "Région Sud", "Region Sud"),
    "corse": ("Corse", "Córcega", "Corcega"),
    "guadeloupe": ("Guadeloupe", "Guadalupe"),
    "martinique": ("Martinique", "Martinica"),
    "guyane": ("Guyane", "Guayana"),
    "reunion": ("La Réunion", "La Reunion", "Réunion", "Reunion"),
    "mayotte": ("Mayotte",),
    "nouvelle caledonie": ("Nouvelle-Calédonie", "Nouvelle Caledonie"),
    "polynesie francaise": ("Polynésie française", "Polynesie francaise"),
}

# Child -> parent.  Ingestion stores both, so "Comunitat Valenciana" also
# matches a call that only mentions Alicante or Castellón.
LOCATION_PARENTS: dict[str, str] = {
    "valencia": "comunidad valenciana",
    "alicante": "comunidad valenciana",
    "castellon": "comunidad valenciana",
    "barcelona": "cataluna",
    "girona": "cataluna",
    "lleida": "cataluna",
    "tarragona": "cataluna",
    "almeria": "andalucia",
    "cadiz": "andalucia",
    "cordoba": "andalucia",
    "granada": "andalucia",
    "huelva": "andalucia",
    "jaen": "andalucia",
    "malaga": "andalucia",
    "sevilla": "andalucia",
    "huesca": "aragon",
    "teruel": "aragon",
    "zaragoza": "aragon",
    "albacete": "castilla la mancha",
    "ciudad real": "castilla la mancha",
    "cuenca": "castilla la mancha",
    "guadalajara": "castilla la mancha",
    "toledo": "castilla la mancha",
    "avila": "castilla y leon",
    "burgos": "castilla y leon",
    "leon": "castilla y leon",
    "palencia": "castilla y leon",
    "salamanca": "castilla y leon",
    "segovia": "castilla y leon",
    "soria": "castilla y leon",
    "valladolid": "castilla y leon",
    "zamora": "castilla y leon",
    "badajoz": "extremadura",
    "caceres": "extremadura",
    "merida": "extremadura",
    "a coruna": "galicia",
    "lugo": "galicia",
    "ourense": "galicia",
    "pontevedra": "galicia",
    "oviedo": "asturias",
    "gijon": "asturias",
    "santander": "cantabria",
    "bilbao": "pais vasco",
    "san sebastian": "pais vasco",
    "vitoria": "pais vasco",
    "pamplona": "navarra",
    "logrono": "la rioja",
    "cartagena": "murcia",
    "elche": "comunidad valenciana",
    "benidorm": "comunidad valenciana",
    "gandia": "comunidad valenciana",
    "sagunto": "comunidad valenciana",
    "denia": "comunidad valenciana",
}

COUNTRIES = {"espana", "francia", "union europea"}

# Build one alternation regex.  Longest aliases first so "Comunitat
# Valenciana" is consumed before the shorter "Valenciana" alias.
_ALIAS_TO_CANONICAL: dict[str, str] = {}
for _canonical, _aliases in LOCATION_ALIASES.items():
    for _alias in _aliases:
        _ALIAS_TO_CANONICAL[normalize_key(_alias)] = _canonical

_ALIAS_PATTERN = re.compile(
    r"(?<!\w)("
    + "|".join(
        re.escape(alias)
        for alias in sorted(_ALIAS_TO_CANONICAL, key=len, reverse=True)
    )
    + r")(?!\w)"
)


def _matches(text: str | None) -> set[str]:
    normalized = normalize_key(text)
    if not normalized:
        return set()
    return {
        _ALIAS_TO_CANONICAL[match.group(1)]
        for match in _ALIAS_PATTERN.finditer(normalized)
    }


def extract_locations(
    text: str | None,
    *,
    include_parents: bool = True,
    include_countries: bool = False,
) -> list[str]:
    """Return canonical location tags found in ``text``.

    ``include_parents`` adds the autonomous community / region for a province
    or city.  ``include_countries`` is off by default because countries are
    already stored in the exact ``country`` metadata field.
    """
    found = _matches(text)
    if not include_countries:
        found -= COUNTRIES
    if include_parents:
        found |= {
            LOCATION_PARENTS[tag]
            for tag in list(found)
            if tag in LOCATION_PARENTS
        }
    return sorted(found)


def extract_countries(text: str | None) -> list[str]:
    """Return canonical country tags found in ``text`` (for query parsing)."""
    return sorted(_matches(text) & COUNTRIES)


def location_tags_for(value: str | None) -> list[str]:
    """Normalize a user-supplied location (CLI or profile) to canonical tags."""
    tags = extract_locations(value, include_parents=False, include_countries=False)
    if tags:
        return tags
    normalized = normalize_key(value)
    return [normalized] if normalized else []


def aliases() -> Iterable[str]:
    """Expose the normalized aliases (useful for tests and diagnostics)."""
    return _ALIAS_TO_CANONICAL.keys()
