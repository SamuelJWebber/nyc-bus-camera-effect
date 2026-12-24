# Within-route stretches (SPEC section 13): did the stretches with the most fines speed up more?

Proof level: **seen on the data** (data.ny.gov pulls of 2026-12-15, 16:20-16:24 UTC, and 30 warning-month
violation queries at 17:14 UTC). The code is `src/nbc/stretches.py`; the fixture tests are
`tests/test_stretches.py` (30 tests, no network).

## The answer in plain words

The route-level study (`results/verdict.json`) found that whole-route speeds did not change when fines
began. This is the sharper test inside each route. A camera route is cut into stretches between its
timepoints. The stretches where the cameras caught the most drivers are set against the same route's other
stretches. If the cameras sped up buses where they caught drivers, those stretches should have gained more
speed after fines began.

**They did not gain measurably more, whichever way the busy stretches are picked.**

- **As specified (the frozen selection: fines in the first six months of fines, per mile).**
  - Primary routes (12 routes, 118 stretches: B26 from the 2023 ABLE set and 11 of the 13 ACE-2024
    routes): high-fine stretches changed by **+1.0% [95% interval -0.8%, +3.5%]** relative to
    low-fine stretches.
  - That small plus comes from one stretch. M79+'s western terminal loop changed path twice inside the
    window (road distance 0.858, then 0.510, then 0.945 mi), so its speed "rose" 68%. Drop the
    stretches whose path changed and the figure is **-0.1% [-1.3%, +1.2%]**.
  - Only 5 of the 12 routes have a positive difference.
  - Held-out ACE 2025-26 routes (17 routes, 200 stretches, looked at separately): **-0.5% [-1.2%, +0.3%]**.
- **Picked outside the outcome window (added after breaker round 2, see below).** Busy stretches are
  ranked by issued records in the two warning months before fines (e = -2, -1), per bus trip-mile.
  - Primary: **+0.7% [-1.3%, +3.2%]**.
  - Held-out: **-1.0% [-2.5%, +0.2%]**.
  - This ranking puts 88% of stretches in the same half as the frozen one. Moving the selection out of
    the window moved the result down, not up.
- **Before fines (placebo).** The busy stretches were not already pulling ahead. Comparing e = -8..-4
  with e = -12..-9:
  - frozen selection: -0.7% [-3.7%, +1.7%] primary, -0.2% [-1.8%, +1.0%] held-out;
  - warning-month selection: -0.9% [-3.8%, +1.5%] primary, -0.4% [-1.9%, +0.7%] held-out.
- **Dose-response.** On the primary routes the slope of a stretch's speed change on
  log(1 + fines per mile), taken within routes, is +0.0039 log points [+0.0008, +0.0085]. Read
  plainly: a stretch with 100 times another's fines per mile gained about 1.8% more.
  - This slope rests on the M79+ terminal stretch. Without the path-changed stretches it is +0.0019
    [-0.0011, +0.0049], about 0.9% per hundredfold.
  - Under the warning-month selection it is +0.0041 [-0.0005, +0.0099], per unit of log(1 + records
    per 1,000 trip-miles), and it includes zero.
  - On the held-out routes it is -0.0021 [-0.0060, +0.0011] (frozen) and -0.0031 [-0.0087, +0.0011]
    (warning months).
- **The stretch dataset changes at 2025-01**, inside set B's after-period. That adds noise to set B's
  numbers; the checks that handle it do not change the reading (section "The dataset switch").

This agrees with the route-level verdict: no sign that camera fines sped buses up, here even on the
stretches where most drivers were caught. The test is coarse (see "Weak spots"), so it rules out large
within-route effects, not small ones. The held-out intervals reach at most +0.3% (frozen) and +0.2%
(warning months). The primary intervals reach +3.5% (frozen) and +3.2% (warning months), and +1.2% with
the path-changed stretches removed. Across all the checks below, the primary figure moves between
-2.0% and +1.9% on assignment and weighting choices: read it as "about zero, imprecise".

## What changed after breaker round 2, and why

The breaker (`docs/BREAKER-ROUND2.md`) found two problems here. Both are now reported beside the
frozen analysis, which is unchanged.

**Finding 5: the busy stretches were picked by fines inside the outcome window.**
- *The problem.* The frozen ranking counts fines in months f..f+5, which lie inside the after-period
  e = 0..11. So the ranking is partly an outcome, in two ways:
  - Deterrence: where cameras clear a lane, fines fall and the stretch lands in "low".
  - Exposure: a notice needs two bus captures, so fines per mile grow with bus trips per mile.

  Both push D_r toward zero.
- *The fix.* A second ranking that enters neither mean.
  - It counts issued records in the warning months s..f-1 (e = -2 and -1 for all 30 routes). Warning
    notices are recorded as "VIOLATION ISSUED" (SPEC section 3).
  - The month before s (the reference month, e = -3) has no issued records under any of these routes'
    own labels (checked in `data/violation_counts_route_month.csv`), so s..f-1 is the whole window.
  - The count is divided by bus trip-miles, not miles: weekday 7-18 trips in those months x road miles.
  - It is reported as `primary_warning_selection` and `heldout_warning_selection`.
