"""Queens Bus Network Redesign: each Queens route's phase read from the data, and a sensitivity run with per-route
breaks. AFTER-FREEZE SENSITIVITY CHECK, not part of SPEC.md v1 (the frozen study drops 2025-06..2025-09 for every
Queens local route because the per-route phase list is only on mta.info).

    PYTHONPATH=src python3 -m nbc.queens fetch   # pull: one aggregate request per month, 2025-04..2025-11
    PYTHONPATH=src python3 -m nbc.queens         # classify from saved data, rerun AB and H, write results

The fetch contacts only data.ny.gov (dataset kufs-yh3x, MTA Bus Route Segment Speeds: Beginning 2025), with the
User-Agent "nyc-bus-cameras-study", no token, one month per request, Queens local routes only (route_id 'Q%', not
'QM%': the dataset's own borough field puts the SBS routes Q44+, Q52+, Q53+, Q70+ under "Other"). On a 429 or 403 it
writes data/raw/queens/BLOCKED.txt and stops. Raw JSON goes to data/raw/queens/ (gitignored); a compact copy that
the analysis reads is data/external/queens_timepoint_pairs_2025.csv.gz.

Phase rule (fixed before any rerun; see `classify` and `Rule`). For a route and two months a, b: its trip-weighted
mix over timepoint pairs p = (direction, timepoint, next timepoint), School trips left out, and the share that moved,
d(a, b) = 1 - matched share. A pair is matched if it carries trips in both months with a road distance within
0.05 mi; a vanished pair and a new pair of the same direction are also matched (a stop-id relabel) if both endpoints
lie within 60 m and the distances agree within 0.05 mi. Phase 1 starts Sunday 2025-06-29 (June mixed, July the first
full new month), phase 2 Sunday 2025-08-31 (August mixed, September the first full new month). With tau = 0.10:

    phase 1: d(05,07) >= tau, and the July mix holds through October, d(07,10) < tau   -> drop/split 2025-06, 2025-07
    phase 2: d(05,06), d(05,07) < tau and d(07,09) >= tau                             -> drop/split 2025-08, 2025-09
    none:    d(05,06), d(05,07), d(07,10), d(05,10) < tau, and weekday mileage (cudb-vcni) within 25% of the Queens
             median change across each phase                                            -> no Queens break
    new_route / retired: first (last) month with trips at a phase; the partial month and the next are dropped
             (all four months if the route also changed at the other phase)
    unclear: anything else (changed in both windows, changed again after July, months missing) -> frozen 4-month drop

The two dropped months of each phase are exactly the segments the break entries make in `study.split_segments`:
months up to the month before the first break month form one segment, months after the second another.
"""
from __future__ import annotations

import dataclasses
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from nbc import study

ROOT = study.ROOT
DATA = study.DATA
RAW = DATA / "raw" / "queens"
PAIRS_CSV = DATA / "external" / "queens_timepoint_pairs_2025.csv.gz"
STOPS_CSV = DATA / "external" / "queens_timepoint_stops_2025.csv"
PHASE_CSV = DATA / "external" / "queens_redesign_phase.csv"
OUT = study.RESULTS / "queens_phase"

DATASET = "kufs-yh3x"
BASE_URL = f"https://data.ny.gov/resource/{DATASET}.json"
USER_AGENT = "nyc-bus-cameras-study"
MONTHS = [f"2025-{m:02d}-01" for m in range(4, 12)]  # 2025-04 .. 2025-11
ROUTE_FILTER = "route_id like 'Q%' AND route_id not like 'QM%'"
LIMIT = 50000
TIMEOUT_S = 300
PAUSE_S = 1.0
MAX_REQUESTS = 20

PHASE1_MONTHS = ("2025-06-01", "2025-07-01")  # June mixed (new from 06-29), July first full new month
PHASE2_MONTHS = ("2025-08-01", "2025-09-01")  # August mixed (new from 08-31), September first full new month
FROZEN_EVENT = "Queens Bus Network Redesign window (all Queens local routes)"


# ---------------------------------------------------------------------------------------------------- fetch

def pair_query(year: int, mon: int, extra_where: str = "") -> str:
    """SoQL for one month: trips and row counts per route, direction, route type, timepoint pair and distance."""
    where = f"year = {year} AND month = {mon} AND {ROUTE_FILTER}" + (f" AND {extra_where}" if extra_where else "")
    return (
        "SELECT route_id, direction, route_type, timepoint_stop_id, next_timepoint_stop_id, road_distance, "
        "min(stop_order) AS stop_order, sum(bus_trip_count) AS trips, count(*) AS n_rows "
        f"WHERE {where} "
        "GROUP BY route_id, direction, route_type, timepoint_stop_id, next_timepoint_stop_id, road_distance "
        "ORDER BY route_id, direction, route_type, timepoint_stop_id, next_timepoint_stop_id, road_distance "
        f"LIMIT {LIMIT}"
    )


def stops_query(which: str) -> str:
    """Names and coordinates of every timepoint (which='timepoint') or next timepoint (which='next_timepoint') seen
    on Queens local routes over the pulled months: used only to tell a stop-id relabel from a real change."""
    lo, hi = int(MONTHS[0][5:7]), int(MONTHS[-1][5:7])
    c = f"{which}_stop"
    return (f"SELECT {c}_id AS stop_id, {c}_name AS stop_name, {c}_latitude AS lat, {c}_longitude AS lon, "
            f"count(*) AS n_rows WHERE year = 2025 AND month >= {lo} AND month <= {hi} AND {ROUTE_FILTER} "
            f"GROUP BY {c}_id, {c}_name, {c}_latitude, {c}_longitude ORDER BY {c}_id LIMIT {LIMIT}")


