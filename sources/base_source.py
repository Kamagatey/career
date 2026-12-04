"""Connecteur d'institution. Ajouter une institution = sous-classe + entrée dans sources/registry.py."""
from __future__ import annotations
from urllib.parse import urlparse
from database.schemas import Institution
from utils.deduplication import canonicalize_url

DEFAULT_CATEGORIES = [
    "Data Scientist", "Machine Learning Engineer", "AI Engineer", "Data Engineer", "MLOps Engineer",
    "Statistician", "Research Economist", "Economist", "Quantitative Economist",
    "Financial Risk Analyst", "Credit Risk", "Young Professionals Program", "Graduate Program", "Consultant data",
]


def host_matches(url: str, domain: str) -> bool:
    h = (urlparse(url).hostname or "").lower()
    d = domain.lower().lstrip(".")
    return h == d or h.endswith("." + d)


class BaseSource:
    source_id = ""
    base_domains: list[str] = []     # domaines officiels connus (en plus de ceux de l'Institution)
    job_url_hints: list[str] = ["job", "vacanc", "requisition", "career", "position", "opening"]  # heuristique à affiner
    max_queries = 6                  # borne de coût

    def __init__(self, institution: Institution):
        self.inst = institution

    @property
    def allowed_domains(self) -> list[str]:
        doms = set(self.base_domains) | set(self.inst.extra_domains)
        for u in (self.inst.career_url, self.inst.official_website):
            if u and urlparse(u).hostname:
                doms.add(urlparse(u).hostname.lower().removeprefix("www."))
        return sorted(doms)

    def is_official(self, url: str) -> bool:
        return any(host_matches(url, d) for d in self.allowed_domains)

    def is_job_url(self, url: str) -> bool:
        return self.is_official(url) and any(h in url.lower() for h in self.job_url_hints)

    def queries(self) -> list[str]:
        cats = self.inst.target_categories or DEFAULT_CATEGORIES
        return [f"{self.inst.institution_name} current job vacancy {c}" for c in cats[: self.max_queries]]

    def discover(self, search_web) -> list[dict]:
        """search_web(query, allowed_domains) -> [{'url','title'}]. Ne garde que les URL officielles d'offres."""
        seen: dict[str, dict] = {}
        for q in self.queries():
            for hit in search_web(q, self.allowed_domains):
                if self.is_job_url(hit["url"]):
                    seen.setdefault(canonicalize_url(hit["url"]), hit)
        return list(seen.values())
