"""Configuration centralisée : variables d'environnement ou secrets Streamlit.
Aucun modèle OpenAI n'est codé en dur."""
import os
from dataclasses import dataclass

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:  # pragma: no cover
    pass


def _get(name: str, default: str = "") -> str:
    if name in os.environ:
        return os.environ[name]
    try:
        import streamlit as st
        return str(st.secrets.get(name, default))
    except Exception:
        return default


@dataclass(frozen=True)
class Settings:
    openai_api_key: str
    openai_model: str
    openai_model_analysis: str
    sheets_id: str
    service_account_json: str
    ai_enabled: bool


def _service_account_json() -> str:
    """JSON du compte de service : variable GOOGLE_SERVICE_ACCOUNT_JSON, sinon fichier pointé par
    GOOGLE_SERVICE_ACCOUNT_FILE (chemin local, à garder hors du dépôt). Le contenu n'est jamais loggé."""
    raw = _get("GOOGLE_SERVICE_ACCOUNT_JSON")
    path = _get("GOOGLE_SERVICE_ACCOUNT_FILE")
    if raw or not path:
        return raw
    try:
        with open(os.path.expanduser(path), encoding="utf-8") as f:
            return f.read()
    except OSError as e:
        raise RuntimeError(f"GOOGLE_SERVICE_ACCOUNT_FILE illisible ({type(e).__name__}) : vérifier le chemin "
                           "et les droits.") from None


def get_settings() -> Settings:
    model = _get("OPENAI_MODEL")
    return Settings(
        openai_api_key=_get("OPENAI_API_KEY"),
        openai_model=model,
        openai_model_analysis=_get("OPENAI_MODEL_ANALYSIS", model),
        sheets_id=_get("GOOGLE_SHEETS_ID"),
        service_account_json=_service_account_json(),
        ai_enabled=_get("AI_ENABLED", "true").lower() == "true",
    )