def count_query() -> str:
    lo, hi = int(MONTHS[0][5:7]), int(MONTHS[-1][5:7])
    return ("SELECT month, count(*) AS n_rows, sum(bus_trip_count) AS trips "
            f"WHERE year = 2025 AND month >= {lo} AND month <= {hi} AND {ROUTE_FILTER} GROUP BY month ORDER BY month")


class Blocked(RuntimeError):
    pass


_N_REQUESTS = 0


def _get(query: str) -> list[dict]:
    """One GET to data.ny.gov with the study's User-Agent. Stops for the day on 429/403."""
    global _N_REQUESTS
    import requests

    if (RAW / "BLOCKED.txt").exists():
        raise Blocked((RAW / "BLOCKED.txt").read_text(encoding="utf-8"))
    if _N_REQUESTS >= MAX_REQUESTS:
        raise RuntimeError(f"request budget of {MAX_REQUESTS} used up")
    _N_REQUESTS += 1
    time.sleep(PAUSE_S)
    r = requests.get(BASE_URL, params={"$query": query}, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_S)
    if r.status_code in (429, 403):
        RAW.mkdir(parents=True, exist_ok=True)
        (RAW / "BLOCKED.txt").write_text(
            f"{utc_now()} HTTP {r.status_code} from {BASE_URL}\n{r.text[:500]}\n"
            "No further requests to data.ny.gov today (rule: stop on the first 429/403).\n",
            encoding="utf-8")
        raise Blocked(f"HTTP {r.status_code}")
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
    return r.json()


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fetch(months=MONTHS) -> dict:
    """Pull each month once (skipped if already on disk). A month that fails (e.g. a query timeout) is split by
    the route number's first digit, never widened. Returns a log dict."""
    RAW.mkdir(parents=True, exist_ok=True)
    log = {}
    for m in months:
        path = RAW / f"{DATASET}_{m[:7]}.json"
        if path.exists():
            log[m] = "on disk"
            continue
        y, mo = int(m[:4]), int(m[5:7])
        t0 = time.time()
        try:
            rows = _get(pair_query(y, mo))
            parts = ["all"]
        except Blocked:
            raise
        except Exception as exc:  # timeout or server error: split by route prefix, never widen
            print(f"{m}: {exc!r}; splitting by route prefix", flush=True)
            rows, parts = [], []
            for d in "123456789":
                rows += _get(pair_query(y, mo, f"route_id like 'Q{d}%'"))
                parts.append(f"Q{d}%")
        if len(rows) >= LIMIT:
            raise RuntimeError(f"{m}: {len(rows)} rows hit the limit {LIMIT}")
        path.write_text(json.dumps({"dataset": DATASET, "month": m, "query": pair_query(y, mo), "parts": parts,
                                    "pulled_utc": utc_now(), "n": len(rows), "rows": rows}), encoding="utf-8")
        log[m] = f"{len(rows)} rows, {time.time() - t0:.0f} s, parts {parts}"
        print(m, log[m], flush=True)
    cpath = RAW / f"{DATASET}_month_counts.json"
    if not cpath.exists():
        rows = _get(count_query())
        cpath.write_text(json.dumps({"query": count_query(), "pulled_utc": utc_now(), "rows": rows}), encoding="utf-8")
        log["counts"] = rows
    for which in ("timepoint", "next_timepoint"):
        spath = RAW / f"{DATASET}_stops_{which}.json"
        if not spath.exists():
            rows = _get(stops_query(which))
            if len(rows) >= LIMIT:
                raise RuntimeError(f"stops {which}: {len(rows)} rows hit the limit")
            spath.write_text(json.dumps({"query": stops_query(which), "pulled_utc": utc_now(), "rows": rows}),
                             encoding="utf-8")
            log[f"stops_{which}"] = f"{len(rows)} rows"
    compact()
    compact_stops()
    return log


def compact_stops() -> pd.DataFrame:
    """Raw stop lists -> data/external/queens_timepoint_stops_2025.csv (one row per stop id: most common name and
    coordinates)."""
    frames = []
    for which in ("timepoint", "next_timepoint"):
        spath = RAW / f"{DATASET}_stops_{which}.json"
        if spath.exists():
            frames.append(pd.DataFrame(json.loads(spath.read_text(encoding="utf-8"))["rows"]))
    s = pd.concat(frames, ignore_index=True)
    for c in ("lat", "lon", "n_rows"):
        s[c] = pd.to_numeric(s[c], errors="coerce")
    s = (s.sort_values(["stop_id", "n_rows"], ascending=[True, False])
          .groupby("stop_id", as_index=False)
          .agg(stop_name=("stop_name", "first"), lat=("lat", "first"), lon=("lon", "first"), n_rows=("n_rows", "sum")))
    s.to_csv(STOPS_CSV, index=False, lineterminator="\n")
    return s


