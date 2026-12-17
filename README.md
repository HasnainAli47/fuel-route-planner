# Fuel route planner

Give it a start and a finish in the USA. It returns the driving route, where to fuel along it and what the fuel costs, for a truck with a 500-mile range that does 10 miles per gallon.

Django 6.1, Django REST Framework, NumPy. Routes come from [OSRM](https://project-osrm.org), which is free and needs no API key.

## Run it

Needs Python 3.12 or newer.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py load_data
python manage.py runserver
```

Open http://127.0.0.1:8000 for the map, or call the API:

```bash
curl "http://127.0.0.1:8000/api/route/?start=Chicago,%20IL&finish=Dallas,%20TX"
```

`postman_collection.json` has ready-made requests. Run the tests with `python manage.py test`.

## API

`GET /api/route/`

| Parameter | Default | Meaning |
|---|---|---|
| `start`, `finish` | required | `City, ST` or a street address |
| `stop_penalty` | 15 | Dollars an extra stop must save to be worth making. `0` gives the lowest possible fuel cost |
| `fuel_at_start` | 25 | Miles of fuel already in the tank, from 25 to 500 |

The response has `summary` (distance, total fuel cost, gallons), `fuel_stops` in driving order, `route` as GeoJSON, and `map_url`, which opens the same trip on a map. `external_calls` says how many outside requests it took.

## How it works

1. **Find the two places.** Town names are looked up in a local table of 40,893 US towns. Only street addresses need a geocoder (Nominatim, one call each).
2. **Get the route.** One call to OSRM, cached for a day.
3. **Find stations near the route.** The route is sampled every mile and compared with all 6,620 stations in one NumPy operation. Stations within 10 miles are kept.
4. **Choose the stops.** Dynamic programming over miles of fuel in the tank finds the cheapest plan exactly. The tests check it against brute force.

City-to-city trips use one outside call the first time and none after that. New York to Los Angeles took about 1 second on a laptop, nearly all of it waiting for OSRM, and 30 ms once cached.

### Why there is a stop penalty

The cheapest plan from New York to Los Angeles is $848.86 with 25 stops, some for less than a gallon. With the default penalty it is $868.37 with 7 stops. The penalty only affects the choice of stops and is never added to the cost.

## Decisions about the data

- **Location.** The price file has no coordinates, so each station is placed at the centre of its town. Distances to stations are therefore approximate.
- **Repeated stations.** Some stations are listed several times with different prices and no date. The median listed price is used.
- **Skipped rows.** Canadian stations are left out. Six US stations are skipped because their town could not be found.

## Assumptions

- The truck starts near empty and fills up at the cheapest station within 25 miles of the start, so every gallon burned is paid for. Use `fuel_at_start=500` for a truck that leaves full.
- It never plans to arrive with less than 25 miles of fuel.
- Driving off the route to a station is not added to the distance.

Town data: [GeoNames](https://www.geonames.org), CC BY 4.0. Map: OpenFreeMap, OpenStreetMap contributors. Typeface: Overpass, SIL OFL.
