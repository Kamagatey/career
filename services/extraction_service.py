"""Extraction d'une annonce -> Opportunity. Le modèle propose, Python vérifie les preuves."""
from __future__ import annotations
import re
from typing import Literal, Optional
from pydantic import BaseModel
from agents.prompts import EXTRACTION_SYSTEM
from database.schemas import Opportunity
from services.openai_service import OpenAIService
from services.skills_service import normalize_skill

Category = Literal["technical", "statistical", "economic_financial", "soft"]
Level = Literal["required", "preferred", "mentioned"]


# Schéma envoyé au modèle : tous les champs requis, valeurs absentes = null (exigence du mode strict).
class SkillItem(BaseModel):
    name: str
    category: Category
    requirement_level: Level
    evidence_quote: str


class ExtractedJob(BaseModel):
    job_category: Optional[str]
    country: Optional[str]
    city: Optional[str]
    contract_type: Optional[str]
    experience_min: Optional[float]
    experience_max: Optional[float]
    education_required: Optional[str]
    academic_fields: list[str]
    languages: list[str]
    english_level: Optional[str]
    publication_date: Optional[str]
    application_deadline: Optional[str]
    salary: Optional[str]
    skills: list[SkillItem]
    confidence: float


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def verify_skills(skills: list[SkillItem], text: str) -> tuple[list[SkillItem], list[str]]:
    """Garde uniquement les compétences dont la citation figure réellement dans l'annonce."""
    body, kept, rejected = _norm(text), [], []
    for s in skills:
        ok = bool(s.evidence_quote) and _norm(s.evidence_quote) in body
        (kept if ok else rejected).append(s)
    return kept, [s.name for s in rejected]


def extract_opportunity(svc: OpenAIService, *, institution_id: str, institution_name: str, job_title: str,
                        official_url: str, text: str, source_url: str | None = None) -> Opportunity:
    ex = svc.parse(ExtractedJob, EXTRACTION_SYSTEM, f"Titre : {job_title}\n\n{text}", purpose="extraction")
    kept, rejected = verify_skills(ex.skills, text)
    by = lambda c: sorted({normalize_skill(s.name) for s in kept if s.category == c})  # noqa: E731
    detail = [{"name": normalize_skill(s.name), "raw_name": s.name, "category": s.category,
               "requirement_level": s.requirement_level, "evidence_quote": s.evidence_quote} for s in kept]
    fields = ["job_category", "country", "city", "contract_type", "experience_min", "education_required",
              "publication_date", "application_deadline", "salary", "english_level"]
    missing = [f for f in fields if getattr(ex, f) in (None, "")]
    notes = f"Compétences rejetées faute de preuve dans le texte : {rejected}" if rejected else ""
    return Opportunity(
        institution_id=institution_id, institution_name=institution_name, job_title=job_title,
        official_url=official_url, source_url=source_url, description=text,
        job_category=ex.job_category, country=ex.country, city=ex.city, contract_type=ex.contract_type,
        experience_min=ex.experience_min, experience_max=ex.experience_max,
        education_required=ex.education_required, academic_fields=ex.academic_fields,
        technical_skills=by("technical"), statistical_skills=by("statistical"),
        economic_financial_skills=by("economic_financial"), soft_skills=by("soft"),
        languages=ex.languages, english_level=ex.english_level, publication_date=ex.publication_date,
        application_deadline=ex.application_deadline, salary=ex.salary, status="unknown",
        skills_detail=detail, extraction_confidence=max(0.0, min(1.0, ex.confidence)), extraction_notes=notes, missing_fields=missing)
