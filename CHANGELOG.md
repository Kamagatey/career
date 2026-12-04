# Changelog
## Phase 1 — initialisation
- Arborescence, dépendances, config (`utils/config.py`), schémas Pydantic, canonisation d'URL et dédoublonnage.
- Tests : 4 réussis (`tests/test_dedup.py`, `tests/test_schemas.py`).
- Limite connue : intégration OpenAI non commencée ; documentation officielle à consulter avant la Phase 3.

## Phase 2 — Google Sheets (couche d'accès)
- `database/google_sheets.py` : `InMemoryBackend` (tests) et `GSheetsBackend` (gspread, identifiants via config).
- `database/repositories.py` : `OpportunityRepository` (upsert avec dédoublonnage par URL canonique ou identifiant,
  conservation de `collection_date` et des marqueurs favori/intéressant/examiné, passage à `expired` sans suppression).
- Tests : 8 réussis au total, tous sur backend en mémoire.
- NON TESTÉ : `GSheetsBackend` contre un vrai Google Sheet (aucun compte de service fourni à ce stade).
- Limite connue : `upsert` relit tout l'onglet à chaque appel ; à optimiser (lecture unique par collecte) avant la Phase 4.

## Phase 3 — OpenAI
- `services/openai_service.py`, `services/extraction_service.py`, `agents/prompts.py`, `utils/pricing.py`, `docs/OPENAI_AGENT.md`.
- Tests : 12 réussis au total (faux client OpenAI).
- NON TESTÉ : appel réel à l'API (aucune clé fournie) ; la mesure des coûts sur annonces réelles reste à faire.
- Limite : un `.gitignore` ignore `*.json`, donc `pricing.json` ne sera pas versionné ; à décider.

## Phase 4 — Agent de recherche (code seulement, à tester par l'utilisateur avec ses clés)
- Ajouts : `services/scraping_service.py`, `sources/*` (registre, WB, FMI, BAD), `agents/research_agent.py`, `services/container.py`,
  `utils/validators.py`, `utils/helpers.py`, `OpenAIService.search_web`, dépôts Institutions/Logs/Usage/Pricing (cache de lecture : limite de la Phase 2 levée).
- Schéma : onglet `PRICING` (tarifs dans le Sheet), colonnes `extra_domains` et `target_categories` dans INSTITUTIONS. `pricing.json` n'est plus ignoré par git.
- Tests : 20 réussis (faux client, fausses pages, aucun appel réseau).
- NON TESTÉ : tout appel réel (OpenAI Web Search, portails, Google Sheets, Playwright).
- À VÉRIFIER : portail et conditions d'utilisation de la BAD ; hôte Workday du FMI (offres hors imf.org) ; heuristique `job_url_hints`
  à affiner après la 1re collecte ; le portail de la Banque mondiale (Cornerstone) exige probablement Playwright (`js_required`).

## Phase 5 — Interface Streamlit (six pages)
- Ajouts : `app.py`, `pages/1..6`, `ui/common.py`, `services/{analysis,skills,matching}_service.py`, `agents/intelligence_agent.py`, `utils/{targets,profile_seed}.py`, `docs/DEPLOYMENT.md`.
- Compétences normalisées (synonymes), distinction exigée / souhaitée / mentionnée, score de correspondance explicable, tendances 6/12/24 mois uniquement si >= 30 offres par fenêtre.
- Tests : 41 réussis, dont l'exécution de chaque page (AppTest) à vide et sur 3 offres de TEST fictives (jamais affichées en production).
- NON TESTÉ : rendu visuel dans un navigateur (mobile compris), connexion Google Sheets réelle, appels IA réels (synthèses, questions), sélection de ligne dans Opportunities (nécessite un clic).
- Limites connues : export PDF absent (Markdown seulement) ; synonymes limités à une liste de départ (`services/skills_service.py`) à enrichir après les premières collectes ; `replace_all` efface puis réécrit un onglet (profil, formations, tarifs, SKILLS) : un échec en cours de route peut laisser l'onglet incomplet.

## Phase 6 (analyse des compétences) — intégrée aux Phases 5
Normalisation, statistiques, comparaisons par institution / métier / expérience, évolution 6-12-24 mois et associations : `services/skills_service.py`, pages 3 et 5.