- *Separating the two changes.* The window change and the normalisation change are also reported one at
  a time (`selection_comparison`):

  | selection | primary (12 routes) | held-out (17 routes) |
  |---|---|---|
  | frozen: f..f+5, per mile | +1.0% [-0.8, +3.5] | -0.5% [-1.2, +0.3] |
  | f..f+5, per 1,000 trip-miles (exposure only) | +0.8% [-1.1, +3.3] | -0.4% [-1.1, +0.3] |
  | warning months, per mile (timing only) | +0.9% [-1.0, +3.4] | -0.9% [-2.4, +0.4] |
  | **warning months, per 1,000 trip-miles (new)** | **+0.7% [-1.3, +3.2]** | **-1.0% [-2.5, +0.2]** |

- *How much the ranking moved.* The warning-month trip-mile ranking puts 88% of the stretches in the
  same half as the frozen ranking, in both sets. The median within-route rank correlation of the two
  intensities is 0.96 (primary) and 0.89 (held-out). Groups differ on 6 of the 12 primary routes and
  9 of the 17 held-out routes.
- *Reading.* The breaker's argument is right in principle. In this data the frozen ranking was only
  lightly contaminated. Removing the contamination did not reveal a hidden positive difference.

**Finding 10: set B's before/after straddles the change of stretch dataset.**
- Stretch speeds come from 58t6-89vi up to 2024-12 and from kufs-yh3x from 2025-01.
- Set B: all 9 pre months are in 58t6-89vi. 10 of 12 post months (5 of 7 for Q5, Q53+, Q69) are in
  kufs-yh3x. The pre-period placebo lies wholly in 58t6-89vi, so it cannot see the switch.
- The switch is quantified, and three checks handle it (section "The dataset switch").

## How it was done

- **Routes and dates.** Event month f (the first-fine month) comes from `nbc.study.camera_starts(Config())`.
  Camera start s is the implementation month; f = s + 2 for every route here.
  - The sets are SPEC section 4's verdict set (A + B) and held-out set H, from `nbc.study.build_events`.
  - H is the non-express ACE routes of 2025-26 with no earlier cameras.
- **Speeds.** The stretch files are 58t6-89vi (2023-24) and kufs-yh3x (2025 to 2026-11).
  - They are queried one route at a time with one aggregate query: weekdays (`day_of_week` not
    Saturday or Sunday), hours 7-18 (7 a.m.-7 p.m.), grouped by route, direction, timepoint pair,
    year and month.
  - The datasets have a trip count (`bus_trip_count`), so speeds are trip-weighted:
    y = log(sum(road_distance x trips) / sum(average_travel_time x trips)). Plain means were not used.
- **Stretches.** A stretch is one (direction, timepoint, next timepoint). Stretches present in fewer
  than 80% of the route's usable months are dropped as route changes: **19 of 137** on the primary
  routes and **55 of 255** on the held-out routes. Each route's count is in `per_route.csv`.
- **Usable months** (the frozen breaks of SPEC section 7):
  - CBD routes (share >= 0.05) lose their months from 2025-01.
  - Queens local routes lose 2025-06..09, and no comparison crosses that window. Q5, Q53+ and Q69
    therefore have only 7 post months (2024-11..2025-05).
  - Fare-free pilot routes are split at 2023-09 and 2024-09.
  - An ABLE event's months from the route's ACE start onwards are not used (SPEC section 6). This cuts
    B26's post window to 10 months and removes Q54; see the check below.
  - A route needs at least 6 usable months with data in e = -12..-4 and at least 6 in e = 0..11.
- **Change.** For each stretch, Δ = mean y over usable e = 0..11 minus mean y over usable e = -12..-4.
  A stretch needs at least 2 months on each side.
- **Fines (frozen selection).**
  - Source: kh8p-hcbm, status VIOLATION ISSUED, `first_occurrence` in f .. f+5 (six months).
  - Counts are grouped by the nearest bus stop (`stop_id`, `bus_stop_latitude/longitude`) and
    violation type.
  - Each stop's count goes to the nearest stretch of either direction, measured from the stop to the
    straight line between the stretch's two timepoints in local equirectangular metres, if it lies
    within 150 m.
  - Intensity = fines / stretch road miles.
- **Warning-month records (new selection).**
  - Same query form, same labels and same assignment, with `first_occurrence` in [s, f).
  - Bus trip-miles of a stretch in a window = its mean monthly weekday 7-18 `bus_trip_count` over the
    window's months x the number of months x its road miles. (No stretch lacked rows in its windows, so
    the fallback to the used-month mean was never needed.)
  - Intensity = records per 1,000 trip-miles. Medians: 85 primary and 15 held-out, against 245 and 41
    records per mile.
- **Split.** Within each route, "high" stretches are those above the route's median intensity, "low"
  those at or below it.
  - D_r = mile-weighted mean Δ(high) minus mile-weighted mean Δ(low). The unweighted version is a check.
  - The headline is the mean of D_r over routes, with each route weighted equally, shown as
    100 x (exp(x) - 1).
  - The 95% intervals come from a route bootstrap: routes resampled with replacement, 1,999 draws,
    seed 20261215, percentile intervals.
  - A check with only one route gets no interval: its value is under `single_route_values`.

## Which routes, and why the others are out

**Primary candidates (24).** The 12 in the table below are in. Twelve are out:

