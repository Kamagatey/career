import pandas as pd
from database.schemas import Opportunity
from services.analysis_service import AUD_0_3, AUD_PHD, exp_bucket, education_level, kpis, opportunities_df
from services.matching_service import explain_offer, gap_analysis, my_skill_map, score_offers
from services.skills_service import cooccurrence, demand_table, explode_skills, normalize_skill, trend_table

def opp(i, inst="World Bank", skills=(), title="Data Scientist", **kw):
    detail = [{"name": n, "category": "technical", "requirement_level": lvl, "evidence_quote": "x"} for n, lvl in skills]
    return Opportunity(opportunity_id=f"o{i}", institution_id=inst[:2].lower(), institution_name=inst, job_title=title,
                       official_url=f"https://x.org/{i}", description="d" * 250, status="open", skills_detail=detail,
                       collection_date="2026-11-01T00:00:00+00:00", **kw)

def test_normalize():
    assert normalize_skill("Python Programming") == "Python"
    assert normalize_skill("  machine-learning ") == "Machine Learning"
    assert normalize_skill("Obscure Tool") == "Obscure Tool"

def test_demand_and_explicit_vs_mentioned():
    o = [opp(1, skills=[("Python", "required"), ("Stata", "mentioned")]), opp(2, skills=[("python programming", "preferred")])]
    d = demand_table(explode_skills(o), 2).set_index("skill")
    assert d.loc["Python", "offers"] == 2 and d.loc["Python", "pct_offers"] == 100.0
    assert d.loc["Stata", "explicit_offers"] == 0 and d.loc["Stata", "offers"] == 1

def test_cooccurrence_and_trend_insufficient():
    o = [opp(i, skills=[("Python", "required"), ("SQL", "required")]) for i in range(3)]
    co = cooccurrence(explode_skills(o))
    assert co.iloc[0].offers == 3
    t, sizes = trend_table(explode_skills(o), opportunities_df(o), now=pd.Timestamp("2026-11-24", tz="UTC"))
    assert t.empty and sizes[6] == 3   # < 30 offres : pas de tendance inventée

def test_audience_and_buckets():
    o = opp(1, education_required="PhD in Economics", experience_min=2)
    df = opportunities_df([o])
    assert AUD_PHD in df.audiences[0] and AUD_0_3 in df.audiences[0]
    assert exp_bucket(None) == "Non précisé" and education_level("Master's degree, PhD a plus") == "Master"

def test_kpis():
    df = opportunities_df([opp(1), opp(2, title="Office Assistant")])
    k = kpis(df, 3, pd.Timestamp("2026-11-24", tz="UTC"))
    assert k["total"] == 2 and k["target"] == 1 and k["open"] == 2 and k["new_7d"] == 0 and k["last_30d"] == 2

def test_match_score_is_explainable():
    o = [opp(1, skills=[("Python", "required"), ("Stata", "required"), ("SQL", "preferred")])]
    sk = explode_skills(o)
    mine = my_skill_map([{"skill_name": "Python", "learning_status": "acquise"}, {"skill_name": "sql", "learning_status": "en_cours"}])
    e = explain_offer(sk, mine)
    assert e["score"] == round((1.0 * 1 + 0.5 * 0.5) / 2.5 * 100, 1)   # (Python 1x1 + SQL 0,5x0,5) / (1+1+0,5)
    assert score_offers(sk, ["o1", "none"], mine).score.isna().tolist() == [False, True]
    g = gap_analysis(sk, ["o1"], mine).set_index("skill")
    assert g.loc["Stata", "classe"] == "Manquante" and g.loc["SQL", "classe"] == "À renforcer"
