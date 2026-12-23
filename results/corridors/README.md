# R13: fixed-camera corridors and DOT bus lanes (added after the freeze)

**Status: after-freeze robustness check.** SPEC v1 does not list R13. It was designed and run on 2026-12-15, after the
verdict was computed. It is reported and was not used to choose anything. Every number below is **seen on the data**
(2026-12-15) unless it says otherwise. Code: `src/nbc/corridors.py` (`PYTHONPATH=src python3 -m nbc.corridors`, about
15 s, no network). Tests: `tests/test_corridors.py`.

## Why

The controls are routes "still waiting for bus-mounted cameras". But many waiting routes already ran on corridors with
NYC DOT fixed (stationary) bus-lane cameras, or got new or changed DOT bus lanes during the study window. And DOT
bundles cameras with new lanes on treated routes (`docs/DATES.md` section 6, "What should change" item 5). R13 codes
both things per route and re-runs the verdict set without them.

## What was done

1. **Pulled NYC DOT "Bus Lanes - Local Streets"** (ycrg-ses3, data.cityofnewyork.us): 4,068 lane segments in 3
   requests, all HTTP 200, no 429 or 403. Saved to `data/external/dot_bus_lanes.csv`, with geometry reduced to midpoint,
   bearing and length. Provenance is in `data/README.md`.
2. **Built a per-route table**, `data/external/route_corridor_flags.csv`. It has one row for each of the 280 local
   (non-express) routes of `study.build_routes`, using the study's route ids.
3. **Ran R13a-d** with the study's own `Runner`, events `AB`, the primary outcome and estimator, and
   not-yet-treated same-borough controls. Only `eligible_control` (R13a-c) or the event list (R13d) changes.

## The matching rule

A route "runs along" street S on one timepoint-to-timepoint segment A -> B of `data/route_segments.csv.gz`. Both
source months (2023-10 and 2025-10) and both directions are used.

- **N (names).** S is a cross street of both timepoint names ("1 AV/E 14 ST" -> "1 AV/E 23 ST": 1 AV), after
  normalisation in the route's borough. The segment touches the DOT lanes on S whose midpoint is within 150 m of the
  straight chord A-B.
- **G (geometry).** G applies only to segments with no N street, and only if road distance is at most 1.25 x the
  chord.
  - DOT lanes lying along the chord compete for 25 m slices of it: the midpoint must be inside the chord and the
    bearing within 30 degrees of it. Each slice goes to the nearest lane, so parallel avenues do not both match.
  - A lane may compete if it is within 120 m of the chord line. It may compete in a wider band if its street is
    named at one end of the segment, or DOT labels it with this route (`sbs_route1-3`). The wide band is the
    sagitta of the road length over the chord, sqrt(3 L (s - L) / 8), at most 600 m.
  - A street whose lanes win 300 m or more, and either 20% of the chord or 500 m, is matched.
  - G exists because timepoints are sparse. BX12+ has one 8 km segment from Broadway/Isham St to Westchester
    Av/Bruckner Blvd, and Fordham Rd is in neither name.
- **L (labels).** A lane that DOT labels with an SBS route, and that the route has not touched yet, is given to the
  route's nearest segment. This covers M60+ on 125th St, whose segments wind too much for G.
- **Normalisation.** AV/AVE/AVENUE -> AV, ST/STREET -> ST, BL/BLVD -> BLVD, PY/PKY -> PKWY, HY -> HWY, and so on.
  1ST/FIRST -> 1, MC DONALD -> MCDONALD, F D R -> FDR, AVENUE X -> AV X, B 104 ST -> BEACH 104 ST. A trailing
  side-road letter is dropped (PELHAM PKWY S, HOYT AV N).
  - E/W prefixes are dropped only in Manhattan and the Bronx, where "E 14 ST" and "W 14 ST" are one street. They are
    kept for East/West Broadway and East/West End Ave.
  - Brooklyn's E 14 St stays apart from 14 St.
  - Manhattan's Malcolm X Blvd is Lenox Av; Brooklyn's is not.
- **Borough.** Lanes carry their own borough, so geometry settles it. Q24 on Brooklyn's Broadway does not pick up
  Queens Broadway lanes.
- **Flags.**
  - `fixed_camera_corridor` (primary): the route touches a DOT lane on a street of the section 6 list for that lane's
    borough. A lane is required, so this is the bus-lane part of S.
  - `fixed_camera_corridor_name_only`: rule N alone, on the route's borough list, with no lane needed. This is the
    loose reading.
  - `bus_lane_years`: every non-zero year1/year2/year3 of the touched lanes.
  - `bus_lane_change_2018_on`: any of those years is 2018 or later.
  - `lane_change_near_first_fine` (verdict-set routes only): a year equals the first-fine year or the year before.

## How good the matching is (measured)

