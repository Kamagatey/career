"""Normalisation des compétences et statistiques de demande. Fonctions pures (pandas), sans Streamlit."""
from __future__ import annotations
import itertools
import re
import pandas as pd

CATALOG: dict[str, list[str]] = {
    "Programmation et informatique": ["Python", "R", "SQL", "Stata", "MATLAB", "Java", "C++", "Cloud", "Big Data", "Data Engineering"],
    "Statistiques et économétrie": ["Statistical Modeling", "Time Series Analysis", "Econometrics", "Bayesian Statistics",
                                    "Causal Inference", "Panel Data", "Forecasting", "Machine Learning", "Deep Learning"],
    "Économie et finance": ["Macroeconomics", "Microeconomics", "Monetary Economics", "Public Finance", "Financial Economics",
                            "Credit Risk", "Financial Stability", "Financial Modeling", "Development Economics"],
    "Intelligence artificielle": ["NLP", "Generative AI", "Large Language Models", "RAG", "Computer Vision", "MLOps"],
    "Outils et plateformes": ["Power BI", "Tableau", "Excel", "Git", "Docker", "Databricks", "AWS", "Azure", "Google Cloud"],
    "Soft skills": ["Communication", "Analytical Thinking", "Problem Solving", "Teamwork", "Leadership", "Report Writing"],
}
FALLBACK_CATEGORY = {"technical": "Autres compétences techniques", "statistical": "Statistiques et économétrie",
                     "economic_financial": "Économie et finance", "soft": "Soft skills"}
PROGRAMMING_LANGUAGES = ["Python", "R", "SQL", "Stata", "MATLAB", "Java", "C++", "SAS", "Julia", "Scala", "JavaScript"]

_SYN = {
    "Python": ["python programming", "python 3", "python language", "python development"],
    "R": ["r programming", "r language", "r software", "rstudio", "r studio"],
    "SQL": ["structured query language", "sql queries"],
    "Machine Learning": ["ml", "machine learning algorithms", "machine learning techniques"],
    "Deep Learning": ["deep neural networks"],
    "Statistical Modeling": ["statistical modelling", "statistical models", "statistical analysis", "statistical methods"],
    "Time Series Analysis": ["time series", "time series forecasting", "time series econometrics"],
    "Econometrics": ["econometric", "econometric analysis", "econometric modelling", "econometric modeling"],
    "Bayesian Statistics": ["bayesian", "bayesian methods", "bayesian inference"],
    "Causal Inference": ["causal analysis", "causal methods", "impact evaluation methods"],
    "Panel Data": ["panel data analysis", "panel econometrics"],
    "Forecasting": ["forecast", "economic forecasting", "macroeconomic forecasting"],
    "Large Language Models": ["llm", "llms", "large language model"],
    "Generative AI": ["genai", "gen ai", "generative artificial intelligence", "gen-ai"],
    "NLP": ["natural language processing", "text mining"],
    "RAG": ["retrieval augmented generation"],
    "MLOps": ["ml ops", "machine learning operations"],
    "Power BI": ["powerbi", "microsoft power bi"],
    "Excel": ["ms excel", "microsoft excel"],
    "Google Cloud": ["gcp", "google cloud platform"],
    "AWS": ["amazon web services"],
    "Azure": ["microsoft azure"],
    "Big Data": ["bigdata"],
    "Data Engineering": ["data pipelines", "etl"],
    "Cloud": ["cloud computing"],
    "Credit Risk": ["credit risk analysis", "credit risk modelling", "credit risk modeling"],
    "Financial Modeling": ["financial modelling"],
    "Macroeconomics": ["macroeconomic analysis", "macro economics", "macroeconomic modelling"],
    "Microeconomics": ["micro economics"],
    "Report Writing": ["writing reports", "report drafting", "technical writing"],
    "Communication": ["communication skills", "written and oral communication", "oral communication"],
    "Analytical Thinking": ["analytical skills", "analytical", "critical thinking"],
    "Problem Solving": ["problem-solving", "problem solving skills"],
    "Teamwork": ["team work", "team player", "collaboration"],
}


def _key(s: str) -> str:
    return re.sub(r"[\s\-_]+", " ", s.strip().lower())


_LOOKUP: dict[str, str] = {_key(n): n for names in CATALOG.values() for n in names}
for _canon, _alts in _SYN.items():
    for _a in _alts:
        _LOOKUP[_key(_a)] = _canon
_NAME_CATEGORY = {n: c for c, names in CATALOG.items() for n in names}


def normalize_skill(name: str) -> str:
    """Regroupe les variantes (« Python Programming » -> « Python »). Inconnu : nom nettoyé, inchangé."""
    return _LOOKUP.get(_key(name), re.sub(r"\s+", " ", name.strip()))


def skill_category(canonical: str, extraction_category: str | None = None) -> str:
    return _NAME_CATEGORY.get(canonical) or FALLBACK_CATEGORY.get(extraction_category or "", "Autres compétences techniques")


EXPLICIT_LEVELS = {"required", "preferred"}
LEVEL_LABEL = {"required": "exigée", "preferred": "souhaitée", "mentioned": "mentionnée", "unknown": "non précisé"}


