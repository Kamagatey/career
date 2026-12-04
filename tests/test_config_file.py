import pytest
from utils.config import get_settings


def test_service_account_from_file(tmp_path, monkeypatch):
    f = tmp_path / "sa.json"; f.write_text('{"a": 1}', encoding="utf-8")
    monkeypatch.delenv("GOOGLE_SERVICE_ACCOUNT_JSON", raising=False)
    monkeypatch.setenv("GOOGLE_SERVICE_ACCOUNT_FILE", str(f))
    assert get_settings().service_account_json == '{"a": 1}'


def test_missing_file_message_has_no_path_or_secret(monkeypatch):
    monkeypatch.delenv("GOOGLE_SERVICE_ACCOUNT_JSON", raising=False)
    monkeypatch.setenv("GOOGLE_SERVICE_ACCOUNT_FILE", "/nonexistent/secret-name.json")
    with pytest.raises(RuntimeError) as e:
        get_settings()
    assert "secret-name" not in str(e.value)
