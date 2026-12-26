# Where every number in README.md comes from

One row per number, in the order the README gives them. "File" is a committed file; "Where" is the key, row or
section; "In the file" is the value as stored; the last column is the rounding or arithmetic between the two.
Percent values in the JSON files are already percent (`100 * (exp(x) - 1)` of the log-point estimate, rounded to
2 places by the code that wrote them). A number that appears twice in the README is listed once.

Short names: **V** = `results/verdict.json`; **R** = `results/robust/summary.json`;
**C** = `results/corridors/summary.json`; **S** = `results/stretches/summary.json`;
**CS** = `results/confirm/summary.json`; **ATT** = `results/confirm/att_AB_primary.csv`;
**ATTH** = `results/heldout/att_H_primary.csv`; **RT** = `docs/REDTEAM-2026-12-15.md`;
RT was written by an AI session, "the red-team session" in the README. The README calls the set V names `verdict_set_A_plus_B` "both groups together". In R, **sens** =
`sensitivity_after_breaker_round1`.

## The answer line and the chart

| In the README | File | Where | In the file | Rounding or arithmetic |
|---|---|---|---|---|
| on 23 of the 24 routes | V | `verdict_set_A_plus_B.n_events_with_post_estimates`, `.n_events` | 23, 24 | none; S46 has no estimate |
| sped up 0.0% more | V | `verdict_set_A_plus_B.post_e0_11_pct.est` | -0.02 | 1 place; shown without a sign because it rounds to zero |
| interval -0.9% | V | `...post_e0_11_pct.lo` | -0.88 | 1 place |
| to +1.0% | V | `...post_e0_11_pct.hi` | 1.02 | 1 place |
| "not by more than about 1%" | V | same `hi` | 1.02 | the top of the interval, to the nearest whole percent |
| "+0.6% and +1.3%", "up to +1.9%" (tops of the interval under other comparison choices) | `results/robust/summary.json`, `results/corridors/summary.json` | lowest top: controls 12 months or more from their own cameras, +0.59; highest top among comparison choices: either kind of enforced corridor dropped (`AB_R13c_neither`), +1.29; straight-line trend on months -12 to -4 removed, +1.94 | rounded to one decimal | the rows of the "Other checks" table |
| "No" | V | `verdict_set_A_plus_B.verdict` | "no" | none |
| chart axis -24 to +20 | ATT | column `e`, rows with an estimate | first -24, last 20 | rows 21 to 24 have `n_events` 0 and are not drawn |
| chart axis -4% to +4% | `tools/readme_chart.py` | `ax.set_yticks(range(-4, 5, 2))` | tick labels | an axis range, not a result |
| estimate within about 1.2 points of zero every month | ATT | column `att`, largest absolute value (e = -19) | -0.012452 log points | 100 * (exp(-0.012452) - 1) = -1.24, to 1 place |
| interval includes zero in every month from the first fine on, all but two before | ATT | columns `lo`, `hi` | `lo` < 0 < `hi` in all 21 rows e = 0..20; in 22 of the 24 rows e = -24..-1 | the two exceptions are e = -19 (-2.33% to -0.18%) and e = -3 (-0.11% to -0.00%; the comparison month for most routes) |
| dashed lines at +2% and -2% | `SPEC.md` | section 9 | "No: S_post's 95% interval lies inside -2% .. +2%"; "Yes: S_post >= +2%" | a rule, not a result |
| 23 routes at month 0 | ATT | `n_events` at e = 0 | 23 | none |
| 13 at month 11 | ATT | `n_events` at e = 11 | 13 | none |
| falling to 3 in the second year | ATT | `n_events` at e = 20 (last row with an estimate) | 3 | none |

**Results fixed in advance.** `REGISTERED.md` is written from the result files by `checks/registered.py` (its `--check`
compares them). The README's first screen and "Chosen after seeing numbers" quote these:

| In the README | File | Where | In the file | Rounding or arithmetic |
|---|---|---|---|---|
| stretches as fixed in advance: +1.04% (-0.82% to +3.48%) | S | `primary.headline_D_mile_weighted` | 1.04, -0.82, 3.48 | 2 places |
| with the old rule for cutting series: -0.14% | CS | `runs.AB_R12_v0_mileage_splits.summaries_pct.post.est` | -0.14 | none |
| the ten design routes: -1.80% with COVID months, +0.63% without | `results/design/summary.json` | `runs.design_primary`, `runs.design_R4_covid_dropped`: `summaries_pct.post.est` | -1.8, 0.63 | 9 and 6 routes with estimates |

