import csv

from django.conf import settings
from django.core.management.base import BaseCommand

from planner.services.places import STATE_CODES, place_key

DATA = settings.BASE_DIR / "data"

# GeoNames columns
NAME, ALT_NAMES, LAT, LON, FEATURE, CODE, STATE, POPULATION = 2, 3, 4, 5, 6, 7, 10, 14


class Command(BaseCommand):
    help = "Rebuild data/us_places.csv from a GeoNames dump. Only needed to refresh the towns."

    def add_arguments(self, parser):
        parser.add_argument("dump", help="Path to US.txt from download.geonames.org/export/dump")

    def handle(self, *args, dump, **options):
        with open(DATA / "fuel-prices.csv", encoding="utf-8-sig") as f:
            wanted = {(place_key(r["City"]), r["State"].strip()) for r in csv.DictReader(f)}

        places = {}  # (key, state) -> (is_town, population, name, lat, lon)
        alternates = {}

        def keep(table, key, entry):
            if key not in table or table[key][:2] < entry[:2]:
                table[key] = entry

        with open(dump, encoding="utf-8") as f:
            for line in f:
                c = line.rstrip("\n").split("\t")
                is_town = c[FEATURE] == "P"
                if c[STATE] not in STATE_CODES or not (is_town or c[CODE] in {"ADM3", "ADM4"}):
                    continue
                population = int(c[POPULATION] or 0)
                key = (place_key(c[NAME]), c[STATE])
                if population or key in wanted:
                    keep(places, key, (is_town, population, c[NAME], c[LAT], c[LON]))
                for alias in c[ALT_NAMES].split(","):
                    alias_key = (place_key(alias), c[STATE])
                    if alias_key in wanted or alias_key == ("newyork", "NY"):
                        keep(alternates, alias_key, (is_town, population, alias, c[LAT], c[LON]))

        for key, entry in alternates.items():
            places.setdefault(key, entry)

        with open(DATA / "us_places.csv", "w", newline="", encoding="utf-8") as f:
            out = csv.writer(f)
            out.writerow(["name", "state", "latitude", "longitude", "population"])
            for (_, state), (_, population, name, lat, lon) in sorted(places.items()):
                out.writerow([name, state, lat, lon, population])
        self.stdout.write(f"{len(places)} places written.")