def compact() -> pd.DataFrame:
    """Raw month JSON -> one compact CSV (data/external/queens_timepoint_pairs_2025.csv.gz), checked against the
    per-month row counts."""
    frames, meta = [], {}
    for m in MONTHS:
        path = RAW / f"{DATASET}_{m[:7]}.json"
        if not path.exists():
            continue
        j = json.loads(path.read_text(encoding="utf-8"))
        f = pd.DataFrame(j["rows"])
        f.insert(0, "month", m)
        frames.append(f)
        meta[m] = j["pulled_utc"]
    df = pd.concat(frames, ignore_index=True)
    for c in ("trips", "n_rows", "stop_order", "road_distance"):
        df[c] = pd.to_numeric(df[c])
    cpath = RAW / f"{DATASET}_month_counts.json"
    if cpath.exists():
        counts = {int(r["month"]): int(r["n_rows"]) for r in json.loads(cpath.read_text(encoding="utf-8"))["rows"]}
        got = df.groupby(df["month"].str[5:7].astype(int))["n_rows"].sum().to_dict()
        bad = {k: (got.get(k), v) for k, v in counts.items() if got.get(k) != v}
        if bad:
            raise RuntimeError(f"row counts do not match the source counts: {bad}")
    cols = ["month", "route_id", "direction", "route_type", "timepoint_stop_id", "next_timepoint_stop_id",
            "road_distance", "stop_order", "trips", "n_rows"]
    df = df[cols].sort_values(cols[:7]).reset_index(drop=True)
    PAIRS_CSV.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(PAIRS_CSV, index=False, compression={"method": "gzip", "mtime": 0}, lineterminator="\n")
    return df


def fetch_main() -> int:
    try:
        log = fetch()
    except Blocked as exc:
        print("BLOCKED:", exc)
        return 2
    print(json.dumps(log, indent=1, default=str))
    return 0


# ---------------------------------------------------------------------------------------------------- classify

@dataclasses.dataclass(frozen=True)
class Rule:
    tau: float = 0.10  # share of the trip-weighted pair mix that must move to count as a change
    dist_tol_mi: float = 0.05  # same pair, road distance changed by more than this = a path change
    relabel_m: float = 60.0  # vanished + new pair with both endpoints this close (and same distance) = a relabel
    mileage_guard: float = 0.25  # "none" also needs weekday mileage within 25% of the Queens median change
    regular_share: float = 0.01  # pairs below 1% of a route-month's trips are not counted in the evidence text


def m(s: str) -> str:
    """'05' -> '2025-05-01'."""
    return f"2025-{s}-01"


def load_pairs(path: Path = PAIRS_CSV) -> pd.DataFrame:
    return pd.read_csv(path, dtype={"route_id": str, "timepoint_stop_id": str, "next_timepoint_stop_id": str,
                                    "direction": str, "route_type": str, "month": str})


def load_stops(path: Path = STOPS_CSV) -> dict[str, tuple[float, float]]:
    """stop id -> (x, y) in metres (local flat projection), for stops with coordinates."""
    s = pd.read_csv(path, dtype={"stop_id": str})
    s = s.dropna(subset=["lat", "lon"])
    k = np.cos(np.radians(40.7))
    return {r.stop_id: (r.lon * 111320.0 * k, r.lat * 110540.0) for r in s.itertuples()}


def route_mixes(pairs: pd.DataFrame) -> dict[tuple[str, str], dict[tuple, tuple[float, float]]]:
    """(route, month) -> {(direction, timepoint, next timepoint): (trip share, trip-weighted road distance)}.
    School and School Limited trips are left out (they stop in July and August)."""
    p = pairs[~pairs["route_type"].fillna("").str.startswith("School")].copy()
    p = p[p["trips"] > 0]
    p["td"] = p["trips"] * p["road_distance"]
    g = p.groupby(["route_id", "month", "direction", "timepoint_stop_id", "next_timepoint_stop_id"],
                  as_index=False).agg(trips=("trips", "sum"), td=("td", "sum"))
    out: dict = {}
    for (route, month_), x in g.groupby(["route_id", "month"]):
        tot = x["trips"].sum()
        out[(route, month_)] = {(r.direction, r.timepoint_stop_id, r.next_timepoint_stop_id):
                                (r.trips / tot, r.td / r.trips) for r in x.itertuples()}
    return out


def _near(a: str, b: str, xy: dict, radius: float) -> bool:
    if a == b:
        return True
    if a not in xy or b not in xy:
        return False
    return float(np.hypot(xy[a][0] - xy[b][0], xy[a][1] - xy[b][1])) <= radius


