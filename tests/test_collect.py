import csv
import glob
import logging
import os
from datetime import datetime, timedelta, timezone
from agents.research_agent import CollectionReport
from database.google_sheets import InMemoryBackend, init_all_tabs
from database.repositories import InstitutionRepository, OpportunityRepository
from database.schemas import Institution, Opportunity
from scripts.collect import is_due, run_collection
from utils.backup import export_backend
from utils.logger import RedactFilter

NOW = datetime(2026, 11, 25, 6, 0, tzinfo=timezone.utc)

def inst(i, freq="weekly", last="", active=True):
    return Institution(institution_id=i, institution_name=i, collection_frequency=freq, last_collection=last, active=active)

def test_is_due():
    assert is_due(inst("a"), NOW)                                                   # jamais collectée
    assert not is_due(inst("a", last=(NOW - timedelta(days=3)).isoformat()), NOW)
    assert is_due(inst("a", last=(NOW - timedelta(days=7) + timedelta(hours=1)).isoformat()), NOW)  # tolérance
    assert is_due(inst("a", "daily", (NOW - timedelta(days=1)).isoformat()), NOW)
    assert not is_due(inst("a", "monthly", (NOW - timedelta(days=10)).isoformat()), NOW)

class FakeAgent:
    def __init__(self, b):
        self.insts, self.opps, self.called = InstitutionRepository(b), OpportunityRepository(b), None
    def run(self, ids, force=False):
        self.called = (ids, force)
        return [CollectionReport(i) for i in ids]

def test_run_collection_only_due_and_expires():
    b = InMemoryBackend(); a = FakeAgent(b)
    a.insts.upsert(inst("due")); a.insts.upsert(inst("recent", last=(NOW - timedelta(days=1)).isoformat()))
    a.insts.upsert(inst("off", active=False))
    a.opps.upsert(Opportunity(institution_id="due", institution_name="d", job_title="t", official_url="https://x.org/1",
                              description="d" * 250, status="open", application_deadline="2020-01-01"))
    reports, expired = run_collection(a, NOW)
    assert a.called == (["due"], False) and len(reports) == 1 and expired == 1
    run_collection(a, NOW, only=["recent"], force_all=True, reanalyze=True)
    assert a.called == (["recent"], True)

def test_nothing_due_makes_no_agent_call():
    b = InMemoryBackend(); a = FakeAgent(b)
    a.insts.upsert(inst("recent", last=(NOW - timedelta(hours=5)).isoformat()))
    reports, _ = run_collection(a, NOW - timedelta(hours=1))
    assert reports == [] and a.called is None

def test_backup_csv(tmp_path):
    b = InMemoryBackend(); init_all_tabs(b)
    OpportunityRepository(b).upsert(Opportunity(institution_id="x", institution_name="x", job_title="t",
                                                official_url="https://x.org/1", description="d" * 250))
    paths = export_backend(b, str(tmp_path))
    f = [p for p in paths if p.endswith("OPPORTUNITIES.csv")][0]
    rows = list(csv.reader(open(f, encoding="utf-8")))
    assert rows[0][0] == "opportunity_id" and len(rows) == 2

def test_logger_redacts_secret(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-supersecret-123456")
    rec = logging.LogRecord("x", logging.INFO, "f", 1, "clé %s", ("sk-supersecret-123456",), None)
    RedactFilter().filter(rec)
    assert "supersecret" not in rec.getMessage()


def test_main_reports_missing_config(monkeypatch, capsys):
    for v in ("OPENAI_API_KEY", "OPENAI_MODEL", "GOOGLE_SHEETS_ID", "GOOGLE_SERVICE_ACCOUNT_JSON"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setattr("utils.config._get", lambda name, default="": default)
    from scripts.collect import main
    assert main(["--force-all"]) == 2
