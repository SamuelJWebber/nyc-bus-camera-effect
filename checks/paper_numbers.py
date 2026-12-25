"""Do the numbers in paper/paper.md match the result files?

Reads each value below from its file, writes it the way the paper does, and looks for that text in the paper. Stops with
exit code 1 and a list if any is missing. `paper/NUMBERS.md` lists every number in the paper, the ones that cannot be
checked this way (dates, other authors' figures) included.

    python checks/paper_numbers.py
"""
from __future__ import annotations

import csv
import json
import math
import re
import sys
from functools import reduce
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "checks"))
import registered  # noqa: E402  the runs named in SPEC.md section 12

V, R, C, S = ("results/verdict.json", "results/robust/summary.json", "results/corridors/summary.json",
              "results/stretches/summary.json")
W = "checks/who_is_in_the_average.json"
AB, A, B, H = "verdict_set_A_plus_B", "set_A_ABLE_2022_23", "set_B_ACE_2024_new_routes", "held_out_ACE_2025_26"
SENS, TREND = "sensitivity_after_breaker_round1", "linear_trend_fit_e-12_to_-4"
POST = "post_e0_11_pct"

INTERVALS = [  # file, path to an object with est, lo and hi in percent
    (V, AB, POST), (V, A, POST), (V, B, POST), (V, H, POST), (V, AB, "pre_e-12_-4_pct"), (V, A, "pre_e-12_-4_pct"),
    (V, AB, "placebo_12_months_early_pct"), (V, AB, "placebo_overnight_pct"), (V, AB, "daytime_same_file_pct"),
    (V, AB, "post_e12_23_pct"), (V, "addon_ACE_on_ABLE_routes", POST), (V, "design_sample_not_for_verdict", POST),
    (R, SENS, "AB", "route_first_mean"), (R, SENS, "AB", "pretrend", TREND),
    (R, SENS, "AB", "pretrend", "post_minus_pre_level"), (R, SENS, "AB", "pretrend", "linear_trend_fit_e-24_to_-4"),
    (R, SENS, "AB", "without_B62_B26_low_enforcement"), (R, SENS, "AB", "control_anticipation", "months_12"),
    (R, SENS, "A", "pretrend", "post_minus_pre_level"),
    (R, SENS, "A", "route_first_mean"), (R, SENS, "B", "route_first_mean"),
    (R, SENS, "B", "pretrend", "post_minus_pre_level"), (R, SENS, "B", "pretrend", TREND),
    (R, SENS, "H", "post_e0_6"), (R, SENS, "H", "control_anticipation", "months_6"),
    (R, "R11", "result", "summaries_pct", "post"),
    (C, "R13", "AB_R13a_no_fixed_camera_controls", "post_pct"), (C, "R13", "AB_R13b_no_new_lane_controls", "post_pct"),
    (C, "R13", "AB_R13c_neither", "post_pct"), (C, "R13", "AB_R13d_lane_change_near_first_fine", "post_pct"),
]


def pct(v: float, places: int = 2) -> str:
    v = round(v, places)
    return f"{0:.{places}f}%" if v == 0 else f"{v:+.{places}f}%"


def from_log(v: float) -> float:
    return 100.0 * (math.exp(v) - 1.0)


def get(rel: str, *path):
    return reduce(lambda d, k: d[k], path, json.loads((ROOT / rel).read_text(encoding="utf-8")))


