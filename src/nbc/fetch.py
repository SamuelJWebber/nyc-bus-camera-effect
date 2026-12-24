"""Pull and tidy the data.ny.gov datasets used by nyc-bus-camera-effect.

Only data.ny.gov (Socrata SODA API) is contacted, with the User-Agent
"nyc-bus-cameras research", no app token, ~0.5 s between requests. Every pull is
resumable: raw month (or year, or batch) files land in data/raw/<id>/ and are
skipped when already on disk. On the first HTTP 429 or 403 all requests stop, a
note goes to data/raw/BLOCKED.txt and data/README.md, and SourceBlocked is raised.

Usage (from the repository root):

    PYTHONPATH=src python3 -m nbc.fetch <target> [<target> ...]

Targets: metadata, treatment, speeds, hourly, violations, segments, catalog, all.

This module computes no study results: only pulls, tidying, row counts and
coverage checks.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import re
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
RAW = DATA / "raw"
META = DATA / "metadata"
MANIFEST = DATA / "manifest.json"
BLOCKED_FILE = RAW / "BLOCKED.txt"

BASE = "https://data.ny.gov"
USER_AGENT = "nyc-bus-cameras research"
SLEEP_S = 0.5
TIMEOUT_S = 300
PAGE = 50000

DATASETS = {
    "ki2b-sg5y": "camera start date per route (ABLE/ACE)",
    "cudb-vcni": "bus speeds by route and month, peak/off-peak",
    "r6db-kkzj": "bus speeds by route, hour and month, CBD / non-CBD",
    "58t6-89vi": "bus segment (stretch) speeds 2023-2024",
    "kufs-yh3x": "bus segment (stretch) speeds 2025 onward",
    "kh8p-hcbm": "ACE / ABLE camera violations",
}

HOUR_BANDS = {
    "h01_04": (1, 2, 3, 4),
    "h05_06": (5, 6),
    "h07_09": (7, 8, 9),
    "h10_15": (10, 11, 12, 13, 14, 15),
    "h16_18": (16, 17, 18),
    "h19_20": (19, 20),
    "h21_00": (21, 22, 23, 0),
}
HOUR_TO_BAND = {h: band for band, hours in HOUR_BANDS.items() for h in hours}


class SourceBlocked(RuntimeError):
    """data.ny.gov answered 429 or 403: stop for the day."""


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------

_last_request = [0.0]


def _session():
    import requests

    s = requests.Session()
    s.headers["User-Agent"] = USER_AGENT
    return s


_SESSION = None


def _record_block(url: str, status: int, body: str) -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    note = f"{now}: HTTP {status} from {url}\n{body[:500]}\n"
    with open(BLOCKED_FILE, "a", encoding="utf-8") as f:
        f.write(note)
    readme = DATA / "README.md"
    with open(readme, "a", encoding="utf-8") as f:
        f.write(
            f"\n\n## BLOCKED\n\n{now}: data.ny.gov answered HTTP {status} to `{url}`. "
            "All requests stopped for the day (rule: stop on the first 429/403).\n"
        )


def http_get(url: str, params: dict | None = None, *, retries: int = 3) -> bytes:
    """GET with the project User-Agent, pacing, retries on 5xx/timeouts, stop on 429/403."""
    global _SESSION
    import requests

    if BLOCKED_FILE.exists():
        raise SourceBlocked(f"refusing to fetch: {BLOCKED_FILE} exists")
    if not url.startswith(BASE + "/"):
        raise ValueError(f"only data.ny.gov is allowed, got {url}")
    if _SESSION is None:
        _SESSION = _session()
    attempt = 0
    while True:
        wait = _last_request[0] + SLEEP_S - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last_request[0] = time.monotonic()
        attempt += 1
        try:
            r = _SESSION.get(url, params=params, timeout=TIMEOUT_S)
        except (requests.Timeout, requests.ConnectionError) as e:
            if attempt > retries:
                raise
            print(f"  network error ({e.__class__.__name__}), retry {attempt}", file=sys.stderr)
            time.sleep(5 * attempt)
            continue
        if r.status_code in (429, 403):
            _record_block(r.url, r.status_code, r.text)
            raise SourceBlocked(f"HTTP {r.status_code} from {r.url}")
        if r.status_code >= 500 and attempt <= retries:
            print(f"  HTTP {r.status_code}, retry {attempt}: {r.text[:200]}", file=sys.stderr)
            time.sleep(10 * attempt)
            continue
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code} from {r.url}: {r.text[:500]}")
        return r.content


def soql_csv(dataset: str, query: str, *, page: int = PAGE, order_ok: bool = True) -> list[dict]:
    """Run a SoQL $query against /resource/<id>.csv, paging with LIMIT/OFFSET.

    `query` must not contain LIMIT/OFFSET; it should contain ORDER BY so paging is stable.
    """
    url = f"{BASE}/resource/{dataset}.csv"
    rows: list[dict] = []
    offset = 0
    while True:
        q = f"{query} LIMIT {page} OFFSET {offset}"
        content = http_get(url, {"$query": q})
        chunk = list(csv.DictReader(io.StringIO(content.decode("utf-8"))))
        rows.extend(chunk)
        if len(chunk) < page:
            return rows
        offset += page


def get_json(path: str) -> object:
    return json.loads(http_get(BASE + path))


# ---------------------------------------------------------------------------
# small file helpers
# ---------------------------------------------------------------------------


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def write_csv(path: Path, rows: list[dict], fieldnames: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if fieldnames is None:
        fieldnames = list(rows[0].keys()) if rows else []
    tmp = path.with_name(path.name + ".tmp")
    if path.suffix == ".gz":  # mtime=0: same rows give the same bytes (no spurious git diffs)
        raw = open(tmp, "wb")
        f = io.TextIOWrapper(gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0),
                             newline="", encoding="utf-8")
    else:
        raw, f = None, open(tmp, "w", newline="", encoding="utf-8")
    with f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)
    if raw is not None:
        raw.close()
    tmp.replace(path)


def read_csv(path: Path) -> list[dict]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def update_manifest(file: str, **info) -> None:
    m = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {}
    m[file] = info
    MANIFEST.write_text(json.dumps(m, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def raw_dir(dataset: str) -> Path:
    d = RAW / dataset
    d.mkdir(parents=True, exist_ok=True)
    return d


def month_floor(ts: str) -> str:
    """'2024-03-01T00:00:00.000' or '2024-03-17' -> '2024-03-01'."""
    return ts[:7] + "-01"


def iso_date(ts: str) -> str:
    return ts[:10]


def fnum(x) -> float:
    if x is None or x == "":
        return 0.0
    return float(x)


# ---------------------------------------------------------------------------
# 1. metadata
# ---------------------------------------------------------------------------

META_KEEP = [
    "id", "name", "description", "attribution", "category", "createdAt", "publicationDate",
    "rowsUpdatedAt", "viewLastModified", "tags",
]


# Columns whose values stand for one vehicle, person or fine. The portal's metadata lists sample values of every
# column ("top", "smallest", "largest"); for these columns the samples are real records (vehicle_id is a hashed
# licence plate, which can be reversed by trying every plate), so they are never saved.
IDENTIFIER_RE = re.compile(r"vehicle|plate|licen[cs]e|registration|owner|driver|person|summons|"
                           r"(^|_)vin($|_)|^(violation|record|unique)_?(id|key|number)$", re.I)
SAMPLES_WITHHELD = "sample values not saved: this column identifies one vehicle, person or fine"
# In the table of single violations a sample of a time column is one real violation's time, exact to the second.
SINGLE_EVENT_TABLES = ("kh8p-hcbm",)
TIME_TYPES = ("calendar_date", "date", "fixed_timestamp", "floating_timestamp")
TIMES_WITHHELD = "sample values not saved: each is the exact time of one violation"


def is_identifier(field_name: str | None) -> bool:
    return bool(IDENTIFIER_RE.search(field_name or ""))


def withheld_note(dataset: str | None, column: dict) -> str | None:
    """Why a column's sample values are not saved, or None if they are."""
    if is_identifier(column.get("fieldName")) or is_identifier(column.get("name")):
        return SAMPLES_WITHHELD
    if dataset in SINGLE_EVENT_TABLES and column.get("dataTypeName") in TIME_TYPES:
        return TIMES_WITHHELD
    return None


