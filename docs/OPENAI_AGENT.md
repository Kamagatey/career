# Intégration OpenAI
Source consultée (doc officielle, 24/11/2026) : guide « Structured outputs » de developers.openai.com.
Méthode : `client.responses.parse(model, input, text_format=<classe Pydantic>)` -> `output_parsed` (SDK Python 2.x ou plus récent ; testé avec openai 3.59.0).
Mode strict : tous les champs du schéma d'envoi sont requis ; une valeur absente est `null`. D'où `ExtractedJob` (sans valeurs par défaut), distinct de `Opportunity`.
## Garde-fous
- Modèle jamais codé en dur : `OPENAI_MODEL` (extraction) et `OPENAI_MODEL_ANALYSIS` (analyse).
- `AI_ENABLED=false` coupe tout appel (`AIDisabledError`).
- Chaque compétence extraite doit citer un passage exact de l'annonce ; Python rejette les autres et le note dans `extraction_notes`.
- Champs vides listés dans `missing_fields`.
- Essais multiples avec attente exponentielle ; chaque appel écrit une ligne AI_USAGE (date, modèle, tokens).
- Coûts : lus dans `pricing.json` (à remplir depuis la grille officielle, avec date). Sans tarif, le coût reste vide.
## Non fait / à vérifier
- Web Search via Responses (Phase 4) : documentation à consulter à ce moment-là.
- Aucun appel réel à l'API n'a été fait : tests sur faux client uniquement.

## Phase 4 — Agent de recherche
Docs consultées (24/11/2026) : guide « Web search » d'OpenAI. Outil `{"type": "web_search", "filters": {"allowed_domains": [...]}}`,
domaines sans `https://` (sous-domaines inclus) ; sources lues via `include=["web_search_call.action.sources"]`.
Seule l'API Responses supporte le filtrage par domaine. Le modèle de `OPENAI_MODEL` doit donc supporter `web_search` (à vérifier dans la doc des modèles).
Flux : `discover` (recherche web limitée aux domaines officiels, filtre d'URL d'offres) -> `PoliteFetcher` (robots.txt, délai, retries)
-> hash du texte : inchangé = pas de réanalyse IA -> `extract_opportunity` -> validation -> `upsert` -> ligne SCRAPING_LOGS.
Page injoignable ou rendue en JavaScript : jamais d'offre créée, erreur journalisée ; offre déjà connue : conservée, statut mis à jour.
