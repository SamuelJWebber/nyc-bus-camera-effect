"""Tests for nbc.estimator on synthetic data only (no real data is read).

Every test builds its own panel with a fixed seed, so results are reproducible. Speeds are in logs:
0.0488 = log(1.05), i.e. +5 percent.
"""

from __future__ import annotations

import os
import time

import numpy as np
import pandas as pd
import pytest

from nbc import estimator as est

EFFECT = float(np.log(1.05))  # 0.04879
START = pd.Timestamp("2018-01-01")


def mstart(k: int) -> pd.Timestamp:
    """Month k after January 2018 (k may be negative)."""
    return START + pd.DateOffset(months=int(k))


def simulate(
    seed: int = 0,
    boroughs: dict[str, dict] | None = None,
    n_months: int = 96,
    effect=None,
    noise: float = 0.015,
    shock_sd: float = 0.01,
    trend: dict[str, float] | None = None,
    ref_offset: int = -1,
    anticipation_effect=None,
):
    """Synthetic route-month panel.

    boroughs: name -> dict(n_treated, n_never, start_range=(lo, hi) in months since 2018-01,
        n_late (eventually treated after the panel ends: clean controls throughout), plus optional
        extra start ranges as list of (count, lo, hi) under key 'cohorts').
    y = 2 + route effect + citywide season/trend + borough random walk (+ borough trend) + tau + noise.
    effect(e, f) gives the true effect of a route starting at month f at event time e (default +5% from e>=0).
    Returns panel, routes, events, truth where truth[route] = start month index (None if never).
    """
    rng = np.random.default_rng(seed)
    if boroughs is None:
        boroughs = {b: dict(n_treated=40, n_never=15, start_range=(12, 84)) for b in ("BX", "BK", "QN")}
    if effect is None:
        def effect(e, f):
            return np.where(e >= 0, EFFECT, 0.0)
    m = np.arange(n_months)
    common = 0.03 * np.sin(2 * np.pi * m / 12) - 0.0005 * m
    rows, routes, events, starts = [], [], [], {}
    for b, spec in boroughs.items():
        bshock = np.cumsum(rng.normal(0, shock_sd, n_months)) + (trend or {}).get(b, 0.0) * m
        cohorts = list(spec.get("cohorts", []))
        if spec.get("n_treated", 0):
            cohorts.insert(0, (spec["n_treated"], *spec["start_range"]))
        f_list = [int(rng.integers(lo, hi + 1)) for n, lo, hi in cohorts for _ in range(n)]
        f_list += [n_months + 12 + int(rng.integers(0, 24)) for _ in range(spec.get("n_late", 0))]
        f_list += [None] * spec.get("n_never", 0)
        for j, f in enumerate(f_list):
            name = f"{b}{j:03d}"
            tau = np.zeros(n_months)
            if f is not None and f < n_months:
                tau = np.asarray(effect(m - f, f), dtype=float)
                events.append(dict(event_id=f"ev_{name}", route=name, borough=b, ref_month=mstart(f + ref_offset),
                                   event_month=mstart(f), censor_from=pd.NaT, cohort=f))
            y = 2.0 + rng.normal(0, 0.15) + common + bshock + tau + rng.normal(0, noise, n_months)
            rows.append(pd.DataFrame(dict(route=name, month=[mstart(k) for k in m], borough=b, y=y,
                                          usable=True, segment=0)))
            routes.append(dict(route=name, borough=b, first_camera_month=mstart(f) if f is not None else pd.NaT,
                               eligible_control=True, eventually_treated=f is not None))
            starts[name] = f
    return pd.concat(rows, ignore_index=True), pd.DataFrame(routes), pd.DataFrame(events), starts


def true_att_by_e(res: est.EventStudyResult, effect) -> pd.Series:
    """True ATT(e) over exactly the events the estimator used at each e: mean of tau_i(e) - tau_i(b_i)."""
    pe = res.per_event[res.per_event["used"]].copy()
    f = (pe["event_month"].dt.year - 2018) * 12 + pe["event_month"].dt.month - 1
    b = (pe["ref_month"].dt.year - 2018) * 12 + pe["ref_month"].dt.month - 1
    pe["truth"] = effect(pe["e"].to_numpy(), f.to_numpy()) - effect((b - f).to_numpy(), f.to_numpy())
    return pe.groupby("e")["truth"].mean()


