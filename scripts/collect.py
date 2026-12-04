"""Collecte planifiée (GitHub Actions) ou manuelle en ligne de commande.
Usage : python -m scripts.collect [--institutions wb imf] [--force-all] [--reanalyze] [--playwright] [--backup-dir backups]
Une institution n'est collectée que si sa fréquence (daily / weekly / monthly) est écoulée, sauf --force-all."""
from __future__ import annotations
import argparse
import sys
from datetime import datetime, timedelta, timezone
from utils.backup import export_backend
from utils.helpers import today_iso
from utils.logger import get_logger

log = get_logger()
INTERVALS = {"daily": timedelta(days=1), "weekly": timedelta(days=7), "monthly": timedelta(days=30)}
TOLERANCE = timedelta(hours=2)   # une exécution planifiée légèrement en avance ne saute pas un cycle


def is_due(inst, now: datetime) -> bool:
    if not inst.last_collection:
        return True
    try:
        last = datetime.fromisoformat(inst.last_collection)
    except ValueError:
        return True
    if last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    return now - last >= INTERVALS.get(inst.collection_frequency, INTERVALS["weekly"]) - TOLERANCE


def run_collection(agent, now: datetime | None = None, only: list[str] | None = None,
                   force_all: bool = False, reanalyze: bool = False) -> tuple[list, int]:
    """Retourne (rapports, nombre d'offres passées en « expired »)."""
    now = now or datetime.now(timezone.utc)
    due = [i.institution_id for i in agent.insts.active() if (force_all or is_due(i, now)) and (not only or i.institution_id in only)]
    skipped = [i.institution_id for i in agent.insts.active() if i.institution_id not in due]
    log.info("À collecter : %s | non échues ou exclues : %s", due or "aucune", skipped or "aucune")
    reports = agent.run(due, force=reanalyze) if due else []
    for r in reports:
        log.info("%s : %s — découvertes %d, nouvelles %d, mises à jour %d, doublons %d, non exploitables %d, erreurs %d",
                 r.institution_id, r.status, r.found, r.new, r.updated, r.duplicates, r.unusable, len(r.errors))
        for e in r.errors[:5]:
            log.warning("  %s : %s", r.institution_id, e)
    expired = agent.opps.mark_expired_if_past(today_iso())
    log.info("Offres passées en « expired » d'après leur date limite : %d", expired)
    return reports, expired


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--institutions", nargs="*", default=None)
    p.add_argument("--force-all", action="store_true", help="ignorer la fréquence configurée")
    p.add_argument("--reanalyze", action="store_true", help="réanalyser même les annonces inchangées (coût IA)")
    p.add_argument("--playwright", action="store_true")
    p.add_argument("--backup-dir", default="backups")
    a = p.parse_args(argv)
    from services.container import build_research_agent
    try:
        agent = build_research_agent(use_playwright=a.playwright)
    except Exception as e:  # noqa: BLE001
        from services.container import MissingConfigError
        log.error("Initialisation impossible : %s", e if isinstance(e, MissingConfigError) else f"accès au Sheet refusé ou secrets invalides ({type(e).__name__})")
        return 2
    reports, _ = run_collection(agent, only=a.institutions, force_all=a.force_all, reanalyze=a.reanalyze)
    try:
        paths = export_backend(agent.backend, a.backup_dir)
        log.info("Sauvegarde CSV : %d onglets dans %s", len(paths), a.backup_dir)
    except Exception as e:  # noqa: BLE001
        log.warning("Sauvegarde CSV échouée : %s", type(e).__name__)
    failed = [r.institution_id for r in reports if r.status in ("error", "ai_disabled")]
    if failed:
        log.error("Collecte en échec pour : %s", failed)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
