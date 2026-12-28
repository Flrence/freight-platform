"""Settings parsing and validation."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from freight_platform.config import get_settings


def test_defaults_are_applied(monkeypatch: pytest.MonkeyPatch, database_url: str) -> None:
    monkeypatch.setenv("DATABASE_URL", database_url)

    settings = get_settings()

    assert settings.port == 8080
    assert settings.log_level == "info"
    assert settings.environment == "development"
    assert settings.app_version == "0.0.0-dev"
    assert str(settings.database_url) == database_url


def test_missing_database_url_is_rejected() -> None:
    with pytest.raises(ValidationError) as error:
        get_settings()

    assert [(item["loc"], item["type"]) for item in error.value.errors()] == [
        (("database_url",), "missing")
    ]


@pytest.mark.parametrize(
    ("raw", "expected"), [("1", 1), ("9000", 9000), ("65535", 65535)], ids=["min", "custom", "max"]
)
def test_port_is_parsed(
    monkeypatch: pytest.MonkeyPatch, database_url: str, raw: str, expected: int
) -> None:
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("PORT", raw)

    settings = get_settings()

    assert settings.port == expected


@pytest.mark.parametrize(
    ("name", "raw", "field", "kind"),
    [
        ("PORT", "abc", "port", "int_parsing"),
        ("PORT", "0", "port", "greater_than_equal"),
        ("PORT", "70000", "port", "less_than_equal"),
        ("LOG_LEVEL", "verbose", "log_level", "literal_error"),
        ("ENVIRONMENT", "staging", "environment", "literal_error"),
        ("DATABASE_URL", "https://example.test", "database_url", "url_scheme"),
    ],
    ids=["not-integer", "low-port", "high-port", "log-level", "environment", "dsn-scheme"],
)
def test_invalid_setting_is_rejected(
    monkeypatch: pytest.MonkeyPatch, database_url: str, name: str, raw: str, field: str, kind: str
) -> None:
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv(name, raw)

    with pytest.raises(ValidationError) as error:
        get_settings()

    assert [(item["loc"], item["type"]) for item in error.value.errors()] == [((field,), kind)]


def test_unknown_key_in_env_file_is_rejected(database_url: str) -> None:
    Path(".env").write_text(f"DATABASE_URL={database_url}\nLOG_LEVL=debug\n", encoding="utf-8")

    with pytest.raises(ValidationError) as error:
        get_settings()

    assert [(item["loc"], item["type"]) for item in error.value.errors()] == [
        (("log_levl",), "extra_forbidden")
    ]


def test_unknown_environment_variable_is_ignored(
    monkeypatch: pytest.MonkeyPatch, database_url: str
) -> None:
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("LOG_LEVL", "debug")

    settings = get_settings()

    assert settings.log_level == "info"


def test_environment_overrides_env_file(monkeypatch: pytest.MonkeyPatch, database_url: str) -> None:
    Path(".env").write_text(f"DATABASE_URL={database_url}\nPORT=8081\n", encoding="utf-8")
    monkeypatch.setenv("PORT", "9000")

    settings = get_settings()

    assert settings.port == 9000
    assert str(settings.database_url) == database_url