def trim_metadata(full: dict) -> dict:
    """Keep the parts of /api/views/<id>.json a reader needs (names, descriptions, dates). Sample values of
    identifier columns, and of time columns in the table of single violations, are dropped (see withheld_note)."""
    out = {k: full.get(k) for k in META_KEEP}
    for k in ("createdAt", "publicationDate", "rowsUpdatedAt", "viewLastModified"):
        if isinstance(full.get(k), (int, float)):
            out[k + "_utc"] = dt.datetime.fromtimestamp(full[k], dt.timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            )
    md = full.get("metadata") or {}
    out["custom_fields"] = md.get("custom_fields")
    out["attachments"] = md.get("attachments")
    cols = []
    for c in full.get("columns", []):
        cc = c.get("cachedContents") or {}
        note = withheld_note(full.get("id"), c)
        if note:
            cc = {k: v for k, v in cc.items() if k in ("non_null", "null")}
        cols.append(
            {
                "fieldName": c.get("fieldName"),
                "name": c.get("name"),
                "dataTypeName": c.get("dataTypeName"),
                "description": c.get("description"),
                "non_null": cc.get("non_null"),
                "null": cc.get("null"),
                "smallest": cc.get("smallest"),
                "largest": cc.get("largest"),
                "top": [t.get("item") for t in (cc.get("top") or [])][:20],
                **({"note": note} if note else {}),
            }
        )
    out["columns"] = cols
    return out


