"""Everything SPEC.md fixed in advance, with its number: writes REGISTERED.md from the result files.

    python checks/registered.py            # writes REGISTERED.md
    python checks/registered.py --check    # compares with the committed file, writes nothing
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "REGISTERED.md"
SETS = ("AB", "A", "B", "H")
OTHER_WAYS = [  # SPEC.md section 12; the run name after the set's label
    ("R1", "R1_never_too", "routes that never got cameras also serve as comparison routes"),
    ("R4", "R4_covid_dropped", "March 2020 to June 2021 left out"),
    ("R5", "R5_balanced_m12_p11", "only camera routes with every month from -12 to 11"),
    ("R6", "R6_no_coopened_lanes", "camera routes with a bus lane opened near the same time left out"),
    ("R7", "R7_no_borough", "comparison routes from any borough"),
    ("R8", "R8_date_at_camera_start", "month 0 is the camera start, not the first fine"),
    ("R12", "R12_v0_mileage_splits", "series split by the first draft's mileage rule"),
]


def load(rel: str) -> dict:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def pct(v: float, places: int = 2) -> str:
    v = round(v, places)
    return f"{0:.{places}f}%" if v == 0 else f"{v:+.{places}f}%"


def ci(d: dict, places: int = 2) -> str:
    return f"{pct(d['est'], places)} ({pct(d['lo'], places)} to {pct(d['hi'], places)})"


def runs() -> dict:
    return {**load("results/confirm/summary.json")["runs"], **load("results/heldout/summary.json")["runs"]}


def from_log(v: float) -> float:
    return 100.0 * (math.exp(v) - 1.0)


def other_ways(r: dict, label: str = "AB") -> dict[str, dict]:
    return {key: r[f"{label}_{name}"]["summaries_pct"]["post"] for key, name, _ in OTHER_WAYS}


def build() -> str:
    r, v, rob = runs(), load("results/verdict.json"), load("results/robust/summary.json")
    st, rep = load("results/stretches/summary.json"), load("results/repeat/summary.json")
    des = load("results/design/summary.json")["runs"]
    keys = dict(zip(SETS, ("verdict_set_A_plus_B", "set_A_ABLE_2022_23", "set_B_ACE_2024_new_routes",
                           "held_out_ACE_2025_26")))
    head = ("| | Fixed in `SPEC.md` | Main result (24 routes) | 2022-23 group | 2024 group | Held out, 2025-26 |\n"
            "|---|---|---|---|---|---|\n")

    def line(name, cell, section="section 12"):
        return f"| {name} | {section} | " + " | ".join(cell(s) for s in SETS) + " |\n"

    def post(run):
        return lambda s: ci(r[f"{s}_{run}"]["summaries_pct"]["post"])

    def second_year(s):
        d = v[keys[s]]["post_e12_23_pct"]
        return ci(d) if d and d.get("est") is not None else "no month yet"

    def judged(what, flag):
        return lambda s: f"{ci(v[keys[s]][what])}, {'passes' if v[keys[s]][flag] else 'fails'}"

    out = ["""# Everything that was fixed in advance, with its result

`SPEC.md` (sections 1 to 16, frozen before the first results were committed) names the groups, outcomes, windows,
false-alarm tests, other ways of doing the comparison, plain contrasts and side questions below. Each is listed, whichever way
it came out. Percent change in weekday speed against same-borough routes still waiting for cameras, months 0 to 11,
95% interval in brackets, unless a row says otherwise. Written by `checks/registered.py` from the files named
under each heading.

## The rule

Yes: at least +2%, an interval that excludes zero, a flat before-period (months -12 to -4) and two false-alarm tests that
pass. No: the whole interval between -2% and +2%. Cannot tell: anything else.

## Groups, outcomes, windows and false-alarm tests

Files: `results/verdict.json`; peak and off-peak hours, `results/confirm/summary.json` and `results/heldout/summary.json`.

""", head,
           line("**Reading by the rule**", lambda s: f"**{v[keys[s]]['verdict']}**", "section 9"),
           line("Camera routes with estimates", lambda s: f"{v[keys[s]]['n_events_with_post_estimates']} of {v[keys[s]]['n_events']}", "section 4"),
           line("All hours (the main outcome)", post("primary"), "section 5"), line("Peak hours", post("peak"), "sections 5, 12 (R2)"),
           line("Off-peak hours", post("offpeak"), "sections 5, 12 (R3)"),
           line("Second year, months 12 to 23", second_year, "section 1"),
           line("Before cameras, months -12 to -4", lambda s: f"{ci(v[keys[s]]['pre_e-12_-4_pct'])}, {'flat' if v[keys[s]]['pre_flat'] else 'not flat'}", "section 9"),
           line("False alarm: every date 12 months early", judged("placebo_12_months_early_pct", "placebo_12_months_early_pass"), "section 10"),
           line("False alarm: 1 to 5 a.m.", judged("placebo_overnight_pct", "placebo_overnight_pass"), "section 10"),
           line("Daytime, same file and routes", lambda s: ci(v[keys[s]]["daytime_same_file_pct"]), "section 10"),
           f"""
