"""Build the study panel, routes and event tables from `data/`, and run the event studies of SPEC.md.

The manager owns this module. The estimator itself is in `nbc.estimator`; the data pulls in `nbc.fetch`.
Every choice here follows SPEC.md; a [D] choice is a parameter in `Config` so the design sample can settle it and
the frozen values are recorded in `results/<run>/config.json`.
"""
from __future__ import annotations

import dataclasses
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
RESULTS = ROOT / "results"

ACE_TYPES = ("MOBILE DOUBLE PARKED", "MOBILE BUS STOP")
ABLE_TYPES = ("MOBILE BUS LANE",)
EXPRESS_PREFIXES = ("X", "BM", "BXM", "QM", "SIM")

DESIGN = ["M15+", "B44+", "M14+", "B46+", "M23+", "M34+", "M86+", "Q44+", "S79+", "BX12+"]
SET_A = ["BX41+", "Q43", "BX19", "B62", "B42", "B25", "BX35", "BX36", "Q58", "B26", "Q54"]
SET_B = ["B35", "B41", "BX28", "BX38", "M101", "S46", "B82+", "BX6+", "M60+", "M79+", "Q5", "Q53+", "Q69"]
CONGESTION_PRICING = pd.Timestamp("2025-01-01")
# ki2b-sg5y names the 14th Street SBS "M14+"; the speed file reports its two branches separately.
ROUTE_ALIASES = {"M14A+": "M14+", "M14D+": "M14+"}


@dataclasses.dataclass
class Config:
    """[D] choices of SPEC.md, with their v0 defaults."""

    weekday_day_type: str = "1"
    detect_threshold: int = 50  # ISSUED records (warnings or fines) in an earlier month that move s earlier
    warning_days: int = 60  # f = month(implementation_date + warning_days)
    cbd_share_threshold: float = 0.05
    # Design decision (2026-12-15): weekday mileage in cudb-vcni swings +-20% month to month on unchanged routes
    # (M15+ 2019: 45k-58k), so mileage tests flag service and data swings, not path changes. v0 used 0.10 / 0.25;
    # None = split every route a redesign lists at its date, and no generic jump rule (robustness R12 re-runs 0.25).
    redesign_mileage_threshold: float | None = None
    jump_threshold: float | None = None
    covid_drop: bool = False
    min_controls: int = 3
    e_min: int = -24
    e_max: int = 24
    n_boot: int = 1999
    seed: int = 20261215
    pre_window: tuple = (-12, -4)
    post_window: tuple = (0, 11)
    first_fine_overrides: dict = dataclasses.field(default_factory=dict)  # (route, program) -> 'YYYY-MM-DD'


def month(x) -> pd.Timestamp:
    return pd.Timestamp(x).to_period("M").to_timestamp()


def months_between(a: pd.Timestamp, b: pd.Timestamp) -> int:
    return (b.year - a.year) * 12 + (b.month - a.month)


def add_months(m: pd.Timestamp, k: int) -> pd.Timestamp:
    return (m.to_period("M") + k).to_timestamp()


def is_express(route: str) -> bool:
    r = route.upper()
    return any(r.startswith(p) for p in EXPRESS_PREFIXES)


def route_root(route: str) -> str:
    """M15+ -> M15, M14A -> M14, BX12 -> BX12 (number root used to find locals beside SBS routes)."""
    m = re.match(r"^([A-Z]+\d+)", route.upper())
    return m.group(1) if m else route.upper()


# ---------------------------------------------------------------------------------------------------- loading

def load_treatment() -> pd.DataFrame:
    t = pd.read_csv(DATA / "treatment.csv", dtype=str)
    t["implementation_date"] = pd.to_datetime(t["implementation_date"])
    return t


