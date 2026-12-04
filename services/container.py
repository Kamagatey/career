"""Assemblage des dépendances (Streamlit, GitHub Actions et scripts partagent ce code)."""
from __future__ import annotations
from agents.research_agent import ResearchAgent
from database.google_sheets import GSheetsBackend, init_all_tabs
from database.repositories import (InstitutionRepository, LogRepository, OpportunityRepository,
                                   PricingRepository, UsageRepository)
from services.openai_service import OpenAIService
from services.scraping_service import HybridFetcher, PlaywrightFetcher
from sources.registry import DEFAULT_INSTITUTIONS
from utils.config import get_settings


class MissingConfigError(ValueError):
    """Variables d'environnement absentes (le message ne contient que leurs noms, jamais de valeurs)."""


def check_config(s, need_sheets: bool = True) -> None:
    missing = [n for n, v in (("OPENAI_API_KEY", s.openai_api_key), ("OPENAI_MODEL", s.openai_model),
                              ("GOOGLE_SHEETS_ID", s.sheets_id if need_sheets else "x"),
                              ("GOOGLE_SERVICE_ACCOUNT_JSON", s.service_account_json if need_sheets else "x")) if not v]
    if missing:
        raise MissingConfigError("Variables manquantes : " + ", ".join(missing))


def build_research_agent(use_playwright: bool = False, backend=None) -> ResearchAgent:
    s = get_settings()
    check_config(s, need_sheets=backend is None)
    backend = backend or GSheetsBackend(s.sheets_id, s.service_account_json)
    init_all_tabs(backend)
    insts = InstitutionRepository(backend)
    insts.seed_missing(DEFAULT_INSTITUTIONS)
    svc = OpenAIService(s, usage_logger=UsageRepository(backend).add_row, pricing=PricingRepository(backend).load())
    fetcher = PlaywrightFetcher() if use_playwright else HybridFetcher()
    agent = ResearchAgent(svc, fetcher, OpportunityRepository(backend), insts, LogRepository(backend))
    agent.backend = backend   # utilisé par la sauvegarde CSV
    return agent
