import pytest
from database.schemas import Opportunity, SHEETS

def _opp(**kw):
    return Opportunity(institution_id="wb", institution_name="World Bank", job_title="DS",
                       official_url="https://x.org/1", **kw)

def test_roundtrip():
    o = _opp(technical_skills=["Python"], status="open", experience_min=3)
    back = Opportunity.from_row(SHEETS["OPPORTUNITIES"], o.to_row())
    assert back.technical_skills == ["Python"] and back.experience_min == 3

def test_invalid_status():
    with pytest.raises(ValueError):
        _opp(status="bogus")
