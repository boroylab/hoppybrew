"""A setting says so when it cannot be read, with its name and an example."""

import asyncio
import logging

import pytest

import main
from config import Settings

#: Setting, attribute, and what it is when nobody sets it.
FLAGS = [
    ("AUTH_ENABLED", "AUTH_ENABLED", True),
    ("LOGIN_THROTTLE_ENABLED", "LOGIN_THROTTLE_ENABLED", True),
    ("RATE_LIMIT_ENABLED", "RATE_LIMIT_ENABLED", True),
    ("CORS_ALLOW_CREDENTIALS", "CORS_ALLOW_CREDENTIALS", True),
    ("PRODUCTION", "PRODUCTION", False),
    ("HOPPYBREW_ADMIN_RESET", "ADMIN_RESET", False),
    ("HOPPYBREW_SETUP_PAGE", "SETUP_PAGE", False),
    ("HOPPYBREW_HOME_ASSISTANT", "HOME_ASSISTANT_ENABLED", False),
    ("AUTO_TRANSLATE_DESCRIPTIONS", "AUTO_TRANSLATE_DESCRIPTIONS", False),
    ("REDIS_ENABLED", "REDIS_ENABLED", False),
]


@pytest.mark.parametrize("name, attribute, default", FLAGS)
def test_a_yes_no_setting_reads_the_usual_words(monkeypatch, name, attribute, default):
    monkeypatch.delenv(name, raising=False)
    assert getattr(Settings(), attribute) is default
    for value in ("", "  "):
        monkeypatch.setenv(name, value)
        assert getattr(Settings(), attribute) is default, repr(value)
    for value in ("true", "True", "yes", "YES", "on", "1", " true ", "y"):
        monkeypatch.setenv(name, value)
        assert getattr(Settings(), attribute) is True, repr(value)
    for value in ("false", "False", "no", "off", "0", " false ", "N"):
        monkeypatch.setenv(name, value)
        assert getattr(Settings(), attribute) is False, repr(value)


@pytest.mark.parametrize("name", [name for name, _, _ in FLAGS])
@pytest.mark.parametrize("value", ["ture", '"true"', "2", "enabled"])
def test_a_word_it_does_not_know_stops_the_start(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(ValueError, match=f"{name} must be true or false.*{name}=true"):
        Settings()


@pytest.mark.parametrize("name, value, said", [
    ("MAX_BACKUP_SIZE", "10GB", "a whole number of bytes, not '10GB'. Example: MAX_BACKUP_SIZE=5368709120"),
    ("DATABASE_PORT", "db", "a whole number, not 'db'. Example: DATABASE_PORT=5432"),
    ("HSTS_MAX_AGE", "-1", "a whole number, not '-1'. Example: HSTS_MAX_AGE=31536000"),
    ("RATE_LIMIT_DEFAULT", "300", "not '300'. Example: RATE_LIMIT_DEFAULT=300/minute"),
    ("RATE_LIMIT_AUTH", "ten", "not 'ten'. Example: RATE_LIMIT_AUTH=10/minute"),
])
def test_a_wrong_number_is_named_with_an_example(monkeypatch, name, value, said):
    """#456: "invalid literal for int()", or an error on every page."""
    monkeypatch.setenv(name, value)
    with pytest.raises(ValueError) as refused:
        Settings()
    assert name in str(refused.value) and said in str(refused.value)


def test_a_number_that_is_right_or_empty_is_read(monkeypatch):
    for name, value in (
        ("MAX_BACKUP_SIZE", " 1000 "), ("LOGIN_MAX_FAILURES_PER_IP", ""),
        ("RATE_LIMIT_DEFAULT", "5 per second; 100/hour"), ("RATE_LIMIT_AUTH", ""),
    ):
        monkeypatch.setenv(name, value)
    read = Settings()
    assert (read.MAX_BACKUP_SIZE, read.LOGIN_MAX_FAILURES_PER_IP) == (1000, 10)
    assert (read.RATE_LIMIT_DEFAULT, read.RATE_LIMIT_AUTH) == ("5 per second; 100/hour", "10/minute")


def _start(caplog):
    async def run():
        async with main.lifespan(main.app):
            pass

    with caplog.at_level(logging.WARNING):
        asyncio.run(run())
    return [r.getMessage() for r in caplog.records if "Sign-in is switched off" in r.getMessage()]


def test_the_log_says_at_the_start_whether_sign_in_is_off(monkeypatch, caplog):
    monkeypatch.setattr(main, "_auth_is_enforced", lambda: False)
    said = _start(caplog)
    assert len(said) == 1
    assert "AUTH_ENABLED=true" in said[0]
    caplog.clear()
    monkeypatch.setattr(main, "_auth_is_enforced", lambda: True)
    assert _start(caplog) == []