# --------------------------------------------------------------------------------------------------
def tiny_case():
    """Hand-sized panel: borough X with treated T1, T2, controls C1-C3 (cameras 2021), never-treated N."""
    months = [mstart(k) for k in range(4)]  # Jan..Apr 2018
    y = {
        "C1": [1.00, 1.10, 1.30, 1.20],
        "C2": [2.00, 2.00, 2.20, 2.10],
        "C3": [3.00, 3.20, 3.10, 3.30],
        "N": [4.00, 4.00, 4.90, 4.00],
        "T1": [5.00, 5.05, 5.50, 5.40],
        "T2": [6.00, 6.10, 6.30, 6.60],
    }
    panel = pd.DataFrame([(r, months[k], "X", v[k], True, 0) for r, v in y.items() for k in range(4)],
                         columns=["route", "month", "borough", "y", "usable", "segment"])
    routes = pd.DataFrame(dict(
        route=list(y),
        borough="X",
        first_camera_month=[mstart(36)] * 3 + [pd.NaT, mstart(2), mstart(2)],
        eligible_control=True,
    ))
    events = pd.DataFrame(dict(
        event_id=["e1", "e2", "e3"],
        route=["T1", "T2", "T1"],
        ref_month=[mstart(1), mstart(1), mstart(0)],
        event_month=[mstart(2), mstart(2), mstart(1)],
        censor_from=[pd.NaT, pd.NaT, mstart(2)],  # e3: a placebo on T1 dated one month early
        label=["real", "real", "placebo"],
    ))
    return panel, routes, events, y


def test_hand_computed_att_and_bootstrap_draw():
    """Proves the arithmetic: ATT_i(e) equals the hand-computed treated change minus the mean control change,
    and one bootstrap draw equals the hand computation with one Exp(1) weight per route shared across roles
    (T2 is a control for e3 and the treated unit of e2; T1's weight counts for both of its events)."""
    panel, routes, events, y = tiny_case()
    res = est.estimate(panel, routes, events, e_min=-1, e_max=1, min_controls=3, n_boot=5, seed=11)
    pe = res.per_event.set_index(["event_id", "e"])

    def d(r, t, b):
        return y[r][t] - y[r][b]

    # e1: T1, b=Feb(1), f=Mar(2). Controls at e=0 (t=Mar): C1..C3 (T2 starts Mar, N never-treated excluded)
    att_e1 = d("T1", 2, 1) - np.mean([d(c, 2, 1) for c in ("C1", "C2", "C3")])
    att_e2 = d("T2", 2, 1) - np.mean([d(c, 2, 1) for c in ("C1", "C2", "C3")])
    # e3: placebo on T1, b=Jan(0), f=Feb(1), t=Feb at e=0: T2 (cameras from Mar) is a not-yet-treated control
    att_e3 = d("T1", 1, 0) - np.mean([d(c, 1, 0) for c in ("C1", "C2", "C3", "T2")])
    assert pe.loc[("e1", 0), "att"] == pytest.approx(att_e1, abs=1e-12)
    assert pe.loc[("e2", 0), "att"] == pytest.approx(att_e2, abs=1e-12)
    assert pe.loc[("e3", 0), "att"] == pytest.approx(att_e3, abs=1e-12)
    assert pe.loc[("e3", 0), "n_controls"] == 4
    assert sorted(res.control_routes("e3", 0)) == ["C1", "C2", "C3", "T2"]
    # e3 at e=+1 is March = censor_from: not used. Base months give exactly zero.
    assert not pe.loc[("e3", 1), "used"] and np.isnan(pe.loc[("e3", 1), "att"])
    assert pe.loc[("e1", -1), "att"] == 0.0 and bool(res.att.set_index("e").loc[-1, "is_base"]) is True
    assert bool(res.att.set_index("e").loc[0, "is_base"]) is False
    # equal-weight aggregate at e=0
    att0 = res.att.set_index("e").loc[0]
    assert att0["att"] == pytest.approx((att_e1 + att_e2 + att_e3) / 3, abs=1e-12)
    assert att0["n_events"] == 3

    # bootstrap draws by hand: weights default_rng(seed).exponential(size=(B, R)), routes sorted
    assert list(res.routes) == ["C1", "C2", "C3", "N", "T1", "T2"]
    W = np.random.default_rng(11).exponential(1.0, size=(5, 6))
    w = {r: W[:, k] for k, r in enumerate(res.routes)}

    def wmean(vals):
        return sum(w[c] * v for c, v in vals) / sum(w[c] for c, _ in vals)

    b1 = d("T1", 2, 1) - wmean([(c, d(c, 2, 1)) for c in ("C1", "C2", "C3")])
    b2 = d("T2", 2, 1) - wmean([(c, d(c, 2, 1)) for c in ("C1", "C2", "C3")])
    b3 = d("T1", 1, 0) - wmean([(c, d(c, 1, 0)) for c in ("C1", "C2", "C3", "T2")])
    expect = (w["T1"] * b1 + w["T2"] * b2 + w["T1"] * b3) / (2 * w["T1"] + w["T2"])
    k0 = int(np.nonzero(res.e_grid == 0)[0][0])
    np.testing.assert_allclose(res.att_draws[:, k0], expect, atol=1e-12)