- BX41+, Q43, BX19, B62, B42 and B25 have no stretch data before 2023, which leaves 0 pre months.
- BX35, BX36 and Q58 have only 2, 4 and 5 pre months.
- Q54 has 5 post months, because its ACE cameras started in 2024-06, five months after its ABLE
  fines.
- M101 is a CBD route with 2 post months.
- S46: the fare-free pilot boundary at 2024-09 separates its pre and post windows.

The task named BX35, BX36 and Q58 as likely primary routes. Each falls short of the 6-month pre rule
because the stretch files start in 2023-01.

**Held-out candidates (45).** 17 are in. The 28 that are out:

- CBD routes: M2, M4, M42, M57, M31, M7, Q60 and Q101.
- The Queens redesign window: Q6, Q17 and Q27.
- Fines starting too late for 6 post months of stretch data, which end in 2026-11: Q10, Q80, Q8,
  B103, B38, BX11, BX17, B8, B9, BX21, Q25, Q63, Q66, B1, B6, Q65 and S61.

No held-out route was dropped for lack of time: every route that could qualify was pulled.

The exact reason for every exclusion is in `summary.json` under `excluded`.

## Per route

`D_r` is in percent. "Path-changed dropped" is the check added after the first look (see below).

| route | set | f | months pre / post | stretches used (dropped <80%) | high / low | own-label fines | unassigned | borrowed fines kept | D_r (mile-wt) | D_r unweighted | pre-period D_r | D_r, path-changed dropped |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| B26 | A | 2023-11 | 7 / 10 | 12 (0) | 6 / 6 | 72 | 65% | 3,087 | -1.8% | -1.9% | -0.9% | +1.1% |
| B35 | B | 2024-11 | 9 / 12 | 20 (2) | 10 / 10 | 41,530 | 12% | 10,540 | +0.2% | +0.4% | -0.4% | +0.2% |
| B41 | B | 2024-11 | 9 / 12 | 16 (0) | 8 / 8 | 37,995 | 20% | 0 | -1.6% | -1.5% | +2.4% | -1.6% |
| BX28 | B | 2024-11 | 9 / 12 | 14 (3) | 7 / 7 | 21,932 | 45% | 6,233 | +2.0% | +3.9% | +2.6% | +2.0% |
| BX38 | B | 2024-11 | 9 / 12 | 11 (2) | 5 / 6 | 10,054 | 60% | 8,564 | -0.9% | +4.1% | -0.0% | -1.5% |
| B82+ | B | 2024-11 | 9 / 12 | 3 (0) | 1 / 2 | 41,988 | 56% | 0 | -1.5% | -1.4% | -4.0% | -1.5% |
| BX6+ | B | 2024-11 | 9 / 12 | 2 (4) | 1 / 1 | 38,805 | 42% | 0 | -0.3% | -0.3% | +4.9% | -0.3% |
| M60+ | B | 2024-11 | 9 / 12 | 2 (4) | 1 / 1 | 42,834 | 78% | 5,461 | -2.0% | -2.0% | +0.7% | -2.0% |
| M79+ | B | 2024-11 | 9 / 12 | 6 (0) | 3 / 3 | 11,225 | 8% | 0 | +12.9% | +16.0% | -12.7% | -3.9% |
| Q5 | B | 2024-11 | 9 / 7 | 23 (0) | 11 / 12 | 11,989 | 9% | 0 | -0.9% | -0.5% | +2.3% | -0.9% |
| Q53+ | B | 2024-11 | 9 / 7 | 4 (4) | 2 / 2 | 12,608 | 66% | 0 | +4.8% | +4.6% | +4.3% | +4.8% |
| Q69 | B | 2024-11 | 9 / 7 | 5 (0) | 2 / 3 | 2,008 | 63% | 0 | +2.5% | +2.7% | -6.1% | +2.5% |
| BX5 | H | 2025-07 | 9 / 12 | 12 (10) | 6 / 6 | 1,048 | 8% | 0 | -3.5% | -2.2% | -2.6% | -3.5% |
| M100 | H | 2025-07 | 9 / 12 | 10 (0) | 5 / 5 | 64,829 | 12% | 16,705 | +0.8% | +0.3% | +2.4% | +0.8% |
| BX20 | H | 2025-11 | 9 / 12 | 6 (3) | 3 / 3 | 9,739 | 7% | 0 | -1.4% | -1.5% | -10.3% | -1.4% |
| BX3 | H | 2025-11 | 9 / 12 | 11 (0) | 5 / 6 | 18,622 | 30% | 0 | -1.4% | -1.3% | +1.0% | -1.4% |
| BX7 | H | 2025-11 | 9 / 12 | 14 (2) | 7 / 7 | 12,353 | 21% | 0 | -2.3% | -3.5% | +2.1% | -2.3% |
| BX2 | H | 2025-12 | 9 / 12 | 8 (4) | 4 / 4 | 9,804 | 72% | 0 | +0.6% | +1.5% | +0.1% | +0.6% |
| BX22 | H | 2025-12 | 9 / 12 | 20 (0) | 10 / 10 | 7,011 | 12% | 0 | +2.0% | +2.1% | -1.2% | +2.0% |
| M116 | H | 2025-12 | 9 / 12 | 12 (1) | 6 / 6 | 10,747 | 17% | 0 | +1.0% | +1.8% | -1.1% | +1.0% |
| M96 | H | 2025-12 | 9 / 12 | 9 (0) | 4 / 5 | 1,536 | 4% | 0 | +2.0% | +1.4% | +1.8% | +2.0% |
| B11 | H | 2026-01 | 9 / 11 | 8 (10) | 4 / 4 | 1,922 | 19% | 0 | +0.5% | +0.5% | -0.2% | +0.5% |
| B63 | H | 2026-01 | 9 / 11 | 17 (3) | 8 / 9 | 2,419 | 6% | 0 | -0.1% | +0.0% | +1.5% | -0.1% |
| BX15 | H | 2026-01 | 9 / 11 | 10 (4) | 5 / 5 | 5,178 | 25% | 0 | -2.8% | -3.3% | +2.4% | -2.8% |
| BX9 | H | 2026-01 | 9 / 11 | 13 (0) | 6 / 7 | 1,991 | 6% | 0 | -2.3% | -4.7% | +0.4% | -2.3% |
| B60 | H | 2026-02 | 9 / 10 | 16 (5) | 8 / 8 | 11,314 | 31% | 0 | +1.0% | +1.1% | -0.2% | +1.0% |
| B68 | H | 2026-02 | 9 / 10 | 12 (0) | 6 / 6 | 7,464 | 18% | 0 | -0.1% | +0.2% | +0.6% | -0.1% |
| B12 | H | 2026-05 | 9 / 7 | 6 (8) | 3 / 3 | 16,616 | 17% | 0 | -2.1% | -2.2% | +2.7% | -2.1% |
| B15 | H | 2026-06 | 9 / 6 | 16 (5) | 8 / 8 | 13,124 | 31% | 0 | +0.5% | -0.0% | -2.2% | +0.5% |

