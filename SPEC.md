# SPEC: did bus cameras speed up New York buses, against routes still waiting for cameras?

Version: **v1 (FROZEN 2026-12-15, after the design sample; v0 was committed in 89aed27 before any number)**.
Items marked **[D]** were design choices settled on the design sample (section 4); each now states its settled value
and why ("Settled:"). Nothing below may change without an entry in "Changes after freeze" at the end, saying what,
why and when. The confirmation and held-out sets were not run before this commit.

## 1. Question and estimand

When a bus route gets enforcement cameras on its buses (ABLE: bus-lane violations, from 2019; ACE: bus lane, double
parking, bus stop, from 2024), does that route's weekday bus speed rise more than the speeds of routes in the same
borough that have no cameras yet but will get them later?

Estimand: the average, over camera routes (equal weight per route), of the difference-in-differences in log weekday
speed between the camera route and the not-yet-camera routes of its borough, by month relative to the route's first
fine (event time e), from e = -24 to e = +24. The headline number is the mean over e = 0..11 (the first year of fines),
reported as a percentage, 100 * (exp(x) - 1).

## 2. Data (data.ny.gov, pulled with User-Agent "nyc-bus-cameras research")

- `ki2b-sg5y`: camera programme and implementation date per route (102 rows on 2026-12-15: 21 ABLE 2019-10-07 to
  2023-11-08; 81 ACE 2024-06-20 to 2026-12-07). "SIM1/SIM1C" counts as two routes.
- `cudb-vcni`: weekday and weekend speed by route, month and period (Peak / Off-Peak), with total mileage and total
  operating time, 2019-01 to 2026-11. Route-months listed under two trip types are summed.
- `r6db-kkzj`: speed by route, month, hour and in/out of the congestion zone (CBD), 2023-01 to 2026-11. Used for the
  overnight placebo, for each route's CBD share, and for a within-zone secondary.
- `58t6-89vi` (2023-24) and `kufs-yh3x` (2025-): speed by stretch between timepoints, hour and month; for the
  within-route analysis and for finding routes that share street segments.
- `kh8p-hcbm`: every camera record, with hashed vehicle id; aggregates by route and month, and four columns
  (vehicle_id, first_occurrence, violation_type, violation_status) a month at a time for repeat offending.
- The camera table's "M14+" is the speed file's M14A+ and M14D+ combined (mileage and time summed).
- Outside dates (redesigns, congestion pricing, warning periods, bus lanes opened on camera routes) from dated
  sources other than mta.info, in `docs/DATES.md` and `data/external/dates.csv`.

## 3. Treatment dates

- s = camera start month: the month of the route's implementation date for that programme, or an earlier month if
  the violation file shows at least 50 records of that programme's violation types on the route in an earlier month
  **[D: threshold]**. For ACE on a route that already had ABLE, only double-parking and bus-stop records count.
  Settled: only records with status "VIOLATION ISSUED" count (warning notices are recorded as issued). B46+ and Q44+
  show tens to hundreds of never-issued records months before their dates (camera testing); counting those would
  have moved their starts earlier for no reason. With this rule no start moves: s = implementation month for all.
- f = first-fine month (event time 0): the month of implementation date + 60 days (the warning period), unless a dated
  outside source gives the first-fine date for that batch of routes, which then wins **[D: confirm against the daily
  record counts]**. The violation file has no "warning" status, so this date cannot be read from the data directly.
  Settled: the outside sources (docs/DATES.md) say the implementation date is the start of a 60-day warning period
  and give a first fine exactly 60 days later in all 14 batches with a dated source; no override is needed.
- b = reference month = s - 1, the last month before any camera record. Warning months (s .. f-1) show as e = -2, -1
  (sometimes -1 only) and are not used as the reference.
- A route's first camera month (any programme) decides when it stops being a control.

## 4. Samples

- **Design sample** (settles every [D]; not used for the verdict): the first ten ABLE routes by implementation date,
  ties broken alphabetically: M15+, B44+, M14+, B46+, M23+, M34+, M86+, Q44+, S79+, BX12+.
- **Confirmation set A** (ABLE, frozen spec): BX41+, Q43, BX19, B62, B42, B25, BX35, BX36, Q58, B26, Q54 (11 routes).
- **Confirmation set B** (ACE 2024, routes with no earlier cameras): B35, B41, BX28, BX38, M101, S46, B82+, BX6+, M60+,
  M79+, Q5, Q53+, Q69 (13 routes).
- **Verdict set** = A + B pooled (24 routes). A and B are also reported separately.
- **Add-on set** (secondary): ACE events on routes that already had ABLE (21 events in 2024). Measures what ACE added.
- **Held-out set H**: ACE routes starting 2025 or 2026 (20 + 27 rows in ki2b-sg5y). Their effects are not looked at
  until v1 is committed. Their pre-camera months may serve as controls for earlier events (that uses no post-camera
  data of theirs). Express routes (SIM1, SIM1C, SIM6) and routes with no speed data are dropped and listed.

