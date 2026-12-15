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
RETRY_PAUSE_S = 15.0

ISSUED = "VIOLATION ISSUED"
TYPES = ["MOBILE BUS LANE", "MOBILE DOUBLE PARKED", "MOBILE BUS STOP"]
TYPE_SHORT = {0: "bus_lane", 1: "double_parked", 2: "bus_stop", -1: "other"}
ACE_START = pd.Timestamp("2024-06-20")
WINDOW_DAYS = 365
FINE_BINS = [(1, 1, "1"), (2, 2, "2"), (3, 4, "3-4"), (5, 9, "5-9"), (10, None, "10+")]
MTA_FIGURE = 0.09
# SPEC.md section 3: the implementation date starts a 60-day warning period; first fine = that date + 60 days
# (nbc.study.Config.warning_days). docs/DATES.md: NYC DOF's ACE fine schedule is effective 2024-08-19 = 2024-06-20 + 60.
WARNING_DAYS = 60
# NYC DOT, "New York City Bus Lane Camera Enforcement - 2024 Report" (docs/PRIOR-ART.md row 3, opened): of vehicles
# ticketed in the calendar year, the share ticketed once, exactly twice, three or more times in that year.
DOT_REPORTED = {
    2022: {"share_1": 0.86, "share_2": 0.09, "share_3plus": 0.05},
    2023: {"share_1": 0.80, "share_2": 0.12, "share_3plus": 0.08},
}
DOT_SOURCE = ("NYC DOT, 'New York City Bus Lane Camera Enforcement - 2024 Report' (covers 2022-23; docs/PRIOR-ART.md "
              "row 3, opened). DOT's count is of its bus-lane camera tickets; PRIOR-ART item 4 reads it as all "
              "cameras (fixed and bus-mounted). This file has bus-mounted cameras only.")
# cudb-vcni splits the M14 SBS into its two branches; the violation file and ki2b-sg5y call it M14+.
SPEEDS_ROUTE_ALIASES = {"M14A+": "M14+", "M14D+": "M14+"}
# Violation-file labels mapped to the camera route they stand for (fines-per-mile only; listed in the README):
# local-route labels on an SBS camera corridor, and one typo.
FINE_ROUTE_ALIASES = {"B82": "B82+", "BX6": "BX6+", "Q44?+": "Q44+"}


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


def transient_errors() -> tuple:
    """Timeouts, dropped connections and transfers cut off mid-body (not HTTP errors, never 429/403)."""
    import requests

    return (requests.Timeout, requests.ConnectionError, requests.exceptions.ChunkedEncodingError)


def get_with_retries(params: dict, retries: int = 2, pause_s: float | None = None) -> str:
    """Retry a timed-out or dropped request at most `retries` times, with a pause; 429/403 are never retried."""
    pause_s = RETRY_PAUSE_S if pause_s is None else pause_s
    for attempt in range(retries + 1):
        try:
            return http_get(params)
        except transient_errors() as e:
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
                if isinstance(e, transient_errors()):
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


# ----------------------------------------------------------------------------------------------------- compact table


HEX64 = r"^[0-9a-f]{64}$"


def read_raw(path: Path) -> pd.DataFrame:
    """A raw month file (or a fixture) with the five pulled columns, all as strings, empty = ''."""
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = [c for c in COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}")
    return df[COLUMNS]


class VehicleCoder:
    """Turns 64-hex vehicle hashes into int32 codes as month files are read; '' -> -1."""

    def __init__(self) -> None:
        self.codes: dict[str, int] = {}

    def __call__(self, vid: pd.Series) -> np.ndarray:
        arr = vid.to_numpy(dtype=object)
        uniq, inv = np.unique(arr, return_inverse=True)
        ucode = np.empty(len(uniq), dtype=np.int32)
        for i, u in enumerate(uniq):
            ucode[i] = -1 if u == "" else self.codes.setdefault(u, len(self.codes))
        return ucode[inv]


def compact_frame(raw: pd.DataFrame, coder: VehicleCoder) -> tuple[pd.DataFrame, dict]:
    """Compact one raw frame: vehicle code, timestamp, type code, issued flag, status, route; plus QA counts."""
    vid = raw["vehicle_id"].str.strip()
    status = raw["violation_status"].str.strip()
    vtype = raw["violation_type"].str.strip()
    out = pd.DataFrame({
        "veh": coder(vid),
        "ts": pd.to_datetime(raw["first_occurrence"], format="ISO8601"),
        "vtype": vtype.map({t: i for i, t in enumerate(TYPES)}).fillna(-1).astype(np.int8),
        "issued": (status == ISSUED).to_numpy(),
        "status": status.to_numpy(dtype=object),
        "route": raw["bus_route_id"].str.strip().to_numpy(dtype=object),
    })
    nonempty = vid != ""
    qa = {
        "rows": int(len(raw)),
        "vehicle_missing": int((~nonempty).sum()),
        "vehicle_missing_issued": int(((~nonempty) & (status == ISSUED)).sum()),
        "vehicle_not_64hex": int((nonempty & ~vid.str.match(HEX64)).sum()),
        "type_other": int((out["vtype"] == -1).sum()),
        "ts_missing": int(out["ts"].isna().sum()),
    }
    return out, qa


def finish_compact(parts: list[pd.DataFrame]) -> pd.DataFrame:
    df = pd.concat(parts, ignore_index=True)
    df["status"] = df["status"].astype("category")
    df["route"] = df["route"].astype("category")
    df = df[df["ts"].notna()].sort_values(["ts", "veh", "vtype"], kind="stable").reset_index(drop=True)
    return df


def build_compact() -> pd.DataFrame:
    """Read every complete month file into one compact table; write compact.parquet and compact_qa.json."""
    counts = month_counts()
    coder = VehicleCoder()
    parts, qa_rows, missing = [], [], []
    for month in sorted(counts):
        if not month_complete(month, counts[month]):
            missing.append(month)
            continue
        part, qa = compact_frame(read_raw(month_file(month)), coder)
        qa["month"] = month
        qa_rows.append(qa)
        parts.append(part)
        print(f"compact {month}: {qa['rows']} rows, {len(coder.codes)} vehicles so far", flush=True)
    df = finish_compact(parts)
    df.to_parquet(COMPACT, index=False)
    (CACHE / "compact_qa.json").write_text(json.dumps({
        "built_utc": utc_now(), "months_included": [q["month"] for q in qa_rows], "months_missing": missing,
        "rows": int(len(df)), "vehicles": len(coder.codes), "per_month": qa_rows}, indent=1))
    return df


def load_compact() -> tuple[pd.DataFrame, dict]:
    return pd.read_parquet(COMPACT), json.loads((CACHE / "compact_qa.json").read_text())


# ----------------------------------------------------------------------------------------------------- measures


def day_number(ts) -> np.ndarray:
    """Calendar date (as given, New York local) -> integer days since 1970-01-01."""
    return np.asarray(ts, dtype="datetime64[ns]").astype("datetime64[D]").astype(np.int64)


def day_to_date(d: int) -> str:
    return str(np.datetime64(int(d), "D"))


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float | None, float | None]:
    if n == 0:
        return None, None
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return float(centre - half), float(centre + half)


def fines_of(df: pd.DataFrame) -> pd.DataFrame:
    """Fines with a vehicle hash, sorted by vehicle, time, type (the type code breaks exact-time ties). Carries the
    record-level `warning` flag along when `df` has one."""
    cols = ["veh", "ts", "vtype", "route"] + (["warning"] if "warning" in df.columns else [])
    f = df.loc[df["issued"] & (df["veh"] >= 0), cols]
    return f.sort_values(["veh", "ts", "vtype"], kind="stable").reset_index(drop=True)


# ----------------------------------------------------------------------------------------------------- warnings


def first_fine_dates(treatment: pd.DataFrame, warning_days: int = WARNING_DAYS) -> pd.DataFrame:
    """For each (route, violation type code): the programme that covers that type on that route and its first-fine
    date, = implementation date (data/treatment.csv, from ki2b-sg5y) + `warning_days`, the exact day (SPEC.md
    section 3; nbc.study.camera_starts dates f the same way but keeps only the month).

    ABLE covers bus-lane records (code 0) on ABLE routes. ACE covers double-parking and bus-stop records (1, 2) on
    every route with an ACE date (on ABLE routes this is the 2024 ACE-on-ABLE switch), and bus-lane records too on
    routes whose cameras were ACE only. A type with no covering programme on a route (e.g. double parking on an
    ABLE route with no ACE date) gets no row.
    """
    t = treatment.copy()
    t["route"] = t["route"].astype(str).str.strip().str.upper()
    t["implementation_date"] = pd.to_datetime(t["implementation_date"]).dt.normalize()
    able = t[t["program"] == "ABLE"].groupby("route")["implementation_date"].min()
    ace = t[t["program"] == "ACE"].groupby("route")["implementation_date"].min()
    rows = []
    for route in sorted(set(able.index) | set(ace.index)):
        for code in (0, 1, 2):
            if code == 0 and route in able.index:
                prog, impl = "ABLE", able[route]
            elif route in ace.index and (code != 0 or route not in able.index):
                prog, impl = "ACE", ace[route]
            else:
                continue
            rows.append({"route": route, "vtype": code, "program": prog, "implementation_date": impl,
                         "first_fine": impl + pd.Timedelta(days=warning_days)})
    return pd.DataFrame(rows)