def load_speeds(cfg: Config) -> pd.DataFrame:
    """Weekday route-month speeds: y (all periods), y_peak, y_offpeak, mileage; one row per route-month."""
    s = pd.read_csv(DATA / "speeds_route_month.csv.gz", dtype={"day_type": str, "route_id": str})
    s = s[s["day_type"].astype(str) == cfg.weekday_day_type].copy()
    s["month"] = pd.to_datetime(s["month"])
    s["route_id"] = s["route_id"].replace(ROUTE_ALIASES)
    agg = s.groupby(["route_id", "month"], as_index=False).agg(
        mileage=("total_mileage", "sum"), time=("total_operating_time", "sum"), borough=("borough", "first")
    )
    agg["y"] = np.log(agg["mileage"] / agg["time"])
    for period, col in (("Peak", "y_peak"), ("Off-Peak", "y_offpeak")):
        p = s[s["period"] == period].groupby(["route_id", "month"], as_index=False).agg(
            m=("total_mileage", "sum"), t=("total_operating_time", "sum")
        )
        p[col] = np.log(p["m"] / p["t"])
        agg = agg.merge(p[["route_id", "month", col]], on=["route_id", "month"], how="left")
    agg = agg.rename(columns={"route_id": "route"})
    agg.loc[~np.isfinite(agg["y"]), "y"] = np.nan
    return agg


def load_hourly(bands=("h01_04",)) -> pd.DataFrame:
    """Weekday route-month log speed for the given hour bands (summed across CBD relation)."""
    h = pd.read_csv(DATA / "hourly_route_month.csv.gz", dtype={"route_id": str})
    h["month"] = pd.to_datetime(h["month"])
    h = h[h["band"].isin(bands)]
    h["route_id"] = h["route_id"].replace(ROUTE_ALIASES)
    g = h.groupby(["route_id", "month"], as_index=False).agg(m=("sum_mileage", "sum"), t=("sum_time", "sum"))
    g = g[(g["m"] > 0) & (g["t"] > 0)]
    g["y"] = np.log(g["m"] / g["t"])
    return g.rename(columns={"route_id": "route"})[["route", "month", "y"]]


def load_violation_months() -> pd.DataFrame:
    v = pd.read_csv(DATA / "violation_counts_route_month.csv", dtype={"bus_route_id": str})
    v["month"] = pd.to_datetime(v["month"]).dt.to_period("M").dt.to_timestamp()
    if "count" not in v.columns and "n" in v.columns:
        v = v.rename(columns={"n": "count"})
    return v


# ---------------------------------------------------------------------------------------------------- events

def camera_starts(cfg: Config, treatment: pd.DataFrame | None = None, viol: pd.DataFrame | None = None) -> pd.DataFrame:
    """One row per (route, program): impl date, s (camera start month), f (first-fine month), b = s - 1."""
    t = load_treatment() if treatment is None else treatment
    v = load_violation_months() if viol is None else viol
    rows = []
    for _, r in t.iterrows():
        impl = r["implementation_date"]
        s = month(impl)
        types = ABLE_TYPES if r["program"] == "ABLE" else ACE_TYPES
        vr = v[(v["bus_route_id"] == r["route"]) & (v["violation_type"].isin(types))
               & (v["violation_status"] == "VIOLATION ISSUED")]
        bym = vr.groupby("month")["count"].sum()
        earlier = bym[(bym.index < s) & (bym >= cfg.detect_threshold)]
        # for ABLE on a route, only records before any ACE start are relevant; for ACE, ACE types only
        s_detect = earlier.index.min() if len(earlier) else pd.NaT
        s_used = min(s, s_detect) if pd.notna(s_detect) else s
        key = f"{r['route']}|{r['program']}"
        if key in cfg.first_fine_overrides:
            f = month(cfg.first_fine_overrides[key])
        else:
            f = month(impl + pd.Timedelta(days=cfg.warning_days))
        rows.append(dict(route=r["route"], program=r["program"], implementation_date=impl.date().isoformat(),
                         s_impl=s, s_detect=s_detect, s=s_used, f=f, b=add_months(s_used, -1)))
    return pd.DataFrame(rows)


