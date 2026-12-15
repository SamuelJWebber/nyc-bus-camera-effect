# Within-route stretches (SPEC section 13): did the stretches with the most fines speed up more?

Proof level: **seen on the data** (data.ny.gov pulls of 2026-12-15, 16:20-16:24 UTC). The code is
`src/nbc/stretches.py`; the fixture tests are `tests/test_stretches.py` (19 tests, no network).

## The answer in plain words

The route-level study (`results/verdict.json`) found that whole-route speeds did not change when fines
began. This is the sharper test inside each route. A camera route is cut into stretches between its
timepoints. The stretches where the cameras issued the most fines per mile in the first six months
are set against the same route's other stretches. If the cameras sped up buses where they fined
drivers, those stretches should have gained more speed after fines began.

**They did not gain measurably more.**

- **Primary routes** (12 routes, 118 stretches: B26 from the 2023 ABLE set and 11 of the 13 ACE-2024
  routes): high-fine stretches changed by **+1.0% [95% interval -0.8%, +3.5%]** relative to
  low-fine stretches. That small plus comes from one stretch. M79+'s western terminal loop changed
  path twice inside the window (road distance 0.858, then 0.510, then 0.945 mi), so its speed
  "rose" 68%. Drop the stretches whose path changed and the figure is **-0.1% [-1.3%, +1.2%]**.
  Only 5 of the 12 routes have a positive difference.
- **Held-out ACE 2025-26 routes** (17 routes, 200 stretches, looked at separately):
  **-0.5% [-1.2%, +0.3%]**. Here high-fine stretches gained slightly *less*, but the interval
  includes zero.
- **Before fines (placebo).** The high-fine stretches were not already pulling ahead. Comparing
  e = -8..-4 with e = -12..-9 gives -0.7% [-3.7%, +1.7%] on the primary routes and -0.2%
  [-1.8%, +1.0%] on the held-out routes.
- **Dose-response.** On the primary routes the slope of a stretch's speed change on
  log(1 + fines per mile), taken within routes, is +0.0039 log points [+0.0008, +0.0085]. Read
  plainly: a stretch with 100 times another's fines per mile gained about 1.8% more. This slope also
  rests on the M79+ terminal stretch. Without the path-changed stretches it is +0.0019
  [-0.0011, +0.0049], about 0.9% per hundredfold. On the held-out routes it is -0.0021
  [-0.0060, +0.0011], about 1% less per hundredfold.

This agrees with the route-level verdict: no sign that camera fines sped buses up, here even on the
stretches where most fines were issued. The test is coarse (see "Weak spots"), so it rules out large
within-route effects, not small ones. The held-out interval reaches at most +0.3%. The primary
interval reaches +3.5% as specified and +1.2% with the path-changed stretches removed.

## How it was done

- **Routes and dates.** Event month f (the first-fine month) comes from `nbc.study.camera_starts(Config())`.
  The sets are SPEC section 4's verdict set (A + B) and held-out set H, from `nbc.study.build_events`.
  H is non-express ACE routes of 2025-26 with no earlier cameras.
- **Speeds.** The stretch files are 58t6-89vi (2023-24) and kufs-yh3x (2025 to 2026-11). They are
  queried one route at a time with one aggregate query: weekdays (`day_of_week` not Saturday or
  Sunday), hours 7-18 (7 a.m.-7 p.m.), grouped by route, direction, timepoint pair, year and month.
  The datasets have a trip count (`bus_trip_count`), so speeds are trip-weighted:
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
- **Fines.**
  - Source: kh8p-hcbm, status VIOLATION ISSUED, `first_occurrence` in f .. f+5 (six months).
  - Counts are grouped by the nearest bus stop (`stop_id`, `bus_stop_latitude/longitude`) and
    violation type.
  - Each stop's count goes to the nearest stretch of either direction, measured from the stop to the
    straight line between the stretch's two timepoints in local equirectangular metres, if it lies
    within 150 m.
  - Intensity = fines / stretch road miles.
