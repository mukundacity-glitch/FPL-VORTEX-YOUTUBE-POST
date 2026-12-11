"""Fetch a recent EPL benchmark without exposing the API key in errors."""
import time
import urllib.parse
import urllib.request

from day3.http_retry import fetch_json


_cached: tuple | None = None


def current_epl_odds(api_key: str):
    global _cached
    if _cached is not None and time.monotonic() - _cached[0] < 120:
        return _cached[1]

    url = "https://api.the-odds-api.com/v4/sports/soccer_epl/odds/"
    params = {"regions": "uk,eu", "markets": "h2h,totals", "oddsFormat": "decimal", "dateFormat": "iso"}
    request = urllib.request.Request(
        url + "?" + urllib.parse.urlencode({"apiKey": api_key, **params}),
        headers={"User-Agent": "FPL-VORTEX/3.0"},
    )
    payload, headers = fetch_json(request, "The Odds API")
    if not isinstance(payload, list):
        raise ValueError("The Odds API returned an unexpected EPL response")
    result = payload, {key.lower(): value for key, value in headers.items()}, params
    _cached = time.monotonic(), result
    return result
