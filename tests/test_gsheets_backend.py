"""GSheetsBackend testé avec un faux classeur (aucun réseau, aucun identifiant)."""
import pytest
from database.google_sheets import GSheetsBackend, SchemaMismatchError, init_all_tabs, MAX_CELL_CHARS
from database.repositories import OpportunityRepository
from database.schemas import SHEETS, Opportunity


class WorksheetNotFound(Exception):
    pass


class _Resp:
    def __init__(self, code): self.status_code = code


class ApiError(Exception):
    def __init__(self, code): self.response = _Resp(code)


class FakeWS:
    def __init__(self, book, header):
        self.book, self.grid = book, [list(header)]
        self.col_count = len(header)

    def _tick(self):
        self.book.calls += 1
        if self.book.fail_next:
            self.book.fail_next -= 1
            raise ApiError(self.book.fail_code)

    def row_values(self, n): self._tick(); return list(self.grid[n - 1]) if len(self.grid) >= n else []
    def get_all_values(self): self._tick(); return [r[:] for r in self.grid]
    def resize(self, cols): self.col_count = cols
    def freeze(self, rows): self.book.frozen = rows
    def append_rows(self, rows, value_input_option): self._tick(); self.book.options.append(value_input_option); self.grid += [r[:] for r in rows]

    def _put(self, a1, values):
        col = ord(a1[0]) - 65; row = int(a1[1:]) - 1
        for k, vals in enumerate(values):
            while len(self.grid) <= row + k: self.grid.append([])
            line = self.grid[row + k]
            line += [""] * (col + len(vals) - len(line))
            line[col:col + len(vals)] = vals

    def update(self, range_name, values, value_input_option): self._tick(); self.book.options.append(value_input_option); self._put(range_name, values)

    def batch_update(self, data, value_input_option):
        self._tick(); self.book.options.append(value_input_option)
        self.book.batches += 1
        for d in data: self._put(d["range"], d["values"])

    def batch_clear(self, ranges): self._tick(); self.grid = self.grid[:1]
    def clear(self): self._tick(); self.grid = []


class FakeBook:
    def __init__(self):
        self.sheets, self.calls, self.fail_next, self.fail_code = {}, 0, 0, 429
        self.options, self.batches, self.frozen = [], 0, None

    def worksheet(self, name):
        self.calls += 1
        if name not in self.sheets: raise WorksheetNotFound(name)
        return self.sheets[name]

    def add_worksheet(self, title, rows, cols):
        self.sheets[title] = FakeWS(self, [""] * cols); self.sheets[title].grid = [[]]; return self.sheets[title]


def backend(book=None):
    book = book or FakeBook(); sleeps = []
    return GSheetsBackend(book=book, sleep=sleeps.append), book, sleeps


def test_creates_tabs_with_header_and_freeze():
    b, book, _ = backend(); init_all_tabs(b)
    assert book.sheets["OPPORTUNITIES"].grid[0] == SHEETS["OPPORTUNITIES"] and book.frozen == 1


def test_retry_with_backoff_then_success():
    b, book, sleeps = backend(); b.ensure_tab("PRICING", SHEETS["PRICING"])
    book.fail_next = 2
    assert b.read_all("PRICING") == [] and sleeps == [2.0, 4.0]


def test_retry_gives_up_and_non_retryable_raises_immediately():
    b, book, sleeps = backend(); b.ensure_tab("PRICING", SHEETS["PRICING"])
    book.fail_next, book.fail_code = 99, 429
    with pytest.raises(ApiError): b.read_all("PRICING")
    assert len(sleeps) == 5
    sleeps.clear(); book.fail_next, book.fail_code = 1, 403
    with pytest.raises(ApiError): b.read_all("PRICING")
    assert sleeps == []


