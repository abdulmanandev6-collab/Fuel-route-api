from __future__ import annotations

from dataclasses import dataclass

import requests
from django.conf import settings


class GeocodingError(Exception):
    pass


@dataclass
class Place:
    lat: float
    lon: float
    label: str


def geocode(query: str) -> Place:
    query = (query or "").strip()
    if not query:
        raise GeocodingError("Empty location.")

    url = f"{settings.NOMINATIM_BASE_URL}/search"
    params = {
        "q": query,
        "format": "jsonv2",
        "limit": 1,
        "countrycodes": "us",
        "addressdetails": 0,
    }
    headers = {"User-Agent": settings.HTTP_USER_AGENT}
    try:
        resp = requests.get(
            url, params=params, headers=headers, timeout=settings.HTTP_TIMEOUT
        )
        resp.raise_for_status()
        data = resp.json()
    except requests.RequestException as exc:
        raise GeocodingError(f"Geocoding service error: {exc}") from exc

    if not data:
        raise GeocodingError(f"Could not find a US location for '{query}'.")

    top = data[0]
    return Place(
        lat=float(top["lat"]),
        lon=float(top["lon"]),
        label=top.get("display_name", query),
    )
