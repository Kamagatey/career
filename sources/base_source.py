"""Connecteur d'institution. BaseSource sert de connecteur générique (configuré depuis la page Scraping & Sources) ;
une sous-classe + une entrée dans sources/registry.py n'est nécessaire que pour des règles spécifiques."""
from __future__ import annotations
from urllib.parse import urlparse
from database.schemas import Institution
from utils.deduplication import canonicalize_url

DEFAULT_CATEGORIES = [
    "Data Scientist", "Machine Learning Engineer", "AI Engineer", "Data Engineer", "MLOps Engineer",
    "Statistician", "Research Economist", "Economist", "Quantitative Economist",
    "Financial Risk Analyst", "Credit Risk", "Young Professionals Program", "Graduate Program", "Consultant data",
]


# Plateformes de recrutement partagées entre de nombreuses organisations : autoriser tout l'hôte
# admettrait les offres d'autres entreprises. On restreint donc au premier segment du chemin (ex. /OECD).
SHARED_ATS_HOSTS = {"careers.smartrecruiters.com", "apply.workable.com", "jobs.lever.co", "boards.greenhouse.io",
                    "jobs.eu.lever.co", "boards.eu.greenhouse.io"}


# Dernier segment d'URL typique d'une page d'accueil/liste (pas d'une offre précise).
LISTING_SEGMENTS = {"careers", "career", "jobs", "vacancies", "vacancy", "current-vacancies", "recruitment", "home",
                    "apply-now", "application-process", "consultants", "find-the-right-imf-job", "joboppo.htm",
                    "employment-of-short-term-staff", "overview", "apply", "work"}


def host_matches(url: str, domain: str) -> bool:
    """`domain` = « hôte » (sous-domaines inclus) ou « hôte/chemin » (hôte exact + préfixe de chemin)."""
    parsed = urlparse(url)
    h = (parsed.hostname or "").lower()
    d = domain.lower().strip().lstrip(".")
    if "/" in d:
        dh, dpath = d.split("/", 1)
        return h == dh and parsed.path.lower().strip("/").split("/")[0] == dpath.strip("/").split("/")[0]
    return h == d or h.endswith("." + d)


def _domain_entry(url: str) -> str | None:
    """Entrée de domaine autorisé déduite d'une URL (restreinte au chemin pour les ATS partagés)."""
    u = urlparse(url)
    host = (u.hostname or "").lower()
    if not host:
        return None
    if host in SHARED_ATS_HOSTS:
        seg = u.path.strip("/").split("/")[0]
        return f"{host}/{seg}" if seg else None   # sans segment : rien d'autorisé (pas de domaine partagé entier)
    return host.removeprefix("www.")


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
            entry = _domain_entry(u) if u else None
            if entry:
                doms.add(entry)
        return sorted(doms)

    @property
    def search_domains(self) -> list[str]:
        """Hôtes seuls, pour le filtre de la recherche web (les chemins sont contrôlés par is_official)."""
        return sorted({d.split("/")[0] for d in self.allowed_domains})

    def is_official(self, url: str) -> bool:
        return any(host_matches(url, d) for d in self.allowed_domains)

    def is_job_url(self, url: str) -> bool:
        """Officielle, ressemble à une offre, et n'est ni la page d'accueil carrières, ni une page-liste, ni un flux."""
        if not (self.is_official(url) and any(h in url.lower() for h in self.job_url_hints)):
            return False
        cu = canonicalize_url(url)
        if cu in {canonicalize_url(u) for u in (self.inst.career_url, self.inst.official_website) if u}:
            return False
        path = urlparse(url).path.lower().rstrip("/")
        last = path.rsplit("/", 1)[-1]
        return not (last in LISTING_SEGMENTS or last in ("rss", "feed") or path.endswith((".rss", ".xml")))

    def queries(self) -> list[str]:
        cats = self.inst.target_categories or DEFAULT_CATEGORIES
        return [f"{self.inst.institution_name} current job vacancy {c}" for c in cats[: self.max_queries]]

    def discover(self, search_web) -> list[dict]:
        """search_web(query, allowed_domains) -> [{'url','title'}]. Ne garde que les URL officielles d'offres."""
        seen: dict[str, dict] = {}
        for q in self.queries():
            for hit in search_web(q, self.search_domains):
                if self.is_job_url(hit["url"]):
                    seen.setdefault(canonicalize_url(hit["url"]), hit)
        return list(seen.values())
