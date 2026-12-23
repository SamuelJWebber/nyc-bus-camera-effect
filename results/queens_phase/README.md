# Queens redesign: each route's phase from the data, and per-route breaks

**This is a sensitivity check added after the freeze. It is not part of SPEC.md v1.** It was added on 2026-12-15, after the confirmation
and held-out runs. Proof level: **seen on the data** throughout. Code: `src/nbc/queens.py`; tests: `tests/test_queens.py`.
Reproduce from saved data with `PYTHONPATH=src python3 -m nbc.queens`. The pull is a separate step:
`python3 -m nbc.queens fetch`.

## What was done

- **The frozen gap.** SPEC section 7 drops 2025-06 to 2025-09 for all 99 Queens local routes and splits each series there
  (`study.structural_breaks`). It does this because the list of which routes changed in which phase is published only on
  mta.info.
- **Reading each route's phase from the data.** I used kufs-yh3x (segment speeds, 2025 onward) on data.ny.gov. For each
  month from 2025-04 to 2025-11, one aggregate request summed trips per route, direction, timepoint pair and road
  distance (`route_id like 'Q%'`, `not like 'QM%'`). One more request checked row counts, and two more fetched stop names
  and coordinates. That is 11 requests, all HTTP 200, with no 429 or 403. The User-Agent was "nyc-bus-cameras-study".
  The summed row counts equal the source counts in every month.
- **Phase rule, fixed before any rerun.** For each route, take the trip-weighted mix of its timepoint pairs. School
  trips are left out, because they stop over the summer. A stop-id relabel counts as no change if both stops are within
  60 m of each other and the road distance is unchanged. A distance change of more than 0.05 mi on the same pair counts
  as a path change. The threshold is tau = 0.10, meaning 10% of trips moved. From April to May (before any phase), 82 of
  86 routes moved 2% or less. The largest move was Q35's 13%.
  - **Phase 1:** the mix moved between May and July, and July still holds in October. June and July are dropped and
    split.
  - **Phase 2:** May to July is stable and the mix moved between July and September. August and September are dropped
    and split.
  - **None:** no move in either window, and weekday mileage (cudb-vcni) is within 25% of the Queens median change. No
    break.
  - **New or retired route:** the route's first or last month is at a phase. That phase's two months are dropped.
  - **Unclear:** anything else. Most of these changed in both windows. The frozen four-month drop is kept.
- **Reruns.** AB, A, B and H were rerun with `nbc.run.Runner`, using the frozen breaks and then the per-route breaks. Only
  the four "all Queens local routes" entries were replaced. The Bronx, fare-free and dated CB10 breaks are unchanged.
  Placebos (12 months early, overnight) and R1 (never-camera controls) were also run for AB and H.

## Phase table (`data/external/queens_redesign_phase.csv`)

Counts for the 99 routes of the frozen window:

| phase | n | routes |
|---|---|---|
| 1 | 34 | Q1 Q2 Q3 Q4 Q5 Q12 Q13 Q15 Q16 Q23 Q25 Q26 Q28 Q29 Q30 Q31 Q37 Q39 Q43 Q46 Q48 Q50 Q54 Q55 Q59 Q77 Q83 Q85 Q88 Q110-Q114 |
| 2 | 15 | Q7 Q10 Q11 Q18 Q19 Q24 Q33 Q40 Q52+ Q56 Q64 Q69 Q101 Q103 Q104 |
| none | 5 | Q49 Q53+ Q70+ Q72 Q100 |
| new_route | 16 | 15 first seen in 2025-06 (Q14 Q20 Q45 Q51 Q61 Q63 Q74 Q75 Q82 Q86 Q87 Q89 Q90 Q98 Q115); Q80 first seen in 2025-08 |
| retired | 5 | Q15A Q20A Q20B Q34 (last month 2025-06); Q21 (last month 2025-08) |
| unclear | 24 | 22 changed in both windows or changed again after July; T321 and T323 (temporary routes, not pulled) |

Examples:

- **Q5 (set B): phase 1.** Between May and July, 8 of 20 pairs were replaced and 31% of trips moved: the Jamaica
  terminal moved from Archer Av/Parsons to Jamaica Center Bay A, and the eastern end split towards Laurelton Pkwy and
  Green Acres. July to October moved 5%.
- **Q69 (set B): phase 2.** Between July and September, 40% of trips moved. Northbound, the 44 Dr/21 St timepoint was
  dropped, and the path from 28 St/Queens Plaza S to Ditmars Blvd went from 3.77 mi to 3.3 mi. May to July moved 1%.
- **Q53+ (set B): none.** In raw stop ids, 65% of pairs "changed" in September. Those were relabels: Queens Blvd/59 Av
  went from 553333 to 504404 and Hoffman Dr/Woodhaven from 552993 to 553448, with the same names and distances. After
  matching relabels, 1% of trips moved.
- **Q9 (CB10 phase 2): unclear.** The terminal moved at the start of June (33% of trips), and then most of the route
  changed in September (50%).

Checks against other sources:

