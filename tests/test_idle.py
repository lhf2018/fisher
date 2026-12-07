import sys

import pytest

from activetrace_lite.idle import get_idle_seconds, is_idle, is_session_locked


def test_get_idle_seconds_is_non_negative() -> None:
    assert get_idle_seconds() >= 0


def test_is_idle_respects_disabled_threshold() -> None:
    assert is_idle(0) is False


def test_is_idle_uses_threshold(monkeypatch) -> None:
    monkeypatch.setattr("activetrace_lite.idle.get_idle_seconds", lambda: 90)
    assert is_idle(60) is True
    assert is_idle(120) is False


@pytest.mark.skipif(sys.platform != "win32", reason="Windows-only session probe")
def test_is_session_locked_returns_bool() -> None:
    assert isinstance(is_session_locked(), bool)
