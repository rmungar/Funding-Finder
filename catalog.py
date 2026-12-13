"""Dropdown values for the Funding Finder Space.

Label (``en``/``fr``) -> exact value stored in the Chroma index.  Never send a
label to Chroma: ``pyme``/``pme``, ``abierta``, ``concesion directa
instrumental`` are the strings the index was built with.
"""

CANDIDATES = 200  # chunks read before the sector/beneficiary post-filter
TOP_K = 6

COUNTRIES = {
    "ES": {"en": "Spain", "fr": "Espagne"},
    "FR": {"en": "France", "fr": "France"},
    "EU": {"en": "EU-wide", "fr": "UE"},
}

# needles: normalized Spanish/French tags, matched against `sectors_norm`.
SECTORS = {
    "ia": {
        "en": "AI / technology",
        "fr": "IA / technologie",
        "needles": ("inteligencia artificial", "programacion informatica",
                    "servicios de informacion", "investigacion", "innovacion"),
    },
    "digital": {
        "en": "Digital / software",
        "fr": "Numérique / logiciel",
        "needles": ("programacion informatica", "telecomunicaciones", "servicios de informacion"),
    },
    "agricultura": {
        "en": "Agriculture / agri-food",
        "fr": "Agriculture / agroalimentaire",
        "needles": ("agricultura", "ganaderia", "silvicultura", "pesca", "agro-alimentaire"),
    },
    "cultura": {
        "en": "Culture / arts",
        "fr": "Culture / arts",
        "needles": ("actividades artisticas", "creacion artistica", "bibliotecas", "museos", "cultura"),
    },
    "salud": {
        "en": "Health / social services",
        "fr": "Santé / action sociale",
        "needles": ("actividades sanitarias", "servicios sociales"),
    },
    "educacion": {
        "en": "Education / training",
        "fr": "Éducation / formation",
        "needles": ("educacion", "formacion"),
    },
    "construccion": {
        "en": "Construction / housing",
        "fr": "Construction / logement",
        "needles": ("construccion", "inmobiliarias", "renovation", "amenagement"),
    },
    "hosteleria": {
        "en": "Hospitality / tourism",
        "fr": "Hôtellerie / tourisme",
        "needles": ("hosteleria", "hotellerie", "tourisme", "restauration"),
    },
    "comercio": {
        "en": "Retail / commerce",
        "fr": "Commerce / distribution",
        "needles": ("comercio",),
    },
    "transporte": {
        "en": "Transport / logistics",
        "fr": "Transport / logistique",
        "needles": ("transporte", "almacenamiento"),
    },
    "energia": {
        "en": "Energy / sustainability",
        "fr": "Énergie / durabilité",
        "needles": ("energia", "renovable", "eficiencia"),
    },
    "industria": {
        "en": "Industry / manufacturing",
        "fr": "Industrie / fabrication",
        "needles": ("industria manufacturera", "industrie"),
    },
    "empleo": {
        "en": "Employment / jobs",
        "fr": "Emploi",
        "needles": ("empleo", "trabajo"),
    },
    "investigacion": {
        "en": "Research / innovation",
        "fr": "Recherche / innovation",
        "needles": ("investigacion", "innovacion", "cientificas"),
    },
    "medio_ambiente": {
        "en": "Environment / waste / water",
        "fr": "Environnement / déchets / eau",
        "needles": ("saneamiento", "residuos", "agua"),
    },
    "deporte": {
        "en": "Sport",
        "fr": "Sport",
        "needles": ("deportivas", "deporte"),
    },
    "audiovisual": {
        "en": "Audiovisual / media",
        "fr": "Audiovisuel / médias",
        "needles": ("edicion", "radiodifusion", "produccion", "contenidos"),
    },
}

BENEFICIARIES = {
    "pyme": {
        "en": "SME",
        "fr": "PME",
        "needles": ("pyme", "pme"),
    },
    "persona_fisica": {
        "en": "Freelancer / sole trader",
        "fr": "Indépendant / auto-entrepreneur",
        "needles": ("personas fisicas", "professions liberales"),
    },
    "gran_empresa": {
        "en": "Large company",
        "fr": "Grande entreprise",
        "needles": ("gran empresa", "eti et grande entreprise"),
    },
    "asociacion": {
        "en": "Non-profit / association",
        "fr": "Association / fondation",
        "needles": ("personas juridicas que no desarrollan actividad economica",),
    },
    "administracion_local": {
        "en": "Local authority",
        "fr": "Collectivité locale",
        "needles": ("collectivites territoriales",),
    },
    "artesania": {
        "en": "Craft business",
        "fr": "Artisanat",
        "needles": ("artisanat", "metiers d art"),
    },
    "economia_social": {
        "en": "Social economy",
        "fr": "Économie sociale et solidaire",
        "needles": ("economie sociale et solidaire",),
    },
}

# values: exact `opportunity_type_norm` stored in the index.
TYPES = {
    "grant": {
        "en": "Grant",
        "fr": "Subvention",
        "values": ("concesion directa instrumental", "concesion directa canonica",
                   "concurrencia competitiva canonica", "subvention", "aide", "appel a projet"),
    },
    "loan": {
        "en": "Loan",
        "fr": "Prêt",
        "values": ("pret", "pret d honneur", "avance remboursable", "credit bail"),
    },
    "guarantee": {
        "en": "Guarantee",
        "fr": "Garantie",
        "values": ("garantie",),
    },
    "equity": {
        "en": "Equity",
        "fr": "Prise de participation",
        "values": ("participation en capital",),
    },
    "tax_relief": {
        "en": "Tax relief",
        "fr": "Allègement fiscal",
        "values": ("allegement fiscal", "exoneration de charges sociales"),
    },
}

# No stage metadata in the index: these keys are read by the matching rule
# (agent/matching.py `_STAGE_TERMS`), so keep the exact spellings.
STAGES = {
    "idea": {"en": "Idea", "fr": "Idée"},
    "pre-seed": {"en": "Pre-seed", "fr": "Pré-amorçage"},
    "seed": {"en": "Seed", "fr": "Amorçage"},
    "serie a": {"en": "Series A", "fr": "Série A"},
    "growth": {"en": "Growth", "fr": "Croissance"},
}
