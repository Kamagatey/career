"""Service OpenAI (API Responses). Client injectable pour les tests.
Modèle toujours issu de la configuration. Chaque appel est tracé dans AI_USAGE."""
from __future__ import annotations
import time
from datetime import datetime, timezone
from typing import Any, Callable, Type, TypeVar
from pydantic import BaseModel
from utils.config import Settings
from utils.pricing import estimate_cost

T = TypeVar("T", bound=BaseModel)


class AIDisabledError(RuntimeError):
    pass


def _get(obj: Any, key: str, default=None):
    """Lecture tolérante objet/dict (les SDK renvoient des objets, les tests des dicts)."""
    return obj.get(key, default) if isinstance(obj, dict) else getattr(obj, key, default)


class OpenAIService:
    def __init__(self, settings: Settings, client=None, usage_logger: Callable[[list[str]], None] | None = None,
                 max_retries: int = 3, pricing: dict | None = None):
        self.settings = settings
        self._client = client
        self.usage_logger = usage_logger
        self.max_retries = max_retries
        self.pricing = pricing
        self.calls = 0

    @property
    def client(self):
        if self._client is None:
            from openai import OpenAI
            self._client = OpenAI(api_key=self.settings.openai_api_key)
        return self._client

    def _check(self, model: str | None) -> str:
        if not self.settings.ai_enabled:
            raise AIDisabledError("Opérations IA désactivées (AI_ENABLED=false).")
        model = model or self.settings.openai_model
        if not model:
            raise ValueError("Aucun modèle configuré : définir OPENAI_MODEL.")
        return model

    def _with_retry(self, fn: Callable[[], Any]):
        last: Exception | None = None
        for attempt in range(self.max_retries):
            try:
                return fn()
            except Exception as e:  # noqa: BLE001
                last = e
                if attempt < self.max_retries - 1:
                    time.sleep(min(2 ** attempt, 8))
        raise RuntimeError(f"Échec de l'appel OpenAI après {self.max_retries} essais : {last}")

    def parse(self, schema: Type[T], system: str, user: str, purpose: str, model: str | None = None) -> T:
        """Appel structuré validé par Pydantic."""
        model = self._check(model)

        def call():
            resp = self.client.responses.parse(
                model=model,
                input=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                text_format=schema)
            if resp.output_parsed is None:
                raise ValueError("Réponse vide ou refusée par le modèle.")
            return resp
        resp = self._with_retry(call)
        self.calls += 1
        self._log(model, purpose, resp)
        return resp.output_parsed

    def search_web(self, query: str, allowed_domains: list[str], purpose: str = "web_search",
                   model: str | None = None) -> list[dict]:
        """Recherche web restreinte à des domaines officiels (outil `web_search`, API Responses).
        Retourne [{'url', 'title'}] dédoublonné, issu des sources consultées et des citations."""
        model = self._check(model)

        def call():
            return self.client.responses.create(
                model=model, input=query,
                tools=[{"type": "web_search", "filters": {"allowed_domains": allowed_domains}}],
                include=["web_search_call.action.sources"])
        resp = self._with_retry(call)
        self.calls += 1
        self._log(model, purpose, resp)
        found: dict[str, str] = {}
        for item in _get(resp, "output", []) or []:
            t = _get(item, "type")
            if t == "web_search_call":
                for s in _get(_get(item, "action"), "sources", []) or []:
                    u = _get(s, "url")
                    if u:
                        found.setdefault(u, "")
            elif t == "message":
                for c in _get(item, "content", []) or []:
                    for a in _get(c, "annotations", []) or []:
                        if _get(a, "type") == "url_citation" and _get(a, "url"):
                            found[_get(a, "url")] = _get(a, "title", "") or found.get(_get(a, "url"), "")
        return [{"url": u, "title": t} for u, t in found.items()]

    def _log(self, model: str, purpose: str, resp) -> None:
        if not self.usage_logger:
            return
        u = _get(resp, "usage")
        tin, tout = _get(u, "input_tokens"), _get(u, "output_tokens")
        cost = estimate_cost(model, tin, tout, self.pricing) if tin is not None and tout is not None else None
        self.usage_logger([datetime.now(timezone.utc).isoformat(timespec="seconds"), model, purpose,
                           "" if tin is None else str(tin), "" if tout is None else str(tout),
                           "" if cost is None else str(cost), "tarif inconnu" if cost is None else ""])
