"""Robustness added after the freeze (pre-listed in SPEC section 12 as R10 and R11, not run on the design sample),
and the citywide-trend naive number of SPEC section 11.

    PYTHONPATH=src python3 -m nbc.robust

R10 placebo in space: each verdict-set event's dates are given to a randomly drawn never-camera local route of the
same borough (eligible as a control, not express, no number shared with a camera route), without replacement within
a draw; the primary estimator gives a fake first-year effect. 500 draws. The spread of the fake effects is a check on
the bootstrap interval (with ~23 treated routes it may be too narrow), and the share of fake effects at least as far
from zero as the real one is a permutation p-value.

R11 shared corridors: a waiting route counts as sharing a corridor with camera routes if 30% or more of its
timepoint stops (2023-10 and 2025-10 stretch files) are timepoints of some other camera route. Such routes may be
sped up by other routes' cameras (spillover), which would bias the gap toward zero. R11 drops them as controls.
"""
from __future__ import annotations

import dataclasses
import json

import numpy as np
import pandas as pd

from nbc import estimator, study
from nbc.run import Runner
from nbc.study import Config, pct

OUT = study.RESULTS / "robust"
N_PLACEBO = 500
STOP_SHARE = 0.30


def corridor_sharing(routes: pd.DataFrame, starts: pd.DataFrame) -> pd.DataFrame:
    seg = pd.read_csv(study.DATA / "route_segments.csv.gz", dtype={"route_id": str, "timepoint_stop_id": str,
                                                                    "next_timepoint_stop_id": str})
    seg["route_id"] = seg["route_id"].replace(study.ROUTE_ALIASES)
    stops = pd.concat([seg[["route_id", "timepoint_stop_id"]].rename(columns={"timepoint_stop_id": "stop"}),
                       seg[["route_id", "next_timepoint_stop_id"]].rename(columns={"next_timepoint_stop_id": "stop"})])
    stops = stops.drop_duplicates()
    by_route = stops.groupby("route_id")["stop"].apply(set)
    camera = set(starts["route"])
    rows = []
    for r, st in by_route.items():
        others = set().union(*[by_route[c] for c in camera if c != r and c in by_route.index]) if camera else set()
        share = len(st & others) / len(st) if st else np.nan
        rows.append(dict(route=r, n_timepoints=len(st), share_with_other_camera_routes=share))
    return pd.DataFrame(rows)


def placebo_in_space(r: Runner, ev: pd.DataFrame, n: int = N_PLACEBO, seed: int = 20261215) -> dict:
    p = r.panel("y")
    rt = r.routes.set_index("route")
    pool = rt[(~rt["eventually_treated"]) & rt["eligible_control"]]
    observed = set(p.loc[p["usable"], "route"])
    pool = pool[pool.index.isin(observed)]
    rng = np.random.default_rng(seed)
    fakes = []
    for _ in range(n):
        rows = []
        used = set()
        for _, e in ev.iterrows():
            cand = [c for c in pool.index[pool["borough"] == rt.loc[e["route"], "borough"]] if c not in used]
            if not cand:
                continue
            c = cand[rng.integers(len(cand))]
            used.add(c)
            rows.append(dict(e, event_id=f"fake:{c}|{e['event_id']}", route=c, censor_from=pd.NaT))
        fev = pd.DataFrame(rows)
        res = estimator.estimate(p[["route", "month", "y", "usable", "segment"]], r.routes, fev,
                                 e_min=r.cfg.e_min, e_max=r.cfg.e_max, min_controls=r.cfg.min_controls,
                                 n_boot=0, windows={"post": r.cfg.post_window})
        fakes.append(float(res.summaries.set_index("window").loc["post", "estimate"]))
    fakes = np.array(fakes)
    fakes = fakes[np.isfinite(fakes)]
    real = json.loads((study.RESULTS / "confirm" / "summary.json").read_text())["runs"]["AB_primary"]
    real_post = real["summaries_logpoints"]["post"]
    return {
        "n_draws": int(len(fakes)),
        "fake_post_pct_quantiles": {q: round(pct(np.quantile(fakes, q)), 2) for q in (0.025, 0.5, 0.975)},
        "fake_post_sd_logpoints": float(fakes.std(ddof=1)),
        "bootstrap_se_logpoints_of_real": real_post["se"],
        "real_post_pct": round(pct(real_post["est"]), 2),
        "permutation_p_two_sided": float(np.mean(np.abs(fakes) >= abs(real_post["est"]))),
        "share_fake_outside_pm2pct": float(np.mean(np.abs(pct(fakes)) > 2.0)),
        "note": "Never-camera local routes of the same borough get the camera routes' dates; same estimator, same controls.",
    }


