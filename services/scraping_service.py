"""Récupération de pages web : poli (robots.txt, délai, User-Agent), tolérant aux erreurs.
Ne retourne jamais de contenu inventé : en cas d'échec, `error` explique pourquoi."""
from __future__ import annotations
import time
import urllib.robotparser
from dataclasses import dataclass
from urllib.parse import urlparse
import requests
from bs4 import BeautifulSoup
from utils.helpers import MAX_CHARS

USER_AGENT = "InternationalCareerIntelligence/0.1 (veille personnelle ; contact : voir README)"
MIN_TEXT_CHARS = 400  # en dessous : page probablement rendue en JavaScript


@dataclass
class FetchResult:
    url: str
    ok: bool
    status_code: int | None = None
    text: str = ""
    title: str = ""
    error: str = ""          # robots_disallowed | http_404 | timeout | js_required | ...
    gone: bool = False       # 404/410 : l'annonce n'existe plus


def html_to_text(html: str) -> tuple[str, str]:
    soup = BeautifulSoup(html, "lxml")
    title = soup.title.get_text(strip=True) if soup.title else ""
    for t in soup(["head", "script", "style", "noscript", "nav", "footer", "header", "svg", "form"]):
        t.decompose()
    text = " ".join(soup.get_text(separator=" ").split())
    return title, text[:MAX_CHARS]


class PoliteFetcher:
    def __init__(self, session: requests.Session | None = None, delay: float = 1.5, timeout: int = 20,
                 retries: int = 2, respect_robots: bool = True):
        self.s = session or requests.Session()
        self.s.headers.update({"User-Agent": USER_AGENT})
        self.delay, self.timeout, self.retries, self.respect_robots = delay, timeout, retries, respect_robots
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self._last = 0.0

    def _allowed(self, url: str) -> bool:
        if not self.respect_robots:
            return True
        p = urlparse(url)
        base = f"{p.scheme}://{p.netloc}"
        if base not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                r = self.s.get(base + "/robots.txt", timeout=self.timeout)
                if r.status_code == 200:
                    rp.parse(r.text.splitlines())
                    self._robots[base] = rp
                else:
                    self._robots[base] = None   # pas de robots.txt exploitable : autorisé
            except requests.RequestException:
                self._robots[base] = None
        rp = self._robots[base]
        return True if rp is None else rp.can_fetch(USER_AGENT, url)

    def fetch(self, url: str) -> FetchResult:
        if not self._allowed(url):
            return FetchResult(url, False, error="robots_disallowed")
        last_err = ""
        for attempt in range(self.retries + 1):
            wait = self.delay - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.time()
            try:
                r = self.s.get(url, timeout=self.timeout)
            except requests.Timeout:
                last_err = "timeout"
                continue
            except requests.RequestException as e:
                last_err = f"network_error: {type(e).__name__}"
                continue
            if r.status_code in (404, 410):
                return FetchResult(url, False, r.status_code, error=f"http_{r.status_code}", gone=True)
            if r.status_code in (429, 500, 502, 503, 504):
                last_err = f"http_{r.status_code}"
                time.sleep(2 ** attempt)
                continue
            if r.status_code != 200:
                return FetchResult(url, False, r.status_code, error=f"http_{r.status_code}")
            title, text = html_to_text(r.text)
            if len(text) < MIN_TEXT_CHARS:
                return FetchResult(url, False, 200, text=text, title=title, error="js_required")
            return FetchResult(url, True, 200, text=text, title=title)
        return FetchResult(url, False, error=last_err or "unknown_error")


class PlaywrightFetcher:
    """Optionnel (portails rendus en JavaScript). Nécessite `pip install playwright` puis
    `playwright install chromium`. Même interface que PoliteFetcher. NON TESTÉ."""
    def __init__(self, timeout_ms: int = 30000, respect_robots: bool = True):
        self.timeout_ms = timeout_ms
        self._robots_checker = PoliteFetcher(respect_robots=respect_robots)

    def fetch(self, url: str) -> FetchResult:
        if not self._robots_checker._allowed(url):
            return FetchResult(url, False, error="robots_disallowed")
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                browser = p.chromium.launch()
                page = browser.new_page(user_agent=USER_AGENT)
                resp = page.goto(url, timeout=self.timeout_ms, wait_until="networkidle")
                html, code = page.content(), resp.status if resp else None
                browser.close()
        except Exception as e:  # noqa: BLE001
            return FetchResult(url, False, error=f"playwright_error: {type(e).__name__}")
        if code in (404, 410):
            return FetchResult(url, False, code, error=f"http_{code}", gone=True)
        if code and code >= 400:   # ex. 403 : blocage par le site, pas un problème de JavaScript
            return FetchResult(url, False, code, error=f"http_{code}")
        title, text = html_to_text(html)
        if len(text) < MIN_TEXT_CHARS:
            return FetchResult(url, False, code, text=text, title=title, error="js_required")
        return FetchResult(url, True, code, text=text, title=title)


def playwright_available() -> bool:
    import importlib.util
    return importlib.util.find_spec("playwright") is not None


class HybridFetcher:
    """Téléchargement simple ; bascule automatiquement sur Playwright quand la page exige du JavaScript
    (et seulement si Playwright est installé). Un blocage (403) n'est jamais contourné."""
    def __init__(self, polite: PoliteFetcher | None = None, browser=None, browser_available=playwright_available):
        self.polite = polite or PoliteFetcher()
        self._browser = browser
        self._available = browser_available

    def fetch(self, url: str) -> FetchResult:
        r = self.polite.fetch(url)
        if r.error != "js_required":
            return r
        if not self._available():
            r.error = "js_required (Playwright non installé)"
            return r
        self._browser = self._browser or PlaywrightFetcher()
        return self._browser.fetch(url)
