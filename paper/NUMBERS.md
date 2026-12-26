# NUMBERS: where every number in `paper.md` comes from

One row per number, or per group of numbers that sit together, grouped by the file that holds them. Paths are from the repository root. A script opened each file again after the text was final, found the value named here, and compared it with the number as written.

**Proof levels.** "Fixture-proven", "seen on the data", "seen live" and "unverified", as the repository uses them. "Set by rule" marks a chosen threshold, window or definition: it is a choice, not a finding. What narrows a level is in the note: a run by a review session (an AI session, see section 4.6 of the paper), a made-up effect. "Unverified" is used for other authors' figures and for statements that no result file here backs.

**Rounding.** Half up, to the digits shown. Percent values in `results/verdict.json`, `results/robust/summary.json` and `results/corridors/summary.json` are stored as percents with two decimals.

**Not in the table.** Section, figure, table and reference numbers; route names; dataset, commit and file names; commands and addresses; the publication years in section 2 and the details in the reference list, which are as given in `docs/PRIOR-ART.md`. The one claim marked "fixture-proven" (section 4.3, `tests/test_estimator.py`, `test_1_constant_effect_recovered` and the tests after it) carries no number.


## `results/verdict.json`

| Number as written | Sentence | Key, row or place | Value there | Proof level | Note |
|---|---|---|---|---|---|
| 0.0% | weekday buses in the first year of fines sped up 0.0% more than buses on same-borough routes still waiting for cameras on their buses (and 1 more) | `verdict_set_A_plus_B.post_e0_11_pct.est` | -0.02 | seen on the data | one decimal, as the README rounds; no sign because it rounds to zero |
| -0.9%; +1.0% | The 95% interval runs from -0.9% to +1.0%. | `verdict_set_A_plus_B.post_e0_11_pct.lo`, `.hi` | -0.88, 1.02 | seen on the data | one decimal |
| 23 of the 24 routes; 2022-24 | On 23 of the 24 routes that got their first cameras in 2022-24 | `verdict_set_A_plus_B.n_events_with_post_estimates`, `.n_events`; the two group names | 23, 24; 2022_23 and 2024 | seen on the data |  |
| 1%; one percent | No, not by more than about 1%. (and 1 more) | `verdict_set_A_plus_B.post_e0_11_pct.hi` | 1.02 | seen on the data | top of the interval, nearest whole percent |
| -0.02%; -0.88% to +1.02% | table row: Both groups together (the main result) / 23 of 24 / -0.02% / -0.88% to +1.02% / no | `verdict_set_A_plus_B.post_e0_11_pct` (est, lo, hi) | -0.02, -0.88, 1.02 | seen on the data |  |
| -0.02% | The real -0.02% is ordinary among them. | `verdict_set_A_plus_B.post_e0_11_pct.est` | -0.02 | seen on the data | also `R10_placebo_in_space.real_post_pct` in `results/robust/summary.json` |
| 1.90 | "At most" is there for two reasons: the false-alarm tests are assumed to pass, and the made-up intervals are narrower than the real one (1.71 points against 1.90). | `verdict_set_A_plus_B.post_e0_11_pct`, hi minus lo | 1.02 - (-0.88) = 1.90 | seen on the data | arithmetic; `docs/REDTEAM-2026-12-15.md`, verdict 5, gives the same |
| -0.87%; -1.67% to -0.05% | table row: The 2022-23 group / 11 of 11 / -0.87% / -1.67% to -0.05% / no, slower; but its before-period is not flat (and 1 more) | `set_A_ABLE_2022_23.post_e0_11_pct` (est, lo, hi) | -0.87, -1.67, -0.05 | seen on the data |  |
| +1.08%; -0.53% to +2.65% | table row: The 2024 group / 12 of 13 / +1.08% / -0.53% to +2.65% / cannot tell (and 1 more) | `set_B_ACE_2024_new_routes.post_e0_11_pct` (est, lo, hi) | 1.08, -0.53, 2.65 | seen on the data |  |
| -0.14%; -0.92% to +0.66% | table row: Held out: first cameras in 2025-26 / 19 of 45 / -0.14% / -0.92% to +0.66% / no | `held_out_ACE_2025_26.post_e0_11_pct` (est, lo, hi) | -0.14, -0.92, 0.66 | seen on the data |  |
| 23 of 24 | table row: Both groups together (the main result) / 23 of 24 / -0.02% / -0.88% to +1.02% / no | `verdict_set_A_plus_B.n_events_with_post_estimates`, `.n_events` | 23, 24 | seen on the data |  |
| 11 of 11 | table row: The 2022-23 group / 11 of 11 / -0.87% / -1.67% to -0.05% / no, slower; but its before-period is not flat | `set_A_ABLE_2022_23.n_events_with_post_estimates`, `.n_events` | 11, 11 | seen on the data |  |
| 12 of 13 | table row: The 2024 group / 12 of 13 / +1.08% / -0.53% to +2.65% / cannot tell | `set_B_ACE_2024_new_routes.n_events_with_post_estimates`, `.n_events` | 12, 13 | seen on the data |  |
| 19 of 45 | table row: Held out: first cameras in 2025-26 / 19 of 45 / -0.14% / -0.92% to +0.66% / no | `held_out_ACE_2025_26.n_events_with_post_estimates`, `.n_events` | 19, 45 | seen on the data |  |
| 24 routes | The main result covers 24 routes in two groups. (and 1 more) | `verdict_set_A_plus_B.n_events` | 24 | seen on the data |  |
| 23 | That leaves 23 routes. (and 2 more) | `verdict_set_A_plus_B.n_events_with_post_estimates` | 23 | seen on the data |  |
| 11 routes; 2022-23 | The 2022-23 group, 11 routes: (and 4 more) | `set_A_ABLE_2022_23.n_events`; the years from the key name | 11 | seen on the data | route list and years: `SPEC.md` section 4 |
| 13 routes; 2024 | The 2024 group, 13 routes: (and 5 more) | `set_B_ACE_2024_new_routes.n_events`; the year from the key name; `set_B_ACE_2024_new_routes.pre_flat` is true | 13 | seen on the data | route list and year: `SPEC.md` section 4 |
| 2025-26 | table row: Held out: first cameras in 2025-26 / 19 of 45 / -0.14% / -0.92% to +0.66% / no (and 1 more) | key name `held_out_ACE_2025_26` | 2025_26 | set by rule | `SPEC.md` section 4 |
| 19 with estimates | Of the 19 with estimates, 8 are left at month 6 and 4 at month 7. | `held_out_ACE_2025_26.n_events_with_post_estimates` | 19 | seen on the data |  |
| -0.34%; -1.21% to +0.44% | table row: Before-period, months -12 to -4 / -0.34% / -1.21% to +0.44% / flat | `verdict_set_A_plus_B.pre_e-12_-4_pct` (est, lo, hi) | -0.34, -1.21, 0.44 | seen on the data |  |
| +0.18%; -0.59% to +0.93% | table row: Every date moved 12 months early / +0.18% / -0.59% to +0.93% / passes | `verdict_set_A_plus_B.placebo_12_months_early_pct` (est, lo, hi) | 0.18, -0.59, 0.93 | seen on the data |  |
| +0.94%; -0.48% to +2.44% | table row: Speeds from 1 to 5 a.m., 15 routes / +0.94% / -0.48% to +2.44% / passes | `verdict_set_A_plus_B.placebo_overnight_pct` (est, lo, hi) | 0.94, -0.48, 2.44 | seen on the data |  |
| +0.78%; -0.63% to +2.15% | table row: Daytime speeds, same file and routes / +0.78% / -0.63% to +2.15% / shown beside the night row | `verdict_set_A_plus_B.daytime_same_file_pct` (est, lo, hi) | 0.78, -0.63, 2.15 | seen on the data |  |
| 15 routes | table row: Speeds from 1 to 5 a.m., 15 routes / +0.94% / -0.48% to +2.44% / passes (and 1 more) | `verdict_set_A_plus_B.overnight_events` | 15 | seen on the data |  |
| -0.92%; -1.63% to -0.33% | The 2022-23 group reads "no, slower", but its before-period is not flat: -0.92% (-1.63% to -0.33%). (and, as "0.92% below their reference month", 1 more) | `set_A_ABLE_2022_23.pre_e-12_-4_pct` (est, lo, hi) | -0.92, -1.63, -0.33 | seen on the data |  |
| +0.76%; -0.07% to +1.64% | They show +0.76% (-0.07% to +1.64%). | `addon_ACE_on_ABLE_routes.post_e0_11_pct` (est, lo, hi) | 0.76, -0.07, 1.64 | seen on the data | secondary set; no verdict defined |
| -0.16%; -1.99% to +1.52% | Its average is -0.16% (-1.99% to +1.52%) and it has no verdict. | `verdict_set_A_plus_B.post_e12_23_pct` (est, lo, hi) | -0.16, -1.99, 1.52 | seen on the data | mean of the 9 months with an estimate (`n_e` 9); no verdict defined |
| -1.80%; -3.90% to +0.28% | Set against waiting routes, the nine of those ten that have estimates show -1.80% (-3.90% to +0.28%), which reads "cannot tell". | `design_sample_not_for_verdict.post_e0_11_pct` (est, lo, hi) | -1.8, -3.9, 0.28 | seen on the data | stored as -1.8, -3.9, 0.28; not used for the verdict |
| nine; ten | Set against waiting routes, the nine of those ten that have estimates show -1.80% (-3.90% to +0.28%), which reads "cannot tell". | `design_sample_not_for_verdict.n_events_with_post_estimates`, `.n_events` | 9, 10 | seen on the data |  |

