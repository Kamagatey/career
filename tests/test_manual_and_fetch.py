import pytest
from database.google_sheets import InMemoryBackend, init_all_tabs
from database.repositories import InstitutionRepository, OpportunityRepository
from database.schemas import Institution
from services.manual_service import ManualEntryError, add_manual_opportunity
from services.scraping_service import FetchResult, HybridFetcher
from sources.registry import DEFAULT_INSTITUTIONS, get_source
from tests.test_research_agent import StubSvc, TEXT

INST = Institution(institution_id="afdb", institution_name="Banque africaine de développement",
                   official_website="https://www.afdb.org", career_url="https://www.afdb.org/en/about-us/careers")
URL = "https://www.afdb.org/en/vacancies/data-scientist-123?utm_source=x"


def repo():
    b = InMemoryBackend(); init_all_tabs(b); return OpportunityRepository(b)


def test_manual_add_new_then_update_no_duplicate():
    r, svc = repo(), StubSvc([])
    outcome, o = add_manual_opportunity(svc, r, INST, url=URL, title="Data Scientist", text=TEXT)
    assert outcome == "new" and o.technical_skills == ["Python"] and "Ajout manuel" in o.extraction_notes
    assert o.source_url == "ajout manuel" and "utm_source" not in o.official_url
    assert add_manual_opportunity(svc, r, INST, url=URL, title="Data Scientist", text=TEXT)[0] == "updated"
    assert len(r.all()) == 1


@pytest.mark.parametrize("kw,msg", [
    ({"url": "https://evil.example.com/job/1"}, "domaines officiels"),
    ({"url": "javascript:alert(1)"}, "URL invalide|domaines officiels"),
    ({"title": " "}, "intitulé"),
    ({"text": "court"}, "trop court"),
])
def test_manual_add_rejects_bad_input_without_ai_call(kw, msg):
    svc = StubSvc([])
    args = {"url": URL, "title": "T", "text": TEXT} | kw
    with pytest.raises(ManualEntryError, match=msg):
        add_manual_opportunity(svc, repo(), INST, **args)
    assert svc.parse_calls == 0


class Polite:
    def __init__(self, res): self.res, self.n = res, 0
    def fetch(self, url): self.n += 1; return self.res


class Browser:
    def __init__(self): self.n = 0
    def fetch(self, url): self.n += 1; return FetchResult(url, True, 200, "x" * 500, "t")


def test_hybrid_falls_back_to_browser_only_for_js_required():
    js = FetchResult("u", False, 200, error="js_required")
    br = Browser(); h = HybridFetcher(Polite(js), br, lambda: True)
    assert h.fetch("u").ok and br.n == 1
    br2 = Browser(); h2 = HybridFetcher(Polite(FetchResult("u", False, 403, error="http_403")), br2, lambda: True)
    assert h2.fetch("u").error == "http_403" and br2.n == 0          # un 403 n'est jamais contourné
    h3 = HybridFetcher(Polite(js), Browser(), lambda: False)
    assert "Playwright non installé" in h3.fetch("u").error


def test_listing_pages_and_feeds_are_not_job_urls():
    s = get_source(INST)
    assert s.is_job_url("https://www.afdb.org/en/vacancies/data-scientist-123")
    for u in ["https://www.afdb.org/en/about-us/careers", "https://www.afdb.org/fr/vacancies",
              "https://www.afdb.org/en/about-us/careers/current-vacancies/consultants",
              "https://www.afdb.org/en/vacancies/about-us/careers/current-vacancies/rss"]:
        assert not s.is_job_url(u), u
    imf = get_source(next(i for i in DEFAULT_INSTITUTIONS if i.institution_id == "imf"))
    assert imf.is_job_url("https://imf.wd5.myworkdayjobs.com/IMF/job/Washington/Economist_R1")
    assert not imf.is_job_url("https://imf.wd5.myworkdayjobs.com/IMF")


def test_legacy_imf_entry_is_migrated_but_user_edits_are_kept():
    b = InMemoryBackend(); init_all_tabs(b); insts = InstitutionRepository(b)
    insts.upsert(Institution(institution_id="imf", institution_name="IMF",
                             career_url="https://www.imf.org/en/about/recruitment/apply-now"))
    insts.seed_missing(DEFAULT_INSTITUTIONS)
    imf = next(i for i in insts.all() if i.institution_id == "imf")
    assert imf.career_url.endswith("myworkdayjobs.com/IMF") and imf.extra_domains == ["imf.wd5.myworkdayjobs.com"]
    insts.upsert(imf.model_copy(update={"career_url": "https://perso.example/x", "extra_domains": ["a.org"]}))
    insts.seed_missing(DEFAULT_INSTITUTIONS)
    assert next(i for i in insts.all() if i.institution_id == "imf").career_url == "https://perso.example/x"
