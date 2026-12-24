# Breaker, round 1 (2026-12-15)

> **Who wrote this.** An AI session (Anthropic's Claude) that built none of the work and was asked to break it. Not a human
> reviewer; no person other than the author has reviewed this study. Note added 2026-12-23; the text below is unchanged.

The breaker built none of this. The target was the headline: on the 24-route verdict set, the first-year effect is -0.02%
[-0.88%, +1.02%], so "no", and the held-out routes agree.

**Bottom line.** Nothing found here flips the headline "no" under the frozen spec. An independent
re-implementation reproduces every number. The "no" survives other aggregations, other dating, anticipation
buffers, other inference and dropping suspect routes or months. A synthetic +2.5% step is recovered and called "yes".
What did not hold up:
- the verdict is sensitive to linear pre-trends;
- the held-out "agreement" rests heavily on one route;
- two verdict-set routes were barely enforced;
- the verdict function departs from the spec in two ways;
- several claims in SPEC, on the page and in PRIOR-ART are false or overstated.

Scripts, not kept: `agg.py`, `antic.py`, `check1.py`, `dating.py`, `indep.py`, `m2.py`, `night.py`, `power.py`,
`ramp.py`, `trend.py`. Each finding also
says how to redo it.

## Findings, worst first

### 1. The "no" holds under level pre-trends, but not under a linear pre-trend fitted on the spec's own pre window. Effect: weakens.
- **What.** The test has two parts: pre-period flatness is judged only by whether S_pre's interval covers 0, and S_post
  is read as if pre-trends were exactly zero. Set A's pre-period is not flat: -0.92% [-1.63, -0.33]. That is the same
  size as its post-period, -0.87%.
- **Evidence.** These come from the project's own estimator draws (bootstrap, seed 20261215; `trend.py`).

  | Adjustment to AB S_post | Estimate [95% interval] | Verdict |
  |---|---|---|
  | None (headline) | -0.02% [-0.88, +1.02] | no |
  | Post minus pre(-12..-4) | +0.32% [-0.41, +1.19] | no |
  | Linear trend fitted on e=-24..-4, extrapolated to 0..11 | +0.04% [-1.29, +1.58] | no |
  | Linear trend fitted on e=-12..-4 (SPEC's S_pre window) | -0.43% [-2.60, +1.94] | cannot tell |

  For set A alone the last adjustment gives -2.8% [-5.3, -0.4]. For set B it gives +2.0% [-1.4, +5.6].
- **Effect on the verdict.** None under SPEC v1. But the "no" is not robust to the most common pre-trend sensitivity:
  the interval crosses -2%.
- **Fix.** Report a pre-trend sensitivity next to the headline, either the two rows above or Rambachan–Roth bounds. Say
  in plain words that set A's pre-gap is the whole of its post-gap.

### 2. "Held-out agrees" rests on few routes, and on one route for a third of the window. Effect: weakens the agreement claim.
- **What.** Held-out S_post averages ATT(e) over e=0..11. Only 19 of 45 held-out events have any post-period cell.
  - The number of events per e falls: 19 at e=0, 8 at e=6, 4 at e=7, and **1 (BX5) at e=8..11**.
  - BX5's implied weight in the held-out S_post is **39.8%**. The next largest weight is 6.5%.
  - At e=8..11 the bootstrap has a single treated route, so treated-route sampling contributes nothing. The interval is
    too narrow there.
- **Evidence.** In `results/heldout/per_event_H_primary.csv`, take used cells with e=0..11, weight each cell by
  1/(12·n_e) and sum by route. The page discloses that months 8–11 rest on one route, but not the 40% weight.
- **Effect on the verdict.** The held-out answer still agrees under other aggregations:

  | Held-out alternative | Estimate |
  |---|---|
  | Route-first mean, t interval (19 routes) | -0.57% [-1.30, +0.16] |
  | Headline without BX5 | -0.05% |
  | Mean over e=0..6 only | -0.41% |

- **Fix.** Report the held-out result over e=0..6, or route-first, as the comparison. Call it "agrees on 19 routes with
  up to 12 months", not "26 of 45".

### 3. Two verdict-set routes were barely enforced, and one of them was a spillover-exposed control. Effect: weakens interpretation; verdict unchanged.
- **Evidence.** Issued records per 1,000 bus-miles, months e=0..11 (`ramp.py`, from `violations_route_month.csv` and
  the cudb-vcni mileage):
  - **B62: 0.0–0.4 every month.** ACE routes run 20–400. Other ABLE routes run 3–210.
  - **B26: 0.1–0.5 until e=10.** Its Fulton St records are filed under B25: the data README says "B25/B26 is labelled
    B25". B25's own rate jumps from about 6 to 38.5 in 2023-10, the month after B26's cameras start.
- **Spillover.** B26 is a primary control for B25, B42 and B62 at e=0..6, while it shares B25's enforced corridor.
  That biases those three estimates toward zero.
- **Effect on the verdict.** S_post is +0.12% without B62, and +0.04% without B62 and B26. Still "no". But the verdict
  set is an intent-to-treat on the camera list, including at least one route with effectively no fines.
- **Fix.** Report enforcement intensity per route. Add a robustness run dropping routes below some issued-per-mile
  floor in e=0..11. Treat B25 and B26 as one corridor, or drop B26 as a control for the B25 cohort.

### 4. `study.verdict` departs from SPEC §9 and the brief, and a test locks the departure in. Effect: mislabels set A; wrong in edge cases.
- **Case 1, `src/nbc/study.py:382-385`.** The "no" check runs before "no, slower". So an interval inside ±2% and wholly
  below 0 returns "no". SPEC §9 says to report it as "No, slower". Set A, at -0.87% [-1.67, -0.05], gets "no" in
  `results/verdict.json`. The page notes this mismatch.
- **Case 2.** An interval wholly below 0 but wider than ±2% returns "no, slower". The brief says "Cannot tell: anything
  wider", and SPEC §9 puts "No, slower" inside the "No" bullet. `tests/test_study.py:127` asserts the wrong answer,
  with interval [-0.08, -0.02] in log points.
- **Case 3.** A placebo that could not be run (`None`) counts as a pass for "yes": `all(p for p in placebos if p is not
  None)`.
- **Reproduce.** Run
  `PYTHONPATH=src python3 -c "from nbc import study; import numpy as np; L=lambda p: np.log1p(p/100); print(study.verdict(dict(est=L(-3),lo=L(-5),hi=L(-.5)), dict(est=0,lo=L(-1),hi=L(1)), [True,True]))"`.
  It prints `no, slower`.
- **Fix.** Order the checks as: no (and no, slower if hi < 0), then yes, then cannot tell. Fix the test. Decide whether
  a "yes" may stand when a placebo cannot be run, and write that down.

### 5. S46 can never get a post estimate, so "R1 covers them" and "24 of 24" are false. Effect: false claims; verdict unchanged.
- **What.** S46 is a fare-free pilot route, split at 2023-09 and 2024-09. Its base month b=2024-08 sits inside the pilot
  segment (2023-10..2024-08), and every post month is in the next segment. No comparison crosses a split, so S46 has no
  post cell under any control rule.
- **Evidence.**
  - In `results/confirm/per_event_AB_R1_never_too.csv` and `..._R7_no_borough.csv`, S46's used cells are e=-13..-3
    only.
  - Yet `summary.json` and the page report R1 and R7 as "24 of 24".
  - SPEC §6 says R1 "covers" S79+ and S46.
  - The page says S46 lacks an estimate because Staten Island has too few waiting routes. That is only half the reason.
- **Fix.** Count events with post-period cells. Correct SPEC §6 in "Changes after freeze" and correct the page. DATES.md
  already flags S46 as confounded by the pilot ending two weeks before its warning period.

### 6. The headline is not "equal weight per route": three Manhattan routes count for two months each. Effect: cosmetic for the verdict.
- **What.** M60+, M79+ and M101 have post cells only at e=0 and e=1 (Nov–Dec 2024). From 2025-01 the only non-CBD
  Manhattan waiting routes are M100 and M96; M116 drops out at the fare-free split. Two controls is below the minimum
  of 3. M79+ averages -7.1% over those two months.
- **Weights.** Implied route weights in S_post range from 0.0072 to 0.0573, an 8x spread. The effective number of
  routes is about 19.6. SPEC §1 says "equal weight per route". The code gives equal weight per route within each e,
  then averages over e.
- **Alternatives, all "no"** (`agg.py`):

  | Aggregation | Estimate [95% interval] |
  |---|---|
  | Route-first mean, t interval | -0.20% [-1.24, +0.85] |
  | Routes with 6+ post months | +0.15% [-0.83, +1.15] |
  | Routes with all 12 post months | -0.11% [-1.54, +1.35] |
  | Without the three Manhattan routes | +0.05% |
  | Leave-one-route-out | from -0.26% to +0.17% |

- **Fix.** Say how the estimand is aggregated, and report the route-first number beside the headline.

### 7. SPEC §3's dating claim is overstated. Effect: none on the verdict.
- **What SPEC §3 claims.** Outside sources "give a first fine exactly 60 days later in all 14 batches with a dated
  source".
- **What `data/external/dates.csv` shows.**
  - There are 13 non-derived batches, not 14.
  - B44+ is 61 days.
  - 9 of the 13 are search summaries only.
  - **None dates a verdict-set event.** Every A and B first-fine row is "(derived)", meaning implementation + 60. The one
    dated ACE batch, 2024-06-20, covers six set-A routes, but their verdict event is ABLE, not that ACE batch.
- **Daily file.** `violations_route_daily_start.csv.gz` shows no break at day 60, either in total records or in the
  issued share: set B's 10-day bins read 40.6k, 39.0k, 39.9k with issued share about 0.6. So the data cannot confirm
  the warning period.
- **Effect on the verdict.** None (`dating.py`):

  | Dating variant | S_post |
  |---|---|
  | f = s (R8) | +0.12% |
  | f + 1 (first full fine month for the Sept 30 batch, whose first fines fall on Nov 29) | -0.07% |
  | f + 3 | -0.18% |
  | b = s - 3 | -0.07% |

- **Fix.** Reword SPEC §3: f is implementation + 60 by assumption for all verdict-set routes.

### 8. PRIOR-ART overclaims the Santiago paper and is inconsistent about Dataneers. Effect: claims only.
- **Santiago (González & Silva, JUE 146, 103751; PDF opened here).** PRIOR-ART says they "already ran exactly this
  kind of design … with matched control routes and an imputation estimator built for staggered starts (Borusyak et
  al.)". In the paper:
  - The camera result (Fig. 3) is a matched DiD around **one date (Dec 2016)**: 12 treated routes against 150
    propensity-matched controls.
  - The cameras are **fixed, at intersections**, on one 6.6 km curb bus lane, not bus-mounted.
  - Borusyak et al. is used only for the annual route-year infrastructure-share regressions (Table 2, Panel B).
  - The numbers PRIOR-ART quotes are right: no effect, more than +4% rejected; bus-only street +5.4% peak, +4.7%
    off-peak.
  - The page's wording, "a similar design", is fine.
- **Dataneers.** The page, opened here, says "we randomly selected six non-ACE bus routes". PRIOR-ART item 1 says
  "randomly picked", but table row 7 says "6 hand-picked" and "Verdict first" says "hand-picked". Two of the named
  "non-ACE" controls are camera routes in `treatment.csv`:
  - M42: ACE from 2025-05-27, before the fall-2025 datathon.
  - B1: ACE from 2026-10-12.
- **Fix.** Describe Santiago as a single-date matched DiD with fixed cameras. Make the Dataneers rows consistent. Note
  that their comparison set included an ACE route.

### 9. One-month mileage holes create speed spikes that enter cells. Effect: cosmetic.
- **M2 2024-12.** Mileage is a third of M2's rolling median and speed is +20.6% above it. M2 is a control in the e=1
  post cells of M101, M60+ and M79+; for M79+ at e=1 the cell is -0.080 log points with the spike and -0.052 without.
- **BX41+ 2021-07/08.** 992 miles in 2021-07, about 6% of a normal month. These sit in the pre-chart only.
- **Effect.** Dropping these months moves S_post from -0.02% to +0.01% (`m2.py`).
- **Fix.** Mark a route-month unusable when its weekday mileage is below about 50% of the route's 5-month rolling
  median.

### 10. The overnight placebo and its "same events" daytime figure use different events. Effect: cosmetic.
- **What.** The AB overnight run has 15 events with estimates and the daytime run has 17: BX38 and BX6+ appear only in
  the daytime run.
- **Same 15 events** (`night.py`):

  | Outcome | Estimate [95% interval] |
  |---|---|
  | Overnight | +0.94% [-0.48, +2.44] |
  | Daytime | +0.78% [-0.63, +2.15] |
  | Primary | +0.70% [-0.61, +2.01] |

  The page's reading, that the overnight figure is about as large as daytime, still holds.
- **Fix.** Restrict both to the common set.

### 11. R11's corridor-sharing proxy is weak. Effect: cosmetic, since R11 did not move anything.
- **Two weaknesses.**
  - It counts timepoints shared with any camera route ever, including 2026 starts.
  - It uses stop-ID overlap, which misses SBS/local sharing. Q44+ scores 0, and Q43 scores 0.12, although the MTA
    files Q43/Q44 Sutphin records as Q44+.
- **Effect.** R11 itself returns -0.10% [-0.97, +0.90], so nothing moves.
- **Fix.** Use segment geometry, or the MTA's shared-label table, and count only routes already camera-active at t.

## What held up

1. **Independent re-implementation.** `indep.py` and `check1.py` rebuild the panel, breaks, CBD rule, controls and
   cells from SPEC text, without importing nbc. They match all 835 defined cells of
   `results/confirm/per_event_AB_primary.csv` to within 1e-16, with identical control counts. S_post is -0.018% and
   S_pre is -0.34%.
   - Control sets checked by hand: B35 e=0, B25 e=0/10, BX41+ e=0, BX6+ e=0/9, Q5 e=0, M79+ e=0/2, Q54 e=0.
   - All are same-borough, non-express, eventually treated, with first camera month > max(t, b), and on the same
     segment.
2. **No treatment leakage into primary controls.**
   - Non-treatment labels (`B82`, `BX6`, `BX28-BX38`, `Q10/Q80`, `BX12/BX22`, `Q44?+`, null) start on or after their
     routes' implementation dates.
   - The B82 and BX6 locals (records from 2025-11 and 2025-10) are never primary controls. The same-root rule also
     excludes them from R1 and R10.
   - M2's early records (2025-01, not issued until 2025-05) fall after M2 becomes CBD-unusable.
   - **Injection test:** a +3% step added from f to every camera route is recovered as +2.98%. No post-camera month
     reaches a control.
   - The M14A+/M14D+ to M14+ alias is applied in speeds, hourly, the CBD list and the corridor file; violations use
     M14+ (design sample only).
3. **Freeze order.**
   - SPEC.md (v1) was written at 16:12:01, the same second as commit c3b8e5c.
   - The first confirm file is 16:12:09; held-out files are from 16:12:30 on; design results are from 16:11:28–32.
   - Samples A, B and H match SPEC §4 exactly. Set B is the 13 ACE-2024 routes without ABLE. H is the 45 non-express,
     non-ABLE ACE rows of 2025–26.
4. **Breaks and censoring.**
   - CBD, Queens 2025-06..09, the Bronx 2022 list and the fare-free pilot all act at panel level, so they apply to
     treated routes and controls alike.
   - No Brooklyn or Bronx control used in set B's window shows a redesign-sized mileage change across 2025. B62 does,
     but its ABLE event is censored at 2024-06.
   - Express EXP/LCL duplicates never reach local controls. None of the 223 single-period weekday route-months is on a
     camera route.
5. **Inference.**
   - The placebo-in-space SD is 0.42pp, against a bootstrap SE of 0.49pp. Pools have 28–80 never-camera routes per
     borough, 6 non-CBD in Manhattan.
   - The route-first t interval and leave-one-out results are above (finding 6).
   - Anticipation buffers on controls (`antic.py`), requiring controls to be at least 3, 6 or 12 months from their own
     start, give -0.07%, -0.02% and -0.23%.
6. **Power** (`power.py`, the project's own code with y shifted from each camera route's f):

   | Injected effect | Estimate [95% interval] | Verdict |
   |---|---|---|
   | 1.0% step | +0.98% [+0.11, +2.03] | cannot tell |
   | 2.0% step | +1.98% [+1.11, +3.04] | cannot tell |
   | 2.5% step | +2.48% [+1.60, +3.55] | yes |
   | 3.0% step | +2.98% [+2.10, +4.05] | yes |
   | Ramp to 2.5% at month 12 | — | cannot tell |
   | Ramp to 1.5% at month 12 | — | no |

   So the "no" means the first-year average effect is below about +1%. A real 2.5–3% step would have been seen.
   Suggest one sentence on the page saying this.
7. **Tests.** `PYTHONPATH=src python3 -m pytest -q`: 98 passed.
