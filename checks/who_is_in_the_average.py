"""Which routes carry the headline average, how many separate start months stand behind it, and how long are the bus lanes?

Added later, exploratory (2026-12-25), after an AI session was asked to attack the study as a referee would. It describes
the committed result: it changes no estimate, and it writes nothing under results/.

    python checks/who_is_in_the_average.py            # writes checks/who_is_in_the_average.json and prints it
    python checks/who_is_in_the_average.py --check    # compares with the committed file, writes nothing

The headline is the plain mean of months 0 to 11, and each month is the plain mean of the camera routes it has. So one
route in one month weighs 1 / (12 x routes in that month), and the weights add up to 1.

Input, committed files only: results/confirm/per_event_AB_primary.csv, results/heldout/per_event_H_primary.csv,
results/corridors/segment_matches.csv, data/external/route_corridor_flags.csv. No random draws, no network.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).with_suffix(".json")
GROUPS = {"A": "2022-23", "B": "2024"}
T_975 = {7: 2.365, 22: 2.074}  # two-sided 95% points of Student's t, by degrees of freedom


def pct(log_points: float) -> float:
    return round(100 * (float(np.exp(log_points)) - 1), 2)


def share(x: float) -> int:
    return round(100 * float(x))


def cells(rel: str) -> pd.DataFrame:
    """The route-by-month cells behind a first-year average, each with its weight."""
    d = pd.read_csv(ROOT / rel)
    d = d[d["used"].astype(bool) & d["e"].between(0, 11)].copy()
    d["w"] = 1 / (d["e"].nunique() * d.groupby("e")["att"].transform("size"))
    return d


def interval(d: pd.DataFrame, unit: str) -> dict:
    """A rough 95% interval that treats each `unit` as one piece of evidence: every cell's distance from its month's mean,
    weighted and added up within the unit. Comparison routes are taken as given, so this is not the published bootstrap."""
    est = float((d["w"] * d["att"]).sum())
    part = (d["w"] * (d["att"] - d.groupby("e")["att"].transform("mean"))).groupby(d[unit]).sum()
    n = len(part)
    se = float(np.sqrt((part**2).sum() * n / (n - 1)))
    return {"pieces": n, "lo": pct(est - T_975[n - 1] * se), "hi": pct(est + T_975[n - 1] * se)}


def lanes(w: pd.Series, flags: pd.DataFrame) -> dict:
    """Share of the routes' length along bus lanes, and what +5% on that part alone would be over the whole route.
    Two readings: a stretch between two timed stops that touches a lane counts whole, or only for the part covered."""
    whole = flags["share_distance_bus_lane"].reindex(w.index)
    m = pd.read_csv(ROOT / "results/corridors/segment_matches.csv")
    m = m[(m["n_lanes"] > 0) & m["route"].isin(w.index)]
    m = m.assign(cover=m["cover_share"].fillna(1.0))  # matched by street name or label: cover not measured, counted whole
    seg = m.groupby(["route", "seg_id"]).agg(miles=("road_miles", "first"), cover=("cover", "sum")).reset_index()
    seg["covered"] = seg["miles"] * seg["cover"].clip(upper=1)
    per_route = seg.groupby("route")[["miles", "covered"]].sum()
    out = {}
    for name, s in {"covered_part": whole * per_route["covered"] / per_route["miles"], "whole_stretch": whole}.items():
        gain = -np.log(1 - s + s / 1.05)  # the time saved, if speed is the same in and out of the lanes
        out[name] = {"share_of_length_pct": share((w * s).sum()), "plus_5_in_lanes_is_route_wide_pct": pct((w * gain).sum())}
    return out


def build() -> dict:
    d = cells("results/confirm/per_event_AB_primary.csv")
    h = cells("results/heldout/per_event_H_primary.csv")
    group = d["set"].map(GROUPS)
    boro = d.groupby("borough")["w"].sum()
    flags = pd.read_csv(ROOT / "data/external/route_corridor_flags.csv").set_index("route")
    w = d.groupby("route")["w"].sum()
    return {
        "note": "Added later, exploratory (2026-12-25). Describes the committed headline; no result is changed.",
        "headline_pct": pct((d["w"] * d["att"]).sum()),
        "routes": len(w),
        "last_month_used": str(d["month"].max()),
        "weight_pct_by_group": {k: share(v) for k, v in d.groupby(group)["w"].sum().items()},
        "weight_pct_by_borough": {k: share(v) for k, v in boro.items()},
        "weight_pct_bronx_and_brooklyn": share(boro["Bronx"] + boro["Brooklyn"]),
        "months_per_manhattan_route": {k: int(v) for k, v in d[d["borough"] == "Manhattan"].groupby("route").size().items()},
        "held_out_routes_by_borough": {k: int(v) for k, v in h.groupby("borough")["route"].nunique().items()},
        "camera_routes_on_streets_with_fixed_cameras": int(flags["fixed_camera_corridor"].reindex(w.index).sum()),
        "start_months": {"all": int(d["camera_month"].nunique()),
                         **{k: int(v) for k, v in d.groupby(group)["camera_month"].nunique().items()}},
        "routes_of_2024": int(d.loc[d["set"] == "B", "route"].nunique()),
        "reference_months_of_the_2024_group": sorted(d.loc[d["set"] == "B", "ref_month"].unique()),
        "interval_if_each_route_is_one_piece": interval(d, "route"),
        "interval_if_each_start_month_is_one_piece": interval(d, "camera_month"),
        "bus_lanes": lanes(w, flags),
    }


def main() -> int:
    text = json.dumps(build(), indent=1) + "\n"
    if "--check" in sys.argv[1:]:
        if OUT.read_text(encoding="utf-8") != text:
            sys.exit(f"{OUT.name} differs from what the committed files give")
        print(f"{OUT.name}: the same")
        return 0
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
