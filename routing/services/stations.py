from __future__ import annotations

import json
import threading
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from django.conf import settings

from .geo import cumulative_miles, haversine_miles

DATA_FILE = Path(settings.BASE_DIR) / "routing" / "data" / "stations.json"

CELL = 0.1


@dataclass(frozen=True)
class Station:
    id: str
    name: str
    address: str
    city: str
    state: str
    price: float
    lat: float
    lon: float
    approx: bool


@dataclass
class RouteStation:
    station: Station
    route_mile: float
    offset_miles: float


class StationIndex:
    def __init__(self, stations: Sequence[Station]):
        self.stations = list(stations)
        self._grid: Dict[Tuple[int, int], List[Station]] = defaultdict(list)
        for s in self.stations:
            if s.approx:
                continue
            self._grid[self._cell(s.lat, s.lon)].append(s)

    @staticmethod
    def _cell(lat: float, lon: float) -> Tuple[int, int]:
        return (int(lat // CELL), int(lon // CELL))

    def stations_on_route(
        self,
        points: Sequence[Tuple[float, float]],
        corridor_miles: Optional[float] = None,
    ) -> List[RouteStation]:
        corridor = (
            corridor_miles
            if corridor_miles is not None
            else settings.STATION_CORRIDOR_MILES
        )
        cum = cumulative_miles(points)

        best: Dict[str, Tuple[float, float, Station]] = {}
        for idx, (lat, lon) in enumerate(points):
            base = self._cell(lat, lon)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    for s in self._grid.get((base[0] + dy, base[1] + dx), ()):
                        d = haversine_miles(lat, lon, s.lat, s.lon)
                        if d > corridor:
                            continue
                        prev = best.get(s.id)
                        if prev is None or d < prev[0]:
                            best[s.id] = (d, cum[idx], s)

        result = [
            RouteStation(station=s, route_mile=mile, offset_miles=off)
            for (off, mile, s) in best.values()
        ]
        result.sort(key=lambda rs: rs.route_mile)
        return result


_index: Optional[StationIndex] = None
_lock = threading.Lock()


def _load_stations() -> List[Station]:
    with open(DATA_FILE, encoding="utf-8") as fh:
        raw = json.load(fh)
    return [Station(**row) for row in raw]


def get_station_index() -> StationIndex:
    global _index
    if _index is None:
        with _lock:
            if _index is None:
                _index = StationIndex(_load_stations())
    return _index
