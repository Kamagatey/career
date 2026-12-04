from agents.research_agent import ResearchAgent
from database.google_sheets import InMemoryBackend, init_all_tabs
from database.repositories import InstitutionRepository, LogRepository, OpportunityRepository
from database.schemas import Institution
from services.extraction_service import ExtractedJob, SkillItem
from services.scraping_service import FetchResult
from sources.registry import DEFAULT_INSTITUTIONS

TEXT = ("Data Scientist position. " * 20) + "Strong Python required. Deadline 2099-01-31."
URL = "https://worldbankgroup.csod.com/ats/careersite/JobDetails.aspx?id=1&utm_source=x"

class StubSvc:
    def __init__(self, hits): self.hits, self.parse_calls = hits, 0
    def search_web(self, q, domains, purpose="x"): return self.hits
    def parse(self, schema, system, user, purpose, model=None):
        self.parse_calls += 1
        return ExtractedJob(job_category="Data", country=None, city=None, contract_type=None, experience_min=3,
            experience_max=None, education_required=None, academic_fields=[], languages=[], english_level=None,
            publication_date=None, application_deadline="2099-01-31", salary=None, confidence=0.9,
            skills=[SkillItem(name="Python", category="technical", requirement_level="required",
                              evidence_quote="Strong Python required")])

class StubFetcher:
    def __init__(self, result): self.result = result
    def fetch(self, url): return self.result

def build(hits, fetch):
    b = InMemoryBackend(); init_all_tabs(b)
    insts = InstitutionRepository(b); insts.seed_missing(DEFAULT_INSTITUTIONS)
    insts.upsert(Institution(institution_id="afdb", institution_name="x", active=False))  # désactivée
    insts.upsert(Institution(institution_id="imf", institution_name="x", active=False))
    svc = StubSvc(hits)
    agent = ResearchAgent(svc, StubFetcher(fetch), OpportunityRepository(b), insts, LogRepository(b))
    return agent, svc, b

def ok_page(): return FetchResult(URL, True, 200, TEXT, "Data Scientist - World Bank")

def test_new_then_unchanged_no_second_ai_call():
    agent, svc, b = build([{"url": URL, "title": "t"}], ok_page())
    r = agent.run()[0]
    assert (r.found, r.new, r.duplicates) == (1, 1, 0)
    r2 = agent.run()[0]
    assert (r2.new, r2.duplicates) == (0, 1) and svc.parse_calls == 1   # pas de réanalyse
    o = agent.opps.all()[0]
    assert o.technical_skills == ["Python"] and o.status == "open"
    assert len(b.tabs["SCRAPING_LOGS"]["rows"]) == 2

def test_off_domain_url_ignored():
    agent, svc, _ = build([{"url": "https://evil.example.com/job/1", "title": "t"}], ok_page())
    r = agent.run()[0]
    assert r.found == 0 and r.new == 0 and svc.parse_calls == 0

def test_unreachable_new_page_not_invented():
    agent, svc, _ = build([{"url": URL, "title": "t"}], FetchResult(URL, False, error="js_required"))
    r = agent.run()[0]
    assert r.new == 0 and r.unusable == 1 and r.status == "partial" and not agent.opps.all()

def test_known_offer_kept_when_page_gone():
    agent, svc, _ = build([{"url": URL, "title": "t"}], ok_page())
    agent.run()
    agent.fetcher = StubFetcher(FetchResult(URL, False, 404, error="http_404", gone=True))
    agent.run()
    o = agent.opps.all()
    assert len(o) == 1 and o[0].status == "expired"