def mix_change(A: dict | None, B: dict | None, xy: dict, rule: Rule = Rule()) -> dict:
    """Share of the pair mix that moved from month A to month B, and counts for the evidence text.
    Returns d (nan if a month is missing), n_a / n_b (regular pairs), replaced (regular pairs of A not carried
    over), added (regular pairs of B not carried over), relabels (pairs matched only as relabels)."""
    if not A or not B:
        return {"d": np.nan, "n_a": len(A or {}), "n_b": len(B or {}), "replaced": None, "added": None,
                "relabels": 0}
    ra = {k: v[0] for k, v in A.items()}
    rb = {k: v[0] for k, v in B.items()}
    got_a = dict.fromkeys(A, 0.0)
    got_b = dict.fromkeys(B, 0.0)
    matched = 0.0
    for k in sorted(set(A) & set(B)):
        if abs(A[k][1] - B[k][1]) <= rule.dist_tol_mi:
            x = min(ra[k], rb[k])
            matched += x
            ra[k] -= x
            rb[k] -= x
            got_a[k] += x
            got_b[k] += x
    relabels = 0
    for ka in sorted(A, key=lambda k: (-ra[k], k)):
        for kb in sorted(B, key=lambda k: (-rb[k], k)):
            if ra[ka] <= 1e-12:
                break
            if rb[kb] <= 1e-12 or ka[0] != kb[0] or ka == kb:
                continue
            if (_near(ka[1], kb[1], xy, rule.relabel_m) and _near(ka[2], kb[2], xy, rule.relabel_m)
                    and abs(A[ka][1] - B[kb][1]) <= rule.dist_tol_mi):
                x = min(ra[ka], rb[kb])
                matched += x
                ra[ka] -= x
                rb[kb] -= x
                got_a[ka] += x
                got_b[kb] += x
                relabels += 1
    reg_a = [k for k in A if A[k][0] >= rule.regular_share]
    reg_b = [k for k in B if B[k][0] >= rule.regular_share]
    return {"d": float(max(0.0, 1.0 - matched)), "n_a": len(reg_a), "n_b": len(reg_b),
            "replaced": sum(got_a[k] < 0.5 * A[k][0] for k in reg_a),
            "added": sum(got_b[k] < 0.5 * B[k][0] for k in reg_b), "relabels": relabels}


def mileage_changes(speeds: pd.DataFrame, routes: list[str]) -> pd.DataFrame:
    """Weekday mileage (cudb-vcni) log changes May->Jul and Jul->Sep 2025, minus the Queens median change."""
    s = speeds[speeds["route"].isin(routes)].pivot(index="route", columns="month", values="mileage")
    s.columns = [c.strftime("%Y-%m-01") for c in s.columns]
    out = pd.DataFrame(index=sorted(routes))
    for name, a, b in (("mi_p1", m("05"), m("07")), ("mi_p2", m("07"), m("09"))):
        if a in s.columns and b in s.columns:
            x = np.log(s[b] / s[a]).replace([np.inf, -np.inf], np.nan)
            out[name] = x - x.median()
        else:
            out[name] = np.nan
    return out


CHECKS = [("05", "06"), ("05", "07"), ("07", "09"), ("07", "10"), ("05", "10"), ("04", "05"), ("09", "10"),
          ("10", "11")]


def _months_with_trips(mixes: dict, route: str) -> list[str]:
    return [mm for mm in MONTHS if mixes.get((route, mm))]


def _pct(x) -> str:
    return "n/a" if x is None or not np.isfinite(x) else f"{100 * x:.0f}%"


def _ev(c: dict, a: str, b: str) -> str:
    return (f"pairs {a[:7]} -> {b[:7]}: {c['replaced']} of {c['n_a']} replaced, {c['added']} new, "
            f"{_pct(c['d'])} of trips moved")


