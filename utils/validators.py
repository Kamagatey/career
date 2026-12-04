from database.schemas import Opportunity
from utils.helpers import today_iso


def validate_opportunity(o: Opportunity) -> list[str]:
    """Retourne la liste des problèmes bloquants (vide = exploitable)."""
    issues = []
    if not o.job_title.strip():
        issues.append("intitulé manquant")
    if not o.official_url.startswith("http"):
        issues.append("URL officielle invalide")
    if len(o.description.strip()) < 200:
        issues.append("description trop courte")
    return issues


def compute_status(deadline: str | None, accessible: bool = True) -> str:
    """open / expired / unknown, à partir de la date limite écrite dans l'annonce (jamais devinée)."""
    if not accessible:
        return "unreachable"
    if deadline and len(deadline) >= 10 and deadline[:4].isdigit():
        return "expired" if deadline[:10] < today_iso() else "open"
    return "unknown"
