"""Canonisation d'URL et clés de déduplication."""
import hashlib
import re
from urllib.parse import urlparse, urlunparse, parse_qsl, urlencode

TRACKING = re.compile(r"^(utm_.*|fbclid|gclid|mc_.*|ref|source|trk|sessionid)$", re.I)


def canonicalize_url(url: str) -> str:
    p = urlparse(url.strip())
    query = sorted((k, v) for k, v in parse_qsl(p.query) if not TRACKING.match(k))
    path = p.path.rstrip("/") or "/"
    return urlunparse((p.scheme.lower() or "https", p.netloc.lower(), path, "", urlencode(query), ""))


def _norm(s: str | None) -> str:
    return re.sub(r"\W+", " ", (s or "").lower()).strip()


def dedup_key(institution_id: str, title: str, location: str | None, external_id: str | None = None) -> str:
    base = f"{institution_id}|{external_id}" if external_id else f"{institution_id}|{_norm(title)}|{_norm(location)}"
    return hashlib.sha1(base.encode()).hexdigest()[:16]


def find_duplicate(candidate_url: str, candidate_key: str, existing: list[dict]) -> dict | None:
    """existing : dicts avec official_url et dedup_key. URL canonique d'abord, puis clé."""
    cu = canonicalize_url(candidate_url)
    for e in existing:
        if canonicalize_url(e["official_url"]) == cu or e.get("dedup_key") == candidate_key:
            return e
    return None