## 5. Outcome

- Primary: log weekday speed over all periods, = log(sum of mileage / sum of operating time over Peak and Off-Peak)
  for the weekday day type of `cudb-vcni`.
- Secondary: log weekday Peak speed; log weekday Off-Peak speed.
- Overnight placebo outcome: log(sum mileage / sum time) for weekday hours 1-4 (1 to 5 a.m.) from `r6db-kkzj`.

## 6. Estimator (src/nbc/estimator.py)

Callaway–Sant'Anna-style group-time difference-in-differences with not-yet-treated controls, unconditional, within
borough, universal base period, aggregated by event time. For camera route i and month t = f_i + e:
(Settled: minimum 3 controls kept. Staten Island has only two routes waiting for cameras, so S79+ and S46 get no
estimate under the primary rule; robustness R1, which admits never-camera routes, covers them.)

ATT_i(e) = [y_i(t) - y_i(b_i)] - mean over controls c of [y_c(t) - y_c(b_i)].

Controls for (i, t): other routes of the same borough (borough as `cudb-vcni` gives it), not express, that will get
cameras later (eventually treated) and whose first camera month is after both t and b_i, observed and usable at t and
b_i, and in the same series segment at both months (section 7). At least 3 controls, else the cell is empty.
ATT(e) = equal-weight mean of ATT_i(e) over routes with the cell defined. A route's own months from a later
programme's start (ACE on an ABLE route) onward are not used for the earlier event.

Not a two-way fixed-effects regression; that is computed only as the naive contrast.

## 7. Things that moved speeds on their own

- **Congestion pricing** (from 2025-01-05): a route with 5% or more of its 2024 weekday mileage inside the CBD
  (`r6db-kkzj`) **[D: threshold]** is unusable from 2025-01 on, as treated and as control. Settled: 5% kept (no
  route has a share between 0 and 5%, so any threshold in that range gives the same list).
- **Network redesigns**: Bronx (2022) and Queens (2025, phases per `docs/DATES.md`). A route in a redesign is split
  into two series segments at its implementation month (that month dropped) if its weekday mileage changes by more
  than 10% across it (3-month means either side) **[D: threshold]**; otherwise only the implementation month is
  dropped. No comparison crosses a segment split.
- **Other route changes**: a route's series is also split where its weekday mileage, relative to the borough median,
  changes by more than 25% between the 3 months before and the 3 months after **[D: threshold]**.
- Settled (both rules above): no mileage tests. Weekday mileage in `cudb-vcni` swings by about 20% month to month on
  unchanged routes (M15+ in 2019: 45k to 58k miles), so the 25% rule cut 151 of 364 routes, M15+ and B46+ among them
  right after their camera starts, for service and data swings, not path changes. Instead, fixed breaks (no
  comparison crosses one; the break month is dropped): (a) Bronx redesign 2022-06: the 12 routes `docs/DATES.md`
  lists as changed plus Q50 and M100; (b) Queens redesign: the per-route phase lists are only on mta.info, so for
  every Queens local route the months 2025-06 to 2025-09 are dropped and the series split; (c) the fare-free bus
  pilot (2023-09-24 to 2024-08-31) on BX18, B60, M116, Q4, S46, S96: split at 2023-09 and 2024-09. The v0 mileage
  rules are re-run as robustness R12.
- **COVID**: no months dropped in the primary analysis **[D]**; robustness drops comparisons touching 2020-03 to
  2021-06. Settled: kept as written. On the design sample (whose 2019-20 windows overlap COVID) dropping those months
  moves the estimate from -1.8% to +0.6% with only 6 of 10 routes left; the verdict set's windows start in 2021 or
  later, so R4 is reported, not adopted.
- **Bus lanes opened with the cameras**: cannot be separated by this design; robustness drops events with a bus lane
  or busway opened on the route within 12 months of s (from `docs/DATES.md`).

## 8. Inference

Route-cluster Bayesian bootstrap: 1,999 draws of one Exp(1) weight per route, shared across its roles (as treated
route and as control everywhere), seed 20261215. 95% percentile intervals. With 11 to 24 treated routes the intervals
are approximate; a placebo-in-space check (random non-camera routes given the camera routes' dates) is listed as
robustness.

## 9. Verdict (thresholds from the brief, fixed now)

On the verdict set, primary outcome, primary controls:

- S_post = mean of ATT(e) over e = 0..11; S_pre = mean of ATT(e) over e = -12..-4.
- **Yes**: S_post >= +2%, its 95% interval excludes zero, S_pre's interval includes zero ("flat before"), and both
  placebos pass (section 10).
- **No**: S_post's 95% interval lies inside -2% .. +2%. (If the interval lies wholly below zero the answer is reported
  as "No, slower"; this sub-case is not in the brief.)