## Phase 7 — Automatisation
- `scripts/collect.py` (fréquence par institution, expiration des offres, sauvegarde CSV, codes de sortie), `utils/backup.py`, `utils/logger.py` (masquage des secrets), `.github/workflows/weekly_collection.yml`, section « Collecte automatique » de `docs/DEPLOYMENT.md`.
- Tests : 47 réussis (fréquence échue, expiration, sauvegarde, masquage des secrets, secrets manquants), exécution du workflow NON testée (le YAML est syntaxiquement valide).
- Choix : cron quotidien + décision dans le script, plutôt qu'un cron hebdomadaire fixe, pour que la fréquence reste configurable depuis l'interface.
- Limite : les actions `checkout@v4`, `setup-python@v5`, `upload-artifact@v4` ne sont pas épinglées par hash de commit.

## Phase 8 — Tests et documentation finale (partie réalisable sans accès externe)
- `tests/test_end_to_end.py` : pipeline complet (recherche web simulée -> vraie récupération HTTP avec fausse session -> extraction simulée -> Sheet en mémoire -> indicateurs). Vérifie : URL de suivi canonisée, page JavaScript / 404 / robots.txt / hors domaine non enregistrées, compétence inventée rejetée, 2e passage sans appel IA, offre disparue conservée en `expired`, arrêt propre si l'IA est désactivée.
- Pages vérifiées par AppTest ; recherche de secrets dans le dépôt : aucun motif trouvé ; compilation de tous les fichiers : ok. Tests au total : 50.
- Documents : README final, `docs/CHECKLIST_PREMIERE_COLLECTE.md`.
- NON FAIT (nécessite tes accès) : test réel du Sheet, d'OpenAI et des portails ; déploiement Streamlit Community Cloud ; exécution du workflow GitHub ; test visuel mobile.

## Durcissement Google Sheets et dépendances (2026-12-04)
**Problèmes identifiés à la relecture** (cause probable → solution) :
- Quotas d'écriture (~60/min) dépassés par des `update_row` unitaires en boucle → `update_rows` (un appel `batch_update`), utilisé par `mark_expired_if_past`.
- Aucune gestion des erreurs 429/5xx → `GSheetsBackend._call` : jusqu'à 6 tentatives, backoff 2·4·8·16·32 s.
- `worksheet()` rappelé à chaque lecture/écriture (requête de métadonnées en trop) → feuilles mises en cache.
- `append` en RAW mais `update` en mode par défaut (interprétation de formules/dates) → `RAW` partout.
- Limite de 50 000 caractères par cellule → `database/limits.py` (`clip_cell`) ; les colonnes JSON retirent des éléments de fin au lieu de couper le JSON.
- En-tête non vérifié (décalage silencieux des colonnes si le schéma change) → `ensure_tab` complète les colonnes manquantes à droite, lève `SchemaMismatchError` si les colonnes sont réordonnées/renommées ; l'onglet reçoit un en-tête figé.
- Lignes vidées à la main → ignorées (`read_rows`), les écritures suivantes visent la position réelle.
- Index périmé (Streamlit + collecte simultanée) → `set_flags` relit l'onglet avant d'écrire ; `concurrency` du workflow sérialise déjà les collectes. LIMITE CONNUE : une insertion/suppression de lignes à la main pendant une collecte reste risquée.
- `replace_all` effaçait avant d'écrire (perte de données si échec) → écrit d'abord, efface le reliquat ensuite.
- Messages de configuration explicites (`SheetsConfigError` : JSON invalide, Sheet non partagé, ID erroné), sans secret.
- `tests/test_collect.py::test_nothing_due_makes_no_agent_call` dépendait de la date du jour → date figée.
- Dépendances épinglées (`requirements.txt`, `requirements-optional.txt`) avec licences ; versions relevées dans une installation propre, 58 tests verts.
- Tests : 58 réussis (+8, `tests/test_gsheets_backend.py`, faux classeur).
- NON TESTÉ : `GSheetsBackend` contre un vrai Google Sheet (aucun identifiant fourni). Actions GitHub référencées par tag majeur (`@v4`, `@v5`) : les épingler par SHA est une option de durcissement, à décider par l'équipe.

## Option GOOGLE_SERVICE_ACCOUNT_FILE (2026-12-04)
- Problème : `GOOGLE_SERVICE_ACCOUNT_JSON` collé dans `.env` rejeté (« JSON non valide »). Causes probables : JSON sur plusieurs lignes, guillemets mal appariés, `\n` convertis par python-dotenv (ce dernier cas est désormais toléré via `strict=False`).
- Solution : `GOOGLE_SERVICE_ACCOUNT_FILE=/chemin/vers/cle.json` (utilisé si `GOOGLE_SERVICE_ACCOUNT_JSON` est vide). Le fichier doit rester hors du dépôt, droits 600. Le message d'erreur n'affiche pas le chemin. Pour GitHub Actions et Streamlit Cloud, continuer à utiliser les secrets JSON.
- Tests : 61 réussis.

