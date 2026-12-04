"""Éléments partagés par les pages Streamlit : mise en page, accès aux données, graphiques."""
from __future__ import annotations
import os
import time
from dataclasses import dataclass
from types import SimpleNamespace
import pandas as pd
import plotly.express as px
import streamlit as st
from database.google_sheets import GSheetsBackend, InMemoryBackend, init_all_tabs
from database.repositories import (InstitutionRepository, LogRepository, OpportunityRepository, PricingRepository,
                                   TableRepository, UsageRepository)
from services.analysis_service import opportunities_df
from services.openai_service import OpenAIService
from services.skills_service import explode_skills
from sources.registry import DEFAULT_INSTITUTIONS
from utils.config import get_settings

import inspect

# Streamlit récent : width="stretch" ; anciennes versions : **STRETCH
STRETCH = {"width": "stretch"} if "width" in inspect.signature(st.button).parameters else {"use_container_width": True}

_OVERRIDE_BACKEND = None   # utilisé uniquement par les tests
REFRESH_SECONDS = 300

CSS = """
<style>
[data-testid="stMetric"]{background:rgba(128,128,128,.08);border-radius:8px;padding:.6rem .8rem}
@media (max-width: 640px){
  .block-container{padding:1rem .6rem !important}
  [data-testid="stMetricValue"]{font-size:1.35rem}
  h1{font-size:1.6rem !important}
}
</style>
"""


def _build_repos(backend) -> SimpleNamespace:
    init_all_tabs(backend)
    r = SimpleNamespace(backend=backend, opps=OpportunityRepository(backend), insts=InstitutionRepository(backend),
                        logs=LogRepository(backend), usage=UsageRepository(backend), pricing=PricingRepository(backend),
                        skills=TableRepository(backend, "SKILLS"), my_skills=TableRepository(backend, "MY_SKILLS"),
                        training=TableRepository(backend, "TRAINING"), analysis=TableRepository(backend, "ANALYSIS"))
    r.insts.seed_missing(DEFAULT_INSTITUTIONS)
    return r


@st.cache_resource(show_spinner="Connexion à Google Sheets…")
def _default_repos():
    if os.environ.get("ICI_BACKEND") == "memory":
        return _build_repos(InMemoryBackend())
    s = get_settings()
    if not (s.sheets_id and s.service_account_json):
        raise RuntimeError("Variables manquantes : GOOGLE_SHEETS_ID et GOOGLE_SERVICE_ACCOUNT_JSON.")
    return _build_repos(GSheetsBackend(s.sheets_id, s.service_account_json))


def get_repos() -> SimpleNamespace:
    if _OVERRIDE_BACKEND is not None:
        return _build_repos(_OVERRIDE_BACKEND)
    try:
        return _default_repos()
    except Exception as e:  # noqa: BLE001
        st.error(f"Impossible d'accéder aux données : {e}")
        st.info("Renseigner les secrets (voir `.env.example` / `docs/DEPLOYMENT.md`) puis recharger la page.")
        st.stop()


def setup(title: str, icon: str) -> None:
    st.set_page_config(page_title=f"{title} · Career Intelligence", page_icon=icon, layout="wide")
    st.markdown(CSS, unsafe_allow_html=True)
    st.title(f"{icon} {title}")


@dataclass
class Ctx:
    repos: SimpleNamespace
    df: pd.DataFrame
    df_sk: pd.DataFrame
    settings: object


def load() -> Ctx:
    """Charge les données réelles du Sheet (rafraîchies toutes les 5 min ou via le bouton)."""
    repos = get_repos()
    with st.sidebar:
        if os.environ.get("ICI_BACKEND") == "memory" or _OVERRIDE_BACKEND is not None:
            st.warning("Mode mémoire : données non persistantes (développement).")
        if st.button("🔄 Actualiser les données", **STRETCH):
            repos.opps.refresh()
            st.session_state["_loaded_at"] = time.time()
    if time.time() - st.session_state.get("_loaded_at", 0) > REFRESH_SECONDS:
        repos.opps.refresh()
        st.session_state["_loaded_at"] = time.time()
    try:
        opps = repos.opps.all()
    except Exception as e:  # noqa: BLE001
        st.error(f"Lecture de Google Sheets impossible : {e}")
        st.stop()
    return Ctx(repos, opportunities_df(opps), explode_skills(opps), get_settings())


def get_ai(ctx: Ctx) -> OpenAIService:
    if not ctx.settings.ai_enabled:
        st.warning("Les opérations IA sont désactivées (AI_ENABLED=false).")
        st.stop()
    if not ctx.settings.openai_api_key and ctx.repos.backend is not None and _OVERRIDE_BACKEND is None:
        st.error("OPENAI_API_KEY manquante.")
        st.stop()
    return OpenAIService(ctx.settings, usage_logger=ctx.repos.usage.add_row, pricing=ctx.repos.pricing.load())


def empty_notice(df: pd.DataFrame) -> bool:
    if df.empty:
        st.info("Aucune offre enregistrée pour le moment. Lancer une collecte depuis la page « Scraping & Sources ».")
        return True
    return False


def low_volume_notice(n: int, threshold: int = 30) -> None:
    if 0 < n < threshold:
        st.warning(f"Volume de données faible ({n} offres) : les pourcentages et comparaisons sont peu fiables.")


def bar(df: pd.DataFrame, x: str, y: str, title: str, horizontal: bool = True, height: int = 360):
    if df.empty:
        st.caption(f"{title} : pas de données.")
        return
    d = df.iloc[::-1] if horizontal else df
    fig = px.bar(d, x=x if horizontal else y, y=y if horizontal else x, orientation="h" if horizontal else "v", title=title)
    fig.update_layout(height=height, margin=dict(l=0, r=0, t=40, b=0), yaxis_title=None, xaxis_title=None)
    st.plotly_chart(fig, **STRETCH)
