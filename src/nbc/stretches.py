"""Within-route stretches (SPEC.md section 13): did the stretches of a camera route where fines were concentrated
speed up more than the route's other stretches after fines began?

Owner: the stretches worker. Reads `nbc.study` (event dates, sets, frozen breaks) and never edits it.

Data (data.ny.gov only, User-Agent "nyc-bus-cameras research", no token, ~1 s between requests, aggregates only,
one route at a time; on the first HTTP 429 or 403 every request stops and cache/STOP-DATA-NY-GOV is written):

- stretch speeds: 58t6-89vi (2023-2024) and kufs-yh3x (2025 on), weekday, hours 7-18, grouped by
  (route_id, direction, timepoint_stop_id, next_timepoint_stop_id, year, month) with trip-weighted sums;
- issued violations: kh8p-hcbm, grouped by (bus_route_id, stop_id, bus_stop_latitude, bus_stop_longitude,
  violation_type), first_occurrence in [f, f + 6 months) (the frozen selection) and, since breaker round 2, in the
  warning months [s, f) (the warning-month selection; User-Agent "nyc-bus-cameras-study", cache violwarn_*).

"Busy" stretches are ranked four ways (SELECTIONS): the frozen SPEC 13 ranking (f..f+5 fines per mile, inside the
outcome window), and warning-month records and/or per-bus-trip-mile normalisation, which keep the ranking out of
the outcome window and remove bus-trip exposure. Every check runs for the frozen and the warning trip-mile ranking.
The stretch dataset switch at 2025-01 (58t6-89vi -> kufs-yh3x) is quantified and checked (same-dataset windows, a
per-stretch level link).

CLI: `PYTHONPATH=src python3 -m nbc.stretches pull|analyse|all [--group primary,heldout]`.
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
# the warning-month violation pull (added after breaker round 2, finding 5) was run under this plain User-Agent, as
# the coordinator asked; it is sent per request and recorded in each cache sidecar
WARNING_PULL_USER_AGENT = "nyc-bus-cameras-study"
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
PATH_CHANGE_RATIO = 1.10  # check only: a stretch whose monthly road distance varies by more than 10% changed path
# The stretch speeds change dataset at 2025-01 (58t6-89vi to kufs-yh3x). Checks only: same-dataset windows, and a
# level link per stretch from the two months either side of the switch.
STRETCH_DATASET_SWITCH = pd.Timestamp("2025-01-01")
SWITCH_OLD_MONTHS = (pd.Timestamp("2024-11-01"), pd.Timestamp("2024-12-01"))
SWITCH_NEW_MONTHS = (pd.Timestamp("2025-01-01"), pd.Timestamp("2025-02-01"))
# How stretches are ranked "high"/"low" within a route: (violation window, normalisation).
#  frozen            SPEC 13 as frozen: issued records in f..f+5 (inside the outcome window e = 0..11) per mile
#  frozen_trip_mile  the same records per 1,000 bus trip-miles (exposure only)
#  warning_mile      issued records in the warning months s..f-1 (e = -2, -1; in neither mean) per mile
#  warning_trip_mile the warning-month records per 1,000 bus trip-miles: the selection added after breaker round 2
SELECTIONS = {
    "frozen": ("f_to_f5", "mile"),
    "frozen_trip_mile": ("f_to_f5", "trip_mile"),
    "warning_mile": ("warning", "mile"),
    "warning_trip_mile": ("warning", "trip_mile"),
}
TRIP_MILES_UNIT = 1000.0
# check only: a stretch with fewer than this share of its route's median trips is a branch or short-turn variant;
# fines placed on it by the nearest-line rule were mostly captured by buses on the main path nearby, so dividing by
# its own trips inflates its trip-mile intensity
LOW_TRIP_SHARE = 0.25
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
    STOP_FILE.write_text(f"{now}\nHTTP {status} from data.ny.gov\nURL: {url}\nBody (first 500 chars):\n{text[:500]}\n",
                         encoding="utf-8")


def http_get(url: str, params: dict | None = None, retries: int = 2, user_agent: str | None = None) -> bytes:
    """GET from data.ny.gov with the project User-Agent (or `user_agent`); ~1 s pacing; stop for good on 429/403."""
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
            if user_agent:
                r = _session.get(url, params=params, timeout=TIMEOUT_S, headers={"User-Agent": user_agent})
            else:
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


def soql(dataset: str, query: str, user_agent: str | None = None) -> list[dict]:
    """Run a SoQL $query (must contain ORDER BY, no LIMIT) against /resource/<id>.csv, paging if needed."""
    url = f"{BASE}/resource/{dataset}.csv"
    rows: list[dict] = []
    offset = 0
    while True:
        content = http_get(url, {"$query": f"{query} LIMIT {PAGE} OFFSET {offset}"}, user_agent=user_agent)
        chunk = list(csv.DictReader(io.StringIO(content.decode("utf-8"))))
        rows.extend(chunk)
        if len(chunk) < PAGE:
            return rows
        offset += PAGE


def _safe(route: str) -> str:
    return route.replace("+", "plus").replace("/", "_")


def _q(s: str) -> str:
    return " ".join(s.split())


def add_months(m: pd.Timestamp, k: int) -> pd.Timestamp:
    return (pd.Timestamp(m).to_period("M") + k).to_timestamp()


def month_index(m: pd.Timestamp) -> int:
    m = pd.Timestamp(m)
    return m.year * 12 + m.month - 1


# ================================================================================================ windows (breaks)

def allowed_window(f: pd.Timestamp, break_months=(), cbd: bool = False,
                   data_start: pd.Timestamp = DATA_START, data_end: pd.Timestamp | None = None,
                   e_range: tuple = (PRE_E[0], POST_E[1]),
                   cbd_from: pd.Timestamp = pd.Timestamp("2025-01-01")) -> dict[int, pd.Timestamp]:
    """Event times e (in e_range) whose month f + e may be used, under the frozen breaks of SPEC section 7.

    A month is usable if it lies in [data_start, data_end], is not a break month, is not a CBD route's month from
    2025-01, and no break month lies between it and f (inclusive): pre and post months must sit in the same
    series segment as the event month f. If f is itself a break month, nothing is usable.
    """
    f = pd.Timestamp(f)
    bks = sorted({pd.Timestamp(b) for b in break_months})
    out = {}
    for e in range(e_range[0], e_range[1] + 1):
        m = add_months(f, e)
        if m < data_start or (data_end is not None and m > data_end):
            continue
        if cbd and m >= cbd_from:
            continue
        lo, hi = min(m, f), max(m, f)
        if any(lo <= b <= hi for b in bks):
            continue
        out[e] = m
    return out


def window_counts(allowed: dict[int, pd.Timestamp]) -> tuple[int, int]:
    pre = sum(1 for e in allowed if PRE_E[0] <= e <= PRE_E[1])
    post = sum(1 for e in allowed if POST_E[0] <= e <= POST_E[1])
    return pre, post


# ================================================================================================ geometry

def local_xy(lat, lon, lat0: float, lon0: float):
    """Local equirectangular projection in metres around (lat0, lon0)."""
    lat = np.asarray(lat, dtype=float)
    lon = np.asarray(lon, dtype=float)
    x = np.radians(lon - lon0) * EARTH_R * math.cos(math.radians(lat0))
    y = np.radians(lat - lat0) * EARTH_R
    return x, y


def point_segment_distance(px, py, ax, ay, bx, by):
    """Distance (same units) from point(s) P to segment AB; vectorised over P or over segments."""
    px, py, ax, ay, bx, by = (np.asarray(v, dtype=float) for v in (px, py, ax, ay, bx, by))
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    with np.errstate(invalid="ignore", divide="ignore"):
        t = np.where(L2 > 0, ((px - ax) * dx + (py - ay) * dy) / np.where(L2 > 0, L2, 1.0), 0.0)
    t = np.clip(t, 0.0, 1.0)
    cx, cy = ax + t * dx, ay + t * dy
    return np.hypot(px - cx, py - cy)


def assign_points(points: pd.DataFrame, segs: pd.DataFrame, max_m: float = MAX_ASSIGN_M,
                  by_direction: bool = False) -> pd.DataFrame:
    """Nearest stretch for each point within max_m metres.

    points: columns lat, lon (+ anything). segs: columns key, direction, lat0, lon0, lat1, lon1.
    Returns points with `key` (None if none within max_m or no coordinates) and `dist_m`. With by_direction=True,
    each point is assigned once per direction (rows repeated per direction): the nearest stretch of that direction.
    """
    pts = points.reset_index(drop=True).copy()
    sg = segs.dropna(subset=["lat0", "lon0", "lat1", "lon1"]).reset_index(drop=True)
    lat_ref = float(np.nanmean(np.r_[sg["lat0"].values, sg["lat1"].values])) if len(sg) else 40.7
    lon_ref = float(np.nanmean(np.r_[sg["lon0"].values, sg["lon1"].values])) if len(sg) else -73.9
    ax, ay = local_xy(sg["lat0"], sg["lon0"], lat_ref, lon_ref)
    bx, by = local_xy(sg["lat1"], sg["lon1"], lat_ref, lon_ref)
    plat = pd.to_numeric(pts["lat"], errors="coerce").to_numpy(dtype=float) if len(pts) else np.array([])
    plon = pd.to_numeric(pts["lon"], errors="coerce").to_numpy(dtype=float) if len(pts) else np.array([])
    has = np.isfinite(plat) & np.isfinite(plon)
    px, py = local_xy(plat, plon, lat_ref, lon_ref)
    seg_keys = sg["key"].to_numpy(dtype=object)
    groups = [(None, np.arange(len(sg)))]
    if by_direction:
        groups = [(d, np.flatnonzero(sg["direction"].values == d)) for d in sorted(sg["direction"].unique())]
    out = []
    for d, idx in groups:
        keys = np.full(len(pts), None, dtype=object)
        dists = np.full(len(pts), np.nan)
        if len(idx) and has.any():
            # points (rows) x stretches (columns); argmin takes the first of equal distances, as a loop would
            dd = point_segment_distance(px[has][:, None], py[has][:, None], ax[idx][None, :], ay[idx][None, :],
                                        bx[idx][None, :], by[idx][None, :])
            j = np.argmin(dd, axis=1)
            dmin = dd[np.arange(len(j)), j]
            keys[has] = np.where(dmin <= max_m, seg_keys[idx][j], None)
            dists[has] = dmin
        o = pts.copy()
        o["key"] = keys
        o["dist_m"] = dists
        if by_direction:
            o["assign_direction"] = d
        out.append(o)
    return pd.concat(out, ignore_index=True) if out else pts.assign(key=None, dist_m=np.nan)


# ================================================================================================ route statistics

def split_high_low(intensity: pd.Series) -> pd.Series:
    """'high' if intensity > the route median, else 'low' (ties at the median go to low)."""
    med = float(np.median(intensity.values))
    return pd.Series(np.where(intensity.values > med, "high", "low"), index=intensity.index)


def route_statistic(st: pd.DataFrame, col: str = "delta", weight: str | None = "miles") -> float:
    """D_r = mean col over high stretches - mean col over low stretches (weighted by `weight` if given)."""
    out = []
    for g in ("high", "low"):
        x = st[st["group"] == g]
        x = x[np.isfinite(x[col])]
        if len(x) == 0:
            return np.nan
        if weight:
            w = x[weight].values.astype(float)
            out.append(float(np.sum(w * x[col].values) / np.sum(w)))
        else:
            out.append(float(x[col].mean()))
    return out[0] - out[1]


def demeaned_slope(df: pd.DataFrame, y: str = "delta", x: str = "log1p_intensity", by: str = "route") -> float:
    d = df[np.isfinite(df[y]) & np.isfinite(df[x])]
    yd = d[y] - d.groupby(by)[y].transform("mean")
    xd = d[x] - d.groupby(by)[x].transform("mean")
    den = float((xd * xd).sum())
    return float((xd * yd).sum() / den) if den > 0 else np.nan


def bootstrap_routes(routes: list[str], stat, n_boot: int = N_BOOT, seed: int = SEED) -> dict:
    """Route-level bootstrap (resample routes with replacement). stat(list_of_routes) -> float."""
    rng = np.random.default_rng(seed)
    est = stat(routes)
    draws = []
    n = len(routes)
    for _ in range(n_boot):
        pick = [routes[i] for i in rng.integers(0, n, n)]
        v = stat(pick)
        if np.isfinite(v):
            draws.append(v)
    draws = np.array(draws)
    lo, hi = (np.percentile(draws, [2.5, 97.5]) if len(draws) else (np.nan, np.nan))
    return {"est": est, "lo": float(lo), "hi": float(hi), "n_draws": int(len(draws))}


def pct(x: float) -> float:
    return 100.0 * (math.exp(x) - 1.0) if x is not None and np.isfinite(x) else float("nan")


# ================================================================================================ routes

STRETCH_DATA_END = pd.Timestamp("2026-11-01")  # last month in kufs-yh3x on 2026-12-15 (checked on B41)


def route_table(cfg: Config | None = None) -> pd.DataFrame:
    """Primary (sets A + B) and held-out (H) events with the frozen breaks that touch each route."""
    cfg = cfg or Config()
    st = camera_starts(cfg)
    ev = pd.concat([build_events(st, "AB"), build_events(st, "H")], ignore_index=True)
    speeds = load_speeds(cfg)
    boro = speeds.groupby("route")["borough"].agg(lambda x: x.mode().iloc[0])
    brk: dict[str, set] = {}
    for b in structural_breaks(speeds):
        for r in b["routes"]:
            brk.setdefault(r, set()).add(pd.Timestamp(b["date"]).to_period("M").to_timestamp())
    cbd = pd.read_csv(DATA / "route_cbd_share.csv", dtype={"route_id": str})
    cbd["route_id"] = cbd["route_id"].replace(ROUTE_ALIASES)
    cbd_routes = set(cbd.loc[cbd["cbd_share"] >= cfg.cbd_share_threshold, "route_id"])
    rows = []
    for _, e in ev.iterrows():
        r = e["route"]
        rows.append(dict(route=r, set=e["set"], program=e["program"], group="primary" if e["set"] in ("A", "B") else "heldout",
                         f=e["event_month"], s=e["camera_month"], b=e["ref_month"], censor_from=e["censor_from"],
                         borough=boro.get(r, ""), cbd=r in cbd_routes,
                         breaks=sorted(m for m in brk.get(r, set()) if m >= pd.Timestamp("2022-12-01"))))
    return pd.DataFrame(rows)


def stretch_dataset(m) -> str:
    """Which stretch dataset holds month m."""
    return "58t6-89vi" if pd.Timestamp(m) < STRETCH_DATASET_SWITCH else "kufs-yh3x"


def route_window(meta, use_censor: bool = True, same_dataset: bool = False) -> dict[int, pd.Timestamp]:
    """Usable event months. same_dataset (a check) keeps only months in the same stretch dataset as f."""
    end = STRETCH_DATA_END
    if use_censor and pd.notna(meta["censor_from"]):
        end = min(end, add_months(meta["censor_from"], -1))
    al = allowed_window(meta["f"], meta["breaks"], meta["cbd"], DATA_START, end)
    if same_dataset:
        src = stretch_dataset(meta["f"])
        al = {e: m for e, m in al.items() if stretch_dataset(m) == src}
    return al


def a_priori(meta, use_censor: bool = True) -> tuple[bool, str]:
    """Can the route qualify at all, before any pull (calendar, breaks, CBD, ACE censor, data range)?
    The reason names each constraint whose removal alone would add usable months."""
    end = STRETCH_DATA_END
    censor = use_censor and pd.notna(meta["censor_from"])
    if censor:
        end = min(end, add_months(meta["censor_from"], -1))
    base = dict(f=meta["f"], break_months=meta["breaks"], cbd=meta["cbd"], data_start=DATA_START, data_end=end)
    pre, post = window_counts(allowed_window(**base))
    if pre >= MIN_WINDOW_MONTHS and post >= MIN_WINDOW_MONTHS:
        return True, ""
    far_past, far_future = pd.Timestamp("2000-01-01"), pd.Timestamp("2100-01-01")
    tests = [("stretch data start 2023-01", dict(data_start=far_past)),
             ("CBD route: months from 2025-01 dropped", dict(cbd=False)),
             ("frozen break(s) " + ",".join(m.strftime("%Y-%m") for m in meta["breaks"]), dict(break_months=())),
             (f"ACE start {meta['censor_from']:%Y-%m} ends the ABLE event" if censor else "",
              dict(data_end=STRETCH_DATA_END)),
             ("stretch data end 2026-11" if not censor else "", dict(data_end=far_future))]
    why = []
    for label, change in tests:
        if not label:
            continue
        p2, q2 = window_counts(allowed_window(**{**base, **change}))
        if (pre < MIN_WINDOW_MONTHS and p2 > pre) or (post < MIN_WINDOW_MONTHS and q2 > post):
            why.append(label)
    return False, f"usable months pre {pre}, post {post} (need {MIN_WINDOW_MONTHS} each): " + "; ".join(why)


# ================================================================================================ pulls

def _read_cache(path: Path) -> pd.DataFrame:
    try:
        return pd.read_csv(path, dtype=str, keep_default_na=False)
    except pd.errors.EmptyDataError:  # a query that returned no rows
        return pd.DataFrame()


def _cached(path: Path, dataset: str, query: str, user_agent: str | None = None) -> pd.DataFrame:
    if path.exists():
        return _read_cache(path)
    rows = soql(dataset, query, user_agent=user_agent)
    path.parent.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(rows)
    df.to_csv(path, index=False, lineterminator="\n")
    path.with_suffix(".json").write_text(json.dumps({
        "dataset": dataset, "query": query, "rows": len(df),
        "pulled_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "user_agent": user_agent or USER_AGENT}, indent=1), encoding="utf-8")
    return _read_cache(path)


def stretch_query(route: str, y0: int, y1: int) -> str:
    return _q(f"""SELECT route_id, direction, timepoint_stop_id, next_timepoint_stop_id, year, month,
        sum(road_distance * bus_trip_count) AS dist_x_trips, sum(average_travel_time * bus_trip_count) AS min_x_trips,
        sum(bus_trip_count) AS trips, count(*) AS n_rows, min(road_distance) AS road_distance_min,
        max(road_distance) AS road_distance_max, min(timepoint_stop_latitude) AS lat0,
        min(timepoint_stop_longitude) AS lon0, min(next_timepoint_stop_latitude) AS lat1,
        min(next_timepoint_stop_longitude) AS lon1, min(timepoint_stop_name) AS name0,
        min(next_timepoint_stop_name) AS name1
        WHERE route_id = '{route}' AND year BETWEEN {y0} AND {y1} AND hour_of_day BETWEEN 7 AND 18
        AND day_of_week NOT IN ('Saturday', 'Sunday')
        GROUP BY route_id, direction, timepoint_stop_id, next_timepoint_stop_id, year, month
        ORDER BY direction, timepoint_stop_id, next_timepoint_stop_id, year, month""")


def pull_stretches(meta, use_censor: bool = True) -> pd.DataFrame:
    """Stretch-month rows for the route over the years its (uncensored) window touches."""
    f = meta["f"]
    m0 = max(add_months(f, PRE_E[0]), DATA_START)
    m1 = min(add_months(f, POST_E[1]), STRETCH_DATA_END)
    parts = []
    for ds, ya, yb in STRETCH_DATASETS:
        y0, y1 = max(ya, m0.year), min(yb, m1.year)
        if y0 > y1:
            continue
        path = CACHE / f"stretch_{ds}_{_safe(meta['route'])}_{y0}_{y1}.csv"
        d = _cached(path, ds, stretch_query(meta["route"], y0, y1))
        d["dataset"] = ds
        parts.append(d)
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def violation_labels(route: str) -> dict:
    return VIOLATION_LABELS.get(route, {"own": [route], "borrowed": []})


def violation_query(labels: list[str], m0: pd.Timestamp, m1: pd.Timestamp) -> str:
    lab = ", ".join(f"'{x}'" for x in labels)
    return _q(f"""SELECT bus_route_id, stop_id, bus_stop_latitude, bus_stop_longitude, violation_type, count(*) AS n
        WHERE bus_route_id IN ({lab}) AND violation_status = 'VIOLATION ISSUED'
        AND first_occurrence >= '{m0:%Y-%m-%d}T00:00:00' AND first_occurrence < '{m1:%Y-%m-%d}T00:00:00'
        GROUP BY bus_route_id, stop_id, bus_stop_latitude, bus_stop_longitude, violation_type
        ORDER BY bus_route_id, stop_id, bus_stop_latitude, bus_stop_longitude, violation_type""")


def pull_violations(meta) -> pd.DataFrame:
    lab = violation_labels(meta["route"])
    labels = lab["own"] + lab["borrowed"]
    m0, m1 = meta["f"], add_months(meta["f"], 6)
    path = CACHE / f"viol_{_safe(meta['route'])}_{m0:%Y-%m}.csv"
    return _cached(path, VIOLATIONS, violation_query(labels, m0, m1))


def warning_window(meta) -> tuple[pd.Timestamp, pd.Timestamp]:
    """[s, f): the warning months, camera start s to the month before the first-fine month f (e = -2, -1 for every
    route here). The month before s is the reference month b, with no camera records by construction (SPEC 3)."""
    return pd.Timestamp(meta["s"]), pd.Timestamp(meta["f"])


def warning_violation_path(meta) -> Path:
    s, f = warning_window(meta)
    return CACHE / f"violwarn_{_safe(meta['route'])}_{s:%Y-%m}_{f:%Y-%m}.csv"


def pull_warning_violations(meta) -> pd.DataFrame:
    """Issued records in the warning months [s, f), per stop and type: the same query form as the f..f+5 pull."""
    lab = violation_labels(meta["route"])
    s, f = warning_window(meta)
    return _cached(warning_violation_path(meta), VIOLATIONS, violation_query(lab["own"] + lab["borrowed"], s, f),
                   user_agent=WARNING_PULL_USER_AGENT)


def pull_all(routes: pd.DataFrame, log=print) -> dict:
    """Pull stretch and violation aggregates (f..f+5 and the warning months s..f-1) for every route that can
    qualify (with or without the ACE censor). One route at a time; cached files are not requested again. On the
    first HTTP 429 or 403 every request stops (the stop file is written) and the routes not done are listed."""
    status = {"pulled": [], "skipped": {}, "failed": {}, "warning_pulled": [], "warning_not_pulled": []}
    todo = []
    for _, meta in routes.iterrows():
        ok, why = a_priori(meta, True)
        ok2, _ = a_priori(meta, False)
        if not (ok or ok2):
            status["skipped"][meta["route"]] = why
            continue
        todo.append(meta)
    for i, meta in enumerate(todo):
        t = time.time()
        try:
            sp = pull_stretches(meta)
            vi = pull_violations(meta)
            vw = pull_warning_violations(meta)
        except SourceBlocked as e:
            status["failed"][meta["route"]] = str(e)
            log(f"STOP: {e}")
            status["blocked"] = str(e)
            status["warning_not_pulled"] = [m["route"] for m in todo[i:] if not warning_violation_path(m).exists()]
            break
        except Exception as e:  # keep going with other routes; reported
            status["failed"][meta["route"]] = f"{e.__class__.__name__}: {e}"[:300]
            log(f"{meta['route']}: FAILED {e}")
            if not warning_violation_path(meta).exists():
                status["warning_not_pulled"].append(meta["route"])
            continue
        status["pulled"].append(meta["route"])
        status["warning_pulled"].append(meta["route"])
        log(f"{meta['route']} ({meta['set']}): {len(sp)} stretch rows, {len(vi)} violation rows (f..f+5), "
            f"{len(vw)} warning-month violation rows, {time.time() - t:.0f}s")
    return status


# ================================================================================================ analysis

def prepare_stretch_rows(raw: pd.DataFrame) -> pd.DataFrame:
    """Raw aggregate rows -> one row per stretch-month with log speed y (trip-weighted: sum(d*n)/sum(t*n))."""
    if raw.empty:
        return raw
    d = raw.copy()
    num = ["dist_x_trips", "min_x_trips", "trips", "n_rows", "road_distance_min", "road_distance_max",
           "lat0", "lon0", "lat1", "lon1", "year", "month"]
    for c in num:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d["month_ts"] = pd.to_datetime(dict(year=d["year"], month=d["month"], day=1))
    d["key"] = d["direction"].astype(str) + "|" + d["timepoint_stop_id"].astype(str) + "|" + d["next_timepoint_stop_id"].astype(str)
    ok = (d["dist_x_trips"] > 0) & (d["min_x_trips"] > 0) & (d["trips"] > 0)
    d = d[ok].copy()
    d["y"] = np.log(d["dist_x_trips"] / d["min_x_trips"])  # log miles per minute
    return d


def stretch_geometry(d: pd.DataFrame) -> pd.DataFrame:
    g = d.groupby("key").agg(direction=("direction", "first"), from_id=("timepoint_stop_id", "first"),
                             to_id=("next_timepoint_stop_id", "first"), from_name=("name0", "first"),
                             to_name=("name1", "first"), lat0=("lat0", "median"), lon0=("lon0", "median"),
                             lat1=("lat1", "median"), lon1=("lon1", "median"), dxt=("dist_x_trips", "sum"),
                             trips=("trips", "sum"), rd_min=("road_distance_min", "min"),
                             rd_max=("road_distance_max", "max"), n_months=("month_ts", "nunique"))
    g["miles"] = g["dxt"] / g["trips"]
    # month-to-month spread of the trip-weighted road distance: a path change inside the window
    rd = (d["dist_x_trips"] / d["trips"]).groupby(d["key"])
    g["rd_month_ratio"] = rd.max() / rd.min()
    return g.drop(columns=["dxt"]).reset_index()


def prepare_violations(raw: pd.DataFrame, route: str) -> pd.DataFrame:
    if raw is None or raw.empty:
        return pd.DataFrame(columns=["label", "kind", "stop_id", "lat", "lon", "violation_type", "n"])
    lab = violation_labels(route)
    v = raw.rename(columns={"bus_route_id": "label", "bus_stop_latitude": "lat", "bus_stop_longitude": "lon"}).copy()
    v["lat"] = pd.to_numeric(v["lat"], errors="coerce")
    v["lon"] = pd.to_numeric(v["lon"], errors="coerce")
    v["n"] = pd.to_numeric(v["n"], errors="coerce").fillna(0).astype(int)
    v["kind"] = np.where(v["label"].isin(lab["own"]), "own", "borrowed")
    return v


def _assign_fines(v: pd.DataFrame, geo: pd.DataFrame, kept_keys: set, max_m: float):
    """Stop counts -> stretches. Returns (counters, fines per stretch from all labels, own labels only,
    direction-pooled: each stop counted for the nearest stretch of each direction)."""
    c = {"own_total": int(v.loc[v["kind"] == "own", "n"].sum()),
         "borrowed_pulled": int(v.loc[v["kind"] == "borrowed", "n"].sum())}
    if len(v):
        a = assign_points(v, geo, max_m=max_m)
        a["assigned"] = a["key"].notna()
        own, bor = a[a["kind"] == "own"], a[a["kind"] == "borrowed"]
        c["own_no_coords"] = int(own.loc[own["lat"].isna() | own["lon"].isna(), "n"].sum())
        c["own_unassigned"] = int(own.loc[~own["assigned"], "n"].sum())
        c["own_to_dropped_stretch"] = int(own.loc[own["assigned"] & ~own["key"].isin(kept_keys), "n"].sum())
        c["borrowed_assigned"] = int(bor.loc[bor["assigned"], "n"].sum())
        fines = a[a["assigned"]].groupby("key")["n"].sum()
        fines_own = own[own["assigned"]].groupby("key")["n"].sum()
        ap = assign_points(v, geo, max_m=max_m, by_direction=True)
        fines_pooled = ap[ap["key"].notna()].groupby("key")["n"].sum()
    else:
        c.update(own_no_coords=0, own_unassigned=0, own_to_dropped_stretch=0, borrowed_assigned=0)
        fines = fines_own = fines_pooled = pd.Series(dtype=float)
    c["unassigned_share_own"] = (c["own_unassigned"] / c["own_total"]) if c["own_total"] else np.nan
    return c, fines, fines_own, fines_pooled


def _counter_names(prefix: str, c: dict) -> dict:
    """{own_total: ..} -> {fines_own_total: ..} (frozen window, prefix '') or {warn_fines_own_total: ..}."""
    return {(prefix + (k if k == "unassigned_share_own" else "fines_" + k)): x for k, x in c.items()}


def switch_link(piv: pd.DataFrame, month_of: dict):
    """Check only. Link each stretch's series across the 2025-01 stretch-dataset switch: J = mean y over the usable
    months of 2025-01..02 minus mean y over the usable months of 2024-11..12; months from 2025-01 are shifted by -J.
    Returns (piv, J), or (piv, None) when the window lies in one dataset. J is NaN for a stretch without data on
    one side (its change is then not used)."""
    cols = list(piv.columns)
    old = [e for e in cols if month_of[e] < STRETCH_DATASET_SWITCH]
    new = [e for e in cols if month_of[e] >= STRETCH_DATASET_SWITCH]
    if not old or not new:
        return piv, None
    o = [e for e in old if month_of[e] in SWITCH_OLD_MONTHS]
    n = [e for e in new if month_of[e] in SWITCH_NEW_MONTHS]
    if o and n:
        jump = piv[n].mean(axis=1) - piv[o].mean(axis=1)
    else:
        jump = pd.Series(np.nan, index=piv.index)
    out = piv.copy()
    out[new] = out[new].sub(jump, axis=0)
    return out, jump


def _spearman(a: pd.Series, b: pd.Series) -> float:
    ok = np.isfinite(a.astype(float)) & np.isfinite(b.astype(float))
    if ok.sum() < 3:
        return np.nan
    ra, rb = a[ok].rank(), b[ok].rank()
    if ra.std() == 0 or rb.std() == 0:
        return np.nan
    return float(np.corrcoef(ra, rb)[0, 1])


def analyse_route(meta, raw_sp: pd.DataFrame, raw_vi: pd.DataFrame, use_censor: bool = True,
                  drop_path_change: bool = False, max_m: float = MAX_ASSIGN_M, raw_vw: pd.DataFrame | None = None,
                  selection: str = "frozen", same_dataset: bool = False, link_switch: bool = False,
                  min_months: int = MIN_WINDOW_MONTHS, min_rel_trips: float = 0.0):
    """One route: (route row dict, per-stretch DataFrame or None). Follows SPEC section 13 and the task brief.

    raw_vi: issued records in f..f+5 per stop; raw_vw: issued records in the warning months s..f-1 per stop.
    selection (a key of SELECTIONS) says how stretches are ranked high/low; every selection's intensity and group
    are computed when its data are there, and the chosen one drives D_r, the placebo and the slope.
    Checks: drop_path_change also drops stretches whose monthly road distance varies by more than 10%; max_m changes
    the 150 m assignment cut-off; same_dataset keeps only months in f's stretch dataset; link_switch removes each
    stretch's level jump at the 2025-01 dataset switch (switch_link); min_months is the per-side minimum;
    min_rel_trips drops stretches with fewer trips (over the used months) than that share of the route median."""
    if selection not in SELECTIONS:
        raise ValueError(f"unknown selection {selection}")
    win_kind, _ = SELECTIONS[selection]
    route = meta["route"]
    row = dict(route=route, set=meta["set"], group=meta["group"], program=meta["program"],
               f=meta["f"].strftime("%Y-%m"), borough=meta["borough"], cbd=bool(meta["cbd"]),
               breaks=";".join(m.strftime("%Y-%m") for m in meta["breaks"]),
               ace_censor_from=(meta["censor_from"].strftime("%Y-%m") if use_censor and pd.notna(meta["censor_from"]) else ""),
               selection=selection)
    lab = violation_labels(route)
    row["labels_own"] = ";".join(lab["own"])
    row["labels_borrowed"] = ";".join(lab["borrowed"])
    vend = add_months(meta["f"], 5)
    row["violation_window"] = f"{meta['f']:%Y-%m}..{vend:%Y-%m}"
    row["violation_window_truncated"] = bool(vend > LAST_COMPLETE_VIOLATION_MONTH)
    s_month = meta.get("s") if hasattr(meta, "get") else None
    warn_months = []
    if s_month is not None and pd.notna(s_month):
        warn_months = list(pd.date_range(pd.Timestamp(s_month), add_months(meta["f"], -1), freq="MS"))
    row["warning_window"] = (f"{warn_months[0]:%Y-%m}..{warn_months[-1]:%Y-%m}" if warn_months else "")
    have_warn = raw_vw is not None and bool(warn_months)
    row["warning_counts_available"] = have_warn
    row["eligible"] = False
    if win_kind == "warning" and not have_warn:
        row["reason"] = "warning-month violation counts not in cache/stretches (run `pull`)"
        return row, None
    al = route_window(meta, use_censor, same_dataset)
    e_of = {m: e for e, m in al.items()}
    d_all = prepare_stretch_rows(raw_sp)
    if d_all.empty:
        row["reason"] = "no stretch rows for this route_id"
        return row, None
    # only months that enter a before/after mean (e = -12..-4 and 0..11; the warning months -3..-1 never do)
    e_of = {m: e for m, e in e_of.items() if PRE_E[0] <= e <= PRE_E[1] or POST_E[0] <= e <= POST_E[1]}
    d = d_all[d_all["month_ts"].isin(list(e_of))].copy()
    d["e"] = d["month_ts"].map(e_of)
    route_months = sorted(d["month_ts"].unique())
    pre_m = [m for m in route_months if PRE_E[0] <= e_of[m] <= PRE_E[1]]
    post_m = [m for m in route_months if POST_E[0] <= e_of[m] <= POST_E[1]]
    row["n_pre_months"], row["n_post_months"] = len(pre_m), len(post_m)
    row["pre_months"] = f"{min(pre_m):%Y-%m}..{max(pre_m):%Y-%m}" if pre_m else ""
    row["post_months"] = f"{min(post_m):%Y-%m}..{max(post_m):%Y-%m}" if post_m else ""
    row["n_pre_months_kufs_yh3x"] = sum(stretch_dataset(m) == "kufs-yh3x" for m in pre_m)
    row["n_post_months_kufs_yh3x"] = sum(stretch_dataset(m) == "kufs-yh3x" for m in post_m)
    if len(pre_m) < min_months or len(post_m) < min_months:
        row["reason"] = f"stretch data cover {len(pre_m)} pre / {len(post_m)} post usable months (need {min_months})"
        return row, None
    geo = stretch_geometry(d)
    nm = len(route_months)
    geo["presence"] = geo["n_months"] / nm
    geo["kept"] = geo["presence"] >= MIN_PRESENCE
    geo["path_change"] = geo["rd_month_ratio"] > PATH_CHANGE_RATIO
    row["n_stretches_all"] = int(len(geo))
    row["n_stretches_dropped_presence"] = int((~geo["kept"]).sum())
    row["n_stretches_path_change"] = int((geo["kept"] & geo["path_change"]).sum())
    low_trip = geo["trips"] < LOW_TRIP_SHARE * float(geo.loc[geo["kept"], "trips"].median())
    row["n_stretches_low_trips"] = int((geo["kept"] & low_trip).sum())
    if drop_path_change:
        geo["kept"] = geo["kept"] & ~geo["path_change"]
    if min_rel_trips > 0:
        geo["kept"] = geo["kept"] & (geo["trips"] >= min_rel_trips * float(geo.loc[geo["kept"], "trips"].median()))

    # ---- violations: nearest stretch (either direction) within 150 m, among all stretches seen in the window
    kept_keys = set(geo.loc[geo["kept"], "key"])
    v = prepare_violations(raw_vi, route)
    by_type = v[v["kind"] == "own"].groupby("violation_type")["n"].sum()
    row["fines_own_by_type"] = ";".join(f"{k.replace('MOBILE ', '').lower()}={int(x)}" for k, x in by_type.items())
    c, fines, fines_own, fines_pooled = _assign_fines(v, geo, kept_keys, max_m)
    row.update(_counter_names("", c))
    if have_warn:
        vw = prepare_violations(raw_vw, route)
        by_type = vw[vw["kind"] == "own"].groupby("violation_type")["n"].sum()
        row["warn_fines_own_by_type"] = ";".join(f"{k.replace('MOBILE ', '').lower()}={int(x)}"
                                                 for k, x in by_type.items())
        cw, wfines, wfines_own, wfines_pooled = _assign_fines(vw, geo, kept_keys, max_m)
        row.update(_counter_names("warn_", cw))

    # ---- per-stretch deltas
    st = geo[geo["kept"]].copy()
    st = st[st["miles"] > 0]
    piv = d[d["key"].isin(st["key"])].pivot_table(index="key", columns="e", values="y", aggfunc="mean")
    jump = None
    if link_switch:
        piv, jump = switch_link(piv, {e: m for m, e in e_of.items()})
    row["switch_linked"] = jump is not None

    def wmean(lo, hi):
        cols = [c for c in piv.columns if lo <= c <= hi]
        return piv[cols].mean(axis=1) if cols else pd.Series(np.nan, index=piv.index), piv[cols].notna().sum(axis=1) if cols else 0

    post_mean, n_post = wmean(*POST_E)
    pre_mean, n_pre = wmean(*PRE_E)
    late, n_late = wmean(*PLACEBO_LATE)
    early, n_early = wmean(*PLACEBO_EARLY)
    st = st.set_index("key")
    st["n_pre"], st["n_post"] = n_pre, n_post
    st["y_pre"], st["y_post"] = pre_mean, post_mean
    st["delta"] = post_mean - pre_mean
    st.loc[(st["n_pre"] < 2) | (st["n_post"] < 2), "delta"] = np.nan
    route_early = sum(1 for m in route_months if PLACEBO_EARLY[0] <= e_of[m] <= PLACEBO_EARLY[1])
    route_late = sum(1 for m in route_months if PLACEBO_LATE[0] <= e_of[m] <= PLACEBO_LATE[1])
    row["n_placebo_early_months"], row["n_placebo_late_months"] = route_early, route_late
    st["delta_pre"] = late - early
    if route_early < 2 or route_late < 2:
        st["delta_pre"] = np.nan
    if jump is not None:
        st["switch_jump"] = jump
        st.loc[st["switch_jump"].isna(), ["delta", "delta_pre"]] = np.nan

    # ---- exposure: mean monthly weekday 7-18 bus trips of the stretch in each fine window (the warning months are
    # in the stretch pull though they enter no mean); a stretch with no rows there takes its mean over used months
    fallback = d.groupby("key")["trips"].mean().reindex(st.index)
    windows = {"f5": [add_months(meta["f"], k) for k in range(6)], "warn": warn_months}
    for tag, months in windows.items():
        t = (d_all[d_all["month_ts"].isin(months)].groupby("key")["trips"].mean().reindex(st.index)
             if months else pd.Series(np.nan, index=st.index))
        row[f"n_trips_fallback_{tag}"] = int(t.isna().sum())
        st[f"trips_{tag}"] = t.fillna(fallback)
    st["fines_f5"] = fines.reindex(st.index).fillna(0).astype(int)
    st["fines_f5_own_only"] = fines_own.reindex(st.index).fillna(0).astype(int)
    st["fines_f5_dir_pooled"] = fines_pooled.reindex(st.index).fillna(0).astype(int)
    if have_warn:
        st["fines_warn"] = wfines.reindex(st.index).fillna(0).astype(int)
        st["fines_warn_own_only"] = wfines_own.reindex(st.index).fillna(0).astype(int)
        st["fines_warn_dir_pooled"] = wfines_pooled.reindex(st.index).fillna(0).astype(int)
    else:
        for sfx in ("", "_own_only", "_dir_pooled"):
            st["fines_warn" + sfx] = np.nan
    st = st[np.isfinite(st["delta"])]
    if len(st) < 2:
        row["reason"] = f"fewer than 2 stretches with a before/after change ({len(st)})"
        return row, None
    for sel, (wk, per) in SELECTIONS.items():
        tag = "f5" if wk == "f_to_f5" else "warn"
        n_win = len(windows[tag])
        for sfx in ("", "_own_only", "_dir_pooled"):
            fc = st[f"fines_{tag}{sfx}"].astype(float)
            if per == "mile":
                x = fc / st["miles"]
            else:  # issued records per 1,000 bus trip-miles in the window (weekday 7-18 trips)
                x = TRIP_MILES_UNIT * fc / (st[f"trips_{tag}"] * n_win * st["miles"])
            st[f"intensity_{sel}{sfx}"] = x
            st[f"group_{sel}{sfx}"] = split_high_low(x) if np.isfinite(x).all() else None
    tag = "f5" if win_kind == "f_to_f5" else "warn"
    for sfx in ("", "_own_only", "_dir_pooled"):
        st["fines" + sfx] = st[f"fines_{tag}{sfx}"]
        st["intensity" + sfx] = st[f"intensity_{selection}{sfx}"]
        st["group" + sfx] = st[f"group_{selection}{sfx}"]
        st["log1p_intensity" + sfx] = np.log1p(st["intensity" + sfx])
    st["group_median_intensity"] = float(np.median(st["intensity"]))
    st = st.reset_index()
    st.insert(0, "route", route)
    st.insert(1, "set", meta["set"])
    st.insert(2, "group_set", meta["group"])

    row["n_stretches_used"] = int(len(st))
    row["n_high"] = int((st["group"] == "high").sum())
    row["n_low"] = int((st["group"] == "low").sum())
    row["miles_high"] = float(st.loc[st["group"] == "high", "miles"].sum())
    row["miles_low"] = float(st.loc[st["group"] == "low", "miles"].sum())
    row["median_intensity"] = float(np.median(st["intensity"]))
    row["fines_in_used_stretches"] = int(st["fines"].sum())
    if have_warn:
        row["warn_fines_in_used_stretches"] = int(st["fines_warn"].sum())
    if row["n_high"] == 0:
        row["reason"] = "no stretch above the route median intensity (all equal)"
        return row, st
    row["eligible"] = True
    row["reason"] = ""
    row["D_w"] = route_statistic(st, "delta", "miles")
    row["D_u"] = route_statistic(st, "delta", None)
    row["D_pre_w"] = route_statistic(st, "delta_pre", "miles")
    row["D_pre_u"] = route_statistic(st, "delta_pre", None)
    row["D_w_own_labels_only"] = route_statistic(st.assign(group=st["group_own_only"]), "delta", "miles")
    row["D_w_dir_pooled"] = route_statistic(st.assign(group=st["group_dir_pooled"]), "delta", "miles")
    row["D_pre_w_own_labels_only"] = route_statistic(st.assign(group=st["group_own_only"]), "delta_pre", "miles")
    row["D_pre_w_dir_pooled"] = route_statistic(st.assign(group=st["group_dir_pooled"]), "delta_pre", "miles")
    row["mean_delta_route_w"] = float(np.average(st["delta"], weights=st["miles"]))
    row["slope_within"] = demeaned_slope(st)
    pct_cols = ["D_w", "D_u", "D_pre_w", "D_pre_u", "D_w_own_labels_only", "D_w_dir_pooled", "mean_delta_route_w"]
    # every selection's D_r on the same stretches (NaN where its counts are missing)
    for sel in SELECTIONS:
        g = st[f"group_{sel}"]
        row[f"D_w_{sel}"] = (route_statistic(st.assign(group=g), "delta", "miles") if g.notna().all() else np.nan)
        pct_cols.append(f"D_w_{sel}")
    for k in pct_cols:
        row[k + "_pct"] = pct(row[k])
    # how far the warning-month trip-mile ranking departs from the frozen one on this route's stretches
    row["share_stretches_same_group_frozen_vs_warning_trip_mile"] = (
        float((st["group_frozen"] == st["group_warning_trip_mile"]).mean())
        if st["group_warning_trip_mile"].notna().all() else np.nan)
    row["spearman_intensity_frozen_vs_warning_trip_mile"] = _spearman(st["intensity_frozen"],
                                                                      st["intensity_warning_trip_mile"])
    return row, st


def summarise(per_route: pd.DataFrame, per_stretch: pd.DataFrame, routes: list[str], dcol: str = "D_w",
              pcol: str | None = "D_pre_w", xcol: str | None = "log1p_intensity", lean: bool = False) -> dict:
    """Mean over routes of D_r (several variants), slope, placebo, each with a route bootstrap.

    dcol/pcol/xcol name the route statistic reported as headline_D_mile_weighted, the placebo statistic and the
    stretch intensity of the slope (defaults: the mile-weighted D_r of the run's selection). lean: only those."""
    pr = per_route.set_index("route")
    ps = per_stretch[per_stretch["route"].isin(routes)]
    by_route = {r: g for r, g in ps.groupby("route")}

    def mean_of(col):
        vals = {r: float(pr.loc[r, col]) for r in routes}

        def f(rs):
            x = np.array([vals[r] for r in rs])
            x = x[np.isfinite(x)]
            return float(x.mean()) if len(x) else np.nan
        return f

    def out(b, log_points=True):
        o = {"est_log": b["est"], "lo_log": b["lo"], "hi_log": b["hi"]}
        if log_points:
            o.update(est_pct=pct(b["est"]), lo_pct=pct(b["lo"]), hi_pct=pct(b["hi"]))
        o["n_draws"] = b["n_draws"]
        return o

    res = {"n_routes": len(routes), "n_stretches": int(len(ps)), "routes": routes}
    if not routes:
        return res
    res["headline_D_mile_weighted"] = out(bootstrap_routes(routes, mean_of(dcol)))
    if pcol:
        pre_routes = [r for r in routes if np.isfinite(float(pr.loc[r, pcol]))]
        res["placebo_pre_period_D_mile_weighted"] = out(bootstrap_routes(pre_routes, mean_of(pcol))) if pre_routes else None
        res["placebo_n_routes"] = len(pre_routes)
    if xcol:
        # within-route demeaning makes the pooled slope a ratio of per-route sums (a resampled route counts as its
        # own route each time it is drawn)
        sxy, sxx = {}, {}
        for r, g in by_route.items():
            g = g[np.isfinite(g["delta"]) & np.isfinite(g[xcol])]
            xd = g[xcol] - g[xcol].mean()
            yd = g["delta"] - g["delta"].mean()
            sxy[r], sxx[r] = float((xd * yd).sum()), float((xd * xd).sum())

        def slope(rs):
            den = sum(sxx.get(r, 0.0) for r in rs)
            return sum(sxy.get(r, 0.0) for r in rs) / den if den > 0 else np.nan
        res["dose_response_slope"] = out(bootstrap_routes(routes, slope))
    res["n_routes_D_positive"] = int((pr.loc[routes, dcol] > 0).sum())
    if lean:
        return res
    res["check_D_unweighted"] = out(bootstrap_routes(routes, mean_of("D_u")))
    if pcol == "D_pre_w":
        res["placebo_pre_period_D_unweighted"] = (out(bootstrap_routes(pre_routes, mean_of("D_pre_u")))
                                                  if pre_routes else None)
    res["check_own_labels_only_D_w"] = out(bootstrap_routes(routes, mean_of("D_w_own_labels_only")))
    res["check_direction_pooled_assignment_D_w"] = out(bootstrap_routes(routes, mean_of("D_w_dir_pooled")))
    # not an effect estimate: plain before/after of the route's kept stretches, no comparison routes
    res["naive_before_after_all_stretches_w"] = out(bootstrap_routes(routes, mean_of("mean_delta_route_w")))
    big = [r for r in routes if pr.loc[r, "n_stretches_used"] >= 4]
    res["check_routes_with_4plus_stretches_D_w"] = out(bootstrap_routes(big, mean_of("D_w"))) if big else None
    res["check_routes_with_4plus_stretches_n"] = len(big)
    sub = pr.loc[routes]
    res["fines_own_total"] = int(sub["fines_own_total"].sum())
    res["fines_own_unassigned"] = int(sub["fines_own_unassigned"].sum())
    res["unassigned_share_own"] = float(sub["fines_own_unassigned"].sum() / max(sub["fines_own_total"].sum(), 1))
    res["fines_own_to_dropped_stretch"] = int(sub["fines_own_to_dropped_stretch"].sum())
    res["fines_borrowed_assigned"] = int(sub["fines_borrowed_assigned"].sum())
    if "warn_fines_own_total" in sub:
        w = sub["warn_fines_own_total"].astype(float)
        res["warn_fines_own_total"] = int(np.nansum(w))
        res["warn_fines_own_unassigned"] = int(np.nansum(sub["warn_fines_own_unassigned"].astype(float)))
        res["warn_unassigned_share_own"] = float(res["warn_fines_own_unassigned"] / max(res["warn_fines_own_total"], 1))
        res["warn_fines_borrowed_assigned"] = int(np.nansum(sub["warn_fines_borrowed_assigned"].astype(float)))
    res["stretches_dropped_presence"] = int(sub["n_stretches_dropped_presence"].sum())
    res["stretches_all"] = int(sub["n_stretches_all"].sum())
    return res


# ================================================================================================ run + outputs

def load_cached(meta) -> tuple[pd.DataFrame | None, pd.DataFrame | None]:
    """Stretch and violation aggregates from cache/stretches only (no request)."""
    f = meta["f"]
    m0 = max(add_months(f, PRE_E[0]), DATA_START)
    m1 = min(add_months(f, POST_E[1]), STRETCH_DATA_END)
    parts = []
    for ds, ya, yb in STRETCH_DATASETS:
        y0, y1 = max(ya, m0.year), min(yb, m1.year)
        if y0 > y1:
            continue
        p = CACHE / f"stretch_{ds}_{_safe(meta['route'])}_{y0}_{y1}.csv"
        if not p.exists():
            return None, None
        parts.append(pd.read_csv(p, dtype=str, keep_default_na=False).assign(dataset=ds))
    pv = CACHE / f"viol_{_safe(meta['route'])}_{f:%Y-%m}.csv"
    if not pv.exists():
        return None, None
    sp = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
    return sp, _read_cache(pv)


def load_warning_cached(meta) -> pd.DataFrame | None:
    """Warning-month (s..f-1) issued records per stop from cache/stretches, or None if not pulled."""
    p = warning_violation_path(meta)
    return _read_cache(p) if p.exists() else None


def run_variant(routes: pd.DataFrame, use_censor: bool = True, selection: str = "frozen", **kw):
    rows, stretches = [], []
    for _, meta in routes.iterrows():
        ok, why = a_priori(meta, use_censor)
        base = dict(route=meta["route"], set=meta["set"], group=meta["group"], program=meta["program"],
                    f=meta["f"].strftime("%Y-%m"), eligible=False, selection=selection)
        if not ok:
            rows.append({**base, "reason": "a priori: " + why})
            continue
        sp, vi = load_cached(meta)
        if sp is None:
            rows.append({**base, "reason": "not pulled (time budget or request failure)"})
            continue
        r, st = analyse_route(meta, sp, vi, use_censor, raw_vw=load_warning_cached(meta), selection=selection, **kw)
        rows.append(r)
        if st is not None and r["eligible"]:
            stretches.append(st)
    pr = pd.DataFrame(rows)
    ps = pd.concat(stretches, ignore_index=True) if stretches else pd.DataFrame(columns=["route"])
    return pr, ps


DEFINITIONS = {
    "y": "log stretch speed in a month = log(sum(road_distance * bus_trip_count) / sum(average_travel_time * "
         "bus_trip_count)) over weekday (Mon-Fri) hours 7-18 (7 a.m.-7 p.m.) rows of 58t6-89vi (2023-24) / kufs-yh3x (2025-)",
    "stretch": "one (direction, timepoint_stop_id, next_timepoint_stop_id) of the route; kept if present in >= 80% "
               "of the route's usable months",
    "delta": "mean y over usable e = 0..11 minus mean y over usable e = -12..-4 (e = months from the first-fine "
             "month f); a stretch needs >= 2 months on each side",
    "intensity": "issued violations (status VIOLATION ISSUED) with first_occurrence in f .. f+5, grouped by the "
                 "nearest bus stop (stop_id, bus_stop_latitude/longitude), each stop's count given to the nearest "
                 "stretch of either direction (point to the straight segment between the two timepoints, local "
                 "equirectangular metres) within 150 m, divided by the stretch's road_distance in miles (the frozen "
                 "selection; see 'selections' for the others)",
    "selections": {
        "frozen": "SPEC 13 as frozen: issued records in f..f+5 per stretch-mile. These months lie inside the outcome "
                  "window e = 0..11, so the ranking is partly an outcome (deterrence: where cameras clear a lane, "
                  "fines fall and the stretch drops to 'low'; exposure: a notice needs bus captures, so counts "
                  "scale with bus trips).",
        "frozen_trip_mile": "the same records per 1,000 bus trip-miles (exposure removed, timing unchanged)",
        "warning_mile": "issued records in the warning months s..f-1 (e = -2, -1 for every route here; warning "
                        "notices are recorded as issued) per stretch-mile; these months enter neither mean",
        "warning_trip_mile": "the warning-month records per 1,000 bus trip-miles: the selection added after "
                             "breaker round 2 (primary_warning_selection, heldout_warning_selection)",
    },
    "trip_miles": "a stretch's bus trip-miles in a fine window = its mean monthly weekday 7-18 bus_trip_count over "
                  "the window's months x the number of months in the window x its road miles (a stretch with no "
                  "rows in the window takes its mean monthly trips over the used months). Weekday daytime trips "
                  "stand in for all trips: the violation counts cover all days and hours.",
    "high_low": "within a route, high = intensity above the route median, low = at or below it",
    "D_r": "mile-weighted mean delta of high stretches minus mile-weighted mean delta of low stretches "
           "(unweighted as a check)",
    "headline": "mean of D_r over routes (equal weight per route), shown as 100*(exp(x)-1); 95% interval from a "
                "route bootstrap (routes resampled with replacement, 1999 draws, seed 20261215, percentile)",
    "dose_response_slope": "OLS slope of delta on log(1 + intensity) after subtracting each route's mean of both "
                           "(pooled within routes, unweighted); log points of speed change per unit of log(1 + fines "
                           "per mile) for the per-mile selections, of log(1 + records per 1,000 trip-miles) for the "
                           "trip-mile ones; same route bootstrap",
    "placebo_pre_period": "same split, with delta_pre = mean y over e = -8..-4 minus mean y over e = -12..-9 "
                          "(routes with >= 2 usable months in each half)",
    "usable_months": "frozen breaks of SPEC section 7: CBD routes (route_cbd_share >= 0.05) lose months from "
                     "2025-01; Queens local routes lose 2025-06..2025-09 and no comparison crosses it; fare-free "
                     "pilot routes split at 2023-09 and 2024-09; an ABLE event's months from the route's ACE start "
                     "on are not used (SPEC section 6); stretch data 2023-01..2026-11",
    "eligible": ">= 6 usable months with stretch data in e = -12..-4 and >= 6 in e = 0..11, >= 2 stretches with "
                "a change, and at least one stretch above the route median",
    "checks": "each check entry holds the check's own statistic under headline_D_mile_weighted (its 'statistic' "
              "field says which), so that every check has the same layout",
}

# checks run again with other analyse_route options (each a full summary)
CHECK_RUNS = {
    "no_ace_censor": (dict(use_censor=False), "mile-weighted D_r, ABLE events not cut at the route's ACE start"),
    "path_change_stretches_dropped": (dict(drop_path_change=True),
                                      "mile-weighted D_r, stretches whose monthly road distance varies > 10% dropped"),
    "cutoff_300m": (dict(max_m=300.0), "mile-weighted D_r, fines assigned within 300 m instead of 150 m"),
    "low_trip_variant_stretches_dropped": (dict(min_rel_trips=LOW_TRIP_SHARE),
                                           "mile-weighted D_r, stretches with < 25% of the route's median trips "
                                           "(branch or short-turn variants) dropped"),
    "same_dataset_only": (dict(same_dataset=True),
                          "mile-weighted D_r, only months in the same stretch dataset as f (2025-01 treated as a "
                          "break no comparison crosses), >= 6 months a side"),
    "same_dataset_only_2_months_min": (dict(same_dataset=True, min_months=2),
                                       "as same_dataset_only with >= 2 months a side: set B keeps post e = 0..1 "
                                       "(2024-11..12) only, a two-month comparison"),
    "dataset_switch_level_linked": (dict(link_switch=True),
                                    "mile-weighted D_r after removing each stretch's level jump at 2025-01 (mean y "
                                    "2025-01..02 minus mean y 2024-11..12); assumes no real change across those "
                                    "four months"),
}
# checks computed from the base run: (route statistic, placebo statistic, slope intensity, description)
CHECK_STATS = {
    "unweighted": ("D_u", "D_pre_u", "log1p_intensity", "unweighted D_r (plain mean delta of high minus low)"),
    "direction_pooled_assignment": ("D_w_dir_pooled", "D_pre_w_dir_pooled", "log1p_intensity_dir_pooled",
                                    "mile-weighted D_r, each stop's records counted for the nearest stretch of "
                                    "each direction"),
    "own_labels_only": ("D_w_own_labels_only", "D_pre_w_own_labels_only", "log1p_intensity_own_only",
                        "mile-weighted D_r, borrowed (shared-corridor) labels dropped"),
}
CHECK_ORDER = ["no_ace_censor", "path_change_stretches_dropped", "cutoff_300m", "unweighted",
               "direction_pooled_assignment", "routes_with_4plus_stretches", "own_labels_only",
               "low_trip_variant_stretches_dropped", "same_dataset_only", "same_dataset_only_2_months_min",
               "dataset_switch_level_linked"]


def _eligible(p: pd.DataFrame, g: str) -> list[str]:
    if p.empty or "eligible" not in p:
        return []
    return sorted(p.loc[(p["group"] == g) & (p["eligible"] == True), "route"])  # noqa: E712


def few_routes_guard(s: dict) -> dict:
    """A route bootstrap over fewer than 2 routes gives a point, not an interval: such an entry keeps the route's
    values (est only) under single_route_values and has no interval (the estimate keys are None)."""
    if s.get("n_routes", 0) >= 2:
        return s
    s = dict(s)
    single = {}
    for k, x in list(s.items()):
        if isinstance(x, dict) and "est_log" in x:
            single[k] = {kk: x[kk] for kk in ("est_log", "est_pct") if kk in x}
            s[k] = None
    s["single_route_values"] = single
    s["note"] = "fewer than 2 routes: no interval; the single route's values are under single_route_values"
    return s


def build_checks(base: tuple, runs: dict, group: str) -> dict:
    """Every check for one selection and one set, in CHECK_ORDER. Held-out routes have no earlier programme, so
    no_ace_censor (identical to the headline there) is left out for them."""
    pr, ps = base
    routes = _eligible(pr, group)
    out = {}
    for name in CHECK_ORDER:
        if name in CHECK_RUNS:
            if name == "no_ace_censor" and group == "heldout":
                continue
            pv, sv = runs[name]
            out[name] = {"statistic": CHECK_RUNS[name][1], **summarise(pv, sv, _eligible(pv, group))}
        elif name in CHECK_STATS:
            dcol, pcol, xcol, what = CHECK_STATS[name]
            out[name] = {"statistic": what, **summarise(pr, ps, routes, dcol, pcol, xcol, lean=True)}
        elif name == "routes_with_4plus_stretches":
            big = [r for r in routes if pr.set_index("route").loc[r, "n_stretches_used"] >= 4]
            out[name] = {"statistic": "mile-weighted D_r, routes with >= 4 stretches used",
                         **summarise(pr, ps, big, lean=True)}
    return {k: few_routes_guard(v) for k, v in out.items()}


def _brief(s: dict) -> dict:
    """est/lo/hi in percent (log points for the slope) and counts, for cross-references."""
    s = few_routes_guard(s)
    o = {"n_routes": s.get("n_routes"), "n_stretches": s.get("n_stretches")}
    for k, unit in (("headline_D_mile_weighted", "pct"), ("placebo_pre_period_D_mile_weighted", "pct"),
                    ("dose_response_slope", "log")):
        x = s.get(k)
        if isinstance(x, dict):
            o[k] = {f"est_{unit}": x[f"est_{unit}"], f"lo_{unit}": x[f"lo_{unit}"], f"hi_{unit}": x[f"hi_{unit}"]}
    if "single_route_values" in s:
        o["single_route_values"] = s["single_route_values"]
    return o


def switch_route_months(routes: pd.DataFrame, ps: pd.DataFrame, group_cols: dict) -> pd.DataFrame:
    """Per route and month transition (m-1 -> m, both usable, e = -12..11 incl. the warning months): the change in
    mean y of the high stretches minus that of the low stretches (mile-weighted and plain), for each grouping."""
    out = []
    for _, meta in routes.iterrows():
        g = ps[ps["route"] == meta["route"]]
        if g.empty:
            continue
        sp, _ = load_cached(meta)
        d = prepare_stretch_rows(sp)
        d = d[d["key"].isin(g["key"])]
        Y = d.pivot_table(index="key", columns="month_ts", values="y", aggfunc="mean")
        usable = set(route_window(meta).values())
        gi = g.set_index("key")
        for m in Y.columns:
            p = add_months(m, -1)
            if p not in Y.columns or m not in usable or p not in usable:
                continue
            dd = (Y[m] - Y[p]).dropna()
            rec = dict(route=meta["route"], group=meta["group"], month=m.strftime("%Y-%m"),
                       transition=("dataset_switch_2024-12_to_2025-01" if m == STRETCH_DATASET_SWITCH else
                                   "same_dataset_2023-12_to_2024-01" if m == pd.Timestamp("2024-01-01") else "other"),
                       e=int(month_index(m) - month_index(meta["f"])))
            ok = False
            for name, col in group_cols.items():
                grp = gi.loc[dd.index, col]
                w = gi.loc[dd.index, "miles"]
                hi, lo = (grp == "high").values, (grp == "low").values
                if not hi.any() or not lo.any():
                    continue
                ok = True
                rec[f"hl_w_{name}"] = (np.average(dd[hi], weights=w[hi]) - np.average(dd[lo], weights=w[lo]))
                rec[f"hl_u_{name}"] = dd[hi].mean() - dd[lo].mean()
            if ok:
                out.append(rec)
    return pd.DataFrame(out)


def switch_road_distance(routes: pd.DataFrame, ps: pd.DataFrame) -> dict:
    """Used stretches seen in both 2024-12 (58t6-89vi) and 2025-01 (kufs-yh3x): trip-weighted road distance and
    trip count, 2025-01 over 2024-12, and the mean change in y at the same transition a year earlier."""
    rows = []
    for _, meta in routes.iterrows():
        g = ps[ps["route"] == meta["route"]]
        if g.empty:
            continue
        sp, _ = load_cached(meta)
        d = prepare_stretch_rows(sp)
        d = d[d["key"].isin(g["key"])].set_index(["key", "month_ts"])
        for k in g["key"]:
            a, b = (k, SWITCH_OLD_MONTHS[1]), (k, STRETCH_DATASET_SWITCH)
            if a in d.index and b in d.index:
                ra = d.loc[a, "dist_x_trips"] / d.loc[a, "trips"]
                rb = d.loc[b, "dist_x_trips"] / d.loc[b, "trips"]
                rows.append(dict(route=meta["route"], key=k, group=meta["group"], rd_ratio=rb / ra,
                                 trips_ratio=d.loc[b, "trips"] / d.loc[a, "trips"], dy=d.loc[b, "y"] - d.loc[a, "y"]))
    r = pd.DataFrame(rows)
    if r.empty:
        return {}
    moved = r[(r["rd_ratio"] - 1).abs() > 0.01]
    return {"n_stretches_in_both_months": int(len(r)),
            "n_road_distance_changed_over_1pct": int(len(moved)),
            "road_distance_changed": [f"{x.route} {x.key}: x{x.rd_ratio:.3f}" for x in moved.itertuples()],
            "mean_change_in_y_2024_12_to_2025_01_by_set": {k: float(v) for k, v in r.groupby("group")["dy"].mean().items()},
            "median_trips_ratio_by_set": {k: float(v) for k, v in r.groupby("group")["trips_ratio"].median().items()},
            "note": "the two datasets have the same description and data dictionary on data.ny.gov"}


def switch_summary(rm: pd.DataFrame, name: str, n_draws: int = 9999, seed: int = SEED) -> dict:
    """Mean and SD (percentage points) of the high-minus-low monthly change by kind of transition, per set; and the
    share of random draws of as many 'other' route-months whose SD is at least the switch's (a rough guide: the
    route-months are not independent)."""
    res = {}
    rng = np.random.default_rng(seed)
    for grp in ("primary", "heldout"):
        x = rm[rm["group"] == grp]
        o = {}
        for kind, k in x.groupby("transition"):
            v = k[f"hl_w_{name}"].dropna() * 100
            u = k[f"hl_u_{name}"].dropna() * 100
            o[kind] = {"n_route_months": int(len(v)), "mean_pp_mile_weighted": float(v.mean()),
                       "sd_pp_mile_weighted": float(v.std(ddof=1)) if len(v) > 1 else None,
                       "mean_pp_unweighted": float(u.mean()), "sd_pp_unweighted": float(u.std(ddof=1)) if len(u) > 1 else None}
        sw = x.loc[x["transition"] == "dataset_switch_2024-12_to_2025-01", f"hl_w_{name}"].dropna().values * 100
        other = x.loc[x["transition"] == "other", f"hl_w_{name}"].dropna().values * 100
        if len(sw) > 1 and len(other) > len(sw):
            sds = np.array([np.std(rng.choice(other, len(sw), replace=False), ddof=1) for _ in range(n_draws)])
            means = np.array([np.mean(rng.choice(other, len(sw), replace=False)) for _ in range(n_draws)])
            o["share_of_draws_from_other_months_with_sd_at_least_switch"] = float((sds >= np.std(sw, ddof=1)).mean())
            o["share_of_draws_from_other_months_with_abs_mean_at_least_switch"] = float(
                (np.abs(means) >= abs(np.mean(sw))).mean())
            o["per_route_switch_pp_mile_weighted"] = {
                r: round(float(v) * 100, 2) for r, v in x.loc[x["transition"] == "dataset_switch_2024-12_to_2025-01"]
                .set_index("route")[f"hl_w_{name}"].items()}
        res[grp] = o
    return res


def _switch_reading(ds: dict) -> str:
    """One plain paragraph from the computed switch numbers (frozen groups)."""
    m = ds["high_minus_low_monthly_change_frozen_groups"]
    p, h = m.get("primary", {}), m.get("heldout", {})
    sw = "dataset_switch_2024-12_to_2025-01"

    def g(d, k, f):
        x = d.get(k, {})
        return x.get(f) if isinstance(x, dict) else None

    def e(x):
        hh = (x or {}).get("headline_D_mile_weighted")
        return f"{hh['est_pct']:+.1f}% [{hh['lo_pct']:+.1f}, {hh['hi_pct']:+.1f}]" if hh else "no interval"

    c = ds["checks"]["frozen"]
    parts = []
    if g(p, sw, "n_route_months"):
        parts.append(
            f"Primary routes, high-minus-low monthly change (frozen groups, mile-weighted): at 2024-12 -> 2025-01 "
            f"mean {g(p, sw, 'mean_pp_mile_weighted'):+.1f} pp, SD {g(p, sw, 'sd_pp_mile_weighted'):.1f} pp "
            f"({g(p, sw, 'n_route_months')} routes); other months mean {g(p, 'other', 'mean_pp_mile_weighted'):+.1f}, "
            f"SD {g(p, 'other', 'sd_pp_mile_weighted'):.1f} ({g(p, 'other', 'n_route_months')} route-months); the "
            f"same calendar transition a year earlier, within 58t6-89vi, mean "
            f"{g(p, 'same_dataset_2023-12_to_2024-01', 'mean_pp_mile_weighted'):+.1f}, SD "
            f"{g(p, 'same_dataset_2023-12_to_2024-01', 'sd_pp_mile_weighted'):.1f}. "
            f"{100 * p.get('share_of_draws_from_other_months_with_sd_at_least_switch', float('nan')):.1f}% of random "
            f"draws of as many other route-months have an SD that large.")
    if g(h, sw, "n_route_months"):
        parts.append(
            f"Held-out routes (cameras not yet started at the switch): mean {g(h, sw, 'mean_pp_mile_weighted'):+.1f} "
            f"pp, SD {g(h, sw, 'sd_pp_mile_weighted'):.1f} ({g(h, sw, 'n_route_months')} routes) against SD "
            f"{g(h, 'other', 'sd_pp_mile_weighted'):.1f} in other months.")
    parts.append(
        "Checks, frozen selection, primary / held-out: same-dataset months only (>= 6 a side) "
        f"{e(c['primary']['same_dataset_only'])} ({c['primary']['same_dataset_only']['n_routes']} route(s)) / "
        f"{e(c['heldout']['same_dataset_only'])} ({c['heldout']['same_dataset_only']['n_routes']}); same-dataset, "
        f">= 2 a side {e(c['primary']['same_dataset_only_2_months_min'])} / "
        f"{e(c['heldout']['same_dataset_only_2_months_min'])}; level jump at the switch removed per stretch "
        f"{e(c['primary']['dataset_switch_level_linked'])} / {e(c['heldout']['dataset_switch_level_linked'])}. "
        "Set B cannot be compared within one dataset over the full first year: only its first two post months "
        "(2024-11..12) are in 58t6-89vi.")
    return " ".join(parts)


def request_record(status: dict | None = None) -> dict:
    """What was fetched, from the cache sidecars (one per request group), and whether any stop was hit."""
    side = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(CACHE.glob("*.json"))]
    times = sorted(x["pulled_utc"] for x in side)
    by_ua: dict = {}
    for x in side:
        u = by_ua.setdefault(x.get("user_agent", ""), {"cached_query_results": 0, "first": None, "last": None})
        u["cached_query_results"] += 1
        u["first"] = min(filter(None, [u["first"], x["pulled_utc"]]))
        u["last"] = max(filter(None, [u["last"], x["pulled_utc"]]))
    return {
        "source": "data.ny.gov only (58t6-89vi, kufs-yh3x, kh8p-hcbm), no token, >= 1 s between requests, aggregate "
                  "SoQL queries one route at a time. User-Agent 'nyc-bus-cameras research' for the first pulls; "
                  "'nyc-bus-cameras-study' for the 30 warning-month violation queries (violwarn_*), as the "
                  "coordinator asked",
        "cached_query_results": len(side),
        "by_user_agent": by_ua,
        "pulled_utc_first": times[0] if times else None,
        "pulled_utc_last": times[-1] if times else None,
        "http_429_or_403": STOP_FILE.exists(),
        "stop_file": str(STOP_FILE.relative_to(ROOT)) if STOP_FILE.exists() else None,
        "note": "plus 4 small probe queries (day_of_week values, month range, one test query per dataset) "
                "before the first pulls; no error from data.ny.gov",
        "this_run": status or {},
    }


