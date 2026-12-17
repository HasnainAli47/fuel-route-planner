import math

from django.conf import settings

from . import places, routing
from .errors import PlanError
from .optimizer import plan_purchases
from .stations import find_candidates

MAX_MAP_POINTS = 1500


def plan_trip(start_text, finish_text, stop_penalty, fuel_at_start):
    start_label, *start, start_calls = places.resolve(start_text)
    finish_label, *finish, finish_calls = places.resolve(finish_text)
    if start == finish:
        raise PlanError("Start and finish are the same place.", 400)
    route, route_calls = routing.get_route(start, finish)

    candidates = find_candidates(route)
    trip_miles = math.ceil(route.miles)
    reserve = settings.RESERVE_MILES  # the optimizer only sees the fuel above this
    purchases = plan_purchases(
        miles=[c.mile for c in candidates],
        prices=[c.price for c in candidates],
        trip_miles=trip_miles,
        tank_miles=settings.VEHICLE_RANGE_MILES - reserve,
        mpg=settings.VEHICLE_MPG,
        stop_penalty=stop_penalty,
        start_fuel=fuel_at_start - reserve,
    )
    if purchases is None:
        raise PlanError(no_fuel_message(candidates, trip_miles))
    if purchases:
        # Planning used whole miles. Take the rounding off the last fill-up.
        purchases[-1].miles_bought -= trip_miles - route.miles

    stops = [describe_stop(n, p, candidates[p.index]) for n, p in enumerate(purchases, start=1)]
    gallons_bought = sum(p.miles_bought for p in purchases) / settings.VEHICLE_MPG
    total_cost = sum(s["cost"] for s in stops)

    return {
        "start": {"label": start_label, "latitude": start[0], "longitude": start[1]},
        "finish": {"label": finish_label, "latitude": finish[0], "longitude": finish[1]},
        "summary": {
            "distance_miles": round(route.miles, 1),
            "duration_hours": round(route.hours, 1),
            "total_fuel_cost": round(total_cost, 2),
            "gallons_bought": round(gallons_bought, 2),
            "gallons_burned": round(route.miles / settings.VEHICLE_MPG, 2),
            "average_price": round(total_cost / gallons_bought, 3) if gallons_bought else None,
            "stop_count": len(stops),
        },
        "fuel_stops": stops,
        "stations_on_route": [{"mile": c.mile, "price": round(c.price, 3)} for c in candidates],
        "route": route_geojson(route),
        "assumptions": {
            "range_miles": settings.VEHICLE_RANGE_MILES,
            "miles_per_gallon": settings.VEHICLE_MPG,
            "reserve_miles": reserve,
            "fuel_at_start_miles": fuel_at_start,
            "stop_penalty_usd": stop_penalty,
        },
        "external_calls": start_calls + finish_calls + route_calls,
    }


def describe_stop(number, purchase, candidate):
    station = candidate.station
    gallons = purchase.miles_bought / settings.VEHICLE_MPG
    return {
        "number": number,
        "mile": candidate.mile,
        "name": station.name,
        "address": station.address,
        "city": station.city,
        "state": station.state,
        "latitude": station.latitude,
        "longitude": station.longitude,
        "miles_off_route": round(candidate.miles_off_route, 1),
        "price_per_gallon": round(candidate.price, 3),
        "gallons": round(gallons, 2),
        "cost": round(gallons * candidate.price, 2),
        "range_on_arrival_miles": purchase.fuel_on_arrival + settings.RESERVE_MILES,
    }


def no_fuel_message(candidates, trip_miles):
    stops = [c.mile for c in candidates] + [trip_miles]
    gap, begins = max((b - a, a) for a, b in zip(stops, stops[1:]))
    return (
        f"No listed fuel station for {gap} miles after mile {begins}, "
        f"further than the truck can go on one tank."
    )


def route_geojson(route):
    step = math.ceil(len(route.points) / MAX_MAP_POINTS)
    points = route.points[::step].tolist()
    if step > 1:
        points.append(route.points[-1].tolist())
    return {
        "type": "Feature",
        "properties": {},
        "geometry": {
            "type": "LineString",
            "coordinates": [[round(lon, 5), round(lat, 5)] for lat, lon in points],
        },
    }
