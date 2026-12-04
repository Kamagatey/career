# Déploiement (version Phase 5)
1. Créer un Google Spreadsheet `International_Career_Intelligence`, un compte de service Google, et partager le Sheet avec l'e-mail du compte (rôle Éditeur uniquement sur ce fichier). Les onglets sont créés automatiquement au premier lancement.
2. Local : `cp .env.example .env`, remplir, `pip install -r requirements.txt`, `streamlit run app.py`.
   Sans identifiants, `ICI_BACKEND=memory streamlit run app.py` lance l'interface sur des données vides non persistantes (développement).
3. Streamlit Community Cloud : lier le dépôt GitHub, `app.py` comme point d'entrée, coller le contenu de `.streamlit/secrets.toml.example` (valeurs réelles) dans « Secrets ».
4. Saisir les tarifs OpenAI dans Scraping & Sources > Coûts IA (sinon le coût estimé reste vide).
5. GitHub Actions (collecte hebdomadaire) : Phase 7, non faite.

## Collecte automatique (Phase 7)
Workflow : `.github/workflows/weekly_collection.yml`. Il s'exécute chaque jour à 6 h UTC ; `scripts/collect.py` ne collecte que les institutions dont la fréquence
(colonne `collection_frequency` : daily / weekly / monthly) est échue. Les jours sans institution échue, il ne fait aucun appel IA.
1. Dépôt GitHub > Settings > Secrets and variables > Actions : créer les secrets `OPENAI_API_KEY`, `OPENAI_MODEL`, `OPENAI_MODEL_ANALYSIS`, `GOOGLE_SHEETS_ID`, `GOOGLE_SERVICE_ACCOUNT_JSON`.
   Variable optionnelle `AI_ENABLED` (mettre `false` pour couper l'IA, donc la collecte).
2. Lancement manuel : onglet Actions > « Collecte des offres » > Run workflow (options : institutions, ignorer la fréquence, réanalyser, Playwright).
3. Chaque exécution écrit dans SCRAPING_LOGS, met à jour les statuts (offres passées en `expired` d'après leur date limite) et publie une sauvegarde CSV de tous les onglets (artefact `backup-sheets`, conservé 30 jours).
4. Code de sortie : 0 = ok (erreurs partielles possibles, visibles dans les logs), 1 = collecte en échec pour une institution, 2 = secrets manquants ou Sheet inaccessible.
Limites : les exécutions planifiées de GitHub peuvent être décalées de quelques minutes ou suspendues après une longue inactivité du dépôt (à vérifier dans la documentation GitHub).
La collecte manuelle depuis Streamlit (page Scraping & Sources) reste disponible ; les deux écrivent dans le même Sheet.
