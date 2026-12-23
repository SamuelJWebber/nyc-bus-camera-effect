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
    real = json.loads((study.RESULTS / "confirm" / "summary.json").read_text(encoding="utf-8"))["runs"]["AB_primary"]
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


def _cls(est, lo, hi):
    if lo >= -2.0 and hi <= 2.0:
        return "no, slower" if hi < 0 else "no"
    return "cannot tell" if est < 2.0 or lo <= 0 else "yes-sized (other checks not applied)"


def _row(point, draws):
    d = draws[np.isfinite(draws)]
    est, lo, hi = pct(point), pct(np.quantile(d, 0.025)), pct(np.quantile(d, 0.975))
    return {"est": round(est, 2), "lo": round(lo, 2), "hi": round(hi, 2), "reading": _cls(est, lo, hi)}


def pretrend_sensitivity(res, post=(0, 11), pre=(-12, -4)) -> dict:
    """Added after freeze (breaker round 1, finding 1): S_post adjusted for pre-period gaps, on the same draws."""
    e = res.e_grid.astype(float)
    att = res.att.set_index("e")["att"].reindex(res.e_grid).to_numpy()
    base = res.att.set_index("e")["is_base"].reindex(res.e_grid).fillna(False).to_numpy(bool)
    ok = np.isfinite(att) & ~base
    D = np.vstack([att[None, :], res.att_draws])  # row 0 = point estimate
    ps = ok & (e >= post[0]) & (e <= post[1])
    out = {}
    s_post = np.nanmean(D[:, ps], axis=1)
    s_pre = np.nanmean(D[:, ok & (e >= pre[0]) & (e <= pre[1])], axis=1)
    out["none"] = _row(s_post[0], s_post[1:])
    out["post_minus_pre_level"] = _row((s_post - s_pre)[0], (s_post - s_pre)[1:])
    for lo_e in (-12, -24):
        w = ok & (e >= lo_e) & (e <= pre[1])
        X = np.column_stack([np.ones(w.sum()), e[w]])
        coef = np.linalg.lstsq(X, D[:, w].T, rcond=None)[0]  # (2, B+1)
        pred = coef[0][:, None] + coef[1][:, None] * e[ps][None, :]
        adj = np.nanmean(D[:, ps] - pred, axis=1)
        out[f"linear_trend_fit_e{lo_e}_to_{pre[1]}"] = _row(adj[0], adj[1:])
    return out


def route_first(res, post=(0, 11)) -> dict:
    pe = res.per_event
    u = pe[pe["used"] & (pe["e"] >= post[0]) & (pe["e"] <= post[1])]
    m = u.groupby("event_id")["att"].mean()
    n = len(m)
    se = m.std(ddof=1) / np.sqrt(n)
    t = {5: 2.571, 10: 2.228, 15: 2.131, 20: 2.086, 25: 2.060, 30: 2.042}
    tq = t[min(t, key=lambda k: abs(k - (n - 1)))]
    return {"n_events": n, "est": round(pct(m.mean()), 2), "lo": round(pct(m.mean() - tq * se), 2),
            "hi": round(pct(m.mean() + tq * se), 2), "interval": "t across events (ignores control-mean noise)"}