def classify_route(route: str, mixes: dict, xy: dict, mileage: dict | None = None, rule: Rule = Rule()) -> dict:
    """Phase of one route from its monthly pair mixes (see the module docstring)."""
    have = _months_with_trips(mixes, route)
    ch = {f"{a}>{b}": mix_change(mixes.get((route, m(a))), mixes.get((route, m(b))), xy, rule) for a, b in CHECKS}
    d = {k: v["d"] for k, v in ch.items()}
    tau = rule.tau
    row = {"route": route, "months_with_trips": f"{have[0][:7]}..{have[-1][:7]}" if have else ""}
    row.update({f"d_{k.replace('>', '_')}": (None if not np.isfinite(v) else round(v, 3)) for k, v in d.items()})
    mi = mileage or {}
    row["mileage_change_p1"] = None if not np.isfinite(mi.get("mi_p1", np.nan)) else round(float(mi["mi_p1"]), 3)
    row["mileage_change_p2"] = None if not np.isfinite(mi.get("mi_p2", np.nan)) else round(float(mi["mi_p2"]), 3)
    lo = lambda k: np.isfinite(d[k]) and d[k] < tau  # noqa: E731
    hi = lambda k: np.isfinite(d[k]) and d[k] >= tau  # noqa: E731
    months_compared = "2025-05 vs 2025-06, 2025-07; 2025-07 vs 2025-09, 2025-10; 2025-05 vs 2025-10"
    if not have:
        row.update(phase="unclear", break_months=list(PHASE1_MONTHS + PHASE2_MONTHS), months_compared="",
                   evidence="no Queens timepoint pairs in kufs-yh3x 2025-04..11 (route id not pulled)")
        return row
    first, last = have[0], have[-1]
    if first > m("05"):  # new route
        if first in PHASE1_MONTHS:
            later = ch["07>10"]
            two = hi("07>10")
            bm = list(PHASE1_MONTHS + PHASE2_MONTHS) if two else list(PHASE1_MONTHS)
            ev = (f"first trips {first[:7]} (phase 1 start 2025-06-29); " + _ev(later, m("07"), m("10"))
                  + ("; changed again after July, all four months dropped" if two else ""))
            row.update(phase="new_route", break_months=bm, months_compared="2025-07 vs 2025-10", evidence=ev)
        elif first in PHASE2_MONTHS:
            later = mix_change(mixes.get((route, m("09"))), mixes.get((route, m("11"))), xy, rule)
            row.update(phase="new_route", break_months=list(PHASE2_MONTHS), months_compared="2025-09 vs 2025-11",
                       evidence=f"first trips {first[:7]} (phase 2 start 2025-08-31); " + _ev(later, m("09"), m("11")))
        else:
            row.update(phase="unclear", break_months=list(PHASE1_MONTHS + PHASE2_MONTHS), months_compared="",
                       evidence=f"first trips {first[:7]}, not at a phase date")
        return row
    if last < m("11"):  # retired
        if last in PHASE1_MONTHS:
            bm, ph = list(PHASE1_MONTHS), "phase 1 start 2025-06-29"
        elif last in PHASE2_MONTHS:
            bm, ph = list(PHASE2_MONTHS), "phase 2 start 2025-08-31"
        else:
            bm, ph = list(PHASE1_MONTHS + PHASE2_MONTHS), "not at a phase date"
        row.update(phase="retired", break_months=bm, months_compared=f"months with trips (last {last[:7]})",
                   evidence=f"last trips {last[:7]} ({ph}); " + _ev(ch["04>05"], m("04"), m("05")))
        return row
    if any(mm not in have for mm in (m("05"), m("06"), m("07"), m("09"), m("10"))):
        row.update(phase="unclear", break_months=list(PHASE1_MONTHS + PHASE2_MONTHS), months_compared=months_compared,
                   evidence="months missing inside 2025-05..2025-10: " + ", ".join(mm[:7] for mm in MONTHS
                                                                                     if mm not in have))
        return row
    p1, p2 = ch["05>07"], ch["07>09"]
    ev1, ev2 = _ev(p1, m("05"), m("07")), _ev(p2, m("07"), m("09"))
    tail = []
    if hi("10>11"):
        tail.append(f"later change outside the window: {_ev(ch['10>11'], m('10'), m('11'))}")
    if hi("04>05"):
        tail.append(f"earlier change: {_ev(ch['04>05'], m('04'), m('05'))}")
    tail = ("; " + "; ".join(tail)) if tail else ""
    guard = rule.mileage_guard
    mi_big = [k for k in ("mi_p1", "mi_p2") if np.isfinite(mi.get(k, np.nan)) and abs(mi[k]) > np.log1p(guard)]
    if hi("05>07") and lo("07>10"):
        row.update(phase="1", break_months=list(PHASE1_MONTHS), months_compared="2025-05 vs 2025-07; 2025-07 vs 2025-10",
                   evidence=f"{ev1}; stable after: {_ev(ch['07>10'], m('07'), m('10'))}{tail}")
    elif lo("05>06") and lo("05>07") and hi("07>09"):
        row.update(phase="2", break_months=list(PHASE2_MONTHS),
                   months_compared="2025-05 vs 2025-06, 2025-07; 2025-07 vs 2025-09",
                   evidence=f"{ev2}; stable before: {ev1}{tail}")
    elif lo("05>06") and lo("05>07") and lo("07>10") and lo("05>10") and not mi_big:
        row.update(phase="none", break_months=[], months_compared=months_compared,
                   evidence=f"no change: {ev1}; {ev2}; 2025-05 -> 2025-10 {_pct(d['05>10'])} of trips moved{tail}")
    else:
        why = []
        if hi("05>07") and hi("07>10"):
            why.append(f"changed at phase 1 ({ev1}) and again after July ({_ev(ch['07>10'], m('07'), m('10'))})")
        elif hi("05>07") or hi("05>06"):
            why.append(f"changed May-July ({ev1}; May -> June {_pct(d['05>06'])})")
        if hi("07>09") and not (hi("05>07") and hi("07>10")):
            why.append(f"and at phase 2 ({ev2})")
        if not why and (hi("07>10") or hi("05>10")):
            why.append(f"change after the phase dates ({_ev(ch['07>10'], m('07'), m('10'))}; "
                       f"Sep -> Oct {_pct(d['09>10'])})")
        if not why and mi_big:
            why.append("no timepoint change but weekday mileage moved by more than 25% against the Queens median ("
                       + ", ".join(f"{k}: {100 * (np.exp(mi[k]) - 1):+.0f}%" for k in mi_big) + ")")
        if not why:
            why.append("rule not met")
        row.update(phase="unclear", break_months=list(PHASE1_MONTHS + PHASE2_MONTHS), months_compared=months_compared,
                   evidence="; ".join(why) + tail)
    return row


def classify(pairs: pd.DataFrame, xy: dict, speeds: pd.DataFrame | None = None, routes: list[str] | None = None,
             rule: Rule = Rule()) -> pd.DataFrame:
    """Phase table for every route in `routes` (default: every route in the pairs file)."""
    mixes = route_mixes(pairs)
    routes = sorted(set(pairs["route_id"])) if routes is None else sorted(routes)
    mil = mileage_changes(speeds, routes) if speeds is not None else pd.DataFrame(index=routes)
    rows = [classify_route(r, mixes, xy, mil.loc[r].to_dict() if r in mil.index else None, rule) for r in routes]
    t = pd.DataFrame(rows)
    t["break_months"] = t["break_months"].map(lambda x: ";".join(s[:7] for s in x))
    return t


# ---------------------------------------------------------------------------------------------------- breaks

