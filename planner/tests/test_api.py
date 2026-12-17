from unittest.mock import Mock, patch

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from planner.models import Place, Station
from planner.services.places import place_key
from planner.services.routing import decode_polyline
from planner.services.stations import station_table


def encode(points):
    """Small polyline encoder so the fake OSRM reply has the real format."""
    text, last = "", (0, 0)
    for point in points:
        point = tuple(round(v * 1e5) for v in point)
        for now, before in zip(point, last):
            value = (now - before) << 1
            value = ~value if now < before else value
            while value >= 0x20:
                text += chr((0x20 | (value & 0x1F)) + 63)
                value >>= 5
            text += chr(value + 63)
        last = point
    return text


# A straight road along 40 N. One degree of longitude there is about 53 miles.
ROAD = [(40.0, -100.0 + i / 10) for i in range(151)]
ROAD_MILES = 794


def osrm_reply(*args, **kwargs):
    leg = {"distance": ROAD_MILES * 1609.344, "duration": 43200, "geometry": encode(ROAD)}
    return Mock(json=lambda: {"code": "Ok", "routes": [leg]})


class RouteApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        for name, lon in [("Westville", -100.0), ("Eastville", -85.0)]:
            Place.objects.create(
                name=name, key=place_key(name), state="KS", latitude=40, longitude=lon, population=1
            )
        stations = [
            # name, latitude, longitude, price
            ("Start fuel", 40.0, -100.0, "3.50"),
            ("Cheap", 40.0, -93.0, "3.00"),
            ("Pricey", 40.0, -92.0, "4.00"),
            ("Cheapest but 70 miles away", 41.0, -93.0, "1.00"),
        ]
        for i, (name, lat, lon, price) in enumerate(stations):
            Station.objects.create(
                opis_id=i, name=name, address="", city="X", state="KS",
                price=price, latitude=lat, longitude=lon,
            )  # fmt: skip

    def setUp(self):
        cache.clear()
        station_table.cache_clear()
        self.addCleanup(station_table.cache_clear)

    def get(self, **query):
        return self.client.get(
            reverse("route"), {"start": "Westville, KS", "finish": "Eastville, KS", **query}
        )

    @patch("planner.services.routing.requests.get", side_effect=osrm_reply)
    def test_plan_uses_one_call_then_the_cache(self, osrm):
        first, second = self.get(), self.get()
        self.assertEqual(first.status_code, 200)
        self.assertEqual((first.json()["external_calls"], second.json()["external_calls"]), (1, 0))
        self.assertEqual(osrm.call_count, 1)

    @patch("planner.services.routing.requests.get", side_effect=osrm_reply)
    def test_cost_stops_and_range(self, osrm):
        data = self.get().json()
        self.assertEqual([s["name"] for s in data["fuel_stops"]], ["Start fuel", "Cheap"])
        self.assertAlmostEqual(data["summary"]["gallons_bought"], ROAD_MILES / 10, places=1)
        self.assertAlmostEqual(
            data["summary"]["total_fuel_cost"], sum(s["cost"] for s in data["fuel_stops"]), places=2
        )
        self.assertTrue(all(s["range_on_arrival_miles"] >= 25 for s in data["fuel_stops"]))

    @patch("planner.services.routing.requests.get", side_effect=osrm_reply)
    def test_gap_longer_than_the_range_is_explained(self, osrm):
        Station.objects.exclude(name="Start fuel").delete()
        response = self.get()
        self.assertEqual(response.status_code, 422)
        self.assertIn("No listed fuel station for 794 miles", response.json()["detail"])

    @patch("planner.services.routing.requests.get")
    def test_bad_input_never_reaches_the_routing_api(self, osrm):
        for query in ({"start": ""}, {"start": "Toronto, ON"}, {"finish": "Westville, KS"}):
            self.assertEqual(self.get(**query).status_code, 400, query)
        osrm.assert_not_called()


class HelperTests(TestCase):
    def test_spellings_of_the_same_town_match(self):
        self.assertEqual(len({place_key(n) for n in ("St. Louis", "Saint Louis", "ST LOUIS")}), 1)

    def test_polyline_matches_googles_published_example(self):
        points = decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@").tolist()
        self.assertEqual(points, [[38.5, -120.2], [40.7, -120.95], [43.252, -126.453]])