def expected() -> list[tuple[str, list[str]]]:
    """(where the value comes from, the ways the paper may write it)."""
    out = []

    def interval(where, est, lo, hi, places=2):
        e, ci = pct(est, places), f"{pct(lo, places)} to {pct(hi, places)}"
        out.append((where, [f"{e} ({ci})", f"{e} | {ci}"]))

    for rel, *path in INTERVALS:
        d = get(rel, *path)
        interval(f"{rel}: {'.'.join(path)}", d["est"], d["lo"], d["hi"])
    for key in ("primary", "primary_warning_selection"):
        d = get(S, key, "headline_D_mile_weighted")
        interval(f"{S}: {key}", d["est_pct"], d["lo_pct"], d["hi_pct"])
    r = registered.runs()
    ways = registered.other_ways(r)
    for h in ("peak", "offpeak"):
        d = r[f"AB_{h}"]["summaries_pct"]["post"]
        interval(f"results/confirm/summary.json: {h} hours", d["est"], d["lo"], d["hi"])
    out.append(("results/confirm/summary.json: R4 and R12", [
        f"{pct(ways['R4']['est'])} without the COVID months, {pct(ways['R12']['est'])} with the old rule"]))
    low, high = (f(d["est"] for d in ways.values()) for f in (min, max))
    out.append(("results/confirm/summary.json: section 12", [f"run from {pct(low)} to {pct(high)}, all \"no\""]))
    d = get("results/design/summary.json", "runs", "design_R4_covid_dropped", "summaries_pct", "post")
    interval("results/design/summary.json: design_R4_covid_dropped", d["est"], d["lo"], d["hi"])
    d = get("results/confirm/summary.json", "runs", "AB_naive_twfe_static")
    interval("results/confirm/summary.json: AB_naive_twfe_static", *(from_log(d[k]) for k in ("coef", "lo", "hi")), 1)

    v = get(V, AB)
    out += [(f"{V}: headline", [f"{pct(v[POST]['est'], 1)} more than buses on same-borough routes still waiting"]),
            (f"{V}: headline interval", [f"95% interval {pct(v[POST]['lo'], 1)} to {pct(v[POST]['hi'], 1)}"])]
    out.append((f"{V}: 2022-23 group before cameras", [f"stood {-get(V, A)['pre_e-12_-4_pct']['est']:.2f}% below their reference month"]))
    level, trend = (get(R, "sensitivity_after_breaker_round1", "A", "pretrend", k)
                    for k in ("post_minus_pre_level", "linear_trend_fit_e-12_to_-4"))
    out.append((f"{R}: 2022-23 group, first screen", [
        f"the change is {pct(level['est'])} ({pct(level['lo'])} to {pct(level['hi'])}); if their rise over "
        f"the nine months before cameras had continued, they averaged {-trend['est']:.2f}% short of it ({pct(trend['lo'])} to {pct(trend['hi'])})"]))
    out.append((f"{R}: 2022-23 group, section 5.3", [
        f"(months -12 to -4) had continued, they averaged {-trend['est']:.2f}% short of it ({pct(trend['lo'])} to {pct(trend['hi'])})"]))
    for key in (AB, A, B, H):
        d = get(V, key)
        out.append((f"{V}: {key} routes", [f"{d['n_events_with_post_estimates']} of {d['n_events']}"]))
    est = get("results/design/summary.json", "runs", "design_naive_before_after", "estimate")
    out.append(("results/design/summary.json: before and after", [f"it gives {pct(from_log(est), 1)}"]))
    out.append((f"{R}: before and after", [f"plain before-and-after is {pct(get(R, 'mta_style_before_after_AB_pct'))}"]))
    out.append((f"{R}: never-camera routes",
                [f"never got cameras it is {pct(get(R, 'citywide_trend_AB', 'citywide_trend_pct'))}"]))
    q = get(R, "R10_placebo_in_space", "fake_post_pct_quantiles")
    out.append((f"{R}: R10", [f"between {pct(q['0.025'])} and {pct(q['0.975'])}"]))
    for size, d in get(R, "power_placebo_step", "steps").items():
        if float(size.strip("%")) > 3:  # the paper's table stops at +3%
            continue
        name = "0%" if float(size.strip("%")) == 0 else size
        out.append((f"{R}: power_placebo_step {size}", [f"| {name} | " + " | ".join(
            f"{100 * d[k]:.1f}%" for k in ("share_yes", "share_cannot_tell", "share_no")) + " |"]))

    c = get("checks/comparison_routes.json", "first_year")
    out.append(("checks/comparison_routes.json: used", [f"{c['routes']} routes used for comparison"]))
    out.append(("checks/comparison_routes.json: enforced", [f"{c['either']} ({c['either_pct']:.0f}%) run on"]))
    out.append(("checks/comparison_routes.json: each kind",
                [f"{c['fixed_camera_street']} run on streets with fixed cameras and "
                 f"{c['lane_opened_or_changed_since_2018']} on bus lanes"]))
    d = get("checks/random_draws.json")  # added on 2026-12-25, as is the next file
    out.append(("checks/random_draws.json", [f"{d['top_reaches_zero']} of {d['other_seeds']} other random draws drop \"slower\""]))
    d = get(W)
    out.append((f"{W}: groups", [f"{d['weight_pct_by_group']['2022-23']}% of the average rests on the routes of 2022-23"]))
    out.append((f"{W}: boroughs", [f"Manhattan routes are {d['weight_pct_by_borough']['Manhattan']}% of the average: three routes, two "
                                   f"months each. The Bronx and Brooklyn are {d['weight_pct_bronx_and_brooklyn']}%."]))
    out.append((f"{W}: fixed cameras", [f"{d['camera_routes_on_streets_with_fixed_cameras']} of the {d['routes']} are on streets"]))
    part, whole = d["bus_lanes"]["covered_part"], d["bus_lanes"]["whole_stretch"]
    out.append((f"{W}: bus lanes", [f"about {part['share_of_length_pct']}% to {whole['share_of_length_pct']}% of the length"]))
    out.append((f"{W}: +5% in the lanes", [f"about {pct(part['plus_5_in_lanes_is_route_wide_pct'], 1)} to "
                                           f"{pct(whole['plus_5_in_lanes_is_route_wide_pct'], 1)} over a whole route"]))
    m = d["interval_if_each_start_month_is_one_piece"]
    out.append((f"{W}: start months", [f"in {d['start_months']['all']} different months. The {d['routes_of_2024']} of 2024 all"]))
    out.append((f"{W}: interval by start month", [f"roughly {pct(m['lo'], 1)} to {pct(m['hi'], 1)}: still \"no\", but it then rules "
                                                  f"out only gains above about {m['hi']:.1f}%"]))
    with (ROOT / "results/confirm/att_AB_primary.csv").open(encoding="utf-8", newline="") as f:
        n = {int(row["e"]): int(row["n_events"]) for row in csv.DictReader(f)}
    out.append(("results/confirm/att_AB_primary.csv: n_events",
                [f"{n[0]} routes at month 0, {n[11]} at month 11 and {n[20]} at month 20"]))
    return out


def missing(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text)
    return [f"{where}: the paper has none of {ways}" for where, ways in expected() if not any(w in text for w in ways)]


def main() -> int:
    bad = missing((ROOT / "paper" / "paper.md").read_text(encoding="utf-8"))
    print("\n".join(bad))
    n = len(expected())
    print(f"{n - len(bad)} of {n} values or rows from the result files stand in the paper as they should")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
