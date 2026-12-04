# Checklist — premier test réel (à faire dans l'ordre)

## 1. Préparation (une fois)
- [ ] Créer le Google Spreadsheet `International_Career_Intelligence` ; noter son identifiant (dans l'URL).
- [ ] Créer un compte de service Google (API Sheets activée), télécharger sa clé JSON (NE PAS la commiter), partager le Sheet avec son e-mail (Éditeur).
- [ ] Créer une clé API OpenAI ; choisir `OPENAI_MODEL` (doit supporter l'outil `web_search`, voir la doc des modèles) et `OPENAI_MODEL_ANALYSIS`.
- [ ] Remplir `.env` (copie de `.env.example`) ; coller le JSON du compte de service sur UNE ligne dans `GOOGLE_SERVICE_ACCOUNT_JSON`.
- [ ] Lire les conditions d'utilisation et `robots.txt` des portails (BAD, Banque mondiale, FMI) ; confirmer l'URL du portail de la BAD et l'hôte Workday du FMI.

## 2. Contrôles sans coût
- [ ] `pytest` : 58 tests réussis.
- [ ] `ICI_BACKEND=memory streamlit run app.py` : les six pages s'ouvrent (vides).
- [ ] `streamlit run app.py` avec le vrai Sheet : les onglets sont créés, la page Scraping & Sources liste 3 institutions.
- [ ] Page Scraping & Sources > Coûts IA : saisir les tarifs officiels du modèle choisi, avec la date.

## 3. Première collecte, minimale
- [ ] `python -m scripts.collect --institutions wb --force-all` (une seule institution ; max. 25 annonces).
- [ ] Lire les logs : combien de liens découverts ? combien `js_required` / `robots_disallowed` / `http_404` ?
- [ ] Ouvrir 3 offres enregistrées dans Opportunities et les comparer à l'annonce officielle : titre, date limite, diplôme, compétences (chaque compétence doit avoir sa citation).
- [ ] Vérifier AI_USAGE : nombre d'appels, tokens, coût estimé (non vide si tarif saisi).
- [ ] Relancer la même commande : aucune nouvelle extraction IA attendue (doublons seulement).

## 4. Si ça ne marche pas
- Aucun lien découvert : modèle sans `web_search`, domaine officiel incomplet, ou `job_url_hints` trop strict (`sources/base_source.py`).
- Beaucoup de `js_required` : relancer avec `--playwright` (`pip install -r requirements-optional.txt` puis `playwright install chromium`).
- Envoyer à Claude : les lignes de log (sans secret), un exemple d'URL découverte, et ce qui est attendu. Documenter chaque problème dans `CHANGELOG.md` (cause probable, test, solution).

## 5. Automatisation
- [ ] Ajouter les secrets GitHub (voir `docs/DEPLOYMENT.md`), lancer le workflow à la main une fois, vérifier l'artefact `backup-sheets`.
- [ ] Déployer sur Streamlit Community Cloud avec les mêmes secrets.