def pull_metadata(datasets: Iterable[str] = DATASETS, attachments: bool = True) -> None:
    META.mkdir(parents=True, exist_ok=True)
    for d in datasets:
        full = get_json(f"/api/views/{d}.json")
        trimmed = trim_metadata(full)
        trimmed["pulled_utc"] = utc_now()
        (META / f"{d}.json").write_text(json.dumps(trimmed, indent=2) + "\n", encoding="utf-8")
        print(f"metadata {d}: {full.get('name')}")
        if not attachments:
            continue
        for a in trimmed.get("attachments") or []:
            dest = raw_dir("attachments") / d / a["filename"]
            txt = dest.with_suffix(".txt")  # stays in data/raw: the documents are linked, not committed
            if not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                b = http_get(
                    f"{BASE}/api/views/{d}/files/{a['assetId']}",
                    {"download": "true", "filename": a["filename"]},
                )
                dest.write_bytes(b)
            if not txt.exists() and dest.suffix.lower() == ".pdf":
                import subprocess

                res = subprocess.run(
                    ["pdftotext", "-layout", str(dest), "-"], capture_output=True, text=True, encoding="utf-8"
                )
                if res.returncode == 0:
                    txt.write_text(res.stdout, encoding="utf-8")
    update_manifest(
        "data/metadata/",
        source=",".join(datasets),
        query="GET /api/views/<id>.json; attachments GET /api/views/<id>/files/<assetId>",
        pulled_utc=utc_now(),
    )


# ---------------------------------------------------------------------------
# 2. treatment (ki2b-sg5y)
# ---------------------------------------------------------------------------


def split_route(raw: str) -> list[str]:
    """'SIM1/SIM1C' -> ['SIM1', 'SIM1C']; ' M15+ ' -> ['M15+']. Upper-cased, de-duplicated."""
    out = []
    for part in str(raw).split("/"):
        p = part.strip().upper()
        if p and p not in out:
            out.append(p)
    return out


def build_treatment(raw_rows: list[dict]) -> list[dict]:
    """One row per (route, program) with route split on '/'.

    If the same (route, program) appeared twice, the earliest date is kept and the
    duplicate is reported on stderr.
    """
    seen: dict[tuple[str, str], dict] = {}
    for r in raw_rows:
        program = r["program"].strip().upper()
        date = iso_date(r["implementation_date"])
        for route in split_route(r["route"]):
            key = (route, program)
            row = {"route": route, "program": program, "implementation_date": date,
                   "raw_route": r["route"]}
            if key in seen:
                print(f"  duplicate treatment row {key}: {seen[key]['implementation_date']} vs {date}",
                      file=sys.stderr)
                if date < seen[key]["implementation_date"]:
                    seen[key] = row
            else:
                seen[key] = row
    return sorted(seen.values(), key=lambda r: (r["implementation_date"], r["program"], r["route"]))


def pull_treatment() -> list[dict]:
    raw_path = raw_dir("ki2b-sg5y") / "ki2b-sg5y.csv"
    rows = soql_csv("ki2b-sg5y", "SELECT route, program, implementation_date ORDER BY implementation_date, route")
    write_csv(raw_path, rows)
    out = build_treatment(rows)
    write_csv(DATA / "treatment.csv", out, ["route", "program", "implementation_date", "raw_route"])
    n_able = sum(r["program"] == "ABLE" for r in out)
    print(f"treatment: {len(rows)} source rows -> {len(out)} rows ({n_able} ABLE, {len(out) - n_able} ACE)")
    update_manifest(
        "data/treatment.csv",
        source="ki2b-sg5y",
        query="SELECT route, program, implementation_date ORDER BY implementation_date, route",
        pulled_utc=utc_now(),
        source_rows=len(rows),
        rows=len(out),
    )
    return out


# ---------------------------------------------------------------------------
# 3. route-month speeds (cudb-vcni)
# ---------------------------------------------------------------------------

SPEED_COLS = ["month", "borough", "day_type", "trip_type", "route_id", "period",
              "total_operating_time", "total_mileage", "average_speed"]
SPEED_OUT = ["month", "borough", "day_type", "route_id", "period", "trip_types",
             "total_operating_time", "total_mileage", "average_speed", "n_source_rows"]


def month_counts(dataset: str, month_col: str = "month", where: str = "") -> dict[str, int]:
    w = f" WHERE {where}" if where else ""
    rows = soql_csv(dataset, f"SELECT {month_col} AS m, count(*) AS n{w} GROUP BY {month_col} ORDER BY {month_col}")
    return {month_floor(r["m"]): int(r["n"]) for r in rows}


def month_literal(month: str) -> str:
    """'2024-03-01' -> SoQL floating timestamp literal."""
    return f"'{month}T00:00:00'"


def next_month(month: str) -> str:
    y, m = int(month[:4]), int(month[5:7])
    y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return f"{y:04d}-{m:02d}-01"


def pull_monthly(dataset: str, months: Iterable[str], query_for_month, name: str,
                 expected: dict[str, int] | None = None) -> Path:
    """Pull one file per month into data/raw/<dataset>/<name>/YYYY-MM.csv, skipping months on disk.

    A month on disk is re-pulled only when `expected` gives a different source row count
    for a raw (non-aggregated) pull.
    """
    d = raw_dir(dataset) / name
    d.mkdir(parents=True, exist_ok=True)
    for m in months:
        path = d / f"{m[:7]}.csv"
        if path.exists():
            if expected is None:
                continue
            have = len(read_csv(path))
            if have == expected.get(m, have):
                continue
            print(f"  {dataset} {m[:7]}: {have} rows on disk, {expected[m]} at source -> re-pull")
        t0 = time.time()
        rows = soql_csv(dataset, query_for_month(m))
        write_csv(path, rows)
        print(f"  {dataset} {name} {m[:7]}: {len(rows)} rows ({time.time() - t0:.1f}s)")
    return d


