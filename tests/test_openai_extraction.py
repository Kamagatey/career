from types import SimpleNamespace as NS
import pytest
from services.extraction_service import ExtractedJob, SkillItem, extract_opportunity
from services.openai_service import OpenAIService, AIDisabledError
from utils.config import Settings
from utils.pricing import estimate_cost

TEXT = "We seek a Data Scientist. Strong Python required. Knowledge of Stata is a plus. PhD preferred."

def settings(**kw):
    d = dict(openai_api_key="k", openai_model="m", openai_model_analysis="m", sheets_id="", service_account_json="", ai_enabled=True)
    d.update(kw); return Settings(**d)

class FakeClient:
    def __init__(self, parsed, fail_first=0):
        self.parsed, self.fail, self.n = parsed, fail_first, 0
        self.responses = self
    def parse(self, **kw):
        self.n += 1
        if self.n <= self.fail: raise RuntimeError("rate limit")
        return NS(output_parsed=self.parsed, usage=NS(input_tokens=1000, output_tokens=200))

def job(skills):
    return ExtractedJob(job_category="Data", country=None, city=None, contract_type=None, experience_min=None,
        experience_max=None, education_required="PhD preferred", academic_fields=[], languages=[], english_level=None,
        publication_date=None, application_deadline=None, salary=None, skills=skills, confidence=0.8)

def test_unsupported_skill_rejected_and_missing_listed():
    sk = [SkillItem(name="Python", category="technical", requirement_level="required", evidence_quote="Strong Python required"),
          SkillItem(name="Spark", category="technical", requirement_level="required", evidence_quote="Spark expertise")]
    logs = []
    svc = OpenAIService(settings(), FakeClient(job(sk)), usage_logger=logs.append, max_retries=1)
    o = extract_opportunity(svc, institution_id="wb", institution_name="WB", job_title="DS", official_url="https://x/1", text=TEXT)
    assert o.technical_skills == ["Python"] and "Spark" in o.extraction_notes
    assert "country" in o.missing_fields and o.education_required == "PhD preferred"
    assert logs[0][1] == "m" and logs[0][3] == "1000" and logs[0][5] == ""  # coût inconnu, non inventé

def test_retry_then_success(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    c = FakeClient(job([]), fail_first=2)
    OpenAIService(settings(), c).parse(ExtractedJob, "s", "u", "t")
    assert c.n == 3

def test_ai_disabled():
    with pytest.raises(AIDisabledError):
        OpenAIService(settings(ai_enabled=False), FakeClient(None)).parse(ExtractedJob, "s", "u", "t")

def test_cost_only_with_known_pricing():
    assert estimate_cost("m", 1000, 1000, {}) is None
    assert estimate_cost("m", 1_000_000, 0, {"m": {"input_per_million": 2.0, "output_per_million": 8.0}}) == 2.0
