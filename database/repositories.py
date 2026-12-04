"""Accès métier aux données. Indépendant de Streamlit et du backend de stockage.
OpportunityRepository garde un cache en mémoire (une seule lecture par exécution) ;
appeler refresh() pour relire le Sheet (ex. à chaque rerun Streamlit)."""
from __future__ import annotations
from database.google_sheets import Backend, is_blank_row
from database.schemas import Opportunity, Institution, SHEETS
from utils.deduplication import canonicalize_url, dedup_key
from utils.helpers import now_iso, text_hash

TAB = "OPPORTUNITIES"
HEADER = SHEETS[TAB]


def read_rows(backend: Backend, tab: str) -> tuple[list[list[str]], list[int]]:
    """Lignes non vides complétées à la largeur du schéma + leur position réelle dans l'onglet.
    Les lignes vidées à la main sont ignorées sans décaler les écritures suivantes."""
    width = len(SHEETS[tab])
    rows, pos = [], []
    for i, r in enumerate(backend.read_all(tab)):
        if not is_blank_row(r):
            rows.append(list(r) + [""] * (width - len(r)))
            pos.append(i)
    return rows, pos


def make_id(opp: Opportunity) -> str:
    return "opp_" + dedup_key(opp.institution_id, opp.job_title, opp.city or opp.country)


class OpportunityRepository:
    def __init__(self, backend: Backend):
        self.b = backend
        backend.ensure_tab(TAB, HEADER)
        self._cache: list[Opportunity] | None = None
        self._pos: list[int] = []       # position réelle (dans l'onglet) de chaque offre du cache
        self._n_rows = 0                # nombre de lignes de données dans l'onglet

    def refresh(self) -> None:
        self._cache = None

    def all(self) -> list[Opportunity]:
        if self._cache is None:
            rows, self._pos = read_rows(self.b, TAB)
            self._n_rows = (self._pos[-1] + 1) if self._pos else 0
            self._cache = [Opportunity.from_row(HEADER, r) for r in rows]
        return list(self._cache)

    def _write(self, idx: int, opp: Opportunity) -> None:
        self.b.update_row(TAB, self._pos[idx], opp.to_row())
        self._cache[idx] = opp

    def find_by_url(self, url: str) -> Opportunity | None:
        cu = canonicalize_url(url)
        return next((o for o in self.all() if canonicalize_url(o.official_url) == cu), None)

    def _find(self, opp: Opportunity) -> int | None:
        url, oid = canonicalize_url(opp.official_url), make_id(opp)
        for i, o in enumerate(self.all()):
            if canonicalize_url(o.official_url) == url or o.opportunity_id == oid:
                return i
        return None

    def upsert(self, opp: Opportunity) -> str:
        """Retourne 'new' ou 'updated'. Ne supprime jamais ; conserve collection_date et marqueurs utilisateur."""
        opp = opp.model_copy(update={"official_url": canonicalize_url(opp.official_url)})
        opp.opportunity_id = opp.opportunity_id or make_id(opp)
        opp.last_checked = now_iso()
        opp.content_hash = opp.content_hash or text_hash(opp.description)
        idx = self._find(opp)
        if idx is None:
            opp.collection_date = opp.collection_date or now_iso()
            self.all()
            self.b.append_rows(TAB, [opp.to_row()])
            self._cache.append(opp)
            self._pos.append(self._n_rows)
            self._n_rows += 1
            return "new"
        old = self.all()[idx]
        merged = opp.model_copy(update={
            "opportunity_id": old.opportunity_id, "collection_date": old.collection_date,
            "is_favorite": old.is_favorite, "is_interesting": old.is_interesting, "reviewed": old.reviewed})
        self._write(idx, merged)
        return "updated"

    def touch(self, opp: Opportunity, **changes) -> None:
        """Met à jour last_checked (+ champs donnés) sans réanalyse."""
        idx = self._find(opp)
        if idx is None:
            return
        new = self.all()[idx].model_copy(update={"last_checked": now_iso(), **changes})
        self._write(idx, new)

    def set_flags(self, opportunity_id: str, **flags) -> bool:
        """flags : is_favorite / is_interesting / reviewed (bool).
        Relit l'onglet avant d'écrire : évite d'écraser une ligne déplacée ou modifiée entre-temps."""
        self.refresh()
        for i, o in enumerate(self.all()):
            if o.opportunity_id == opportunity_id:
                new = o.model_copy(update={k: bool(v) for k, v in flags.items()
                                           if k in ("is_favorite", "is_interesting", "reviewed")})
                self._write(i, new)
                return True
        return False

    def mark_expired_if_past(self, today: str) -> int:
        updates: dict[int, Opportunity] = {}
        for i, o in enumerate(self.all()):
            if o.status == "open" and o.application_deadline and o.application_deadline < today:
                updates[i] = o.model_copy(update={"status": "expired"})
        if updates:   # un seul appel d'écriture pour toutes les offres échues
            self.b.update_rows(TAB, {self._pos[i]: o.to_row() for i, o in updates.items()})
            for i, o in updates.items():
                self._cache[i] = o
        return len(updates)