## `results/confirm/att_AB_primary.csv`

| Number as written | Sentence | Key, row or place | Value there | Proof level | Note |
|---|---|---|---|---|---|
| 23 routes at month 0; 13 at month 11; 3 at month 20 | The chart rests on 23 routes at month 0, 13 at month 11 and 3 at month 20. | column `n_events`, rows `e` = 0, 11, 20 | 23, 13, 3 | seen on the data |  |
| 13 reach month 11 | Of the 23 routes, 13 reach month 11. | column `n_events`, row `e` = 11 | 13 | seen on the data |  |
| 13 routes; falling to 3 | The second year rests on 13 routes, falling to 3. | column `n_events`, rows `e` = 12 and 20 | 13, 3 | seen on the data |  |
| 1.2 points | text describing Figure 1: Line chart of the monthly estimate, from 24 months before the first fine to 20 after. The line stays within about 1.2 points of zero in every month. The shaded 95% interval includes zero in every month from the first fine on. | column `att`, largest absolute value (`e` = -19) | -0.012452123524518624 | seen on the data | 100 * (exp(x) - 1) = -1.24% |
| 24 months before; 20 after | text describing Figure 1: Line chart of the monthly estimate, from 24 months before the first fine to 20 after. The line stays within about 1.2 points of zero in every month. The shaded 95% interval includes zero in every month from the first fine on. | column `e`, first and last rows with an estimate | -24, 20 | seen on the data |  |
| every month from the first fine on | text describing Figure 1: Line chart of the monthly estimate, from 24 months before the first fine to 20 after. The line stays within about 1.2 points of zero in every month. The shaded 95% interval includes zero in every month from the first fine on. | columns `lo`, `hi`, rows `e` = 0 to 20 | `lo` < 0 < `hi` in all 21 rows | seen on the data |  |

## `results/heldout/att_H_primary.csv`

| Number as written | Sentence | Key, row or place | Value there | Proof level | Note |
|---|---|---|---|---|---|
| 8 are left at month 6; 4 at month 7 | Of the 19 with estimates, 8 are left at month 6 and 4 at month 7. | column `n_events`, rows `e` = 6, 7 | 8, 4 | seen on the data |  |
| Months 8 to 11; one route | Months 8 to 11 rest on one route, the BX5, which carries about 40% of the twelve-month average. | column `n_events`, rows `e` = 8 to 11 | 1, 1, 1, 1 | seen on the data | the route: `results/heldout/per_event_H_primary.csv`, rows with `used` True at `e` = 8 to 11 |
| about 40% | Months 8 to 11 rest on one route, the BX5, which carries about 40% of the twelve-month average. | column `n_events`, rows `e` = 0 to 11 | mean of 1/n over the 12 months = 0.398 | seen on the data | arithmetic, as in `docs/README-NUMBERS.md`; `docs/BREAKER-ROUND1.md` gives 39.8% |
| first six months or so | Routes set aside for a later check show no gain over their first six months or so either. | column `n_events` | 19 at `e` = 0, 8 at `e` = 6, 4 at `e` = 7 | seen on the data | wording from `docs/REDTEAM-2026-12-15.md`, verdict 6 |

