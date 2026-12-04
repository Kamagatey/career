"""Tableaux et indicateurs construits à partir des offres enregistrées (fonctions pures, sans Streamlit).
Les colonnes dérivées par mots-clés (niveau de diplôme, public cible) sont des HEURISTIQUES, signalées comme telles dans l'UI."""
from __future__ import annotations
import re
import pandas as pd
from services.skills_service import normalize_skill
from utils.targets import is_target

COLUMNS = ["opportunity_id", "institution_id", "institution_name", "job_title", "job_category", "country", "city",
           "contract_type", "experience_min", "experience_max", "exp_bucket", "education_required", "education_level",
           "status", "publication_date", "application_deadline", "collection_date", "last_checked", "reference_date",
           "ref_source", "is_favorite", "is_interesting", "reviewed", "official_url", "languages", "skills",
           "audiences", "is_target", "description", "extraction_confidence", "missing_fields"]

PHD_RE = re.compile(r"\b(ph\.?d\.?|doctorat|doctorate|doctoral)\b", re.I)
MASTER_RE = re.compile(r"\b(master'?s?|msc|m\.sc|mba|advanced university degree|postgraduate)\b", re.I)
BACHELOR_RE = re.compile(r"\b(bachelor'?s?|undergraduate|licence|first university degree|bsc)\b", re.I)
EARLY_RE = re.compile(r"(young professional|graduate program|junior professional|\bjpo\b|entry[- ]level|\bintern(ship)?\b|fellowship|research assistant)", re.I)

AUD_PHD, AUD_EARLY, AUD_0_3, AUD_3_5 = "Doctorants / docteurs", "Jeunes diplômés / programmes juniors", "0 à 3 ans", "3 à 5 ans"


def exp_bucket(v) -> str:
    if v is None or pd.isna(v):
        return "Non précisé"
    return "0–2 ans" if v < 3 else "3–5 ans" if v <= 5 else "6–9 ans" if v < 10 else "10 ans et +"


def education_level(text: str | None) -> str:
    t = text or ""
    if PHD_RE.search(t) and not MASTER_RE.search(t):
        return "Doctorat"
    if MASTER_RE.search(t):
        return "Master"
    if BACHELOR_RE.search(t):
        return "Licence"
    return "Non précisé"


def audience_tags(o) -> list[str]:
    tags = []
    if PHD_RE.search(f"{o.education_required or ''} {o.job_title} {o.description[:3000]}"):
        tags.append(AUD_PHD)
    if EARLY_RE.search(f"{o.job_title} {o.contract_type or ''} {o.description[:1500]}"):
        tags.append(AUD_EARLY)
    if o.experience_min is not None:
        if o.experience_min <= 3:
            tags.append(AUD_0_3)
        elif o.experience_min <= 5:
            tags.append(AUD_3_5)
    return tags


def opportunities_df(opps) -> pd.DataFrame:
    from services.skills_service import explode_skills
    rows = []
    for o in opps:
        sk = sorted(set(explode_skills([o])["skill"])) if (o.skills_detail or o.technical_skills or o.statistical_skills
                                                          or o.economic_financial_skills or o.soft_skills) else []
        rows.append({
            "opportunity_id": o.opportunity_id, "institution_id": o.institution_id, "institution_name": o.institution_name,
            "job_title": o.job_title, "job_category": o.job_category or "Non précisé", "country": o.country or "Non précisé",
            "city": o.city, "contract_type": o.contract_type or "Non précisé", "experience_min": o.experience_min,
            "experience_max": o.experience_max, "exp_bucket": exp_bucket(o.experience_min),
            "education_required": o.education_required, "education_level": education_level(o.education_required),
            "status": o.status, "publication_date": o.publication_date, "application_deadline": o.application_deadline,
            "collection_date": o.collection_date, "last_checked": o.last_checked, "is_favorite": o.is_favorite,
            "is_interesting": o.is_interesting, "reviewed": o.reviewed, "official_url": o.official_url,
            "languages": [normalize_lang(x) for x in o.languages], "skills": sk, "audiences": audience_tags(o),
            "is_target": is_target(o.job_title, o.job_category), "description": o.description,
            "extraction_confidence": o.extraction_confidence, "missing_fields": o.missing_fields})
    df = pd.DataFrame(rows, columns=[c for c in COLUMNS if c not in ("reference_date", "ref_source")])
    for c in ("publication_date", "application_deadline", "collection_date", "last_checked"):
        df[c] = pd.to_datetime(df[c], errors="coerce", utc=True, format="mixed")
    df["reference_date"] = df["publication_date"].fillna(df["collection_date"])
    df["ref_source"] = df["publication_date"].notna().map({True: "publication", False: "collecte"})
    return df[COLUMNS]


def normalize_lang(x: str) -> str:
    m = {"english": "Anglais", "anglais": "Anglais", "french": "Français", "français": "Français", "francais": "Français",
         "spanish": "Espagnol", "espagnol": "Espagnol", "arabic": "Arabe", "arabe": "Arabe", "portuguese": "Portugais",
         "portugais": "Portugais", "chinese": "Chinois", "russian": "Russe"}
    return m.get(x.strip().lower(), x.strip())


def kpis(df: pd.DataFrame, n_institutions: int, now: pd.Timestamp | None = None) -> dict:
    now = now or pd.Timestamp.now(tz="UTC")
    last = df["collection_date"].max() if len(df) else pd.NaT
    return {
        "total": len(df),
        "new_7d": int((df.collection_date >= now - pd.Timedelta(days=7)).sum()),
        "open": int((df.status == "open").sum()),
        "institutions": n_institutions,
        "expired": int((df.status == "expired").sum()),
        "target": int(df.is_target.sum()),
        "last_collection": None if pd.isna(last) else last,
        "last_30d": int((df.collection_date >= now - pd.Timedelta(days=30)).sum()),
    }


def top_counts(df: pd.DataFrame, col: str, n: int = 15) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=[col, "offres"])
    out = df[col].value_counts().head(n).rename_axis(col).reset_index(name="offres")
    return out


def top_counts_list(df: pd.DataFrame, col: str, n: int = 15) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=[col, "offres"])
    s = df[["opportunity_id", col]].explode(col).dropna(subset=[col]).drop_duplicates()
    return s[col].value_counts().head(n).rename_axis(col).reset_index(name="offres")


def monthly_counts(df: pd.DataFrame) -> pd.DataFrame:
    d = df.dropna(subset=["reference_date"])
    if d.empty:
        return pd.DataFrame(columns=["mois", "offres"])
    m = d.reference_date.dt.strftime("%Y-%m").value_counts().sort_index()
    return m.rename_axis("mois").reset_index(name="offres")
