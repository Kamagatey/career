"""Coûts estimés. Aucun tarif n'est codé en dur : ils viennent d'un fichier pricing.json
rempli par l'utilisateur depuis la grille officielle, avec sa date. Tarif inconnu -> coût None."""
import json
import os

PRICING_PATH = os.environ.get("PRICING_FILE", "pricing.json")
# Format : {"nom-du-modele": {"input_per_million": 0.0, "output_per_million": 0.0, "as_of": "AAAA-MM-JJ"}}


def load_pricing(path: str | None = None) -> dict:
    try:
        with open(path or PRICING_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def estimate_cost(model: str, input_tokens: int, output_tokens: int, pricing: dict | None = None) -> float | None:
    p = (pricing if pricing is not None else load_pricing()).get(model)
    if not p:
        return None
    return round(input_tokens / 1e6 * p["input_per_million"] + output_tokens / 1e6 * p["output_per_million"], 6)