def test_month_formats_agree():
    """Proves months given as Timestamps, Periods or 'YYYY-MM' strings give identical results."""
    panel, routes, events, _ = tiny_case()
    a = est.estimate(panel, routes, events, e_min=-1, e_max=1, n_boot=20, seed=3)

    def to_period(s):
        return s.dt.to_period("M")

    p2, r2, e2 = panel.copy(), routes.copy(), events.copy()
    p2["month"] = to_period(p2["month"])
    r2["first_camera_month"] = to_period(r2["first_camera_month"])
    for c in ("ref_month", "event_month", "censor_from"):
        e2[c] = to_period(e2[c])
    b = est.estimate(p2, r2, e2, e_min=-1, e_max=1, n_boot=20, seed=3)
    p3 = panel.copy()
    p3["month"] = p3["month"].dt.strftime("%Y-%m")
    c = est.estimate(p3, routes, events, e_min=-1, e_max=1, n_boot=20, seed=3)
    for other in (b, c):
        pd.testing.assert_frame_equal(a.att, other.att)
        np.testing.assert_array_equal(a.att_draws, other.att_draws)


# ---------------------------------------------------------------------------------------- spec tests
def test_1_constant_effect_recovered():
    """Proves: with a constant +5% effect from the start month, staggered starts over six years in three
    boroughs, route fixed effects, borough-specific month shocks and noise, ATT(e) for e >= 0 is within
    0.01 of 0.0488 and pre-start ATT(e) is within 0.01 of zero, at every event time -24..+24."""
    panel, routes, events, _ = simulate(seed=1)
    res = est.estimate(panel, routes, events, n_boot=0)
    a = res.att.set_index("e")
    assert (a["n_events"] >= 50).all()
    assert (a.loc[0:24, "att"] - EFFECT).abs().max() < 0.01
    assert a.loc[-24:-1, "att"].abs().max() < 0.01
    assert res.summaries.set_index("window").loc["post", "estimate"] == pytest.approx(EFFECT, abs=0.005)


def test_1b_twfe_unbiased_when_effect_is_constant():
    """Proves the TWFE contrast code is a correct regression: with one constant effect for every route and
    month (the case where TWFE is fine) the static and event-study TWFE recover +5%. So the bias shown in
    test 2 comes from heterogeneous effects, not from a bug in the TWFE code."""
    panel, routes, events, _ = simulate(seed=2, noise=0.01)
    st = est.twfe_static(panel, routes, events, borough_month_fe=True)
    assert st["coef"] == pytest.approx(EFFECT, abs=0.005)
    assert "biased" in st["label"]
    es = est.twfe_event_study(panel, routes, events, e_min=-12, e_max=12, ref=-1, borough_month_fe=True)
    es = es.set_index("e")
    assert es.loc[-1, "coef"] == 0.0
    assert (es.loc[0:11, "coef"] - EFFECT).abs().max() < 0.015
    assert es.loc[-11:-2, "coef"].abs().max() < 0.015


def growing_effect(e, f):
    """Early cohorts (start before month 40) gain 0.4% a month (capped at 20%); later ones a flat +1%."""
    e, f = np.asarray(e), np.asarray(f)
    early = np.minimum(0.004 * (e + 1), 0.20)
    return np.where(e >= 0, np.where(f < 40, early, 0.01), 0.0)