**The four selections, and the dataset switch, per route.** Warning-month records are own-label
records in s..f-1. "Same half" is the share of stretches that the warning trip-mile ranking puts in the
same half as the frozen one. "kufs months" is the count of post (and pre) months taken from kufs-yh3x.
"Switch jump" is the high-minus-low change from 2024-12 to 2025-01, in percentage points.
"Level-linked" and "same dataset, >= 2" are the frozen D_r under those two checks.

| route | set | warning-month own records | unassigned | borrowed kept | same half | frozen | f..f+5 per trip-mile | warning per mile | **warning per trip-mile** | kufs months post, pre | switch jump (pp) | level-linked | same dataset, >= 2 months |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| B26 | A | 5 | 100% | 1,375 | 83% | -1.8% | -1.8% | -3.2% | -3.2% | 0/10, 0/7 | — | -1.8% | -1.8% |
| B35 | B | 9,608 | 9% | 5,438 | 80% | +0.2% | -1.8% | +0.2% | -1.7% | 10/12, 0/9 | +0.0 | +0.9% | +1.0% |
| B41 | B | 11,545 | 22% | 0 | 88% | -1.6% | -1.6% | -0.5% | +0.4% | 10/12, 0/9 | +2.1 | -2.4% | -2.9% |
| BX28 | B | 9,319 | 44% | 3,277 | 86% | +2.0% | +2.0% | +1.1% | +1.1% | 10/12, 0/9 | -1.0 | +4.0% | +3.0% |
| BX38 | B | 5,012 | 70% | 3,887 | 82% | -0.9% | -0.9% | -0.9% | -2.5% | 10/12, 0/9 | -5.5 | +3.3% | +2.1% |
| B82+ | B | 10,325 | 62% | 0 | 100% | -1.5% | -1.5% | -1.5% | -1.5% | 10/12, 0/9 | -3.2 | +0.6% | -2.4% |
| BX6+ | B | 11,888 | 43% | 0 | 100% | -0.3% | -0.3% | -0.3% | -0.3% | 10/12, 0/9 | -10.7 | +7.9% | -1.1% |
| M60+ | B | 12,234 | 78% | 1,501 | 100% | -2.0% | -2.0% | -2.0% | -2.0% | 10/12, 0/9 | +6.7 | -5.8% | -4.8% |
| M79+ | B | 3,723 | 10% | 0 | 100% | +12.9% | +12.9% | +12.9% | +12.9% | 10/12, 0/9 | -5.2 | +14.4% | +11.2% |
| Q5 | B | 4,193 | 14% | 0 | 91% | -0.9% | -1.3% | -1.3% | -1.3% | 5/7, 0/9 | -10.2 | +4.7% | +3.9% |
| Q53+ | B | 4,350 | 71% | 0 | 100% | +4.8% | +4.8% | +4.8% | +4.8% | 5/7, 0/9 | +4.9 | -0.6% | +0.2% |
| Q69 | B | 393 | 66% | 0 | 100% | +2.5% | +2.5% | +2.5% | +2.5% | 5/7, 0/9 | +5.4 | -1.2% | -2.3% |
| BX5 | H | 417 | 7% | 0 | 100% | -3.5% | -3.5% | -3.5% | -3.5% | 12/12, 3/9 | +2.9 | -4.9% | -3.0% |
| M100 | H | 13,004 | 13% | 6,475 | 100% | +0.8% | +0.8% | +0.8% | +0.8% | 12/12, 3/9 | +1.0 | +0.2% | -0.9% |
| BX20 | H | 4,198 | 5% | 0 | 67% | -1.4% | -1.4% | -9.8% | -9.8% | 12/12, 7/9 | -3.0 | -7.9% | +0.1% |
| BX3 | H | 7,228 | 32% | 0 | 100% | -1.4% | -1.4% | -1.4% | -1.4% | 12/12, 7/9 | -4.7 | -0.1% | -0.8% |
| BX7 | H | 5,452 | 17% | 0 | 100% | -2.3% | -2.3% | -2.3% | -2.3% | 12/12, 7/9 | +1.1 | -1.5% | -2.6% |
| BX2 | H | 3,471 | 70% | 0 | 100% | +0.6% | +0.6% | +0.6% | +0.6% | 12/12, 8/9 | +0.7 | +0.5% | +0.5% |
| BX22 | H | 2,434 | 17% | 0 | 90% | +2.0% | +1.1% | +1.7% | +1.7% | 12/12, 8/9 | -5.9 | +2.5% | +2.4% |
| M116 | H | 3,093 | 16% | 0 | 100% | +1.0% | +1.0% | +1.0% | +1.0% | 12/12, 8/9 | -6.0 | +1.1% | +1.5% |
| M96 | H | 366 | 7% | 0 | 100% | +2.0% | +2.0% | +2.0% | +2.0% | 12/12, 8/9 | +3.9 | +1.4% | +1.4% |
| B11 | H | 423 | 17% | 0 | 75% | +0.5% | +0.5% | +0.2% | -0.5% | 11/11, 9/9 | — | +0.5% | +0.5% |
| B63 | H | 189 | 4% | 0 | 65% | -0.1% | -1.2% | +1.2% | -1.1% | 11/11, 9/9 | — | -0.1% | -0.1% |
| BX15 | H | 1,063 | 16% | 0 | 80% | -2.8% | +0.8% | -2.5% | -2.7% | 11/11, 9/9 | — | -2.8% | -2.8% |
| BX9 | H | 503 | 25% | 0 | 100% | -2.3% | -2.3% | -2.3% | -2.3% | 11/11, 9/9 | — | -2.3% | -2.3% |
| B60 | H | 1,344 | 21% | 0 | 88% | +1.0% | +1.0% | +1.6% | +1.6% | 10/10, 9/9 | — | +1.0% | +1.0% |
| B68 | H | 94 | 18% | 0 | 67% | -0.1% | -0.1% | +0.9% | +0.9% | 10/10, 9/9 | — | -0.1% | -0.1% |
| B12 | H | 1,867 | 26% | 0 | 67% | -2.1% | -2.1% | -3.5% | -3.5% | 7/7, 9/9 | — | -2.1% | -2.1% |
| B15 | H | 3,434 | 33% | 0 | 88% | +0.5% | +0.5% | +1.5% | +1.5% | 6/6, 9/9 | — | +0.5% | +0.5% |

