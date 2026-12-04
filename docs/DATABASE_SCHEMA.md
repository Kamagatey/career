# Schéma Google Sheets
Source de vérité : `database/schemas.py` (dict `SHEETS`). Onglets : OPPORTUNITIES, INSTITUTIONS, SKILLS,
SCRAPING_LOGS, MY_SKILLS, TRAINING, ANALYSIS, AI_USAGE (ajout : suivi des coûts).
Ajouts à OPPORTUNITIES : `missing_fields`, `content_hash` (évite de réanalyser une annonce inchangée).

## Ajouts Phase 4-5
OPPORTUNITIES : `skills_detail` (JSON : nom normalisé, catégorie, niveau exigée/souhaitée/mentionnée, citation de preuve). INSTITUTIONS : `extra_domains`, `target_categories` (JSON). Onglet PRICING : model, input_per_million, output_per_million, as_of, source_url.
ATTENTION : si un Sheet existe déjà avec l'ancien en-tête, ajouter ces colonnes à la fin de la ligne 1 (l'application ne modifie pas les en-têtes existants).

## Fiabilité de l'accès Google Sheets
- Écritures en `RAW` ; cellules bornées à 49 000 caractères ; listes stockées en JSON valide.
- Quotas : nouvelles tentatives automatiques (429/5xx), écritures groupées pour les mises à jour de masse.
- En-tête vérifié au démarrage : colonnes manquantes ajoutées à droite ; colonnes réordonnées/renommées → erreur explicite. Ne pas trier ni supprimer de lignes à la main pendant une collecte.

## RGPD (onglets MY_SKILLS et TRAINING)
Ils contiennent des données personnelles (profil, formations). Principes : **minimisation** (ne saisir que le nécessaire), **durée de conservation** (supprimer les lignes devenues inutiles ; les sauvegardes CSV de GitHub Actions sont conservées 30 jours, valeur réglable dans le workflow), **droit à l'effacement** (supprimer la ligne dans le Sheet et purger les anciennes sauvegardes). Ne jamais envoyer ces données dans des prompts ou des logs.
