"""UI strings (EN/FR) and the label -> value adapter for Gradio dropdowns."""

LANG = {
    "en": {
        "title": "## Funding Finder",
        "subtitle": "Public grants, loans and guarantees for companies, freelancers and "
                    "non-profits in Spain, France and the EU. Every answer is grounded in "
                    "the call descriptions stored in the index.",
        "country": "Country",
        "sector": "Sector",
        "beneficiary": "Who is applying",
        "type": "Funding type",
        "open": "Only open calls",
        "button": "Find funding",
        "output": "Suggested opportunities",
        "any": "Any",
        "note": "EU programmes carry no open/closed flag, so *Only open calls* is "
                "skipped when you pick EU.",
        "no_results": "No opportunity in the index matches this combination. "
                      "Try removing a filter.",
        "index_error": "Could not query the index ({err}). Please try again.",
        "llm_error": "The model did not answer ({err}). Free models are rate-limited; "
                     "try again in a minute.",
        "empty": "The model returned an empty answer.",
        "answer_in": "English",
        "chat_intro": "Ask anything about public funding. Answers come only from the "
                      "call descriptions in the index; the dropdown filters do not apply here.",
        "chat_placeholder": "e.g. grants to open a bakery in Lyon",
        "chat_send": "Send",
        "file_label": "Attach a PDF or .txt (optional)",
        "file_too_big": "That file is larger than 5 MB.",
        "file_empty": "I could not find any text in that file. Scanned PDFs need OCR, "
                      "which this demo does not have.",
        "file_error": "I could not read that file ({err}). Try another one.",
        "chat_file_message": "Analyse this document.",
        "pipeline_intro": "Rebuild the corpus (ingestion). It runs on GitHub Actions and, "
                          "when it succeeds, rebuilds the search index automatically; use "
                          "Run embeddings only to reindex without ingesting. A full run "
                          "takes minutes to a few hours and keeps going if you close the "
                          "page. Afterwards restart the Space to load the new index.",
        "pipeline_password": "Pipeline password",
        "pipeline_limit": "Max records (empty = all)",
        "pipeline_ingest": "Run ingestion",
        "pipeline_embed": "Run embeddings",
        "pipeline_refresh": "Refresh status",
        "pipeline_warning": "⚠️ Ingestion can take up to **3 hours**: BDNS is rate-limited to "
                            "9 requests/s, then dbt rebuilds the mart. The automatic reindex "
                            "adds about **45 minutes**. It runs on GitHub Actions and "
                            "continues if you close the page.",
        "pipeline_confirm": "Confirm ingestion",
        "pipeline_denied": "Wrong password.",
        "pipeline_off": "Pipelines are disabled: set `GH_TOKEN` and `PIPELINE_PASSWORD` "
                        "in the Space secrets.",
        "pipeline_error": "Could not start or read the workflow ({err}).",
        "pipeline_started": "Workflow started.",
        "pipeline_never": "never run",
    },
    "fr": {
        "title": "## Funding Finder",
        "subtitle": "Subventions, prêts et garanties publics pour les entreprises, les "
                    "indépendants et les associations en Espagne, en France et dans l'UE. "
                    "Chaque réponse s'appuie sur les descriptions d'appels stockées dans l'index.",
        "country": "Pays",
        "sector": "Secteur",
        "beneficiary": "Porteur du projet",
        "type": "Type de financement",
        "open": "Appels ouverts uniquement",
        "button": "Trouver des financements",
        "output": "Opportunités suggérées",
        "any": "Tous",
        "note": "Les programmes de l'UE n'ont pas d'indicateur ouvert/fermé : "
                "*Appels ouverts uniquement* est ignoré si vous choisissez UE.",
        "no_results": "Aucune opportunité de l'index ne correspond à cette combinaison. "
                      "Essayez de retirer un filtre.",
        "index_error": "Impossible d'interroger l'index ({err}). Veuillez réessayer.",
        "llm_error": "Le modèle n'a pas répondu ({err}). Les modèles gratuits sont limités ; "
                     "réessayez dans une minute.",
        "empty": "Le modèle a renvoyé une réponse vide.",
        "answer_in": "French",
        "chat_intro": "Posez n'importe quelle question sur les financements publics. Les "
                      "réponses viennent uniquement des descriptions d'appels de l'index ; "
                      "les filtres des listes déroulantes ne s'appliquent pas ici.",
        "chat_placeholder": "ex. subventions pour ouvrir une boulangerie à Lyon",
        "chat_send": "Envoyer",
        "file_label": "Joindre un PDF ou un .txt (facultatif)",
        "file_too_big": "Ce fichier dépasse 5 Mo.",
        "file_empty": "Je n'ai trouvé aucun texte dans ce fichier. Les PDF scannés "
                      "nécessitent un OCR, dont cette démo ne dispose pas.",
        "file_error": "Je n'ai pas pu lire ce fichier ({err}). Essayez-en un autre.",
        "chat_file_message": "Analyse ce document.",
        "pipeline_intro": "Reconstruisez le corpus (ingestion). Il tourne sur GitHub Actions "
                          "et, en cas de succès, reconstruit l'index de recherche "
                          "automatiquement ; utilisez Lancer les embeddings uniquement pour "
                          "réindexer sans ingérer. Une exécution complète prend de quelques "
                          "minutes à quelques heures et continue si vous fermez la page. "
                          "Redémarrez ensuite le Space pour charger le nouvel index.",
        "pipeline_password": "Mot de passe du pipeline",
        "pipeline_limit": "Nombre maximum d'enregistrements (vide = tout)",
        "pipeline_ingest": "Lancer l'ingestion",
        "pipeline_embed": "Lancer les embeddings",
        "pipeline_refresh": "Actualiser le statut",
        "pipeline_warning": "⚠️ L'ingestion peut prendre jusqu'à **3 heures** : BDNS est "
                            "limité à 9 requêtes/s, puis dbt reconstruit le mart. La "
                            "réindexation automatique ajoute environ **45 minutes**. Elle "
                            "tourne sur GitHub Actions et continue si vous fermez la page.",
        "pipeline_confirm": "Confirmer l'ingestion",
        "pipeline_denied": "Mot de passe incorrect.",
        "pipeline_off": "Pipelines désactivés : définissez `GH_TOKEN` et `PIPELINE_PASSWORD` "
                        "dans les secrets du Space.",
        "pipeline_error": "Impossible de lancer ou de lire le workflow ({err}).",
        "pipeline_started": "Workflow lancé.",
        "pipeline_never": "jamais exécuté",
    },
}


def choices(table, lang):
    """Translated label -> exact stored value (Gradio `(label, value)` tuples)."""
    return [(LANG[lang]["any"], "any")] + [(row[lang], key) for key, row in table.items()]
