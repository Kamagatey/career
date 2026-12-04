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
