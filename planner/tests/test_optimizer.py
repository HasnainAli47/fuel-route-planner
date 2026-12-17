import random
from functools import cache

from django.test import SimpleTestCase

from planner.services.optimizer import plan_purchases


def total(purchases, prices, mpg, stop_penalty):
    return sum(p.miles_bought / mpg * prices[p.index] + stop_penalty for p in purchases)


def brute_force(miles, prices, trip, tank, mpg, stop_penalty, start_fuel):
    """Try every whole-mile purchase at every station."""
    ends = [*miles[1:], trip]

    @cache
    def best(i, fuel):
        if i == len(miles):
            return 0
        options = []
        for buy in range(tank - fuel + 1):
            left = fuel + buy - (ends[i] - miles[i])
            if left >= 0:
                stop = buy / mpg * prices[i] + stop_penalty if buy else 0
                options.append(stop + best(i + 1, left))
        return min(options, default=float("inf"))

    return best(0, start_fuel)


class PlanPurchasesTests(SimpleTestCase):
    def test_matches_brute_force_on_random_trips(self):
        rng = random.Random(7)
        solved = 0
        for _ in range(300):
            trip = rng.randint(10, 40)
            miles = [0, *sorted(rng.sample(range(1, trip), rng.randint(1, 6)))]
            prices = [rng.randint(20, 50) / 10 for _ in miles]
            args = dict(
                tank=12, mpg=2, stop_penalty=rng.choice([0, 1, 5]), start_fuel=rng.randint(0, 12)
            )
            expected = brute_force(miles, prices, trip, **args)
            plan = plan_purchases(
                miles,
                prices,
                trip,
                args["tank"],
                args["mpg"],
                args["stop_penalty"],
                args["start_fuel"],
            )
            if expected == float("inf"):
                self.assertIsNone(plan)
                continue
            solved += 1
            self.assertAlmostEqual(total(plan, prices, 2, args["stop_penalty"]), expected)
        self.assertGreater(solved, 100)

    def test_buys_just_enough_to_reach_cheaper_fuel(self):
        plan = plan_purchases([0, 200], [4.0, 3.0], 600, 500, 10)
        self.assertEqual([(p.index, p.miles_bought) for p in plan], [(0, 200), (1, 400)])

    def test_stop_penalty_drops_stops_that_barely_save(self):
        stations = ([0, 100, 200], [3.00, 2.99, 2.98], 400, 500, 10)
        self.assertEqual(len(plan_purchases(*stations)), 3)
        self.assertEqual(len(plan_purchases(*stations, stop_penalty=15)), 1)

    def test_gap_longer_than_the_tank_has_no_plan(self):
        self.assertIsNone(plan_purchases([0, 100], [3.0, 3.0], 700, 500, 10))