def build_routes(speeds: pd.DataFrame, starts: pd.DataFrame) -> pd.DataFrame:
    first = starts.groupby("route")["s"].min()
    b = speeds.groupby("route")["borough"].agg(lambda x: x.mode().iloc[0])
    routes = pd.DataFrame({"route": b.index, "borough": b.values})
    routes["first_camera_month"] = routes["route"].map(first)
    routes["eventually_treated"] = routes["first_camera_month"].notna()
    camera_roots = {route_root(r) for r in starts["route"]}
    routes["express"] = routes["route"].map(is_express)
    routes["same_root_as_camera"] = routes.apply(
        lambda r: (not r["eventually_treated"]) and route_root(r["route"]) in camera_roots, axis=1)
    routes["eligible_control"] = ~routes["express"] & ~routes["same_root_as_camera"]
    return routes


def build_events(starts: pd.DataFrame, which: str, placebo_shift: int = 0, date_at: str = "f") -> pd.DataFrame:
    """Event table for a sample: design | A | B | AB | addon | H. placebo_shift moves b, s, f earlier."""
    st = starts.copy()
    able = st[st["program"] == "ABLE"].set_index("route")
    ace = st[st["program"] == "ACE"].set_index("route")
    rows = []

    def add(route, prog, label):
        r = st[(st["route"] == route) & (st["program"] == prog)].iloc[0]
        censor = pd.NaT
        if prog == "ABLE" and route in ace.index:
            censor = ace.loc[route, "s"]
        f = r["f"] if date_at == "f" else r["s"]
        b, s = r["b"], r["s"]
        if placebo_shift:
            censor = s if pd.isna(censor) else min(censor, s)
            b, s, f = (add_months(x, -placebo_shift) for x in (b, s, f))
        rows.append(dict(event_id=f"{route}|{prog}", route=route, program=prog, set=label,
                         ref_month=b, camera_month=s, event_month=f, censor_from=censor))

    if which in ("design",):
        for r in DESIGN:
            add(r, "ABLE", "design")
    if which in ("A", "AB"):
        for r in SET_A:
            add(r, "ABLE", "A")
    if which in ("B", "AB"):
        for r in SET_B:
            add(r, "ACE", "B")
    if which == "addon":
        for r in ace.index:
            if r in able.index:
                add(r, "ACE", "addon")
    if which == "H":
        for r, row in ace.iterrows():
            if r in able.index or row["s_impl"] < pd.Timestamp("2025-01-01"):
                continue
            if is_express(r):
                continue
            add(r, "ACE", "H")
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------------------------------- panel