## How it was done

| In the README | File | Where | In the file | Rounding or arithmetic |
|---|---|---|---|---|
| pulled on 2026-12-15 | `data/README.md` | "429/403 status" paragraph | "All pulls for the main result ran on 2026-12-15 between 15:59 and 16:14 UTC"; the later ones ran the same day | none |
| 24 routes | V | `verdict_set_A_plus_B.n_events` | 24 | none |
| 11 under ABLE in 2022-23 | V | `set_A_ABLE_2022_23.n_events` | 11 | years from the key name and `SPEC.md` section 4 |
| 13 under ACE in 2024 | V | `set_B_ACE_2024_new_routes.n_events` | 13 | 11 + 13 = 24 |
| the last month used is October 2025 | `checks/who_is_in_the_average.json` | `last_month_used` | 2025-10-01 | the month's name; the files themselves run to November 2026 |
| 2022-23 routes stood 0.92% below their reference month; against that level +0.05% (-0.68% to +0.82%); had their rise over the nine months -12 to -4 continued, on average 2.80% short of it (-5.33% to -0.44%) | V; R | `set_A_ABLE_2022_23.pre_e-12_-4_pct.est`; `sens.A.pretrend.post_minus_pre_level`; `sens.A.pretrend["linear_trend_fit_e-12_to_-4"]` | -0.92; 0.05, -0.68, 0.82; -2.8, -5.33, -0.44 | a straight line fitted to the nine monthly gaps, carried into months 0 to 11; the average distance from it |
| first cameras in 2022-24 | V | the two key names above | 2022_23 and 2024 | the span of the two groups |
| 23 of them have estimates | V | `verdict_set_A_plus_B.n_events_with_post_estimates` | 23 | none |
| the 24th, S46, has no estimate, for two reasons | `SPEC.md` | section 6, "Settled" note; "Changes after freeze", entry 4 | "Staten Island has only two routes waiting for cameras, so S79+ and S46 get no estimate"; "S46's base month (2024-08) sits inside the fare-free-pilot segment that ends at 2024-09" | S46 is the one verdict-set route among them (section 4, set B) |
| 24 months before to 24 after | CS | `config.e_min`, `config.e_max` | -24, 24 | none |
| at least 3 waiting routes | CS | `config.min_controls` | 3 | none |
| 1,999 bootstrap draws | CS | `config.n_boot` | 1999 | none |
| warning notices for 60 days | CS | `config.warning_days` | 60 | none; sources in `docs/DATES.md` |
| assumed for 21 of these 24 routes; dated for BX41+, Q43 and BX19 | `data/external/dates.csv` | `first_fine` rows of the 24 routes' first cameras | 21 routes read "(derived)"; the rows of 2023-01-17 and 2023-01-27 name an MTA release, opened 2026-12-25 | 24 - 3 = 21 |
| sections 1 to 16 frozen | `SPEC.md` | "## 16. Outputs" is the last numbered section | 16 | none |
| commit `c3b8e5c` | RT | verdict 1 | "v1 c3b8e5c (16:12:01), then confirm and held-out results c15366e (16:12:48)" | `git log` shows the same |
| 16:12:01 and 16:12:48 UTC, 47 seconds apart | RT | verdict 1 | "v1 c3b8e5c (16:12:01), then confirm and held-out results c15366e (16:12:48)"; "The gap is 47 s" | `git log` shows the same times |
| the first ten camera routes, in the design run | `SPEC.md` | section 4, "Design sample" | "the first ten ABLE routes" | none |
| months 0 to 11 | CS | `config.post_window` | [0, 11] | none |
| "yes" needs at least +2% | `SPEC.md` | section 9 | "S_post >= +2%" | none |
| "no" needs the interval inside -2% to +2% | `SPEC.md` | section 9 | "inside -2% .. +2%" | none |
| two placebos | `SPEC.md` | section 10 | 12-months-early and 1 to 5 a.m. | count |
| routes of 2025-26 held out | V | key `held_out_ACE_2025_26` | key name | none |
| Twelve later changes | `SPEC.md` | "Changes after freeze" | entries numbered 1 to 12 | count |
| seven verdicts of the red-team session | RT | numbered verdicts | items 1 to 7 | count |
| ABLE fines for bus lanes only; ACE also for double parking and bus stops | `data/README.md` | section `ki2b-sg5y`, column `program` | "ABLE = Automated Bus Lane Enforcement ... ACE = Automated Camera Enforcement ... which added double-parking and bus-stop" | wording, not a number |