def citywide_trend(r: Runner, ev: pd.DataFrame, pre=(-15, -4), post=(0, 11)) -> dict:
    """SPEC section 11: the MTA-style before/after on never-camera local routes over each event's calendar months."""
    p = r.panel("y")
    rt = r.routes.set_index("route")
    never = rt[(~rt["eventually_treated"]) & rt["eligible_control"]]
    Y = p[p["usable"]].pivot(index="month", columns="route", values="y")
    out = []
    for _, e in ev.iterrows():
        cols = [c for c in never.index[never["borough"] == rt.loc[e["route"], "borough"]] if c in Y.columns]
        f = e["event_month"]
        pre_m = [study.add_months(f, k) for k in range(pre[0], pre[1] + 1)]
        post_m = [study.add_months(f, k) for k in range(post[0], post[1] + 1)]
        pre_y = Y.reindex(pre_m)[cols].mean()
        post_y = Y.reindex(post_m)[cols].mean()
        d = (post_y - pre_y).dropna()
        if len(d):
            out.append(dict(event_id=e["event_id"], n_routes=len(d), trend=float(d.mean())))
    df = pd.DataFrame(out)
    return {"citywide_trend_pct": round(pct(df["trend"].mean()), 2), "n_events": int(len(df)),
            "note": "Same-borough never-camera local routes, same calendar months as each event's before/after."}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cfg = Config()
    r = Runner(cfg, "robust")
    ev = study.build_events(r.starts, "AB")
    out = {"spec_note": "R10 and R11 were pre-listed in SPEC v1 section 12 but first run after the freeze."}
    # R11
    share = corridor_sharing(r.routes, r.starts)
    share.to_csv(OUT / "corridor_sharing.csv", index=False)
    sharers = set(share.loc[share["share_with_other_camera_routes"] >= STOP_SHARE, "route"])
    routes11 = r.routes.copy()
    routes11.loc[routes11["route"].isin(sharers), "eligible_control"] = False
    controls_before = int((r.routes["eligible_control"] & r.routes["eventually_treated"]).sum())
    controls_after = int((routes11["eligible_control"] & routes11["eventually_treated"]).sum())
    r.run("AB_R11_no_corridor_sharing_controls", ev, routes=routes11)
    out["R11"] = {"rule": f">= {STOP_SHARE:.0%} of a route's timepoint stops are timepoints of another camera route",
                  "waiting_routes_before": controls_before, "waiting_routes_after": controls_after,
                  "result": r.log["AB_R11_no_corridor_sharing_controls"]}
    # R10
    out["R10_placebo_in_space"] = placebo_in_space(r, ev)
    # citywide trend, SPEC section 11
    out["citywide_trend_AB"] = citywide_trend(r, ev)
    ba = json.loads((study.RESULTS / "confirm" / "summary.json").read_text())["runs"]["AB_naive_before_after"]
    out["mta_style_before_after_AB_pct"] = round(pct(ba["estimate"]), 2)
    (OUT / "summary.json").write_text(json.dumps(study.to_jsonable(out), indent=1))
    print(json.dumps(study.to_jsonable({k: v for k, v in out.items()}), indent=1)[:4000])


if __name__ == "__main__":
    main()