class InstitutionRepository:
    TAB = "INSTITUTIONS"

    def __init__(self, backend: Backend):
        self.b = backend
        backend.ensure_tab(self.TAB, SHEETS[self.TAB])

    def _read(self) -> list[tuple[int, Institution]]:
        rows, pos = read_rows(self.b, self.TAB)
        return [(p, Institution.from_row(r)) for p, r in zip(pos, rows)]

    def all(self) -> list[Institution]:
        return [i for _, i in self._read()]

    def active(self) -> list[Institution]:
        return [i for i in self.all() if i.active]

    def upsert(self, inst: Institution) -> str:
        for idx, i in self._read():
            if i.institution_id == inst.institution_id:
                self.b.update_row(self.TAB, idx, inst.to_row())
                return "updated"
        self.b.append_rows(self.TAB, [inst.to_row()])
        return "new"

    LEGACY_CAREER_URLS = {"imf": "https://www.imf.org/en/about/recruitment/apply-now"}

    def _migrate_legacy(self, defaults: list[Institution]) -> None:
        """Remplace une ancienne valeur par défaut (non modifiée par l'utilisateur) par la valeur corrigée."""
        new = {d.institution_id: d for d in defaults}
        for idx, i in self._read():
            old = self.LEGACY_CAREER_URLS.get(i.institution_id)
            if old and i.career_url == old and not i.extra_domains and i.institution_id in new:
                fix = i.model_copy(update={"career_url": new[i.institution_id].career_url,
                                           "extra_domains": new[i.institution_id].extra_domains,
                                           "notes": new[i.institution_id].notes})
                self.b.update_row(self.TAB, idx, fix.to_row())

    def seed_missing(self, defaults: list[Institution]) -> int:
        self._migrate_legacy(defaults)
        have = {i.institution_id for i in self.all()}
        new = [d for d in defaults if d.institution_id not in have]
        if new:
            self.b.append_rows(self.TAB, [d.to_row() for d in new])
        return len(new)

    def set_last_collection(self, institution_id: str, when: str) -> None:
        for idx, i in self._read():
            if i.institution_id == institution_id:
                self.b.update_row(self.TAB, idx, i.model_copy(update={"last_collection": when}).to_row())


class LogRepository:
    def __init__(self, backend: Backend):
        self.b = backend
        backend.ensure_tab("SCRAPING_LOGS", SHEETS["SCRAPING_LOGS"])

    def add(self, row: dict) -> None:
        self.b.append_rows("SCRAPING_LOGS", [[str(row.get(c, "")) for c in SHEETS["SCRAPING_LOGS"]]])


class UsageRepository:
    def __init__(self, backend: Backend):
        self.b = backend
        backend.ensure_tab("AI_USAGE", SHEETS["AI_USAGE"])

    def add_row(self, row: list[str]) -> None:
        self.b.append_rows("AI_USAGE", [row])


class PricingRepository:
    """Tarifs saisis par l'utilisateur dans l'onglet PRICING (depuis la grille officielle)."""
    def __init__(self, backend: Backend):
        self.b = backend
        backend.ensure_tab("PRICING", SHEETS["PRICING"])

    def load(self) -> dict:
        out = {}
        for r in self.b.read_all("PRICING"):
            r = r + [""] * 5
            try:
                out[r[0]] = {"input_per_million": float(r[1]), "output_per_million": float(r[2]), "as_of": r[3]}
            except ValueError:
                continue
        return out


class TableRepository:
    """Onglet simple (SKILLS, MY_SKILLS, TRAINING, ANALYSIS) : lignes <-> dictionnaires de chaînes."""
    def __init__(self, backend: Backend, tab: str):
        self.b, self.tab, self.header = backend, tab, SHEETS[tab]
        backend.ensure_tab(tab, self.header)

    def all(self) -> list[dict]:
        return [dict(zip(self.header, r)) for r in read_rows(self.b, self.tab)[0]]

    def _row(self, d: dict) -> list[str]:
        return ["" if d.get(c) is None else str(d.get(c, "")) for c in self.header]

    def append(self, d: dict) -> None:
        self.b.append_rows(self.tab, [self._row(d)])

    def replace_all(self, dicts: list[dict]) -> None:
        self.b.replace_all(self.tab, [self._row(d) for d in dicts])
