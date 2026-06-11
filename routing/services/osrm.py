from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple

import requests
from django.conf import settings

METERS_PER_MILE = 1609.344


class RoutingError(Exception):
    pass


@dataclass
class Route:
    points: List[Tuple[float, float]]
    distance_miles: float
    duration_hours: float


def get_route(origin: Tuple[float, float], dest: Tuple[float, float]) -> Route:
    o_lat, o_lon = origin
    d_lat, d_lon = dest
    coords = f"{o_lon},{o_lat};{d_lon},{d_lat}"
    url = f"{settings.OSRM_BASE_URL}/route/v1/driving/{coords}"
    params = {"overview": "full", "geometries": "geojson", "alternatives": "false"}
    try:
        resp = requests.get(url, params=params, timeout=settings.HTTP_TIMEOUT)
        resp.raise_for_status()
        data = resp.json()
    except requests.RequestException as exc:
        raise RoutingError(f"Routing service error: {exc}") from exc

    if data.get("code") != "Ok" or not data.get("routes"):
        raise RoutingError(
            data.get("message", "No drivable route found between the points.")
        )

    route = data["routes"][0]
    points = [(c[1], c[0]) for c in route["geometry"]["coordinates"]]
    return Route(
        points=points,
        distance_miles=route["distance"] / METERS_PER_MILE,
        duration_hours=route["duration"] / 3600.0,
    )