## `results/confirm/summary.json`

| Number as written | Sentence | Key, row or place | Value there | Proof level | Note |
|---|---|---|---|---|---|
| 24 months before; 24 after | Average over camera routes, month by month, from 24 months before the first fine to 24 after. | `config.e_min`, `config.e_max` | -24, 24 | set by rule |  |
| 3 | A camera route needs at least 3 of them in a month, or that month is left empty. (and 2 more) | `config.min_controls` | 3 | set by rule |  |
| 60 | Cameras send warnings for 60 days before fines begin, so month 0 is the month of the camera start date plus 60 days. (and 1 more) | `config.warning_days` | 60 | set by rule | that it is assumed for these routes: `SPEC.md`, "Changes after freeze", entry 3 |
| 1,999 times | The estimate is repeated 1,999 times, each time giving whole routes new random weights. | `config.n_boot` | 1999 | set by rule |  |
| 5% or more | Routes with 5% or more of their miles inside the congestion zone are not used from January 2025. | `config.cbd_share_threshold` | 0.05 | set by rule | share of 2024 weekday miles (`SPEC.md` section 7) |
| 0 to 11 | The headline is the plain average of months 0 to 11. (and 1 more) | `config.post_window` | [0, 11] | set by rule | called "the first year of fines" |
| -12 to -4 | "Flat" means that the interval for months -12 to -4 includes zero. (and 3 more) | `config.pre_window` | [-12, -4] | set by rule |  |
| 95% interval; middle 95% | The 95% interval runs from -0.9% to +1.0%. (and 4 more) | `runs.AB_primary` | percentile interval | set by rule | the 95% level: `SPEC.md` section 8 |
| +1.7%; +0.5% to +2.9% | A standard regression with route and month effects gives +1.7% (+0.5% to +2.9%) on the main routes. | `runs.AB_naive_twfe_static.coef`, `.lo`, `.hi` | 0.01674, 0.00456, 0.02892 | seen on the data | 100 * (exp(x) - 1), one decimal; labelled biased |
| -0.17% to +0.19% | They run from -0.17% to +0.19%, all "no" | `runs.AB_R1_never_too`, `AB_R4_covid_dropped`, `AB_R5_balanced_m12_p11`, `AB_R6_no_coopened_lanes`, `AB_R7_no_borough`, `AB_R8_date_at_camera_start`, `AB_R12_v0_mileage_splits`: `summaries_pct.post` | lowest -0.17 (R5), highest 0.19 (R7); R4 -0.02 and R12 -0.14 are also in section 4.5 | seen on the data | `REGISTERED.md` has all seven |
| -0.11%, -0.94% to +0.81%; +0.03%, -0.88% to +1.15% | Peak hours alone give; off-peak hours | `runs.AB_peak`, `runs.AB_offpeak`: `summaries_pct.post` | -0.11, -0.94, 0.81; 0.03, -0.88, 1.15 | seen on the data |  |

## `results/design/summary.json`

| Number as written | Sentence | Key, row or place | Value there | Proof level | Note |
|---|---|---|---|---|---|
| +3.5%; first ten | On the first ten camera routes, which started in 2019 to 2022, it gives +3.5%. | `runs.design_naive_before_after.estimate`, `.n_events` | 0.034016, 10 | seen on the data | 100 * (exp(x) - 1), one decimal |
| +0.63%; -0.06% to +1.38% | the ten read -1.80% with them and +0.63% (-0.06% to +1.38%) without | `runs.design_R4_covid_dropped.summaries_pct.post` | 0.63, -0.06, 1.38 | seen on the data | 6 of the 10 routes left |
| 151 of 364 | it cut 151 of 364 routes | `SPEC.md`, section 7, "Settled (both rules above)" | "the 25% rule cut 151 of 364 routes" | seen on the data | the author's run, output not committed |

## `results/robust/summary.json`

