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
# cudb-vcni splits the M14 SBS into its two branches; the violation file and ki2b-sg5y call it M14+.
SPEEDS_ROUTE_ALIASES = {"M14A+": "M14+", "M14D+": "M14+"}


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


def get_with_retries(params: dict, retries: int = 2, pause_s: float | None = None) -> str:
    """Retry a timed-out or dropped request at most `retries` times, with a pause; 429/403 are never retried."""
    import requests

    pause_s = RETRY_PAUSE_S if pause_s is None else pause_s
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
    """Fines with a vehicle hash, sorted by vehicle, time, type (the type code breaks exact-time ties)."""
    f = df.loc[df["issued"] & (df["veh"] >= 0), ["veh", "ts", "vtype", "route"]]
    return f.sort_values(["veh", "ts", "vtype"], kind="stable").reset_index(drop=True)


def vehicle_summary(fines: pd.DataFrame, last_day: int, window: int = WINDOW_DAYS) -> pd.DataFrame:
    """One row per fined vehicle. `fines` as from fines_of (sorted by veh, ts). `last_day` = date of the last record.

    Columns: veh, n_fines, n_days (distinct fine dates), d1 (day number of F1), f1_ts, f1_type, gap2 (days from
    F1's date to the first fine on a later date; NaN if none), rep12 (1 <= gap2 <= window), rep_ever, in_base
    (last_day - d1 >= window), same_day_dup (2+ fines on some date), f1_day_dup (2+ fines on F1's date),
    rep12_incl_same_day (another fine, same day allowed, within window days), f1_tie (2+ fines at F1's exact time).
    """
    veh = fines["veh"].to_numpy()
    if len(veh) == 0:
        return pd.DataFrame(columns=["veh", "n_fines", "n_days", "d1", "f1_ts", "f1_type", "gap2", "rep12",
                                     "rep_ever", "in_base", "same_day_dup", "f1_day_dup", "rep12_incl_same_day",
                                     "f1_tie"])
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
    within_incl = np.bincount(grp, weights=(diff <= window), minlength=len(starts)) >= 2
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
            rows.append({"dimension": dim, "group": str(g), "n_base": r12["n"], "n_repeat_12m": r12["k"],
                         "share_repeat_12m": r12["share"], "ci95_lo": r12["ci95_lo"], "ci95_hi": r12["ci95_hi"],
                         "n_repeat_ever": ever["k"], "share_repeat_ever": ever["share"],
                         "share_12m_if_same_day_counted": same["share"]})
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
        # 'BX28-38' style: second part without a borough prefix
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
        parts = split_route_label(str(label))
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
    info = {"camera_routes": int(first["route"].nunique()),
            "camera_routes_with_mileage": int(rm["route_id"].nunique()),
            "camera_routes_without_mileage": sorted(set(first["route"]) - set(rm["route_id"])),
            "fines_on_route_labels_without_mileage": float(unmatched_fines["fines"].sum()),
            "fines_total": float(rm_fines["fines"].sum())}
    return rm.drop(columns=["route"]), curve, info


# ----------------------------------------------------------------------------------------------------- driver


def last_complete_month_from_counts(counts: dict[str, int], drop: float = 0.6) -> str:
    """The last month before the first month whose row count is below `drop` times the median of the 6 before it."""
    months = sorted(counts)
    for i in range(6, len(months)):
        med = float(np.median([counts[m] for m in months[i - 6:i]]))
        if counts[months[i]] < drop * med:
            return months[i - 1]
    return months[-1]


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


