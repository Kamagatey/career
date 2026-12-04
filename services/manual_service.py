"""Ajout manuel d'une offre : l'utilisateur fournit l'URL officielle et le texte de l'annonce (copié depuis la page).
Utile quand un portail bloque les robots (403). Mêmes contrôles que la collecte automatique : URL officielle,
extraction IA avec preuve pour chaque compétence, validation, dédoublonnage. Rien n'est inventé."""
from __future__ import annotations
from database.repositories import OpportunityRepository
from database.schemas import Institution, Opportunity
from services.extraction_service import extract_opportunity
from sources.registry import get_source
from utils.deduplication import canonicalize_url
from utils.helpers import text_hash
from utils.validators import compute_status, validate_opportunity

MIN_TEXT = 200


class ManualEntryError(ValueError):
    """Entrée refusée (message destiné à l'utilisateur)."""


def add_manual_opportunity(svc, opps: OpportunityRepository, inst: Institution, *, url: str, title: str,
                           text: str) -> tuple[str, Opportunity]:
    """Retourne ('new' | 'updated', offre). Lève ManualEntryError si l'entrée n'est pas acceptable."""
    url, title, text = canonicalize_url(url.strip()), title.strip(), text.strip()
    if not url.startswith("http"):
        raise ManualEntryError("URL invalide : elle doit commencer par https://")
    if not get_source(inst).is_official(url):
        raise ManualEntryError("Cette URL n'appartient pas aux domaines officiels de l'institution. "
                               "Ajoutez le domaine dans « Domaines officiels supplémentaires » si c'est bien son portail.")
    if not title:
        raise ManualEntryError("L'intitulé du poste est obligatoire.")
    if len(text) < MIN_TEXT:
        raise ManualEntryError(f"Texte trop court (minimum {MIN_TEXT} caractères) : collez l'annonce complète.")
    opp = extract_opportunity(svc, institution_id=inst.institution_id, institution_name=inst.institution_name,
                              job_title=title, official_url=url, text=text, source_url="ajout manuel")
    opp.status = compute_status(opp.application_deadline)
    opp.content_hash = text_hash(text)
    opp.extraction_notes = ("Ajout manuel (texte collé par l'utilisateur). " + opp.extraction_notes).strip()
    issues = validate_opportunity(opp)
    if issues:
        raise ManualEntryError("Offre non exploitable : " + "; ".join(issues))
    return opps.upsert(opp), opp
