"""Which waiting routes does the headline really compare against, and how many of them were already enforced?

Added on 2026-12-23, after an AI review session asked for it. A description of the comparison group, not an estimate: it changes no
result and writes nothing under results/. The README used to quote counts of the whole pool (every local route that
ever got cameras, 79) as if all of them served as comparison routes. This script counts the routes that do.

    python checks/comparison_routes.py            # writes checks/comparison_routes.json and prints it
    python checks/comparison_routes.py --check    # compares with the committed file, writes nothing

Input: committed files only (data/, results/corridors and results/robust for the flags). No bootstrap, no network.
The comparison sets come from the frozen estimator itself (nbc.estimator, the AB_primary run), so they are the sets
behind results/confirm/att_AB_primary.csv; the script stops if its cells differ from that run's committed cells.
"""
from __future__ import annotations

import dataclasses
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nbc import estimator, study  # noqa: E402

OUT = Path(__file__).with_suffix(".json")


def comparison_cells() -> pd.DataFrame:
    """One row per (camera route, month since first fine, comparison route) that enters the headline run."""
    cfg = dataclasses.replace(study.Config(), n_boot=0)
    speeds = study.load_speeds(cfg)
    starts = study.camera_starts(cfg)
    routes = study.build_routes(speeds, starts)
    panel = study.build_panel(cfg, "y", study.structural_breaks(speeds), speeds=speeds, routes=routes)
    res = estimator.estimate(
        panel[["route", "month", "y", "usable", "segment"]], routes, study.build_events(starts, "AB"),
        e_min=cfg.e_min, e_max=cfg.e_max, control_rule="not_yet_treated_eventually", borough_match=True,
        min_controls=cfg.min_controls, n_boot=0, seed=cfg.seed)
    used = res.per_event[res.per_event["used"].astype(bool)]
    frozen = pd.read_csv(ROOT / "results" / "confirm" / "per_event_AB_primary.csv")
    frozen = frozen[frozen["used"].astype(bool)]
    both = used.merge(frozen, on=["event_id", "e"], how="outer", suffixes=("", "_frozen"))
    if len(both) != len(frozen) or not (both["n_controls"] == both["n_controls_frozen"]).all() \
            or not np.allclose(both["att"], both["att_frozen"], rtol=0, atol=1e-12):
        raise SystemExit("the cells differ from results/confirm/per_event_AB_primary.csv")
    rows = [(r.event_id, int(r.e), c) for r in used.itertuples() for c in res.control_routes(r.event_id, int(r.e))]
    return pd.DataFrame(rows, columns=["event_id", "e", "route"])


def flags() -> pd.DataFrame:
    """The pool of waiting routes (79) with the flags that results/corridors and results/robust use to drop them."""
    f = pd.read_csv(ROOT / "data" / "external" / "route_corridor_flags.csv", dtype=str)
    f = f[f["waiting_control"] == "True"].set_index("route")
    out = pd.DataFrame({"fixed_camera_street": f["fixed_camera_corridor"] == "True",
                        "lane_opened_or_changed_since_2018": f["bus_lane_change_2018_on"] == "True"})
    out["either"] = out.any(axis=1)
    # results/robust's own rule (R11): 30% or more of a route's timepoint stops shared with a camera route
    share = pd.read_csv(ROOT / "results" / "robust" / "corridor_sharing.csv").set_index("route")
    out["shares_30pct_of_stops"] = share["share_with_other_camera_routes"].reindex(out.index).fillna(0) >= 0.3
    return out


def count(routes, fl: pd.DataFrame) -> dict:
    sub = fl.loc[sorted(set(routes))]
    n = len(sub)
    return {"routes": n, **{c: int(sub[c].sum()) for c in fl.columns},
            "either_pct": round(100.0 * float(sub["either"].mean()), 1)}


def compute() -> dict:
    cells, fl = comparison_cells(), flags()
    first_year = cells[(cells["e"] >= 0) & (cells["e"] <= 11)]
    missing = set(cells["route"]) - set(fl.index)
    if missing:
        raise SystemExit(f"comparison routes outside the pool: {sorted(missing)}")
    per_cell = first_year.groupby(["event_id", "e"]).size()
    return {
        "note": "Added 2026-12-23 after an AI review session. Descriptive counts; no estimate is computed or changed.",
        "pool": {"what": "local routes that ever got cameras (the '79 waiting routes' of results/)",
                 **count(fl.index, fl)},
        "first_year": {"what": "routes that serve as a comparison route in at least one month 0 to 11 after a first "
                               "fine, headline run (AB_primary)", **count(first_year["route"], fl)},
        "whole_chart": {"what": "the same, any month -24 to +24", **count(cells["route"], fl)},
        "first_year_cells": {
            "what": "camera route x month cells in months 0 to 11, and the comparison routes in each",
            "cells": int(len(per_cell)), "routes_min": int(per_cell.min()),
            "routes_median": float(per_cell.median()), "routes_max": int(per_cell.max()),
            "route_months": int(len(first_year)),
            "route_months_either_pct": round(100.0 * float(fl.loc[first_year["route"], "either"].mean()), 1)},
        "first_year_routes": sorted(set(first_year["route"])),
        "never_used_routes": sorted(set(fl.index) - set(cells["route"])),
    }


def main(argv: list[str]) -> int:
    text = json.dumps(compute(), indent=1) + "\n"
    if "--check" in argv:
        same = OUT.read_text(encoding="utf-8") == text
        print("matches" if same else "DIFFERS from", OUT.name)
        return 0 if same else 1
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
