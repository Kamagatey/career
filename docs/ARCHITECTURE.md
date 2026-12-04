# Architecture
Couches : `pages/` (UI) → `agents/` (orchestration IA) → `services/` (OpenAI, web, extraction, analyse)
→ `database/` (accès Sheets via repositories, indépendant de Streamlit) ; `sources/` = un connecteur par institution
(`BaseSource` : `list_jobs()`, `fetch_job()`) ; `utils/` = config, dédoublonnage, validation.
Principe : Python exécute (collecte, calculs, stats), le modèle interprète (extraction, synthèse).
Décisions : Sheets = seul stockage ; listes stockées en JSON ; compteurs de compétences recalculés depuis OPPORTUNITIES ;
onglet AI_USAGE pour tracer tokens/coûts ; offres expirées jamais supprimées ; champs inconnus = null + `missing_fields`.

## Interface (Phase 5)
`ui/common.py` : mise en page, accès aux repositories (connexion mise en cache), chargement des offres (rafraîchi toutes les 5 min ou via le bouton), graphiques.
Pages : 1 Dashboard · 2 Opportunities (filtres, fiche, favoris) · 3 Skills Intelligence (classement, groupes, évolution, associations, synthèse IA)
· 4 My Learning Path (profil, formations, score explicable, écarts) · 5 Market Analysis (vue d'ensemble, comparaison, publics cibles, questions IA) · 6 Scraping & Sources.
Calculs dans `services/analysis_service.py`, `skills_service.py`, `matching_service.py` (fonctions pures, testées). `agents/intelligence_agent.py` : Python calcule un contexte compact, le modèle l'interprète.
Heuristiques à connaître : niveau de diplôme, public cible (doctorants, jeunes diplômés) et « métiers cibles » sont déduits par mots-clés ; ils sont signalés comme tels dans l'interface.
