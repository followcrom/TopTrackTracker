from unittest import mock

import pytest
import requests

from tttapp import lastfm_utils
from tttapp.lastfm_utils import LastFMError, get_similar_tracks, lastfm_call


def _response(status: int, body=None, reason: str = "") -> mock.Mock:
    resp = mock.Mock()
    resp.status_code = status
    resp.ok = status < 400
    resp.reason = reason
    if body is None:
        resp.json.side_effect = ValueError("no JSON")
    else:
        resp.json.return_value = body
    return resp


@pytest.fixture
def fake_get():
    with mock.patch.object(lastfm_utils.requests, "get") as get:
        yield get


def test_returns_json_on_success(fake_get):
    fake_get.return_value = _response(200, {"toptracks": {"track": []}})
    assert lastfm_call("user.getTopTracks", "KEY") == {"toptracks": {"track": []}}


def test_403_surfaces_lastfm_error_code_and_message(fake_get):
    fake_get.return_value = _response(
        403, {"error": 10, "message": "Invalid API key"}, "Forbidden"
    )
    with pytest.raises(LastFMError) as exc:
        lastfm_call("user.getTopTracks", "SECRETKEY")
    assert exc.value.status == 403
    assert exc.value.code == 10
    assert "Invalid API key" in str(exc.value)
    assert "SECRETKEY" not in str(exc.value)


def test_error_in_200_body_is_raised(fake_get):
    fake_get.return_value = _response(
        200, {"error": 29, "message": "Rate limit exceeded"}
    )
    with pytest.raises(LastFMError) as exc:
        lastfm_call("track.getSimilar", "KEY")
    assert exc.value.code == 29


def test_non_json_error_response(fake_get):
    fake_get.return_value = _response(502, None, "Bad Gateway")
    with pytest.raises(LastFMError) as exc:
        lastfm_call("track.getSimilar", "KEY")
    assert exc.value.status == 502
    assert exc.value.code is None


def test_lastfm_error_is_a_request_exception():
    assert issubclass(LastFMError, requests.RequestException)


def test_get_similar_tracks_returns_empty_and_logs_reason(fake_get, caplog):
    fake_get.return_value = _response(
        403, {"error": 26, "message": "Suspended API key"}, "Forbidden"
    )
    assert get_similar_tracks("Radiohead", "Creep", "KEY") == []
    assert "error 26 - Suspended API key" in caplog.text