def test_missing_columns_are_appended_and_mismatch_rejected():
    book = FakeBook(); ws = FakeWS(book, SHEETS["PRICING"][:3]); book.sheets["PRICING"] = ws
    b, _, _ = backend(book); b.ensure_tab("PRICING", SHEETS["PRICING"])
    assert ws.grid[0] == SHEETS["PRICING"]
    book2 = FakeBook(); book2.sheets["PRICING"] = FakeWS(book2, ["model", "x", "y"])
    with pytest.raises(SchemaMismatchError): backend(book2)[0].ensure_tab("PRICING", SHEETS["PRICING"])


def test_worksheet_is_cached_and_writes_are_raw_and_batched():
    b, book, _ = backend(); b.ensure_tab("PRICING", SHEETS["PRICING"])
    b.append_rows("PRICING", [["=SUM(1)", "1", "2", "2026-01-01", "u"]])
    before = book.calls
    b.read_all("PRICING"); b.read_all("PRICING")
    assert book.calls - before == 2                       # pas de rappel de worksheet() à chaque lecture
    b.update_rows("PRICING", {0: ["a"] * 5})
    assert set(book.options) == {"RAW"}


def test_cells_are_clipped():
    b, book, _ = backend(); b.ensure_tab("PRICING", SHEETS["PRICING"])
    b.append_rows("PRICING", [["x" * 80_000, "", "", "", ""]])
    assert len(book.sheets["PRICING"].grid[1][0]) <= MAX_CELL_CHARS


def test_opportunity_json_cell_stays_valid_json_when_too_long():
    o = Opportunity(institution_id="x", institution_name="x", job_title="t", official_url="https://x.org/1",
                    description="d" * 60_000, skills_detail=[{"name": "n" * 1000} for _ in range(100)])
    row = o.to_row()
    assert all(len(c) <= MAX_CELL_CHARS for c in row)
    Opportunity.from_row(SHEETS["OPPORTUNITIES"], row)    # le JSON reste relisible


def test_repository_batches_expiry_and_skips_blank_rows():
    b, book, _ = backend(); init_all_tabs(b)
    repo = OpportunityRepository(b)
    for i in range(3):
        repo.upsert(Opportunity(institution_id="x", institution_name="x", job_title=f"t{i}",
                                official_url=f"https://x.org/{i}", description="d" * 250,
                                status="open", application_deadline="2020-01-01"))
    book.sheets["OPPORTUNITIES"].grid.insert(2, [""] * 3)  # ligne vidée à la main entre les offres 0 et 1
    repo.refresh(); book.batches = 0
    assert len(repo.all()) == 3 and repo.mark_expired_if_past("2026-01-01") == 3 and book.batches == 1
    repo.refresh()
    assert all(o.status == "expired" for o in repo.all()) and len(repo.all()) == 3
    assert repo.set_flags(repo.all()[2].opportunity_id, is_favorite=True)
    repo.refresh(); assert repo.all()[2].is_favorite and not repo.all()[0].is_favorite


def test_service_account_json_tolerates_real_newlines_in_private_key(monkeypatch):
    import json, sys, types
    captured = {}
    creds_mod = types.ModuleType("google.oauth2.service_account")
    class Credentials:
        @staticmethod
        def from_service_account_info(info, scopes): captured["info"] = info; return object()
    creds_mod.Credentials = Credentials
    fake_gspread = types.ModuleType("gspread")
    class SpreadsheetNotFound(Exception): pass
    fake_gspread.SpreadsheetNotFound = SpreadsheetNotFound
    fake_gspread.exceptions = types.SimpleNamespace(APIError=Exception)
    fake_gspread.authorize = lambda c: types.SimpleNamespace(open_by_key=lambda k: "book")
    for name, mod in (("gspread", fake_gspread), ("google", types.ModuleType("google")),
                      ("google.oauth2", types.ModuleType("google.oauth2")),
                      ("google.oauth2.service_account", creds_mod)):
        monkeypatch.setitem(sys.modules, name, mod)
    raw = '{"client_email": "a@b.c", "private_key": "-----BEGIN-----\nXYZ\n-----END-----\n"}'  # \n réels
    with pytest.raises(json.JSONDecodeError): json.loads(raw)
    assert GSheetsBackend("id", raw)._book == "book"
    assert "\n" in captured["info"]["private_key"]
