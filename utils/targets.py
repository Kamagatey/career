"""Métiers cibles (mots-clés, insensibles à la casse) : sert à repérer « mes métiers cibles »."""
TARGET_KEYWORDS = [
    "data scientist", "machine learning", "ai engineer", "artificial intelligence", "data engineer", "mlops",
    "applied scientist", "statistician", "statistical", "quantitative", "research economist", "research analyst",
    "economist", "financial risk", "credit risk", "financial economist", "macroeconomic", "econometric",
]


def is_target(title: str | None, category: str | None = None) -> bool:
    t = f"{title or ''} {category or ''}".lower()
    return any(k in t for k in TARGET_KEYWORDS)