Notes on the table:
- The level-linked check swings two-stretch routes (BX6+ -0.3% to +7.9%; M60+ -2.0% to -5.8%).
  A two-month level link is noisy.
- Routes with f in 2026 lie wholly in kufs-yh3x: the switch does not touch them.

## Which kh8p-hcbm route labels were used

Some camera routes' records sit under another label (data/README.md and the MTA's overview table of
shared corridors). Labels fall into two kinds:

- **Own labels.** All of a route's records under its own labels are counted. The fines that fall
  more than 150 m from every stretch make up the "unassigned" share.
- **Borrowed labels.** These are shared-corridor labels whose records may come from this route's
  buses. Only records within 150 m of this route's stretches are kept; the rest belong to the other
  route and are not called unassigned.

The labels used (the same for both selections):

- BX28 and BX38: `BX28-BX38` is an own label for both, and each borrows the other's label (the MTA
  says the two share most of their route, and bus-stop and double-parking records go under either).
- B82+ also uses `B82`, BX6+ uses `BX6`, and BX22 uses `BX12/BX22`. None of these held records in
  the six-month windows used.
- B26 borrows `B25`. The MTA's table gives B25/B26 on Fulton St and Cadman Plaza W the label B25.
  B26's own label has only 72 fines, all bus-lane, so **B26's intensity rests almost entirely on
  B25-labelled records** (3,087 kept).
  - In the warning months B26's own label has 5 records, none within 150 m. Its warning ranking rests
    wholly on 1,375 B25-labelled records.
  - B25's ABLE cameras date from 2022-12, so those records are B25 fines, not warnings.
- B35 borrows `S46`, per the MTA note that B35 bus-lane records on Church Av are labelled S46.
- M60+ borrows `M101` (125 St). M100 borrows `M101` (Amsterdam Av / W 163 St and W 125 St).
  - M101's cameras started in 2024, so the M101 records kept for M100's warning months (2025-05..06)
    are M101 fines.
- All other routes use their own label only.

The "own labels only" check below drops every borrowed record.

## Checks (all in `summary.json`)

Each cell is the mean D_r over routes with its 95% interval and, in brackets, the number of routes.
Frozen-selection checks are in `checks_primary` / `checks_heldout`. Warning-month (trip-mile) checks are
in `checks_primary_warning_selection` / `checks_heldout_warning_selection`. Each entry's `statistic`
field says what its `headline_D_mile_weighted` holds.