- **Hand check (`hand_check.csv`).** I made it after the last rule change. It is my own judgement from the timepoint
  names, lane positions, DOT labels and knowledge of the routes. I used no route maps (mta.info is off limits), and I
  am the same agent who built the rule, so it is not an independent check.
  - **15 random route-street matches** (seed 20261215, out of 238): 15 correct. 0/15 still allows an error rate up to
    about 22% (95% upper bound).
  - **Every match that sets a flag for a waiting route** (85): 78 correct, 2 wrong, 5 unsure. That is **2.4% wrong,
    and 8.2% if every unsure one is wrong**.
    - Wrong: B41 and B103 on Fulton St. Both use Livingston St, one block south of the Fulton Mall. Each wrongly
      makes the route a fixed-camera route.
    - Unsure: B38 on Fulton St, B62 on Jay St, BX36 on White Plains Rd, M86+ on 5th Ave (a DOT label on a street it
      crosses), Q43 on Jamaica Av.
  - Two matches are correct as streets but overstate the extent: Q17 and Q25 on Main St. They also pick up Main St
    lanes south of where those routes turn onto Kissena Blvd.
- **DOT's own SBS labels as truth for rules N and G (labels switched off; `sbs_lane_recall.csv`).**
  - On 17 SBS routes, 20 of the 47 labelled streets were found (43%). Median lane-level recall is 0.57.
  - Of the lanes matched to an SBS route, a median 99% are labelled for it. That is a lower bound on precision.
  - So the rules are precise but miss streets when timepoints are far apart. In production, rule L closes that gap
    for SBS routes. Local routes carry no labels, so their recall is **not measured**. The likely error is a waiting
    route that runs on a lane street without being flagged, which makes R13a-c drop too few controls rather than too
    many.
- **Normalisation errors (`normalisation_check.csv`).** 16 of the 128 DOT street names (by borough) match no
  timepoint name.
  - Most are streets no route has a timepoint on: Battery Pl, Trinity Pl, Washington Bridge, Beach 59 St, Queens
    Plaza.
  - A few are naming gaps the rule cannot bridge: 86 St Transverse vs 86 St, Flatbush Av Extension, Elton Av, Bronx
    River Av, and DOT's "Connector" and "DR MLK JR BLVD EN WASHINGTON BR".
  - Errors fixed during development: F D R vs FDR; Hoyt Av N/S and Pelham Pkwy South vs plain names; B 104 St vs
    Beach.
- **Development history.** The parameters were set while looking at matches, never at estimates. A first version
  with a wide band for every street produced false positives: BX2 on Webster Av (it runs the Grand Concourse), B63 on
  Livingston St (Atlantic Av), M15+ on Broadway, and B62 on Queens' 21st St. That is why the wide band now needs a name
  or a label. These cases are pinned as must-not-match tests. Another false positive found in review is unchanged:
  M7 on 8th Ave, a narrow-band chord crossing the grid at a shallow angle. It only adds the year 1982 to M7, so it
  moves no flag.

## Flags (seen on the data)

- Of the 280 local routes, 107 are on a lane-confirmed fixed-camera corridor and 149 touch at least one DOT lane.
- **Of the 79 waiting routes** (eligible controls that get cameras later):
  - 42 are on a fixed-camera corridor (29 by names alone);
  - 42 have lanes opened or changed in 2018 or later;
  - 53 have one or both.

## Results (verdict set AB; seen on the data)

Post = mean ATT over e = 0..11 and pre = mean over e = -12..-4, both as percent = 100*(exp(x)-1), with 95% bootstrap
intervals. "n" is the number of treated routes with post estimates. The class uses the SPEC section 9 interval rule
only: "no" means the interval lies inside ±2%. The pre-period and placebos are not re-applied.

| run | post | pre | n | class | waiting dropped | waiting left (Mn, Bx, Bk, Qn, SI) |
|---|---|---|---|---|---|---|
| primary (re-run, = committed verdict) | -0.02% [-0.88%, +1.02%] | -0.34% [-1.21%, +0.44%] | 23 | no | 0 | 17, 19, 21, 19, 3 |
| R13a no fixed-camera controls | +0.00% [-0.86%, +1.10%] | -0.26% [-1.23%, +0.67%] | 23 | no | 42 | 7, 12, 9, 7, 2 |
| R13a, name-only reading | -0.05% [-0.87%, +0.97%] | -0.29% [-1.13%, +0.53%] | 23 | no | 29 | 8, 17, 13, 10, 2 |
| R13a, hand-corrected (B41, B103 kept) | -0.00% [-0.87%, +1.11%] | -0.27% [-1.23%, +0.65%] | 23 | no | 40 | 7, 12, 11, 7, 2 |
| R13b no controls with lanes opened/changed 2018+ | -0.01% [-0.90%, +1.06%] | -0.46% [-1.41%, +0.48%] | 23 | no | 42 | 10, 9, 12, 4, 2 |
| R13c neither | +0.13% [-0.80%, +1.29%] | -0.37% [-1.41%, +0.63%] | 23 | no | 53 | 6, 6, 8, 4, 2 |
| R13c, hand-corrected | +0.15% [-0.78%, +1.30%] | -0.37% [-1.39%, +0.62%] | 23 | no | 52 | 6, 6, 9, 4, 2 |
| R13d lanes opened/changed in first-fine year or year before | +0.87% [-0.24%, +2.47%] | +0.06% [-0.93%, +1.20%] | 5 | cannot tell | - | - |
| R13d the other verdict-set routes | -0.30% [-1.25%, +0.98%] | -0.44% [-1.59%, +0.54%] | 18 | no | - | - |