def explode_skills(opps) -> pd.DataFrame:
    """Une ligne par (offre, compétence normalisée). Source : skills_detail ; à défaut, listes (niveau « unknown »)."""
    rows = []
    for o in opps:
        detail = o.skills_detail or [
            {"name": n, "category": c, "requirement_level": "unknown", "evidence_quote": ""}
            for c, lst in (("technical", o.technical_skills), ("statistical", o.statistical_skills),
                           ("economic_financial", o.economic_financial_skills), ("soft", o.soft_skills)) for n in lst]
        seen: dict[str, dict] = {}
        for d in detail:
            canon = normalize_skill(d["name"])
            prev = seen.get(canon)
            order = {"required": 3, "preferred": 2, "mentioned": 1, "unknown": 0}
            if prev is None or order.get(d.get("requirement_level"), 0) > order.get(prev["level"], 0):
                seen[canon] = {"level": d.get("requirement_level", "unknown"), "cat": d.get("category"),
                               "quote": d.get("evidence_quote", "")}
        for canon, v in seen.items():
            rows.append({"opportunity_id": o.opportunity_id, "institution_name": o.institution_name,
                         "job_category": o.job_category or "Non précisé", "skill": canon,
                         "category": skill_category(canon, v["cat"]), "level": v["level"], "quote": v["quote"]})
    return pd.DataFrame(rows, columns=["opportunity_id", "institution_name", "job_category", "skill", "category", "level", "quote"])


def demand_table(df_sk: pd.DataFrame, n_offers: int) -> pd.DataFrame:
    """Pourcentage d'offres demandant chaque compétence (toutes mentions / explicites / exigées)."""
    cols = ["skill", "category", "offers", "pct_offers", "explicit_offers", "explicit_pct", "required_offers"]
    if df_sk.empty or n_offers == 0:
        return pd.DataFrame(columns=cols)
    g = df_sk.groupby(["skill", "category"])
    out = pd.DataFrame({
        "offers": g["opportunity_id"].nunique(),
        "explicit_offers": df_sk[df_sk.level.isin(EXPLICIT_LEVELS)].groupby(["skill", "category"])["opportunity_id"].nunique(),
        "required_offers": df_sk[df_sk.level == "required"].groupby(["skill", "category"])["opportunity_id"].nunique(),
    }).fillna(0).astype(int).reset_index()
    out["pct_offers"] = (out.offers / n_offers * 100).round(1)
    out["explicit_pct"] = (out.explicit_offers / n_offers * 100).round(1)
    return out[cols].sort_values(["explicit_offers", "offers"], ascending=False).reset_index(drop=True)


def demand_by_group(df_sk: pd.DataFrame, group_sizes: dict[str, int], group_col: str, explicit: bool = True, top: int = 15) -> pd.DataFrame:
    """Matrice compétence x groupe (% des offres du groupe). group_sizes : nombre d'offres par groupe."""
    d = df_sk[df_sk.level.isin(EXPLICIT_LEVELS)] if explicit else df_sk
    if d.empty:
        return pd.DataFrame()
    counts = d.groupby(["skill", group_col])["opportunity_id"].nunique().unstack(fill_value=0)
    top_sk = counts.sum(axis=1).sort_values(ascending=False).head(top).index
    pct = counts.loc[top_sk].copy()
    for col in pct.columns:
        pct[col] = (pct[col] / max(group_sizes.get(col, 0), 1) * 100).round(1)
    return pct


def cooccurrence(df_sk: pd.DataFrame, explicit: bool = True, top: int = 20, min_count: int = 2) -> pd.DataFrame:
    d = df_sk[df_sk.level.isin(EXPLICIT_LEVELS)] if explicit else df_sk
    counts: dict[tuple[str, str], int] = {}
    for _, skills in d.groupby("opportunity_id")["skill"]:
        for a, b in itertools.combinations(sorted(set(skills)), 2):
            counts[(a, b)] = counts.get((a, b), 0) + 1
    rows = [{"skill_a": a, "skill_b": b, "offers": n} for (a, b), n in counts.items() if n >= min_count]
    return pd.DataFrame(rows, columns=["skill_a", "skill_b", "offers"]).sort_values("offers", ascending=False).head(top).reset_index(drop=True)


def trend_table(df_sk: pd.DataFrame, offers_df: pd.DataFrame, windows=(6, 12, 24), min_offers: int = 30,
                top: int = 20, now: pd.Timestamp | None = None) -> tuple[pd.DataFrame, dict[int, int]]:
    """% explicite par fenêtre (6/12/24 mois, selon reference_date). Fenêtre sous min_offers : NaN (données insuffisantes)."""
    now = now or pd.Timestamp.now(tz="UTC")
    sizes, series = {}, {}
    for w in windows:
        ids = set(offers_df.loc[offers_df.reference_date >= now - pd.DateOffset(months=w), "opportunity_id"])
        sizes[w] = len(ids)
        if len(ids) < min_offers:
            continue
        sub = df_sk[df_sk.opportunity_id.isin(ids) & df_sk.level.isin(EXPLICIT_LEVELS)]
        series[w] = (sub.groupby("skill")["opportunity_id"].nunique() / len(ids) * 100).round(1)
    if not series:
        return pd.DataFrame(), sizes
    t = pd.DataFrame({f"{w} mois": s for w, s in series.items()}).fillna(0)
    return t.sort_values(t.columns[-1], ascending=False).head(top), sizes


def skills_rows_for_sheet(demand: pd.DataFrame, now_iso: str) -> list[list[str]]:
    """Lignes de l'onglet SKILLS, recalculées depuis les offres (les compteurs ne sont pas une source de vérité)."""
    rows = []
    for i, r in enumerate(demand.itertuples(index=False), start=1):
        rows.append([f"sk_{i:04d}", r.skill, r.skill, r.category, "", str(r.offers), str(r.pct_offers), now_iso])
    return rows
