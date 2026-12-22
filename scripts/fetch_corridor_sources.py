"""Download the corridor-wide raw sources: kelurahan polygons, OSM flood layers and FABDEM.

Each file is saved once with a .meta.json (URL, query, time, SHA-256). Existing files are
kept, because raw snapshots are immutable. Per-kelurahan RW boundaries and OSM roads are
fetched later by run_corridor.py inputs.
"""

import argparse
import sys
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from urllib.request import Request, urlopen

try:
    from . import fetch_admin_boundaries
    from ._common import DATA, FABDEM_TILE, get_json, save_snapshot
    from .run_corridor import ENDPOINTS
except ImportError:
    import fetch_admin_boundaries
    from _common import DATA, FABDEM_TILE, get_json, save_snapshot
    from run_corridor import ENDPOINTS

BBOX = (-6.38, 106.80, -6.17, 106.92)  # south, west, north, east around the Jakarta Timur Ciliwung
FABDEM_URL = (
    "https://huggingface.co/buckets/links-ads/fabdem/resolve/tiles/"
    "S10E100-N00E110_FABDEM_V1-2/S07E106_FABDEM_V1-2.tif"
)


def corridor_query(bbox=BBOX):
    box = ",".join(f"{value:.2f}" for value in bbox)
    return (
        f'[out:json][timeout:100];(way["waterway"="river"]["name"~"[Ll]iwung"]({box});'
        f'way["man_made"="embankment"]({box});nwr["flood_prone"="yes"]({box}););out geom;'
    )


def fetch_corridor_osm(date, wait=45):
    path = DATA / f"raw/osm/corridor_flood_{date}.json"
    if path.exists():
        return f"kept {path}"
    query = corridor_query()
    for attempt, endpoint in enumerate(ENDPOINTS):
        try:
            data, raw, url = get_json(
                endpoint, payload=urlencode({"data": query}).encode(), timeout=150
            )
            if data.get("remark"):
                raise ValueError(f"incomplete response: {data['remark']}")
            break
        except (OSError, ValueError) as error:
            print(f"{endpoint}: {error}", file=sys.stderr)
            if attempt == len(ENDPOINTS) - 1:
                raise
            time.sleep(wait)
    save_snapshot(
        path,
        raw,
        url=url,
        query=query,
        bbox_4326=list(BBOX),
        attribution="© OpenStreetMap contributors, ODbL",
        element_count=len(data["elements"]),
        contents="Ciliwung waterway=river ways, man_made=embankment ways, flood_prone=yes features",
    )
    return f"saved {path} ({len(data['elements'])} elements)"


def fetch_fabdem():
    path = DATA / FABDEM_TILE
    if path.exists():
        return f"kept {path}"
    request = Request(FABDEM_URL, headers={"User-Agent": "MelayuSiaga-GIS/1.0 (academic)"})
    with urlopen(request, timeout=300) as response:
        raw = response.read()
    if not raw.startswith((b"II*\x00", b"MM\x00*")):
        raise ValueError(f"{FABDEM_URL} did not return a GeoTIFF")
    save_snapshot(
        path,
        raw,
        url=FABDEM_URL,
        product="FABDEM (Forest And Buildings removed Copernicus DEM) v1-2",
        license="CC BY-NC-SA 4.0",
        citation="Hawker et al. 2022, DOI 10.5523/bris.s5hqmjcdj8yo2ibzi9b4ew3sn",
    )
    return f"saved {path} ({len(raw):,} bytes)"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--date", default=datetime.now(timezone(timedelta(hours=7))).strftime("%Y%m%d")
    )
    args = parser.parse_args(argv)

    def fetch_locator():
        locator = DATA / f"raw/admin/jakarta_timur_kelurahan_{args.date}.geojson"
        if locator.exists():
            return f"kept {locator}"
        fetch_admin_boundaries.main(["--locator-only", "--date", args.date])
        return f"saved {locator}"

    failed = []
    for name, fetch in (
        ("DKI kelurahan", fetch_locator),
        ("OSM corridor", lambda: fetch_corridor_osm(args.date)),
        ("FABDEM", fetch_fabdem),
    ):
        try:
            print(fetch())
        except (OSError, ValueError) as error:
            failed.append(name)
            print(f"{name} FAILED: {error}", file=sys.stderr)
    if failed:
        sys.exit(f"fetch_corridor_sources: failed {', '.join(failed)}; run it again later")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError) as error:
        sys.exit(f"fetch_corridor_sources: {error}")
