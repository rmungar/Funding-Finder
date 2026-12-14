"""UI strings (EN/FR) and the label -> value adapter for Gradio dropdowns."""

LANG = {
    "en": {
        "title": "## Funding Finder",
        "theme_label": "Color theme",
        "theme_light": "☀ Light",
        "theme_dark": "☾ Dark",
        "subtitle": "Public grants, loans and guarantees for companies, freelancers and "
                    "non-profits in Spain, France and the EU. Every answer is grounded in "
                    "the call descriptions stored in the index.",
        "country": "Country",
        "sector": "Sector",
        "beneficiary": "Who is applying",
        "type": "Funding type",
        "open": "Only open calls",
        "button": "Analyse",
        "profile_description": "Startup profile",
        "profile_description_placeholder": "A rural hotel company that wants to "
                                           "digitalise bookings and improve energy efficiency.",
        "profile_stage": "Stage",
        "profile_budget": "Budget",
        "profile_limit": "Opportunities to analyse",
        "analysing": "Searching the index and reading the eligibility requirements…",
        "review_pending": "Review every opportunity first: ",
        "output": "Suggested opportunities",
        "searching": "Searching…",
        "results_found": "{n} opportunities found",
        "funder_label": "Funder",
        "deadline_label": "Deadline",
        "amount_label": "Amount",
        "open_badge": "Open",
        "closed_badge": "Closed",
        "view_call": "View call",
        "untitled": "Untitled call",
        "any": "Any",
        "note": "The agent reads each call and marks every requirement as met, unclear or "
                "not met with the evidence it used. Confirm the verdicts in the official call.",
        "no_results": "No opportunity in the index matches this combination. "
                      "Try removing a filter.",
        "review_title": "## Human review",
        "review_intro": "Review each result before generating the final report. "
                        "Your decision stays in this browser session.",
        "review_opportunity": "Opportunity",
        "review_action": "Decision",
        "review_accept": "Accept",
        "review_edit": "Edit",
        "review_reject": "Reject",
        "review_rationale": "Rationale",
        "review_rationale_placeholder": "Explain the decision...",
        "review_record": "Record decision",
        "review_confirm": "Confirm review",
        "index_error": "Could not query the index ({err}). Please try again.",
        "llm_error": "The model did not answer ({err}). Free models are rate-limited; "
                     "try again in a minute.",
        "empty": "The model returned an empty answer.",
        "answer_in": "English",
        "chat_title": "## Ask the funding advisor",
        "chat_intro": "Ask anything about public funding. Answers come only from the "
                      "call descriptions in the index; the dropdown filters do not apply "
                      "here and each question is answered independently.",
        "chat_placeholder": "e.g. grants to open a bakery in Lyon",
        "chat_send": "Send",
        "chat_clear": "Clear conversation",
        "chat_doc_title": "### 📄 Analyze a document",
        "chat_doc_subtitle": "Optional · PDF or TXT · up to 5 MB",
        "chat_doc_help": "The file is summarized into a search query and is not stored. "
                         "Scanned PDFs need OCR and will not work.",
        "chat_no_file": "No document attached.",
        "chat_selected_file": "Document ready to analyze.",
        "chat_upload": "📄 Drop a file or click to browse",
        "chat_remove": "Remove",
        "file_too_big": "That file is larger than 5 MB.",
        "file_empty": "I could not find any text in that file. Scanned PDFs need OCR, "
                      "which this demo does not have.",
        "file_error": "I could not read that file ({err}). Try another one.",
        "chat_file_message": "Analyse this document.",
        "chat_no_results": "No opportunity in the index matches this question. "
                           "Try rephrasing it.",
        "pipeline_title": "## Data pipeline",
        "pipeline_intro": "Refresh funding data and rebuild the search index. Runs continue "
                          "in GitHub Actions if you leave this page. Restart the Space after "
                          "the workflows finish to load the latest index.",
        "pipeline_settings_title": "Run settings",
        "pipeline_settings_info": "These settings apply to both actions. Leave the record "
                                 "limit empty to process everything.",
        "pipeline_password": "Pipeline password",
        "pipeline_limit": "Max records",
        "pipeline_ingest_title": "Ingest and rebuild index",
        "pipeline_ingest_description": "Fetch the latest funding calls. The search index is "
                                       "rebuilt automatically when ingestion finishes.",
        "pipeline_embed_title": "Rebuild embeddings",
        "pipeline_embed_description": "Update the search index from existing records without "
                                      "fetching new calls.",
        "pipeline_status_title": "Workflow status",
        "pipeline_status_description": "Recent GitHub Actions runs for ingestion and embeddings.",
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
        "footer": "**Free demo** · The models behind the answers are free, so the daily "
                  "quota can run out: queries may be slow or fail until it resets. New "
                  "funding data is ingested and the index rebuilt automatically every "
                  "Monday morning, so a call published after the last run can take a few "
                  "hours to show up.",
    },
    "fr": {
        "title": "## Funding Finder",
        "theme_label": "Thème de couleur",
        "theme_light": "☀ Clair",
        "theme_dark": "☾ Sombre",
        "subtitle": "Subventions, prêts et garanties publics pour les entreprises, les "
                    "indépendants et les associations en Espagne, en France et dans l'UE. "
                    "Chaque réponse s'appuie sur les descriptions d'appels stockées dans l'index.",
        "country": "Pays",
        "sector": "Secteur",
        "beneficiary": "Porteur du projet",
        "type": "Type de financement",
        "open": "Appels ouverts uniquement",
        "button": "Analyser",
        "profile_description": "Profil de la startup",
        "profile_description_placeholder": "Une entreprise hôtelière rurale qui veut "
                                           "digitaliser ses réservations et réduire sa consommation.",
        "profile_stage": "Phase",
        "profile_budget": "Budget",
        "profile_limit": "Opportunités à analyser",
        "analysing": "Recherche dans l'index et lecture des critères d'éligibilité…",
        "review_pending": "Examinez d'abord chaque opportunité : ",
        "output": "Opportunités suggérées",
        "searching": "Recherche…",
        "results_found": "{n} opportunités trouvées",
        "funder_label": "Financeur",
        "deadline_label": "Date limite",
        "amount_label": "Montant",
        "open_badge": "Ouvert",
        "closed_badge": "Clôturé",
        "view_call": "Voir l'appel",
        "untitled": "Appel sans titre",
        "any": "Tous",
        "note": "L'agent lit chaque appel et marque chaque critère comme rempli, incertain "
                "ou non rempli avec la preuve utilisée. Vérifiez-les dans l'appel officiel.",
        "no_results": "Aucune opportunité de l'index ne correspond à cette combinaison. "
                      "Essayez de retirer un filtre.",
        "review_title": "## Revue humaine",
        "review_intro": "Examinez chaque résultat avant de générer le rapport final. "
                        "Vos décisions restent dans cette session du navigateur.",
        "review_opportunity": "Opportunité",
        "review_action": "Décision",
        "review_accept": "Accepter",
        "review_edit": "Modifier",
        "review_reject": "Rejeter",
        "review_rationale": "Motif",
        "review_rationale_placeholder": "Expliquez la décision...",
        "review_record": "Enregistrer la décision",
        "review_confirm": "Confirmer la revue",
        "index_error": "Impossible d'interroger l'index ({err}). Veuillez réessayer.",
        "llm_error": "Le modèle n'a pas répondu ({err}). Les modèles gratuits sont limités ; "
                     "réessayez dans une minute.",
        "empty": "Le modèle a renvoyé une réponse vide.",
        "answer_in": "French",
        "chat_title": "## Demandez au conseiller en financements",
        "chat_intro": "Posez n'importe quelle question sur les financements publics. Les "
                      "réponses viennent uniquement des descriptions d'appels de l'index ; "
                      "les filtres des listes déroulantes ne s'appliquent pas ici et chaque "
                      "question reçoit une réponse indépendante.",
        "chat_placeholder": "ex. subventions pour ouvrir une boulangerie à Lyon",
        "chat_send": "Envoyer",
        "chat_clear": "Effacer la conversation",
        "chat_doc_title": "### 📄 Analyser un document",
        "chat_doc_subtitle": "Facultatif · PDF ou TXT · 5 Mo max",
        "chat_doc_help": "Le fichier est résumé en une requête de recherche et n'est pas "
                         "conservé. Les PDF scannés nécessitent un OCR et ne "
                         "fonctionneront pas.",
        "chat_no_file": "Aucun document joint.",
        "chat_selected_file": "Document prêt pour l'analyse.",
        "chat_upload": "📄 Déposez un fichier ou cliquez pour parcourir",
        "chat_remove": "Retirer",
        "file_too_big": "Ce fichier dépasse 5 Mo.",
        "file_empty": "Je n'ai trouvé aucun texte dans ce fichier. Les PDF scannés "
                      "nécessitent un OCR, dont cette démo ne dispose pas.",
        "file_error": "Je n'ai pas pu lire ce fichier ({err}). Essayez-en un autre.",
        "chat_file_message": "Analyse ce document.",
        "chat_no_results": "Aucune opportunité de l'index ne correspond à cette question. "
                           "Essayez de la reformuler.",
        "pipeline_title": "## Pipeline de données",
        "pipeline_intro": "Actualisez les données de financement et reconstruisez l'index de "
                          "recherche. Les exécutions continuent dans GitHub Actions si vous "
                          "quittez cette page. Redémarrez le Space une fois les workflows "
                          "terminés pour charger le dernier index.",
        "pipeline_settings_title": "Paramètres d'exécution",
        "pipeline_settings_info": "Ces paramètres s'appliquent aux deux actions. Laissez la "
                                  "limite vide pour tout traiter.",
        "pipeline_password": "Mot de passe du pipeline",
        "pipeline_limit": "Nombre max. d'enregistrements",
        "pipeline_ingest_title": "Ingestion et reconstruction de l'index",
        "pipeline_ingest_description": "Récupère les derniers appels de financement. L'index "
                                       "de recherche est reconstruit automatiquement à la fin "
                                       "de l'ingestion.",
        "pipeline_embed_title": "Reconstruire les embeddings",
        "pipeline_embed_description": "Met à jour l'index à partir des données existantes, "
                                      "sans récupérer de nouveaux appels.",
        "pipeline_status_title": "État des workflows",
        "pipeline_status_description": "Exécutions récentes GitHub Actions pour l'ingestion "
                                       "et les embeddings.",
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
        "footer": "**Démo gratuite** · Les modèles qui répondent sont gratuits : le quota "
                  "quotidien peut s'épuiser, les requêtes peuvent être lentes ou échouer "
                  "jusqu'à sa réinitialisation. Les nouvelles données de financement sont "
                  "ingérées et l'index reconstruit automatiquement chaque lundi matin : un "
                  "appel publié après la dernière exécution peut mettre quelques heures à "
                  "apparaître.",
    },
}


def choices(table, lang):
    """Translated label -> exact stored value (Gradio `(label, value)` tuples)."""
    return [(LANG[lang]["any"], "any")] + [(row[lang], key) for key, row in table.items()]