def test_2_dynamic_heterogeneous_effects_twfe_biased_estimator_not():
    """Proves: when early cohorts get growing effects and late cohorts small flat ones (no never-treated
    routes), the static TWFE coefficient is off from the true average effect on treated route-months by
    more than 0.01 (already-treated routes serve as its controls), while this estimator's ATT(e) matches
    the true average of the event-level effects at every e (within 0.01 where >= 20 events contribute)."""
    boro = {b: dict(n_treated=0, n_never=0, cohorts=[(25, 12, 30), (25, 50, 80)]) for b in ("BX", "BK", "QN")}
    panel, routes, events, starts = simulate(seed=3, boroughs=boro, effect=growing_effect, noise=0.01)
    res = est.estimate(panel, routes, events, n_boot=0)
    truth = true_att_by_e(res, growing_effect)
    a = res.att.set_index("e")
    well = a.index[a["n_events"] >= 20]
    err = (a.loc[well, "att"] - truth.loc[well]).abs()
    assert len(well) >= 40 and err.max() < 0.01

    # static TWFE against the true average effect on treated post-start route-months in its sample
    st = est.twfe_static(panel, routes, events)
    m = (panel["month"].dt.year - 2018) * 12 + panel["month"].dt.month - 1
    f = panel["route"].map(starts)
    post = f.notna() & (m >= f)
    true_avg = growing_effect((m - f)[post].to_numpy(), f[post].to_numpy()).mean()
    assert abs(st["coef"] - true_avg) > 0.01
    # and the TWFE event-study coefficients are biased too somewhere in the first two years
    es = est.twfe_event_study(panel, routes, events).set_index("e")
    assert (es.loc[0:23, "coef"] - truth.loc[0:23]).abs().max() > 0.01


def test_3_already_treated_routes_never_controls():
    """Proves the not-yet-treated rule: a route whose cameras started before the comparison month (or before
    the base month) is excluded from C_i(t); a route starting the month after max(t, b) is included, one
    starting exactly at max(t, b) is not; never-treated routes enter only under "not_yet_or_never". It also
    shows the exclusion matters: putting the already-treated route in the control mean biases ATT."""
    rng = np.random.default_rng(5)
    n = 60
    # routes: TA treated at 30; EB treated at 20 with a large growing effect; L1-L4 at 80; N never;
    # EDGE1 starts at 36 (= t+1 for e=5) and EDGE0 at 35 (= t for e=5)
    starts = dict(TA=30, EB=20, L1=80, L2=80, L3=80, L4=80, N=None, EDGE1=36, EDGE0=35)
    rows = []
    for r, f in starts.items():
        k = np.arange(n)
        tau = np.zeros(n)
        if f is not None:
            tau = np.where(k >= f, 0.0488 if r != "EB" else 0.04 * (k - f + 1), 0.0)
        y = 2.0 + rng.normal(0, 0.1) + 0.002 * k + tau + rng.normal(0, 0.002, n)
        rows += [(r, mstart(j), "A", y[j], True, 0) for j in range(n)]
    panel = pd.DataFrame(rows, columns=["route", "month", "borough", "y", "usable", "segment"])
    routes = pd.DataFrame(dict(route=list(starts), borough="A", eligible_control=True,
                               first_camera_month=[mstart(f) if f is not None else pd.NaT for f in starts.values()]))
    events = pd.DataFrame(dict(event_id=["ta"], route=["TA"], ref_month=[mstart(29)], event_month=[mstart(30)]))
    res = est.estimate(panel, routes, events, e_min=-12, e_max=12, n_boot=0)
    ctrl = set(res.control_routes("ta", 5))  # t = 35, b = 29
    assert ctrl == {"L1", "L2", "L3", "L4", "EDGE1"}
    assert "EB" not in ctrl and "EDGE0" not in ctrl and "N" not in ctrl and "TA" not in ctrl
    # before the base month: EB started at 20, before b = 29, so it is not clean at b
    assert "EB" not in res.control_routes("ta", -12)
    res_n = est.estimate(panel, routes, events, e_min=-12, e_max=12, control_rule="not_yet_or_never", n_boot=0)
    assert set(res_n.control_routes("ta", 5)) == {"L1", "L2", "L3", "L4", "EDGE1", "N"}

    pe = res.per_event.set_index("e")
    assert pe.loc[5, "att"] == pytest.approx(0.0488, abs=0.01)
    # contaminated version by hand: add EB to the control mean
    Y = panel.pivot(index="route", columns="month", values="y")
    dif = Y[mstart(35)] - Y[mstart(29)]
    contaminated = dif["TA"] - dif[["L1", "L2", "L3", "L4", "EDGE1", "EB"]].mean()
    assert abs(contaminated - 0.0488) > 0.03