## Reproduce it

| In the README | File | Where | In the file | Rounding or arithmetic |
|---|---|---|---|---|
| Python 3.10 or later | `pyproject.toml` | `requires-python` | ">=3.10" | none |
| each number within 1e-9 | `reproduce.py` | `TOL` | 1e-9 | absolute up to size 1, relative above |
| 13 to 65 minutes; 64 minutes; 17 steps; 13 minutes | none | the last line `python reproduce.py` prints | "17 passed, 0 failed, 3863 s in all" on 2026-12-25; "15 passed, 0 failed, 794 s in all" on 2026-12-23 | 3863 / 60 = 64.4, so "to 65"; 794 / 60 = 13.2; measurements, not committed figures |
| 7.6 million records | `data/manifest.json` | `data/violation_counts_route_month.csv`, `records` | 7597185 | 1 place |
| the red-team session's report counts 99 CSV files; the two folders hold 112 | RT; `results/confirm/`, `results/heldout/` | verdict 3; `*.csv` in the two folders (84 and 28) | "all 99 result CSVs match the committed ones to within 9e-15" | 99 is that session's own count, on the state of commit 8f54d25; 84 + 28 = 112 |

## The result in full

| In the README | File | Where | In the file | Rounding or arithmetic |
|---|---|---|---|---|
| verdict set 24 (23) | V | `verdict_set_A_plus_B.n_events`, `.n_events_with_post_estimates` | 24, 23 | none |
| -0.02%, -0.88% to +1.02%, "no" | V | `verdict_set_A_plus_B.post_e0_11_pct`, `.verdict` | -0.02, -0.88, 1.02, "no" | none |
| ABLE 11 (11) | V | `set_A_ABLE_2022_23.n_events`, `.n_events_with_post_estimates` | 11, 11 | none |
| -0.87%, -1.67% to -0.05%, "no, slower" | V | `set_A_ABLE_2022_23.post_e0_11_pct`, `.verdict` | -0.87, -1.67, -0.05, "no, slower" | none |
| its before-period is not flat: -0.92%, -1.63% to -0.33% | V | `set_A_ABLE_2022_23.pre_e-12_-4_pct`, `.pre_flat` | -0.92, -1.63, -0.33, false | none |
| ACE 2024: 13 (12) | V | `set_B_ACE_2024_new_routes.n_events`, `.n_events_with_post_estimates` | 13, 12 | none |
| +1.08%, -0.53% to +2.65%, "cannot tell" | V | `set_B_ACE_2024_new_routes.post_e0_11_pct`, `.verdict` | 1.08, -0.53, 2.65, "cannot tell" | none |
| add-on +0.76%, -0.07% to +1.64% | V | `addon_ACE_on_ABLE_routes.post_e0_11_pct` | 0.76, -0.07, 1.64 | none |
| held out 45 (19) | V | `held_out_ACE_2025_26.n_events`, `.n_events_with_post_estimates` | 45, 19 | none |
| -0.14%, -0.92% to +0.66%, "no" | V | `held_out_ACE_2025_26.post_e0_11_pct`, `.verdict` | -0.14, -0.92, 0.66, "no" | none |
| frozen field `held_out_agrees` is true | V; `SPEC.md` | `headline.held_out_agrees`; section 9, last bullet | true; "the headline says whether H agrees" | none; RT verdict 6 calls the word too strong |
| ABLE group sat 0.9% below its reference month | V | `set_A_ABLE_2022_23.pre_e-12_-4_pct.est` | -0.92 | 1 place |
| and was rising towards it | `results/confirm/att_A_primary.csv` | column `att`, e = -12 .. -3 | -1.75% at e = -12, -1.86% at -11, -0.26% at -4, -0.06% at -3 (each 100 * (exp(att) - 1)) | direction only |
| ABLE group, level adjustment: +0.05% (-0.68% to +0.82%) | R | `sens.A.pretrend.post_minus_pre_level` | 0.05, -0.68, 0.82 | none; post hoc |
| ABLE group, rise over months -12 to -4 continued: 2.80% short of it (-5.33% to -0.44%) | R | `sens.A.pretrend["linear_trend_fit_e-12_to_-4"]` | -2.8, -5.33, -0.44 | none; post hoc |
| "the first six months or so" | ATTH | `n_events` by `e` | 19 routes at e = 0, 8 at e = 6, 4 at e = 7 | wording from RT verdict 6 |
| of the 19 routes, 8 at month 6 | ATTH | `n_events` at e = 6 | 8 | none |
| 4 at month 7 | ATTH | `n_events` at e = 7 | 4 | none |
| months 8 to 11 rest on one route (BX5) | ATTH; `results/heldout/per_event_H_primary.csv` | `n_events` at e = 8..11; rows with an `att` at e = 8..11 | 1, 1, 1, 1; route BX5 only | none |
| BX5 carries about 40% of the twelve-month average | ATTH; `results/heldout/per_event_H_primary.csv` | `n_events` at e = 0..11; BX5 has a used `att` at every e = 0..11 | 19, 18, 15, 14, 14, 12, 8, 4, 1, 1, 1, 1 | the headline is the plain mean of the 12 monthly means, so one route's weight is the mean of 1/n: (1/19 + 1/18 + 1/15 + 1/14 + 1/14 + 1/12 + 1/8 + 1/4 + 1 + 1 + 1 + 1) / 12 = 0.398 |
| months 0 to 6: -0.41% (-1.45% to +0.47%) | R | `sens.H.post_e0_6` | -0.41, -1.45, 0.47 | none; post hoc |
| before-period -0.34%, -1.21% to +0.44%, flat | V | `verdict_set_A_plus_B.pre_e-12_-4_pct`, `.pre_flat` | -0.34, -1.21, 0.44, true | none |
| months -12 to -4 | CS | `config.pre_window` | [-12, -4] | none |
| placebo 12 months early +0.18%, -0.59% to +0.93%, passes | V | `...placebo_12_months_early_pct`, `..._pass` | 0.18, -0.59, 0.93, true | none |
| 1 to 5 a.m., 15 routes | V; `SPEC.md` | `...overnight_events`; section 5 | 15; "weekday hours 1-4 (1 to 5 a.m.)" | none |
| +0.94%, -0.48% to +2.44%, passes | V | `...placebo_overnight_pct`, `..._pass` | 0.94, -0.48, 2.44, true | none |
| daytime, same file +0.78%, -0.63% to +2.15% | V | `...daytime_same_file_pct` | 0.78, -0.63, 2.15 | none |