| check | frozen, primary | frozen, held-out | warning months, primary | warning months, held-out |
|---|---|---|---|---|
| headline, mile-weighted D_r | +1.0% [-0.8, +3.5] (12) | -0.5% [-1.2, +0.3] (17) | +0.7% [-1.3, +3.2] (12) | -1.0% [-2.5, +0.2] (17) |
| pre-period placebo, mile-weighted | -0.7% [-3.7, +1.7] | -0.2% [-1.8, +1.0] | -0.9% [-3.8, +1.5] | -0.4% [-1.9, +0.7] |
| unweighted D_r | +1.9% [-0.3, +4.8] | -0.6% [-1.6, +0.3] | +1.6% [-0.6, +4.5] | -1.3% [-3.1, +0.2] |
| direction-pooled assignment (each stop counts for the nearest stretch of *each* direction) | -1.9% [-4.6, +0.4] | +0.1% [-0.7, +1.0] | -2.0% [-4.7, +0.2] | +0.3% [-0.5, +1.0] |
| routes with >= 4 stretches | +1.8% [-0.5, +5.1] (9) | -0.5% [-1.2, +0.3] (17) | +1.3% [-1.2, +4.7] (9) | -1.0% [-2.5, +0.2] (17) |
| own labels only (no borrowed records) | +0.8% [-1.4, +3.5] | -0.6% [-1.4, +0.1] | +1.3% [-0.7, +4.0] | -1.2% [-2.6, +0.0] |
| no ACE censor (adds Q54, B26 gets 12 post months) | +1.1% [-0.5, +3.5] (13) | — (no earlier programme) | +1.1% [-0.9, +3.6] (13) | — |
| *added after first look:* path-changed stretches dropped | -0.1% [-1.3, +1.2] | -0.5% [-1.2, +0.3] (none flagged) | -0.2% [-1.4, +1.2] | -1.0% [-2.5, +0.2] |
| *added after first look:* 300 m cut-off | +0.8% [-1.3, +3.4] (unassigned 26%) | -0.4% [-1.1, +0.4] (unassigned 9%) | +0.5% [-1.4, +3.1] | -1.1% [-2.6, +0.2] |
| *added after round 2:* low-trip variant stretches dropped (< 25% of route median trips; 9 and 6 stretches) | +0.5% [-1.6, +3.1] | -0.5% [-1.3, +0.3] | +0.6% [-1.4, +3.1] | -0.9% [-2.4, +0.3] |
| *round 2, switch:* same-dataset months only, >= 6 a side | B26 only: -1.8% (no interval) | -0.2% [-1.0, +0.6] (15) | B26 only: -3.2% | -0.9% [-2.3, +0.4] (15) |
| *round 2, switch:* same-dataset months only, >= 2 a side | +0.4% [-1.5, +2.9] | -0.4% [-1.2, +0.3] | -0.2% [-2.1, +2.3] | -1.0% [-2.3, +0.1] |
| *round 2, switch:* level jump at 2025-01 removed per stretch | +1.9% [-0.8, +4.9] | -0.9% [-2.1, +0.2] | +0.9% [-1.8, +4.1] | -0.9% [-2.2, +0.2] |
| dose-response slope (log points per unit of log(1 + intensity)) | +0.0039 [+0.0008, +0.0085]; +0.0019 [-0.0011, +0.0049] path-changed dropped | -0.0021 [-0.0060, +0.0011] | +0.0041 [-0.0005, +0.0099]; +0.0018 [-0.0029, +0.0067] path-changed dropped | -0.0031 [-0.0087, +0.0011] |

**Every D_r interval in every check, under both selections, includes zero.** The closest is held-out,
warning months, own labels only: -1.2% [-2.6%, +0.02%].

The primary dose-response slope under the frozen selection excludes zero:
- as specified;
- under the no-ACE-censor and 300 m variants (+0.0049 [+0.0016, +0.0095] and +0.0041 [+0.0013, +0.0076]).

It includes zero once the path-changed stretches, M79+'s terminal loop among them, are dropped. Under the
warning-month selection it includes zero as specified (and excludes it only in the no-ACE-censor
and own-labels-only checks).

The primary D_r checks scatter between -2.0% and +1.9%. The direction-pooled check flips the sign under
both selections. The two-month same-dataset rows for set B compare e = 0..1 only (2024-11..12).

`summary.json` also has `naive_before_after_all_stretches_w`: the mile-weighted mean change of all
of a camera route's stretches (+1.4% primary, -0.9% held-out). That figure has no comparison routes,
so it is **not** an effect estimate; the route-level study is the one that has them.

## The dataset switch (`summary.json` -> `dataset_switch`)

- **What does not change at the switch.**
  - The two datasets have the same description and data dictionary.
  - Of the 204 used stretches observed in both 2024-12 and 2025-01, one changes trip-weighted road
    distance by more than 1% (BX38 W 103617-802021, x1.025).
  - Weekday 7-18 trips rise about 10% from December to January (median ratio 1.11 primary, 1.09
    held-out).