def per_route_breaks(frozen: list[dict], table: pd.DataFrame,
                     label: str = "Queens redesign, per-route break from kufs-yh3x timepoints (after-freeze sensitivity)"
                     ) -> list[dict]:
    """Replace the frozen all-Queens window entries by per-route entries. Every route of the frozen window gets the
    months of its row in `table` (break_months, ';'-joined YYYY-MM); a route missing from the table keeps all four
    months. All other breaks (Bronx, fare-free, the dated CB10 lists in dates.csv) are kept unchanged."""
    window = [b for b in frozen if b["event"] == FROZEN_EVENT]
    if not window:
        raise ValueError("no frozen Queens window entries in the break list")
    queens = sorted(set().union(*(set(b["routes"]) for b in window)))
    frozen_months = sorted({study.month(b["date"]).strftime("%Y-%m-01") for b in window})
    bm = {r: [f"{x}-01" for x in str(s).split(";") if x] for r, s in zip(table["route"], table["break_months"].fillna(""))}
    out = [dict(b) for b in frozen if b["event"] != FROZEN_EVENT]
    for mm in frozen_months:
        rs = sorted(r for r in queens if mm in bm.get(r, frozen_months))
        if rs:
            out.append({"event": label, "date": mm, "routes": rs})
    return out


def panel_drops(panel: pd.DataFrame, routes: list[str], months=("2025-05-01", "2025-06-01", "2025-07-01",
                                                                 "2025-08-01", "2025-09-01", "2025-10-01")) -> dict:
    """For checking: per route, which of these months are usable and their segment ids."""
    p = panel[panel["route"].isin(routes) & panel["month"].isin(pd.to_datetime(list(months)))]
    out = {}
    for r, x in p.groupby("route"):
        out[r] = {mm.strftime("%Y-%m"): {"usable": bool(u), "segment": int(s)}
                  for mm, u, s in zip(x["month"], x["usable"], x["segment"])}
    return out


def verify_panel(panel: pd.DataFrame, table: pd.DataFrame, other_breaks: list[dict],
                 window=("2025-06-01", "2025-07-01", "2025-08-01", "2025-09-01")) -> list[dict]:
    """Check the rebuilt panel against the phase table: for every route of the table in the panel and every month
    of the frozen window that has a speed, the month is unusable exactly when it is one of the route's
    break_months or a month of another (non-Queens-window) break listing the route. Returns the mismatches."""
    p = panel.set_index(["route", "month"])
    extra: dict[str, set] = {}
    for b in other_breaks:
        for r in b["routes"]:
            extra.setdefault(r, set()).add(study.month(b["date"]).strftime("%Y-%m-01"))
    bad = []
    for r, bm in zip(table["route"], table["break_months"].fillna("")):
        expected = {f"{x}-01" for x in str(bm).split(";") if x} | extra.get(r, set())
        for mm in window:
            key = (r, pd.Timestamp(mm))
            if key not in p.index or pd.isna(p.loc[key, "y"]):
                continue
            dropped = not bool(p.loc[key, "usable"])
            if dropped != (mm in expected):
                bad.append({"route": r, "month": mm[:7], "dropped": dropped, "expected_dropped": mm in expected})
    return bad


# ---------------------------------------------------------------------------------------------------- run

def _summ(log: dict, name: str) -> dict:
    e = log.get(name, {})
    s = e.get("summaries_pct", {})
    return {"n_events": e.get("n_events"), "n_events_with_estimates": e.get("n_events_with_estimates"),
            "n_routes_with_post_estimates": e.get("n_events_with_post_estimates"),
            "post_e0_11_pct": s.get("post"), "pre_e-12_-4_pct": s.get("pre"),
            "placebo_pct": s.get("placebo")}


def _per_event_post(res) -> dict:
    pe = res.per_event
    x = pe[pe["used"] & (pe["e"] >= 0) & (pe["e"] <= 11)]
    return {r: {"mean_att_pct_e0_11": round(study.pct(g["att"].mean()), 2), "n_e": int(len(g))}
            for r, g in x.groupby("route")}


def run_sensitivity(table: pd.DataFrame, out: Path = OUT, other_tables: dict | None = None) -> dict:
    """AB, A, B and H with the frozen breaks and with per-route Queens breaks; placebo (12 months early) and
    overnight placebo for AB and H, so the SPEC section 9 rule can be applied to both. `other_tables` (tag -> phase
    table, e.g. other thresholds): AB and H primary only."""
    from nbc.run import Runner, overnight_events
    from nbc.study import Config

    r = Runner(Config(), out.name)
    frozen = [dict(b) for b in r.redesigns]
    results = {}
    per_event = {}
    checks = {}
    camera_queens = sorted(x for x in r.starts["route"].unique() if x.startswith("Q"))
    for tag, t in (other_tables or {}).items():
        r.redesigns = per_route_breaks(frozen, t)
        r._panels = {}
        for which in ("AB", "H"):
            r.run(f"{which}_{tag}", study.build_events(r.starts, which), save_curve=False)
    for tag, breaks in (("frozen", frozen), ("queens_phase", per_route_breaks(frozen, table))):
        r.redesigns = breaks
        r._panels = {}
        for which in ("AB", "A", "B", "H"):
            ev = study.build_events(r.starts, which)
            res = r.run(f"{which}_{tag}", ev, save_curve=which in ("AB", "H"))
            per_event[f"{which}_{tag}"] = _per_event_post(res)
            if which in ("AB", "H"):
                r.run(f"{which}_{tag}_placebo12", study.build_events(r.starts, which, placebo_shift=12),
                      extra_windows={"placebo": (0, 9)}, save_curve=False)
                ov = overnight_events(ev)
                r.run(f"{which}_{tag}_overnight", ov, outcome="overnight", save_curve=False)
                # robustness R1 (never-camera routes may be controls): where the Queens control pool is not empty
                res1 = r.run(f"{which}_{tag}_R1", ev, control_rule="not_yet_or_never")
                per_event[f"{which}_{tag}_R1"] = _per_event_post(res1)
        checks[tag] = panel_drops(r.panel("y"), camera_queens)
        results[tag] = {"breaks": breaks}
        if tag == "queens_phase":
            others = [b for b in frozen if b["event"] != FROZEN_EVENT]
            cbd = set(r.panel("y").attrs.get("cbd_routes", []))
            in_panel = table[table["route"].isin(set(r.panel("y")["route"])) & ~table["route"].isin(cbd)]
            checks["mismatches_vs_phase_table"] = verify_panel(r.panel("y"), in_panel, others)
            checks["n_routes_checked"] = int(len(in_panel))
    r.redesigns = frozen
    r._panels = {}
    return {"log": r.log, "per_event": per_event, "panel_checks": checks, "breaks": results}