## What this does not show

| In the README | File | Where | In the file | Rounding or arithmetic |
|---|---|---|---|---|
| the interval reaches +1.0% | V | `verdict_set_A_plus_B.post_e0_11_pct.hi` | 1.02 | 1 place |
| a planted +1% read "cannot tell" | RT | verdict 5 | "With +1% planted, the interval becomes [+0.11, +2.03], which reads 'cannot tell'" | none; the red team's run, not rerun here |
| about one point from "cannot tell" | V; RT | `hi`; verdict 5 | 1.02; "about one point from flipping" | 2.00 - 1.02 = 0.98 |
| 500 placebo sets | R | `power_placebo_step.n_draws` | 500 | none |
| a true +2.0% read "yes" at most 46.8% of the time | R | `power_placebo_step.steps["+2.0%"].share_yes`; `.rule` | 0.468; "placebos assumed to pass (so 'yes' is an upper bound)" | x 100 |
| a true +2.5% at most 86.6% | R | `power_placebo_step.steps["+2.5%"].share_yes` | 0.866 | x 100 |
| a true 0% read "no" 90.4% of the time | R | `power_placebo_step.steps["+0.0%"].share_no` | 0.904 | x 100 |
| interval widths 1.71 against 1.90 points | RT; R | verdict 5; `power_placebo_step.median_interval_width_pct_points` | "the median interval on the placebo routes is 1.71 points wide, on the real routes 1.90"; 1.71 | 1.90 is also 1.02 - (-0.88) from V |
| a true +1.0% read "no" 57.6% of the time | R | `power_placebo_step.steps["+1.0%"].share_no` | 0.576 | x 100 |
| 55 comparison routes in the first year, 34 of them (62%) on enforced or changed streets | `checks/comparison_routes.json` | `first_year.routes`, `.either`, `.either_pct` | 55, 34, 61.8 | whole percent; made by `python checks/comparison_routes.py`, added 2026-12-23 |
| lanes opened or changed since 2018 | C | `R13.AB_R13b_no_new_lane_controls.rule` | "opened or changed in 2018 or later" | none |
| dropping every such route: +0.13% (-0.80% to +1.29%) | C | `R13.AB_R13c_neither.post_pct`, `.n_waiting_dropped` | 0.13, -0.8, 1.29; 53 | none |
| before-and-after on camera routes -0.11% | R | `mta_style_before_after_AB_pct` | -0.11 | none |
| never-camera routes -0.42% | R | `citywide_trend_AB.citywide_trend_pct` | -0.42 | none |
| +1% over a route can be +5% on a fifth of it | none | arithmetic only | | 1% / (1/5) = 5%; an illustration, not a result (RT, last paragraph) |
| stretches +0.69% (-1.28% to +3.21%) | S | `primary_warning_selection.headline_D_mile_weighted.est_pct`, `.lo_pct`, `.hi_pct` | 0.6917, -1.2825, 3.2128 | 2 places |
| second year: -0.16% (-1.99% to +1.52%), 13 routes falling to 3 | V; ATT | `verdict_set_A_plus_B.post_e12_23_pct`; `n_events` at e = 12 and 20 | -0.16, -1.99, 1.52; 13, 3 | mean of the 9 months with an estimate (`n_e` 9) |
| trend through -12 to -4: -0.43% (-2.60% to +1.94%), "cannot tell" | R | `sens.AB.pretrend["linear_trend_fit_e-12_to_-4"]` | -0.43, -2.6, 1.94, "cannot tell" | none |
| the two other adjustments keep "no" | R | `sens.AB.pretrend.post_minus_pre_level.reading`, `["linear_trend_fit_e-24_to_-4"].reading` | "no", "no" | count |

