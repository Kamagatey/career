"""Limites Google Sheets partagées (module sans dépendance, évite les imports circulaires)."""

MAX_CELL_CHARS = 49_000          # limite Google Sheets : 50 000 caractères par cellule


def clip_cell(value) -> str:
    """Convertit en texte et borne à la limite d'une cellule Google Sheets."""
    s = "" if value is None else str(value)
    if len(s) <= MAX_CELL_CHARS:
        return s
    return s[:MAX_CELL_CHARS - 20] + " …[tronqué]"