def verdict_of(log: dict, which: str, tag: str) -> dict:
    """SPEC section 9 rule (as in nbc.verdict) on one set and break choice."""
    def s(name, w):
        v = log.get(name, {}).get("summaries_logpoints", {}).get(w)
        return None if not v or v.get("est") is None else v
    post, pre = s(f"{which}_{tag}", "post"), s(f"{which}_{tag}", "pre")
    plac, night = s(f"{which}_{tag}_placebo12", "placebo"), s(f"{which}_{tag}_overnight", "post")
    pp = None if plac is None else bool(plac["lo"] <= 0 <= plac["hi"])
    npass = None if night is None else bool(night["lo"] <= 0 <= night["hi"])
    v = None if post is None or pre is None else study.verdict(post, pre, [pp, npass])
    f = lambda d: None if d is None else {k: round(study.pct(d[k]), 2) for k in ("est", "lo", "hi")}  # noqa: E731
    return {"verdict": v, "post_pct": f(post), "pre_pct": f(pre), "placebo12_pct": f(plac), "placebo12_pass": pp,
            "overnight_pct": f(night), "overnight_pass": npass}


def compare_to_committed(log: dict) -> dict:
    """Frozen-break reruns against the committed results/confirm and results/heldout summaries."""
    out = {}
    for which, stage, name in (("AB", "confirm", "AB_primary"), ("A", "confirm", "A_primary"),
                               ("B", "confirm", "B_primary"), ("H", "heldout", "H_primary"),
                               ("AB_R1", "confirm", "AB_R1_never_too"), ("H_R1", "heldout", "H_R1_never_too"),
                               ("AB_placebo12", "confirm", "AB_placebo12"), ("H_placebo12", "heldout", "H_placebo12"),
                               ("AB_overnight", "confirm", "AB_overnight"), ("H_overnight", "heldout", "H_overnight")):
        path = study.RESULTS / stage / "summary.json"
        if not path.exists():
            continue
        committed = json.loads(path.read_text(encoding="utf-8"))["runs"].get(name, {})
        w, _, suffix = which.partition("_")
        mine = log.get(f"{w}_frozen" + (f"_{suffix}" if suffix else ""), {})
        a, b = committed.get("summaries_pct", {}), mine.get("summaries_pct", {})
        same = all(a.get(win, {}).get(k) == b.get(win, {}).get(k)
                   for win in ("post", "pre", "placebo") for k in ("est", "lo", "hi"))
        same = same and committed.get("n_events_with_post_estimates") == mine.get("n_events_with_post_estimates")
        out[which] = {"committed": f"results/{stage}/summary.json runs.{name}", "identical": bool(same),
                      "committed_post_pct": a.get("post"), "rerun_post_pct": b.get("post")}
    return out


def phase_counts(table: pd.DataFrame, routes: list[str] | None = None) -> dict:
    t = table if routes is None else table[table["route"].isin(routes)]
    return {str(k): int(v) for k, v in t["phase"].value_counts().sort_index().items()}


CB10 = {"1": ["Q3", "Q51", "Q112"], "2": ["Q7", "Q8", "Q9", "Q10", "Q11", "Q24", "Q37", "Q52+", "Q56", "Q60", "Q80"]}


def cb10_check(table: pd.DataFrame) -> list[dict]:
    """The only per-route phase list outside mta.info (Queens CB10 deck, May 2025; docs/DATES.md) against the data."""
    t = table.set_index("route")
    rows = []
    for ph, rs in CB10.items():
        for r in rs:
            if r not in t.index:
                rows.append({"route": r, "cb10_phase": ph, "data_phase": None, "agrees": None})
                continue
            x = t.loc[r]
            key = "d_05_07" if ph == "1" else "d_07_09"
            seen = (x["phase"] == "new_route" and x["break_months"].startswith("2025-06" if ph == "1" else "2025-08")) \
                or (x[key] is not None and np.isfinite(x[key]) and x[key] >= Rule().tau)
            rows.append({"route": r, "cb10_phase": ph, "data_phase": x["phase"],
                         "change_seen_in_cb10_window": bool(seen),
                         "agrees": bool(x["phase"] == ph or (x["phase"] == "new_route" and seen))})
    return rows