| Number as written | Sentence | Key, row or place | Value there | Proof level | Note |
|---|---|---|---|---|---|
| +0.6% | Other comparison routes put it between +0.6% and +1.3% | `sensitivity_after_breaker_round1.AB.control_anticipation.months_12.hi` | 0.59 | seen on the data | lowest top in the README's "Other checks" table; one decimal; added later (post hoc) |
| +1.9% | removing a trend from the months before cameras puts it as high as +1.9%. | `sensitivity_after_breaker_round1.AB.pretrend["linear_trend_fit_e-12_to_-4"].hi` | 1.94 | seen on the data | one decimal; added later (post hoc) |
| -0.20%; -1.24% to +0.85% | Counting every route equally instead gives -0.20% (-1.24% to +0.85%), added later. | `sensitivity_after_breaker_round1.AB.route_first_mean` (est, lo, hi) | -0.2, -1.24, 0.85 | seen on the data | a simpler interval (t across routes, ignores noise in the comparison means); added later (post hoc) |
| -0.43%; -2.60% to +1.94% | Carrying forward a straight line fitted to months -12 to -4 gives -0.43% (-2.60% to +1.94%). | `sensitivity_after_breaker_round1.AB.pretrend.linear_trend_fit_e-12_to_-4` (est, lo, hi) | -0.43, -2.6, 1.94 | seen on the data | `reading` is "cannot tell"; added later (post hoc) |
| +0.32%; -0.41% to +1.19% | Two other adjustments keep "no": subtracting the before-period level gives +0.32% (-0.41% to +1.19%), and a line fitted to months -24 to -4 gives +0.04% (-1.29% to +1.58%). | `sensitivity_after_breaker_round1.AB.pretrend.post_minus_pre_level` (est, lo, hi) | 0.32, -0.41, 1.19 | seen on the data | `reading` is "no"; added later (post hoc) |
| +0.04%; -1.29% to +1.58% | Two other adjustments keep "no": subtracting the before-period level gives +0.32% (-0.41% to +1.19%), and a line fitted to months -24 to -4 gives +0.04% (-1.29% to +1.58%). | `sensitivity_after_breaker_round1.AB.pretrend.linear_trend_fit_e-24_to_-4` (est, lo, hi) | 0.04, -1.29, 1.58 | seen on the data | `reading` is "no"; added later (post hoc) |
| +0.04%; -0.88% to +1.16% | Without the two the change is +0.04% (-0.88% to +1.16%), added later. | `sensitivity_after_breaker_round1.AB.without_B62_B26_low_enforcement` (est, lo, hi) | 0.04, -0.88, 1.16 | seen on the data | added later (post hoc) |
| -0.23%; -1.00% to +0.59% | table row: Less than 12 months from their own cameras / not counted / -0.23% / -1.00% to +0.59% / no | `sensitivity_after_breaker_round1.AB.control_anticipation.months_12` (est, lo, hi) | -0.23, -1.0, 0.59 | seen on the data | added later (post hoc) |
| +0.05%; -0.68% to +0.82% | Subtracting the before-period level leaves +0.05% (-0.68% to +0.82%). (and 1 more) | `sensitivity_after_breaker_round1.A.pretrend.post_minus_pre_level` (est, lo, hi) | 0.05, -0.68, 0.82 | seen on the data | added later (post hoc) |
| +0.89%; -0.42% to +2.46%; +2.03%; -1.38% to +5.59% | The same two adjustments, also added later, give +0.89% (-0.42% to +2.46%) and +2.03% (-1.38% to +5.59%): both "cannot tell". (and 2 more) | `sensitivity_after_breaker_round1.B.pretrend.post_minus_pre_level`, `["linear_trend_fit_e-12_to_-4"]` (est, lo, hi, reading) | 0.89, -0.42, 2.46; 2.03, -1.38, 5.59; "cannot tell" | seen on the data | added later (post hoc) |
| -0.70%; -1.65% to +0.26%; +0.26%; -1.69% to +2.24% | Averaging each route first, then the routes, gives -0.70% (-1.65% to +0.26%) for 2022-23 and +0.26% (-1.69% to +2.24%) for 2024 (added later) | `sensitivity_after_breaker_round1.A.route_first_mean`, `.B.route_first_mean` (est, lo, hi) | -0.70, -1.65, 0.26; 0.26, -1.69, 2.24 | seen on the data | added later (post hoc); simpler interval, from the spread between routes |
| 2.80% short; -5.33% to -0.44%; nine months | If their rise over the nine months before cameras (months -12 to -4) had continued, they averaged 2.80% short of it (-5.33% to -0.44%). (and 1 more) | `sensitivity_after_breaker_round1.A.pretrend.linear_trend_fit_e-12_to_-4` (est, lo, hi) | -2.8, -5.33, -0.44 | seen on the data | added later (post hoc) |
| months 0 to 6 | Over months 0 to 6 alone the change is -0.41% (-1.45% to +0.47%), added later. | `sensitivity_after_breaker_round1.H.post_e0_6` | key name `post_e0_6` | set by rule | added later (post hoc) |
| -0.41%; -1.45% to +0.47% | Over months 0 to 6 alone the change is -0.41% (-1.45% to +0.47%), added later. | `sensitivity_after_breaker_round1.H.post_e0_6` (est, lo, hi) | -0.41, -1.45, 0.47 | seen on the data | added later (post hoc) |
| -1.40%; -2.24% to -0.67% | Counting only waiting routes at least 6 months from their own cameras leaves 8 routes and gives -1.40% (-2.24% to -0.67%), which reads "cannot tell" (added later). | `sensitivity_after_breaker_round1.H.control_anticipation.months_6` (est, lo, hi) | -1.4, -2.24, -0.67 | seen on the data | `reading` is "cannot tell"; added later (post hoc) |
| 6 months; 8 routes | Counting only waiting routes at least 6 months from their own cameras leaves 8 routes and gives -1.40% (-2.24% to -0.67%), which reads "cannot tell" (added later). | `sensitivity_after_breaker_round1.H.control_anticipation.months_6.anticipation_months`, `.n_events_post` | 6, 8 | seen on the data | added later (post hoc) |
| -0.10%; -0.97% to +0.90% | table row: Sharing 30% or more of their timed stops with a camera route / 11 / -0.10% / -0.97% to +0.90% / no | `R11.result.summaries_pct.post` (est, lo, hi) | -0.1, -0.97, 0.9 | seen on the data | added later (post hoc) |
| 30% or more | table row: Sharing 30% or more of their timed stops with a camera route / 11 / -0.10% / -0.97% to +0.90% / no | `R11.rule` | >= 30% of a route's timepoint stops are timepoints of another camera route | set by rule | timed stops are the timepoints |
| -0.11% | On the 23 routes of the main result, the plain before-and-after is -0.11%. | `mta_style_before_after_AB_pct` | -0.11 | seen on the data | from the frozen run's `AB_naive_before_after` (`n_events` 23) |
| -0.42% | On routes that never got cameras it is -0.42% over the same months. (and 1 more) | `citywide_trend_AB.citywide_trend_pct` | -0.42 | seen on the data |  |
| 500 times | Camera dates were given 500 times to routes that never got cameras, a made-up effect was added, and the rule was applied. | `R10_placebo_in_space.n_draws`, `power_placebo_step.n_draws` | 500, 500 | set by rule | added later (post hoc) |
| 0%; 0.0%; 9.6%; 90.4% | table row: 0% / 0.0% / 9.6% / 90.4% | `power_placebo_step.steps["+0.0%"]`, `share_yes`, `share_cannot_tell`, `share_no` | 0.0, 0.096, 0.904 | seen on the data | made-up effect added; x 100; the made-up size is set by rule; added later (post hoc) |
| +1.0%; 1.2%; 41.2%; 57.6% | table row: +1.0% / 1.2% / 41.2% / 57.6% | `power_placebo_step.steps["+1.0%"]`, `share_yes`, `share_cannot_tell`, `share_no` | 0.012, 0.412, 0.576 | seen on the data | made-up effect added; x 100; the made-up size is set by rule; added later (post hoc) |
| +1.5%; 12.0%; 70.0%; 18.0% | table row: +1.5% / 12.0% / 70.0% / 18.0% | `power_placebo_step.steps["+1.5%"]`, `share_yes`, `share_cannot_tell`, `share_no` | 0.12, 0.7, 0.18 | seen on the data | made-up effect added; x 100; the made-up size is set by rule; added later (post hoc) |
| +2.0%; 46.8%; 51.2%; 2.0% | table row: +2.0% / 46.8% / 51.2% / 2.0% | `power_placebo_step.steps["+2.0%"]`, `share_yes`, `share_cannot_tell`, `share_no` | 0.468, 0.512, 0.02 | seen on the data | made-up effect added; x 100; the made-up size is set by rule; added later (post hoc) |
| +2.5%; 86.6%; 13.2%; 0.2% | table row: +2.5% / 86.6% / 13.2% / 0.2% | `power_placebo_step.steps["+2.5%"]`, `share_yes`, `share_cannot_tell`, `share_no` | 0.866, 0.132, 0.002 | seen on the data | made-up effect added; x 100; the made-up size is set by rule; added later (post hoc) |
| +3.0%; 95.2%; 4.8%; 0.0% | table row: +3.0% / 95.2% / 4.8% / 0.0% | `power_placebo_step.steps["+3.0%"]`, `share_yes`, `share_cannot_tell`, `share_no` | 0.952, 0.048, 0.0 | seen on the data | made-up effect added; x 100; the made-up size is set by rule; added later (post hoc) |
| +2.5%; +1% | 5.7 The design could see about +2.5%, not +1% (and 1 more) | `power_placebo_step.steps["+2.5%"].share_yes` | 0.866 | seen on the data | made-up effect added; a reading of Table 4; +1% is read "yes" 1.2% of the time |
| +2% it asks for | So the design would usually have caught +2.5% and would often have missed the +2% it asks for. | `power_placebo_step.steps["+2.0%"].share_yes` | 0.468 | seen on the data | made-up effect added; missed at least 53.2% of the time |
| +1.0% | A true +1.0% reads "no" more often than not. | `power_placebo_step.steps["+1.0%"].share_no` | 0.576 | seen on the data | made-up effect added |
| 1.71 | "At most" is there for two reasons: the false-alarm tests are assumed to pass, and the made-up intervals are narrower than the real one (1.71 points against 1.90). | `power_placebo_step.median_interval_width_pct_points` | 1.71 | seen on the data | added later (post hoc) |
| 95%; -0.81%; +0.82% | With no effect added, 95% of these made-up results fall between -0.81% and +0.82%. | `R10_placebo_in_space.fake_post_pct_quantiles["0.025"]`, `["0.975"]` | -0.81, 0.82 | seen on the data | 2.5th and 97.5th percentiles; added later (post hoc) |