**Secondary group (section 4).** Wider fines (ACE) added in 2024 to routes that already had bus-lane cameras:
{ci(v['addon_ACE_on_ABLE_routes']['post_e0_11_pct'])}. No verdict was defined for it.

**Design sample (section 4).** The first ten camera routes, used to settle the open choices and not in the verdict:
{ci(v['design_sample_not_for_verdict']['post_e0_11_pct'])}, which reads "{v['design_sample_not_for_verdict']['verdict']}".

## Other ways of doing the comparison

Files: `results/confirm/summary.json`, `results/heldout/summary.json`; R10 and R11, `results/robust/summary.json`.

""", head]
    for key, name, text in OTHER_WAYS:
        out.append(line(f"{key}: {text}", post(name)))
    q = rob["R10_placebo_in_space"]["fake_post_pct_quantiles"]
    frozen, held = (st[k]["headline_D_mile_weighted"] for k in ("primary", "heldout_ace_2025_26"))
    second = st["primary_warning_selection"]["headline_D_mile_weighted"]

    def st_ci(d):
        return ci({"est": d["est_pct"], "lo": d["lo_pct"], "hi": d["hi_pct"]})

    def twfe(s):
        d = r[f"{s}_naive_twfe_static"]
        return ci({"est": from_log(d["coef"]), "lo": from_log(d["lo"]), "hi": from_log(d["hi"])})

    ov = rep["repeat_12m"]["overall"]
    dc = des["design_R4_covid_dropped"]["summaries_pct"]["post"]
    out.append(f"""
Every interval in the main-result column lies between -2% and +2%, so each reads "no". That is not so for the two
groups. In row R5 the held-out column rests on one route.

- R2 and R3 are the peak and off-peak rows above; R9 is the two groups on their own.
- R10 (listed in advance, run after the freeze): camera dates given 500 times to routes that never got cameras. 95% of the
  made-up results fall between {pct(q['0.025'])} and {pct(q['0.975'])}.
- R11 (listed in advance, run after the freeze): comparison routes that share 30% or more of their timed stops with a camera
  route left out. Main result {ci(rob['R11']['result']['summaries_pct']['post'])}.

## Plain contrasts

Files: `results/confirm/summary.json`, `results/heldout/summary.json`; the never-camera routes, `results/robust/summary.json`.

""")
    out += [head, line("Before and after, no comparison routes", lambda s: pct(from_log(r[f"{s}_naive_before_after"]["estimate"])), "section 11"),
            line("Standard regression, named in advance as biased", twfe, "section 11"),
            f"""
Routes that never got cameras, over the main result's months: {pct(rob['citywide_trend_AB']['citywide_trend_pct'])}.

## Side questions (sections 13 and 14)

Files: `results/stretches/summary.json`, `results/repeat/summary.json`.

- **Inside routes.** High-fine stretches minus low-fine stretches, as fixed in advance: {st_ci(frozen)} on
  {st['primary']['n_routes']} routes; held-out routes {st_ci(held)} on {st['heldout_ace_2025_26']['n_routes']}. A second way of picking
  the stretches was added after these numbers were seen: {st_ci(second)}.
- **Repeat fines.** {100 * ov['share_repeat_12m']:.1f}% of {ov['n_base']:,} vehicles were fined again within 12 months. The
  comparison planned with the MTA's 9% was dropped after the result was seen, because the 9% measures something else
  (`SPEC.md`, "Changes after freeze", entry 9). The rest is on the page.

## Chosen after seeing numbers

- **COVID months were kept** (`results/design/summary.json`) after both versions had been run on the ten design routes: {pct(v['design_sample_not_for_verdict']['post_e0_11_pct']['est'])} with them,
  {ci(dc)} without. In the main result it makes no difference (row R4).
- **The rule for cutting a route's series was replaced** after the first draft's mileage rule cut 151 of 364 routes. The
  first rule is row R12.
- The minimum of 3 comparison routes and the 5% congestion-zone share were kept as drafted. The rule that moves a start date
  earlier when 50 records come before it was narrowed to issued fines; with that, no start date moves.
- After the main result was seen: the twelve entries under "Changes after freeze". One moved a label, the 2022-23
  group's, from "no" to "no, slower". The others changed
  side figures, added checks or corrected text; none moves the main result.

## Named in advance and not done

- A second comparison inside the congestion zone only. Section 2 of `SPEC.md` names it as a use of the hourly file; it was
  never defined further and never run.
"""]
    return "".join(out)


def main(argv: list[str]) -> int:
    text = build()
    if "--check" in argv:
        same = OUT.exists() and OUT.read_text(encoding="utf-8") == text
        print("REGISTERED.md " + ("matches the result files" if same else "does NOT match the result files"))
        return 0 if same else 1
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
