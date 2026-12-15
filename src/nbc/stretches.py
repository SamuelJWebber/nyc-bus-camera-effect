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
    groups = [(None, np.arange(len(sg)))]
    if by_direction:
        groups = [(d, np.flatnonzero(sg["direction"].values == d)) for d in sorted(sg["direction"].unique())]
    out = []
    for d, idx in groups:
        keys, dists = [], []
        for _, p in pts.iterrows():
            if pd.isna(p["lat"]) or pd.isna(p["lon"]) or len(idx) == 0:
                keys.append(None)
                dists.append(np.nan)
                continue
            px, py = local_xy(p["lat"], p["lon"], lat_ref, lon_ref)
            dd = point_segment_distance(px, py, ax[idx], ay[idx], bx[idx], by[idx])
            j = int(np.argmin(dd))
            if dd[j] <= max_m:
                keys.append(sg["key"].iloc[idx[j]])
            else:
                keys.append(None)
            dists.append(float(dd[j]))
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


def route_window(meta, use_censor: bool = True) -> dict[int, pd.Timestamp]:
    end = STRETCH_DATA_END
    if use_censor and pd.notna(meta["censor_from"]):
        end = min(end, add_months(meta["censor_from"], -1))
    return allowed_window(meta["f"], meta["breaks"], meta["cbd"], DATA_START, end)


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

def _cached(path: Path, dataset: str, query: str) -> pd.DataFrame:
    if path.exists():
        return pd.read_csv(path, dtype=str, keep_default_na=False)
    rows = soql(dataset, query)
    path.parent.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(rows)
    df.to_csv(path, index=False)
    path.with_suffix(".json").write_text(json.dumps({
        "dataset": dataset, "query": query, "rows": len(df),
        "pulled_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "user_agent": USER_AGENT}, indent=1))
    return pd.read_csv(path, dtype=str, keep_default_na=False)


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


def pull_all(routes: pd.DataFrame, log=print) -> dict:
    """Pull stretch and violation aggregates for every route that can qualify (with or without the ACE censor)."""
    status = {"pulled": [], "skipped": {}, "failed": {}}
    for _, meta in routes.iterrows():
        ok, why = a_priori(meta, True)
        ok2, _ = a_priori(meta, False)
        if not (ok or ok2):
            status["skipped"][meta["route"]] = why
            continue
        t = time.time()
        try:
            sp = pull_stretches(meta)
            vi = pull_violations(meta)
        except SourceBlocked as e:
            status["failed"][meta["route"]] = str(e)
            log(f"STOP: {e}")
            status["blocked"] = str(e)
            break
        except Exception as e:  # keep going with other routes; reported
            status["failed"][meta["route"]] = f"{e.__class__.__name__}: {e}"[:300]
            log(f"{meta['route']}: FAILED {e}")
            continue
        status["pulled"].append(meta["route"])
        log(f"{meta['route']} ({meta['set']}): {len(sp)} stretch rows, {len(vi)} violation rows, {time.time() - t:.0f}s")
    return status
