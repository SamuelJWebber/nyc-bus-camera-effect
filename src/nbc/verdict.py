"""Apply SPEC section 9 to the frozen-spec runs and write results/verdict.json.

    PYTHONPATH=src python3 -m nbc.verdict
"""
from __future__ import annotations

import json

import pandas as pd

from nbc import study
from nbc.study import pct

R = study.RESULTS


def _load(stage):
    return json.loads((R / stage / "summary.json").read_text(encoding="utf-8"))["runs"]


def _s(runs, name, window):
    v = runs.get(name, {}).get("summaries_logpoints", {}).get(window)
    if not v or v.get("est") is None:
        return None
    return v


def _pp(d):
    return None if d is None else {k: round(pct(d[k]), 2) for k in ("est", "lo", "hi")} | {"n_e": d.get("n_e")}


def judge(runs, label):
    post = _s(runs, f"{label}_primary", "post")
    pre = _s(runs, f"{label}_primary", "pre")
    plac = _s(runs, f"{label}_placebo12", "placebo")
    night = _s(runs, f"{label}_overnight", "post")
    plac_pass = None if plac is None else bool(plac["lo"] <= 0 <= plac["hi"])
    night_pass = None if night is None else bool(night["lo"] <= 0 <= night["hi"])
    flat = None if pre is None else bool(pre["lo"] <= 0 <= pre["hi"])
    v = None if post is None or pre is None else study.verdict(post, pre, [plac_pass, night_pass])
    return {
        "verdict": v,
        "n_events": runs.get(f"{label}_primary", {}).get("n_events"),
        "n_events_with_estimates": runs.get(f"{label}_primary", {}).get("n_events_with_estimates"),
        "n_events_with_post_estimates": runs.get(f"{label}_primary", {}).get("n_events_with_post_estimates"),
        "post_e0_11_pct": _pp(post),
        "pre_e-12_-4_pct": _pp(pre),
        "pre_flat": flat,
        "placebo_12_months_early_pct": _pp(plac),
        "placebo_12_months_early_pass": plac_pass,
        "placebo_overnight_pct": _pp(night),
        "placebo_overnight_pass": night_pass,
        "overnight_events": runs.get(f"{label}_overnight", {}).get("n_events_with_post_estimates"),
        "daytime_same_file_pct": _pp(_s(runs, f"{label}_daytime_hourlyfile", "post")),
        "post_e12_23_pct": _pp(_s(runs, f"{label}_primary", "post_12_23")),
    }


def n_by_e(stage, name):
    a = pd.read_csv(R / stage / f"att_{name}.csv")
    return {int(e): int(n) for e, n in zip(a["e"], a["n_events"])}


def main():
    conf, held, des = _load("confirm"), _load("heldout"), _load("design")
    out = {
        "rule": "SPEC.md section 9 as clarified after freeze: yes = post >= +2%, interval excludes 0, pre flat, "
                "placebos run and pass; no = post interval inside -2%..+2% ('no, slower' if it is also wholly "
                "below 0); else cannot tell.",
        "verdict_set_A_plus_B": judge(conf, "AB"),
        "set_A_ABLE_2022_23": judge(conf, "A"),
        "set_B_ACE_2024_new_routes": judge(conf, "B"),
        "held_out_ACE_2025_26": judge(held, "H"),
        "design_sample_not_for_verdict": judge(des, "design"),
        "addon_ACE_on_ABLE_routes": {"post_e0_11_pct": _pp(_s(conf, "addon_primary", "post")),
                                     "pre_e-12_-4_pct": _pp(_s(conf, "addon_primary", "pre"))},
        "events_by_e": {"AB": n_by_e("confirm", "AB_primary"), "H": n_by_e("heldout", "H_primary")},
    }
    hv, cv = out["held_out_ACE_2025_26"]["verdict"], out["verdict_set_A_plus_B"]["verdict"]
    out["headline"] = {"verdict": cv, "held_out_verdict": hv, "held_out_agrees": hv == cv}
    (R / "verdict.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out["headline"]), json.dumps({k: v.get("verdict") for k, v in out.items() if isinstance(v, dict) and "verdict" in v}))


if __name__ == "__main__":
    main()
