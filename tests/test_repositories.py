from database.google_sheets import InMemoryBackend, init_all_tabs
from database.repositories import OpportunityRepository
from database.schemas import Opportunity, SHEETS

def opp(url="https://x.org/job/1", title="Data Scientist", **kw):
    return Opportunity(institution_id="wb", institution_name="World Bank", job_title=title,
                       official_url=url, description="desc", status="open", **kw)

def test_init_tabs():
    b = InMemoryBackend(); init_all_tabs(b)
    assert set(b.tabs) == set(SHEETS)

def test_insert_then_duplicate_updates_not_duplicates():
    r = OpportunityRepository(InMemoryBackend())
    assert r.upsert(opp()) == "new"
    assert r.upsert(opp(url="https://x.org/job/1/?utm_source=a")) == "updated"
    assert len(r.all()) == 1

def test_user_flags_preserved_on_update():
    r = OpportunityRepository(InMemoryBackend())
    r.upsert(opp(is_favorite=True))
    r.upsert(opp(application_deadline="2027-01-01"))
    o = r.all()[0]
    assert o.is_favorite and o.application_deadline == "2027-01-01"

def test_expired_kept_not_deleted():
    r = OpportunityRepository(InMemoryBackend())
    r.upsert(opp(application_deadline="2020-01-01"))
    assert r.mark_expired_if_past("2026-11-24") == 1
    assert r.all()[0].status == "expired" and len(r.all()) == 1
