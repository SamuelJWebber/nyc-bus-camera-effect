"""Repeat offending from the hashed vehicle ids of the camera violation file (SPEC.md section 14).

Three steps, each runnable on its own from the repository root:

    PYTHONPATH=src python3 -m nbc.repeat pull       # raw month files -> cache/violations/YYYY-MM.csv.gz
    PYTHONPATH=src python3 -m nbc.repeat compact    # -> cache/violations/compact.parquet
    PYTHONPATH=src python3 -m nbc.repeat compute    # -> results/repeat/

Pull rules (RULES.md and the manager's brief): only data.ny.gov dataset kh8p-hcbm, CSV endpoint, User-Agent
exactly "nyc-bus-cameras research", no token, no sign-in, about 1 s between requests, one month at a time with
$select of five columns, paged with $limit/$offset and $order=:id. On the first HTTP 429 or 403 every request
stops, cache/STOP-DATA-NY-GOV is written with the time and the error, and PullStopped is raised; nothing
retries around a rate limit. A page that times out is retried at most twice with a pause, then asked again with
a smaller $limit. A month is complete when its row count equals the month's count from one aggregate query.

Definitions (SPEC.md section 14, computed as written):

- fine = a record with violation_status "VIOLATION ISSUED"; every other status is ignored for the repeat
  measures;
- F1 = a vehicle's first fine (earliest first_occurrence); its New York calendar date d1 is the date part of
  first_occurrence, which the file gives in New York local time;
- repeat within 12 months = another fine whose calendar date d satisfies 1 <= d - d1 <= 365 days (same-day fines
  are not repeats; a fine on day 366 is not a repeat);
- base = vehicles with (date of the file's last record) - d1 >= 365 days, so every base vehicle's 365-day window
  lies inside the file.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import io
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "cache" / "violations"
STOP_FILE = ROOT / "cache" / "STOP-DATA-NY-GOV"
OTHER_BLOCK_FILE = ROOT / "data" / "raw" / "BLOCKED.txt"  # written by nbc.fetch on its own 429/403
COMPACT = CACHE / "compact.parquet"
RESULTS = ROOT / "results" / "repeat"

DATASET = "kh8p-hcbm"
URL = f"https://data.ny.gov/resource/{DATASET}.csv"
USER_AGENT = "nyc-bus-cameras research"
COLUMNS = ["vehicle_id", "first_occurrence", "violation_type", "violation_status", "bus_route_id"]
PAGE = 50000
SMALLER_PAGES = (20000, 5000)
SLEEP_S = 1.0
TIMEOUT_S = 180

ISSUED = "VIOLATION ISSUED"
TYPES = ["MOBILE BUS LANE", "MOBILE DOUBLE PARKED", "MOBILE BUS STOP"]
TYPE_SHORT = {0: "bus_lane", 1: "double_parked", 2: "bus_stop", -1: "other"}
ACE_START = pd.Timestamp("2024-06-20")
WINDOW_DAYS = 365
FINE_BINS = [(1, 1, "1"), (2, 2, "2"), (3, 4, "3-4"), (5, 9, "5-9"), (10, None, "10+")]
MTA_FIGURE = 0.09


class PullStopped(RuntimeError):
    """Raised on HTTP 429/403 or when a stop file from this or another worker exists."""


# ----------------------------------------------------------------------------------------------------- pulling


_last_request = [0.0]
_session = [None]
_request_count = [0]


def _stop_reason() -> str | None:
    for f in (STOP_FILE, OTHER_BLOCK_FILE):
        if f.exists():
            return f"{f} exists"
    return None


def _write_stop(url: str, status: int, body: str) -> None:
    STOP_FILE.parent.mkdir(parents=True, exist_ok=True)
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    with open(STOP_FILE, "a") as f:
        f.write(f"{now}: HTTP {status} from {url}\n{body[:1000]}\n")


def http_get(params: dict, timeout: float = TIMEOUT_S) -> str:
    """One GET to the kh8p-hcbm CSV endpoint. Raises requests.Timeout to the caller; stops on 429/403."""
    import requests

    reason = _stop_reason()
    if reason:
        raise PullStopped(f"refusing to fetch: {reason}")
    if _session[0] is None:
        s = requests.Session()
        s.headers["User-Agent"] = USER_AGENT
        _session[0] = s
    wait = _last_request[0] + SLEEP_S - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    try:
        r = _session[0].get(URL, params=params, timeout=timeout)
    finally:
        _last_request[0] = time.monotonic()
        _request_count[0] += 1
    if r.status_code in (429, 403):
        _write_stop(r.url, r.status_code, r.text)
        raise PullStopped(f"HTTP {r.status_code} from {r.url}")
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code} from {r.url}: {r.text[:500]}")
    return r.content.decode("utf-8")


def get_with_retries(params: dict, retries: int = 2, pause_s: float = 15.0) -> str:
    """Retry a timed-out or dropped request at most `retries` times, with a pause; 429/403 are never retried."""
    import requests

    for attempt in range(retries + 1):
        try:
            return http_get(params)
        except (requests.Timeout, requests.ConnectionError) as e:
            if attempt == retries:
                raise
            print(f"    {e.__class__.__name__}; retry {attempt + 1} of {retries} in {pause_s * (attempt + 1):.0f} s",
                  file=sys.stderr, flush=True)
            time.sleep(pause_s * (attempt + 1))
    raise AssertionError("unreachable")


def month_where(month: str) -> str:
    start = pd.Period(month, "M")
    end = start + 1
    return (f"first_occurrence >= '{start.strftime('%Y-%m')}-01T00:00:00' AND "
            f"first_occurrence < '{end.strftime('%Y-%m')}-01T00:00:00'")


def month_counts(refresh: bool = False) -> dict[str, int]:
    """Rows per calendar month of first_occurrence, from one grouped aggregate query (cached)."""
    path = CACHE / "month_counts.json"
    if path.exists() and not refresh:
        return json.loads(path.read_text())["counts"]
    text = get_with_retries({
        "$select": "date_trunc_ym(first_occurrence) AS m, count(*) AS n",
        "$group": "m",
        "$order": "m",
        "$limit": 1000,
    })
    counts = {}
    for row in csv.DictReader(io.StringIO(text)):
        if row["m"]:
            counts[row["m"][:7]] = int(row["n"])
    CACHE.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"pulled_utc": utc_now(), "query": "SELECT date_trunc_ym(first_occurrence) AS m, "
                                "count(*) AS n GROUP BY m", "counts": counts}, indent=1))
    return counts


def count_one_month(month: str) -> int:
    text = get_with_retries({"$select": "count(*) AS n", "$where": month_where(month)})
    rows = list(csv.DictReader(io.StringIO(text)))
    return int(rows[0]["n"])


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def month_file(month: str) -> Path:
    return CACHE / f"{month}.csv.gz"


def month_meta_file(month: str) -> Path:
    return CACHE / f"{month}.json"


def month_complete(month: str, expected: int) -> bool:
    meta = month_meta_file(month)
    if not (meta.exists() and month_file(month).exists()):
        return False
    m = json.loads(meta.read_text())
    return m.get("complete", False) and m.get("rows") == expected


def pull_month(month: str, expected: int) -> dict:
    """Pull one month, page by page, into a .part file; rename it when the row count matches `expected`."""
    CACHE.mkdir(parents=True, exist_ok=True)
    part = CACHE / f"{month}.csv.gz.part"
    where = month_where(month)
    offset, rows, pages, limit = 0, 0, 0, PAGE
    t0 = time.monotonic()
    with gzip.open(part, "wt", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(COLUMNS)
        while True:
            params = {"$select": ",".join(COLUMNS), "$where": where, "$order": ":id",
                      "$limit": limit, "$offset": offset}
            try:
                text = get_with_retries(params)
            except Exception as e:  # noqa: BLE001  - timeouts after two retries: drop to a smaller page
                import requests

                if isinstance(e, (requests.Timeout, requests.ConnectionError)):
                    smaller = [p for p in SMALLER_PAGES if p < limit]
                    if not smaller:
                        raise
                    print(f"    page at offset {offset} failed 3 times; $limit {limit} -> {smaller[0]}",
                          file=sys.stderr, flush=True)
                    limit = smaller[0]
                    continue
                raise
            reader = csv.reader(io.StringIO(text))
            header = next(reader)
            if header != COLUMNS:
                raise RuntimeError(f"unexpected header {header}")
            n = 0
            for rec in reader:
                writer.writerow(rec)
                n += 1
            rows += n
            pages += 1
            offset += n
            if n < limit:
                break
    meta = {"month": month, "rows": rows, "expected": expected, "pages": pages, "pulled_utc": utc_now(),
            "seconds": round(time.monotonic() - t0, 1), "columns": COLUMNS, "order": ":id",
            "complete": rows == expected}
    if rows != expected:
        # The file may have changed since the aggregate query: ask for this month's count once more.
        fresh = count_one_month(month)
        meta["expected_recount"] = fresh
        meta["complete"] = rows == fresh
    if meta["complete"]:
        part.replace(month_file(month))
    month_meta_file(month).write_text(json.dumps(meta, indent=1))
    return meta


def pull_all(months: list[str] | None = None, refresh_counts: bool = False) -> None:
    counts = month_counts(refresh=refresh_counts)
    todo = months or sorted(counts)
    log = CACHE / "pull_log.txt"
    for month in todo:
        expected = counts[month]
        if month_complete(month, expected):
            print(f"{month}: complete ({expected} rows), skipped", flush=True)
            continue
        meta = pull_month(month, expected)
        line = (f"{utc_now()} {month}: {meta['rows']} rows in {meta['pages']} pages, {meta['seconds']} s, "
                f"expected {expected}{' recount ' + str(meta.get('expected_recount')) if 'expected_recount' in meta else ''}, "
                f"complete={meta['complete']}; requests so far {_request_count[0]}")
        print(line, flush=True)
        with open(log, "a") as f:
            f.write(line + "\n")


# ----------------------------------------------------------------------------------------------------- CLI


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("step", choices=["pull", "compact", "compute", "all"])
    ap.add_argument("--months", nargs="*", help="YYYY-MM months to pull (default: all)")
    ap.add_argument("--refresh-counts", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.step in ("pull", "all"):
            pull_all(a.months, a.refresh_counts)
        if a.step in ("compact", "all"):
            build_compact()
        if a.step in ("compute", "all"):
            compute_all()
    except PullStopped as e:
        print(f"STOPPED: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
