"""Choose where to fuel and how much to buy.

Positions are whole miles, so fuel can be tracked as "whole miles left in the tank" and the
best plan found exactly with dynamic programming:

    cost[f] = cheapest way to be at this station with f miles of fuel

Driving d miles shifts the array down by d. Buying at a station moves from any lower level g
to f for (f - g) / mpg * price, plus a fixed penalty for making the stop. That penalty is what
keeps the plan realistic: without it the cheapest answer tops up 0.2 gallons at a time.
"""

from dataclasses import dataclass

import numpy as np


@dataclass
class Purchase:
    index: int  # which candidate we stop at
    miles_bought: float
    fuel_on_arrival: int  # in miles


def plan_purchases(miles, prices, trip_miles, tank_miles, mpg, stop_penalty=0.0, start_fuel=0):
    """Return the list of purchases, or None if some stretch is longer than the tank.

    `miles` and `prices` describe the stations in driving order; miles[0] is the start.
    """
    levels = np.arange(tank_miles + 1)
    cost = np.full(tank_miles + 1, np.inf)
    cost[start_fuel] = 0.0
    came_from = []  # per station: the fuel level we had before buying (same level = no stop)
    position = 0

    for mile, price in zip(miles, prices):
        cost = drive(cost, mile - position)
        position = mile

        price_per_mile = price / mpg
        # Cheapest "cost so far minus value of fuel already in the tank" over all lower levels.
        base = cost - levels * price_per_mile
        best_base = np.minimum.accumulate(base)
        arrived_with = np.maximum.accumulate(np.where(base == best_base, levels, 0))
        cost_if_stopping = best_base + levels * price_per_mile + stop_penalty

        stopping = cost_if_stopping < cost
        came_from.append(np.where(stopping, arrived_with, levels))
        cost = np.where(stopping, cost_if_stopping, cost)

    cost = drive(cost, trip_miles - position)
    if not np.isfinite(cost).any():
        return None

    # Walk back from the cheapest way to finish.
    purchases = []
    level = int(cost.argmin())
    position = trip_miles
    for i in reversed(range(len(miles))):
        level += position - miles[i]
        position = miles[i]
        before = int(came_from[i][level])
        if before < level:
            purchases.append(Purchase(i, level - before, before))
        level = before
    return purchases[::-1]


def drive(cost, distance):
    """Burn `distance` miles of fuel. Levels that can't make it drop out."""
    if distance == 0:
        return cost
    after = np.full_like(cost, np.inf)
    if distance < len(cost):
        after[:-distance] = cost[distance:]
    return after