def test_4_segment_split_removes_redesign_jump():
    """Proves: a control route with a +30% level jump at a redesign month, given a new segment id from that
    month, is not compared across the break, so ATT is unbiased; with one segment id it would bias ATT
    (the check is sensitive)."""
    rng = np.random.default_rng(6)
    n, jump_at, f = 72, 45, 40
    names = [f"T{i}" for i in range(8)] + [f"C{i}" for i in range(6)]
    rows = []
    for r in names:
        k = np.arange(n)
        y = 2 + rng.normal(0, 0.1) + 0.03 * np.sin(k / 2) + rng.normal(0, 0.005, n)
        if r.startswith("T"):
            y = y + np.where(k >= f, EFFECT, 0)
        seg = np.zeros(n, int)
        if r == "C0":
            y = y + np.where(k >= jump_at, np.log(1.3), 0)
            seg = np.where(k >= jump_at, 1, 0)
        rows.append(pd.DataFrame(dict(route=r, month=[mstart(j) for j in k], y=y, usable=True, segment=seg)))
    panel = pd.concat(rows, ignore_index=True)
    routes = pd.DataFrame(dict(route=names, borough="A", eligible_control=True,
                               first_camera_month=[mstart(f)] * 8 + [mstart(100)] * 6))
    events = pd.DataFrame(dict(event_id=names[:8], route=names[:8], ref_month=mstart(f - 1), event_month=mstart(f)))
    res = est.estimate(panel, routes, events, e_min=-12, e_max=24, n_boot=0)
    a = res.att.set_index("e")
    assert (a.loc[0:24, "att"] - EFFECT).abs().max() < 0.01
    assert "C0" in res.control_routes("T0", 4) and "C0" not in res.control_routes("T0", 5)
    assert a.loc[5:24, "mean_controls"].eq(5).all()
    unsplit = panel.assign(segment=0)
    bad = est.estimate(unsplit, routes, events, e_min=-12, e_max=24, n_boot=0).att.set_index("e")
    assert (bad.loc[5:24, "att"] - EFFECT).mean() < -0.03


def test_5_censor_from_respected():
    """Proves: no treated month at or after censor_from is used (a later programme's +50% jump on the same
    route cannot leak in), and an event whose base month is at or after censor_from is dropped entirely."""
    boro = {b: dict(n_treated=30, n_never=0, start_range=(20, 50), n_late=15) for b in ("BX", "BK")}
    panel, routes, events, _ = simulate(seed=7, boroughs=boro, n_months=90)
    # every treated route gets a second programme 12 months after its start, adding +50%
    second = {r: e + pd.DateOffset(months=12) for r, e in zip(events["route"], events["event_month"])}
    later = panel["route"].map(second)
    panel.loc[later.notna() & (panel["month"] >= later), "y"] += 0.5
    events["censor_from"] = events["route"].map(second)
    bad_ref = events.iloc[[0]].assign(event_id="bad", ref_month=events["censor_from"].iloc[0])
    events = pd.concat([events, bad_ref], ignore_index=True)
    res = est.estimate(panel, routes, events, n_boot=0)
    pe = res.per_event
    assert not pe.loc[pe["month"] >= pe["event_id"].map(events.set_index("event_id")["censor_from"]), "used"].any()
    assert pe.loc[pe["event_id"] == "bad", "att"].isna().all()
    a = res.att.set_index("e")
    assert a.loc[12:24, "n_events"].eq(0).all()
    assert (a.loc[0:11, "att"] - EFFECT).abs().max() < 0.01
    # sensitivity: without censoring the jump shows up
    raw = est.estimate(panel, routes, events.assign(censor_from=pd.NaT), n_boot=0).att.set_index("e")
    assert raw.loc[12:24, "att"].min() > 0.4