## Other checks

| In the README | File | Where | In the file | Rounding or arithmetic |
|---|---|---|---|---|
| 30% or more of timepoints shared | R | `R11.rule` | ">= 30% of a route's timepoint stops are timepoints of another camera route" | none |
| the pool of 79, which becomes 65; 14 of it dropped | R | `R11.waiting_routes_before`, `.waiting_routes_after` | 79, 65 | 79 - 65 = 14; the same 14 in `checks/comparison_routes.json`, `pool.shares_30pct_of_stops` |
| 11, 24, 29 and 34 of the 55 | `checks/comparison_routes.json` | `first_year.shares_30pct_of_stops`, `.fixed_camera_street`, `.lane_opened_or_changed_since_2018`, `.either` | 11, 24, 29, 34 | none |
| -0.10%, -0.97% to +0.90% | R | `R11.result.summaries_pct.post` | -0.1, -0.97, 0.9 | none |
| 3 months: -0.07%, -0.91% to +0.93%, no | R | `sens.AB.control_anticipation.months_3` | -0.07, -0.91, 0.93, "no" | none |
| 6 months: -0.02%, -0.86% to +0.97%, no | R | `sens.AB.control_anticipation.months_6` | -0.02, -0.86, 0.97, "no" | none |
| 12 months: -0.23%, -1.00% to +0.59%, no | R | `sens.AB.control_anticipation.months_12` | -0.23, -1.0, 0.59, "no" | none |
| fixed-camera streets, 42 of the pool: 0.00%, -0.86% to +1.10%, no | C | `R13.AB_R13a_no_fixed_camera_controls.post_pct`, `.n_waiting_dropped`, `.class` | 0.0, -0.86, 1.1; 42; "no" | none |
| lanes since 2018, 42 of the pool: -0.01%, -0.90% to +1.06%, no | C | `R13.AB_R13b_no_new_lane_controls` (same fields) | -0.01, -0.9, 1.06; 42; "no" | none |
| either, 53 of the pool: +0.13%, -0.80% to +1.29%, no | C | `R13.AB_R13c_neither` (same fields) | 0.13, -0.8, 1.29; 53; "no" | none |
| level: +0.32%, -0.41% to +1.19%, no | R | `sens.AB.pretrend.post_minus_pre_level` | 0.32, -0.41, 1.19, "no" | none |
| trend -24 to -4: +0.04%, -1.29% to +1.58%, no | R | `sens.AB.pretrend["linear_trend_fit_e-24_to_-4"]` | 0.04, -1.29, 1.58, "no" | none |
| trend -12 to -4: -0.43%, -2.60% to +1.94%, cannot tell | R | `sens.AB.pretrend["linear_trend_fit_e-12_to_-4"]` | -0.43, -2.6, 1.94, "cannot tell" | none |
| held-out, 3 months, 14 routes: -0.77%, -1.76% to +0.11%, no | R | `sens.H.control_anticipation.months_3` | -0.77, -1.76, 0.11; `n_events_post` 14; "no" | none |
| held-out, 6 months, 8 routes: -1.40%, -2.24% to -0.67%, cannot tell | R | `sens.H.control_anticipation.months_6` | -1.4, -2.24, -0.67; `n_events_post` 8; "cannot tell" | none |
| stretches, frozen selection: +1.04%, -0.82% to +3.48% | S | `primary.headline_D_mile_weighted.est_pct`, `.lo_pct`, `.hi_pct` | 1.0422, -0.8159, 3.4838 | 2 places |
| stretches, warning months: +0.69%, -1.28% to +3.21% | S | `primary_warning_selection.headline_D_mile_weighted` | 0.6917, -1.2825, 3.2128 | 2 places |
| "interval includes zero" (both stretch rows) | S | the `lo_pct` and `hi_pct` above | below and above zero | the README's own reading; the file gives no label |
| 500 times | R | `R10_placebo_in_space.n_draws` | 500 | none |
| 95% fall between -0.81% and +0.82% | R | `R10_placebo_in_space.fake_post_pct_quantiles["0.025"]`, `["0.975"]` | -0.81, 0.82 | the 2.5th and 97.5th percentiles hold the middle 95% |
| the real -0.02% | R | `R10_placebo_in_space.real_post_pct` | -0.02 | none |

