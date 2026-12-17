from dataclasses import dataclass

import numpy as np
import requests
from django.conf import settings
from django.core.cache import cache

from .errors import PlanError

METERS_PER_MILE = 1609.344


@dataclass
class Route:
    miles: float
    hours: float
    points: np.ndarray  # (n, 2) array of lat, lon


def get_route(start, finish):
    """Driving route between two (lat, lon) pairs. Returns (Route, external_calls)."""
    key = "route:{:.4f},{:.4f}:{:.4f},{:.4f}".format(*start, *finish)
    route = cache.get(key)
    if route is not None:
        return route, 0
    route = fetch_route(start, finish)
    cache.set(key, route, settings.ROUTE_CACHE_SECONDS)
    return route, 1


def fetch_route(start, finish):
    coordinates = f"{start[1]},{start[0]};{finish[1]},{finish[0]}"
    try:
        response = requests.get(
            f"{settings.OSRM_URL}/route/v1/driving/{coordinates}",
            params={"overview": "full", "geometries": "polyline"},
            headers={"User-Agent": settings.HTTP_USER_AGENT},
            timeout=settings.HTTP_TIMEOUT,
        )
        data = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise PlanError("The routing service is not responding. Try again.", 502) from exc
    if data.get("code") in {"NoRoute", "NoSegment"}:
        raise PlanError("There is no driving route between these two places.")
    if data.get("code") != "Ok":
        raise PlanError("The routing service returned an error. Try again.", 502)
    best = data["routes"][0]
    return Route(
        miles=best["distance"] / METERS_PER_MILE,
        hours=best["duration"] / 3600,
        points=decode_polyline(best["geometry"]),
    )


def decode_polyline(encoded):
    """Google's encoded polyline format, precision 5."""
    values, value, shift = [], 0, 0
    for char in encoded:
        chunk = ord(char) - 63
        value |= (chunk & 0x1F) << shift
        shift += 5
        if chunk < 0x20:
            values.append(~(value >> 1) if value & 1 else value >> 1)
            value = shift = 0
    return np.cumsum(np.array(values).reshape(-1, 2), axis=0) / 1e5
