"""Within-route stretches (SPEC.md section 13): did the stretches of a camera route where fines were concentrated
speed up more than the route's other stretches after fines began?

Owner: the stretches worker. Reads `nbc.study` (event dates, sets, frozen breaks) and never edits it.

Data (data.ny.gov only, User-Agent "nyc-bus-cameras research", no token, ~1 s between requests, aggregates only,
one route at a time; on the first HTTP 429 or 403 every request stops and cache/STOP-DATA-NY-GOV is written):

- stretch speeds: 58t6-89vi (2023-2024) and kufs-yh3x (2025 on), weekday, hours 7-18, grouped by
  (route_id, direction, timepoint_stop_id, next_timepoint_stop_id, year, month) with trip-weighted sums;
- issued violations: kh8p-hcbm, grouped by (bus_route_id, stop_id, bus_stop_latitude, bus_stop_longitude,
  violation_type), first_occurrence in [f, f + 6 months).

CLI: `PYTHONPATH=src python3 -m nbc.stretches pull|analyse|all [--sets primary,heldout]`.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from nbc.study import (ROUTE_ALIASES, SET_A, SET_B, Config, build_events, camera_starts, is_express,  # noqa: F401
                       structural_breaks, load_speeds)

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
CACHE = ROOT / "cache" / "stretches"
STOP_FILE = ROOT / "cache" / "STOP-DATA-NY-GOV"
OTHER_BLOCK_FILES = (ROOT / "data" / "raw" / "BLOCKED.txt",)  # the data worker's own stop file
OUT = ROOT / "results" / "stretches"

BASE = "https://data.ny.gov"
USER_AGENT = "nyc-bus-cameras research"
SLEEP_S = 1.0
TIMEOUT_S = 300
PAGE = 50000

STRETCH_DATASETS = (("58t6-89vi", 2023, 2024), ("kufs-yh3x", 2025, 2100))
VIOLATIONS = "kh8p-hcbm"
DATA_START = pd.Timestamp("2023-01-01")
LAST_COMPLETE_VIOLATION_MONTH = pd.Timestamp("2026-09-01")  # data/README.md: issued records lag from 2026-10

MAX_ASSIGN_M = 150.0
MIN_PRESENCE = 0.80
MIN_WINDOW_MONTHS = 6
PRE_E = (-12, -4)
POST_E = (0, 11)
PLACEBO_LATE = (-8, -4)
PLACEBO_EARLY = (-12, -9)
N_BOOT = 1999
SEED = 20261215
EARTH_R = 6371008.8

# kh8p-hcbm labels per route (data/README.md section 1 and violations_route_first_last.csv, overview table).
# "own": labels whose records belong to the route; "borrowed": labels of a shared corridor whose records may come
# from this route's buses (only records within 150 m of this route's stretches are kept; the rest are not counted
# as unassigned for this route).
VIOLATION_LABELS = {
    "BX28": {"own": ["BX28", "BX28-BX38"], "borrowed": ["BX38"]},
    "BX38": {"own": ["BX38", "BX28-BX38"], "borrowed": ["BX28"]},
    "B82+": {"own": ["B82+", "B82"], "borrowed": []},
    "BX6+": {"own": ["BX6+", "BX6"], "borrowed": []},
    "Q10": {"own": ["Q10", "Q10/Q80"], "borrowed": []},
    "Q80": {"own": ["Q80", "Q10/Q80"], "borrowed": []},
    "BX22": {"own": ["BX22", "BX12/BX22"], "borrowed": []},
    "Q44+": {"own": ["Q44+", "Q44?+"], "borrowed": []},
    # overview table: "B25, B26 - Fulton St/Classon Av & Johnson St/Cadman Plz W - all types - label B25"
    "B26": {"own": ["B26"], "borrowed": ["B25"]},
    # data/README.md: "B35 bus-lane violations on Church Av are wrongly labelled S46" (MTA note, not corrected)
    "B35": {"own": ["B35"], "borrowed": ["S46"]},
    # overview table: "BX35, BX36 - west of Washington Bridge - either label"
    "BX35": {"own": ["BX35"], "borrowed": ["BX36"]},
    "BX36": {"own": ["BX36"], "borrowed": ["BX35"]},
    # overview table: "M101, M60 SBS - 125 St between 3 Av and Amsterdam Av - M60+ from 9/30/24 - 3/18/25"
    "M101": {"own": ["M101"], "borrowed": ["M60+"]},
    "M60+": {"own": ["M60+"], "borrowed": ["M101"]},
    # overview table: "M2, M4 - Madison/5th Av 32-110 St - label M2"
    "M4": {"own": ["M4"], "borrowed": ["M2"]},
    "M100": {"own": ["M100"], "borrowed": ["M101"]},
}


class SourceBlocked(RuntimeError):
    pass


# ================================================================================================ HTTP (data.ny.gov)

_session = None
_last = [0.0]
N_REQUESTS = [0]


def _blocked() -> Path | None:
    for p in (STOP_FILE, *OTHER_BLOCK_FILES):
        if p.exists():
            return p
    return None


def _record_stop(url: str, status: int, text: str) -> None:
    STOP_FILE.parent.mkdir(parents=True, exist_ok=True)
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    STOP_FILE.write_text(f"{now}\nHTTP {status} from data.ny.gov\nURL: {url}\nBody (first 500 chars):\n{text[:500]}\n")


def http_get(url: str, params: dict | None = None, retries: int = 2) -> bytes:
    """GET from data.ny.gov with the project User-Agent; ~1 s pacing; stop for good on 429/403."""
    global _session
    import requests

    if not url.startswith(BASE + "/"):
        raise ValueError(f"only data.ny.gov is allowed, got {url}")
    b = _blocked()
    if b is not None:
        raise SourceBlocked(f"refusing to fetch: {b} exists")
    if _session is None:
        _session = requests.Session()
        _session.headers["User-Agent"] = USER_AGENT
    attempt = 0
    while True:
        wait = _last[0] + SLEEP_S - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        attempt += 1
        try:
            N_REQUESTS[0] += 1
            r = _session.get(url, params=params, timeout=TIMEOUT_S)
        except (requests.Timeout, requests.ConnectionError) as e:
            _last[0] = time.monotonic()
            if attempt > retries:
                raise
            print(f"  network error ({e.__class__.__name__}), retry {attempt}", file=sys.stderr)
            time.sleep(10 * attempt)
            continue
        _last[0] = time.monotonic()
        if r.status_code in (429, 403):
            _record_stop(r.url, r.status_code, r.text)
            raise SourceBlocked(f"HTTP {r.status_code} from {r.url}")
        if r.status_code >= 500 and attempt <= retries:
            print(f"  HTTP {r.status_code}, retry {attempt}: {r.text[:200]}", file=sys.stderr)
            time.sleep(15 * attempt)
            continue
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code} from {r.url}: {r.text[:500]}")
        return r.content


def soql(dataset: str, query: str) -> list[dict]:
    """Run a SoQL $query (must contain ORDER BY, no LIMIT) against /resource/<id>.csv, paging if needed."""
    url = f"{BASE}/resource/{dataset}.csv"
    rows: list[dict] = []
    offset = 0
    while True:
        content = http_get(url, {"$query": f"{query} LIMIT {PAGE} OFFSET {offset}"})
        chunk = list(csv.DictReader(io.StringIO(content.decode("utf-8"))))
        rows.extend(chunk)
        if len(chunk) < PAGE:
            return rows
        offset += PAGE
