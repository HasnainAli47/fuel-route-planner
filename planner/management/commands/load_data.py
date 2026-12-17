import csv
import statistics
from collections import defaultdict

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from planner.models import Place, Station
from planner.services.places import STATE_CODES, place_key

DATA = settings.BASE_DIR / "data"


class Command(BaseCommand):
    help = "Load US towns and the fuel price list into the database."

    @transaction.atomic
    def handle(self, *args, **options):
        Place.objects.all().delete()
        Station.objects.all().delete()

        with open(DATA / "us_places.csv", encoding="utf-8") as f:
            Place.objects.bulk_create(
                Place(key=place_key(row["name"]), **row) for row in csv.DictReader(f)
            )
        towns = {}
        for place in Place.objects.order_by("population"):
            towns[place.key, place.state] = place  # the biggest town of that name wins

        listings = defaultdict(list)
        with open(DATA / "fuel-prices.csv", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                if row["State"].strip() in STATE_CODES:  # the file also covers Canada
                    listings[row["OPIS Truckstop ID"]].append(row)

        stations, unplaced = [], []
        for opis_id, rows in listings.items():
            row = rows[0]
            city, state = row["City"].strip(), row["State"].strip()
            town = towns.get((place_key(city), state))
            if not town:
                unplaced.append(f"{city}, {state}")
                continue
            stations.append(
                Station(
                    opis_id=opis_id,
                    name=" ".join(row["Truckstop Name"].split()),
                    address=" ".join(row["Address"].split()),
                    city=city,
                    state=state,
                    # One stop can be listed several times with different prices and no date.
                    # The median stops a single odd low price from attracting every route.
                    price=statistics.median_low(float(r["Retail Price"]) for r in rows),
                    latitude=town.latitude,
                    longitude=town.longitude,
                )
            )
        Station.objects.bulk_create(stations)

        self.stdout.write(f"{Place.objects.count()} towns, {len(stations)} stations loaded.")
        if unplaced:
            self.stdout.write(f"Skipped, town not found: {'; '.join(sorted(unplaced))}")
