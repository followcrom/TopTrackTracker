# lastfm_utils.py
#
# Helpers for the Last.fm API (https://www.last.fm/api).
# All calls here are read-only and key-authenticated - no user session needed.

import logging
import random

import requests

logger = logging.getLogger(__name__)

LASTFM_BASE_URL = "https://ws.audioscrobbler.com/2.0/"
REQUEST_TIMEOUT = 10  # seconds


# -----------------------------------------


class LastFMError(requests.RequestException):
    """A Last.fm API failure, carrying Last.fm's own error code and message.

    Last.fm explains failures in the JSON body (e.g. 10 = invalid API key,
    26 = suspended key, 29 = rate limit exceeded); the HTTP status alone
    (often a bare 403) doesn't say why. The message deliberately omits the
    request URL, which would contain the API key.
    """

    def __init__(
        self, method: str, status: int, code: int | None, message: str
    ) -> None:
        self.method = method
        self.status = status
        self.code = code
        self.message = message
        super().__init__(
            f"Last.fm {method} failed (HTTP {status}): error {code} - {message}"
        )


def lastfm_call(method: str, api_key: str, params: dict | None = None) -> dict:
    """Call a Last.fm API method and return the decoded JSON.

    Raises LastFMError if Last.fm reports an error (in the body or via a
    non-2xx status), or requests.RequestException on network failure.
    """
    base_params = {"method": method, "api_key": api_key, "format": "json"}
    if params:
        base_params.update(params)
    response = requests.get(
        LASTFM_BASE_URL, params=base_params, timeout=REQUEST_TIMEOUT
    )

    try:
        data = response.json()
    except ValueError:
        data = None

    # Last.fm can report errors with a 4xx/5xx or, occasionally, a 200
    if isinstance(data, dict) and "error" in data:
        raise LastFMError(
            method, response.status_code, data.get("error"), data.get("message", "")
        )
    if not response.ok or not isinstance(data, dict):
        raise LastFMError(
            method, response.status_code, None, response.reason or "unexpected response"
        )
    return data


# -----------------------------------------


def get_top_tracks(
    username: str, api_key: str, period: str = "overall", limit: int = 200
) -> dict:
    """Return the raw user.getTopTracks response for a Last.fm user."""
    return lastfm_call(
        "user.getTopTracks",
        api_key,
        {"user": username, "period": period, "limit": limit},
    )


# -----------------------------------------


def get_similar_tracks(artist, track, api_key, limit=20):
    """Return a list of (artist, track) pairs similar to the given track,
    best match first. Returns [] on any API failure."""
    try:
        data = lastfm_call(
            "track.getSimilar",
            api_key,
            {"artist": artist, "track": track, "limit": limit, "autocorrect": 1},
        )
    except (requests.RequestException, ValueError) as e:
        logger.warning(f"Last.fm track.getSimilar failed for {artist} - {track}: {e}")
        return []

    similar = data.get("similartracks", {}).get("track", [])
    return [
        (t["artist"]["name"], t["name"])
        for t in similar
        if isinstance(t, dict) and t.get("artist") and t.get("name")
    ]


# -----------------------------------------


def gather_recommendations(seed_tracks, api_key, wanted, exclude_keys):
    """Build a shuffled pool of recommended {"artist", "song"} dicts from
    Last.fm, seeded by the user's own top tracks.

    seed_tracks: list of dicts with "artist" and "song" keys
    wanted: how many recommendations the caller ultimately needs; we
            over-collect (3x) because some won't resolve on Spotify later
    exclude_keys: set of (artist_lower, track_lower) the caller already has
    """
    candidates = []
    seen = set(exclude_keys)

    for seed in seed_tracks:
        # Artist strings from Spotify may be "A & B" joins; Last.fm wants one name
        seed_artist = seed["artist"].split(" & ")[0]
        for artist, track in get_similar_tracks(seed_artist, seed["song"], api_key):
            key = (artist.lower(), track.lower())
            if key in seen:
                continue
            seen.add(key)
            candidates.append({"artist": artist, "song": track})
        if len(candidates) >= wanted * 3:
            break

    random.shuffle(candidates)
    return candidates
