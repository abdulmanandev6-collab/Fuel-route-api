from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from django.conf import settings

from .stations import RouteStation


class PlanningError(Exception):
    pass


@dataclass
class FuelStop:
    station: RouteStation
    gallons: float
    cost: float


@dataclass
class FuelPlan:
    total_distance_miles: float
    total_gallons: float
    total_cost: float
    stops: List[FuelStop] = field(default_factory=list)


class _Node:
    __slots__ = ("mile", "price", "rstation")

    def __init__(self, mile: float, price: float, rstation: Optional[RouteStation]):
        self.mile = mile
        self.price = price
        self.rstation = rstation


def plan_fuel_stops(
    candidates: List[RouteStation],
    total_distance_miles: float,
    *,
    vehicle_range: Optional[float] = None,
    mpg: Optional[float] = None,
) -> FuelPlan:
    rng = vehicle_range if vehicle_range is not None else settings.VEHICLE_RANGE_MILES
    mpg = mpg if mpg is not None else settings.VEHICLE_MPG

    total = total_distance_miles
    if total <= rng:
        gallons = total / mpg
        if candidates:
            cheapest = min(candidates, key=lambda c: c.station.price)
            cost = gallons * cheapest.station.price
            return FuelPlan(
                total_distance_miles=total,
                total_gallons=round(gallons, 3),
                total_cost=round(cost, 2),
                stops=[
                    FuelStop(
                        station=cheapest,
                        gallons=round(gallons, 3),
                        cost=round(cost, 2),
                    )
                ],
            )
        return FuelPlan(
            total_distance_miles=total,
            total_gallons=round(gallons, 3),
            total_cost=0.0,
            stops=[],
        )

    stops = sorted(
        (c for c in candidates if 0.0 <= c.route_mile <= total),
        key=lambda c: c.route_mile,
    )
    if not stops:
        raise PlanningError(
            "No fuel stations were found near the route, so a >500 mile trip "
            "cannot be fuelled."
        )

    window = [s for s in stops if s.route_mile <= rng]
    if not window:
        raise PlanningError(
            "No fuel station lies within the vehicle range of the origin."
        )
    first = min(window, key=lambda s: s.station.price)
    first_idx = stops.index(first)

    nodes = [_Node(s.route_mile, s.station.price, s) for s in stops[first_idx:]]
    nodes.append(_Node(total, 0.0, None))

    purchased = {i: 0.0 for i in range(len(nodes))}
    purchased[0] += nodes[0].mile / mpg

    tank_miles = 0.0
    ci = 0
    while nodes[ci].mile < total:
        cur = nodes[ci]
        reach = [
            j
            for j in range(ci + 1, len(nodes))
            if nodes[j].mile - cur.mile <= rng + 1e-9
        ]
        if not reach:
            raise PlanningError(
                "Stations are spaced more than the vehicle range apart; the "
                "route cannot be completed on a 500 mile tank."
            )

        cheaper = next((j for j in reach if nodes[j].price < cur.price), None)
        if cheaper is not None:
            target = cheaper
            need = nodes[target].mile - cur.mile
            buy = max(0.0, need - tank_miles)
        else:
            target = min(reach, key=lambda j: nodes[j].price)
            buy = rng - tank_miles

        purchased[ci] += buy / mpg
        tank_miles += buy
        tank_miles -= nodes[target].mile - cur.mile
        ci = target

    gallons_total = total / mpg
    cost_total = 0.0
    plan_stops: List[FuelStop] = []
    for i, node in enumerate(nodes):
        gal = purchased.get(i, 0.0)
        if gal <= 1e-9 or node.rstation is None:
            continue
        stop_cost = round(gal * node.price, 2)
        cost_total += stop_cost
        plan_stops.append(
            FuelStop(
                station=node.rstation,
                gallons=round(gal, 3),
                cost=stop_cost,
            )
        )

    return FuelPlan(
        total_distance_miles=total,
        total_gallons=round(gallons_total, 3),
        total_cost=round(cost_total, 2),
        stops=plan_stops,
    )