def mileage_crosscheck(table: pd.DataFrame, rule: Rule = Rule()) -> dict:
    """Independent check from cudb-vcni: routes whose weekday mileage moved by more than 25% against the Queens median
    across a phase window (May->Jul, Jul->Sep); does the timepoint file show a change in the same window?"""
    t = table[table["phase"].isin(["1", "2", "none", "unclear"])]
    out = {}
    for mcol, dcol in (("mileage_change_p1", "d_05_07"), ("mileage_change_p2", "d_07_09")):
        x = t[t[mcol].notna() & (t[mcol].abs() > np.log1p(rule.mileage_guard))]
        seen = x[dcol].fillna(0) >= rule.tau
        out[mcol] = {"n_routes_mileage_moved": int(len(x)), "n_with_timepoint_change_same_window": int(seen.sum()),
                     "exceptions": x.loc[~seen, "route"].tolist()}
    return out


def write_phase_table(table: pd.DataFrame, frozen_queens: list[str], path: Path = PHASE_CSV) -> pd.DataFrame:
    t = table.copy()
    t["in_frozen_queens_window"] = t["route"].isin(frozen_queens)
    cols = ["route", "phase", "evidence", "months_compared", "break_months", "in_frozen_queens_window",
            "months_with_trips"] + [c for c in t.columns if c.startswith("d_")] + ["mileage_change_p1", "mileage_change_p2"]
    t = t[cols]
    t.to_csv(path, index=False, lineterminator="\n")
    return t


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv if argv is None else argv
    if len(argv) > 1 and argv[1] == "fetch":
        return fetch_main()
    speeds = study.load_speeds(study.Config())
    frozen = study.structural_breaks(speeds)
    frozen_queens = sorted(set().union(*(set(b["routes"]) for b in frozen if b["event"] == FROZEN_EVENT)))
    pairs = load_pairs()
    routes = sorted(set(pairs["route_id"]) | set(frozen_queens))
    table = classify(pairs, load_stops(), speeds, routes)
    table = write_phase_table(table, frozen_queens)
    OUT.mkdir(parents=True, exist_ok=True)
    camera = sorted(x for x in study.camera_starts(study.Config())["route"].unique() if x.startswith("Q"))
    other = {f"tau{tau:.2f}": classify(pairs, load_stops(), speeds, routes, Rule(tau=tau)) for tau in (0.05, 0.20)}
    run = run_sensitivity(table, other_tables=other)
    log = run["log"]
    tau_sens = {tag: {"phase_counts_frozen_queens_window_routes": phase_counts(t, frozen_queens),
                      "queens_camera_routes": dict(zip(t.loc[t["route"].isin(camera), "route"],
                                                       t.loc[t["route"].isin(camera), "phase"])),
                      "AB": _summ(log, f"AB_{tag}"), "H": _summ(log, f"H_{tag}")} for tag, t in other.items()}
    summary = {
        "what": "AFTER-FREEZE SENSITIVITY CHECK (not in SPEC.md v1): the frozen study drops 2025-06..2025-09 and "
                "splits the series for every Queens local route; here each route gets breaks only at its own "
                "redesign phase, read from the timepoint pairs of kufs-yh3x (2025-04..2025-11).",
        "rule": dataclasses.asdict(Rule()),
        "phase_counts_all_routes_in_table": phase_counts(table),
        "phase_counts_frozen_queens_window_routes": phase_counts(table, frozen_queens),
        "phase_counts_queens_camera_routes": phase_counts(table, camera),
        "queens_camera_routes": table[table["route"].isin(camera)][["route", "phase", "break_months", "evidence"]]
        .to_dict(orient="records"),
        "cb10_check": cb10_check(table),
        "mileage_crosscheck": mileage_crosscheck(table),
        "results": {f"{w}_{tag}": _summ(log, f"{w}_{tag}") for tag in ("frozen", "queens_phase")
                    for w in ("AB", "A", "B", "H")},
        "results_R1_never_camera_controls_too": {f"{w}_{tag}_R1": _summ(log, f"{w}_{tag}_R1")
                                                 for tag in ("frozen", "queens_phase") for w in ("AB", "H")},
        "verdict_rule_applied": {f"{w}_{tag}": verdict_of(log, w, tag) for tag in ("frozen", "queens_phase")
                                 for w in ("AB", "H")},
        "frozen_rerun_vs_committed": compare_to_committed(log),
        "tau_sensitivity": tau_sens,
        "per_event_post_queens_routes": {k: {r: v for r, v in d.items() if r.startswith("Q")}
                                         for k, d in run["per_event"].items()},
        "panel_checks_queens_camera_routes": run["panel_checks"],
        "breaks_used": run["breaks"]["queens_phase"]["breaks"],
        "runs": log,
    }
    (OUT / "summary.json").write_text(json.dumps(study.to_jsonable(summary), indent=1), encoding="utf-8")
    show = {k: {kk: v[kk] for kk in ("n_routes_with_post_estimates", "post_e0_11_pct")}
            for k, v in summary["results"].items()}
    same = {k: v["identical"] for k, v in summary["frozen_rerun_vs_committed"].items()}
    print(json.dumps({"phase_counts": summary["phase_counts_frozen_queens_window_routes"], "results": show,
                      "frozen_rerun_vs_committed": same}, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