- **Split.** Within each route, "high" stretches are those above the route's median intensity, "low"
  those at or below it.
  - D_r = mile-weighted mean Δ(high) minus mile-weighted mean Δ(low). The unweighted version is a check.
  - The headline is the mean of D_r over routes, with each route weighted equally, shown as
    100 x (exp(x) - 1).
  - The 95% intervals come from a route bootstrap: routes resampled with replacement, 1,999 draws,
    seed 20261215, percentile intervals.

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

## Which kh8p-hcbm route labels were used

Some camera routes' records sit under another label (data/README.md and the MTA's overview table of
shared corridors). Labels fall into two kinds:

- **Own labels.** All of a route's records under its own labels are counted. The fines that fall
  more than 150 m from every stretch make up the "unassigned" share.
- **Borrowed labels.** These are shared-corridor labels whose records may come from this route's
  buses. Only records within 150 m of this route's stretches are kept; the rest belong to the other
  route and are not called unassigned.

The labels used:

- BX28 and BX38: `BX28-BX38` is an own label for both, and each borrows the other's label (the MTA
  says the two share most of their route, and bus-stop and double-parking records go under either).
- B82+ also uses `B82`, BX6+ uses `BX6`, and BX22 uses `BX12/BX22`. None of these held records in
  the six-month windows used.
- B26 borrows `B25`. The MTA's table gives B25/B26 on Fulton St and Cadman Plaza W the label B25.
  B26's own label has only 72 fines, all bus-lane, so **B26's intensity rests almost entirely on
  B25-labelled records** (3,087 kept).
- B35 borrows `S46`, per the MTA note that B35 bus-lane records on Church Av are labelled S46.
- M60+ borrows `M101` (125 St). M100 borrows `M101` (Amsterdam Av / W 163 St and W 125 St).
- All other routes use their own label only.

The "own labels only" check below drops every borrowed record.

## Checks (all in `summary.json`)

| check | primary (12 routes) | held-out (17 routes) |
|---|---|---|
| headline, mile-weighted D_r | +1.0% [-0.8, +3.5] | -0.5% [-1.2, +0.3] |
| unweighted D_r | +1.9% [-0.3, +4.8] | -0.6% [-1.6, +0.3] |
| pre-period placebo, mile-weighted | -0.7% [-3.7, +1.7] | -0.2% [-1.8, +1.0] |
| pre-period placebo, unweighted | +1.0% [-1.9, +3.8] | +0.2% [-0.8, +1.2] |
| own labels only (no borrowed records) | +0.8% [-1.4, +3.5] | -0.6% [-1.4, +0.1] |
| direction-pooled assignment (each stop counts for the nearest stretch of *each* direction) | -1.9% [-4.7, +0.4] | +0.1% [-0.8, +1.0] |
| routes with >= 4 stretches | +1.8% [-0.5, +5.1] (9 routes) | -0.5% [-1.2, +0.3] (17) |
| no ACE censor (adds Q54, B26 gets 12 post months) | +1.1% [-0.5, +3.5] (13 routes) | — |
| *added after first look:* path-changed stretches dropped | -0.1% [-1.3, +1.2] | -0.5% [-1.2, +0.3] (none flagged) |
| *added after first look:* 300 m cut-off | +0.8% [-1.3, +3.4] (unassigned 26%) | -0.4% [-1.1, +0.4] (unassigned 9%) |
| dose-response slope (log points per unit of log(1 + fines/mile)) | +0.0039 [+0.0008, +0.0085]; +0.0019 [-0.0011, +0.0049] path-changed dropped | -0.0021 [-0.0060, +0.0011] |

Every D_r interval in every check includes zero. The primary dose-response slope does not: it
excludes zero as specified, and under the no-ACE-censor and 300 m variants (+0.0049
[+0.0016, +0.0095] and +0.0041 [+0.0013, +0.0076]). It includes zero once the path-changed
stretches, M79+'s terminal loop among them, are dropped. The D_r checks scatter between about -2%
and +2%.