**Reading.** Dropping fixed-camera and new-lane controls does not move the answer. All control-side variants stay
"no". Their point estimates are within 0.17 points of the primary, and their intervals are at most 0.19 points
wider (1.90 points wide in the primary, 2.09 in R13c).

**What R13c does to the control pool.** The waiting routes left are:
- Manhattan: M100, M116, M31, M57, M7, M79+
- Bronx: BX15, BX17, BX2, BX20, BX21, BX7
- Brooklyn: B1, B11, B12, B15, B60, B63, B68, B8
- Queens: Q10, Q101, Q65, Q80
- Staten Island: S46, S61

What that does to each borough's events (`per_event_post_cells.csv`):
- **Staten Island** is left with 2 waiting routes, under min_controls = 3. Its only verdict-set event, S46, had no
  estimate even in the primary run: one control at its date, and its base month sits inside the fare-free segment.
  So nothing changes.
- **Queens** is left with 4. Q5, Q53+ and Q69 (first fine Nov 2024) keep 3 controls up to e = 1 and 2 from e = 2 on,
  so their post cells fall from 7 to 2 (e = 0, 1). The same happens in R13b. Q43, Q54 and Q58 keep 3 or more.
- **Bronx**: BX28, BX38 and BX6+ fall to 3 controls but keep all 12 post cells.
- Brooklyn and Manhattan events keep all their cells. The Sept 2024 Manhattan events (M101, M60+, M79+) have 2 post
  cells in every run because of congestion pricing.

**R13d (bundling).** Five verdict-set routes had matched lanes opened or changed in the first-fine year or the year
before:
- B41: Flatbush Av 2024 and 2025, Livingston St 2023; first fine 2024-11.
- BX28 and BX38: Gun Hill Rd 2023; first fine 2024-11.
- BX35: Washington Bridge 2023; first fine 2023-06.
- M101: 3rd Ave 2023 and 2025, Lexington Av 2022; first fine 2024-11.

These five show +0.87% [-0.24%, +2.47%] ("cannot tell"). The other 18 show -0.30% [-1.25%, +0.98%] ("no"). The
difference points the way bundling would (new lanes speeding the camera routes), but with 5 routes the interval
crosses both zero and +2%, so it is not evidence either way.

R13d overlaps the frozen R6 list (BX28, BX38, M101). It adds B41 and BX35, and leaves out Q69, whose 21st St lanes date
from 2022, two years before its Nov 2024 first fine.

**Year granularity is coarse.** DOT gives the year a lane went into effect (year1) and the years of its first two
design or hours changes (year2, year3), not months. "The first-fine year or the year before" therefore reaches back
12 to 23 months before the first fine (depending on its month) and forward to the end of its calendar year. A lane
opened after the first fine, in the same year, counts as bundled.

## Caveats

- **The DOT dataset is a snapshot** (rows last updated 2026-04-06). Removed lanes are absent, only the first two
  modifications are recorded, and 16 segments have year1 = 0 (unknown).
- **The fixed-camera list names corridors** (DOT's 2024 report, through 2023), not camera locations or start dates.
  "Lane-confirmed" means a DOT bus lane on that street touches the route, not that a camera sits on that stretch. Start
  dates are unknown, except that the 2020-08-07 expansion corridors are newer (column
  `fixed_camera_2020_expansion`). Some fixed cameras therefore started during the study window, not before it.
- **Paths come from straight chords between timepoints in 2023-10 and 2025-10 only.** A route that moved before 2023
  is matched on its later path, as is a Queens route between 2023 and 2025 (the 2025 redesign; both months are used).
- **Recall on local routes is not measured.** Fixed-camera or lane streets a waiting route runs on, with no timepoint
  naming them and no DOT label, are missed.
- **The hand check is by the builder and without route maps.** The 2.4% / 8.2% error rate applies to the flag-setting
  matches of waiting routes, not to missed streets.
- Dropping 40-53 of 79 waiting routes leaves thin borough pools (Queens 4, Staten Island 2), so the R13c estimate
  rests on fewer comparisons than the primary.

## Files

- `../../data/external/dot_bus_lanes.csv`: the DOT pull, one row per lane segment (4,068).
- `../../data/external/route_corridor_flags.csv`: one row per local route (280), with the flags, the matched streets
  ("Borough:STREET"), counts and shares of segments, and the share of road distance.
- `segment_matches.csv`: one row per (route segment, street) match, with its rule, lanes and years.
- `hand_check.csv`, `sbs_lane_recall.csv`, `normalisation_check.csv`: the error checks above.
- `summary.json`: config, every run's summary (log points and percent), the R13 block and matching-error counts.
  `att_*.csv`, `per_event_*.csv` and `per_event_post_cells.csv` hold the estimator output.
