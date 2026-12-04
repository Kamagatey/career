"""Backends de stockage tabulaire : InMemoryBackend (tests) et GSheetsBackend (production).

Interface commune : ensure_tab, read_all, append_rows, update_row, update_rows, replace_all.
Les index de lignes sont relatifs aux données : 0 = première ligne sous l'en-tête.

GSheetsBackend : feuilles mises en cache, nouvelles tentatives avec backoff exponentiel sur les
erreurs transitoires (429/5xx), écriture toujours en RAW (aucune interprétation de formule),
écritures groupées (batch), vérification de l'en-tête, messages d'erreur de configuration explicites.
"""
from __future__ import annotations
import json
import logging
import time
from typing import Callable, Protocol
from database.limits import MAX_CELL_CHARS, clip_cell  # noqa: F401
from database.schemas import SHEETS

log = logging.getLogger("ici")

RETRY_STATUS = {429, 500, 502, 503, 504}
MAX_ATTEMPTS = 6
BASE_DELAY = 2.0                 # secondes ; doublé à chaque tentative (2, 4, 8, 16, 32)


class SheetsConfigError(RuntimeError):
    """Problème de configuration Google Sheets (message sans aucun secret)."""


class SchemaMismatchError(RuntimeError):
    """L'en-tête d'un onglet existant ne correspond pas au schéma attendu."""


class Backend(Protocol):
    def ensure_tab(self, name: str, header: list[str]) -> None: ...
    def read_all(self, name: str) -> list[list[str]]: ...          # lignes de données, sans l'en-tête
    def append_rows(self, name: str, rows: list[list[str]]) -> None: ...
    def update_row(self, name: str, index: int, row: list[str]) -> None: ...  # index 0 = 1re ligne de données
    def update_rows(self, name: str, updates: dict[int, list[str]]) -> None: ...  # {index: ligne}, en un appel
    def replace_all(self, name: str, rows: list[list[str]]) -> None: ...      # remplace toutes les lignes de données


def is_blank_row(row: list[str]) -> bool:
    return not any(str(c).strip() for c in row)


class InMemoryBackend:
    def __init__(self):
        self.tabs: dict[str, dict] = {}

    def ensure_tab(self, name, header):
        self.tabs.setdefault(name, {"header": header, "rows": []})

    def read_all(self, name):
        return [r[:] for r in self.tabs[name]["rows"]]

    def append_rows(self, name, rows):
        self.tabs[name]["rows"].extend(r[:] for r in rows)

    def update_row(self, name, index, row):
        self.tabs[name]["rows"][index] = row[:]

    def update_rows(self, name, updates):
        for index, row in updates.items():
            self.update_row(name, index, row)

    def replace_all(self, name, rows):
        self.tabs[name]["rows"] = [r[:] for r in rows]


def _col_letter(n: int) -> str:
    """1 -> A, 27 -> AA."""
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _status_code(exc: Exception):
    resp = getattr(exc, "response", None)
    return getattr(resp, "status_code", None)


