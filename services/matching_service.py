"""Correspondance profil / offres. Score EXPLICABLE : chaque compétence de l'offre est listée avec son poids et son crédit.
Poids : exigée 1,0 ; souhaitée 0,5 ; mentionnée 0,25 ; niveau non précisé 0,25.
Crédit selon MY_SKILLS : acquise 1,0 ; en cours d'apprentissage 0,5 ; à développer / absente 0.
Score = somme(poids x crédit) / somme(poids) x 100. Offre sans compétence extraite : score None (pas de score inventé)."""
from __future__ import annotations
import pandas as pd
from services.skills_service import normalize_skill

LEVEL_WEIGHT = {"required": 1.0, "preferred": 0.5, "mentioned": 0.25, "unknown": 0.25}
STATUS_CREDIT = {"acquise": 1.0, "en_cours": 0.5, "a_developper": 0.0}
STATUS_LABEL = {"acquise": "Acquise", "en_cours": "En cours d'apprentissage", "a_developper": "À développer"}


def my_skill_map(rows: list[dict]) -> dict[str, str]:
    """{compétence normalisée: statut}. En cas de doublon, le meilleur statut l'emporte."""
    rank = {"a_developper": 0, "en_cours": 1, "acquise": 2}
    out: dict[str, str] = {}
    for r in rows:
        name, st = normalize_skill(r.get("skill_name", "")), r.get("learning_status", "")
        if name and st in rank and rank[st] >= rank.get(out.get(name, ""), -1):
            out[name] = st
    return out


def explain_offer(df_sk_offer: pd.DataFrame, mine: dict[str, str]) -> dict:
    if df_sk_offer.empty:
        return {"score": None, "details": pd.DataFrame(), "total_weight": 0.0}
    d = df_sk_offer[["skill", "level"]].copy()
    d["poids"] = d.level.map(LEVEL_WEIGHT).fillna(0.25)
    d["mon_statut"] = d.skill.map(lambda s: mine.get(s, "absente"))
    d["credit"] = d.mon_statut.map(lambda s: STATUS_CREDIT.get(s, 0.0))
    total = float(d.poids.sum())
    score = round(float((d.poids * d.credit).sum()) / total * 100, 1) if total else None
    return {"score": score, "details": d.sort_values(["poids", "credit"], ascending=[False, True]), "total_weight": total}


def score_offers(df_sk: pd.DataFrame, offer_ids: list[str], mine: dict[str, str]) -> pd.DataFrame:
    rows = []
    for oid in offer_ids:
        e = explain_offer(df_sk[df_sk.opportunity_id == oid], mine)
        rows.append({"opportunity_id": oid, "score": e["score"], "n_competences": len(e["details"])})
    return pd.DataFrame(rows, columns=["opportunity_id", "score", "n_competences"])


def gap_analysis(df_sk: pd.DataFrame, offer_ids: list[str], mine: dict[str, str]) -> pd.DataFrame:
    """Compétences classées par demande pondérée dans les offres visées, avec mon statut."""
    d = df_sk[df_sk.opportunity_id.isin(offer_ids)].copy()
    if d.empty:
        return pd.DataFrame(columns=["skill", "category", "offres", "demande_ponderee", "mon_statut", "classe"])
    d["w"] = d.level.map(LEVEL_WEIGHT).fillna(0.25)
    g = d.groupby(["skill", "category"]).agg(offres=("opportunity_id", "nunique"), demande_ponderee=("w", "sum")).reset_index()
    g["demande_ponderee"] = (g.demande_ponderee / max(len(offer_ids), 1)).round(2)
    g["mon_statut"] = g.skill.map(lambda s: mine.get(s, "absente"))
    g["classe"] = g.mon_statut.map({"acquise": "Maîtrisée", "en_cours": "À renforcer"}).fillna("Manquante")
    return g.sort_values("demande_ponderee", ascending=False).reset_index(drop=True)