def dedup_speeds(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """Collapse cudb-vcni rows to one per (month, route_id, day_type, period).

    Rows sharing that key (the same route-month listed under two trip_types) are merged by
    summing total_operating_time and total_mileage; average_speed is recomputed as
    mileage / time. route_id 'ALL' (system totals) keeps borough in the key.
    Returns (tidy rows, report of merged keys).
    """
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        rid = r["route_id"].strip()
        key = (month_floor(r["month"]), rid, str(int(float(r["day_type"]))), r["period"].strip())
        if rid.upper() == "ALL":
            key = key + (r["borough"].strip(),)
        groups[key].append(r)
    out, report = [], []
    for key, g in groups.items():
        time_h = sum(fnum(r["total_operating_time"]) for r in g)
        miles = sum(fnum(r["total_mileage"]) for r in g)
        boroughs = sorted({r["borough"].strip() for r in g})
        trip_types = sorted({r["trip_type"].strip() for r in g})
        row = {
            "month": key[0],
            "borough": "|".join(boroughs),
            "day_type": key[2],
            "route_id": key[1],
            "period": key[3],
            "trip_types": "|".join(trip_types),
            "total_operating_time": round(time_h, 6),
            "total_mileage": round(miles, 6),
            "average_speed": round(miles / time_h, 6) if time_h > 0 else "",
            "n_source_rows": len(g),
        }
        out.append(row)
        if len(g) > 1:
            report.append({
                "month": key[0], "route_id": key[1], "day_type": key[2], "period": key[3],
                "n_source_rows": len(g), "trip_types": "|".join(r["trip_type"] for r in g),
                "boroughs": "|".join(r["borough"] for r in g),
                "times": "|".join(r["total_operating_time"] for r in g),
                "miles": "|".join(r["total_mileage"] for r in g),
                "speeds": "|".join(r["average_speed"] for r in g),
            })
    out.sort(key=lambda r: (r["month"], r["route_id"], r["day_type"], r["period"], r["borough"]))
    return out, report


def pull_speeds() -> None:
    ds = "cudb-vcni"
    counts = month_counts(ds)
    write_csv(raw_dir(ds) / "month_counts.csv", [{"month": k, "n": v} for k, v in counts.items()])
    months = sorted(counts)
    print(f"{ds}: {len(months)} months {months[0]}..{months[-1]}, {sum(counts.values())} rows")
    cols = ", ".join(SPEED_COLS)

    def q(m):
        return (f"SELECT {cols} WHERE month = {month_literal(m)} "
                "ORDER BY route_id, day_type, period, trip_type, borough")

    d = pull_monthly(ds, months, q, "months", expected=counts)
    rows = []
    for m in months:
        rows.extend(read_csv(d / f"{m[:7]}.csv"))
    tidy, report = dedup_speeds(rows)
    write_csv(DATA / "speeds_route_month.csv.gz", tidy, SPEED_OUT)
    write_csv(DATA / "speeds_route_month_duplicates.csv", report)
    print(f"speeds: {len(rows)} source rows -> {len(tidy)} rows; {len(report)} keys merged")
    update_manifest(
        "data/speeds_route_month.csv.gz",
        source=ds,
        query=f"SELECT {cols} WHERE month = '<YYYY-MM-01T00:00:00>' ORDER BY route_id, day_type, period, trip_type, borough (one request per month)",
        pulled_utc=utc_now(),
        source_rows=len(rows),
        rows=len(tidy),
        merged_keys=len(report),
        months=f"{months[0]}..{months[-1]} ({len(months)})",
    )


# ---------------------------------------------------------------------------
# 4. hourly speeds with CBD split (r6db-kkzj)
# ---------------------------------------------------------------------------

HOURLY_COLS = ["month", "day_type", "hour_of_day", "time_period", "route_type", "route_id",
               "cbd_relation", "sum_mileage", "sum_time", "average_road_speed"]
HOURLY_OUT = ["month", "route_id", "cbd_relation", "band", "sum_mileage", "sum_time",
              "n_hours", "n_source_rows", "route_types"]


def hour_band(hour) -> str:
    h = int(float(hour))
    if h not in HOUR_TO_BAND:
        raise ValueError(f"hour out of range: {hour}")
    return HOUR_TO_BAND[h]


def collapse_hours(rows: list[dict]) -> list[dict]:
    """Sum sum_mileage and sum_time per (month, route_id, cbd_relation, hour band).

    Rows of other day types must be filtered out before; route_type is summed over
    (listed in route_types).
    """
    groups: dict[tuple, dict] = {}
    for r in rows:
        key = (month_floor(r["month"]), r["route_id"].strip(), r["cbd_relation"].strip(),
               hour_band(r["hour_of_day"]))
        g = groups.setdefault(key, {"mi": 0.0, "t": 0.0, "hours": set(), "n": 0, "types": set()})
        g["mi"] += fnum(r["sum_mileage"])
        g["t"] += fnum(r["sum_time"])
        g["hours"].add(int(float(r["hour_of_day"])))
        g["n"] += 1
        g["types"].add(r.get("route_type", "").strip())
    out = []
    for (m, rid, cbd, band), g in groups.items():
        out.append({
            "month": m, "route_id": rid, "cbd_relation": cbd, "band": band,
            "sum_mileage": round(g["mi"], 6), "sum_time": round(g["t"], 6),
            "n_hours": len(g["hours"]), "n_source_rows": g["n"],
            "route_types": "|".join(sorted(t for t in g["types"] if t)),
        })
    out.sort(key=lambda r: (r["month"], r["route_id"], r["cbd_relation"], r["band"]))
    return out


def cbd_share(rows: list[dict], year: str = "2024") -> list[dict]:
    """Per route: share of weekday mileage (all hours) in `year` with cbd_relation == 'CBD'.

    `rows` are weekday rows (raw or hour-banded); anything outside `year` is ignored.
    """
    acc: dict[str, dict] = defaultdict(lambda: {"cbd": 0.0, "all": 0.0, "months": set()})
    for r in rows:
        m = month_floor(r["month"])
        if not m.startswith(year):
            continue
        a = acc[r["route_id"].strip()]
        mi = fnum(r["sum_mileage"])
        a["all"] += mi
        if r["cbd_relation"].strip().upper() == "CBD":
            a["cbd"] += mi
        a["months"].add(m)
    out = []
    for rid, a in sorted(acc.items()):
        out.append({
            "route_id": rid, "mileage_cbd": round(a["cbd"], 3), "mileage_total": round(a["all"], 3),
            "cbd_share": round(a["cbd"] / a["all"], 6) if a["all"] > 0 else "",
            "n_months": len(a["months"]),
        })
    return out


def pull_hourly() -> None:
    ds = "r6db-kkzj"
    counts = month_counts(ds, where="day_type = 'Weekday'")
    write_csv(raw_dir(ds) / "month_counts_weekday.csv", [{"month": k, "n": v} for k, v in counts.items()])
    months = sorted(counts)
    print(f"{ds}: {len(months)} weekday months {months[0]}..{months[-1]}, {sum(counts.values())} rows")
    cols = ", ".join(HOURLY_COLS)

    def q(m):
        return (f"SELECT {cols} WHERE month = {month_literal(m)} AND day_type = 'Weekday' "
                "ORDER BY route_id, cbd_relation, hour_of_day, route_type, time_period")

    d = pull_monthly(ds, months, q, "weekday_months", expected=counts)
    rows = []
    for m in months:
        rows.extend(read_csv(d / f"{m[:7]}.csv"))
    bad = [r for r in rows if r["day_type"] != "Weekday"]
    if bad:
        raise RuntimeError(f"{len(bad)} non-weekday rows in weekday pull")
    banded = collapse_hours(rows)
    write_csv(DATA / "hourly_route_month.csv.gz", banded, HOURLY_OUT)
    share = cbd_share(rows, "2024")
    write_csv(DATA / "route_cbd_share.csv", share,
              ["route_id", "mileage_cbd", "mileage_total", "cbd_share", "n_months"])
    print(f"hourly: {len(rows)} weekday source rows -> {len(banded)} banded rows; "
          f"cbd share for {len(share)} routes")
    update_manifest(
        "data/hourly_route_month.csv.gz",
        source=ds,
        query=f"SELECT {cols} WHERE month = '<YYYY-MM-01T00:00:00>' AND day_type = 'Weekday' ORDER BY route_id, cbd_relation, hour_of_day, route_type, time_period (one request per month)",
        pulled_utc=utc_now(), source_rows=len(rows), rows=len(banded),
        months=f"{months[0]}..{months[-1]} ({len(months)})",
    )
    update_manifest(
        "data/route_cbd_share.csv", source=ds,
        query="computed from the weekday month pulls above, months 2024-01..2024-12, all hours",
        pulled_utc=utc_now(), rows=len(share),
    )


# ---------------------------------------------------------------------------
# 5. violations (kh8p-hcbm), aggregates only
# ---------------------------------------------------------------------------

VIOL = "kh8p-hcbm"
# Committed columns. The query also returns the exact first and last time in each cell, which `first_last_from_monthly`
# turns into days. The times are not saved: a cell can count a single violation, and its time would pick out that record.
VIOL_MONTH_OUT = ["bus_route_id", "month", "violation_type", "violation_status", "n"]
VIOL_MONTH_CSV, VIOL_DAYS_CSV = "violation_counts_route_month.csv", "violation_days_first_last.csv"
NULL_LABEL = ""  # SoQL null group values come back as empty strings in CSV


def ts_literal(day: str) -> str:
    return f"'{day}T00:00:00'"


def months_between(first: str, last: str) -> list[str]:
    out, m = [], month_floor(first)
    while m <= month_floor(last):
        out.append(m)
        m = next_month(m)
    return out


def viol_month_query(m: str) -> str:
    return (
        "SELECT bus_route_id, violation_type, violation_status, count(*) AS n, "
        "min(first_occurrence) AS first_occurrence_min, max(first_occurrence) AS first_occurrence_max "
        f"WHERE first_occurrence >= {ts_literal(m)} AND first_occurrence < {ts_literal(next_month(m))} "
        "GROUP BY bus_route_id, violation_type, violation_status "
        "ORDER BY bus_route_id, violation_type, violation_status"
    )


def first_last_from_monthly(rows: list[dict]) -> list[dict]:
    """Per bus_route_id x violation_type: first and last day with a record, and the count (all statuses)."""
    acc: dict[tuple, dict] = {}
    for r in rows:
        key = (r["bus_route_id"], r["violation_type"])
        a = acc.setdefault(key, {"first": r["first_occurrence_min"], "last": r["first_occurrence_max"], "n": 0})
        a["first"] = min(a["first"], r["first_occurrence_min"])
        a["last"] = max(a["last"], r["first_occurrence_max"])
        a["n"] += int(r["n"])
    return [
        {"bus_route_id": k[0], "violation_type": k[1], "first_day": v["first"][:10],
         "last_day": v["last"][:10], "n": v["n"]}
        for k, v in sorted(acc.items())
    ]


def route_labels_for(route: str, labels: Iterable[str]) -> list[str]:
    """Violation bus_route_id labels that belong to a treatment route.

    Exact match; combined overlap labels that contain the route as one part, joined by
    '-' or '/' ('BX28-BX38', 'BX28-38', 'Q10/Q80', 'BX12/BX22'); and labels with a stray
    '?' ('Q44?+' -> 'Q44+'). A local route never matches its SBS twin ('B82' is not 'B82+').
    """
    route = route.upper()
    out = []
    for lab in labels:
        if not lab:
            continue
        L = lab.upper().replace("?", "").strip()
        if L == route:
            out.append(lab)
            continue
        parts = [p.strip() for p in L.replace("/", "-").split("-") if p.strip()]
        if len(parts) > 1:
            prefix = "".join(ch for ch in parts[0] if ch.isalpha())
            expanded = [parts[0]] + [p if p[:1].isalpha() else prefix + p for p in parts[1:]]
            if route in expanded:
                out.append(lab)
    return sorted(out)


def add_days(day: str, n: int) -> str:
    return (dt.date.fromisoformat(day) + dt.timedelta(days=n)).isoformat()


def pull_violations(before: int = 30, after: int = 150) -> None:
    total = int(soql_csv(VIOL, "SELECT count(*) AS n")[0]["n"])
    rng = soql_csv(VIOL, "SELECT min(first_occurrence) AS lo, max(first_occurrence) AS hi")[0]
    months = months_between(rng["lo"][:10], rng["hi"][:10])
    print(f"{VIOL}: {total} rows, first_occurrence {rng['lo']}..{rng['hi']}, {len(months)} months")
    # The newest month is still filling: always re-pull it.
    d = raw_dir(VIOL) / "months"
    last_path = d / f"{months[-1][:7]}.csv"
    if last_path.exists():
        last_path.unlink()
    pull_monthly(VIOL, months, viol_month_query, "months")
    rows = []
    for m in months:
        for r in read_csv(d / f"{m[:7]}.csv"):
            r["month"] = m
            rows.append(r)
    n_sum = sum(int(r["n"]) for r in rows)
    print(f"violations monthly: {len(rows)} rows, counts sum to {n_sum} (dataset count {total})")
    write_csv(DATA / VIOL_MONTH_CSV, rows, VIOL_MONTH_OUT)
    update_manifest(
        f"data/{VIOL_MONTH_CSV}", source=VIOL,
        query=viol_month_query("2000-01-01").replace("'2000-01-01T00:00:00'", "'<month start>'")
        .replace("'2000-02-01T00:00:00'", "'<next month start>'") + " (one request per month)",
        pulled_utc=utc_now(), rows=len(rows), records=n_sum, dataset_count=total,
        months=f"{months[0]}..{months[-1]} ({len(months)})",
        left_out="first_occurrence_min, first_occurrence_max (exact times; since 2026-12-23)",
    )
    fl = first_last_from_monthly(rows)
    write_csv(DATA / VIOL_DAYS_CSV, fl, ["bus_route_id", "violation_type", "first_day", "last_day", "n"])
    update_manifest(
        f"data/{VIOL_DAYS_CSV}", source=VIOL,
        query="derived from the per-month aggregates above (min of monthly min, max of monthly max, sum of counts)",
        pulled_utc=utc_now(), rows=len(fl), left_out="times of day (days only; since 2026-12-23)",
    )
    print(f"violations first/last: {len(fl)} rows")

    # daily counts around each implementation date
    treat = read_csv(DATA / "treatment.csv")
    labels = sorted({r["bus_route_id"] for r in rows if r["bus_route_id"]})
    by_date: dict[str, list[dict]] = defaultdict(list)
    for t in treat:
        by_date[t["implementation_date"]].append(t)
    dd = raw_dir(VIOL) / "daily_windows"
    dd.mkdir(parents=True, exist_ok=True)
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    out = []
    for date, ts in sorted(by_date.items()):
        lab_map = {t["route"]: route_labels_for(t["route"], labels) for t in ts}
        all_labels = sorted({lab for v in lab_map.values() for lab in v})
        start, end = add_days(date, -before), add_days(date, after + 1)
        tag = hashlib.sha1("|".join(all_labels).encode()).hexdigest()[:8]
        path = dd / f"{date}_{tag}.csv"  # new label set -> new file
        if path.exists() and end > add_days(today, -3):
            path.unlink()  # window still open: refresh
        if not all_labels:
            print(f"  no violation labels for {[t['route'] for t in ts]} ({date})")
            day_rows = []
        elif path.exists():
            day_rows = read_csv(path)
        else:
            inlist = ", ".join("'" + lab.replace("'", "''") + "'" for lab in all_labels)
            q = ("SELECT bus_route_id, date_trunc_ymd(first_occurrence) AS day, violation_type, "
                 "violation_status, count(*) AS n "
                 f"WHERE bus_route_id IN ({inlist}) AND first_occurrence >= {ts_literal(start)} "
                 f"AND first_occurrence < {ts_literal(end)} "
                 "GROUP BY bus_route_id, day, violation_type, violation_status "
                 "ORDER BY bus_route_id, day, violation_type, violation_status")
            day_rows = soql_csv(VIOL, q)
            write_csv(path, day_rows, ["bus_route_id", "day", "violation_type", "violation_status", "n"])
            print(f"  daily window {date}: {len(all_labels)} labels, {len(day_rows)} rows")
        for t in ts:
            for r in day_rows:
                if r["bus_route_id"] in lab_map[t["route"]]:
                    day = r["day"][:10]
                    out.append({
                        "route": t["route"], "program": t["program"], "implementation_date": date,
                        "bus_route_id": r["bus_route_id"], "day": day,
                        "days_from_implementation": (dt.date.fromisoformat(day) - dt.date.fromisoformat(date)).days,
                        "violation_type": r["violation_type"], "violation_status": r["violation_status"],
                        "n": r["n"],
                    })
    out.sort(key=lambda r: (r["implementation_date"], r["route"], r["program"], r["day"],
                            r["bus_route_id"], r["violation_type"], r["violation_status"]))
    write_csv(DATA / "violations_route_daily_start.csv.gz", out,
              ["route", "program", "implementation_date", "bus_route_id", "day",
               "days_from_implementation", "violation_type", "violation_status", "n"])
    update_manifest(
        "data/violations_route_daily_start.csv.gz", source=VIOL,
        query=("per implementation date D: SELECT bus_route_id, date_trunc_ymd(first_occurrence) AS day, "
               "violation_type, violation_status, count(*) AS n WHERE bus_route_id IN (<labels of the routes "
               f"starting on D>) AND first_occurrence >= D-{before}d AND first_occurrence < D+{after + 1}d "
               "GROUP BY bus_route_id, day, violation_type, violation_status"),
        pulled_utc=utc_now(), rows=len(out), windows=len(by_date),
    )
    print(f"violations daily windows: {len(out)} rows over {len(by_date)} implementation dates")


# ---------------------------------------------------------------------------
# 6. route segments (58t6-89vi for 2023-10, kufs-yh3x for 2025-10)
# ---------------------------------------------------------------------------

SEG_KEY = ["route_id", "direction", "stop_order", "timepoint_stop_id", "next_timepoint_stop_id"]
SEG_ATTR = ["timepoint_stop_name", "timepoint_stop_latitude", "timepoint_stop_longitude",
            "next_timepoint_stop_name", "next_timepoint_stop_latitude", "next_timepoint_stop_longitude"]
SEG_OUT = ["source_month", "source_dataset"] + SEG_KEY + SEG_ATTR + [
    "road_distance", "road_distance_min", "road_distance_max", "n_distances", "n_variants",
    "bus_trip_count", "n_source_rows", "route_types", "borough"]


def segment_query(year: int, month: int, borough: str | None = None) -> str:
    cols = ", ".join(SEG_KEY + SEG_ATTR + ["road_distance", "route_type", "borough"])
    w = f"year = {year} AND month = {month}"
    if borough:
        w += f" AND borough = '{borough}'"
    return (f"SELECT {cols}, sum(bus_trip_count) AS bus_trip_count, count(*) AS n_rows "
            f"WHERE {w} GROUP BY {cols} ORDER BY {', '.join(SEG_KEY)}, road_distance")


def collapse_segments(rows: list[dict], source_month: str, dataset: str) -> list[dict]:
    """One row per (route_id, direction, stop_order, from, to).

    Variants of the same segment (different road_distance, route_type, names or
    coordinates) are merged: road_distance is the trip-weighted mean, with min/max and
    the number of distinct distances; names and coordinates come from the variant with
    most trips.
    """
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        groups[tuple(r[k].strip() for k in SEG_KEY)].append(r)
    out = []
    for key, g in groups.items():
        trips = [fnum(r.get("bus_trip_count")) for r in g]
        tot = sum(trips)
        dists = [fnum(r["road_distance"]) for r in g]
        if tot > 0:
            dmean = sum(d * t for d, t in zip(dists, trips)) / tot
        else:
            dmean = sum(dists) / len(dists)
        best = max(g, key=lambda r: fnum(r.get("bus_trip_count")))
        row = {"source_month": source_month, "source_dataset": dataset}
        row.update(dict(zip(SEG_KEY, key)))
        row.update({k: best.get(k, "") for k in SEG_ATTR})
        row.update({
            "road_distance": round(dmean, 4), "road_distance_min": min(dists),
            "road_distance_max": max(dists), "n_distances": len(set(dists)), "n_variants": len(g),
            "bus_trip_count": int(tot), "n_source_rows": sum(int(fnum(r.get("n_rows"))) for r in g),
            "route_types": "|".join(sorted({r.get("route_type", "") for r in g})),
            "borough": "|".join(sorted({r.get("borough", "") for r in g})),
        })
        out.append(row)

    def so(r):
        try:
            return int(float(r["stop_order"]))
        except ValueError:
            return 0

    out.sort(key=lambda r: (r["route_id"], r["direction"], so(r), r["timepoint_stop_id"]))
    return out


SEGMENT_PULLS = [("58t6-89vi", 2023, 10), ("kufs-yh3x", 2025, 10)]


def pull_segments() -> None:
    allrows = []
    for ds, y, m in SEGMENT_PULLS:
        path = raw_dir(ds) / f"segments_{y}-{m:02d}.csv"
        if path.exists():
            rows = read_csv(path)
        else:
            t0 = time.time()
            try:
                rows = soql_csv(ds, segment_query(y, m))
            except RuntimeError as e:  # e.g. a query timeout: split by borough
                print(f"  {ds} {y}-{m:02d} whole-month aggregate failed ({str(e)[:120]}); by borough")
                rows = []
                for b in ["Bronx", "Brooklyn", "Manhattan", "Queens", "Staten Island", "Other"]:
                    rows.extend(soql_csv(ds, segment_query(y, m, b)))
            write_csv(path, rows)
            print(f"  {ds} {y}-{m:02d}: {len(rows)} grouped rows ({time.time() - t0:.1f}s)")
        seg = collapse_segments(rows, f"{y}-{m:02d}-01", ds)
        print(f"  {ds} {y}-{m:02d}: {len(seg)} segments, "
              f"{sum(s['n_variants'] > 1 for s in seg)} with >1 variant")
        allrows.extend(seg)
    write_csv(DATA / "route_segments.csv.gz", allrows, SEG_OUT)
    update_manifest(
        "data/route_segments.csv.gz", source="58t6-89vi (2023-10), kufs-yh3x (2025-10)",
        query=segment_query(0, 0).replace("year = 0 AND month = 0", "year = <Y> AND month = <M>"),
        pulled_utc=utc_now(), rows=len(allrows),
    )
    print(f"segments: {len(allrows)} rows")


# ---------------------------------------------------------------------------
# 7. catalog search for an older route-level speed dataset
# ---------------------------------------------------------------------------


def search_catalog(queries=("bus speeds", "bus speed", "MTA bus speeds 2015")) -> list[dict]:
    found = {}
    for q in queries:
        j = json.loads(http_get(f"{BASE}/api/catalog/v1", {"q": q, "domains": "data.ny.gov", "limit": 50}))
        for res in j.get("results", []):
            r = res.get("resource", {})
            found[r.get("id")] = {
                "id": r.get("id"), "name": r.get("name"), "updatedAt": r.get("updatedAt"),
                "createdAt": r.get("createdAt"), "type": r.get("type"),
                "description": (r.get("description") or "")[:300].replace("\n", " "),
                "columns": "|".join(r.get("columns_field_name") or []),
            }
    rows = sorted(found.values(), key=lambda r: r["name"] or "")
    write_csv(RAW / "catalog_bus_speeds.csv", rows)
    return rows


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

TARGETS = {
    "metadata": lambda: pull_metadata(),
    "treatment": lambda: pull_treatment(),
    "speeds": lambda: pull_speeds(),
    "hourly": lambda: pull_hourly(),
    "violations": lambda: pull_violations(),
    "segments": lambda: pull_segments(),
    "catalog": lambda: [print(r["id"], r["name"]) for r in search_catalog()],
}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python3 -m nbc.fetch", description=__doc__.split("\n\n")[0])
    p.add_argument("targets", nargs="+", choices=list(TARGETS) + ["all"])
    a = p.parse_args(argv)
    targets = list(TARGETS) if "all" in a.targets else a.targets
    try:
        for t in targets:
            print(f"== {t}")
            TARGETS[t]()
    except SourceBlocked as e:
        print(f"STOPPED: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