## Data sources and terms

| In the README | File | Where | In the file | Rounding or arithmetic |
|---|---|---|---|---|
| 114,520; 126,236; 336; 8,291; 103; 29,644; 135,142; 210 rows | the files named beside them | number of data rows | the same | counted by `tests/test_terms_table.py` |
| 11,565; 1,132; 318; 4,068; 280; 2,965; 87 rows | the files named beside them | number of data rows | the same | counted by `tests/test_terms_table.py` |
| 12 PDFs, six metadata files | `data/metadata/` | rows of `DOCUMENTS.md`; `*.json` | 12; 6 | count |
| "Yes", "Cannot tell", "seen live", "unverified" | none | a reading of the terms pages on 2026-12-23 | | a judgement, not a figure in a file |

## Tests

| In the README | File | Where | In the file | Rounding or arithmetic |
|---|---|---|---|---|
| 250 tests pass, none skipped | none | the last line `python -m pytest -q tests/` prints | 250 passed | none |
| Ubuntu, Python 3.12 | `.github/workflows/tests.yml` | `runs-on`, `python-version` | ubuntu-latest, "3.12" | none |
| Figures in the screenshot `docs/img/page.png` (0.0%, -0.9% to +1.0%; -0.87%, +1.08%, +1.04% and their intervals; 34 of the 55; 23 and 19 routes; ±2%) | `dist/index.html`, built by `src/nbc/page.py` from V, S and `checks/comparison_routes.json` | top of the page | the same values as the rows above | none |
| 1280 by 1475 pixels, 2026-12-25; six links to data.ny.gov | `docs/img/page.png`; `dist/index.html` | image size; every `href` in the page | 1280 x 1475; 6 `href`, all `https://data.ny.gov/d/...`, no `src=`, `fetch(` or `@import` to an outside address | counted 2026-12-25 |

