"""Career Research Agent. Le modèle cherche et extrait ; Python récupère, vérifie, déduplique et enregistre."""
from __future__ import annotations
import json
import time
from dataclasses import dataclass, field
from database.repositories import InstitutionRepository, LogRepository, OpportunityRepository
from services.extraction_service import extract_opportunity
from services.openai_service import AIDisabledError, OpenAIService
from sources.registry import get_source
from utils.deduplication import canonicalize_url
from utils.helpers import now_iso, text_hash
from utils.validators import compute_status, validate_opportunity


@dataclass
class CollectionReport:
    institution_id: str
    found: int = 0
    new: int = 0
    updated: int = 0
    duplicates: int = 0     # annonces déjà connues et inchangées
    unusable: int = 0
    errors: list[str] = field(default_factory=list)
    status: str = "ok"


class ResearchAgent:
    def __init__(self, svc: OpenAIService, fetcher, opportunities: OpportunityRepository,
                 institutions: InstitutionRepository, logs: LogRepository, max_jobs_per_institution: int = 25):
        self.svc, self.fetcher = svc, fetcher
        self.opps, self.insts, self.logs = opportunities, institutions, logs
        self.max_jobs = max_jobs_per_institution

    def run(self, institution_ids: list[str] | None = None, force: bool = False) -> list[CollectionReport]:
        reports = []
        for inst in self.insts.active():
            if institution_ids and inst.institution_id not in institution_ids:
                continue
            reports.append(self._collect(inst, force))
        return reports

    def _collect(self, inst, force: bool) -> CollectionReport:
        t0, rep = time.time(), CollectionReport(inst.institution_id)
        try:
            source = get_source(inst)
            hits = source.discover(lambda q, d: self.svc.search_web(q, d, purpose="discover:" + inst.institution_id))
        except AIDisabledError:
            rep.status, rep.errors = "ai_disabled", ["Opérations IA désactivées : découverte impossible."]
            return self._finish(inst, rep, t0, "")
        except Exception as e:  # noqa: BLE001
            rep.status, rep.errors = "error", [f"découverte : {e}"]
            return self._finish(inst, rep, t0, "")
        rep.found = len(hits)
        for hit in hits[: self.max_jobs]:
            try:
                self._process(inst, source, hit, rep, force)
            except AIDisabledError:
                rep.status = "ai_disabled"
                rep.errors.append("Extraction IA désactivée : arrêt de la collecte.")
                break
            except Exception as e:  # noqa: BLE001
                rep.unusable += 1
                rep.errors.append(f"{hit['url']} : {e}")
        if rep.errors and rep.status == "ok":
            rep.status = "partial"
        return self._finish(inst, rep, t0, inst.career_url)

    def _process(self, inst, source, hit: dict, rep: CollectionReport, force: bool) -> None:
        url = canonicalize_url(hit["url"])
        if not source.is_official(url):
            rep.unusable += 1
            rep.errors.append(f"{url} : hors domaine officiel, ignorée")
            return
        known = self.opps.find_by_url(url)
        page = self.fetcher.fetch(url)
        if not page.ok:
            if known:  # on conserve l'annonce, on note seulement son état
                self.opps.touch(known, status="expired" if page.gone else "unreachable")
            else:
                rep.unusable += 1
            rep.errors.append(f"{url} : {page.error}")
            return
        h = text_hash(page.text)
        if known and known.content_hash == h and not force:
            self.opps.touch(known, status=compute_status(known.application_deadline))
            rep.duplicates += 1
            return
        title = (page.title or hit.get("title") or "").strip()
        opp = extract_opportunity(self.svc, institution_id=inst.institution_id, institution_name=inst.institution_name,
                                  job_title=title, official_url=url, text=page.text, source_url=inst.career_url)
        opp.status = compute_status(opp.application_deadline)
        opp.content_hash = h
        issues = validate_opportunity(opp)
        if issues:
            rep.unusable += 1
            rep.errors.append(f"{url} : non exploitable ({'; '.join(issues)})")
            return
        if self.opps.upsert(opp) == "new":
            rep.new += 1
        else:
            rep.updated += 1

    def _finish(self, inst, rep: CollectionReport, t0: float, source_url: str) -> CollectionReport:
        self.logs.add({
            "log_id": f"log_{inst.institution_id}_{int(t0)}", "institution_id": inst.institution_id,
            "execution_date": now_iso(), "source_url": source_url, "status": rep.status,
            "opportunities_found": rep.found, "new_opportunities": rep.new,
            "duplicates": rep.duplicates, "errors": len(rep.errors),
            "execution_duration": round(time.time() - t0, 1),
            "details": json.dumps({"updated": rep.updated, "unusable": rep.unusable, "errors": rep.errors[:20]},
                                  ensure_ascii=False)})
        self.insts.set_last_collection(inst.institution_id, now_iso())
        return rep
