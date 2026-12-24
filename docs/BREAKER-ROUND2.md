# Breaker, round 2 (2026-12-15)

> **Who wrote this.** An AI session (Anthropic's Claude) that built none of the work and was asked to break it. Not a human
> reviewer; no person other than the author has reviewed this study. Note added 2026-12-23; the text below is unchanged.

The breaker built none of this. Scope: the chart page (`dist/index.html`, `src/nbc/page.py`), within-route stretches,
repeat offenders, and the claims in that day's working note and SPEC "Changes after freeze". Round 1 is not repeated.

**Bottom line.** Nothing here touches the speed headline (0.0% [-0.9%, +1.0%], "no"). Every number on the page matches
its results file; the page rebuilds byte-identical (bar the timestamp), makes no requests and logs no errors. What is
wrong is what some numbers are said to mean: the repeat-offender "39.8% against the MTA's 9%" compares two different
measures (the repo's own file reproduces the 9%); the "power" rows are the headline interval shifted, so they test
nothing; set A's "drift, not a camera effect" is contradicted by its own trend sensitivity; the repeat measure counts
warning notices as fines; the stretch test is biased toward "no difference" by construction.

Scratch scripts: `/tmp/claude-0/s/327904264315/scratchpad/br2work/` (may be cleared). Network: 2 data.ny.gov SODA
requests, User-Agent `nyc-bus-cameras-study`, both HTTP 200.

## Findings, worst first

### 1. "39.8% against the MTA's 9%" pairs two different measures; the repo's own file reproduces the 9%. Misleads a reader.
- **Where.** Page "Repeat offenders" lead sentence; RUN §4 ("Far above the MTA's quoted 9%, whose definition was
  never seen"); `results/repeat/README.md` paragraph 1.
- **Evidence.** `docs/PRIOR-ART.md` row 3 (NYC DOT 2024 report, *opened*) defines a 9%: of vehicles ticketed in 2022,
  86% once, **9% exactly twice**, 5% three or more (2023: 80/12/8). The repo's own
  `results/repeat/tables/fines_per_vehicle_by_year.csv` gives, for vehicles fined in each calendar year:
  2022 **85.8% / 9.1% / 5.1%**; 2023 78.5% / 12.9% / 8.6% (recomputed from `compact.parquet`, `rep3.py`). On DOT's
  definition this file says 9.1%. The 39.8% is a different measure (12-month window from each vehicle's first fine);
  it does not show the MTA understated repeat offending. (PRIOR-ART item 4's MTA "9% received more than one" has an
  unknown window; no whole-year count here is near it: 2+ fines = 13.9% in 2021, 14.2% in 2022.)
- **Fix.** Drop "against the MTA's 9%" from the lead. Add a row "exactly two fines in one calendar year: 9.1% (2022),
  12.9% (2023), 17.5% (2024), 18.5% (2025)" and say it matches DOT's 2022 split (DOT may include fixed cameras).
  Rewrite the RUN line to match.

### 2. The "power" rows are the headline interval shifted by the step; they cannot fail. Misleads a reader.
- **Where.** Page "How sure is the 'no'?" ("not for want of power … a +2.0% step … reads 'cannot tell'"); RUN §4;
  `results/robust/summary.json` `power_synthetic_step`.
- **Evidence.** Adding log(1+step) to the headline's log-point est/lo/hi (`confirm/summary.json` AB_primary: -0.000184,
  -0.008805, 0.010187) reproduces every row to two decimals: +1% → 0.98 [0.11, 2.03]; +2% → 1.98 [1.11, 3.04];
  +2.5% → 2.48 [1.60, 3.55]; +3% → 2.98 [2.10, 4.05]. The estimator is linear in y and the step enters only treated
  post cells, so "recovers the step" is true by construction. "+2.0% reads cannot tell" happens only because the real
  estimate is -0.02%. With real sampling noise (normal approximation, bootstrap SE 0.49pp) a true +2.0% reaches
  est ≥ 2% about 50% of the time, +2.5% about 84% (before the pre-flat and placebo gates), and a true +1.0% reads
  "no" about 46% of the time. "Rules out effects above about +1.0%" is right; the rows add nothing to it.
- **Fix.** Drop the power rows, or make a real power check: inject the step into the R10 placebo-in-space draws
  (never-camera routes given camera dates), so the detection rate reflects sampling noise. Keep the CI sentence.

### 3. Set A's "drift that was already there, not a camera effect" contradicts the project's own numbers. Misleads a reader.
- **Where.** Page "The separate sets" note A; RUN §4 "Separate sets"; `tests/test_page.py:310`
  (`test_set_a_note_explains_drift`) locks the wording in.
- **Evidence.** `results/confirm/att_A_primary.csv` (%): e=-12..-10: -1.8, -1.9, -1.4; e=-5..+1: about 0;
  e=6..11: -1.1, -1.0, -1.3, -0.9, -1.5, -1.2. That is a hump around the reference month (before-period rising,
  after-period falling), not a drift. Equal means (-0.9%/-0.9%) support only the level-adjusted reading (+0.05%). The
  trend-adjusted reading in the same file family, `robust/summary.json` A `linear_trend_fit_e-12_to_-4`, is
  **-2.8% [-5.3%, -0.4%]**: a significant slowdown relative to trend.
- **Fix.** State both readings and pick neither; remove "not a camera effect"; update the test.

### 4. The repeat measure counts warning notices as fines, by the project's own account. Misleads a reader (small number change).
- **Where.** `src/nbc/repeat.py:60` (`ISSUED`); `results/repeat/README.md` "Definitions"; page "Only fines count".
  The project says warnings are recorded as issued (SPEC §3, RUN §3.4); `docs/DATES.md` (NYC DOF, opened): June-2024
  ACE fines start 2024-08-19. The source has no warning status (checked live for 2024-10: 7 statuses, counts equal
  to the cache).
- **Evidence** (`rep2.py`; warning window = implementation date + 60 days; ABLE windows for bus-lane records, ACE
  windows for all types on new routes and for double-parking/bus-stop on ABLE routes):
  - **12.9%** of "VIOLATION ISSUED" records up to the cut are in a warning window (2024: 34.9%).
  - 132,791 double-parking/bus-stop "issued" records on ABLE routes are dated 2024-06-20..08-18, before DOF's fine
    start.
  - **17.5%** of base vehicles' "first fine" is a warning (ACE era 20.7%; F1-year 2024 34.8%).
  - Without warning-window records: overall **38.3%** (not 39.8%); ABLE era 27.1% (28.9%); ACE era 42.7% (43.9%);
    F1-year 2024 47.2% (48.9%).
- **Fix.** Exclude records dated before each route-programme's first-fine date (`f` from `study`), or call the
  measure "notice issued" and say warnings are in it. Report 38.3% beside 39.8%.

### 5. Stretches: "busy" stretches are picked by fines from inside the outcome window, biasing the test toward "no difference"; the page omits sign-flipping checks. Misleads a reader (secondary analysis).
- **Where.** `src/nbc/stretches.py:559` (fines in f..f+5) against the post window e=0..11; page "Within-route
  stretches"; RUN ("No sign that the most-ticketed stretches sped up more").
- **The fine counts used to pick stretches depend on speed in two ways.**
  - *Deterrence:* where cameras cleared a lane, fines fall and the stretch lands in "low". The README's weak spots
    say so; the page and RUN do not.
  - *Exposure:* a notice needs two bus captures, so fines per mile scale with bus trips per mile. That is not
    normalised (`intensity = fines / miles`), though `trips` is in the stretch data.

  Both push D_r toward zero or below, so "no sign" is weak evidence. Within routes, intensity correlates with speed
  (corr with y_pre -0.26 primary; with Δ +0.13 primary, -0.11 held-out).
- **Omitted checks.** The page's check table shows 3; it leaves out the README's unweighted +1.9% [-0.3, +4.8],
  direction-pooled **-1.9%** [-4.7, +0.4] and ≥4-stretch +1.8% [-0.5, +5.1]. The primary D_r swings between -1.9%
  and +1.9% on assignment and weighting choices; the page reads tidier than the analysis is.
- **Fix.** Pick high/low stretches by issued records in the warning months (s..f-1, e=-2,-1), which enter neither
  mean; normalise by trips × miles; show all six checks and say the selection biases toward zero.

### 6. SPEC "Changes after freeze" is incomplete, though SPEC says nothing may change without an entry. Misleads a reader (process).
- Post-freeze changes recorded only in module READMEs (and the page's stretch `<details>`): §13 violations placed by
  the nearest stop's coordinates, not their own; §14 base cut at the last complete month (2026-09-30), not "the
  file's last record"; §2/§14 a fifth pulled column (`bus_route_id`). The page footer says "The spec lists 6 changes".
- **Fix.** Add entries 7–9 to SPEC, each with its effect (base cut: 39.6% literal against 39.8%).

### 7. Wording and number slips in the page and RUN. Misleads a reader (each small).
- **(a)** Page "Why the MTA's number differs" and RUN say "first camera routes of 2019–20 … +3.5%". The design sample
  includes Q44+, S79+ and BX12+ (Oct–Nov 2022); the page's own table row says "2019–22". Fix the prose.
- **(b)** Page: "This is the first such evidence for New York", stated as fact. PRIOR-ART only says none was "findable
  on the open web" (about 20 student teams unseen). Write "the first we found".
- **(c)** RUN §2(a): the "+5%" and "9%" were "quoted from the brief, never opened". PRIOR-ART marks the Streetsblog
  report of the MTA deck (+5%, 9%) and the DOT report (9% with definition) as *opened*. Say the MTA's own calculation
  was not seen.
- **(d)** RUN §3.1: the held-out overnight placebo "ran on … 25 held-out routes". The e=0..11 statistic rests on
  **18** (`heldout/summary.json` H_overnight `n_events_with_post_estimates`). Use 15 and 18, the same basis.
- **(e)** RUN gives set B's upper bound as "+2.7%"; `verdict.json` hi = 2.65, shown on the page as "+2.6%".
- **(f)** Page note B: overnight "rose at least as much (+1.6%) as daytime (+1.0%), which points away from the
  cameras". The two point estimates have intervals about ±1.8pp wide ([-0.25, 3.33], [-1.16, 2.93]; 10 routes). Say
  only that the placebo passes.

### 8. The "seen live" check had no record in the repo. Cosmetic: the claim holds.
- RUN §4: "One value checked against the live API (Q44+, May 2023) matched [seen live]". No query, value or log exists
  in the repo (`grep -ri live`). Redone with one request,
  `cudb-vcni.json?$where=route_id='Q44+' AND month='2023-05-01T00:00:00' AND day_type='1'`. Off-Peak: LCL 73.892 h /
  454.81 mi + SBS 6809.179 h / 67500.67 mi = 6883.07 h / 67955.49 mi, equal to `data/speeds_route_month.csv.gz`. Peak
  2546.934 h / 22797.33 mi, also equal. **Fix:** record the query and the values (e.g. in data/README.md).

### 9. The chart's screen-reader description is hard-coded and false. Cosmetic.
- `page.py:1519`: "The band stays inside the brief's ±2% zone until the last months, where few routes remain". The band
  leaves the zone at e=-19 (-2.3%, 21 routes), +10 (-2.1%, 13), +13 (-2.5%, 13) and +15 (-3.0%, 12). **Fix:** compute
  the sentence from `ab`, or drop it.

### 10. Stretches: set B's before/after straddles the change of stretch dataset, which the placebo cannot see. Cosmetic, for the record.
- All 11 set-B routes have pre months (2023-11..2024-07) in `58t6-89vi` and post months (2024-11..2025-10) mostly in
  `kufs-yh3x`; the pre-period placebo (e -12..-4) lies wholly in `58t6-89vi`. At the 2024-12→2025-01 switch the
  high-minus-low monthly change has SD **6.9pp** (11 routes, mean -1.5pp), against 4.0pp in other 2024–25 months
  (187 route-months; `switch.py`). Not decisive. **Fix:** report D_r with 2025-01 as a break, or say so.

### 11. Census "95% intervals" on the repeat shares suggest precision the definition does not have. Cosmetic.
- Wilson intervals (39.7–39.9%) are binomial noise on a census. The definition moves the number far more: warnings
  dropped 38.3%; SPEC-literal base 39.6%; same-day fines counted 41.3%; next-day repeats dropped 38.0%. **Fix:** show
  these variants instead of the binomial interval.

## Checked and held up

1. **Every page number checked against its source** (direction and rounding included): headline, held-out line, BX5
   ≈ 40%, sets, checks and other cuts, "How sure" rows, R10/R11, naive table, repeat table, stretches. Sources:
   `verdict.json`, `confirm|heldout|robust|stretches|repeat/*.json`, the att CSVs. Log→percent conversion correct
   (`pct_from_log`); intervals ordered lo < hi; route counts ("23 of 24", "15 of 18", "19 of 45", "21 of 24") match
   `n_events_with_post_estimates`.
2. **Chart alignment.** e=0 is the first-fine month; the reference is -3 for 22 routes and -2 for BX35 (recomputed
   from `per_event_AB_primary.csv`); hover readouts at months 0, -1, -3 are right.
3. **Rebuild and rendering.** A scratch rebuild differs from `dist/index.html` only in the timestamp. Playwright at
   1280 and 390 px (deviceScaleFactor 1): 0 non-file requests, 0 console errors or warnings, no horizontal overflow;
   tap readout works on the narrow chart.
4. **Statuses.** 7 distinct plus 184 blanks; only "VIOLATION ISSUED" counts, right apart from finding 4. Live
   Oct-2024 counts per status equal the cache exactly.
5. **No placeholder hash.** Top fined hashes are single-route repeat parkers (732 fines on 449 days, 720 on B25, at
   most 5 a day). The largest all-status hashes (2,826 records) are exempt emergency vehicles with no fines. 0 fines
   lack a hash.
6. **No duplication or midnight artefact.** Exact (vehicle, time, type) duplicates: 2,722 of 4.1M. Next-day repeats
   are 4.5% of repeaters; dropping all of them still gives 38.0%.
7. **Censoring.** Base F1 ≤ 2025-09-30, follow-up inside 2026-09-30. Weekly fines hold at about 40k through
   2026-09-27, then stop at about 2026-10-05, so Sept 2026 is complete. Reproduced: 39.76% of 1,108,752.
8. **Hash stability is supported.** The share of a month's fined vehicles seen in the previous 12 months moves smoothly
   across the ABLE→ACE boundary (2024-05 0.286, 06 0.212, 09 0.301, 12 0.433): no re-salt anywhere.
9. **Stretches as specified.** The 80% rule counts only e -12..-4 and 0..11 (bug fix real, tested at
   `test_stretches.py:283`). Path-changed stretches disclosed honestly (M79+ 0.858→0.510→0.945 mi, verified in the
   cache). Page stretch figures equal `summary.json`.
10. **Report bookkeeping.** 117 tests pass (estimator 18, fetch 21, study 16, stretches 19, repeat 26, page 17), as
    RUN says. Largest committed file 3.2 MB; no raw or cache data committed. SPEC's post-freeze diff is append-only.