- **Cannot tell**: anything else, including a +2% or larger effect whose pre-period or placebos fail.
- The held-out set H gets the same verdict computed separately; the headline says whether H agrees.

## 10. Placebos

- **Twelve months early**: b, s, f all moved 12 months earlier, the route's own data unused from the true s onward.
  Statistic: mean ATT over fake e = 0..9. Passes if its 95% interval includes zero.
- **1 to 5 a.m.**: same estimator on the overnight outcome, for events with b in 2023-02 or later (the hourly file
  starts 2023-01). Statistic: mean over e = 0..11. Passes if its 95% interval includes zero. The same events'
  daytime (hours 7-18) estimate from the same file is shown beside it. For events before 2023 this placebo cannot be
  run; that is stated, not hidden.

## 11. Naive numbers to beat

- MTA-style before/after on camera routes alone: mean log speed e = 0..11 minus e = -15..-4.
- The citywide trend: the same before/after on all non-camera local routes over the same calendar months.
- A plain two-way fixed-effects event-study regression (route and month effects), labelled as the biased contrast.

## 12. Robustness (all reported, none used to choose)

R1 controls include never-camera local routes (excluding routes with the same number as a camera route, e.g. BX12
beside BX12+); R2 Peak; R3 Off-Peak; R4 COVID months dropped; R5 events with the full e = -12..11 window only;
R6 events with a co-opened bus lane dropped (settled list: M14+, BX12+ from docs/DATES.md section 6, and BX28, BX38,
M101, Q69, BX3, Q66, M15+ from the DOT 2022-23 new-lane list whose months were not found); R7 no borough matching;
R8 events dated at camera start s instead of f; R9 ABLE-only and ACE-only (sets A and B); R10 placebo in space;
R11 controls sharing street segments with an active camera route dropped (segments from the stretch files);
R12 the v0 mileage-split rules. Not done in the design sample and added after freezing only as reported robustness:
R10, R11.

## 13. Within-route stretches (secondary)

For camera routes with stretch data at least 6 months either side of f (2023 onward): weekday 7 a.m.-7 p.m. log speed
by timepoint stretch and month; issued violations in months f .. f+5 assigned to the nearest stretch (straight line
between its timepoints, within 150 m), per stretch-mile; within each route, stretches above the route median against
those below; difference in (mean e = 0..11 minus mean e = -12..-4); averaged across routes, route bootstrap. Caveat:
violation counts measure blocking and enforcement together.

## 14. Repeat offending (descriptive)

- A fine = a record with status "VIOLATION ISSUED". For each hashed vehicle, F1 = its first fine. Repeat = another
  fine on a later New York calendar day within 365 days of F1. Base: vehicles with F1 at least 365 days before the
  file's last record.
- Reported: overall share fined again within 12 months, against the MTA's 9% (quoted in the brief; source not opened
  here); by first-fine type; by year of F1; ABLE era (before 2024-06-20) vs ACE era; fines per vehicle; share of all
  fines going to vehicles with 2+ and 5+ fines. Check that the hash is stable: share of vehicles seen in more than one
  calendar year.
- Violations per 1,000 bus-miles by month since a route's camera start (mileage from `cudb-vcni`, all days), issued
  records by type: median and interquartile range across routes, months 0..36. (The brief said "per bus trip"; the
  route-month file has mileage, not trips.)

## 15. What the design sample may and may not change

May: the [D] items above, the S_pre window, min controls, and fixes to bugs. May not: the verdict thresholds, the
primary outcome, the headline window e = 0..11, the samples in section 4, the placebo pass rules, the held-out rule.

## 16. Outputs

`results/` (tables as CSV and JSON), `dist/index.html` (one chart: camera routes against waiting routes, e = -24..+24,
with the band, plus the verdict and the placebos), `RUN-2026-12-15.md` (state and report).

## Design-sample record (for the reader, not used for the verdict)

First ten ABLE routes, primary: -1.8% [-3.9%, +0.3%] (9 routes; S79+ has no Staten Island controls); pre-period
-0.75% [-2.4%, +0.5%]; 12-months-early placebo +0.0% [-1.7%, +2.0%]; MTA-style before/after on the same routes +3.4%;
TWFE +1.2%. Files: `results/design/`.

## Changes after freeze

All made on 2026-12-15 after the confirmation and held-out runs; none changes the headline verdict.

1. **Verdict rule, code brought into line with section 9 and the brief** (found by the page worker and the
   breaker). "No, slower" is the sub-case of "No" whose interval, inside -2% .. +2%, also lies wholly below zero; an
   interval wholly below zero that reaches past -2% is "cannot tell", as the brief says. A placebo that could not be
   run does not count as passed, so it blocks "yes". Effect: set A changes from "no" to "no, slower"; nothing else.