CHANGES_AFTER_FREEZE = [
    "Violations are placed by their nearest bus stop's coordinates (kh8p-hcbm bus_stop_latitude/longitude, "
    "grouped by stop_id), not by each violation's own coordinates as SPEC section 13 says: a coarser "
    "stand-in chosen to keep the query an aggregate (one request per route).",
    "Details SPEC section 13 left open, fixed here before any result was seen: hours 7-18 Monday-Friday; "
    "trip-weighted speeds; stretches present in < 80% of usable months dropped; ties at the median go to "
    "'low'; mile-weighted D_r (unweighted as a check); >= 6 usable months each side; shared-corridor "
    "labels of kh8p-hcbm (see 'labels') counted when within 150 m of the route's stretches.",
    "Checks added before any result: pre-period placebo, dose-response slope, unweighted D_r, own-labels-"
    "only, direction-pooled assignment, no-ACE-censor (adds Q54).",
    "Fixed after the first look at per-route numbers (a bug, not a choice): the 80% presence rule first "
    "counted the warning months e = -3..-1, which enter no mean; it now counts only e = -12..-4 and 0..11.",
    "Checks added after the first look at per-route numbers (so not part of the headline): stretches "
    "whose monthly road distance varies by more than 10% dropped (M79+'s western terminal stretch "
    "changed path twice inside its window, 0.858 -> 0.510 -> 0.945 mi, and alone drove M79+'s D_r); "
    "a 300 m cut-off (unassigned shares were high on routes with few timepoints); routes with >= 4 "
    "stretches only.",
    "Added after breaker round 2 (finding 5), with every result already seen: a second selection of 'busy' "
    "stretches, reported beside the frozen one, which is kept unchanged. The frozen ranking counts fines in "
    "f..f+5, inside the outcome window e = 0..11, so it is partly an outcome (deterrence moves a cleared stretch to "
    "'low'; fines scale with bus trips), which biases D_r toward zero. The new ranking counts issued records in the "
    "warning months s..f-1 (e = -2, -1; warning notices are recorded as issued), which enter neither mean, per 1,000 "
    "bus trip-miles (weekday 7-18 trips x road miles) instead of per mile. It needed 30 new aggregate kh8p-hcbm "
    "queries (one per route, same form, first_occurrence in [s, f)). Also reported: warning months per mile and "
    "f..f+5 per trip-mile (to separate the two changes), and every check for both selections, plus one check added "
    "after seeing the trip-mile intensities (branch and short-turn stretches with < 25% of the route's median trips "
    "dropped: fines placed on them came mostly from buses on the main path, so their own trips understate exposure).",
    "Added after breaker round 2 (finding 10): the stretch speeds change dataset at 2025-01 (58t6-89vi to "
    "kufs-yh3x), inside set B's post window. Reported: the high-minus-low monthly change at the switch against "
    "other months and against the same calendar transition a year earlier, and three checks (same-dataset months "
    "only, >= 6 and >= 2 a side; each stretch's level jump at the switch removed).",
]