def split_segments(panel: pd.DataFrame, routes: pd.DataFrame, cfg: Config, redesigns: list[dict]) -> pd.DataFrame:
    """Add `segment` and update `usable`: redesign splits and route-specific mileage jumps (SPEC section 7)."""
    p = panel.sort_values(["route", "month"]).copy()
    p["segment"] = 0
    lm = p.pivot(index="month", columns="route", values="mileage")
    lm = np.log(lm.where(lm > 0))
    borough = routes.set_index("route")["borough"]
    drop = set()
    cuts: dict[str, list[pd.Timestamp]] = {}
    # 1. redesigns
    for rd in redesigns:
        m0 = month(rd["date"])
        for route in rd["routes"]:
            if route not in lm.columns:
                continue
            x = lm[route]
            before = x[(x.index >= add_months(m0, -3)) & (x.index < m0)].mean()
            after = x[(x.index > m0) & (x.index <= add_months(m0, 3))].mean()
            drop.add((route, m0))
            if cfg.redesign_mileage_threshold is None:
                cuts.setdefault(route, []).append(m0)
            elif np.isfinite(before) and np.isfinite(after) and abs(after - before) > np.log1p(cfg.redesign_mileage_threshold):
                cuts.setdefault(route, []).append(m0)
    # 2. route-specific jumps relative to the borough
    months = lm.index
    roll_b = lm.rolling(3, min_periods=3).median().shift(1)  # t-3..t-1
    roll_a = lm[::-1].rolling(3, min_periods=3).median()[::-1].shift(-1)  # t+1..t+3
    jump = roll_a - roll_b
    for b_name in (borough.unique() if cfg.jump_threshold is not None else []):
        cols = [c for c in jump.columns if borough.get(c) == b_name]
        if not cols:
            continue
        bj = jump[cols].median(axis=1)
        rel = jump[cols].sub(bj, axis=0)
        for route in cols:
            r = rel[route].abs()
            flagged = r > np.log1p(cfg.jump_threshold)
            if not flagged.any():
                continue
            # one cut per run of consecutive flagged months, at the largest jump
            run = []
            for mth, fl in flagged.items():
                if fl:
                    run.append(mth)
                elif run:
                    cuts.setdefault(route, []).append(r.loc[run].idxmax())
                    run = []
            if run:
                cuts.setdefault(route, []).append(r.loc[run].idxmax())
    for route, cl in cuts.items():
        for m0 in cl:
            drop.add((route, m0))
            mask = (p["route"] == route) & (p["month"] > m0)
            p.loc[mask, "segment"] += 1
    if drop:
        key = pd.MultiIndex.from_frame(p[["route", "month"]])
        p.loc[key.isin(list(drop)), "usable"] = False
    p.attrs["cuts"] = {r: [m.date().isoformat() for m in sorted(set(c))] for r, c in cuts.items()}
    return p


def build_panel(cfg: Config, outcome: str = "y", redesigns: list[dict] | None = None, speeds=None,
                cbd_share: pd.DataFrame | None = None, routes=None) -> pd.DataFrame:
    sp = load_speeds(cfg) if speeds is None else speeds
    if outcome in ("y", "y_peak", "y_offpeak"):
        panel = sp[["route", "month", "borough", "mileage", outcome]].rename(columns={outcome: "y"})
    else:  # hourly outcome: keep mileage from route-month file for segmenting
        bands = {"overnight": ("h01_04",), "daytime": ("h07_09", "h10_15", "h16_18")}[outcome]
        h = load_hourly(bands)
        panel = h.merge(sp[["route", "month", "borough", "mileage"]], on=["route", "month"], how="left")
        panel["borough"] = panel["borough"].fillna(panel.groupby("route")["borough"].transform("first"))
    panel["usable"] = panel["y"].notna()
    if cbd_share is None:
        cbd_share = pd.read_csv(DATA / "route_cbd_share.csv", dtype={"route_id": str})
    cbd_col = [c for c in cbd_share.columns if "share" in c][0]
    cbd_routes = set(cbd_share.loc[cbd_share[cbd_col] >= cfg.cbd_share_threshold, "route_id"].replace(ROUTE_ALIASES))
    panel.loc[panel["route"].isin(cbd_routes) & (panel["month"] >= CONGESTION_PRICING), "usable"] = False
    if cfg.covid_drop:
        panel.loc[(panel["month"] >= "2020-03-01") & (panel["month"] <= "2021-06-01"), "usable"] = False
    if routes is None:
        routes = build_routes(sp, camera_starts(cfg))
    panel = split_segments(panel, routes, cfg, redesigns or [])
    panel.attrs["cbd_routes"] = sorted(cbd_routes)
    return panel


def load_redesigns() -> list[dict]:
    """Redesign dates and routes from data/external/dates.csv (kind == redesign)."""
    path = DATA / "external" / "dates.csv"
    if not path.exists():
        return []
    d = pd.read_csv(path, dtype=str).fillna("")
    out = []
    for _, r in d[d["kind"].str.strip() == "redesign"].iterrows():
        routes = [x.strip().upper() for x in r["routes_affected"].split(";") if x.strip()]
        if routes:
            out.append({"event": r["event"], "date": r["date"], "routes": routes})
    return out