- **What does.** The change from one month to the next in mean y of the high stretches minus the low
  stretches, frozen groups, mile-weighted, in percentage points:

  | transition | primary: mean, SD (route-months) | held-out: mean, SD |
  |---|---|---|
  | 2024-12 -> 2025-01 (the switch) | -1.5, **6.0** (11) | -1.1, 3.8 (9; cameras not yet started) |
  | 2023-12 -> 2024-01 (same calendar months, one dataset) | +0.1, 2.5 (12) | — (no 2023 data pulled) |
  | all other usable transitions | +0.1, 3.2 (234) | -0.0, 2.9 (363) |

  - Unweighted, as the breaker measured it, the primary SD at the switch is 6.9 pp: his figure
    reproduces.
  - Random draws of 11 other route-months reach an SD of 6.0 pp in 2.8% of draws, and a mean as far
    from zero as -1.5 pp in 12%. These shares are rough: route-months are not independent.
  - Under the warning-month groups: switch mean -0.8, SD 6.2 (2.3% of draws), other months SD 3.4.
- **Reading.**
  - The switch makes set B's high-minus-low series noisier. Its SD at the switch is about twice the
    usual and twice that of the same calendar months a year earlier.
  - There is no clear level shift. If the -1.5 pp mean were a pure artefact and persisted, it would
    pull set B's D_r down by about 1.2 pp (10 of 12 post months).
  - It cannot be told apart from real change in that month: congestion pricing began on 2025-01-05,
    and December is a holiday month.
- **Checks that handle it** (in the table above):
  1. Same-dataset months only, with 2025-01 treated as a break that no comparison crosses.
     - Set B cannot meet the 6-month rule this way: only 2024-11..12 are in 58t6-89vi. The primary set
       is then B26 alone.
     - Held-out: 15 routes (BX5 and M100 keep 3 pre months).
  2. The same with >= 2 months a side, which keeps set B on e = 0..1.
  3. Each stretch's level jump at the switch removed: mean y over 2025-01..02 minus mean y over
     2024-11..12, both on usable months. This assumes no real change across those four months and
     is noisy on two-stretch routes.

  None of the three moves any interval off zero. The level link moves the frozen primary figure from
  +1.0% to +1.9% [-0.8, +4.9], and the warning-month one from +0.7% to +0.9% [-1.8, +4.1].
- **What cannot be done.** A set-B comparison over the whole first year within one dataset. The stretch
  data before 2025 exist only in 58t6-89vi; set B's 2025 months exist only in kufs-yh3x; no month is
  in both.

## Weak spots (read before using the numbers)

- **The frozen selection is partly an outcome.**
  - Its fines are counted in f .. f+5, inside the post window. Where cameras cleared a lane quickly,
    fines fall and that stretch can land in "low", which pulls D_r towards zero or below.
  - The warning-month selection is the answer to this. It changes the half on 12% of stretches and
    moves D_r down, not up.
- **The warning-month selection is not fully pre-treatment.**
  - Warnings begin at s. If a warning deters at once, stretches cleared within the warning weeks still
    draw fewer records. This is less than with f..f+5, but not nothing.
  - No camera record precedes s, so there is no cleaner window.
  - The s month is partial: set B's cameras started on 2024-09-16 or 2024-09-30.
  - Counts are thin on several held-out routes: B68 94, B63 189, M96 366, BX5 417, B11 423, BX9 503
    own-label records. On the primary set Q69 has 393.
  - For B26 and M100 the "warning" records kept are the borrowed label's fines (see labels).
- **Trip-mile exposure is approximate.**
  - Trips are weekday 7-18 only; the violation counts cover all days and hours.
  - A stretch's own trips understate the camera passes near it when it is a branch or short-turn
    variant. Fines placed on it by the nearest-line rule mostly come from buses on the main path. For
    example, B35's W 39 St / 8 Av variants run about 30 trips a month against about 1,300 on the main
    path, so dividing by their own trips makes them "high".
  - Dropping such stretches (< 25% of route median trips) changes little: +0.6% [-1.4, +3.1] and
    -0.9% [-2.4, +0.3].
- **The dataset switch at 2025-01** adds noise to set B and cannot be removed over set B's full year
  (section above).
- **Violation counts measure blocking and enforcement together.** A stretch with many fines may be
  where buses were blocked most, and so had the most to gain. It may also be where traffic is worst
  and a camera changes little.
- **Timepoints are few, and the lines between them are straight.**
  - SBS routes have 1-3 stretches a direction (B82+ has 3 in all; BX6+ and M60+ keep 2 after the 80%
    rule). Their straight lines miss curving streets by hundreds of metres.
  - **41% of own-label fines on the primary routes (21% on the held-out routes) are unassigned** at
    150 m (warning months: 44% and 22%). That reaches 78% on M60+, whose LaGuardia chord crosses no
    street the bus uses.
  - A route with 2 stretches gives a D_r from one stretch against another.
  - The 300 m and ">= 4 stretches" checks do not change the picture.
- **Direction is noisy.**
  - Each stop's fines go to the nearest stretch of either direction, and the two directions' lines are
    often metres apart, so which direction gets them is close to arbitrary.
  - The direction-pooled check flips the primary sign under both selections (-1.9%, -2.0%), another
    reason to read the primary number as "about zero".