def sensitivity(r: Runner) -> dict:
    out = {}
    cfg = r.cfg
    p = r.panel("y")[["route", "month", "y", "usable", "segment"]]
    sets = {"AB": study.build_events(r.starts, "AB"), "A": study.build_events(r.starts, "A"),
            "B": study.build_events(r.starts, "B"), "H": study.build_events(r.starts, "H")}

    def est(ev, windows=None, anticipation=0):
        return estimator.estimate(p, r.routes, ev, e_min=cfg.e_min, e_max=cfg.e_max, min_controls=cfg.min_controls,
                                  anticipation=anticipation, n_boot=cfg.n_boot, seed=cfg.seed,
                                  windows=windows or {"post": cfg.post_window})
    for k, ev in sets.items():
        res = est(ev)
        out[k] = {"pretrend": pretrend_sensitivity(res), "route_first_mean": route_first(res)}
    for k, ants in (("AB", (3, 6, 12)), ("H", (3, 6))):
        ca = {}
        for ant in ants:
            res = est(sets[k], anticipation=ant)
            d = summary_pct(res, "post")
            d["anticipation_months"] = ant
            d["reading"] = _cls(d["est"], d["lo"], d["hi"])
            ca[f"months_{ant}"] = d
        out[k]["control_anticipation"] = ca
    h = sets["H"]
    res = est(h[h["route"] != "BX5"])
    out["H"]["without_BX5"] = summary_pct(res, "post")
    res = est(h, {"post_0_6": (0, 6)})
    out["H"]["post_e0_6"] = summary_pct(res, "post_0_6")
    ab = sets["AB"]
    res = est(ab[~ab["route"].isin(["B62", "B26"])])
    out["AB"]["without_B62_B26_low_enforcement"] = summary_pct(res, "post")
    return out


def power_placebo(r: Runner, ev: pd.DataFrame, n: int = N_PLACEBO, seed: int = 20261215,
                  steps=(0.0, 0.01, 0.015, 0.02, 0.025, 0.03, 0.04)) -> dict:
    """Added after breaker round 2 (finding 2), replacing power(): how often would the frozen rule read "yes", "no"
    or "cannot tell" if the true first-year effect were a given step? The same never-camera placebo sets as R10 (same
    seed, same draws) are run with the full bootstrap; a step c = log(1 + s) added to a fake route's speed from its
    first-fine month on shifts its post estimate and both interval ends by exactly c (the estimator is linear in y,
    the step enters only fake-treated post cells, and fake routes are never controls), so each draw is read at every
    step without re-running. The pre-period test is applied per draw; the two placebos are assumed to pass."""
    p = r.panel("y")
    pan = p[["route", "month", "y", "usable", "segment"]]
    rt = r.routes.set_index("route")
    pool = rt[(~rt["eventually_treated"]) & rt["eligible_control"]]
    observed = set(p.loc[p["usable"], "route"])
    pool = pool[pool.index.isin(observed)]
    rng = np.random.default_rng(seed)
    draws = []
    for i in range(n):
        rows, used = [], set()
        for _, e in ev.iterrows():
            cand = [c for c in pool.index[pool["borough"] == rt.loc[e["route"], "borough"]] if c not in used]
            if not cand:
                continue
            c = cand[rng.integers(len(cand))]
            used.add(c)
            rows.append(dict(e, event_id=f"fake:{c}|{e['event_id']}", route=c, censor_from=pd.NaT))
        res = estimator.estimate(pan, r.routes, pd.DataFrame(rows), e_min=r.cfg.e_min, e_max=r.cfg.e_max,
                                 min_controls=r.cfg.min_controls, n_boot=r.cfg.n_boot, seed=r.cfg.seed + i,
                                 windows={"post": r.cfg.post_window, "pre": r.cfg.pre_window})
        s = res.summaries.set_index("window")
        draws.append({k: float(s.loc[w, c]) for w in ("post", "pre") for c, k in
                      (("estimate", f"{w}_est"), ("lo", f"{w}_lo"), ("hi", f"{w}_hi"))})
    d = pd.DataFrame(draws).dropna()
    out = {"n_draws": int(len(d)), "rule": "SPEC section 9 on the post interval; pre-period flat tested per draw; "
                                           "placebos assumed to pass (so 'yes' is an upper bound)", "steps": {}}
    for st in steps:
        c = np.log1p(st)
        reads = []
        for _, x in d.iterrows():
            post = {"est": x["post_est"] + c, "lo": x["post_lo"] + c, "hi": x["post_hi"] + c}
            pre = {"est": x["pre_est"], "lo": x["pre_lo"], "hi": x["pre_hi"]}
            v = study.verdict(post, pre, [True, True])
            reads.append("no" if v.startswith("no") else v)
        reads = pd.Series(reads)
        est = pct(d["post_est"] + c)
        out["steps"][f"+{st:.1%}"] = {
            "step_pct": round(100 * st, 2),
            "share_yes": round(float((reads == "yes").mean()), 3),
            "share_no": round(float((reads == "no").mean()), 3),
            "share_cannot_tell": round(float((reads == "cannot tell").mean()), 3),
            "est_pct_median": round(float(np.median(est)), 2),
            "est_pct_2_5_97_5": [round(float(np.quantile(est, 0.025)), 2), round(float(np.quantile(est, 0.975)), 2)],
        }
    out["share_pre_not_flat"] = round(float(((d["pre_lo"] > 0) | (d["pre_hi"] < 0)).mean()), 3)
    out["median_interval_width_pct_points"] = round(float(np.median(pct(d["post_hi"]) - pct(d["post_lo"]))), 2)
    return out