def warning_flags(df: pd.DataFrame, treatment: pd.DataFrame, warning_days: int = WARNING_DAYS) -> pd.DataFrame:
    """Record-level warning-window flag (breaker round 2, finding 4). The file has no warning status: in each
    route-programme's 60-day warning period the notices are recorded as "VIOLATION ISSUED".

    A record is a warning if it is dated before the first-fine date of the programme that covers its violation type
    on its route (first_fine_dates). Route labels are read as for the per-mile rates (split_route_label,
    FINE_ROUTE_ALIASES); a label naming two routes takes the earlier of their first-fine dates. Records whose label
    gives no dated programme (no route label, or a route not in the camera-start file) are `undated` and are not
    flagged as warnings. Returns columns first_fine (NaT if undated), warning, undated, aligned with df.index.
    """
    ff = first_fine_dates(treatment, warning_days)
    lookup = {(r, int(v)): d for r, v, d in zip(ff["route"], ff["vtype"], ff["first_fine"])}
    route = df["route"]
    if isinstance(route.dtype, pd.CategoricalDtype):
        codes = route.cat.codes.to_numpy().astype(np.int64)
        labels = [str(c) for c in route.cat.categories]
    else:
        codes, uniq = pd.factorize(route.astype(str))
        labels = [str(u) for u in uniq]
    table = np.full((len(labels) + 1, len(TYPES)), np.datetime64("NaT"), dtype="datetime64[ns]")
    for i, lab in enumerate(labels):
        parts = [FINE_ROUTE_ALIASES.get(p, p) for p in split_route_label(lab)]
        for code in range(len(TYPES)):
            dates = [lookup[(p, code)] for p in parts if (p, code) in lookup]
            if dates:
                table[i, code] = np.datetime64(min(dates), "ns")
    codes = np.where(codes < 0, len(labels), codes)  # missing label -> the all-NaT last row
    vt = df["vtype"].to_numpy().astype(np.int64)
    first = np.full(len(df), np.datetime64("NaT"), dtype="datetime64[ns]")
    ok = vt >= 0
    first[ok] = table[codes[ok], vt[ok]]
    ts = df["ts"].to_numpy().astype("datetime64[ns]")
    undated = np.isnat(first)
    warning = ~undated & (ts < first)
    return pd.DataFrame({"first_fine": first, "warning": warning, "undated": undated}, index=df.index)


def vehicle_summary(fines: pd.DataFrame, last_day: int, window: int = WINDOW_DAYS) -> pd.DataFrame:
    """One row per fined vehicle. `fines` as from fines_of (sorted by veh, ts). `last_day` = date of the last record.

    Columns: veh, n_fines, n_days (distinct fine dates), d1 (day number of F1), f1_ts, f1_type, gap2 (days from
    F1's date to the first fine on a later date; NaN if none), rep12 (1 <= gap2 <= window), rep_ever, in_base
    (last_day - d1 >= window), same_day_dup (2+ fines on some date), f1_day_dup (2+ fines on F1's date),
    rep12_incl_same_day (another fine, same day allowed, within window days), f1_tie (2+ fines at F1's exact time),
    n_fines_12m / n_days_12m (fines / distinct fine dates on days d1..d1+window), fines3_12m / days3_12m (3 or more:
    context for the dataset overview's "more than 2 violations" recidivist wording; not the SPEC measure).
    Variants: rep12_excl_next_day (a fine on days 2..window), rep12_same_type (a later-date fine of F1's type within
    the window), rep12_same_route (same, on F1's route label). If `fines` has a boolean `warning` column (see
    warning_flags): f1_warning (F1 is a warning-window notice) and rep12_fine_after_notice (a later-date fine
    outside any warning window, days 1..window).
    """
    veh = fines["veh"].to_numpy()
    if len(veh) == 0:
        return pd.DataFrame(columns=["veh", "n_fines", "n_days", "d1", "f1_ts", "f1_type", "gap2", "rep12",
                                     "rep_ever", "in_base", "same_day_dup", "f1_day_dup", "rep12_incl_same_day",
                                     "f1_tie", "n_fines_12m", "n_days_12m", "fines3_12m", "days3_12m",
                                     "rep12_excl_next_day", "rep12_same_type", "rep12_same_route"])
    if np.any(np.diff(veh) < 0):
        raise ValueError("fines must be sorted by vehicle")
    day = day_number(fines["ts"])
    ts = fines["ts"].to_numpy()
    starts = np.r_[0, np.flatnonzero(np.diff(veh)) + 1]
    n = np.diff(np.r_[starts, len(veh)])
    grp = np.repeat(np.arange(len(starts)), n)
    d1 = day[starts]
    diff = day - np.repeat(d1, n)
    if np.any(diff < 0):
        raise ValueError("fines must be sorted by time within vehicle")
    later = diff >= 1
    big = np.where(later, diff, np.iinfo(np.int64).max)
    gap2 = np.minimum.reduceat(big, starts).astype(float)
    gap2[gap2 == np.iinfo(np.int64).max] = np.nan
    same_prev = np.r_[False, (veh[1:] == veh[:-1]) & (day[1:] == day[:-1])]
    new_day = ~same_prev
    n_days = np.bincount(grp, weights=new_day, minlength=len(starts)).astype(int)
    same_day_dup = np.bincount(grp, weights=same_prev, minlength=len(starts)) > 0
    f1_day_dup = np.bincount(grp, weights=(diff == 0), minlength=len(starts)) >= 2
    ts_first = np.repeat(ts[starts], n)
    f1_tie = np.bincount(grp, weights=(ts == ts_first), minlength=len(starts)) >= 2
    in_win = diff <= window
    n_fines_12m = np.bincount(grp, weights=in_win, minlength=len(starts)).astype(int)
    n_days_12m = np.bincount(grp, weights=in_win & new_day, minlength=len(starts)).astype(int)
    within_incl = n_fines_12m >= 2
    out = pd.DataFrame({
        "veh": veh[starts],
        "n_fines": n,
        "n_days": n_days,
        "d1": d1,
        "f1_ts": ts[starts],
        "f1_type": fines["vtype"].to_numpy()[starts],
        "gap2": gap2,
    })
    out["rep12"] = (out["gap2"] >= 1) & (out["gap2"] <= window)
    out["rep_ever"] = out["gap2"].notna()
    out["in_base"] = (last_day - out["d1"]) >= window
    out["same_day_dup"] = same_day_dup
    out["f1_day_dup"] = f1_day_dup
    out["rep12_incl_same_day"] = within_incl
    out["f1_tie"] = f1_tie
    out["n_fines_12m"] = n_fines_12m  # fines on days d1 .. d1+365, F1 and same-day fines included
    out["n_days_12m"] = n_days_12m  # distinct fine dates in d1 .. d1+365, F1's date included
    out["fines3_12m"] = n_fines_12m >= 3
    out["days3_12m"] = n_days_12m >= 3
    # definitional variants (summary.json repeat_12m.variants)
    later_in_win = later & in_win
    out["rep12_excl_next_day"] = np.bincount(grp, weights=later_in_win & (diff >= 2), minlength=len(starts)) > 0
    vt = fines["vtype"].to_numpy()
    out["rep12_same_type"] = np.bincount(grp, weights=later_in_win & (vt == np.repeat(vt[starts], n)),
                                         minlength=len(starts)) > 0
    if "route" in fines.columns:
        rcode, uniq = pd.factorize(fines["route"])
        blank = [i for i, u in enumerate(uniq) if str(u).strip() == ""]
        rcode = np.where(np.isin(rcode, blank), -1, rcode)
        same_route = (rcode >= 0) & (rcode == np.repeat(rcode[starts], n))
        out["rep12_same_route"] = np.bincount(grp, weights=later_in_win & same_route, minlength=len(starts)) > 0
    if "warning" in fines.columns:
        warn = fines["warning"].to_numpy(dtype=bool)
        out["f1_warning"] = warn[starts]  # the first "fine" is a warning-window notice
        # F1 = first notice (warning or fine), repeat = a fine outside any warning window, days 1..window
        out["rep12_fine_after_notice"] = np.bincount(grp, weights=later_in_win & ~warn, minlength=len(starts)) > 0
    return out


def share_row(sub: pd.DataFrame, flag: str = "rep12") -> dict:
    n = int(len(sub))
    k = int(sub[flag].sum())
    lo, hi = wilson(k, n)
    return {"n": n, "k": k, "share": (k / n) if n else None, "ci95_lo": lo, "ci95_hi": hi}


def repeat_tables(vs: pd.DataFrame) -> pd.DataFrame:
    """Repeat-within-12-months shares among base vehicles: overall, by first-fine type, by year of F1, by era."""
    base = vs[vs["in_base"]].copy()
    f1_date = pd.to_datetime(base["f1_ts"])
    base["year"] = f1_date.dt.year
    base["era"] = np.where(f1_date < ACE_START, "ABLE era (F1 before 2024-06-20)", "ACE era (F1 from 2024-06-20)")
    base["type"] = base["f1_type"].map(TYPE_SHORT)
    rows = []
    dims = [("overall", None), ("first_fine_type", "type"), ("f1_year", "year"), ("era", "era")]
    for dim, col in dims:
        groups = [("all", base)] if col is None else sorted(base.groupby(col), key=lambda g: str(g[0]))
        for g, sub in groups:
            r12 = share_row(sub, "rep12")
            ever = share_row(sub, "rep_ever")
            same = share_row(sub, "rep12_incl_same_day")
            f3 = share_row(sub, "fines3_12m")
            d3 = share_row(sub, "days3_12m")
            rows.append({"dimension": dim, "group": str(g), "n_base": r12["n"], "n_repeat_12m": r12["k"],
                         "share_repeat_12m": r12["share"], "ci95_lo": r12["ci95_lo"], "ci95_hi": r12["ci95_hi"],
                         "n_repeat_ever": ever["k"], "share_repeat_ever": ever["share"],
                         "share_12m_if_same_day_counted": same["share"],
                         "share_3plus_fines_within_12m": f3["share"],
                         "share_3plus_fine_days_within_12m": d3["share"]})
    return pd.DataFrame(rows)


