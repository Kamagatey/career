"""Exécute chaque page avec Streamlit AppTest. Les offres ci-dessous sont des DONNÉES DE TEST fictives, jamais affichées en production."""
import glob
import os
import pytest
from streamlit.testing.v1 import AppTest
import ui.common as common
from database.google_sheets import InMemoryBackend, init_all_tabs
from database.repositories import OpportunityRepository
from database.schemas import Opportunity

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGES = ["app.py"] + sorted(glob.glob("pages/*.py", root_dir=ROOT))

def seeded() -> InMemoryBackend:
    b = InMemoryBackend(); init_all_tabs(b)
    r = OpportunityRepository(b)
    for i, (inst, lvl) in enumerate([("World Bank", "required"), ("IMF", "preferred"), ("AfDB", "mentioned")]):
        r.upsert(Opportunity(
            institution_id=inst[:2].lower(), institution_name=inst, job_title=f"TEST Data Scientist {i}", job_category="Data",
            official_url=f"https://example.org/job/{i}", description="Test " * 80, status="open", country="France",
            experience_min=2, education_required="PhD preferred", languages=["English"], publication_date="2026-10-1%d" % i,
            application_deadline="2099-01-01", skills_detail=[{"name": "Python Programming", "raw_name": "Python Programming",
                "category": "technical", "requirement_level": lvl, "evidence_quote": "Python"},
                {"name": "SQL", "category": "technical", "requirement_level": "required", "evidence_quote": "SQL"}]))
    return b

@pytest.mark.parametrize("page", PAGES)
@pytest.mark.parametrize("data", ["empty", "seeded"])
def test_page_runs_without_exception(page, data, monkeypatch):
    b = InMemoryBackend() if data == "empty" else seeded()
    if data == "empty":
        init_all_tabs(b)
    monkeypatch.setattr(common, "_OVERRIDE_BACKEND", b)
    at = AppTest.from_file(os.path.join(ROOT, page), default_timeout=30).run()
    assert not at.exception, [e.value for e in at.exception]


def test_learning_path_seed_then_match(monkeypatch):
    monkeypatch.setattr(common, "_OVERRIDE_BACKEND", seeded())
    at = AppTest.from_file(os.path.join(ROOT, "pages/4_My_Learning_Path.py"), default_timeout=30).run()
    next(b for b in at.button if "profil de départ" in b.label).click().run()
    assert not at.exception
    # le profil de départ est enregistré, la correspondance affiche un score moyen calculé
    assert any("Score moyen" in m.label for m in at.metric)
    assert any(m.value.endswith("%") for m in at.metric if "Score moyen" in m.label)
