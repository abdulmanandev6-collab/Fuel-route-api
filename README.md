# Fuel Route API

A Django REST API that, given a **start** and **finish** in the USA, returns the
driving route plus the **cost-optimal fuel stops** along it and the **total fuel
cost** for the trip.

Assumptions baked in (configurable via env vars):

| Parameter            | Value     |
| -------------------- | --------- |
| Vehicle range        | 500 miles |
| Fuel economy         | 10 mpg    |
| Tank size (derived)  | 50 gal    |

Fuel prices come from the bundled `routing/data/fuel-prices.csv`
(8,151 rows → 6,738 unique truckstops).

---

## Free third-party APIs used

| Purpose            | Service                              | Key? | Calls per request |
| ------------------ | ------------------------------------ | ---- | ----------------- |
| Routing + geometry | **OSRM** (`router.project-osrm.org`) | none | **1** |
| Endpoint geocoding | **Nominatim** (OpenStreetMap)        | none | 0–2 (skipped if you pass coordinates) |
| Map tiles          | **OpenStreetMap** (Leaflet, browser) | none | n/a |

> The routing API is called **exactly once** per request. Geocoding only
> resolves the two trip endpoints — never the thousands of stations, which are
> geocoded **offline** (see below). Pass `start_lat/lon` + `finish_lat/lon` to
> skip geocoding entirely.

---

## How it works (and why it's fast)

```
start/finish ──► geocode (Nominatim) ──► route (OSRM, 1 call)
                                              │
                                  in-memory station index
                                  (grid spatial lookup)
                                              │
                                  project stations onto route
                                              │
                                  greedy min-cost fuel planner
                                              │
                                          JSON result
```

1. **Offline station geocoding.** `scripts/build_station_cache.py` resolves each
   station's city/state to lat-lon using the free GeoNames data dumps and writes
   a compact `routing/data/stations.json` (committed). The running API loads this
   once into memory — no per-request geocoding of stations, no database.
2. **Station ↔ route matching** uses a 0.1° **grid spatial index**, so finding
   the stations within ~5 miles of a 3,300-mile route takes tens of
   milliseconds.
3. **Fuel planning** uses the continuous-refuel "gas station" greedy: at each
   stop, if a cheaper station is reachable on a full tank, buy just enough to
   reach it; otherwise fill up and roll to the cheapest station in range. The
   destination is modeled as a price-0 stop, so the trip never overbuys —
   **total gallons purchased == distance / 10**. Runs in well under 1 ms.

Typical timing breakdown (cross-country): routing+geocoding (external) ≈ 1.5–3 s,
**all internal work < 90 ms**.

---

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py runserver 127.0.0.1:8011
```

No migrations / database are required (the catalogue is an in-memory JSON).

The committed `routing/data/stations.json` is ready to use. To rebuild it from
the CSV (downloads GeoNames dumps automatically):

```bash
python scripts/build_station_cache.py
```

---

## API

### `GET|POST /api/route`

| Param                       | Description                                  |
| --------------------------- | -------------------------------------------- |
| `start`, `finish`           | Place names, e.g. `Chicago, IL`              |
| `start_lat/lon`, `finish_lat/lon` | Coordinates (skip geocoding)           |
| `geometry`                  | `false` to omit the route polyline           |

**Example**

```bash
curl "http://127.0.0.1:8011/api/route?start=Chicago,IL&finish=Houston,TX&geometry=false"
```

```jsonc
{
  "origin": { "label": "Chicago, ...", "lat": 41.87, "lon": -87.62 },
  "destination": { "label": "Houston, ...", "lat": 29.75, "lon": -95.36 },
  "route": { "distance_miles": 1082.2, "duration_hours": 19.56 },
  "fuel": {
    "vehicle_range_miles": 500.0,
    "mpg": 10.0,
    "total_gallons": 108.219,
    "total_cost": 317.79,
    "stop_count": 5,
    "stops": [
      {
        "name": "DEERFIELD TRAVEL CENTER", "city": "Steele", "state": "MO",
        "price_per_gallon": 2.976, "lat": 36.08, "lon": -89.82,
        "route_mile": 452.2, "miles_off_route": 1.05,
        "gallons": 79.476, "cost": 236.50
      }
      // ...
    ]
  },
  "timings_ms": { "geocode_ms": 1264, "route_ms": 2761, "match_ms": 48, "plan_ms": 0.1 }
}
```

### `GET /map?start=...&finish=...`

A self-contained Leaflet/OpenStreetMap page that draws the **route** and the
**fuel stops** (with price / gallons / cost popups) and a summary panel — handy
for the demo. `GET /` is a small form that links to it.

A Postman collection is included: `postman_collection.json`.

---

## Tests

```bash
python manage.py test routing
```

Covers the planner: exact-gallon accounting (no overbuy), preferring cheaper
stations, single-tank trips, and infeasible-gap / no-station-near-origin errors.

---

## Project layout

```
fuelroute/                 Django project (settings, urls, wsgi)
routing/
  services/
    geocode.py             Nominatim endpoint geocoding
    osrm.py                OSRM routing (1 call)
    geo.py                 haversine + cumulative-distance helpers
    stations.py            in-memory catalogue + grid spatial index
    planner.py             optimal min-cost fuel-stop algorithm
    planner_api.py         orchestration (geocode→route→match→plan)
  templates/routing/       index + Leaflet map
  data/
    fuel-prices.csv        provided dataset
    stations.json          precomputed geocoded catalogue (committed)
  tests.py
scripts/build_station_cache.py   offline CSV → stations.json builder
```
