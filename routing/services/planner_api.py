from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Optional, Tuple

from django.conf import settings

from .geocode import Place, geocode
from .osrm import get_route
from .planner import plan_fuel_stops
from .stations import get_station_index


@dataclass
class Endpoint:
    label: str
    lat: float
    lon: float


def _resolve(text: Optional[str], lat: Optional[float], lon: Optional[float],
             role: str) -> Endpoint:
    if lat is not None and lon is not None:
        return Endpoint(label=f"{lat:.5f}, {lon:.5f}", lat=lat, lon=lon)
    if not text:
        raise ValueError(f"Missing {role} location.")
    p: Place = geocode(text)
    return Endpoint(label=p.label, lat=p.lat, lon=p.lon)


def build_route_plan(
    *,
    start: Optional[str] = None,
    finish: Optional[str] = None,
    start_coord: Optional[Tuple[float, float]] = None,
    finish_coord: Optional[Tuple[float, float]] = None,
    include_geometry: bool = True,
) -> dict:
    timings = {}

    t0 = time.perf_counter()
    origin = _resolve(start, *(start_coord or (None, None)), role="start")
    destination = _resolve(finish, *(finish_coord or (None, None)), role="finish")
    timings["geocode_ms"] = round((time.perf_counter() - t0) * 1000, 1)

    t0 = time.perf_counter()
    route = get_route((origin.lat, origin.lon), (destination.lat, destination.lon))
    timings["route_ms"] = round((time.perf_counter() - t0) * 1000, 1)

    t0 = time.perf_counter()
    index = get_station_index()
    candidates = index.stations_on_route(route.points)
    timings["match_ms"] = round((time.perf_counter() - t0) * 1000, 1)

    t0 = time.perf_counter()
    plan = plan_fuel_stops(candidates, route.distance_miles)
    timings["plan_ms"] = round((time.perf_counter() - t0) * 1000, 1)

    stops_out = [
        {
            "id": fs.station.station.id,
            "name": fs.station.station.name,
            "address": fs.station.station.address,
            "city": fs.station.station.city,
            "state": fs.station.station.state,
            "price_per_gallon": round(fs.station.station.price, 3),
            "lat": fs.station.station.lat,
            "lon": fs.station.station.lon,
            "route_mile": round(fs.station.route_mile, 1),
            "miles_off_route": round(fs.station.offset_miles, 2),
            "gallons": fs.gallons,
            "cost": fs.cost,
        }
        for fs in plan.stops
    ]

    result = {
        "origin": {"label": origin.label, "lat": origin.lat, "lon": origin.lon},
        "destination": {
            "label": destination.label,
            "lat": destination.lat,
            "lon": destination.lon,
        },
        "route": {
            "distance_miles": round(route.distance_miles, 1),
            "duration_hours": round(route.duration_hours, 2),
        },
        "fuel": {
            "vehicle_range_miles": settings.VEHICLE_RANGE_MILES,
            "mpg": settings.VEHICLE_MPG,
            "total_gallons": plan.total_gallons,
            "total_cost": plan.total_cost,
            "stop_count": len(plan.stops),
            "stops": stops_out,
        },
        "timings_ms": timings,
    }
    if include_geometry:
        result["route"]["geometry"] = [[lat, lon] for lat, lon in route.points]
    return result