def write_outputs(routes: pd.DataFrame, status: dict | None = None) -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "warning_selection").mkdir(exist_ok=True)
    base = {sel: run_variant(routes, selection=sel) for sel in SELECTIONS}
    runs = {sel: {name: run_variant(routes, selection=sel, **kw) for name, (kw, _) in CHECK_RUNS.items()}
            for sel in ("frozen", "warning_trip_mile")}
    pr, ps = base["frozen"]
    prim, held = _eligible(pr, "primary"), _eligible(pr, "heldout")
    excluded = {g: {r["route"]: r["reason"] for _, r in pr[pr["group"] == g].iterrows() if not r["eligible"]}
                for g in ("primary", "heldout")}
    pw, sw = base["warning_trip_mile"]
    missing_warn = sorted(set(prim + held) - set(pr.loc[pr.get("warning_counts_available", False) == True, "route"]))  # noqa: E712
    warn_status = {"routes_with_warning_counts": int(len(set(prim + held)) - len(missing_warn)),
                   "routes_missing_warning_counts": missing_warn, "partial": bool(missing_warn),
                   "window": "issued records with first_occurrence in [s, f): the warning months, e = -2 and -1 for "
                             "every route here (s = f - 2); the reference month b = s - 1 (e = -3) has no camera "
                             "records by construction (SPEC 3)"}

    def warn_block(group):
        s = summarise(pw, sw, _eligible(pw, group))
        s.update(selection="warning_trip_mile", **warn_status)
        rs = s.get("routes", [])
        sub = pr.set_index("route").reindex(rs)
        s["share_stretches_same_group_frozen_vs_warning_trip_mile"] = (
            float(np.average(sub["share_stretches_same_group_frozen_vs_warning_trip_mile"],
                             weights=sub["n_stretches_used"])) if len(rs) else None)
        s["spearman_intensity_frozen_vs_warning_trip_mile_median_over_routes"] = (
            float(np.nanmedian(sub["spearman_intensity_frozen_vs_warning_trip_mile"])) if len(rs) else None)
        return s

    comparison = {}
    for g in ("primary", "heldout"):
        comparison[g] = {}
        for sel, (pv, sv) in base.items():
            c = _brief(summarise(pv, sv, _eligible(pv, g), lean=True))
            c["what"] = DEFINITIONS["selections"][sel]
            comparison[g][sel] = c

    # ---- dataset switch (finding 10)
    rm = switch_route_months(routes[routes["route"].isin(prim + held)], ps,
                             {"frozen": "group", "warning_trip_mile": "group_warning_trip_mile"})
    windows = {r["route"]: {"pre_months": int(r["n_pre_months"]), "pre_months_kufs_yh3x": int(r["n_pre_months_kufs_yh3x"]),
                            "post_months": int(r["n_post_months"]), "post_months_kufs_yh3x": int(r["n_post_months_kufs_yh3x"])}
               for _, r in pr[pr["eligible"] == True].iterrows()}  # noqa: E712
    dataset_switch = {
        "what": "Stretch speeds come from 58t6-89vi up to 2024-12 and kufs-yh3x from 2025-01. Set B (f = 2024-11) "
                "has every pre month (e = -12..-4) in 58t6-89vi and most post months in kufs-yh3x, so its "
                "pre-period placebo cannot see the switch. Held-out routes with f in 2025 have pre windows that "
                "straddle it.",
        "windows_by_route": windows,
        "road_distance_and_trips_at_switch": switch_road_distance(routes[routes["route"].isin(prim + held)], ps),
        "high_minus_low_monthly_change_frozen_groups": switch_summary(rm, "frozen"),
        "high_minus_low_monthly_change_warning_trip_mile_groups": switch_summary(rm, "warning_trip_mile"),
    }
    dataset_switch["checks"] = {
        sel: {g: {name: _brief(summarise(*runs[sel][name], _eligible(runs[sel][name][0], g), lean=True))
                  for name in ("same_dataset_only", "same_dataset_only_2_months_min", "dataset_switch_level_linked")}
              for g in ("primary", "heldout")}
        for sel in ("frozen", "warning_trip_mile")}
    dataset_switch["reading"] = _switch_reading(dataset_switch)

    summary = {
        "what": "SPEC.md section 13 (within-route stretches, secondary). Did the stretches of a camera route where "
                "issued violations were concentrated in the first six months of fines speed up more than its other "
                "stretches, first year of fines against e = -12..-4? Since breaker round 2 also with 'busy' "
                "stretches ranked by warning-month records per bus trip-mile (primary_warning_selection).",
        "proof_level": "seen on the data",
        "computed_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "definitions": DEFINITIONS,
        "primary": summarise(pr, ps, prim),
        "heldout_ace_2025_26": summarise(pr, ps, held),
        "checks_primary": build_checks(base["frozen"], runs["frozen"], "primary"),
        "checks_heldout": build_checks(base["frozen"], runs["frozen"], "heldout"),
        "primary_warning_selection": warn_block("primary"),
        "heldout_warning_selection": warn_block("heldout"),
        "checks_primary_warning_selection": build_checks(base["warning_trip_mile"], runs["warning_trip_mile"], "primary"),
        "checks_heldout_warning_selection": build_checks(base["warning_trip_mile"], runs["warning_trip_mile"], "heldout"),
        "selection_comparison": comparison,
        "dataset_switch": dataset_switch,
        "warning_selection_status": warn_status,
        "excluded": excluded,
        "violation_windows_truncated": sorted(pr.loc[pr.get("violation_window_truncated", False) == True, "route"]),  # noqa: E712
        "labels": {r["route"]: {"own": r.get("labels_own", ""), "borrowed": r.get("labels_borrowed", "")}
                   for _, r in pr.iterrows() if r.get("eligible")},
        "changes_after_freeze": CHANGES_AFTER_FREEZE,
        "speed_weighting": "trip-weighted (bus_trip_count exists in both stretch datasets); plain means not used",
        "requests": request_record(status),
    }
    pr.to_csv(OUT / "per_route.csv", index=False, lineterminator="\n")
    cols_first = ["route", "set", "group_set", "direction", "from_id", "to_id", "from_name", "to_name", "miles",
                  "rd_min", "rd_max", "lat0", "lon0", "lat1", "lon1", "presence", "n_pre", "n_post", "y_pre", "y_post",
                  "delta", "delta_pre", "fines", "intensity", "log1p_intensity", "group", "fines_own_only",
                  "intensity_own_only", "group_own_only", "fines_dir_pooled", "intensity_dir_pooled",
                  "group_dir_pooled", "group_median_intensity", "trips", "n_months", "key"]
    if len(ps):
        ps = ps[[c for c in cols_first if c in ps.columns] + [c for c in ps.columns if c not in cols_first]]
    ps.to_csv(OUT / "per_stretch.csv", index=False, lineterminator="\n")
    for name, (pv, _) in runs["frozen"].items():
        pv.to_csv(OUT / f"per_route_check_{name}.csv", index=False, lineterminator="\n")
    pw.to_csv(OUT / "warning_selection" / "per_route.csv", index=False, lineterminator="\n")
    for name, (pv, _) in runs["warning_trip_mile"].items():
        pv.to_csv(OUT / "warning_selection" / f"per_route_check_{name}.csv", index=False, lineterminator="\n")
    for sel in ("frozen_trip_mile", "warning_mile"):
        base[sel][0].to_csv(OUT / "warning_selection" / f"per_route_selection_{sel}.csv", index=False, lineterminator="\n")
    rm.to_csv(OUT / "dataset_switch_route_months.csv", index=False, lineterminator="\n")
    from nbc.study import to_jsonable
    (OUT / "summary.json").write_text(json.dumps(to_jsonable(summary), indent=1), encoding="utf-8")
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["pull", "analyse", "all"])
    ap.add_argument("--group", default="primary,heldout")
    a = ap.parse_args(argv)
    rt = route_table()
    groups = a.group.split(",")
    rt = pd.concat([rt[rt["group"] == g] for g in groups], ignore_index=True)
    status = None
    if a.what in ("pull", "all"):
        status = pull_all(rt)
        status["n_requests_this_run"] = N_REQUESTS[0]
        status["stop_file"] = STOP_FILE.exists()
        print(json.dumps(status, indent=1, default=str))
    if a.what in ("analyse", "all"):
        s = write_outputs(rt, status)
        for key in ("primary", "heldout_ace_2025_26", "primary_warning_selection", "heldout_warning_selection"):
            p = s[key]
            if p.get("n_routes"):
                h = p["headline_D_mile_weighted"]
                print(f"{key}: {h['est_pct']:+.2f}% [{h['lo_pct']:+.2f}, {h['hi_pct']:+.2f}] n={p['n_routes']} routes, "
                      f"{p['n_stretches']} stretches")


if __name__ == "__main__":
    main()
