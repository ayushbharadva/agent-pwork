import pytest

from app.sarvam import get_api_key


def test_missing_key_gives_a_clear_error(monkeypatch):
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="SARVAM_API_KEY is missing"):
        get_api_key()


def test_key_is_read_from_the_environment(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "test-key")
    assert get_api_key() == "test-key"
