from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from django.conf import settings

from planner.models import Station

from .errors import PlanError

EARTH_RADIUS_MILES = 3958.8


@dataclass
class Candidate:
    mile: int  # position along the route
    price: float  # USD per gallon
    station: Station
    miles_off_route: float


def unit_vectors(lat_lon):
    """Points on a unit sphere, so a dot product gives the angle between any two of them."""
    lat, lon = np.radians(lat_lon).T
    return np.column_stack([np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)])


@lru_cache(maxsize=1)
def station_table():
    """All stations, loaded once per process. The price list only changes on a data reload."""
    stations = list(Station.objects.all())
    if not stations:
        raise PlanError("No fuel prices loaded. Run: python manage.py load_data", 503)
    return stations, unit_vectors(np.array([(s.latitude, s.longitude) for s in stations]))


def sample_every_mile(route):
    """Route position at mile 0, 1, 2, ... so that row number == mile marker."""
    vectors = unit_vectors(route.points)
    steps = np.linalg.norm(np.diff(vectors, axis=0), axis=1)
    travelled = np.concatenate([[0], np.cumsum(steps)])
    if travelled[-1] == 0:
        return route.points[:1]
    travelled *= route.miles / travelled[-1]
    miles = np.arange(0, int(route.miles) + 1)
    return np.column_stack([np.interp(miles, travelled, route.points[:, i]) for i in (0, 1)])


def find_candidates(route):
    """Stations close enough to the route to use, in driving order."""
    stations, vectors = station_table()
    closeness = vectors @ unit_vectors(sample_every_mile(route)).T
    nearest_mile = closeness.argmax(axis=1)
    miles_off = EARTH_RADIUS_MILES * np.arccos(np.clip(closeness.max(axis=1), -1, 1))
    from_start = EARTH_RADIUS_MILES * np.arccos(np.clip(closeness[:, 0], -1, 1))

    def candidate(i, mile, off):
        return Candidate(int(mile), float(stations[i].price), stations[i], float(off))

    # The first fill-up happens before leaving, at the cheapest station around the start.
    # In empty country there may be none within the radius, so fall back to the nearest one.
    local = np.flatnonzero(from_start <= settings.ORIGIN_RADIUS_MILES)
    if local.size:
        origin = min(local, key=lambda i: (stations[i].price, from_start[i]))
    else:
        origin = from_start.argmin()

    on_route = np.flatnonzero((miles_off <= settings.ROUTE_CORRIDOR_MILES) & (nearest_mile > 0))
    candidates = [candidate(i, nearest_mile[i], miles_off[i]) for i in on_route if i != origin]
    candidates.sort(key=lambda c: (c.mile, c.price))
    return [candidate(origin, 0, from_start[origin]), *candidates]
