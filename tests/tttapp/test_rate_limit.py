import runpy
from pathlib import Path
from unittest import mock

import pytest
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import Client, RequestFactory, override_settings

from tttapp import views

ANON_LIMIT = 10
SETTINGS_FILE = Path(__file__).resolve().parents[2] / "tttracker" / "settings.py"


@pytest.fixture(autouse=True)
def isolated_limiter():
    """Empty counters, a frozen clock (so the one-minute window can't roll over
    mid-test), no Spotify, no database, and production's visitor IP header."""
    cache.clear()
    with (
        mock.patch("django_ratelimit.core.time.time", return_value=1_800_000_000),
        mock.patch.object(views, "get_spotipy_client", return_value=None),
        override_settings(
            ALLOWED_HOSTS=["testserver"],
            RATELIMIT_IP_META_KEY="HTTP_X_REAL_IP",
            SESSION_ENGINE="django.contrib.sessions.backends.signed_cookies",
        ),
    ):
        yield
    cache.clear()


def _visit(ip: str, period: str = "short") -> int:
    # REMOTE_ADDR is empty behind gunicorn's Unix socket
    response = Client().get(f"/top-tracks/{period}/", REMOTE_ADDR="", HTTP_X_REAL_IP=ip)
    return response.status_code


def test_anonymous_visitor_gets_429_after_limit():
    assert [_visit("203.0.113.1") for _ in range(ANON_LIMIT)] == [302] * ANON_LIMIT
    assert _visit("203.0.113.1") == 429


def test_limit_is_shared_across_top_tracks_pages():
    for i in range(ANON_LIMIT):
        _visit("203.0.113.1", ["short", "medium", "long"][i % 3])
    assert _visit("203.0.113.1", "long") == 429


def test_one_visitor_does_not_block_another():
    for _ in range(ANON_LIMIT + 1):
        _visit("203.0.113.1")
    assert _visit("203.0.113.2") == 302


def test_logged_in_user_is_not_held_to_anonymous_limit():
    user = User(pk=1, username="listener")
    for _ in range(ANON_LIMIT + 5):
        request = RequestFactory().get("/top-tracks/short/")
        request.user = user
        request.session = mock.MagicMock()
        assert views.top_tracks_short_term(request).status_code == 302


def test_production_reads_visitor_ip_from_nginx_header(monkeypatch):
    monkeypatch.setenv("PLATFORM", "production")
    settings = runpy.run_path(str(SETTINGS_FILE))
    assert settings["RATELIMIT_IP_META_KEY"] == "HTTP_X_REAL_IP"
