import re

import requests
from django.conf import settings

from planner.models import Place

from .errors import PlanError

STATES = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR", "california": "CA",
    "colorado": "CO", "connecticut": "CT", "delaware": "DE", "district of columbia": "DC",
    "florida": "FL", "georgia": "GA", "hawaii": "HI", "idaho": "ID", "illinois": "IL",
    "indiana": "IN", "iowa": "IA", "kansas": "KS", "kentucky": "KY", "louisiana": "LA",
    "maine": "ME", "maryland": "MD", "massachusetts": "MA", "michigan": "MI", "minnesota": "MN",
    "mississippi": "MS", "missouri": "MO", "montana": "MT", "nebraska": "NE", "nevada": "NV",
    "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM", "new york": "NY",
    "north carolina": "NC", "north dakota": "ND", "ohio": "OH", "oklahoma": "OK", "oregon": "OR",
    "pennsylvania": "PA", "rhode island": "RI", "south carolina": "SC", "south dakota": "SD",
    "tennessee": "TN", "texas": "TX", "utah": "UT", "vermont": "VT", "virginia": "VA",
    "washington": "WA", "west virginia": "WV", "wisconsin": "WI", "wyoming": "WY",
}  # fmt: skip
STATE_CODES = set(STATES.values())
NOT_US = {
    "ab", "bc", "mb", "nb", "nl", "ns", "nt", "nu", "on", "pe", "qc", "sk", "yt",
    "alberta", "british columbia", "manitoba", "ontario", "quebec", "saskatchewan",
    "canada", "mexico",
}  # fmt: skip

PREFIXES = {"saint": "st", "fort": "ft", "mount": "mt", "s": "south", "n": "north"}


def place_key(name):
    """Normalise spelling so "St. Louis", "Saint Louis" and "ST LOUIS" all match."""
    words = re.sub(r"[^a-z0-9 ]", " ", name.lower().replace("'", "")).split()
    if len(words) > 1:
        words[0] = PREFIXES.get(words[0], words[0])
    return "".join(words)


def split_city_state(text):
    """ "Chicago, IL", "Chicago, Illinois, USA" -> ("Chicago", "IL"). None if it isn't that shape."""
    parts = [p.strip() for p in text.split(",") if p.strip()]
    if len(parts) > 2 and parts[-1].lower() in {"us", "usa", "united states"}:
        parts.pop()
    if len(parts) != 2:
        return None
    state = STATES.get(parts[1].lower(), parts[1].upper())
    return (parts[0], state) if state in STATE_CODES else None


def resolve(text):
    """Return (label, lat, lon, external_calls) for what the user typed."""
    # The geocoder only searches the USA, so "Toronto, ON" would come back as some US street.
    if text.split(",")[-1].strip().lower() in NOT_US:
        raise PlanError(f'"{text}" is not in the USA.', 400)
    city_state = split_city_state(text)
    if city_state:
        city, state = city_state
        place = (
            Place.objects.filter(key=place_key(city), state=state).order_by("-population").first()
        )
        if place:
            return str(place), place.latitude, place.longitude, 0
    return geocode(text)


def geocode(text):
    """Street addresses and anything the local table doesn't know. One call to Nominatim."""
    try:
        response = requests.get(
            f"{settings.NOMINATIM_URL}/search",
            params={"q": text, "countrycodes": "us", "format": "jsonv2", "limit": 1},
            headers={"User-Agent": settings.HTTP_USER_AGENT},
            timeout=settings.HTTP_TIMEOUT,
        )
        response.raise_for_status()
        results = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise PlanError("The address lookup service is not responding. Try again.", 502) from exc
    if not results:
        raise PlanError(f'Could not find "{text}" in the USA. Try the form "City, ST".', 400)
    hit = results[0]
    return hit["display_name"], float(hit["lat"]), float(hit["lon"]), 1