def test_6_placebo_twelve_months_early_is_zero():
    """Proves: events shifted 12 months earlier (base month f-13, event month f-12) with censor_from = the
    true start give a summary over e in [0, 9] within 0.01 of zero when the true effect starts at f, while
    the real events give +5%."""
    panel, routes, events, _ = simulate(seed=8)
    plac = events.assign(
        event_id="pl_" + events["event_id"],
        ref_month=events["event_month"] - pd.DateOffset(months=13),
        event_month=events["event_month"] - pd.DateOffset(months=12),
        censor_from=events["event_month"],
    )
    plac = plac[plac["ref_month"] >= mstart(0)]
    win = {"p0_9": (0, 9)}
    res = est.estimate(panel, routes, plac, windows=win, n_boot=199, seed=1)
    s = res.summaries.set_index("window").loc["p0_9"]
    assert abs(s["estimate"]) < 0.01 and s["lo"] < 0 < s["hi"]
    assert res.att.set_index("e").loc[12:24, "n_events"].eq(0).all()  # all at/after the true start: censored
    real = est.estimate(panel, routes, events, windows=win, n_boot=0).summaries.set_index("window")
    assert real.loc["p0_9", "estimate"] == pytest.approx(EFFECT, abs=0.01)


def no_effect_design(seed: int, noise: float):
    boro = {"BX": dict(n_treated=10, n_never=5, start_range=(24, 60), n_late=10),
            "BK": dict(n_treated=10, n_never=5, start_range=(24, 60), n_late=10),
            "QN": dict(n_treated=10, n_never=5, start_range=(24, 60), n_late=10)}
    return simulate(seed=seed, boroughs=boro, n_months=84, noise=noise,
                    effect=lambda e, f: np.zeros_like(np.asarray(e), dtype=float))


def test_7_bootstrap_deterministic_covers_zero_and_shrinks():
    """Proves: (a) the bootstrap is deterministic given the seed and changes with it; (b) with no effect and
    30 treated routes the 95% interval of the post summary covers 0 and the pre-trend checks are flat;
    (c) intervals shrink when noise shrinks (width at noise 0.005 < half the width at noise 0.03)."""
    panel, routes, events, _ = no_effect_design(seed=9, noise=0.03)
    assert len(events) == 30
    r1 = est.estimate(panel, routes, events, n_boot=499, seed=42)
    r2 = est.estimate(panel, routes, events, n_boot=499, seed=42)
    r3 = est.estimate(panel, routes, events, n_boot=499, seed=43)
    np.testing.assert_array_equal(r1.att_draws, r2.att_draws)
    pd.testing.assert_frame_equal(r1.summaries, r2.summaries)
    r4 = est.estimate(panel, routes, events, n_boot=499, seed=42, chunk=37)  # chunking is memory only
    np.testing.assert_allclose(r1.att_draws, r4.att_draws, rtol=0, atol=1e-12)
    assert not np.allclose(r1.summary_draws["post"], r3.summary_draws["post"])
    s = r1.summaries.set_index("window")
    assert s.loc["post", "lo"] < 0 < s.loc["post", "hi"]
    assert s.loc["post", "se"] > 0
    pt = est.pretrend_test(r1, window=(-12, -2))
    assert pt["mean_lo"] < 0 < pt["mean_hi"] and pt["slope_lo"] < 0 < pt["slope_hi"]
    # draws are consistent with the summary table
    assert s.loc["post", "se"] == pytest.approx(r1.summary_draws["post"].std(ddof=1))

    quiet = est.estimate(*no_effect_design(seed=9, noise=0.005)[:3], n_boot=499, seed=42)
    q = quiet.summaries.set_index("window")
    assert (q.loc["post", "hi"] - q.loc["post", "lo"]) < 0.5 * (s.loc["post", "hi"] - s.loc["post", "lo"])
    wid = (r1.att["hi"] - r1.att["lo"]).to_numpy()
    wid_q = (quiet.att["hi"] - quiet.att["lo"]).to_numpy()
    ok = ~r1.att["is_base"].to_numpy() & np.isfinite(wid)
    assert (wid_q[ok] < wid[ok]).all()