class GSheetsBackend:
    """Accès réel via gspread. Les identifiants viennent de la config, jamais du code.

    `book` et `sleep` sont injectables pour les tests (aucun appel réseau)."""

    def __init__(self, sheet_id: str = "", service_account_json: str = "", *, book=None,
                 sleep: Callable[[float], None] = time.sleep):
        self._sleep = sleep
        self._ws_cache: dict = {}
        self._headers_ok: set[str] = set()
        if book is not None:
            self._book = book
            return
        self._book = self._open(sheet_id, service_account_json)

    # ---- connexion -------------------------------------------------------------------------
    @staticmethod
    def _open(sheet_id: str, service_account_json: str):
        import gspread
        from google.oauth2.service_account import Credentials
        if not sheet_id or not service_account_json:
            raise SheetsConfigError("GOOGLE_SHEETS_ID et GOOGLE_SERVICE_ACCOUNT_JSON sont requis.")
        try:
            # strict=False : tolère les vrais retours à la ligne dans la clé privée (python-dotenv
            # convertit les "\n" des valeurs entre guillemets doubles).
            info = json.loads(service_account_json.strip(), strict=False)
        except json.JSONDecodeError:
            raise SheetsConfigError("GOOGLE_SERVICE_ACCOUNT_JSON n'est pas un JSON valide "
                                    "(le coller en entier, sur une seule ligne).") from None
        try:
            creds = Credentials.from_service_account_info(
                info, scopes=["https://www.googleapis.com/auth/spreadsheets"])
        except (ValueError, KeyError):
            raise SheetsConfigError("GOOGLE_SERVICE_ACCOUNT_JSON ne ressemble pas à une clé de compte "
                                    "de service Google (champs manquants).") from None
        email = info.get("client_email", "le compte de service")
        try:
            return gspread.authorize(creds).open_by_key(sheet_id.strip())
        except gspread.SpreadsheetNotFound:
            raise SheetsConfigError(f"Spreadsheet introuvable : vérifier GOOGLE_SHEETS_ID et le partager "
                                    f"avec {email} (rôle Éditeur).") from None
        except gspread.exceptions.APIError as e:
            code = _status_code(e)
            if code == 403:
                raise SheetsConfigError(f"Accès refusé : partager le Sheet avec {email} (rôle Éditeur) "
                                        "et activer l'API Google Sheets du projet.") from None
            if code == 404:
                raise SheetsConfigError("Spreadsheet introuvable : GOOGLE_SHEETS_ID incorrect.") from None
            raise

    # ---- utilitaires -----------------------------------------------------------------------
    def _call(self, fn, *args, **kwargs):
        """Exécute un appel API ; réessaie avec backoff exponentiel sur 429/5xx."""
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                return fn(*args, **kwargs)
            except Exception as e:  # noqa: BLE001
                code = _status_code(e)
                if code not in RETRY_STATUS or attempt == MAX_ATTEMPTS:
                    raise
                delay = BASE_DELAY * 2 ** (attempt - 1)
                log.warning("Google Sheets : erreur %s, nouvelle tentative %d/%d dans %.0f s",
                            code, attempt, MAX_ATTEMPTS - 1, delay)
                self._sleep(delay)

    def _ws(self, name: str):
        if name not in self._ws_cache:
            self._ws_cache[name] = self._call(self._book.worksheet, name)
        return self._ws_cache[name]

    @staticmethod
    def _clean(rows: list[list]) -> list[list[str]]:
        return [[clip_cell(c) for c in r] for r in rows]

    # ---- interface Backend -----------------------------------------------------------------
    def ensure_tab(self, name, header):
        if name in self._headers_ok:
            return
        try:
            ws = self._ws(name)
        except Exception as e:  # noqa: BLE001
            if type(e).__name__ != "WorksheetNotFound":
                raise
            ws = self._call(self._book.add_worksheet, title=name, rows=1000, cols=len(header))
            self._call(ws.update, range_name="A1", values=[header], value_input_option="RAW")
            self._call(ws.freeze, rows=1)
            self._ws_cache[name] = ws
            self._headers_ok.add(name)
            return
        existing = [h.strip() for h in self._call(ws.row_values, 1)]
        while existing and not existing[-1]:
            existing.pop()
        if existing[:len(header)] != header[:len(existing)]:
            raise SchemaMismatchError(
                f"Onglet {name} : l'en-tête ne correspond pas au schéma attendu "
                f"(colonnes réordonnées ou renommées). Corriger la ligne 1 ou renommer l'onglet.")
        if len(existing) < len(header):   # colonnes ajoutées par une nouvelle version : on complète à droite
            missing = header[len(existing):]
            log.warning("Onglet %s : ajout des colonnes manquantes %s", name, missing)
            if ws.col_count < len(header):
                self._call(ws.resize, cols=len(header))
            self._call(ws.update, range_name=f"{_col_letter(len(existing) + 1)}1",
                       values=[missing], value_input_option="RAW")
        self._headers_ok.add(name)

    def read_all(self, name):
        return self._call(self._ws(name).get_all_values)[1:]

    def append_rows(self, name, rows):
        if rows:
            self._call(self._ws(name).append_rows, self._clean(rows), value_input_option="RAW")

    def update_row(self, name, index, row):
        self.update_rows(name, {index: row})

    def update_rows(self, name, updates):
        if not updates:
            return
        data = [{"range": f"A{i + 2}", "values": self._clean([row])} for i, row in sorted(updates.items())]
        self._call(self._ws(name).batch_update, data, value_input_option="RAW")

    def replace_all(self, name, rows):
        # Écrire d'abord, effacer le reliquat ensuite : un échec en cours de route ne vide jamais l'onglet.
        ws = self._ws(name)
        old_n = len(self._call(ws.get_all_values))
        self._call(ws.update, range_name="A1", values=[SHEETS[name]] + self._clean(rows),
                   value_input_option="RAW")
        new_n = len(rows) + 1
        if old_n > new_n:
            self._call(ws.batch_clear, [f"A{new_n + 1}:{_col_letter(len(SHEETS[name]))}{old_n}"])


def init_all_tabs(backend: Backend) -> None:
    for name, header in SHEETS.items():
        backend.ensure_tab(name, header)