- **Route counts.** Phase 1 retired 4 local routes (Q15A, Q20A, Q20B, Q34) plus the express QM3, which was not pulled.
  That makes 5, matching the "5 discontinued" in docs/DATES.md. Phase 2 added 1 route (Q80) and retired 1 (Q21), matching
  "1 new, 1 discontinued".
- **The CB10 deck**, the only per-route list outside mta.info, has 14 routes. 10 agree with the data. Q8, Q9 and Q60 are
  unclear: their CB10 phase-2 change is visible, but they also changed in June. Q37 disagrees: it changed at the start
  of June (a new short-turn pattern), and at phase 2 only a stop id was relabelled. The frozen dates.csv entry still
  drops August for Q37.
- **Mileage (cudb-vcni, an independent file).** 15 routes moved more than 25% against the Queens median between May and
  July, and all 15 show a timepoint change in the same window. Between July and September, 4 of 5 do. The exception is
  Q58, whose cudb-vcni mileage for 2025-07 is less than half the neighbouring months while its kufs-yh3x trips are
  steady. That looks like a quirk in cudb-vcni.

## Results (seen on the data; percent = 100*(exp(x)-1), 95% interval)

S_post is the mean over e = 0..11. S_pre is the mean over e = -12..-4. "n post" is the number of routes with post
estimates.

| set | breaks | n post | S_post | S_pre | verdict (SPEC section 9) |
|---|---|---|---|---|---|
| AB (verdict set) | frozen | 23 | -0.02% [-0.88, +1.02] | -0.34% [-1.21, +0.44] | no |
| AB | per-route | 23 | -0.02% [-0.88, +1.02] | -0.34% [-1.21, +0.44] | no |
| A | frozen = per-route | 11 | -0.87% [-1.67, -0.05] | -0.92% [-1.63, -0.33] | |
| B | frozen = per-route | 12 | +1.08% [-0.53, +2.65] | +0.19% [-1.40, +1.46] | |
| H (held out) | frozen | 19 | -0.14% [-0.92, +0.66] | +0.13% [-0.39, +0.63] | no |
| H | per-route | 19 | -0.14% [-0.92, +0.66] | +0.13% [-0.39, +0.63] | no |
| AB, R1 (never-camera controls too) | frozen | 23 | -0.06% [-0.85, +0.77] | -0.27% [-1.16, +0.50] | |
| AB, R1 | per-route | 23 | -0.06% [-0.81, +0.75] | -0.27% [-1.16, +0.50] | |
| H, R1 | frozen = per-route | 32 | -0.44% [-1.33, +0.21] | -0.14% [-0.59, +0.33] | |

- **The frozen reruns are identical to the committed results.** This holds for `results/confirm` and `results/heldout`:
  AB, A, B and H primary, plus AB and H placebo12, overnight and R1. Both placebos pass under both break sets.
- **Under the primary rule, per-route breaks change nothing.** No ATT(e) cell differs, and neither does the verdict.
  The breaks do restore the treated routes' own series: Q53+ after May 2025, and Q69 in June and July. But the cells
  stay empty, because a control must be a Queens route still waiting for cameras.
  - Of the 12 routes waiting in 2025, Q60 and Q101 enter the congestion zone and are unusable from 2025-01.
  - Of the other 10, at most one keeps an unbroken series from 2024-08 through mid-2025, far short of the minimum of 3.
  - So the frozen blanket drop costs no comparison that the primary rule could have made.
- **Under R1**, where never-camera routes can be controls, Q53+ gains post months: its first-year mean goes from +2.61%
  over 7 months to +1.32% over 12. Q69 goes from +0.86% over 7 months to +0.93% over 9. The AB interval narrows
  slightly, and H R1 does not change.
- **The threshold does not matter for the results.** With tau = 0.05 there are 27 unclear routes; with tau = 0.20 there
  are 10. AB and H primary are identical to the above in both cases (`tau_sensitivity` in `summary.json`).

## Caveats

- **Timepoints only.** The redesign also removed and moved ordinary stops, from February 2025 through the fall (CB10
  deck). That is invisible here. A "none" route can still have had stop changes, and its speed would then move with no
  break. Only 5 of the 99 routes are "none", and only Q53+ among the camera routes.
- **The labels describe a window, not a date.** "1" means the timepoint pattern moved between May and July 2025, not
  necessarily on 2025-06-29. Eight routes, mostly phase-2 routes, moved at the start of June: Q6, Q8, Q9, Q37, Q41, Q47,
  Q60 and Q102.
- **Relabel matching needs coordinates.** 10 of the 1,132 stop ids have none. A relabel on such a stop counts as a
  change. That error is conservative: it adds a break rather than missing one.
- **Later changes are not handled.** Changes after October 2025 are outside both versions: for example Q7 moved 40% of
  trips between October and November, Q104 25% and Q65 22%. The phase table lists them in the evidence column.
- **What drives the result.** The no-change result comes from the control rule (only routes still waiting for cameras,
  at least 3, same borough), not from the phase table. With a larger pool of waiting Queens routes, the per-route breaks
  would matter.

Files: `summary.json` (everything above, plus per-route panel checks: 96 Queens routes checked, 0 mismatches between the
rebuilt panel and the phase table), `att_*` and `per_event_*` for AB and H (frozen, per-route, R1).