## `results/corridors/summary.json`

| Number as written | Sentence | Key, row or place | Value there | Proof level | Note |
|---|---|---|---|---|---|
| +1.3% | Other comparison routes put it between +0.6% and +1.3% | `R13.AB_R13c_neither.post_pct.hi` | 1.29 | seen on the data | highest top among the README's comparison choices; one decimal; added later (post hoc) |
| 0.00%; -0.86% to +1.10% | table row: On streets with fixed cameras / 24 / 0.00% / -0.86% to +1.10% / no | `R13.AB_R13a_no_fixed_camera_controls.post_pct` (est, lo, hi) | 0.0, -0.86, 1.1 | seen on the data | `class` is "no"; added later (post hoc) |
| -0.01%; -0.90% to +1.06% | table row: On bus lanes opened or changed since 2018 / 29 / -0.01% / -0.90% to +1.06% / no | `R13.AB_R13b_no_new_lane_controls.post_pct` (est, lo, hi) | -0.01, -0.9, 1.06 | seen on the data | `class` is "no"; added later (post hoc) |
| +0.13%; -0.80% to +1.29% | table row: Either of the two / 34 / +0.13% / -0.80% to +1.29% / no | `R13.AB_R13c_neither.post_pct` (est, lo, hi) | 0.13, -0.8, 1.29 | seen on the data | `class` is "no"; added later (post hoc) |
| +0.87%; -0.24% to +2.47% | They come out at +0.87% (-0.24% to +2.47%), too few routes to say more (added later). | `R13.AB_R13d_lane_change_near_first_fine.post_pct` (est, lo, hi) | 0.87, -0.24, 2.47 | seen on the data | `class` is "cannot tell"; added later (post hoc) |
| Five | Five of the main routes had lanes opened or changed in the year of their first fine or the year before. | `R13.AB_R13d_lane_change_near_first_fine.n_events` | 5 | seen on the data |  |
| three; 2 of their 7 | The second and third rows rest on fewer comparisons: in each, three Queens camera routes keep 2 of their 7 first-year months. | `R13.AB_R13b_no_new_lane_controls.events_losing_post_cells`, `R13.AB_R13c_neither.events_losing_post_cells` | Q5, Q53+, Q69: [7, 2] each, in both | seen on the data |  |
| 2 of 85; 5 were unsure | In a hand check by the matching's own author, 2 of 85 matches that set a flag were wrong and 5 were unsure. | `matching_errors.hand_check.waiting_flag_setting`, `n`, `verdicts` | 85; correct 78, unsure 5, wrong 2 | seen on the data | checked by the author of the matching, without route maps |
| 2018 | 55 routes serve as comparison routes, and 34 (62%) run on streets with fixed city cameras or on bus lanes opened or changed since 2018 If cameras changed driving across the whole city, this method would not see it. (and 2 more) | `parameters.LANE_CHANGE_FROM` | 2018 | set by rule |  |

## `results/stretches/summary.json`

| Number as written | Sentence | Key, row or place | Value there | Proof level | Note |
|---|---|---|---|---|---|
| +1.04%; -0.82% to +3.48% | Inside routes: +1.04% (-0.82% to +3.48%), cannot tell. (and 1 more) | `primary.headline_D_mile_weighted.est_pct`, `.lo_pct`, `.hi_pct` | 1.04, -0.82, 3.48 | seen on the data | as fixed in advance |
| +0.69%; -1.28% to +3.21% | A second way of picking the stretches, by warnings, was added after that was seen and gives +0.69% (-1.28% to +3.21%). | `primary_warning_selection.headline_D_mile_weighted.est_pct`, `.lo_pct`, `.hi_pct` | 0.6917, -1.2825, 3.2128 | seen on the data | two decimals; added later (post hoc) |
| 12 routes | The one test inside routes, on 12 routes, compares the stretches | `primary.n_routes` | 12 | seen on the data |  |