QUEENS_REDESIGN_MONTHS = ("2025-06-01", "2025-07-01", "2025-08-01", "2025-09-01")
BRONX_REDESIGN_EXTRA = ("Q50", "M100")  # docs/DATES.md section 3: "plus Q50 and M100 changes"
FARE_FREE = ("BX18", "BX18A", "BX18B", "B60", "M116", "Q4", "S46", "S96")
FARE_FREE_BREAKS = ("2023-09-01", "2024-09-01")  # pilot 2023-09-24 .. 2024-08-31
# Events with a bus lane or busway opened on the route near its camera start (robustness R6): docs/DATES.md
# section 6 and the DOT 2022-23 new-lane list (months not found, so routes are dropped as a precaution).
COOPENED_LANES = ("M14+", "BX12+", "BX28", "BX38", "M101", "Q69", "BX3", "Q66", "M15+")


def structural_breaks(speeds: pd.DataFrame) -> list[dict]:
    """Frozen v1 breaks: listed redesign routes (dates.csv) + Bronx extras, every Queens local route across the
    Queens redesign (per-route phase lists are not public outside mta.info, so June-September 2025 is dropped
    and split for all of them), and the fare-free pilot routes at the pilot's start and end."""
    out = []
    for rd in load_redesigns():
        routes = list(rd["routes"])
        if rd["date"].startswith("2022-06"):
            routes += list(BRONX_REDESIGN_EXTRA)
        out.append({"event": rd["event"], "date": rd["date"], "routes": routes})
    boro = speeds.groupby("route")["borough"].agg(lambda x: x.mode().iloc[0])
    queens = sorted(r for r, b in boro.items() if b == "Queens" and not is_express(r))
    for m in QUEENS_REDESIGN_MONTHS:
        out.append({"event": "Queens Bus Network Redesign window (all Queens local routes)", "date": m,
                     "routes": queens})
    for m in FARE_FREE_BREAKS:
        out.append({"event": "Fare-free bus pilot boundary", "date": m, "routes": list(FARE_FREE)})
    return out


def to_jsonable(x):
    if isinstance(x, pd.DataFrame):
        return to_jsonable(x.to_dict(orient="records"))
    if isinstance(x, pd.Series):
        return to_jsonable(x.to_dict())
    if x is pd.NaT:
        return None
    if isinstance(x, float) and not np.isfinite(x):
        return None
    if isinstance(x, (pd.Timestamp,)):
        return x.date().isoformat()
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating,)):
        return float(x) if np.isfinite(x) else None
    if isinstance(x, np.bool_):
        return bool(x)
    if isinstance(x, np.ndarray):
        return to_jsonable(x.tolist())
    if isinstance(x, dict):
        return {str(k): to_jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [to_jsonable(v) for v in x]
    return x


def pct(x: float) -> float:
    return 100.0 * (np.exp(x) - 1.0)


def verdict(post: dict, pre: dict, placebos_pass: list[bool | None]) -> str:
    """SPEC section 9 (as clarified after freeze, see SPEC "Changes after freeze"). post/pre: dicts with est, lo, hi
    in log points. A placebo that could not be run (None) does not count as passed, so it blocks "yes".
    "no, slower" is the sub-case of "no" whose interval (inside +-2%) also lies wholly below zero; an interval wholly
    below zero but reaching past -2% is "cannot tell", as the brief says."""
    est, lo, hi = pct(post["est"]), pct(post["lo"]), pct(post["hi"])
    flat = pre["lo"] <= 0 <= pre["hi"]
    plac = all(p is True for p in placebos_pass)
    if est >= 2.0 and lo > 0 and flat and plac:
        return "yes"
    if lo >= -2.0 and hi <= 2.0:
        return "no, slower" if hi < 0 else "no"
    return "cannot tell"