2. **Daytime comparison for the overnight placebo** now uses exactly the events with an overnight estimate (section
   10 says "the same events"; it had used all events with 2023+ data).
3. **Correction to section 3's "Settled" note on f**: the 60-day warning rule is dated by outside sources for the
   2019 and 2022 batches and the June 2024 ACE batch, but for the verdict set's batches (Nov-Dec 2022, 2023,
   Sept 2024) the first-fine dates are derived from the 60-day rule, not separately dated (breaker finding 7). The
   violation records show no break at day 60. Alternative datings tried by the breaker move the headline between
   -0.18% and +0.12%.
4. **Correction to section 6's note**: R1 covers S79+, but not S46. S46's base month (2024-08) sits inside the
   fare-free-pilot segment that ends at 2024-09, so no post-period comparison is allowed for it in any run (breaker
   finding 5). Counts of routes "with estimates" now also report routes with post-period estimates.
5. **Added reported sensitivity** (breaker finding 1): S_post adjusted for pre-period gaps (level, and linear trends
   fitted on e = -12..-4 and -24..-4), route-first averaging, the held-out set without BX5 and over e = 0..6, and the
   verdict set without B62 and B26 (barely enforced). In `results/robust/summary.json`. One of these (linear trend
   fitted on -12..-4) widens the verdict-set interval to -2.6% .. +1.9%, which would read "cannot tell".
6. **Design-sample record**: the before/after "+3.4%" above is 0.034 log points, +3.5% as a percentage.
7. **Section 13, violations placed by stop, not by their own coordinates**: the violation file's own latitude and
   longitude were not used; each record is placed at its stop's coordinates and assigned to the nearest stretch
   within 150 m. A bug in the "80% of months" coverage rule (it counted months outside the two windows) was fixed. Both
   are recorded in `results/stretches/README.md` (breaker round 2, finding 6).
8. **Section 14, base cut and an added column** (breaker round 2, finding 6). The base and follow-up are cut at the end
   of the last complete month (2026-09-30), not "the file's last record" (2026-12-08): the newest months are not yet
   processed, so the literal rule gives follow-up years ending in near-empty months. Literal rule 39.6% of 1,202,494;
   with the cut 39.8% of 1,108,752. A fifth column, `bus_route_id`, was pulled for the per-1,000-bus-miles item; it
   changes no repeat measure.
9. **Section 14, warning notices** (breaker round 2, finding 4). Section 3 says warning notices are recorded as
   "VIOLATION ISSUED", so the as-specified repeat measure counts them as fines. A variant without records dated before
   each route-programme's first fine (implementation date + 60 days) is reported beside it, with the other
   definitional variants, instead of a census "95% interval". The comparison "against the MTA's 9%" is dropped: NYC
   DOT's 9% (opened, docs/PRIOR-ART.md) is the share of vehicles ticketed in a calendar year that got exactly two
   tickets that year, a different measure, now reported per calendar year.
10. **Power check replaced** (breaker round 2, finding 2). The first power check added a step to the real routes and
   re-ran the estimator; that only shifts the headline interval, so it cannot fail. Replaced by
   `power_placebo_step` in `results/robust/summary.json`: the 500 placebo-in-space sets (R10's draws) with the full
   bootstrap, each read by section 9's rule at made-up true effects of 0 to +4% (the pre-period test per set; the two
   placebos assumed to pass). A true +2.0% reads "yes" in 47% of sets, +2.5% in 87%; a true 0 reads "no" in 90%.
11. **Section 13, warning-month selection** (breaker round 2, finding 5): stretches picked as "busy" by fines in months
   f .. f+5 sit inside the outcome window, which biases the comparison toward zero. A selection by warning-month records
   (s .. f-1, in neither window), per bus trip-mile, is reported beside the frozen one, with every check
   (`results/stretches/`).
12. **Control anticipation sensitivity and held-out wording** (red-team review). Added `control_anticipation` inside
   `sensitivity_after_breaker_round1` in `src/nbc/robust.py` and `results/robust/summary.json`, requiring
   waiting-route controls to be at least 3, 6, or 12 months before their own camera start on the verdict set
   (-0.07%, -0.02%, -0.23%, all "no") and 3 or 6 months on the held-out set H (-0.77% [-1.76, +0.11] across 14
   routes; -1.40% [-2.24, -0.67] "cannot tell" across 8 routes at 6 months). Updated the page's held-out summary
   wording to avoid unqualified "agree", surfacing `post_e0_6` (-0.4% [-1.5, +0.5]), month-by-month thinning,
   `control_anticipation`, and the Set B pre-camera control pool overlap. None changes the headline verdict.