- **Some dropped stretches are renumbered timepoints, not route changes.** M60+'s E 125 St /
  Lexington Av timepoint changes stop id (403671 to 405421) at the same corner. A rule merging
  same-name, same-place timepoints would recover them; this was not done.
- **Terminal stretches are odd.** Loops and layover stretches have path changes and extreme speeds:
  BX38's 0.03-mile Bainbridge Av / E 206 St to itself runs at 0.6-0.8 mph. The path-change check
  catches the worst of them (5 stretches on the primary routes, 0 on the held-out routes).
- **Recent fines are incomplete.** Issued records lag from 2026-10 (data/README.md).
  - The six-month fine windows of **B12 (2026-05..10) and B15 (2026-06..11)** are therefore truncated.
    Within a route this scales every stretch alike, so the split should hold, but the counts are short.
  - Their warning months (2026-03..04 and 2026-04..05) are complete.
- **Small n.** There are 12 primary and 17 held-out routes, and the route bootstrap's intervals are
  approximate at that size.
- **Everything from round 2 was added with every result already seen.** The headline stays the frozen
  selection.

## Changes after SPEC v1 was frozen

1. **Coarser violation location (stated as a change).** SPEC section 13 says to assign violations by
   their own coordinates. Here they are placed at their nearest bus stop's coordinates (kh8p-hcbm
   `bus_stop_latitude/longitude`, grouped by `stop_id`), so each route takes one aggregate query.
   That is a coarser stand-in chosen to keep the query an aggregate.
2. **Details SPEC section 13 left open,** fixed before any result was computed:
   - Monday-Friday, hours 7-18, trip-weighted speeds.
   - The 80% presence rule, and ties at the median going to "low".
   - Mile-weighted D_r, and at least 6 usable months a side.
   - The ACE censor of SPEC section 6.
   - The shared-corridor labels listed above.
3. **A bug fixed after the first look at per-route numbers.** The 80% presence rule first counted the
   warning months e = -3..-1, which enter no mean. It now counts only e = -12..-4 and 0..11.
4. **Checks added after that first look,** which are not the headline:
   - Path-changed stretches dropped (monthly road distance varying more than 10%).
   - A 300 m cut-off.
   - Routes with >= 4 stretches only.

   The headline stays as specified above.
5. **A second selection of busy stretches, added after breaker round 2 (finding 5),** with every
   result seen:
   - It uses warning-month (s..f-1) issued records per 1,000 bus trip-miles, beside the frozen
     selection, which is unchanged.
   - It needed 30 new aggregate kh8p-hcbm queries.
   - Also reported: the two one-at-a-time variants, every check for both selections, and the low-trip
     variant check (added after seeing the trip-mile intensities).
6. **The stretch-dataset switch, added after breaker round 2 (finding 10):** quantified, with three
   checks.

## Files

- `summary.json`:
  - definitions;
  - the frozen headline, placebo and slope (`primary`, `heldout_ace_2025_26`) and every check
    (`checks_primary`, `checks_heldout`);
  - the warning-month selection (`primary_warning_selection`, `heldout_warning_selection`) and its
    checks (`checks_primary_warning_selection`, `checks_heldout_warning_selection`);
  - the four selections side by side (`selection_comparison`), the switch (`dataset_switch`) and
    `warning_selection_status` (all 29 routes have warning counts; not partial);
  - exclusions with reasons, labels, truncated windows, and the request record.
- `per_route.csv`: one row per candidate route (frozen selection), with eligibility, reason, months,
  stretch counts, fines by type and label (both windows), assignment counts, D_r variants, every
  selection's D_r (`D_w_<selection>_pct`), the same-half share, the kufs-yh3x month counts and the
  within-route slope.
- `per_route_check_*.csv`: the same table under each re-run check.
- `warning_selection/`: the same tables for the warning-month trip-mile selection (`per_route.csv`,
  `per_route_check_*.csv`), and the two one-at-a-time selections (`per_route_selection_*.csv`).
- `per_stretch.csv`: one row per stretch used, with:
  - timepoints, coordinates, miles, presence, months per side;
  - y before and after, Δ, Δ_pre;
  - fines and records in both windows (`fines_f5*`, `fines_warn*`) and trips in both windows
    (`trips_f5`, `trips_warn`);
  - intensity and group under every selection (`intensity_<selection>`, `group_<selection>`, plus the
    own-label and direction-pooled versions);
  - the road-distance spread with the path-change flag.
- `dataset_switch_route_months.csv`: per route and month transition, the high-minus-low change (frozen
  and warning groups).

**Rerun.** `PYTHONPATH=src python3 -m nbc.stretches analyse` uses `cache/stretches/` only (about 100 s).
`... pull` fetches only what is missing from the cache, one route at a time.

**Requests.**
- First pulls: 80 aggregate queries on 2026-12-15, 16:20-16:24 UTC, plus 4 small probes beforehand,
  with User-Agent `nyc-bus-cameras research`.
- Warning months: 30 aggregate kh8p-hcbm queries (one per route; cache `violwarn_*`), 17:14:14-17:14:56
  UTC, with User-Agent `nyc-bus-cameras-study`, as the coordinator asked.
- All went to data.ny.gov only, with no token and at least 1 s apart. **No HTTP 429 or 403** was
  received, and `cache/STOP-DATA-NY-GOV` was not written.