## `checks/comparison_routes.json`

| Number as written | Sentence | Key, row or place | Value there | Proof level | Note |
|---|---|---|---|---|---|
| 55 | Of the 55 routes used for comparison, 34 (62%) run on streets with fixed city cameras (and 4 more) | `first_year.routes` | 55 | seen on the data | a count added after review |
| 34 | Of the 55 routes used for comparison, 34 (62%) run on streets with fixed city cameras or on bus lanes opened or changed since 2018 (and 2 more) | `first_year.either` | 34 | seen on the data |  |
| 62% | Of the 55 routes used for comparison, 34 (62%) run on streets with fixed city cameras or on bus lanes opened or changed since 2018 | `first_year.either_pct` | 61.8 | seen on the data | whole percent |
| 24 | Of the 55 comparison routes in the first year, 24 run on streets with fixed cameras and 29 on bus lanes opened or changed since 2018. (and 2 more) | `first_year.fixed_camera_street` | 24 | seen on the data |  |
| 29 | Of the 55 comparison routes in the first year, 24 run on streets with fixed cameras and 29 on bus lanes opened or changed since 2018. (and 1 more) | `first_year.lane_opened_or_changed_since_2018` | 29 | seen on the data |  |
| 11 | table row: Sharing 30% or more of their timed stops with a camera route / 11 / -0.10% / -0.97% to +0.90% / no | `first_year.shares_30pct_of_stops` | 11 | seen on the data |  |
| 5 to 16; 13 | In the first year each comparison uses 5 to 16 routes, with a median of 13. | `first_year_cells.routes_min`, `.routes_max`, `.routes_median` | 5, 16, 13.0 | seen on the data |  |

## `SPEC.md`

| Number as written | Sentence | Key, row or place | Value there | Proof level | Note |
|---|---|---|---|---|---|
| +2% | Yes: a gain of at least +2%, an interval that excludes zero, a flat before-period, and two false-alarm tests that pass. | section 9, "Yes" | "S_post >= +2%, its 95% interval excludes zero" | set by rule |  |
| -2%; +2% | No: the whole interval lies between -2% and +2%. (and 1 more) | section 9, "No" | "S_post's 95% interval lies inside -2% .. +2%" | set by rule |  |
| 12 months early | One moves every date 12 months early. (and 1 more) | section 10 | "b, s, f all moved 12 months earlier" | set by rule |  |
| 1 to 5 a.m. | The other uses speeds from 1 to 5 a.m. (and 1 more) | section 5 | "weekday hours 1-4 (1 to 5 a.m.)" | set by rule |  |
| two false-alarm tests | It found none that runs either of the two false-alarm tests used here. (and 2 more) | section 10 | "Twelve months early" | set by rule | and "1 to 5 a.m."; counted |
| month 0 | Cameras send warnings for 60 days before fines begin, so month 0 is the month of the camera start date plus 60 days. | section 3 | "first-fine month (event time 0): the month of implementation date + 60 days" | set by rule |  |
| -15 to -4 | A plain before-and-after sets months 0 to 11 against months -15 to -4, with no comparison routes. | section 11 | "mean log speed e = 0..11 minus e = -15..-4" | set by rule |  |
| -24 to -4 | Two other adjustments keep "no": subtracting the before-period level gives +0.32% (-0.41% to +1.19%), and a line fitted to months -24 to -4 gives +0.04% (-1.29% to +1.58%). | "Changes after freeze", entry 5 | "fitted on e = -12..-4 and -24..-4" | set by rule | added later (post hoc) |
| 12 months | table row: Less than 12 months from their own cameras / not counted / -0.23% / -1.00% to +0.59% / no | "Changes after freeze", entry 12 | "at least 3, 6, or 12 months before their own camera start" | set by rule | added later (post hoc) |
| 1 to 16 | The question, the groups, the comparison rule, the estimator, the headline window and the thresholds were frozen in `SPEC.md`, sections 1 to 16. | headings | "## 16. Outputs" | set by rule | the last numbered section |
| first ten camera routes; Those ten | The open choices, such as the minimum of 3 comparison routes, were settled on the first ten camera routes. (and 2 more) | section 4 | "the first ten ABLE routes by implementation date" | set by rule |  |
| Twelve | Twelve changes and added checks are logged at the end of `SPEC.md`. | "Changes after freeze" | entries numbered 1 to 12 | seen on the data | counted |
| one label; "no" to "no, slower" | The change moved one label: the 2022-23 group went from "no" to "no, slower". | "Changes after freeze", entry 1 | "set A changes from "no" to "no, slower"; nothing else" | seen on the data |  |
| -0.18%; +0.12% | Other datings move the result between -0.18% and +0.12%. | "Changes after freeze", entry 3 | "move the headline between -0.18% and +0.12%" | seen on the data | a review session's run, output not committed; +0.12% is also `runs.AB_R8_date_at_camera_start` in `results/confirm/summary.json` |
| January 2025 | Routes with 5% or more of their miles inside the congestion zone are not used from January 2025. | section 7 | "(from 2025-01-05)" | set by rule |  |
| 2022 | No comparison crosses the Bronx redesign of 2022, the Queens redesign of 2025 or the start or end of the fare-free trial. | section 7 | "Bronx redesign 2022-06" | unverified | outside date; sources in `docs/DATES.md` section 3 were seen as search summaries |
| 2025 | No comparison crosses the Bronx redesign of 2022, the Queens redesign of 2025 or the start or end of the fare-free trial. | section 7 | "the months 2025-06 to 2025-09 are dropped" | unverified | outside date; `docs/DATES.md` section 2 marks its sources as opened |
| 2019 to 2022 | On the first ten camera routes, which started in 2019 to 2022, it gives +3.5%. | section 4, with the start dates in `data/treatment.csv` | "M15+, B44+, M14+, B46+, M23+, M34+, M86+, Q44+, S79+, BX12+" | seen on the data | M15+ 2019-10-07; BX12+ 2022-11-18 |

## `data/README.md`

