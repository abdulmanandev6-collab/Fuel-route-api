from __future__ import annotations

import csv
import io
import json
import os
import statistics
import urllib.request
import zipfile
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
GEO_DIR = os.path.join(HERE, "geonames")
CSV_PATH = os.path.join(PROJECT, "routing", "data", "fuel-prices.csv")
OUT_PATH = os.path.join(PROJECT, "routing", "data", "stations.json")

GEONAMES = {
    "US.txt": "https://download.geonames.org/export/dump/US.zip",
    "cities500.txt": "https://download.geonames.org/export/dump/cities500.zip",
}

STATE_CENTROIDS = {
    "AL": (32.8, -86.8), "AK": (64.0, -152.0), "AZ": (34.2, -111.7),
    "AR": (34.9, -92.4), "CA": (37.2, -119.4), "CO": (39.0, -105.5),
    "CT": (41.6, -72.7), "DE": (39.0, -75.5), "FL": (28.6, -82.4),
    "GA": (32.6, -83.4), "HI": (20.3, -156.4), "ID": (44.4, -114.6),
    "IL": (40.0, -89.2), "IN": (39.9, -86.3), "IA": (42.0, -93.5),
    "KS": (38.5, -98.4), "KY": (37.5, -85.3), "LA": (31.0, -92.0),
    "ME": (45.4, -69.2), "MD": (39.0, -76.8), "MA": (42.3, -71.8),
    "MI": (44.3, -85.4), "MN": (46.3, -94.3), "MS": (32.7, -89.7),
    "MO": (38.4, -92.5), "MT": (47.0, -109.6), "NE": (41.5, -99.8),
    "NV": (39.3, -116.6), "NH": (43.7, -71.6), "NJ": (40.2, -74.7),
    "NM": (34.4, -106.1), "NY": (42.9, -75.5), "NC": (35.6, -79.4),
    "ND": (47.4, -100.5), "OH": (40.3, -82.8), "OK": (35.6, -97.5),
    "OR": (44.0, -120.6), "PA": (40.9, -77.8), "RI": (41.7, -71.6),
    "SC": (33.9, -80.9), "SD": (44.4, -100.2), "TN": (35.9, -86.4),
    "TX": (31.5, -99.3), "UT": (39.3, -111.7), "VT": (44.1, -72.7),
    "VA": (37.5, -78.9), "WA": (47.4, -120.5), "WV": (38.6, -80.6),
    "WI": (44.6, -89.9), "WY": (43.0, -107.6),
    "AB": (53.9, -116.6), "BC": (53.7, -125.0), "MB": (53.8, -98.8),
    "NB": (46.5, -66.4), "NS": (45.0, -63.0), "ON": (50.0, -85.0),
    "QC": (52.0, -71.0), "SK": (54.0, -106.0), "YT": (63.0, -135.0),
}


def _download(name: str, url: str) -> str:
    os.makedirs(GEO_DIR, exist_ok=True)
    dest = os.path.join(GEO_DIR, name)
    if os.path.exists(dest):
        return dest
    print(f"  downloading {url} ...")
    with urllib.request.urlopen(url, timeout=180) as resp:
        blob = resp.read()
    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        zf.extract(name, GEO_DIR)
    return dest


def build_city_lookup() -> dict:
    lookup: dict = {}

    def ingest(path: str, countries: set):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                p = line.rstrip("\n").split("\t")
                if len(p) < 11 or p[8] not in countries:
                    continue
                if p[6] != "P":
                    continue
                try:
                    lat, lon = float(p[4]), float(p[5])
                except ValueError:
                    continue
                admin1 = p[10]
                for nm in {p[1].lower(), p[2].lower()}:
                    lookup.setdefault((nm, admin1), (lat, lon))

    ingest(_download("US.txt", GEONAMES["US.txt"]), {"US"})
    ingest(_download("cities500.txt", GEONAMES["cities500.txt"]), {"CA"})
    return lookup


def main() -> None:
    print("Building city coordinate lookup from GeoNames ...")
    lookup = build_city_lookup()
    print(f"  {len(lookup):,} city/state keys")

    grouped: dict = defaultdict(lambda: {"prices": [], "row": None})
    with open(CSV_PATH, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            try:
                price = float(row["Retail Price"])
            except (TypeError, ValueError):
                continue
            key = row["OPIS Truckstop ID"].strip()
            grouped[key]["prices"].append(price)
            if grouped[key]["row"] is None:
                grouped[key]["row"] = row

    stations = []
    fallback = 0
    for opis_id, data in grouped.items():
        row = data["row"]
        city = row["City"].strip()
        state = row["State"].strip()
        coord = lookup.get((city.lower(), state))
        if coord is None:
            coord = STATE_CENTROIDS.get(state)
            fallback += 1
            if coord is None:
                continue
            approx = True
        else:
            approx = False
        stations.append(
            {
                "id": opis_id,
                "name": row["Truckstop Name"].strip(),
                "address": row["Address"].strip(),
                "city": city,
                "state": state,
                "price": round(statistics.mean(data["prices"]), 4),
                "lat": round(coord[0], 5),
                "lon": round(coord[1], 5),
                "approx": approx,
            }
        )

    stations.sort(key=lambda s: (s["state"], s["city"]))
    with open(OUT_PATH, "w", encoding="utf-8") as fh:
        json.dump(stations, fh)

    precise = len(stations) - fallback
    print(f"Wrote {len(stations):,} stations -> {OUT_PATH}")
    print(f"  precise geocode: {precise:,}  |  state-centroid fallback: {fallback:,}")


if __name__ == "__main__":
    main()