def power(r: Runner, steps=(0.01, 0.02, 0.025, 0.03)) -> dict:
    """Superseded after breaker round 2 (finding 2): shifting the real routes by a step just shifts the headline
    interval, so this cannot fail. Kept for the record; main() no longer writes it. Use power_placebo().

    Synthetic step: add log(1 + step) to each verdict-set route's own speed from its first-fine month on (its
    months as a control before its own camera start are untouched), re-run the primary estimator, apply the rule."""
    cfg = r.cfg
    ev = study.build_events(r.starts, "AB")
    base = r.panel("y")[["route", "month", "y", "usable", "segment"]].copy()
    f = ev.set_index("route")["event_month"]
    out = {}
    for st in steps:
        p = base.copy()
        hit = p["route"].isin(f.index) & (p["month"] >= p["route"].map(f))
        p.loc[hit, "y"] = p.loc[hit, "y"] + np.log1p(st)
        res = estimator.estimate(p, r.routes, ev, e_min=cfg.e_min, e_max=cfg.e_max, min_controls=cfg.min_controls,
                                 n_boot=cfg.n_boot, seed=cfg.seed, windows={"post": cfg.post_window,
                                                                            "pre": cfg.pre_window})
        post, pre = (res.summaries.set_index("window").loc[w] for w in ("post", "pre"))
        d = {"est": post["estimate"], "lo": post["lo"], "hi": post["hi"]}
        v = study.verdict(d, {"est": pre["estimate"], "lo": pre["lo"], "hi": pre["hi"]}, [True, True])
        out[f"+{st:.1%}"] = {"est": round(pct(d["est"]), 2), "lo": round(pct(d["lo"]), 2), "hi": round(pct(d["hi"]), 2),
                             "reading_if_placebos_pass": v}
    return out


def summary_pct(res, name):
    s = res.summaries.set_index("window").loc[name]
    return {"est": round(pct(s["estimate"]), 2), "lo": round(pct(s["lo"]), 2), "hi": round(pct(s["hi"]), 2),
            "n_events_post": int(res.per_event.loc[res.per_event["used"] & (res.per_event["e"] >= 0), "event_id"].nunique())}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cfg = Config()
    r = Runner(cfg, "robust")
    ev = study.build_events(r.starts, "AB")
    out = {"spec_note": "R10 and R11 were pre-listed in SPEC v1 section 12 but first run after the freeze."}
    # R11
    share = corridor_sharing(r.routes, r.starts)
    share.to_csv(OUT / "corridor_sharing.csv", index=False, lineterminator="\n")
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
    ba = json.loads((study.RESULTS / "confirm" / "summary.json").read_text(encoding="utf-8"))["runs"]["AB_naive_before_after"]
    out["mta_style_before_after_AB_pct"] = round(pct(ba["estimate"]), 2)
    out["sensitivity_after_breaker_round1"] = sensitivity(r)
    out["power_placebo_step"] = power_placebo(r, ev)
    (OUT / "summary.json").write_text(json.dumps(study.to_jsonable(out), indent=1), encoding="utf-8")
    print(json.dumps(study.to_jsonable({k: v for k, v in out.items()}), indent=1)[:4000])


if __name__ == "__main__":
    main()