| Number as written | Sentence | Key, row or place | Value there | Proof level | Note |
|---|---|---|---|---|---|
| 15 December 2026 | All tables were pulled on 15 December 2026. (and 1 more) | "429/403 status"; the later pulls in the last two sections | "All pulls for the main result ran on 2026-12-15" | seen on the data | the later pulls of the same day are dated in the Queens and DOT sections |
| October 2019; December 2026 | table row: MTA camera routes, [`ki2b-sg5y`](https://data.ny.gov/d/ki2b-sg5y) / camera start dates / October 2019 to December 2026 / Yes, [OPEN-NY terms](https://data.ny.gov/download/77gx-ii52) (seen live) | section 2, table, `treatment.csv` | "2019-10-07 to 2026-12-07" | seen on the data |  |
| January 2019; November 2026 | table row: MTA bus speeds, [`cudb-vcni`](https://data.ny.gov/d/cudb-vcni) / the outcome: weekday miles and hours by route and month / January 2019 to November 2026 / Yes, same terms (seen live) | section 2, table, `speeds_route_month.csv.gz` | "2019-01 to 2026-11, 95 months" | seen on the data |  |
| January 2023; November 2026 | table row: MTA speeds by hour, [`r6db-kkzj`](https://data.ny.gov/d/r6db-kkzj) / the night-time test; each route's share inside the congestion zone / January 2023 to November 2026 / Yes, same terms (seen live) (and 1 more) | section 2, table, `hourly_route_month.csv.gz` | "2023-01 to 2026-11, 47 months" | seen on the data |  |
| from 2023 | table row: MTA speeds by stretch, [`58t6-89vi`](https://data.ny.gov/d/58t6-89vi) and [`kufs-yh3x`](https://data.ny.gov/d/kufs-yh3x) / later checks: inside routes, shared stops, the Queens redesign / from 2023 / Yes, same terms (seen live) | section 1, heading of `58t6-89vi` | "58t6-89vi (2023-2024, static) and kufs-yh3x (2025 onward)" | seen on the data |  |
| October 2019; 8 December 2026 | table row: MTA camera violations, [`kh8p-hcbm`](https://data.ny.gov/d/kh8p-hcbm) / checks on start dates; the check inside routes / October 2019 to 8 December 2026 / Yes, same terms (seen live); only counts are committed | section 2, table, `violation_counts_route_month.csv` | "2019-10 to 2026-12 (to 12-08)" | seen on the data |  |
| April 2026 | table row: NYC DOT bus lanes, [`ycrg-ses3`](https://data.cityofnewyork.us/d/ycrg-ses3) / later checks: which waiting routes run on enforced or changed streets / last updated April 2026 / Yes, by the [NYC Open Data FAQ](https://www.nyc.gov/opendata/get-started/FAQs) (seen live); the dataset's own licence field is empty | DOT section | "rows last updated 2026-04-06" | seen on the data |  |

## `README.md`

| Number as written | Sentence | Key, row or place | Value there | Proof level | Note |
|---|---|---|---|---|---|
| 23 December 2026 | The terms were read on 23 December 2026; this is a careful reading, not legal advice. | "Data sources and terms" | "The terms were read on 2026-12-23" | seen live | each source's own level is in the table |
| 16:12:01; 16:12:48; 47 seconds; 15 December 2026 | The design was frozen in commit `c3b8e5c` at 16:12:01 UTC on 15 December 2026. (and 2 more) | "Spec before result"; also `docs/REDTEAM-2026-12-15.md`, verdict 1; `git log` | "16:12:48 UTC, 47 seconds later" | seen on the data | the commit times themselves were read again with `git log` |
| 5% on a fifth; 1% | A gain of 5% on a fifth of a route is 1% over the whole route. | "What this does not show" | "A +1% gain over a whole route can be +5% on a fifth of it" | set by rule | an illustration by arithmetic, not a result |

## `docs/REDTEAM-2026-12-15.md`

| Number as written | Sentence | Key, row or place | Value there | Proof level | Note |
|---|---|---|---|---|---|
| +1% | When that session planted a true +1% in the camera routes' speeds, the rule read "cannot tell". | verdict 5 | "With +1% planted, the interval becomes [+0.11, +2.03], which reads "cannot tell"" | seen on the data | the review session's report |
| one point | So the "no" is about one point from "cannot tell". | verdict 5 | "is about one point from flipping" | seen on the data | the review session's report; also 2.00 - 1.02 = 0.98 |

## `docs/BREAKER-ROUND1.md`

| Number as written | Sentence | Key, row or place | Value there | Proof level | Note |
|---|---|---|---|---|---|
| 835 | Another rebuilt the estimate from the text of the specification, without this project's code, and matched all 835 route-by-month values (`docs/BREAKER-ROUND1.md`). | "What held up", item 1 | "They match all 835 defined cells" | seen on the data | the review session's report |
| most of their first year | The B62 and the B26 do for most of their first year. | finding 3 | "0.0–0.4 every month" | seen on the data | the review session's report; B62; the B26 line reads "0.1–0.5 until e=10" (issued records per 1,000 bus-miles) |

## `docs/PRIOR-ART.md`

| Number as written | Sentence | Key, row or place | Value there | Proof level | Note |
|---|---|---|---|---|---|
| 5%; 20 percent | The MTA, as reported in the press, says buses with the cameras are 5% faster. (and the quotes after it) | "What the MTA's 5% covers" | the same quotes | unverified | other authors' figures; pages opened 2026-12-25 |
| 2022; 2023 | NYC DOT (2025) counted bus-lane camera tickets for 2022 and 2023. | New York table, row 3 | "(covers 2022-23)" | unverified | another author's figure; PDF opened |
| 5% | The NYC Comptroller (2025) repeated the 5%. | New York table, row 4 | "Review; repeats MTA's 5%" | unverified | another author's figure; PDF opened |
| 15 camera routes; three; 16th | Hook and Weinstock (2025) compared peak-period speeds on 15 camera routes in three separate months, which they call an initial analysis, and followed a 16th, the B26, month by month. | New York table, row 5 | "Oct 2023 / Mar 2024 / Oct 2024 on 15 camera routes"; "16 routes: the 15 and the B26" | unverified | another author's figure; PDF opened |
| 2024 | They had no comparison routes, and they dated some routes to 2024 that had carried cameras for years. [4] | New York table, row 5 | "it treats the June 2024 ACE start as the camera start on routes that had ABLE since 2019-23" | unverified | another author's figure; PDF opened |
| 43; 4-5% | Dataneers (2025), a student team, charted 43 camera routes before and after their cameras started and saw a gain of around 4-5%. | "Closest New York work", item 1 | "43 ACE routes before and after" | unverified | another author's figure; "around a 4-5% gain" is in the same item; page opened |
| six; two; May 2025; October 2026 | The team looked separately at six routes it took as having no cameras; at least two of them got cameras too, one in May 2025 and one in October 2026. [5] | "Closest New York work", item 1 | "two of them, M42 and B1, got ACE cameras later, in 2025-05 and 2026-10" | unverified | another author's figure; dates also in `data/treatment.csv` |
| +1.8%; two parallel routes | TJ-Team (2025), another student team, set one camera route, the M101, against two parallel routes and found +1.8%. | "Closest New York work", item 2 | "M101 +1.8% route-wide" | unverified | another author's figure; README opened |
| +4% | They found no effect and could rule out more than about +4%. | "Outside New York" table, row 1 | "no effect, rules out more than +4%" | unverified | another author's figure; PDF opened |
| 12 routes; one start date | Their cameras were fixed at intersections, on 12 routes with one start date. [7] | "Verdict first" | "single start date (December 2016), 12 routes and fixed intersection cameras" | unverified | another author's figure; PDF opened |
| 55; two years; 12 and 12 months; 0.6% (-0.1% to +0.9%); 5% | Jankauskas (2026), a Columbia University course project finished in December 2026, compared 55 camera routes with routes that had no camera start within two years, 12 months before against 12 after. (and 1 more) | New York table, row 17 | "Median +0.6% (-0.1% to +0.9%)" | unverified | another author's figure; report opened |
| -0.11% to +0.60%; +0.45% | A table of other choices gives -0.11% to +0.60%, among them +0.45% against routes that never got cameras. | "Closest New York work", item 0 | "-0.11% to +0.60%, among them +0.45%" | unverified | another author's figures; report opened |
| 15 and 25 December 2026 | Searches on 15 and 25 December 2026 are logged in `docs/PRIOR-ART.md` (and 1 more) | first lines | "Searched 2026-12-15", "Searched again ... 2026-12-25" | seen on the data | a date in the record |
| 225(2), 200-230; 2021 | Callaway, B. and Sant'Anna, P. H. C. (2021), reference 8 | "Method reference" | the same citation | unverified | citation matches the Crossref record (2026-12-25); the article itself was not opened: https://doi.org/10.1016/j.jeconom.2020.12.001 |

## `reproduce.py`

| Number as written | Sentence | Key, row or place | Value there | Proof level | Note |
|---|---|---|---|---|---|
| 1e-9 | In every other table each number must match to within 1e-9. | `TOL` | 1e-9 | set by rule | absolute up to size 1, relative above |
| Tables 1 to 4 | It covers the numbers in Tables 1 to 4, the data behind Figure 1, the chart and the page | steps "main result", "held-out routes", "verdict", "checks added later", "fixed cameras and new lanes" | | seen on the data | `checks/paper_numbers.py` looks for 69 values or rows from the recomputed files in the paper's text |

## `checks/who_is_in_the_average.json` (added on 2026-12-25)

| Number as written | Sentence | Key, row or place | Value there | Proof level | Note |
|---|---|---|---|---|---|
| October 2025 | (95% interval -0.9% to +1.0%; the last month used is October 2025) | `last_month_used` | 2025-10-01 | seen on the data | the files themselves run to November 2026 |
| 55% | 55% of the average rests on the routes of 2022-23, whose cameras fined only for blocked bus lanes. | `weight_pct_by_group["2022-23"]` | 55 | seen on the data | added after the result was known; whole percent; a route in one month weighs 1 / (12 x routes in that month) |
| 2%; three; two; 78% | Manhattan routes are 2% of the average: three routes, two months each. (and 1 more) | `weight_pct_by_borough.Manhattan`, `months_per_manhattan_route`, `weight_pct_bronx_and_brooklyn` | 2; 2, 2, 2; 78 | seen on the data | added after the result was known; whole percent |
| 18 of the 23 | 18 of the 23 are on streets with fixed cameras (added later). | `camera_routes_on_streets_with_fixed_cameras`, `routes` | 18, 23 | seen on the data | added after the result was known; the same matching as for the comparison routes; some matches are unsure (`results/corridors/README.md`) |
| 8 months; 12 in one; August 2024 | The 23 routes got their cameras in 8 different months. (and 1 more) | `start_months`, `routes_of_2024`, `reference_months_of_the_2024_group` | 8 and 1; 12; 2024-08-01 | seen on the data | added after the result was known; September 2024 is `camera_month` in `results/confirm/per_event_AB_primary.csv` |
| -1.6% to +1.6%; 1.6% | If routes that started together also share luck, the main interval is roughly -1.6% to +1.6% | `interval_if_each_start_month_is_one_piece` | -1.6, 1.59 | seen on the data | added after the result was known; 1 place; the same shortcut by route gives -1.05 to 1.02, close to the published -0.88 to 1.02 |
| 36% to 44%; +1.8% to +2.2% | lanes run along about 36% to 44% of the length of the 23 routes, so +5% in the lanes alone would be about +1.8% to +2.2% over a whole route | `bus_lanes.covered_part`, `bus_lanes.whole_stretch` | 36 and 1.76; 44 and 2.17 | seen on the data | added after the result was known; 1 place for the gains |
| none | None of the held-out routes with estimates is a Manhattan route. | `held_out_routes_by_borough` | Bronx 8, Brooklyn 6, Queens 5 | seen on the data | added after the result was known; borough as the MTA files the route; `data/route_segments.csv.gz` has the BX7 at Broadway and W 207 St and the BX19 at W 145 St and Broadway, both in Manhattan |

## `checks/random_draws.json` (added on 2026-12-25)

| Number as written | Sentence | Key, row or place | Value there | Proof level | Note |
|---|---|---|---|---|---|
| 14 of 200 | The label only just holds: 14 of 200 other random draws drop "slower" (`checks/random_draws.py`, added later). | `top_reaches_zero`, `other_seeds` | 14, 200 | seen on the data | seeds 1 to 200 instead of the seed fixed in advance; the top of the interval runs from -0.12 to 0.05 |