`summary.json` also has `naive_before_after_all_stretches_w`: the mile-weighted mean change of all
of a camera route's stretches (+1.4% primary, -0.9% held-out). That figure has no comparison routes,
so it is **not** an effect estimate; the route-level study is the one that has them.

## Weak spots (read before using the numbers)

- **Violation counts measure blocking and enforcement together.** A stretch with many fines may be
  where buses were blocked most, and so had the most to gain. It may also be where traffic is worst
  and a camera changes little. The fines are counted in f .. f+5, inside the post window, so they are
  partly an outcome themselves. Where cameras cleared a lane quickly, fines fall and that stretch
  can land in "low". That pulls D_r towards zero or below.
- **Timepoints are few, and the lines between them are straight.** SBS routes have 1-3 stretches a
  direction (B82+ has 3 in all, BX6+ and M60+ keep 2 after the 80% rule). Their straight lines miss
  curving streets by hundreds of metres, so **41% of own-label fines on the primary routes (21% on
  the held-out routes) are unassigned** at 150 m: up to 78% on M60+, whose LaGuardia chord crosses
  no street the bus uses. A route with 2 stretches gives a D_r from one stretch against another.
  The 300 m and ">= 4 stretches" checks do not change the picture.
- **Direction is noisy.** Each stop's fines go to the nearest stretch of either direction, and the
  two directions' lines are often metres apart, so which direction gets them is close to arbitrary.
  The direction-pooled check flips the primary sign (-1.9%), another reason to read the primary
  number as "about zero".
- **Some dropped stretches are renumbered timepoints, not route changes.** M60+'s E 125 St /
  Lexington Av timepoint changes stop id (403671 to 405421) at the same corner. A rule merging
  same-name, same-place timepoints would recover them; this was not done.
- **Terminal stretches are odd.** Loops and layover stretches have path changes and extreme speeds:
  BX38's 0.03-mile Bainbridge Av / E 206 St to itself runs at 0.6-0.8 mph. The path-change check
  catches the worst of them (5 stretches on the primary routes, 0 on the held-out routes).
- **Recent fines are incomplete.** Issued records lag from 2026-10 (data/README.md). The six-month
  fine windows of **B12 (2026-05..10) and B15 (2026-06..11)** are therefore truncated. Within a route
  this scales every stretch alike, so the split should hold, but the counts are short.
- **Small n.** There are 12 primary and 17 held-out routes, and the route bootstrap's intervals are
  approximate at that size.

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

## Files

- `summary.json`: definitions, the headline, the placebo, the slope and every check (each with
  n_routes, n_stretches, the unassigned share, borrowed fines kept and stretches dropped),
  exclusions with reasons, labels, truncated windows, and the request record.
- `per_route.csv`: one row per candidate route, with eligibility, reason, months, stretch counts,
  fines by type and label, assignment counts, D_r variants and the within-route slope.
- `per_route_check_*.csv`: the same table under each check.
- `per_stretch.csv`: one row per stretch used, with timepoints, coordinates, miles, presence, months
  per side, y before and after, Δ, Δ_pre, fines, intensity, group (plus the own-label and
  direction-pooled versions), and the road-distance spread with the path-change flag.

**Rerun.** `PYTHONPATH=src python3 -m nbc.stretches analyse` uses `cache/stretches/` only (about 25 s).
`... pull` refetches whatever is missing from the cache.

**Requests.** 80 aggregate queries on 2026-12-15, 16:20-16:24 UTC, plus 4 small probes beforehand.
They went to data.ny.gov only, with User-Agent `nyc-bus-cameras research`, no token, and at least 1 s
apart. **No HTTP 429 or 403** was received, and `cache/STOP-DATA-NY-GOV` was not written.