def test_8_anticipation_with_early_base_month():
    """Proves: with base month b = f-3 and an effect of +2% in the two warning months before f (+5% from f),
    ATT(-2) and ATT(-1) pick up the warning effect while ATT(-12..-4) stay near zero. Controls must be at
    least 2 months from their own warnings (anticipation=2)."""
    def warn_effect(e, f):
        e = np.asarray(e)
        return np.where(e >= 0, EFFECT, np.where(e >= -2, 0.02, 0.0))

    panel, routes, events, _ = simulate(seed=10, effect=warn_effect, ref_offset=-3, noise=0.01)
    res = est.estimate(panel, routes, events, anticipation=2, n_boot=0)
    a = res.att.set_index("e")
    assert a.loc[-2, "att"] == pytest.approx(0.02, abs=0.007)
    assert a.loc[-1, "att"] == pytest.approx(0.02, abs=0.007)
    assert a.loc[-12:-4, "att"].abs().max() < 0.01
    assert bool(a.loc[-3, "is_base"]) and a.loc[-3, "att"] == 0.0
    assert (a.loc[0:12, "att"] - EFFECT).abs().max() < 0.01
    # summaries skip the base month
    s = est.summarize(res.att, res.att_draws, {"pre": (-12, -3)})[0].set_index("window")
    assert s.loc["pre", "n_e"] == 9


def test_9_borough_match_matters_with_borough_shocks():
    """Proves: when one borough trends up (+0.4% a month) and holds most early camera routes, pooling
    controls across boroughs (borough_match=False) biases the second-year estimate by more than 0.015,
    while same-borough controls (borough_match=True) recover the true +5% and a flat pre-period."""
    boro = {"BX": dict(n_treated=30, n_never=0, start_range=(20, 40), n_late=10),
            "BK": dict(n_treated=10, n_never=0, start_range=(40, 80), n_late=15),
            "QN": dict(n_treated=10, n_never=0, start_range=(40, 80), n_late=15)}
    panel, routes, events, _ = simulate(seed=12, boroughs=boro, trend={"BX": 0.004}, noise=0.01, shock_sd=0.003)
    t = est.estimate(panel, routes, events, borough_match=True, n_boot=0).summaries.set_index("window")
    f = est.estimate(panel, routes, events, borough_match=False, n_boot=0).summaries.set_index("window")
    assert abs(t.loc["pre", "estimate"]) < 0.0075
    assert t.loc["post", "estimate"] == pytest.approx(EFFECT, abs=0.0075)
    assert t.loc["post_12_23", "estimate"] == pytest.approx(EFFECT, abs=0.0075)
    assert f.loc["post_12_23", "estimate"] - EFFECT > 0.015
    assert f.loc["post_12_23", "estimate"] - t.loc["post_12_23", "estimate"] > 0.015


@pytest.mark.skipif(os.environ.get("NBC_SKIP_SLOW") == "1", reason="NBC_SKIP_SLOW=1")
def test_10_performance():
    """Proves speed: 60 events, 400 routes, 95 months, 2000 bootstrap draws in well under 60 seconds."""
    rng = np.random.default_rng(13)
    R, T, N = 400, 95, 60
    names = [f"r{i:03d}" for i in range(R)]
    first = np.full(R, -1)
    first[:N] = rng.integers(20, 80, N)
    first[N:260] = rng.integers(30, 140, 200)
    y = rng.normal(0, 0.02, (R, T)) + rng.normal(0, 0.1, (R, 1))
    for i in range(R):
        if 0 <= first[i] < T:
            y[i, first[i]:] += EFFECT
    panel = pd.DataFrame(dict(route=np.repeat(names, T), month=np.tile([mstart(k) for k in range(T)], R),
                              y=y.ravel(), usable=rng.random(R * T) > 0.02, segment=0))
    routes = pd.DataFrame(dict(route=names, borough=np.array(["BX", "BK", "QN", "MN"])[rng.integers(0, 4, R)],
                               first_camera_month=[mstart(f) if f >= 0 else pd.NaT for f in first],
                               eligible_control=rng.random(R) > 0.1))
    events = pd.DataFrame(dict(event_id=range(N), route=names[:N], ref_month=[mstart(f - 1) for f in first[:N]],
                               event_month=[mstart(f) for f in first[:N]]))
    t0 = time.perf_counter()
    res = est.estimate(panel, routes, events, n_boot=2000, seed=1)
    elapsed = time.perf_counter() - t0
    assert elapsed < 60
    assert res.att_draws.shape == (2000, 49)
    assert res.summaries.set_index("window").loc["post", "estimate"] == pytest.approx(EFFECT, abs=0.01)