def fines_per_vehicle(vs: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Distribution of fines per fined vehicle (all fined vehicles, whole file) and concentration of fines."""
    n = vs["n_fines"].to_numpy()
    total_f, total_v = int(n.sum()), int(len(n))
    rows = []
    for lo, hi, label in FINE_BINS:
        m = (n >= lo) if hi is None else ((n >= lo) & (n <= hi))
        rows.append({"fines_per_vehicle": label, "vehicles": int(m.sum()), "share_of_vehicles": m.sum() / total_v,
                     "fines": int(n[m].sum()), "share_of_fines": n[m].sum() / total_f})
    srt = np.sort(n)[::-1]
    k1 = int(np.ceil(0.01 * total_v))
    k10 = int(np.ceil(0.10 * total_v))
    conc = {
        "vehicles_fined": total_v,
        "fines": total_f,
        "mean_fines_per_vehicle": total_f / total_v,
        "median_fines_per_vehicle": float(np.median(n)),
        "max_fines_one_vehicle": int(n.max()),
        "share_of_fines_to_vehicles_with_2plus": float(n[n >= 2].sum() / total_f),
        "share_of_fines_to_vehicles_with_5plus": float(n[n >= 5].sum() / total_f),
        "share_of_vehicles_with_2plus": float((n >= 2).mean()),
        "share_of_vehicles_with_5plus": float((n >= 5).mean()),
        "top_1pct_vehicles": k1,
        "top_1pct_share_of_fines": float(srt[:k1].sum() / total_f),
        "top_1pct_min_fines": int(srt[k1 - 1]),
        "top_10pct_share_of_fines": float(srt[:k10].sum() / total_f),
    }
    return pd.DataFrame(rows), conc


def fines_per_vehicle_by_year(fines: pd.DataFrame) -> pd.DataFrame:
    """Within each calendar year: vehicles by number of fines that year (fixed exposure, unlike the whole-file count)."""
    y = fines["ts"].dt.year.to_numpy()
    rows = []
    for year in np.unique(y):
        n = pd.Series(fines["veh"].to_numpy()[y == year]).value_counts().to_numpy()
        tot = n.sum()
        r = {"year": int(year), "vehicles": int(len(n)), "fines": int(tot)}
        for lo, hi, label in FINE_BINS:
            m = (n >= lo) if hi is None else ((n >= lo) & (n <= hi))
            r[f"share_vehicles_{label}"] = m.mean()
        r["share_fines_to_2plus"] = n[n >= 2].sum() / tot
        r["share_fines_to_5plus"] = n[n >= 5].sum() / tot
        k1 = int(np.ceil(0.01 * len(n)))
        r["top_1pct_share_of_fines"] = np.sort(n)[::-1][:k1].sum() / tot
        rows.append(r)
    return pd.DataFrame(rows)


def _year_split(veh: np.ndarray, year: np.ndarray) -> pd.DataFrame:
    """Per calendar year: vehicles fined that year, fines, and shares of those vehicles with 1, exactly 2, 3+ fines."""
    if len(veh) == 0:
        return pd.DataFrame(columns=["year", "n_vehicles", "n_fines", "share_1", "share_2", "share_3plus",
                                     "share_2plus"])
    c = pd.DataFrame({"year": year, "veh": veh}).groupby(["year", "veh"]).size().rename("n").reset_index()
    g = c.groupby("year")["n"]
    out = pd.DataFrame({"n_vehicles": g.size(), "n_fines": g.sum(),
                        "share_1": g.apply(lambda s: (s == 1).mean()),
                        "share_2": g.apply(lambda s: (s == 2).mean()),
                        "share_3plus": g.apply(lambda s: (s >= 3).mean())}).reset_index()
    out["share_2plus"] = out["share_2"] + out["share_3plus"]
    out["year"] = out["year"].astype(int)
    return out


def fines_by_calendar_year(fines: pd.DataFrame, first_ts: pd.Timestamp | None = None,
                           last_ts: pd.Timestamp | None = None) -> pd.DataFrame:
    """NYC DOT's definition (breaker round 2, finding 1): vehicles fined in a calendar year, by their number of fines
    in that same year: 1, exactly 2, 3 or more. With every issued record (warnings included, as specified) and, if
    `fines` has a `warning` column, with warning-window records left out (`_no_warnings` columns). `first_ts` /
    `last_ts` (the file's first record and the cut) mark the years the file covers only in part. DOT's published
    splits (DOT_REPORTED) sit beside 2022 and 2023."""
    year = fines["ts"].dt.year.to_numpy()
    out = _year_split(fines["veh"].to_numpy(), year)
    if "warning" in fines.columns:
        keep = ~fines["warning"].to_numpy(dtype=bool)
        nw = _year_split(fines["veh"].to_numpy()[keep], year[keep])
        nw = nw.rename(columns={c: f"{c}_no_warnings" for c in nw.columns if c != "year"})
        out = out.merge(nw, on="year", how="left")
        out["share_of_fines_in_warning_windows"] = 1 - out["n_fines_no_warnings"].fillna(0) / out["n_fines"]
    first = first_ts if first_ts is not None else fines["ts"].min()
    last = last_ts if last_ts is not None else fines["ts"].max()
    out["period"] = [f"{max(pd.Timestamp(y, 1, 1), first.normalize()).date()}.."
                     f"{min(pd.Timestamp(y, 12, 31), last.normalize()).date()}" for y in out["year"]]
    out["complete_year"] = [(pd.Timestamp(y, 1, 1) >= first.normalize()) and
                            (pd.Timestamp(y, 12, 31) <= last.normalize()) for y in out["year"]]
    for k in ("share_1", "share_2", "share_3plus"):
        out[f"dot_{k}"] = out["year"].map(lambda y: DOT_REPORTED.get(int(y), {}).get(k, np.nan))
    return out


def year_overlap(veh: np.ndarray, year: np.ndarray) -> tuple[pd.DataFrame, dict]:
    """Vehicles seen in each pair of calendar years; overall share seen in more than one year."""
    pres = pd.DataFrame({"veh": veh, "year": year}).drop_duplicates()
    years = sorted(pres["year"].unique())
    sets = {y: set(pres.loc[pres["year"] == y, "veh"].to_numpy().tolist()) for y in years}
    rows = []
    for i, a in enumerate(years):
        for b in years[i + 1:]:
            both = len(sets[a] & sets[b])
            rows.append({"year_a": int(a), "year_b": int(b), "vehicles_a": len(sets[a]), "vehicles_b": len(sets[b]),
                         "in_both": both, "share_of_b_seen_in_a": both / len(sets[b]),
                         "share_of_a_seen_in_b": both / len(sets[a])})
    nyears = pres.groupby("veh").size()
    summary = {"vehicles": int(len(nyears)), "share_seen_in_more_than_one_year": float((nyears > 1).mean()),
               "by_years_seen": {int(k): int(v) for k, v in nyears.value_counts().sort_index().items()}}
    return pd.DataFrame(rows), summary


def monthly_hash_check(veh: np.ndarray, ts: pd.Series, prefix: str) -> pd.DataFrame:
    """Per month: vehicles present; share whose first appearance (in this set of records) is that month ("new");
    share present in any of the previous 12 months; share present again in the next 12 months.
    A re-salted hash would show as "new" jumping to ~1 and "seen in previous 12 months" falling to ~0 at one date."""
    mi = (ts.dt.year.to_numpy() * 12 + ts.dt.month.to_numpy() - 1).astype(np.int64)
    p = pd.DataFrame({"veh": veh, "mi": mi}).drop_duplicates().sort_values(["veh", "mi"]).reset_index(drop=True)
    same_v_prev = np.r_[False, p["veh"].to_numpy()[1:] == p["veh"].to_numpy()[:-1]]
    same_v_next = np.r_[same_v_prev[1:], False]
    m = p["mi"].to_numpy()
    prev_gap = np.where(same_v_prev, m - np.r_[0, m[:-1]], 10**6)
    next_gap = np.where(same_v_next, np.r_[m[1:], 0] - m, 10**6)
    p["new"] = ~same_v_prev
    p["prev12"] = prev_gap <= 12
    p["next12"] = next_gap <= 12
    g = p.groupby("mi").agg(vehicles=("veh", "size"), new=("new", "mean"), prev12=("prev12", "mean"),
                            next12=("next12", "mean")).reset_index()
    g["month"] = [f"{x // 12:04d}-{x % 12 + 1:02d}" for x in g["mi"]]
    last = int(m.max())
    g.loc[g["mi"] + 12 > last, "next12"] = np.nan  # follow-up not complete
    g = g.drop(columns="mi").rename(columns={"vehicles": f"{prefix}_vehicles", "new": f"{prefix}_share_new",
                                             "prev12": f"{prefix}_share_seen_prev12m",
                                             "next12": f"{prefix}_share_seen_next12m"})
    return g[["month"] + [c for c in g.columns if c != "month"]]


def time_to_second(vs: pd.DataFrame, window: int = WINDOW_DAYS) -> tuple[pd.DataFrame, dict]:
    """Days from F1's date to the second fine (first fine on a later date), base vehicles with a 12-month repeat."""
    gaps = vs.loc[vs["in_base"] & vs["rep12"], "gap2"].to_numpy()
    edges = list(range(0, 361, 30)) + [window]
    rows = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (gaps > lo) & (gaps <= hi)
        rows.append({"days_from": lo + 1, "days_to": hi, "vehicles": int(m.sum()),
                     "share": m.sum() / len(gaps) if len(gaps) else None})
    t = pd.DataFrame(rows)
    t["cumulative_share"] = t["vehicles"].cumsum() / max(len(gaps), 1)
    q = {f"p{int(p)}": float(np.percentile(gaps, p)) for p in (10, 25, 50, 75, 90)} if len(gaps) else {}
    q.update({"n": int(len(gaps)), "mean": float(gaps.mean()) if len(gaps) else None,
              "share_within_7_days": float((gaps <= 7).mean()) if len(gaps) else None,
              "share_within_30_days": float((gaps <= 30).mean()) if len(gaps) else None})
    return t, q


def hazard_table(vs: pd.DataFrame, last_day: int, months: int = 25, month_days: int = 30) -> pd.DataFrame:
    """Discrete-time hazard of a second fine by 30-day month k since F1's date (k = 0 is days 1-30).

    At risk in month k: no fine on days 1..30k after F1, and the whole month observed (d1 + 30(k+1) <= last_day).
    Uses all fined vehicles, not only the base; censoring by F1 date is handled by the observed-month rule.
    """
    d1 = vs["d1"].to_numpy()
    gap = vs["gap2"].to_numpy()
    gap_f = np.where(np.isnan(gap), np.inf, gap)
    rows, surv = [], 1.0
    for k in range(months):
        lo, hi = month_days * k + 1, month_days * (k + 1)
        observed = d1 + hi <= last_day
        at_risk = observed & (gap_f >= lo)
        events = at_risk & (gap_f <= hi)
        n, e = int(at_risk.sum()), int(events.sum())
        h = e / n if n else np.nan
        surv *= (1 - h) if n else 1.0
        rows.append({"month_since_f1": k, "days_from": lo, "days_to": hi, "at_risk": n, "second_fines": e,
                     "hazard": h, "cumulative_repeat": 1 - surv})
    return pd.DataFrame(rows)


def same_day_stats(fines: pd.DataFrame, vs: pd.DataFrame) -> dict:
    veh = fines["veh"].to_numpy()
    day = day_number(fines["ts"])
    vd = pd.DataFrame({"veh": veh, "day": day}).groupby(["veh", "day"]).size()
    return {
        "vehicles_fined": int(len(vs)),
        "vehicles_with_2plus_fines_on_some_day": int(vs["same_day_dup"].sum()),
        "share_of_fined_vehicles": float(vs["same_day_dup"].mean()),
        "vehicle_days_with_a_fine": int(len(vd)),
        "vehicle_days_with_2plus_fines": int((vd >= 2).sum()),
        "share_of_vehicle_days": float((vd >= 2).mean()),
        "fines_that_are_2nd_or_later_on_their_day": int((vd - 1).sum()),
        "share_of_all_fines": float((vd - 1).sum() / len(veh)),
        "base_vehicles_with_2plus_fines_on_f1_day": int(vs.loc[vs["in_base"], "f1_day_dup"].sum()),
        "share_of_base_vehicles_with_2plus_fines_on_f1_day": float(vs.loc[vs["in_base"], "f1_day_dup"].mean()),
    }


# ----------------------------------------------------------------------------------------------------- per bus-mile


def split_route_label(label: str) -> list[str]:
    """'BX28-BX38' -> ['BX28', 'BX38']; 'M15+' -> ['M15+']. Only splits labels whose parts all look like routes."""
    label = (label or "").strip().upper()
    if not label:
        return []
    parts = [p.strip() for p in label.replace("/", "-").split("-")]
    if len(parts) > 1 and all(len(p) >= 2 and p[0].isalpha() and any(ch.isdigit() for ch in p) for p in parts):
        return parts
    if len(parts) == 2 and parts[1].isdigit():
        prefix = "".join(ch for ch in parts[0] if ch.isalpha())
        return [parts[0], prefix + parts[1]]
    return [label]


def route_month_fines(fines_all: pd.DataFrame) -> pd.DataFrame:
    """Fines (all issued records, with or without a vehicle hash) by route, month and type. A record labelled with
    two routes ('BX28-BX38') counts half to each."""
    f = fines_all[["ts", "vtype", "route"]].copy()
    f["month"] = f["ts"].dt.to_period("M").astype(str)
    g = f.groupby(["route", "month", "vtype"], observed=True).size().rename("fines").reset_index()
    rows = []
    for label, sub in g.groupby("route", observed=True):
        parts = [FINE_ROUTE_ALIASES.get(p, p) for p in split_route_label(str(label))]
        for p in parts:
            s = sub.copy()
            s["route_id"] = p
            s["fines"] = s["fines"] / len(parts)
            s["route_label"] = str(label)
            rows.append(s)
    out = pd.concat(rows, ignore_index=True)
    return out.groupby(["route_id", "month", "vtype"], as_index=False)["fines"].sum()


def per_mile_curves(rm_fines: pd.DataFrame, speeds: pd.DataFrame, treatment: pd.DataFrame,
                    last_complete_month: str | None = None, max_k: int = 36) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Fines per 1,000 bus-miles by route-month, and the curve by months since the route's camera start.

    speeds: columns month, route_id, total_mileage (all day types and periods; summed here per route-month).
    treatment: route, program, implementation_date. Start month = month of the route's earliest implementation
    date; start era = that row's programme. Months 0..max_k; median and IQR across routes.
    """
    sp = speeds.copy()
    sp["month"] = pd.to_datetime(sp["month"].astype(str).str[:10]).dt.to_period("M").astype(str)
    sp["route_id"] = sp["route_id"].astype(str).str.strip().str.upper().replace(SPEEDS_ROUTE_ALIASES)
    sp["total_mileage"] = pd.to_numeric(sp["total_mileage"], errors="coerce")
    miles = sp.groupby(["route_id", "month"], as_index=False)["total_mileage"].sum()
    tr = treatment.copy()
    tr["route"] = tr["route"].astype(str).str.strip().str.upper()
    tr["implementation_date"] = pd.to_datetime(tr["implementation_date"])
    first = tr.sort_values("implementation_date").groupby("route", as_index=False).first()
    first["start_month"] = first["implementation_date"].dt.to_period("M").astype(str)
    piv = rm_fines.pivot_table(index=["route_id", "month"], columns="vtype", values="fines", aggfunc="sum",
                               fill_value=0.0)
    piv = piv.rename(columns={k: TYPE_SHORT[k] for k in piv.columns}).reset_index()
    for t in ("bus_lane", "double_parked", "bus_stop"):
        if t not in piv.columns:
            piv[t] = 0.0
    piv["all_types"] = piv[["bus_lane", "double_parked", "bus_stop"]].sum(axis=1) + piv.get("other", 0.0)
    rm = miles.merge(first[["route", "program", "start_month"]], left_on="route_id", right_on="route", how="inner")
    rm = rm.merge(piv, on=["route_id", "month"], how="left").fillna(
        {"bus_lane": 0.0, "double_parked": 0.0, "bus_stop": 0.0, "all_types": 0.0})
    rm["k"] = (pd.PeriodIndex(rm["month"], freq="M") - pd.PeriodIndex(rm["start_month"], freq="M")).map(
        lambda x: x.n)
    rm = rm[(rm["total_mileage"] > 0)]
    types = ["bus_lane", "double_parked", "bus_stop", "all_types"]
    for t in types:
        rm[f"{t}_per_1000mi"] = rm[t] / (rm["total_mileage"] / 1000.0)
    rm["month_complete"] = True if last_complete_month is None else rm["month"] <= last_complete_month
    curve_rows = []
    for complete_only in (False, True):
        sub = rm[(rm["k"] >= 0) & (rm["k"] <= max_k)]
        if complete_only:
            sub = sub[sub["month_complete"]]
        for era, s_era in sub.groupby("program"):
            for k, s in s_era.groupby("k"):
                for t in types:
                    v = s[f"{t}_per_1000mi"].to_numpy()
                    curve_rows.append({"months_complete_only": complete_only, "start_era": era, "k": int(k),
                                       "type": t, "routes": int(len(v)), "median": float(np.median(v)),
                                       "p25": float(np.percentile(v, 25)), "p75": float(np.percentile(v, 75))})
    curve = pd.DataFrame(curve_rows)
    unmatched_fines = rm_fines[~rm_fines["route_id"].isin(set(miles["route_id"]))]
    not_camera = rm_fines[~rm_fines["route_id"].isin(set(first["route"]))]
    used = rm_fines.merge(rm[["route_id", "month"]], on=["route_id", "month"], how="inner")
    info = {"camera_routes": int(first["route"].nunique()),
            "camera_routes_with_mileage": int(rm["route_id"].nunique()),
            "camera_routes_without_mileage": sorted(set(first["route"]) - set(rm["route_id"])),
            "fines_total": float(rm_fines["fines"].sum()),
            "fines_in_route_months_with_mileage": float(used["fines"].sum()),
            "fines_on_route_labels_without_mileage": float(unmatched_fines["fines"].sum()),
            "route_labels_without_mileage": sorted(unmatched_fines["route_id"].unique().tolist()),
            "fines_on_routes_not_in_treatment_list": float(not_camera["fines"].sum())}
    return rm.drop(columns=["route"]), curve, info


# ----------------------------------------------------------------------------------------------------- driver


def last_complete_month_from_counts(counts: dict[str, int], drop: float = 0.6) -> str:
    """Walk back from the file's last month while a month has fewer than `drop` times the median rows of the 6
    months before it (records enter the file only once processed, so the newest months are short); return the
    first month that is not short. Dips earlier in the file (June 2021) do not matter."""
    months = sorted(counts)
    i = len(months) - 1
    while i >= 6:
        med = float(np.median([counts[m] for m in months[i - 6:i]]))
        if counts[months[i]] >= drop * med:
            break
        i -= 1
    return months[i]


def jsonable(x):
    if isinstance(x, dict):
        return {str(k): jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [jsonable(v) for v in x]
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating, float)):
        return None if np.isnan(x) else float(x)
    if isinstance(x, (np.bool_,)):
        return bool(x)
    if isinstance(x, (pd.Timestamp, np.datetime64)):
        return str(x)
    return x


def records_table(df: pd.DataFrame) -> pd.DataFrame:
    m = df["ts"].dt.to_period("M").astype(str)
    g = pd.DataFrame({"month": m, "issued": df["issued"], "veh_ok": df["veh"] >= 0, "vtype": df["vtype"]})
    out = g.groupby("month").agg(records=("issued", "size"), fines=("issued", "sum")).reset_index()
    fv = g[g["issued"] & g["veh_ok"]].groupby("month").size().rename("fines_with_vehicle")
    out = out.merge(fv, on="month", how="left")
    for code, name in TYPE_SHORT.items():
        if code < 0:
            continue
        s = g[g["issued"] & (g["vtype"] == code)].groupby("month").size().rename(f"fines_{name}")
        out = out.merge(s, on="month", how="left")
    return out.fillna(0)


def route_label_table(df: pd.DataFrame, camera_routes: set[str]) -> pd.DataFrame:
    """Every route label carried by a fine, with the camera route(s) it is credited to for the per-mile rates."""
    g = df.loc[df["issued"], "route"].astype(str).str.strip().value_counts().rename_axis("label").reset_index(
        name="fines")
    rows = []
    for label, n in zip(g["label"], g["fines"]):
        parts = split_route_label(label)
        mapped = [FINE_ROUTE_ALIASES.get(x, x) for x in parts]
        if not parts:
            action = "no route label: left out of the per-mile rates"
        elif len(parts) > 1:
            action = "two routes: half to each" + (
                "" if all(m in camera_routes for m in mapped) else " (a half on a non-camera route is left out)")
        elif mapped[0] != parts[0]:
            action = f"credited to camera route {mapped[0]}"
        elif mapped[0] in camera_routes:
            action = "camera route"
        else:
            action = "not a camera route in data/treatment.csv: left out"
        rows.append({"label": label, "fines": int(n), "credited_to": "+".join(mapped), "action": action})
    return pd.DataFrame(rows)


def compute_all(breaks: list[str] | None = None) -> dict:
    """Everything in SPEC.md section 14 (and the manager's items 1-6), written to results/repeat/.

    Primary cut: records enter the file only once processed, so the newest months are short. All vehicle measures
    use fines up to the end of the last complete month (by issued fines per month), and the base is F1 at least 365
    days before that day. SPEC.md says "at least 365 days before the file's last record"; that literal version is
    computed too and reported beside it (see README "Change from SPEC wording").
    """
    df, qa = load_compact()
    tables = RESULTS / "tables"
    tables.mkdir(parents=True, exist_ok=True)
    counts = month_counts()
    last_ts = df["ts"].max()
    last_day = int(day_number([last_ts])[0])
    rec = records_table(df)
    rec = pd.DataFrame({"month": sorted(counts)}).merge(rec, on="month", how="left").fillna(0)
    fines_by_month = dict(zip(rec["month"], rec["fines"].astype(int)))
    lcm = last_complete_month_from_counts(fines_by_month)
    lcm_records = last_complete_month_from_counts(counts)
    contiguous_last = None  # the last month of the unbroken run of pulled months from the file's start
    for m in sorted(counts):
        if m not in set(qa["months_included"]):
            break
        contiguous_last = m
    lcm = min(lcm, contiguous_last)
    cut_ts = pd.Period(lcm, "M").end_time
    cut_day = int(day_number([cut_ts.normalize()])[0])
    fines_all = fines_of(df)
    fines = fines_all[fines_all["ts"] <= cut_ts].reset_index(drop=True)
    S: dict = {"generated_utc": utc_now(), "spec": "SPEC.md section 14 (v0, committed before these numbers)"}
    status_counts = df["status"].value_counts().to_dict()
    med = rec["fines"].rolling(7, center=True, min_periods=4).median()
    short = rec[(rec["fines"] < 0.5 * med) & (rec["month"] <= lcm)]
    st = df.groupby([df["ts"].dt.to_period("M").astype(str).rename("month"), "status"], observed=True).size()
    st = st.unstack(fill_value=0)
    st.to_csv(tables / "records_by_month_and_status.csv")
    tech = (st["TECHNICAL ISSUE/OTHER"] / st.sum(axis=1)) if "TECHNICAL ISSUE/OTHER" in st.columns else None
    tech_med = float(tech.median()) if tech is not None else None
    S["data"] = {
        "dataset": DATASET, "columns_pulled": COLUMNS,
        "fifth_column_note": "bus_route_id was pulled in addition to the four columns named in SPEC.md section 2, "
                             "for the per-route counts and fines per 1,000 bus-miles (section 14, last item).",
        "months_in_file": len(counts), "months_included": qa["months_included"], "months_missing": qa["months_missing"],
        "rows_in_file_by_aggregate_query": int(sum(counts.values())), "rows_used": int(len(df)),
        "first_record": str(df["ts"].min()), "last_record": str(last_ts),
        "status_counts": {str(k): int(v) for k, v in status_counts.items()},
        "fines": int(df["issued"].sum()), "fines_without_vehicle_hash": int((df["issued"] & (df["veh"] < 0)).sum()),
        "fines_after_cut": int((df["issued"] & (df["ts"] > cut_ts)).sum()),
        "vehicles_fined": int(fines_all["veh"].nunique()),
        "vehicles_fined_through_cut": int(fines["veh"].nunique()),
        "vehicles_any_record": int(df.loc[df["veh"] >= 0, "veh"].nunique()),
        "hash_not_64_hex_rows": int(sum(q["vehicle_not_64hex"] for q in qa["per_month"])),
        "last_complete_month": lcm,
        "cut": str(cut_ts.date()),
        "last_complete_month_by_all_records": lcm_records,
        "last_complete_month_rule": "walking back from the newest month, the first month whose issued fines are at "
                                    "least 60% of the median of the 6 months before it (records enter the file "
                                    "only once processed, so the newest months are short)",
        "short_months_inside_cut": [{"month": m, "fines": int(f), "rolling_median": float(x),
                                     "records": int(n), "technical_issue_share": float(tech.get(m, np.nan))
                                     if tech is not None else None}
                                    for m, f, x, n in zip(short["month"], short["fines"], med[short.index],
                                                          short["records"])],
        "technical_issue_share_median_month": tech_med,
    }
    day = df["ts"].dt.normalize()
    daily = pd.DataFrame({"day": day, "issued": df["issued"]}).groupby("day").agg(
        records=("issued", "size"), fines=("issued", "sum"))
    daily_rows = []
    for m in S["data"]["short_months_inside_cut"]:
        start = pd.Period(m["month"], "M").start_time
        before = daily.loc[(daily.index >= start - pd.Timedelta(days=90)) & (daily.index < start), "fines"]
        ref = float(before.median()) if len(before) else np.nan
        sub = daily.loc[(daily.index >= start) & (daily.index <= pd.Period(m["month"], "M").end_time)].copy()
        sub["reference_daily_fines"] = ref
        sub["low"] = sub["fines"] < 0.25 * ref
        daily_rows.append(sub.reset_index().assign(month=m["month"]))
        low = sub.index[sub["low"]]
        m["days_below_25pct_of_usual"] = int(len(low))
        m["first_low_day"] = str(low.min().date()) if len(low) else None
        m["last_low_day"] = str(low.max().date()) if len(low) else None
        m["usual_daily_fines_90_days_before"] = ref
    if daily_rows:
        pd.concat(daily_rows, ignore_index=True).to_csv(tables / "short_months_daily.csv", index=False)
    rec.to_csv(tables / "records_by_month.csv", index=False)
    tail = df.loc[df["ts"] >= last_ts - pd.Timedelta(days=200)]
    tail.groupby(tail["ts"].dt.to_period("W-SUN").astype(str)).agg(
        records=("issued", "size"), fines=("issued", "sum")).to_csv(tables / "records_by_week_last_200_days.csv")

    # 3. hash stability (computed first: it decides whether the repeat measures need stable windows)
    yo_f, yo_f_sum = year_overlap(fines["veh"].to_numpy(), fines["ts"].dt.year.to_numpy())
    anyrec = df[(df["veh"] >= 0) & (df["ts"] <= cut_ts)]
    yo_a, yo_a_sum = year_overlap(anyrec["veh"].to_numpy(), anyrec["ts"].dt.year.to_numpy())
    yo_f.to_csv(tables / "hash_year_pairs_fines.csv", index=False)
    yo_a.to_csv(tables / "hash_year_pairs_all_records.csv", index=False)
    mh = monthly_hash_check(fines["veh"].to_numpy(), fines["ts"], "fined").merge(
        monthly_hash_check(anyrec["veh"].to_numpy(), anyrec["ts"], "any"), on="month", how="outer")
    mh.to_csv(tables / "hash_monthly.csv", index=False)
    S["hash_stability"] = {"through": str(cut_ts.date()), "fined_vehicles": yo_f_sum,
                           "all_records_with_hash": yo_a_sum, "finding": hash_finding(mh),
                           "breaks_used": breaks or []}

    # 1. repeat within 12 months, per stable window (one window = everything up to the cut unless breaks are given)
    edges = [None] + [pd.Timestamp(b) for b in (breaks or [])] + [None]
    windows = []
    for a, b in zip(edges[:-1], edges[1:]):
        sel = fines
        if a is not None:
            sel = sel[sel["ts"] >= a]
        if b is not None:
            sel = sel[sel["ts"] < b]
        win_last = cut_day if b is None else int(day_number([b - pd.Timedelta(seconds=1)])[0])
        windows.append((a, b, sel.reset_index(drop=True), win_last))
    vs_parts = []
    for a, b, sel, win_last in windows:
        v = vehicle_summary(sel, win_last)
        v["window"] = f"{a.date() if a is not None else 'start'}..{b.date() if b is not None else str(cut_ts.date())}"
        vs_parts.append(v)
    vs = pd.concat(vs_parts, ignore_index=True)
    rt = repeat_tables(vs)
    rt.to_csv(tables / "repeat_12m.csv", index=False)
    bm = vs[vs["in_base"]].assign(f1_month=pd.to_datetime(vs.loc[vs["in_base"], "f1_ts"]).dt.to_period("M").astype(str))
    bm.groupby("f1_month").agg(n_base=("rep12", "size"), share_repeat_12m=("rep12", "mean"),
                               share_repeat_ever=("rep_ever", "mean")).reset_index().to_csv(
        tables / "repeat_12m_by_f1_month.csv", index=False)
    ov = rt[rt["dimension"] == "overall"].iloc[0].to_dict()
    S["repeat_12m"] = {
        "definition": f"Among vehicles whose first fine (F1) is at least 365 days before {cut_ts.date()}, the end of "
                      "the last complete month (the base), the share with another fine on a later New York "
                      "calendar date within 365 days of F1's date. Fines after the cut are not used.",
        "change_from_spec_wording": "SPEC.md section 14 says 'at least 365 days before the file's last record'. "
                                    "The file's last months are not yet processed (issued fines fall from about "
                                    "160,000 a month to a few thousand), so a base set by the last record would "
                                    "give its last cohorts follow-up years that end in near-empty months. The base "
                                    "is set by the end of the last complete month instead (manager's instruction, "
                                    "2026-12-15); the literal version is reported as 'spec_literal'.",
        "cut": str(cut_ts.date()),
        "base_f1_through": day_to_date(cut_day - WINDOW_DAYS),
        "overall": ov,
        "by_first_fine_type": rt[rt["dimension"] == "first_fine_type"].to_dict("records"),
        "by_f1_year": rt[rt["dimension"] == "f1_year"].to_dict("records"),
        "by_era": rt[rt["dimension"] == "era"].to_dict("records"),
        "vehicles_with_tied_f1_time": int(vs["f1_tie"].sum()),
        "mta_figure": MTA_FIGURE,
        "mta_figure_note": "9% quoted in BRIEF.md; its source and definition were not opened in this project. "
                           "The dataset's own overview defines a recidivist as a vehicle with more than 2 "
                           "violations within a given period, which is a different measure.",
    }
    # SPEC wording taken literally: all fines, base set by the date of the file's last record
    v_lit = vehicle_summary(fines_all, last_day)
    rt_lit = repeat_tables(v_lit)
    rt_lit.to_csv(tables / "repeat_12m_spec_literal_last_record.csv", index=False)
    S["repeat_12m"]["spec_literal"] = {
        "last_record_date": day_to_date(last_day), "base_f1_through": day_to_date(last_day - WINDOW_DAYS),
        "overall": rt_lit[rt_lit["dimension"] == "overall"].iloc[0].to_dict(),
        "by_f1_year": rt_lit[rt_lit["dimension"] == "f1_year"].to_dict("records"),
        "by_era": rt_lit[rt_lit["dimension"] == "era"].to_dict("records")}
    S["repeat_ever"] = {
        "definition": "Share fined again on any later calendar date up to the cut, no time limit (context only; "
                      "longer follow-up for earlier F1).",
        "base_vehicles": share_row(vs[vs["in_base"]], "rep_ever"),
        "all_fined_vehicles": share_row(vs, "rep_ever")}

    # 2. fines per vehicle (fines up to the cut)
    fpv, conc = fines_per_vehicle(vs)
    fpv.to_csv(tables / "fines_per_vehicle.csv", index=False)
    fpy = fines_per_vehicle_by_year(fines)
    fpy.to_csv(tables / "fines_per_vehicle_by_year.csv", index=False)
    S["fines_per_vehicle"] = {"through": str(cut_ts.date()), "to_cut": conc, "bins": fpv.to_dict("records")}

    # 4. time to second fine and hazard
    tts, q = time_to_second(vs)
    tts.to_csv(tables / "time_to_second_fine.csv", index=False)
    hz_parts = []
    for (a, b, sel, win_last), v in zip(windows, vs_parts):
        h = hazard_table(v, win_last)
        h.insert(0, "window", v["window"].iloc[0] if len(v) else "")
        hz_parts.append(h)
    hz = pd.concat(hz_parts, ignore_index=True)
    hz.to_csv(tables / "hazard_second_fine.csv", index=False)
    hz_lit = hazard_table(v_lit, last_day)
    hz_lit.to_csv(tables / "hazard_second_fine_spec_literal_last_record.csv", index=False)
    base_mask = vs["in_base"].to_numpy()
    S["time_to_second_fine"] = {"among": "base vehicles with a repeat within 12 months", **q}
    S["hazard_second_fine"] = {
        "definition": "30-day months since F1's date (k=0: days 1-30); at risk = no later-date fine yet and the "
                      "whole month on or before the cut; all fined vehicles (cohorts weighted toward recent years).",
        "cumulative_repeat_by_day_360": float(hz_parts[-1].loc[hz_parts[-1]["month_since_f1"] == 11,
                                                              "cumulative_repeat"].iloc[0]),
        "cumulative_repeat_by_day_360_base_only": float(hazard_table(vs[base_mask], cut_day).loc[
            11, "cumulative_repeat"]),
        "cumulative_repeat_by_day_360_spec_literal": float(hz_lit.loc[11, "cumulative_repeat"]),
        "table": "tables/hazard_second_fine.csv"}

    # 5. same-day duplicates
    S["same_day"] = same_day_stats(fines, vs)

    # extra: repeat share by the route of the first fine (routes with 500+ base vehicles)
    fr = fines.groupby("veh", sort=False)["route"].first()
    b = vs[vs["in_base"]].merge(fr.rename("f1_route").astype(str), left_on="veh", right_index=True, how="left")
    byr = b.groupby("f1_route").agg(n_base=("rep12", "size"), share_repeat_12m=("rep12", "mean")).reset_index()
    byr[byr["n_base"] >= 500].sort_values("n_base", ascending=False).to_csv(
        tables / "repeat_12m_by_first_route.csv", index=False)

    # 6. fines per 1,000 bus-miles
    rmf = route_month_fines(df[df["issued"]])
    rmf.to_csv(tables / "fines_by_route_month_type.csv", index=False)
    speeds_path = ROOT / "data" / "speeds_route_month.csv.gz"
    treat_path = ROOT / "data" / "treatment.csv"
    if speeds_path.exists() and treat_path.exists():
        speeds = pd.read_csv(speeds_path, dtype=str)
        treat = pd.read_csv(treat_path, dtype=str)
        labels = route_label_table(df, set(treat["route"].astype(str).str.strip().str.upper()))
        labels.to_csv(tables / "route_labels.csv", index=False)
        rm, curve, info = per_mile_curves(rmf, speeds, treat, last_complete_month=lcm)
        rm.to_csv(tables / "fines_per_1000_miles_route_month.csv", index=False)
        curve.to_csv(tables / "fines_per_1000_miles_by_months_since_start.csv", index=False)
        info["fines_without_route_label"] = int((df["issued"] & (df["route"].astype(str).str.strip() == "")).sum())
        info["label_actions"] = labels[labels["action"] != "camera route"].to_dict("records")
        S["per_1000_bus_miles"] = {"computed": True, **info, "last_complete_month": lcm,
                                   "curve_table": "tables/fines_per_1000_miles_by_months_since_start.csv"}
    else:
        S["per_1000_bus_miles"] = {"computed": False,
                                   "reason": f"{speeds_path.relative_to(ROOT)} not present when this ran"}

    S["hazard_rows"] = hz_parts[-1].drop(columns="window").to_dict("records")
    if S["per_1000_bus_miles"].get("computed"):
        c = curve[curve["months_complete_only"] & (curve["type"] == "all_types")]
        rows = []
        for k in range(0, 37):
            r = {"k": k}
            for era in ("ABLE", "ACE"):
                x = c[(c["start_era"] == era) & (c["k"] == k)]
                if len(x):
                    x = x.iloc[0]
                    r[era] = f"{x['median']:.1f} ({x['p25']:.1f}-{x['p75']:.1f})"
                    r[f"{era}_n"] = int(x["routes"])
                else:
                    r[era], r[f"{era}_n"] = "", 0
            rows.append(r)
        S["per_mile_rows"] = rows
    S = jsonable(S)
    (RESULTS / "summary.json").write_text(json.dumps(S, indent=1))
    (RESULTS / "README.md").write_text(write_readme(S))
    return S


# ----------------------------------------------------------------------------------------------------- README


def hash_finding(mh: pd.DataFrame, first_year_months: int = 12) -> dict:
    """Look for a re-salt: after the file's first year, a month where nearly every fined vehicle is "new" and almost
    none was seen in the previous 12 months."""
    m = mh.sort_values("month").reset_index(drop=True)
    later = m.iloc[first_year_months:] if len(m) > first_year_months + 1 else m.iloc[1:]
    new = later["fined_share_new"]
    prev = later["fined_share_seen_prev12m"]
    d_new = new.diff()
    d_prev = prev.diff()
    out = {
        "months_checked": f"{later['month'].iloc[0]}..{later['month'].iloc[-1]}",
        "max_share_new": float(new.max()), "max_share_new_month": str(later.loc[new.idxmax(), "month"]),
        "min_share_seen_prev12m": float(prev.min()),
        "min_share_seen_prev12m_month": str(later.loc[prev.idxmin(), "month"]),
        "largest_monthly_rise_in_share_new": float(d_new.max()),
        "largest_monthly_rise_month": str(later.loc[d_new.idxmax(), "month"]),
        "largest_monthly_fall_in_share_seen_prev12m": float(-d_prev.min()),
        "largest_monthly_fall_month": str(later.loc[d_prev.idxmin(), "month"]),
    }
    out["resalt_suspected"] = bool(out["max_share_new"] > 0.95 or out["min_share_seen_prev12m"] < 0.05)
    if out["resalt_suspected"]:
        out["verdict"] = "The hash may have been re-salted: see section 3."
        out["text"] = (f"**A break is suspected**: after the file's first year, the share of a month's fined "
                       f"vehicles never fined before reaches {pct(out['max_share_new'])} ({out['max_share_new_month']}) "
                       f"and the share fined in the previous 12 months falls to {pct(out['min_share_seen_prev12m'])} "
                       f"({out['min_share_seen_prev12m_month']}).")
    else:
        out["verdict"] = "The hash looks stable over the whole file (no re-salt found)."
        out["text"] = (
            f"No sign of a re-salted hash. A re-salt would make nearly every fined vehicle look new in one month and "
            f"cut the share fined in the previous 12 months to about zero. Over {out['months_checked']} the share "
            f"\"new\" peaks at {pct(out['max_share_new'])} ({out['max_share_new_month']}) and the share fined in the "
            f"previous 12 months never falls below {pct(out['min_share_seen_prev12m'])} "
            f"({out['min_share_seen_prev12m_month']}). The largest one-month rise in the share new is "
            f"{100 * out['largest_monthly_rise_in_share_new']:.1f} points ({out['largest_monthly_rise_month']}); the "
            f"largest one-month fall in the share seen before is "
            f"{100 * out['largest_monthly_fall_in_share_seen_prev12m']:.1f} points ({out['largest_monthly_fall_month']}). "
            "Compare these months with the camera expansions, which bring in drivers who had never driven a camera "
            "route. The repeat measures therefore use one window, the whole file up to the cut.")
    return out


def pct(x, digits: int = 1) -> str:
    return "n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{100 * x:.{digits}f}%"


def write_readme(S: dict) -> str:
    d, r, f = S["data"], S["repeat_12m"], S["fines_per_vehicle"]["to_cut"]
    ov = r["overall"]
    lit = r["spec_literal"]
    lo = lit["overall"]
    hs = S["hash_stability"]
    hf = hs["finding"]
    tts, sd, hz = S["time_to_second_fine"], S["same_day"], S["hazard_second_fine"]
    pm = S["per_1000_bus_miles"]
    era = {g["group"].split()[0]: g for g in r["by_era"]}
    L = []
    w = L.append
    w("# Repeat offending in the bus-camera violation file (SPEC.md section 14)")
    w("")
    w(f"Generated {S['generated_utc']} by `PYTHONPATH=src python3 -m nbc.repeat compute` from data.ny.gov "
      f"`{d['dataset']}`. Every number here is \"seen on the data\"; the code that makes them is fixture-proven "
      "(`tests/test_repeat.py`). All numbers are in `summary.json`; tables are in `tables/`.")
    w("")
    w("## The answer in one paragraph")
    w("")
    above = ("above" if ov["ci95_lo"] > MTA_FIGURE else
             ("below" if ov["ci95_hi"] < MTA_FIGURE else "not distinguishable from"))
    w(f"Of the {ov['n_base']:,} vehicles whose first fine came at least a year before {r['cut']} (the end of the "
      f"last complete month), **{pct(ov['share_repeat_12m'])}** (95% interval {pct(ov['ci95_lo'])} to "
      f"{pct(ov['ci95_hi'])}) were fined again on a later day within 365 days. That is {above} the MTA's quoted "
      f"9%, whose definition and source this project has not seen, so the two may not measure the same thing. "
      + (f"By era of the first fine: ABLE era {pct(era['ABLE']['share_repeat_12m'])} "
         f"({era['ABLE']['n_base']:,} vehicles), ACE era {pct(era['ACE']['share_repeat_12m'])} "
         f"({era['ACE']['n_base']:,} vehicles). " if "ABLE" in era and "ACE" in era else "")
      + f"With no time limit, {pct(ov['share_repeat_ever'])} of the same vehicles were fined again at some point. "
      f"{pct(f['share_of_vehicles_with_2plus'])} of all fined vehicles have 2 or more fines, and they hold "
      f"{pct(f['share_of_fines_to_vehicles_with_2plus'])} of all fines; the top 1% of vehicles "
      f"({f['top_1pct_vehicles']:,} vehicles, {f['top_1pct_min_fines']}+ fines each) hold "
      f"{pct(f['top_1pct_share_of_fines'])}. {hf['verdict']}")
    w("")
    w("## Data used")
    w("")
    w(f"- {d['rows_used']:,} records ({d['rows_in_file_by_aggregate_query']:,} by the aggregate count), first record "
      f"{d['first_record'][:19]}, last record {d['last_record'][:19]}; {len(d['months_included'])} of "
      f"{d['months_in_file']} months pulled complete"
      + (f"; missing: {', '.join(d['months_missing'])}." if d["months_missing"] else "; none missing."))
    w(f"- {d['fines']:,} fines (status \"VIOLATION ISSUED\"); {d['fines_without_vehicle_hash']:,} of them have no "
      f"vehicle hash and are left out of the vehicle measures; {d['fines_after_cut']:,} fall after the cut "
      f"({d['cut']}) and are not used. {d['vehicles_fined_through_cut']:,} distinct vehicles fined up to the cut.")
    w("- Columns pulled: vehicle_id, first_occurrence, violation_type, violation_status, and a fifth, bus_route_id. "
      "SPEC.md section 2 names four columns; the route was added because the fines per 1,000 bus-miles (the last "
      "item of section 14) need each fine's route. It changes no repeat measure.")
    w(f"- Records enter the file only once processed, so the newest months are short. By issued fines per month the "
      f"last complete month is **{d['last_complete_month']}** (by all records: {d['last_complete_month_by_all_records']}); "
      "`tables/records_by_month.csv`, `tables/records_by_month_and_status.csv`, "
      "`tables/records_by_week_last_200_days.csv`.")
    for m in d["short_months_inside_cut"]:
        w(f"- **Short month inside the cut: {m['month']}** has {m['fines']:,} fines against a running median of "
          f"{m['rolling_median']:,.0f} ({m['records']:,} records, {pct(m['technical_issue_share'])} of them "
          f"\"TECHNICAL ISSUE/OTHER\" against {pct(d['technical_issue_share_median_month'])} in the median month)"
          + (f"; {m['days_below_25pct_of_usual']} days between {m['first_low_day']} and {m['last_low_day']} have "
             f"under a quarter of the usual {m['usual_daily_fines_90_days_before']:,.0f} fines a day"
             if m.get("days_below_25pct_of_usual") else "")
          + ". It is kept; vehicles whose 12 months include it had less chance of a recorded repeat "
          "(`tables/short_months_daily.csv`, `tables/records_by_month_and_status.csv`, "
          "`tables/repeat_12m_by_f1_month.csv`).")
    w("")
    w("## Definitions")
    w("")
    w("- **Fine**: a record with status \"VIOLATION ISSUED\". Exempt (bus, emergency, commercial under 20 minutes, "
      "other), technical-issue and driver/vehicle-info-missing records are not fines and are ignored.")
    w("- **F1**: a vehicle's first fine in the file. Its calendar date is the date part of first_occurrence, which "
      "the file gives in New York local time.")
    w("- **Repeat within 12 months**: another fine on a later calendar date, 1 to 365 days after F1's date. A second "
      "fine on F1's own date does not count; a fine on day 366 does not count.")
    w(f"- **Base**: vehicles whose F1 date is at least 365 days before {r['cut']}, i.e. F1 on or before "
      f"{r['base_f1_through']}, so every base vehicle's full year lies inside complete months (the right-censoring "
      "rule). Fines after the cut are not used anywhere in sections 1-5.")
    w("- **ABLE era**: F1 before 2024-06-20 (bus-lane cameras on 21 routes); **ACE era**: F1 from 2024-06-20.")
    w("")
    w("### Change from SPEC wording")
    w("")
    w(f"SPEC.md section 14 sets the base by \"the file's last record\" ({lit['last_record_date']}). Taken literally "
      f"that is unworkable here: the file's last months are not yet processed, so base vehicles with F1 up to "
      f"{lit['base_f1_through']} would have follow-up years ending in near-empty months. The base and follow-up are "
      f"cut at the end of the last complete month instead (on the manager's instruction of 2026-12-15). The literal "
      f"version gives {pct(lo['share_repeat_12m'])} of {lo['n_base']:,} ({pct(lo['ci95_lo'])} to "
      f"{pct(lo['ci95_hi'])}), against {pct(ov['share_repeat_12m'])} of {ov['n_base']:,} with the cut "
      "(`tables/repeat_12m_spec_literal_last_record.csv`).")
    w("")
    w("## 1. Fined again within 12 months")
    w("")
    w("| group | base vehicles | fined again within 12 months | 95% interval | fined again ever (to the cut) |")
    w("|---|---:|---:|---:|---:|")
    for key in ("by_first_fine_type", "by_f1_year", "by_era"):
        for g in r[key]:
            w(f"| {key.replace('by_', '').replace('_', ' ')}: {g['group']} | {g['n_base']:,} | "
              f"{pct(g['share_repeat_12m'])} | {pct(g['ci95_lo'])} to {pct(g['ci95_hi'])} | "
              f"{pct(g['share_repeat_ever'])} |")
    w(f"| **all** | **{ov['n_base']:,}** | **{pct(ov['share_repeat_12m'])}** | {pct(ov['ci95_lo'])} to "
      f"{pct(ov['ci95_hi'])} | {pct(ov['share_repeat_ever'])} |")
    w("")
    w(f"F1 year 2019 covers 7 October to 31 December only; F1 year {r['base_f1_through'][:4]} covers F1 up to "
      f"{r['base_f1_through']} (the base rule); by F1 month: `tables/repeat_12m_by_f1_month.csv`. By the route of "
      "the first fine (routes with 500+ base vehicles): `tables/repeat_12m_by_first_route.csv`.")
    w("")
    w(f"Counting a second fine on the same day as a repeat would give {pct(ov['share_12m_if_same_day_counted'])}. "
      f"The hazard table (section 4), which uses every fined vehicle, gives a cumulative "
      f"{pct(hz['cumulative_repeat_by_day_360'])} by day 360 ({pct(hz['cumulative_repeat_by_day_360_base_only'])} "
      "on the base vehicles alone; all fined vehicles lean toward the ACE years, when more cameras ran).")
    w("")
    w(f"Context, not the SPEC measure: the dataset's own overview calls a vehicle a recidivist if it has \"more "
      f"than 2 violations within a given time period\". The share of base vehicles with 3 or more fines within 365 "
      f"days of F1 (F1 included) is {pct(ov['share_3plus_fines_within_12m'])}; with 3 or more distinct fine dates, "
      f"{pct(ov['share_3plus_fine_days_within_12m'])}. Among all vehicles fined up to the cut, "
      f"{pct(S['repeat_ever']['all_fined_vehicles']['share'])} were fined again on a later day.")
    w("")
    w(f"## 2. Fines per vehicle (all vehicles fined up to {S['fines_per_vehicle']['through']})")
    w("")
    w("| fines per vehicle | vehicles | share of vehicles | share of fines |")
    w("|---|---:|---:|---:|")
    for b in S["fines_per_vehicle"]["bins"]:
        w(f"| {b['fines_per_vehicle']} | {b['vehicles']:,} | {pct(b['share_of_vehicles'])} | {pct(b['share_of_fines'])} |")
    w("")
    w(f"Vehicles with 2+ fines get {pct(f['share_of_fines_to_vehicles_with_2plus'])} of all fines; with 5+, "
      f"{pct(f['share_of_fines_to_vehicles_with_5plus'])}. Top 1% of vehicles: {pct(f['top_1pct_share_of_fines'])} "
      f"of fines; top 10%: {pct(f['top_10pct_share_of_fines'])}. Most fines on one vehicle: "
      f"{f['max_fines_one_vehicle']}. These counts mix vehicles first fined in 2019 with vehicles first fined last "
      "month; `tables/fines_per_vehicle_by_year.csv` gives the same within each calendar year.")
    w("")
    w("## 3. Is the hash stable?")
    w("")
    w(f"Share of fined vehicles fined in more than one calendar year: "
      f"{pct(hs['fined_vehicles']['share_seen_in_more_than_one_year'])}; counting every record with a hash, "
      f"{pct(hs['all_records_with_hash']['share_seen_in_more_than_one_year'])}. Year pairs: "
      "`tables/hash_year_pairs_fines.csv`; month by month: `tables/hash_monthly.csv`.")
    w("")
    w(hf["text"])
    if hs.get("breaks_used"):
        w(f"Repeat measures are computed within the stable windows split at {', '.join(hs['breaks_used'])}.")
    w("")
    w("## 4. Time to the second fine")
    w("")
    w(f"Among the {tts['n']:,} base vehicles fined again within 12 months, the second fine (first fine on a later "
      f"date) came after a median of {tts['p50']:.0f} days (quartiles {tts['p25']:.0f} and {tts['p75']:.0f}; "
      f"10th and 90th percentiles {tts['p10']:.0f} and {tts['p90']:.0f}); {pct(tts['share_within_7_days'])} within "
      f"a week and {pct(tts['share_within_30_days'])} within 30 days. Distribution: `tables/time_to_second_fine.csv`.")
    w("")
    w("Monthly hazard of a second fine (30-day months since F1's date; at risk = not yet fined again and the whole "
      "month on or before the cut; all fined vehicles), `tables/hazard_second_fine.csv`:")
    w("")
    w("| month since F1 | days | at risk | second fines | hazard | cumulative |")
    w("|---:|---|---:|---:|---:|---:|")
    for h in S["hazard_rows"]:
        w(f"| {h['month_since_f1']} | {h['days_from']}-{h['days_to']} | {h['at_risk']:,} | {h['second_fines']:,} | "
          f"{pct(h['hazard'], 2)} | {pct(h['cumulative_repeat'])} |")
    w("")
    w("## 5. Same-day duplicates")
    w("")
    w(f"{sd['vehicles_with_2plus_fines_on_some_day']:,} fined vehicles ({pct(sd['share_of_fined_vehicles'])}) "
      f"have 2 or more fines on the same calendar day at least once; {sd['fines_that_are_2nd_or_later_on_their_day']:,} "
      f"fines ({pct(sd['share_of_all_fines'])} of all fines) are a second or later fine on a vehicle's day. These "
      f"are not repeats. Among base vehicles, {pct(sd['share_of_base_vehicles_with_2plus_fines_on_f1_day'])} got 2+ "
      "fines on the day of their first fine.")
    w("")
    w("## 6. Fines per 1,000 bus-miles by month since a route's camera start")
    w("")
    if pm.get("computed"):
        w(f"Fines (all issued records, with or without a hash) by the record's route, divided by the route-month's "
          f"mileage from `cudb-vcni` (`data/speeds_route_month.csv.gz`, summed over weekday and weekend and over Peak "
          f"and Off-Peak). Camera start = month of the route's earliest implementation date in `data/treatment.csv`; "
          f"ABLE-start and ACE-start routes are kept apart. {pm['camera_routes_with_mileage']} of "
          f"{pm['camera_routes']} camera routes have mileage"
          + (f" (none for {', '.join(pm['camera_routes_without_mileage'])})" if pm["camera_routes_without_mileage"] else "")
          + ". `M14+` gets the mileage of `M14A+` and `M14D+`.")
        w("")
        w("Route labels that are not simply a camera route (all in `tables/route_labels.csv`):")
        w("")
        w("| label | fines | handling |")
        w("|---|---:|---|")
        for a in pm["label_actions"]:
            w(f"| `{a['label'] or '(empty)'}` | {a['fines']:,} | {a['action']} |")
        w("")
        shorts = [m["month"] for m in d["short_months_inside_cut"]]
        if shorts:
            w(f"Calendar months with few fines ({', '.join(shorts)}; see \"Data used\") pull down every route that "
              "is running in them, so a dip at one month-since-start shared by routes that started together (for "
              "example the ACE routes of September 2024 in April 2026) comes from the file, not from drivers.")
            w("")
        w(f"Route-months after {pm['last_complete_month']} are short (processing lag); the curve is given with them "
          "(`months_complete_only = False`) and without them (`True`, the one to read and the one below).")
        w("")
        w("Median (interquartile range) across routes, all fine types:")
        w("")
        w("| months since start | ABLE-start routes | n | ACE-start routes | n |")
        w("|---:|---|---:|---|---:|")
        for row in S["per_mile_rows"]:
            w(f"| {row['k']} | {row['ABLE']} | {row['ABLE_n']} | {row['ACE']} | {row['ACE_n']} |")
        w("")
        w("By type: `tables/fines_per_1000_miles_by_months_since_start.csv`; every route-month: "
          "`tables/fines_per_1000_miles_route_month.csv`. ABLE routes fine only bus-lane blocking until ACE adds "
          "double parking and bus stops on them from 2024-06-20, so their later months mix programmes.")
    else:
        w(f"Not computed: {pm['reason']}.")
    w("")
    w("## Caveats")
    w("")
    w("- **Hashed ids.** A hash stands for a licence plate, not a car or a driver. A car that changes plates looks "
      "like a new vehicle; a hash of the plate number alone would merge cars from different states with the same "
      "number (the overview does not say whether the state is hashed with the plate). Neither can be checked.")
    w("- **Only fines count.** Exempt, technical-issue and info-missing records are excluded, so a vehicle caught "
      "twice but fined once is not a repeat, and vehicles that cannot be identified (ghost or temporary plates) are "
      "never in the base at all.")
    w("- **Caught again, not offended again.** The measure is being fined again by a bus camera. Camera coverage "
      "grew from 1 route in 2019 to about 100 in 2026, so a driver's chance of being caught again grew too; the "
      "ACE-era share is not directly comparable with the ABLE-era share.")
    w(f"- **Right-censoring** is handled by the 365-day base rule, with the file cut at {r['cut']} because the "
      "newest months are not yet processed (see \"Change from SPEC wording\").")
    w("- **Left edge.** The file starts 2019-10-07, the first ABLE day, so F1 is the first camera fine on record.")
    w("- **The MTA's 9%** is quoted in BRIEF.md from search summaries; its source, definition (window, base, "
      "whether same-day fines count) and date were not seen by this project. It was not verified at source.")
    return "\n".join(L) + "\n"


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