def compute_all(breaks: list[str] | None = None) -> dict:
    """Everything in SPEC.md section 14 (and the manager's items 1-6), written to results/repeat/."""
    df, qa = load_compact()
    tables = RESULTS / "tables"
    tables.mkdir(parents=True, exist_ok=True)
    counts = month_counts()
    last_ts = df["ts"].max()
    last_day = int(day_number([last_ts])[0])
    lcm = last_complete_month_from_counts(counts)
    lcm_last_day = int(day_number([pd.Period(lcm, "M").end_time.normalize()])[0])
    fines = fines_of(df)
    S: dict = {"generated_utc": utc_now(), "spec": "SPEC.md section 14 (v0, committed before these numbers)"}
    status_counts = df["status"].value_counts().to_dict()
    S["data"] = {
        "dataset": DATASET, "columns_pulled": COLUMNS,
        "fifth_column_note": "bus_route_id was pulled in addition to the four columns named in SPEC.md section 2, "
                             "for the per-route counts and fines per 1,000 bus-miles (section 14, last item).",
        "months_in_file": len(counts), "months_included": qa["months_included"], "months_missing": qa["months_missing"],
        "rows_in_file_by_aggregate_query": int(sum(counts.values())), "rows_used": int(len(df)),
        "first_record": str(df["ts"].min()), "last_record": str(last_ts),
        "status_counts": {str(k): int(v) for k, v in status_counts.items()},
        "fines": int(df["issued"].sum()), "fines_without_vehicle_hash": int((df["issued"] & (df["veh"] < 0)).sum()),
        "vehicles_fined": int(fines["veh"].nunique()),
        "vehicles_any_record": int(df.loc[df["veh"] >= 0, "veh"].nunique()),
        "hash_not_64_hex_rows": int(sum(q["vehicle_not_64hex"] for q in qa["per_month"])),
        "last_complete_month": lcm,
        "last_complete_month_rule": "last month before the first month with fewer than 60% of the median rows of "
                                    "the 6 months before it (records are added only once processed)",
    }
    records_table(df).to_csv(tables / "records_by_month.csv", index=False)
    tail = df.loc[df["ts"] >= last_ts - pd.Timedelta(days=150)]
    tail.groupby(tail["ts"].dt.to_period("W-SUN").astype(str)).agg(
        records=("issued", "size"), fines=("issued", "sum")).to_csv(tables / "records_by_week_last_150_days.csv")

    # 3. hash stability (computed first: it decides whether the repeat measures need stable windows)
    yo_f, yo_f_sum = year_overlap(fines["veh"].to_numpy(), fines["ts"].dt.year.to_numpy())
    anyrec = df[df["veh"] >= 0]
    yo_a, yo_a_sum = year_overlap(anyrec["veh"].to_numpy(), anyrec["ts"].dt.year.to_numpy())
    yo_f.to_csv(tables / "hash_year_pairs_fines.csv", index=False)
    yo_a.to_csv(tables / "hash_year_pairs_all_records.csv", index=False)
    mh = monthly_hash_check(fines["veh"].to_numpy(), fines["ts"], "fined").merge(
        monthly_hash_check(anyrec["veh"].to_numpy(), anyrec["ts"], "any"), on="month", how="outer")
    mh.to_csv(tables / "hash_monthly.csv", index=False)
    S["hash_stability"] = {"fined_vehicles": yo_f_sum, "all_records_with_hash": yo_a_sum,
                           "breaks_used": breaks or []}

    # 1. repeat within 12 months, per stable window (one window = the whole file unless breaks are given)
    edges = [None] + [pd.Timestamp(b) for b in (breaks or [])] + [None]
    windows = []
    for a, b in zip(edges[:-1], edges[1:]):
        sel = fines
        if a is not None:
            sel = sel[sel["ts"] >= a]
        if b is not None:
            sel = sel[sel["ts"] < b]
        win_last = last_day if b is None else int(day_number([b - pd.Timedelta(seconds=1)])[0])
        windows.append((a, b, sel.reset_index(drop=True), win_last))
    vs_parts = []
    for a, b, sel, win_last in windows:
        v = vehicle_summary(sel, win_last)
        v["window"] = f"{a.date() if a is not None else 'start'}..{b.date() if b is not None else 'end'}"
        vs_parts.append(v)
    vs = pd.concat(vs_parts, ignore_index=True)
    rt = repeat_tables(vs)
    rt.to_csv(tables / "repeat_12m.csv", index=False)
    ov = rt[rt["dimension"] == "overall"].iloc[0].to_dict()
    S["repeat_12m"] = {
        "definition": "Among vehicles whose first fine (F1) is at least 365 days before the file's last record "
                      "(the base), the share with another fine on a later New York calendar date within 365 days "
                      "of F1's date.",
        "last_record_date": day_to_date(last_day),
        "base_f1_through": day_to_date(last_day - WINDOW_DAYS),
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
    # sensitivity: base and follow-up cut at the last complete month (processing lag at the end of the file)
    sens_rows = []
    sel = fines[fines["ts"] <= pd.Period(lcm, "M").end_time]
    v_l = vehicle_summary(sel.reset_index(drop=True), lcm_last_day)
    rt_l = repeat_tables(v_l)
    for _, r in rt_l.iterrows():
        sens_rows.append({"variant": f"file cut at end of {lcm} (last complete month)", **r.to_dict()})
    pd.DataFrame(sens_rows).to_csv(tables / "repeat_12m_sensitivity_cut_at_last_complete_month.csv", index=False)
    S["repeat_12m"]["sensitivity_cut_at_last_complete_month"] = {
        "cut": lcm, "base_f1_through": day_to_date(lcm_last_day - WINDOW_DAYS),
        "overall": rt_l[rt_l["dimension"] == "overall"].iloc[0].to_dict(),
        "by_f1_year": rt_l[rt_l["dimension"] == "f1_year"].to_dict("records"),
        "by_era": rt_l[rt_l["dimension"] == "era"].to_dict("records")}
    S["repeat_ever"] = {
        "definition": "Share fined again on any later calendar date, no time limit (context only; longer "
                      "follow-up for earlier F1).",
        "base_vehicles": share_row(vs[vs["in_base"]], "rep_ever"),
        "all_fined_vehicles": share_row(vs, "rep_ever")}

    # 2. fines per vehicle
    fpv, conc = fines_per_vehicle(vs)
    fpv.to_csv(tables / "fines_per_vehicle.csv", index=False)
    fpy = fines_per_vehicle_by_year(fines)
    fpy.to_csv(tables / "fines_per_vehicle_by_year.csv", index=False)
    S["fines_per_vehicle"] = {"whole_file": conc, "bins": fpv.to_dict("records")}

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
    hz_l = hazard_table(v_l, lcm_last_day)
    hz_l.to_csv(tables / "hazard_second_fine_cut_at_last_complete_month.csv", index=False)
    S["time_to_second_fine"] = {"among": "base vehicles with a repeat within 12 months", **q}
    S["hazard_second_fine"] = {
        "definition": "30-day months since F1's date (k=0: days 1-30); at risk = no later-date fine yet and the "
                      "whole month inside the file; all fined vehicles.",
        "cumulative_repeat_by_day_360": float(hz_parts[-1].loc[hz_parts[-1]["month_since_f1"] == 11,
                                                              "cumulative_repeat"].iloc[0]),
        "cumulative_repeat_by_day_360_cut_at_last_complete_month": float(
            hz_l.loc[hz_l["month_since_f1"] == 11, "cumulative_repeat"].iloc[0]),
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
        rm, curve, info = per_mile_curves(rmf, speeds, treat, last_complete_month=lcm)
        rm.to_csv(tables / "fines_per_1000_miles_route_month.csv", index=False)
        curve.to_csv(tables / "fines_per_1000_miles_by_months_since_start.csv", index=False)
        S["per_1000_bus_miles"] = {"computed": True, **info, "last_complete_month": lcm,
                                   "curve_table": "tables/fines_per_1000_miles_by_months_since_start.csv"}
    else:
        S["per_1000_bus_miles"] = {"computed": False,
                                   "reason": f"{speeds_path.relative_to(ROOT)} not present when this ran"}

    (RESULTS / "summary.json").write_text(json.dumps(jsonable(S), indent=1))
    return S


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
