"""Schémas Pydantic + définition des onglets Google Sheets (source de vérité)."""
from __future__ import annotations
import json
from typing import Optional
from pydantic import BaseModel, Field, field_validator
from database.limits import MAX_CELL_CHARS, clip_cell

def _json_cell(items: list) -> str:
    """Liste -> JSON valide tenant dans une cellule : on retire des éléments de fin plutôt que de couper le JSON."""
    items = list(items)
    out = json.dumps(items, ensure_ascii=False)
    while len(out) > MAX_CELL_CHARS and items:
        items.pop()
        out = json.dumps(items, ensure_ascii=False)
    return out


SHEETS: dict[str, list[str]] = {
    "OPPORTUNITIES": ["opportunity_id", "institution_id", "institution_name", "job_title", "job_category",
        "description", "country", "city", "contract_type", "experience_min", "experience_max",
        "education_required", "academic_fields", "technical_skills", "statistical_skills",
        "economic_financial_skills", "soft_skills", "languages", "english_level", "publication_date",
        "application_deadline", "salary", "official_url", "source_url", "collection_date", "last_checked",
        "status", "is_favorite", "is_interesting", "reviewed", "extraction_confidence", "extraction_notes",
        "missing_fields", "content_hash", "skills_detail"],
    "INSTITUTIONS": ["institution_id", "institution_name", "official_website", "career_url", "country",
        "institution_type", "active", "source_type", "last_collection", "collection_frequency", "notes",
        "extra_domains", "target_categories"],
    "SKILLS": ["skill_id", "skill_name", "normalized_name", "category", "description", "demand_count",
        "demand_percentage", "last_updated"],
    "SCRAPING_LOGS": ["log_id", "institution_id", "execution_date", "source_url", "status",
        "opportunities_found", "new_opportunities", "duplicates", "errors", "execution_duration", "details"],
    "MY_SKILLS": ["skill_id", "skill_name", "category", "proficiency_level", "learning_status",
        "acquisition_date", "evidence", "notes"],
    "TRAINING": ["training_id", "training_name", "provider", "domain", "official_url", "start_date",
        "end_date", "status", "certificate_obtained", "notes"],
    "ANALYSIS": ["analysis_id", "analysis_date", "analysis_type", "institution", "period", "summary",
        "findings", "data_scope", "confidence_notes"],
    "AI_USAGE": ["date", "model", "purpose", "input_tokens", "output_tokens", "estimated_cost", "notes"],
    "PRICING": ["model", "input_per_million", "output_per_million", "as_of", "source_url"],
}

STATUSES = {"open", "expired", "unreachable", "unknown"}
LEARNING_STATUSES = {"acquise", "en_cours", "a_developper"}


class Opportunity(BaseModel):
    """Offre extraite. Les champs inconnus restent None / [] : jamais inventés."""
    opportunity_id: str = ""
    institution_id: str
    institution_name: str
    job_title: str
    job_category: Optional[str] = None
    description: str = ""
    country: Optional[str] = None
    city: Optional[str] = None
    contract_type: Optional[str] = None
    experience_min: Optional[float] = None
    experience_max: Optional[float] = None
    education_required: Optional[str] = None
    academic_fields: list[str] = Field(default_factory=list)
    technical_skills: list[str] = Field(default_factory=list)
    statistical_skills: list[str] = Field(default_factory=list)
    economic_financial_skills: list[str] = Field(default_factory=list)
    soft_skills: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
    english_level: Optional[str] = None
    publication_date: Optional[str] = None
    application_deadline: Optional[str] = None
    salary: Optional[str] = None
    official_url: str
    source_url: Optional[str] = None
    collection_date: str = ""
    last_checked: str = ""
    status: str = "unknown"
    is_favorite: bool = False
    is_interesting: bool = False
    reviewed: bool = False
    extraction_confidence: Optional[float] = Field(default=None, ge=0, le=1)
    extraction_notes: str = ""
    missing_fields: list[str] = Field(default_factory=list)
    content_hash: str = ""
    skills_detail: list[dict] = Field(default_factory=list)  # [{name, raw_name, category, requirement_level, evidence_quote}]

    @field_validator("status")
    @classmethod
    def _status(cls, v: str) -> str:
        if v not in STATUSES:
            raise ValueError(f"statut invalide : {v}")
        return v

    def to_row(self) -> list[str]:
        """Sérialise pour Google Sheets (listes en JSON validé)."""
        d = self.model_dump()
        return [_json_cell(d[c]) if isinstance(d[c], list) else
                clip_cell(d[c]) for c in SHEETS["OPPORTUNITIES"]]

    @classmethod
    def from_row(cls, header: list[str], row: list[str]) -> "Opportunity":
        raw = dict(zip(header, row))
        for k in ("academic_fields", "technical_skills", "statistical_skills",
                  "economic_financial_skills", "soft_skills", "languages", "missing_fields", "skills_detail"):
            raw[k] = json.loads(raw[k]) if raw.get(k) else []
        for k in ("experience_min", "experience_max", "extraction_confidence"):
            raw[k] = float(raw[k]) if raw.get(k) not in (None, "") else None
        for k in ("is_favorite", "is_interesting", "reviewed"):
            raw[k] = str(raw.get(k, "")).lower() == "true"
        raw = {k: (v if v != "" else None) if k in cls.model_fields and cls.model_fields[k].default is None else v
               for k, v in raw.items()}
        return cls(**{k: v for k, v in raw.items() if k in cls.model_fields})


LIST_FIELDS = {"extra_domains", "target_categories"}


class Institution(BaseModel):
    institution_id: str
    institution_name: str
    official_website: str = ""
    career_url: str = ""
    country: str = ""
    institution_type: str = ""
    active: bool = True
    source_type: str = "official_portal"
    last_collection: str = ""
    collection_frequency: str = "weekly"
    notes: str = ""
    extra_domains: list[str] = Field(default_factory=list)       # domaines officiels supplémentaires
    target_categories: list[str] = Field(default_factory=list)   # catégories d'offres à surveiller

    def to_row(self) -> list[str]:
        d = self.model_dump()
        return [json.dumps(d[c], ensure_ascii=False) if c in LIST_FIELDS else str(d[c]) for c in SHEETS["INSTITUTIONS"]]

    @classmethod
    def from_row(cls, row: list[str]) -> "Institution":
        raw = dict(zip(SHEETS["INSTITUTIONS"], row + [""] * (len(SHEETS["INSTITUTIONS"]) - len(row))))
        for k in LIST_FIELDS:
            raw[k] = json.loads(raw[k]) if raw.get(k) else []
        raw["active"] = str(raw.get("active", "true")).lower() != "false"
        return cls(**raw)
