"""Career Intelligence Agent : les chiffres sont calculés par Python, le modèle les interprète sans pouvoir en ajouter."""
from __future__ import annotations
import json
import pandas as pd
from pydantic import BaseModel
from agents.prompts import INTELLIGENCE_SYSTEM
from services.analysis_service import top_counts
from services.openai_service import OpenAIService
from services.skills_service import EXPLICIT_LEVELS, demand_table

LOW_VOLUME = 30


class IntelligenceAnswer(BaseModel):
    observations: list[str]
    interpretations: list[str]
    limites: list[str]


def _skills_top(df_sk: pd.DataFrame, n_offers: int, top: int) -> list[dict]:
    t = demand_table(df_sk, n_offers).head(top)
    return [{"competence": r.skill, "categorie": r.category, "offres": int(r.offers), "pct_offres": r.pct_offers,
             "pct_explicite": r.explicit_pct} for r in t.itertuples()]


def build_context(df: pd.DataFrame, df_sk: pd.DataFrame, my_skills: dict[str, str] | None = None, extra: dict | None = None) -> dict:
    """Contexte compact (borne de coût) : volumes, répartitions, compétences globales et par institution."""
    ctx = {
        "nombre_offres": len(df),
        "volume_faible": len(df) < LOW_VOLUME,
        "statuts": df.status.value_counts().to_dict(),
        "par_institution": df.institution_name.value_counts().to_dict(),
        "niveaux_experience": df.exp_bucket.value_counts().to_dict(),
        "niveaux_diplome": df.education_level.value_counts().to_dict(),
        "pays_top10": top_counts(df, "country", 10).set_index("country")["offres"].to_dict() if len(df) else {},
        "competences_top40": _skills_top(df_sk, len(df), 40),
        "competences_par_institution": {},
        "offres_sans_competence_extraite": int(len(df) - df_sk.opportunity_id.nunique()) if len(df) else 0,
        "mes_competences": my_skills or {},
    }
    for inst, sub in df.groupby("institution_name"):
        ctx["competences_par_institution"][inst] = {
            "nombre_offres": len(sub), "top15": _skills_top(df_sk[df_sk.opportunity_id.isin(sub.opportunity_id)], len(sub), 15)}
    if extra:
        ctx.update(extra)
    return ctx


def ask(svc: OpenAIService, question: str, context: dict) -> IntelligenceAnswer:
    user = f"QUESTION : {question}\n\nDONNÉES (JSON) :\n{json.dumps(context, ensure_ascii=False, default=str)}"
    return svc.parse(IntelligenceAnswer, INTELLIGENCE_SYSTEM, user, purpose="intelligence",
                     model=svc.settings.openai_model_analysis or None)


def answer_to_markdown(question: str, ans: IntelligenceAnswer, scope: str) -> str:
    def bl(items): return "\n".join(f"- {i}" for i in items) or "- (aucune)"
    return (f"# Analyse\n\n**Question :** {question}\n\n**Périmètre des données :** {scope}\n\n"
            f"## Observations (tirées des données)\n{bl(ans.observations)}\n\n"
            f"## Interprétations (non vérifiées)\n{bl(ans.interpretations)}\n\n## Limites\n{bl(ans.limites)}\n")