## Connecteur générique et 15 institutions supplémentaires (2026-12-04)
- `get_source` retourne `BaseSource` (connecteur générique) quand aucune sous-classe dédiée n'existe : une institution ajoutée depuis la page « Scraping & Sources » est collectable sans écrire de code. Un connecteur dédié (`sources/xxx.py` + `registry.py`) reste possible pour des règles spécifiques.
- `host_matches` accepte « hôte/chemin » ; les plateformes de recrutement partagées (SmartRecruiters, Workable, Lever, Greenhouse) sont restreintes au premier segment du chemin (ex. `careers.smartrecruiters.com/OECD`) pour ne jamais admettre les offres d'autres entreprises. La recherche web reçoit les hôtes seuls (`search_domains`).
- 15 institutions ajoutées dans `sources/registry.py`, **inactives par défaut** (coût IA) : BCEAO, UEMOA, Union africaine, OCDE, AFD, BERD, BID, Afreximbank, BOAD, ONU, PNUD, UNICEF, CEA-ONU, BRI, BEI, BCE, BAsD, EPSO. Elles sont ajoutées au Sheet au prochain démarrage et s'activent depuis la page Sources.
- Vérification des liens (curl, 2026-12-04) : accessibles (200) pour la plupart. À CONFIRMER : `uemoa.int` injoignable (délai dépassé) ; pages renvoyant 403 aux robots : AFD/BAD/FMI/PNUD/Afreximbank (site principal) → risque de blocage pour `PoliteFetcher`, à mesurer à la première collecte (Playwright possible). BOAD et CEA-ONU : page de recrutement exacte non identifiée (page d'accueil utilisée). robots.txt lus sans « Disallow: / » global pour les hôtes joignables, mais les conditions d'utilisation n'ont PAS été lues : à vérifier avant d'activer.
- Tests : 64 réussis.

## Première collecte réelle : erreurs observées (2026-12-04)
- **wb** : toutes les pages `worldbankgroup.csod.com` → `js_required` (portail Cornerstone rendu en JavaScript). Solution : `--playwright`. Un PDF `thedocs.worldbank.org/.../BIP-Vacancy-list.pdf` → `http_404` (résultat de recherche périmé, sans conséquence).
- **imf** : toutes les pages `imf.org` (y compris PDF de vacances) → `http_403` (blocage des robots). Le portail d'offres est sur Workday : `imf.wd5.myworkdayjobs.com/IMF` (200, vérifié) → ajouté comme source par défaut ; page JavaScript, Playwright requis.
- **afdb** : toutes les pages `afdb.org`, flux RSS compris → `http_403`. Pas de contournement (conditions d'utilisation) ; voies restantes : Playwright à tester, puis ajout manuel d'offres.
- Constat : la recherche renvoie aussi des pages-listes ou d'accueil carrières (pas des offres) : gaspillage de requêtes ; durcir `is_job_url` après la collecte Playwright.

## Correctifs après la première collecte (2026-12-04)
- `HybridFetcher` (défaut) : bascule automatique sur Playwright pour `js_required` si Playwright est installé ; un 403 n'est jamais contourné. `PlaywrightFetcher` distingue maintenant les erreurs HTTP (≥ 400) de `js_required`.
- `BaseSource.is_job_url` : écarte la page d'accueil carrières, les pages-listes (`/careers`, `/vacancies`, `current-vacancies`, `consultants`…) et les flux RSS → moins de requêtes inutiles.
- Page Sources : colonne « Active » modifiable (+ bouton d'enregistrement), bouton « Ajouter les institutions suggérées manquantes ».
- Migration : une fiche FMI inchangée (ancienne URL `imf.org/.../apply-now`) est remplacée au démarrage par le portail Workday ; une fiche modifiée par l'utilisateur n'est jamais écrasée.
- Onglet « Ajout manuel » (`services/manual_service.py`) : URL officielle + texte collé → extraction IA (preuve obligatoire pour chaque compétence), validation, dédoublonnage ; refuse les URL hors domaines officiels.
- Limite connue : un site qui bloque volontairement les robots (BAD, FMI sur imf.org) reste inaccessible automatiquement ; repli = ajout manuel. Pas de contournement.
- Tests : 72 réussis.