## Added on 2026-12-25

`checks/who_is_in_the_average.py` writes the first file below from committed result files, and `checks/random_draws.py` writes `checks/random_draws.json`. Both are exploratory and change no result.

| In the README | File | Where | In the file | Rounding or arithmetic |
|---|---|---|---|---|
| 55% of the average rests on the routes of 2022-23 | `checks/who_is_in_the_average.json` | `weight_pct_by_group["2022-23"]` | 55 | whole percent; a route in one month weighs 1 / (12 x routes in that month) |
| Manhattan 2%; three routes, two months each; the Bronx and Brooklyn 78% | `checks/who_is_in_the_average.json` | `weight_pct_by_borough.Manhattan`, `months_per_manhattan_route`, `weight_pct_bronx_and_brooklyn` | 2; 2, 2, 2; 78 | whole percent |
| 18 of the 23 camera routes on streets with city fixed cameras | `checks/who_is_in_the_average.json` | `camera_routes_on_streets_with_fixed_cameras`, `routes` | 18, 23 | the same matching as for the comparison routes; some matches are unsure (`results/corridors/README.md`) |
| 8 different months; the 12 of 2024 in one, measured from August 2024 | `checks/who_is_in_the_average.json` | `start_months`, `routes_of_2024`, `reference_months_of_the_2024_group` | 8 and 1; 12; 2024-08-01 | September 2024 is `camera_month` in `results/confirm/per_event_AB_primary.csv` |
| roughly -1.6% to +1.6%; gains above about 1.6% | `checks/who_is_in_the_average.json` | `interval_if_each_start_month_is_one_piece` | -1.6, 1.59 | 1 place; the same shortcut by route gives -1.05 to 1.02, close to the published -0.88 to 1.02 |
| 36% to 44% of the length; +1.8% to +2.2% over a whole route | `checks/who_is_in_the_average.json` | `bus_lanes.covered_part`, `bus_lanes.whole_stretch` | 36 and 1.76; 44 and 2.17 | 1 place for the gains |
| none of the held-out routes with estimates is a Manhattan route | `checks/who_is_in_the_average.json` | `held_out_routes_by_borough` | Bronx 8, Brooklyn 6, Queens 5 | borough as the MTA files the route; `data/route_segments.csv.gz` has the BX7 at Broadway and W 207 St and the BX19 at W 145 St and Broadway, both in Manhattan |
| 2024 group: +0.89% (-0.42% to +2.46%) and +2.03% (-1.38% to +5.59%), both "cannot tell" | R | `sens.B.pretrend.post_minus_pre_level`, `["linear_trend_fit_e-12_to_-4"]` | 0.89, -0.42, 2.46; 2.03, -1.38, 5.59; "cannot tell" | none; post hoc |
| +5% above every interval in the table under "The result in full" | V | `hi` of the five `post_e0_11_pct` | 1.02, -0.05, 2.65, 1.64, 0.66 | the highest is 2.65 |
| the MTA's +5%, and what the reports say it covers | `docs/PRIOR-ART.md` | "What the MTA's 5% covers" | the quotes | other authors' words; pages opened 2026-12-25 |
| five Manhattan routes among the first ten | `SPEC.md` | section 4, "Design sample" | M15+, M14+, M23+, M34+, M86+ | count |
| lanes listed as of April 2026 | `data/README.md` | the section on `ycrg-ses3` | the source's last update | none |
| averaging each route first: -0.70% (-1.65% to +0.26%) and +0.26% (-1.69% to +2.24%) | R | `sens.A.route_first_mean`, `sens.B.route_first_mean` | -0.70, -1.65, 0.26; 0.26, -1.69, 2.24 | none; post hoc |
| the recount's 835 values and 0.05 points | none | another AI session's report of 2026-12-25; its program is not in the repository | 835 of 835 equal; the largest gap at an interval's end is 0.05 | none |
| 14 of 200 other random draws drop "slower" | `checks/random_draws.json` | `top_reaches_zero`, `other_seeds` | 14, 200 | none; seeds 1 to 200 |