# ------------------------------------------------------------------------------------- extra checks
def test_before_after_counts_citywide_trend():
    """Proves the naive MTA-style before/after number counts a citywide trend as an effect: with no camera
    effect and every route speeding up 0.3% a month, before_after is about 0.3% x (5.5 - (-9.5)) months
    = +4.5%, while the estimator gives about zero."""
    boro = {b: dict(n_treated=20, n_never=5, start_range=(24, 60), n_late=10) for b in ("BX", "BK")}
    panel, routes, events, _ = simulate(seed=14, boroughs=boro, shock_sd=0.0, noise=0.005,
                                        trend={"BX": 0.003, "BK": 0.003},
                                        effect=lambda e, f: np.zeros_like(np.asarray(e), dtype=float))
    ba = est.before_after(panel, events, n_boot=199, seed=1)
    assert ba["estimate"] == pytest.approx(0.003 * 15 - 0.0, abs=0.012)
    assert ba["lo"] > 0 and ba["n_events"] == 40
    s = est.estimate(panel, routes, events, n_boot=0).summaries.set_index("window")
    assert abs(s.loc["post", "estimate"]) < 0.005


def test_pretrend_slope_detects_diverging_routes():
    """Proves pretrend_test flags a pre-trend: if each camera route slows by 0.2% a month over the 12 months
    before its start (an "Ashenfelter dip", e.g. routes picked because they were getting slower), the
    pre-window slope sits near -0.002 and its interval excludes zero. (A drift shared by all eventually
    treated routes in calendar time would be cancelled by the not-yet-treated controls, by design.)"""
    def dip(e, f):
        e = np.asarray(e)
        return np.where(e < -12, 0.024, np.where(e < 0, 0.002 * (-e), 0.0))

    boro = {b: dict(n_treated=30, n_never=5, start_range=(24, 72), n_late=15) for b in ("BX", "BK", "QN")}
    panel, routes, events, _ = simulate(seed=15, boroughs=boro, effect=dip, noise=0.01)
    res = est.estimate(panel, routes, events, n_boot=299, seed=2)
    pt = est.pretrend_test(res, window=(-12, -2))
    assert pt["slope"] == pytest.approx(-0.002, abs=0.0005)
    assert pt["slope_hi"] < 0
    flat = est.estimate(*simulate(seed=15, boroughs=boro, noise=0.01)[:3], n_boot=299, seed=2)
    pf = est.pretrend_test(flat, window=(-12, -2))
    assert pf["slope_lo"] < 0 < pf["slope_hi"]


def test_balanced_option_fixes_composition():
    """Proves balanced=(lo, hi) keeps only events defined at every e in the window, so n_events is constant
    across that window, and the result is still unbiased."""
    panel, routes, events, _ = simulate(seed=16)
    res = est.estimate(panel, routes, events, balanced=(-12, 12), n_boot=0)
    a = res.att.set_index("e")
    assert a.loc[-12:12, "n_events"].nunique() == 1
    assert (a.loc[0:12, "att"] - EFFECT).abs().max() < 0.01
    kept = res.per_event.loc[res.per_event["used"], "event_id"].nunique()
    assert kept == a.loc[0, "n_events"] < len(events)


def test_min_controls_and_ineligible_controls():
    """Proves ATT_i(e) is undefined with fewer than min_controls controls, and routes marked
    eligible_control=False (express, shared corridor) are never controls."""
    panel, routes, events, _ = tiny_case()
    res = est.estimate(panel, routes, events, e_min=-1, e_max=1, min_controls=4, n_boot=0)
    pe = res.per_event.set_index(["event_id", "e"])
    assert np.isnan(pe.loc[("e1", 0), "att"]) and pe.loc[("e3", 0), "att"] == pe.loc[("e3", 0), "att"]
    routes2 = routes.assign(eligible_control=routes["route"] != "C2")
    res2 = est.estimate(panel, routes2, events, e_min=-1, e_max=1, min_controls=1, n_boot=0)
    assert "C2" not in res2.control_routes("e1", 0)
    assert sorted(res2.control_routes("e3", 0)) == ["C1", "C3", "T2"]


def test_label_columns_pass_through():
    """Proves extra event columns are carried into per_event, and a label whose name clashes with an output
    column (here 'att') is kept as 'label_att' without overwriting the estimate."""
    panel, routes, events, _ = tiny_case()
    res = est.estimate(panel, routes, events.assign(att="clash"), e_min=-1, e_max=1, n_boot=0)
    pe = res.per_event
    assert set(pe["label"]) == {"real", "placebo"}
    assert (pe["label_att"] == "clash").all()
    assert pe["att"].dtype.kind == "f"
