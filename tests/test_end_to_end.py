"""Pipeline complet sur des pages HTML d'exemple (fausse session HTTP, faux client OpenAI, Sheet en mémoire).
Aucun accès réseau. Les offres ci-dessous sont des DONNÉES DE TEST."""
import os
from datetime import datetime, timezone
from types import SimpleNamespace as NS
from agents.research_agent import ResearchAgent
from database.google_sheets import InMemoryBackend, init_all_tabs
from database.repositories import InstitutionRepository, LogRepository, OpportunityRepository, UsageRepository
from database.schemas import Institution
from scripts.collect import run_collection
from services.analysis_service import kpis, opportunities_df
from services.extraction_service import ExtractedJob, SkillItem
from services.openai_service import OpenAIService
from services.scraping_service import PoliteFetcher
from services.skills_service import demand_table, explode_skills
from tests.test_openai_extraction import settings

FIX = os.path.join(os.path.dirname(__file__), "fixtures")
OK_HTML = open(os.path.join(FIX, "job_ok.html"), encoding="utf-8").read()
JS_HTML = open(os.path.join(FIX, "job_js.html"), encoding="utf-8").read()
BASE = "https://worldbankgroup.csod.com"
U_OK, U_JS, U_404, U_ROBOTS = (f"{BASE}/job/{n}" for n in ("ok", "js", "gone", "private"))


class Resp:
    def __init__(self, code, text=""): self.status_code, self.text = code, text


class FakeSession:
    def __init__(self): self.headers, self.hits = {}, []
    def get(self, url, timeout=None):
        self.hits.append(url)
        if url.endswith("/robots.txt"):
            return Resp(200, "User-agent: *\nDisallow: /job/private")
        return {U_OK: Resp(200, OK_HTML), U_JS: Resp(200, JS_HTML), U_404: Resp(404)}.get(url, Resp(500))


class FakeOpenAI:
    """Simule responses.create (recherche web) et responses.parse (extraction)."""
    def __init__(self): self.responses, self.searches, self.parses = self, 0, 0
    def create(self, **kw):
        self.searches += 1
        urls = [U_OK + "?utm_source=newsletter", U_JS, U_404, U_ROBOTS, "https://evil.example.com/job/1"]
        return NS(output=[NS(type="web_search_call", action=NS(sources=[NS(url=u) for u in urls]))],
                  usage=NS(input_tokens=500, output_tokens=50))
    def parse(self, **kw):
        self.parses += 1
        job = ExtractedJob(job_category="Data", country="United States", city="Washington", contract_type="Fixed-term",
                           experience_min=3, experience_max=None, education_required="Master's degree; PhD preferred",
                           academic_fields=["statistics", "economics"], languages=["English", "French"], english_level="fluent",
                           publication_date=None, application_deadline="2099-03-31", salary=None, confidence=0.9,
                           skills=[SkillItem(name="Python Programming", category="technical", requirement_level="required", evidence_quote="Strong Python required"),
                                   SkillItem(name="Stata", category="technical", requirement_level="preferred", evidence_quote="Knowledge of Stata is a plus"),
                                   SkillItem(name="Spark", category="technical", requirement_level="required", evidence_quote="Apache Spark expertise")])  # invention : doit être rejetée
        return NS(output_parsed=job, usage=NS(input_tokens=1500, output_tokens=300))


def build():
    b = InMemoryBackend(); init_all_tabs(b)
    insts = InstitutionRepository(b)
    insts.upsert(Institution(institution_id="wb", institution_name="World Bank Group", official_website="https://www.worldbank.org",
                             career_url=BASE + "/home", extra_domains=[], target_categories=["Data Scientist"]))
    client, session = FakeOpenAI(), FakeSession()
    svc = OpenAIService(settings(), client, usage_logger=UsageRepository(b).add_row, max_retries=1)
    agent = ResearchAgent(svc, PoliteFetcher(session, delay=0, retries=0), OpportunityRepository(b), insts, LogRepository(b))
    agent.backend = b
    return agent, client, session, b


def test_full_pipeline_and_second_run_is_free():
    agent, client, session, b = build()
    reports, _ = run_collection(agent, datetime.now(timezone.utc), force_all=True)
    r = reports[0]
    assert (r.new, r.duplicates) == (1, 0)
    assert r.unusable == 3 and r.status == "partial"          # JS, 404 (nouvelle), robots ; hors domaine filtré avant
    assert "https://evil.example.com/job/1" not in session.hits and U_ROBOTS not in session.hits   # jamais téléchargées
    errs = " | ".join(r.errors)
    assert "js_required" in errs and "http_404" in errs and "robots_disallowed" in errs

    o = agent.opps.all()
    assert len(o) == 1 and o[0].official_url == U_OK                # paramètre de suivi retiré
    assert o[0].technical_skills == ["Python", "Stata"]             # « Python Programming » normalisé ; « Spark » rejetée
    assert "Spark" in o[0].extraction_notes and o[0].status == "open"
    assert "salary" in o[0].missing_fields and o[0].education_required.startswith("Master")

    df = opportunities_df(o)
    k = kpis(df, 1)
    assert (k["total"], k["open"], k["target"]) == (1, 1, 1)
    d = demand_table(explode_skills(o), 1).set_index("skill")
    assert d.loc["Python", "pct_offers"] == 100.0 and d.loc["Stata", "required_offers"] == 0

    # journaux et suivi des coûts
    assert len(b.tabs["SCRAPING_LOGS"]["rows"]) == 1
    usage = b.tabs["AI_USAGE"]["rows"]
    assert len(usage) == client.searches + client.parses and usage[-1][5] == ""   # coût vide : aucun tarif fourni

    # 2e passage : page inchangée -> aucune nouvelle extraction IA
    before = client.parses
    r2 = run_collection(agent, datetime.now(timezone.utc), force_all=True)[0][0]
    assert client.parses == before and r2.duplicates == 1 and r2.new == 0 and len(agent.opps.all()) == 1


def test_offer_kept_when_it_disappears():
    agent, client, session, b = build()
    run_collection(agent, datetime.now(timezone.utc), force_all=True)
    original = FakeSession.get
    FakeSession.get = lambda self, url, timeout=None: Resp(200, "User-agent: *") if url.endswith("robots.txt") else Resp(404)
    try:
        run_collection(agent, datetime.now(timezone.utc), force_all=True)
    finally:
        FakeSession.get = original
    o = agent.opps.all()
    assert len(o) == 1 and o[0].status == "expired"                  # conservée pour l'historique


def test_ai_disabled_stops_collection_cleanly():
    agent, client, session, b = build()
    agent.svc.settings = settings(ai_enabled=False)
    r = run_collection(agent, datetime.now(timezone.utc), force_all=True)[0][0]
    assert r.status == "ai_disabled" and client.searches == 0 and not agent.opps.all()
