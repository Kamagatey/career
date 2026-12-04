from types import SimpleNamespace as NS
from database.schemas import Institution
from services.openai_service import OpenAIService
from services.scraping_service import html_to_text
from sources.registry import DEFAULT_INSTITUTIONS, get_source
from tests.test_openai_extraction import settings

def test_domains_and_job_url_filter():
    wb = next(i for i in DEFAULT_INSTITUTIONS if i.institution_id == "wb")
    s = get_source(wb)
    assert "worldbankgroup.csod.com" in s.allowed_domains
    assert s.is_job_url("https://worldbankgroup.csod.com/ats/careersite/JobDetails.aspx?id=9")
    assert not s.is_official("https://worldbankgroup.csod.com.evil.com/job/1")
    assert not s.is_job_url("https://other.org/job/1")

def test_extra_domains_from_sheet():
    inst = Institution(institution_id="imf", institution_name="IMF", career_url="https://www.imf.org/x",
                       extra_domains=["imf.wd5.example-workday.com"])
    assert "imf.wd5.example-workday.com" in get_source(inst).allowed_domains

class FakeResp:
    output = [NS(type="web_search_call", action=NS(sources=[NS(url="https://a.org/job/1")])),
              NS(type="message", content=[NS(annotations=[NS(type="url_citation", url="https://a.org/job/2", title="T2"),
                                                          NS(type="url_citation", url="https://a.org/job/1", title="T1")])])]
    usage = NS(input_tokens=10, output_tokens=5)

class FakeClient:
    responses = None
    def __init__(self): self.responses = self; self.kw = None
    def create(self, **kw): self.kw = kw; return FakeResp()

def test_search_web_collects_sources_and_citations():
    c = FakeClient()
    hits = OpenAIService(settings(), c).search_web("q", ["a.org"])
    assert {h["url"] for h in hits} == {"https://a.org/job/1", "https://a.org/job/2"}
    assert c.kw["tools"][0] == {"type": "web_search", "filters": {"allowed_domains": ["a.org"]}}
    assert c.kw["include"] == ["web_search_call.action.sources"]

def test_html_to_text_strips_scripts():
    title, text = html_to_text("<html><title>T</title><script>x()</script><body><p>Hello  world</p></body></html>")
    assert title == "T" and text == "Hello world"


def test_generic_connector_for_unknown_institution():
    from database.schemas import Institution
    from sources.base_source import BaseSource
    inst = Institution(institution_id="zzz", institution_name="Z", official_website="https://www.z.org",
                       career_url="https://jobs.z.org/careers", extra_domains=["autre.org"])
    s = get_source(inst)
    assert type(s) is BaseSource
    assert s.is_official("https://jobs.z.org/job/1") and s.is_official("https://autre.org/x")
    assert not s.is_official("https://jobs.z.org.evil.com/job/1")


def test_shared_ats_is_restricted_to_institution_path():
    from sources.registry import DEFAULT_INSTITUTIONS
    oecd = next(i for i in DEFAULT_INSTITUTIONS if i.institution_id == "oecd")
    s = get_source(oecd)
    assert s.is_official("https://careers.smartrecruiters.com/OECD/743999-job")
    assert not s.is_official("https://careers.smartrecruiters.com/AutreSociete/1-job")
    assert "careers.smartrecruiters.com" in s.search_domains and all("/" not in d for d in s.search_domains)


def test_default_institutions_are_consistent_and_new_ones_inactive():
    from sources.registry import DEFAULT_INSTITUTIONS
    ids = [i.institution_id for i in DEFAULT_INSTITUTIONS]
    assert len(ids) == len(set(ids))
    assert {i.institution_id for i in DEFAULT_INSTITUTIONS if i.active} == {"afdb", "wb", "imf"}
    assert all(i.career_url.startswith("https://") for i in DEFAULT_INSTITUTIONS)
