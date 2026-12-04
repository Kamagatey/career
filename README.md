# International Career Intelligence

Outil personnel de veille sur les opportunités et les compétences recherchées dans les institutions internationales
(BAD, Banque mondiale, FMI en version 1 ; BCEAO, UEMOA, ONU, OCDE… ajoutables).
Stack : Python · Streamlit · Google Sheets (stockage central) · API OpenAI (Responses + Web Search) · GitHub Actions.

## État du projet
Phases 1 à 7 terminées côté code, Phase 8 : tests automatiques faits (50), **aucun test réel encore effectué** (Sheet, OpenAI, portails).
Prochaine étape : suivre `docs/CHECKLIST_PREMIERE_COLLECTE.md`. Historique détaillé : `CHANGELOG.md`.

## Démarrage rapide
```bash
pip install -r requirements.txt
cp .env.example .env            # puis renseigner les valeurs (jamais commitées)
pytest                          # 50 tests, sans réseau
ICI_BACKEND=memory streamlit run app.py     # essai de l'interface sans Google Sheets (données vides)
streamlit run app.py            # avec Google Sheets et OpenAI configurés
python -m scripts.collect --institutions wb --force-all   # une collecte en ligne de commande
```

## Les six pages
Dashboard · Opportunities · Skills Intelligence · My Learning Path · Market Analysis · Scraping & Sources.
Tous les chiffres viennent des offres enregistrées dans Google Sheets ; aucune donnée fictive n'est affichée comme réelle.

## Principes de fiabilité
- Une information absente de l'annonce reste vide et est listée dans `missing_fields` : rien n'est inventé.
- Chaque compétence extraite doit citer un passage exact de l'annonce, vérifié par Python ; sinon elle est rejetée.
- Les pages sont lues avec `robots.txt` respecté ; une page injoignable ou rendue en JavaScript ne crée jamais d'offre.
- Les offres expirées ou disparues sont conservées (statut `expired` / `unreachable`).
- Les annonces inchangées ne sont pas réanalysées (hash du texte) ; les opérations IA se coupent avec `AI_ENABLED=false`.
- Les coûts ne sont jamais estimés sans tarif saisi par l'utilisateur (onglet PRICING).

## Documentation
`docs/ARCHITECTURE.md` · `docs/DATABASE_SCHEMA.md` · `docs/OPENAI_AGENT.md` · `docs/DEPLOYMENT.md` · `docs/CHECKLIST_PREMIERE_COLLECTE.md` · `CHANGELOG.md`.

## Ajouter une institution
1. Créer `sources/<nom>.py` (sous-classe de `BaseSource`, domaines officiels) et l'enregistrer dans `sources/registry.py`.
2. Ajouter l'institution depuis la page « Scraping & Sources » (URL officielle, domaines supplémentaires, catégories).

## Limites connues (liste consolidée)
- Connecteurs non éprouvés sur les vrais portails : filtre d'URL d'offres heuristique (`job_url_hints`), Banque mondiale probablement rendue en JavaScript (Playwright écrit mais jamais exécuté), hôte Workday du FMI et portail de la BAD à confirmer.
- Niveau de diplôme, publics cibles et « métiers cibles » déduits par mots-clés (signalés dans l'interface).
- Synonymes de compétences : liste de départ à enrichir (`services/skills_service.py`).
- Pas d'export PDF (Markdown seulement). Interface en français uniquement.
- Écritures « remplacer tout » (profil, formations, tarifs, SKILLS) non atomiques sur Google Sheets.
- Vérification des conditions d'utilisation de chaque portail : à faire par toi avant la première collecte réelle.
