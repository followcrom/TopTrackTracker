# views.py

import logging

import requests
from django.conf import settings
from django.shortcuts import redirect, render
from django_ratelimit.decorators import ratelimit

# -----------------------------------------
from .lastfm_utils import get_top_tracks
from .spotify_client import get_spotipy_client
from .spotify_utils import fetch_top_tracks
from .user_utils import rate

logger = logging.getLogger(__name__)


@ratelimit(key="user_or_ip", rate=rate, block=True)
def top_tracks(request, time_range, name, context):
    request.session["pre_auth_url"] = request.get_full_path()
    print(f"Session pre_auth_url set to: {request.session['pre_auth_url']}")
    request.session.modified = True

    sp = get_spotipy_client(request)

    if not sp:
        print("No spotipy client. Running spotify_callback()")
        return redirect("spotify_auth")

    offset = int(context["offset"])
    limit = 3 if settings.DEBUG else 10
    total_tracks = 50
    show_forward = True

    if offset + limit <= total_tracks:
        tracks = fetch_top_tracks(sp, time_range, limit=limit, offset=offset)
        print("Tracks in.")
        # print(f"Tracks: {tracks}")

        if offset >= 40:
            show_forward = False

    else:
        tracks = []
        show_forward = False

    return render(
        request,
        "top_tracks.html",
        {
            "name": name,
            "tracks": tracks if tracks else [],
            "next_offset": context["next_offset"],
            "back_offset": offset - 10 if offset > 0 else 0,
            "show_back": context["show_back"],
            "show_forward": show_forward,
            "time_range": time_range,
        },
    )


# -----------------------------------------


def top_tracks_short_term(request):
    offset = int(request.GET.get("offset", 0))
    limit = 10

    next_offset = offset + limit

    show_back = offset > 0

    context = {
        "offset": offset,
        "next_offset": next_offset,
        "show_back": show_back,
    }

    return top_tracks(request, "short_term", "Top 10 Short Term", context)


# -----------------------------------------


def top_tracks_medium_term(request):
    offset = int(request.GET.get("offset", 0))
    limit = 10

    next_offset = offset + limit

    show_back = offset > 0

    context = {
        "offset": offset,
        "next_offset": next_offset,
        "show_back": show_back,
    }

    return top_tracks(request, "medium_term", "Top 10 Medium Term", context)


# -----------------------------------------


def top_tracks_long_term(request):
    offset = int(request.GET.get("offset", 0))
    limit = 10

    next_offset = offset + limit

    show_back = offset > 0

    context = {
        "offset": offset,
        "next_offset": next_offset,
        "show_back": show_back,
    }

    return top_tracks(request, "long_term", "Top 10 Long Term", context)


# -----------------------------------------


# @login_required
def home(request):
    welcome = "Welcome to followCrom's Top Track Tracker"

    lastfm_api_key = settings.LASTFM_API_KEY
    lastfm_username = settings.LASTFM_USERNAME

    periods = [
        ("7day", "7 Days"),
        ("1month", "1 Month"),
        ("3month", "3 Months"),
        ("6month", "6 Months"),
        ("12month", "12 Months"),
        ("overall", "All Time"),
    ]

    lastfm_periods = []
    for period, label in periods:
        # In dev, only hit Last.fm for one period - enough to confirm the
        # connection works without firing 6 calls on every page load.
        if settings.DEBUG and period != "overall":
            tracks = []
        else:
            tracks = _top_tracks_for_period(lastfm_username, lastfm_api_key, period)

        lastfm_periods.append({"label": label, "tracks": tracks})

    return render(
        request, "home.html", {"welcome": welcome, "lastfm_periods": lastfm_periods}
    )


# -----------------------------------------

EXCLUDED_ARTISTS = {"Cher", "Meat Loaf", "Sting", "O'Connor"}


def _top_tracks_for_period(username, api_key, period, limit=10):
    tracks = []

    try:
        data = get_top_tracks(username, api_key, period=period, limit=limit)
        for track in data["toptracks"]["track"]:
            artist_name = track.get("artist", {}).get("name", "")
            if artist_name in EXCLUDED_ARTISTS:
                continue
            tracks.append(
                {
                    "song": track.get("name", ""),
                    "artist": artist_name,
                    "playcount": track.get("playcount", "0"),
                }
            )
    except (requests.RequestException, KeyError, TypeError, AttributeError) as e:
        # Network/API failure, or a response that isn't shaped as expected
        logger.error(f"An error occurred fetching {period} top tracks: {e}")

    return tracks
