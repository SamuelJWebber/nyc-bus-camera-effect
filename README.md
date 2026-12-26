# Did New York's bus cameras speed up the buses?

*Samuel J. Webber, December 2026*

**[Read the paper](paper/paper.md)** ([PDF](paper/paper.pdf)) · [reproduce it](#reproduce-it) · [the page](#the-page) · [where every number comes from](docs/README-NUMBERS.md)

**The question.** New York fits buses with cameras that fine vehicles blocking a bus lane or a bus stop, or double parked. When a route got these cameras, did its weekday buses get faster than buses on same-borough routes still waiting for cameras?

**The answer.** No, not by more than about 1%. On 23 of the 24 routes that got their first cameras in 2022-24, weekday buses in the first year of fines sped up 0.0% more than buses on same-borough routes still waiting for cameras on their buses (95% interval -0.9% to +1.0%; the last month used is October 2025). That is not proof of zero: the 0.0% averages one group of routes below zero and one above. And it is not cameras against no cameras: 24 of the 55 routes they are compared with run on streets that have the city's own fixed cameras.

**Three things this "no" is not:**

- **Not a "no" for today's cameras.** 55% of the average rests on the routes of 2022-23, whose cameras fined only for blocked bus lanes. For the routes of 2024, which began with the wider fines in use today, the rule says "cannot tell". The held-out routes of 2025-26, also with the wider fines, read "no", on thin evidence.
- **Not a "no" for Manhattan.** Manhattan routes are 2% of the average: three routes, two months each. The Bronx and Brooklyn are 78%.
- **Not a refutation of the MTA's +5%.** The MTA's calculation has not been seen here, and press reports disagree on whether the +5% is for whole routes or for bus lanes only. This study measures whole routes.

These shares were added later, on 2026-12-25 (`checks/who_is_in_the_average.py`).

**How far to trust it.** It is computed from public records, by a rule fixed in advance. Of the 55 routes used for comparison, 34 (62%) run on streets with fixed city cameras or on bus lanes opened or changed since 2018, so a gain that spread to them too would not show. That is not settled. No outside person has reviewed this.

**Three results fixed in advance that the 0.0% does not show:**

- **Routes of 2022-23 alone: -0.87% (-1.67% to -0.05%), "no, slower" by the rule's label.** The label only just holds: 14 of 200 other random draws drop "slower" (`checks/random_draws.py`, added later). This does not settle whether cameras slowed buses. These routes already stood 0.92% below their reference month in the year before cameras: against that level the change is +0.05% (-0.68% to +0.82%); if their rise over the nine months before cameras had continued, they averaged 2.80% short of it (-5.33% to -0.44%). Both adjustments were added later.
- **Routes of 2024 alone: +1.08% (-0.53% to +2.65%), "cannot tell".** The same two adjustments give +0.89% (-0.42% to +2.46%) and +2.03% (-1.38% to +5.59%), both also "cannot tell". The 0.0% pools these two groups, and they point in different directions.
- **Inside routes: +1.04% (-0.82% to +3.48%), cannot tell.** This sets stretches with many fines against stretches with few.

[Everything fixed in advance, with its result](REGISTERED.md)

![Line chart titled "Camera routes moved with waiting routes in the first year of fines (0.0%, -0.9% to +1.0%)". Horizontal axis: months since the route's first fine, from -24 to +20. Vertical axis: weekday bus speed against same-borough routes still waiting for cameras, percent change, from -4% to +4%. The monthly estimate stays within about 1.2 points of zero in every month and its shaded 95% interval includes zero in every month from the first fine on, and in all but two of the months before it. The first year is shaded and labelled: average 0.0%, 95% interval -0.9% to +1.0%. Dashed lines mark +2% and -2%. Notes: 23 routes at month 0, 13 at month 11, falling to 3 in the second year.](docs/img/event-study.png)

*Each point is one month, counted from the month a route's first fine went out. Zero means camera routes and waiting routes moved together. The shaded band is the 95% interval: the range of changes the data are consistent with. Made by `tools/readme_chart.py` from `results/confirm/att_AB_primary.csv`.*

## How it was done

- **Data.** Public MTA files on data.ny.gov, pulled on 2026-12-15 and committed under `data/`: the list of camera routes with their start dates, monthly weekday speed for every route, hourly speeds, and the violation records. One city file (NYC DOT bus lanes, from NYC Open Data) is used only in the checks added later.
- **Who is compared.** 24 routes whose first cameras came in 2022-24. 11 got them in 2022-23 under ABLE (Automated Bus Lane Enforcement, which fines for blocked bus lanes only) and 13 in 2024 under ACE (Automated Camera Enforcement, which also fines for double parking and blocked bus stops). 23 of the 24 have estimates. The 24th, S46 on Staten Island, has none: its borough has too few waiting routes, and its last month before cameras falls inside a fare-free bus trial that no comparison may cross. Each is compared with routes in the same borough that got cameras later and did not have them yet.
- **Method.** For each camera route and each month, take the change in its speed since the last month before cameras and subtract the same change on the waiting routes; then average over routes. This is a difference-in-differences event study, a simplified version of Callaway and Sant'Anna's: comparison routes come only from the same borough and only from routes that got cameras later, no route traits are adjusted for, and the interval is for the average, not for all months at once. It runs month by month from 24 months before the first fine to 24 after, with at least 3 waiting routes per comparison. The intervals come from repeating the estimate 1,999 times on reweighted sets of whole routes (a bootstrap).
- **The clock starts at the first fine.** Cameras send warning notices for 60 days before fines begin, so month 0 is the month of the camera start date plus 60 days. For 21 of these 24 routes the 60 days is assumed. An MTA release dates the first fine of the other three (BX41+, Q43 and BX19), and each comes exactly 60 days after the start date (`docs/DATES.md`).
- **Fixed in advance (`SPEC.md`, sections 1 to 16, frozen at commit `c3b8e5c`).** The headline is the average over months 0 to 11. "Yes" needs a gain of at least +2% with an interval that excludes zero, a flat before-period (over months -12 to -4 the interval includes zero) and two placebos that pass (a placebo is a test in which no effect should appear). "No" needs the whole interval inside -2% to +2%. Anything else is "cannot tell".
- **Spec before result: what the evidence is.** The design was frozen in commit `c3b8e5c` at 16:12:01 UTC on 2026-12-15, and the first confirmation results appear in commit `c15366e` at 16:12:48 UTC, 47 seconds later. The only evidence of that order in this repository is the order of the commits and their times; it does not show when the runs were started. In the public copy of this repository the history was rewritten: files and sample values were left out (working notes, sample identifiers and times, the texts of MTA documents, data tables with exact times, old screenshots, earlier prints of the paper), commits that only touched left-out files are gone, and words in files and commit messages were replaced or cut (names, paths, words from the working sessions, test-run tags, commit ids), in the frozen `SPEC.md` too (a working note's name and a commit id; no rule and no number); the order and times of the commits that remain are unchanged, and commit ids differ from the private original. At the freeze, `results/` held the design run (`results/design/`: the first ten camera routes, which are not in the verdict) and descriptive counts of repeat fines (`results/repeat/`), and no confirmation or held-out result. The code that applies the verdict rule was changed after the freeze; that is logged in `SPEC.md` ("Changes after freeze", entry 1), and the code as it stood at the freeze also reads the headline as "no".
- **Chosen after seeing numbers.** The open choices were settled on the first ten camera routes, which are not in the result. Two of them after seeing what they did: months of the COVID period stay in (the ten routes read -1.80% with them and +0.63% without; the main result is the same either way), and the first draft's rule for cutting a route's series was replaced (with the old rule the main result is -0.14%, still "no").
- **Held out.** Routes that got cameras in 2025-26 were set aside and scored once, after the freeze.
- **After the freeze.** Twelve later changes and added checks are logged at the end of `SPEC.md` under "Changes after freeze". None changes the headline. "Post hoc" below marks a check that was added after the result was known.
- **Who made this, and who checked it.** The analysis, code and text were produced by the author working with AI coding assistants (Anthropic's Claude); "red team", "breaker" and "review" in this repository mean separate AI sessions that built none of the work and were asked to break it; no outside person has reviewed it. The words "manager", "coordinator", "reviewer" and "the brief" in messages and files mean AI sessions and their instructions. The last of the three sessions of 2026-12-15 also reran the result; its seven verdicts are in `docs/REDTEAM-2026-12-15.md`.

## Reproduce it

```bash
python -m pip install -e ".[dev]"
python reproduce.py
```

- **What it does.** It recomputes the results in a temporary copy of the repository, after deleting the committed outputs from that copy, and compares what comes out with the committed files: the design run, the main result, the held-out routes, the verdict, the checks added later, the count of comparison routes, the list of who is in the average, the count of other random draws, the numbers quoted in the paper, the list of what was fixed in advance, the chart and the page. Then it runs the tests. One line per step says PASS or FAIL with its time, and the exit code is 0 only if all pass. The whole run takes 13 to 65 minutes, depending on the machine and what else it is doing. It took 64 minutes on 2026-12-25, on a Linux server with many other jobs running, and all 17 steps passed. On 2026-12-23, with two checks fewer, it took 13 minutes on a Windows laptop, with the same results.
- **What "the same" means.** `results/verdict.json` byte for byte. In every other table and summary, the same rows and text, and each number within 1e-9. Run times and the page's build time are ignored. The chart is drawn again but its image is not compared; the table behind it is.
- **What it needs.** Python 3.10 or later; the first line installs the packages. It uses only files in the repository, makes no network request and leaves the folder as it was.
- **What it does not recompute.** The check inside routes (`results/stretches/`) and the repeat fines (`results/repeat/`), which need stretch speeds and violation records from data.ny.gov that are not committed (7.6 million records for the second); the tables in `data/` themselves (`python -m nbc.fetch`), because the agencies revise those datasets; the red-team and breaker sessions' own scripts, which were not kept; and `paper/paper.pdf` (`tools/paper_pdf.py`, needs pandoc and Chrome).
- **The red-team session's rerun** (`docs/REDTEAM-2026-12-15.md`, verdict 3) reports the same match. That report counts 99 CSV files; the two folders hold 112.
- **A recount on 2026-12-25.** Another AI session wrote its own program from the words of `SPEC.md` and reports the same 835 route-by-month values and the same estimates; its intervals differ by up to 0.05 points, from the random draws alone. It had seen the top of the main interval before counting, so it was not fully blind. Its program is not in this repository.

## The result in full

All figures are percent changes in weekday bus speed against same-borough routes still waiting for cameras, averaged over the first year of fines, with 95% intervals. From `results/verdict.json`; proof level "seen on the data".

| Set | Routes (with first-year estimates) | Change | 95% interval | Reading by the frozen rule |
|---|---|---|---|---|
| Both groups below together: the set the verdict is read on | 24 (23) | -0.02% | -0.88% to +1.02% | no |
| Bus-lane cameras (ABLE), routes of 2022-23 | 11 (11) | -0.87% | -1.67% to -0.05% | no, slower; but its before-period is not flat (-0.92%, -1.63% to -0.33%) |
| First cameras under ACE, routes of 2024 | 13 (12) | +1.08% | -0.53% to +2.65% | cannot tell |
| ACE added in 2024 to routes that already had ABLE (secondary) | | +0.76% | -0.07% to +1.64% | no verdict defined |
| Held out: first cameras in 2025-26 (ACE), scored once | 45 (19) | -0.14% | -0.92% to +0.66% | no |

The 0.0% pools two groups that point in different directions, and neither is a clean reading on its own: the 2022-23 group's before-period is not flat (it sat 0.9% below its reference month and was rising towards it), and the 2024 group's interval is too wide to call. For the 2022-23 group the two usual ways of allowing for that disagree: subtracting the before-period level gives +0.05% (-0.68% to +0.82%), and if their rise over the nine months before cameras (months -12 to -4) had continued, they averaged 2.80% short of it (-5.33% to -0.44%) (both post hoc, `results/robust/summary.json`). That group alone does not settle it. For the 2024 group the same two ways give +0.89% (-0.42% to +2.46%) and +2.03% (-1.38% to +5.59%), both "cannot tell" (same file). Set against their own before-period levels, the groups stand at +0.05% and +0.89%, so this study does not show that the two kinds of camera work differently. Averaging each route first, then the routes, gives -0.70% (-1.65% to +0.26%) for 2022-23 and +0.26% (-1.69% to +2.24%) for 2024 (post hoc, same file): the gap between the groups shrinks, because routes with few months then count as much as the others.

**The held-out routes.** Routes that got cameras in 2025-26 show no gain over their first six months or so either. This is a thin check, and it shares data with the main result. Of the 19 routes, 8 are still in the estimate at month 6, 4 at month 7, and months 8 to 11 rest on one route (BX5), which therefore carries about 40% of the twelve-month average. Over months 0 to 6 alone the estimate is -0.41% (-1.45% to +0.47%) (post hoc). And these routes' months before their own cameras are part of the comparison pool for the 2024 group, so the two results share data. The frozen field `held_out_agrees` in `results/verdict.json` is `true`, and `SPEC.md` section 9 says the headline reports whether the held-out set "agrees"; the red-team session judged that word too strong, which is why it is not used here.

**Checks fixed in advance, on both groups together** (`results/verdict.json`). The two placebos are tests in which no camera effect should appear: the first moves every date a year early, the second uses speeds from 1 to 5 a.m.

| Check | Change | 95% interval | Result |
|---|---|---|---|
| Before-period, months -12 to -4 | -0.34% | -1.21% to +0.44% | flat |
| Placebo: every date moved 12 months early | +0.18% | -0.59% to +0.93% | passes |
| Placebo: speeds from 1 to 5 a.m., 15 routes | +0.94% | -0.48% to +2.44% | passes |
| Daytime speeds from the same hourly file, same 15 routes | +0.78% | -0.63% to +2.15% | set beside the row above |

## What this does not show

- **It does not show the cameras do nothing.** The interval reaches +1.0%, so a gain of up to about one percent is consistent with the data. That top depends on choices: the other comparison choices under "Other checks" put it between +0.6% and +1.3%, and removing a before-period trend puts it at up to +1.9%. The red-team session planted a true +1% in the raw speeds and the same rule then read "cannot tell" (`docs/REDTEAM-2026-12-15.md`, verdict 5): the "no" is about one point from "cannot tell".
- **The rule misses small gains and often misses the +2% it asks for.** Camera dates were given 500 times to routes that never got cameras, with a made-up effect added. A true +2.0% read "yes" at most 46.8% of the time and a true +2.5% at most 86.6%. A true 0% read "no" 90.4% of the time, and a true +1.0% still read "no" 57.6% of the time (`results/robust/summary.json`, post hoc). "At most" because the placebos are assumed to pass, and because the made-up sets' intervals are narrower than the real one (1.71 against 1.90 points, both widths from the red-team session's report).
- **The strongest objection, not settled.** The comparison routes are not unenforced: 55 routes serve as comparison routes in the first year of fines, and 34 of those 55 (62%) run on streets with city fixed cameras or on bus lanes opened or changed since 2018 (`checks/comparison_routes.json`, a count added on 2026-12-23). So do most camera routes: 18 of the 23 run on streets with city fixed cameras (`checks/who_is_in_the_average.json`, added later on 2026-12-25). The comparison routes also share drivers with the camera routes. Any deterrence that spreads citywide lands on both sides and is subtracted, so this design measures "bus-mounted cameras added to a route", not "camera enforcement against none". Dropping every such route from the comparison gives +0.13% (-0.80% to +1.29%) (post hoc). A plain before-and-after on the camera routes, with no comparison routes, gives -0.11%, against -0.42% on routes that never got cameras; that limits a hidden shared effect only if nothing else slowed the city in those months, which was not tested.
- **The camera routes are not a random draw.** The MTA chose which routes got cameras and when. Nothing here shows the early routes would otherwise have moved like the later ones, apart from the before-period test, which the 2022-23 group fails.
- **The rules were committed 47 seconds before the first results.** That proves the order in this history, not when the runs started.
- **It does not settle the MTA's +5%.** The MTA's own calculation was not seen. Press reports of the figure give no method and no comparison routes, and they disagree on what it covers: "in bus-only lanes and busways" in one, "routes that use ACE" in another (`docs/PRIOR-ART.md`, "What the MTA's 5% covers"). If it is for bus lanes only: lanes run along about 36% to 44% of the length of the 23 routes, so +5% in the lanes alone would be about +1.8% to +2.2% over a whole route. The main interval (top +1.0%) leaves that out, by roughly a point; the interval of the 2024 routes (top +2.65%) does not. If it is for whole routes, +5% lies above every interval in the table under "The result in full", but inside the interval of one later adjustment of the 2024 routes (-1.38% to +5.59%). This is a rough sum, added later on 2026-12-25 (`checks/who_is_in_the_average.py`). It takes speed to be the same in and out of the lanes, and its list of lanes dates from April 2026.
- **Routes that started together count as separate evidence.** The 23 routes got their cameras in 8 different months. The 12 of 2024 all got them in one, September 2024, and all are measured from one month, August 2024. If routes that started together also share luck, the main interval is roughly -1.6% to +1.6%: still "no", but it then rules out only gains above about 1.6%. For the 2024 routes alone this cannot be worked out. In the study's favour, made-up camera routes given the same start dates spread only from -0.81% to +0.82% ("Other checks", below). A rough calculation, added later on 2026-12-25 (`checks/who_is_in_the_average.py`).
- **It says almost nothing about Manhattan.** The average has three Manhattan routes, with two months each: routes that enter the congestion zone are not used from January 2025, and too few others are left there to compare with. None of the held-out routes with estimates is a Manhattan route. A route counts here for the borough the MTA files it under; some Bronx routes, such as the BX7 and the BX19, also run in Upper Manhattan. Five Manhattan routes are among the first ten camera routes, which settled the method and are not in the answer. Staten Island has no estimate at all.
- **A whole-route average can hide a local effect.** A +1% gain over a whole route can be +5% on a fifth of it. The one test that looks inside routes, stretch by stretch, cannot tell: +1.04% (-0.82% to +3.48%) for high-fine stretches against low-fine ones as fixed in advance, and +0.69% (-1.28% to +3.21%) with a second way of picking the stretches, added after the first was seen. Waiting could hide a gain too: if buses are held at stops to keep to an unchanged timetable, a faster ride would not show, and nothing in the files used here tells how often that happened.
- **One reasonable adjustment turns the answer to "cannot tell".** Fitting a straight line through months -12 to -4 and carrying it forward gives -0.43% (-2.60% to +1.94%). The two other adjustments tried keep "no" (post hoc; see the table below).
- **No verdict past the first year.** The second-year average (months 12 to 23) is -0.16% (-1.99% to +1.52%), on 13 routes falling to 3, and the rule defines no verdict for it (`results/verdict.json`).
- **Not studied:** nothing on weekends, crashes, ridership, reliability or bus-stop blocking, and nothing on why the MTA's own figures differ beyond what `dist/index.html` sets out. One comparison named in `SPEC.md` section 2, inside the congestion zone only, was never run.

## Other checks

All post hoc (run after the frozen result was known) and all on both groups together unless a row says otherwise. Proof level "seen on the data".

Four rows below drop waiting routes. The pool they drop from is the 79 local routes that ever got cameras; 55 of those 79 serve as comparison routes in the first year of fines, and each row says how many of the 55 it drops (`checks/comparison_routes.json`).

| Check | Change | 95% interval | Reading | File |
|---|---|---|---|---|
| Waiting routes that share 30% or more of their timepoint stops with a camera route (so run largely on the same streets) dropped (11 of the 55; 14 of the pool of 79, which becomes 65) | -0.10% | -0.97% to +0.90% | no | `results/robust/summary.json` |
| Waiting routes must be 3 months or more from their own cameras | -0.07% | -0.91% to +0.93% | no | same |
| ... 6 months or more | -0.02% | -0.86% to +0.97% | no | same |
| ... 12 months or more | -0.23% | -1.00% to +0.59% | no | same |
| Waiting routes on fixed-camera streets dropped (24 of the 55; 42 of the pool of 79) | 0.00% | -0.86% to +1.10% | no | `results/corridors/summary.json` |
| Waiting routes on bus lanes opened or changed since 2018 dropped (29 of the 55; 42 of the pool of 79) | -0.01% | -0.90% to +1.06% | no | same |
| Either of the two dropped (34 of the 55; 53 of the pool of 79) | +0.13% | -0.80% to +1.29% | no | same |
| After-period minus before-period level | +0.32% | -0.41% to +1.19% | no | `results/robust/summary.json` |
| Straight-line trend fitted on months -24 to -4 removed | +0.04% | -1.29% to +1.58% | no | same |
| Straight-line trend fitted on months -12 to -4 removed | -0.43% | -2.60% to +1.94% | cannot tell | same |
| Held-out set, waiting routes 3 months or more from their own cameras (14 routes) | -0.77% | -1.76% to +0.11% | no | same |
| Held-out set, 6 months or more (8 routes) | -1.40% | -2.24% to -0.67% | cannot tell | same |
| High-fine minus low-fine stretches inside camera routes, frozen selection | +1.04% | -0.82% to +3.48% | interval includes zero | `results/stretches/summary.json` |
| The same, stretches ranked by warning-month notices | +0.69% | -1.28% to +3.21% | interval includes zero | same |

Camera dates given to routes that never got cameras, 500 times: 95% of those made-up results fall between -0.81% and +0.82%, so the real -0.02% is ordinary among them (`results/robust/summary.json`). The repeat-offender counts, the Queens redesign handling and the comparison with the MTA's published figures are on the page (`dist/index.html`).

## The page

![Screenshot of the top of dist/index.html in its dark theme. Headline: "Did bus cameras speed up New York buses, against routes still waiting for cameras?" Under it the answer, "No", with 0.0% (95% interval -0.9% to +1.0%); the three things this "no" is not; one paragraph on how far to trust it; the three results listed at the top of this README (-0.87%, +1.08%, +1.04%, with intervals); links to the full list and the paper; and the month-by-month chart, whose line stays close to zero inside a band marked "'no' zone (±2%), fixed in advance".](docs/img/page.png)

*The top of `dist/index.html` at 1280 by 1475 pixels, taken on 2026-12-25. To open the page from a clone, open `dist/index.html` in a browser straight from disk: it is one file, needs no server and loads nothing from the network (its only outside addresses are six links to the data.ny.gov datasets).*

## Data sources and terms

The terms were read on 2026-12-23. This is a careful reading, not legal advice. "Seen live" means the terms page was read that day; "unverified" means it was not.

| Source | What is used | What is committed | May it be republished? | Proof |
|---|---|---|---|---|
| data.ny.gov, bus speeds ([`cudb-vcni`](https://data.ny.gov/d/cudb-vcni), [`r6db-kkzj`](https://data.ny.gov/d/r6db-kkzj)) | the outcome; the overnight placebo; the congestion-zone share | `data/speeds_route_month.csv.gz` (114,520 rows, nearly the source table), `data/hourly_route_month.csv.gz` (126,236) and `data/route_cbd_share.csv` (336), both aggregates | Yes; the terms have no stand-alone-dataset ban ([OPEN-NY Terms of Use](https://data.ny.gov/download/77gx-ii52)) | seen live |
| data.ny.gov, speeds by stretch ([`58t6-89vi`](https://data.ny.gov/d/58t6-89vi), [`kufs-yh3x`](https://data.ny.gov/d/kufs-yh3x)) | the check inside routes; which routes share stops; the Queens redesign | `data/route_segments.csv.gz` (8,291), two `data/external/queens_timepoint_*` files (11,565 and 1,132), `results/stretches/per_stretch.csv` (318), aggregates | Yes (same terms) | seen live |
| data.ny.gov, camera routes ([`ki2b-sg5y`](https://data.ny.gov/d/ki2b-sg5y)) | the camera start dates | `data/treatment.csv` (103 rows: the source's 102, with the shared row SIM1/SIM1C split in two) | Yes (same terms) | seen live |
| data.ny.gov, camera violations ([`kh8p-hcbm`](https://data.ny.gov/d/kh8p-hcbm)) | checks on the start dates; the stretch check; repeat fines | counts only: `data/violation_counts_route_month.csv` (29,644), `data/violations_route_daily_start.csv.gz` (135,142), `data/violation_days_first_last.csv` (210), and the tables in `results/repeat/`. No row of these tables carries a plate, a hashed plate, a place or a time of day; the finest date is the day, and some cells count a single violation. Two times to the second are committed, in `results/repeat/README.md` and `results/repeat/summary.json`: those of the first and the last record in the source file | Yes (same terms) | seen live |
| The MTA's documents and column descriptions for these datasets | what the columns mean | the column descriptions in six `data/metadata/*.json` files; the 12 PDFs are linked in `data/metadata/DOCUMENTS.md`, not committed | Cannot tell: the licence covers "documents" but excludes third-party copyright material | seen live |
| NYC Open Data, DOT bus lanes ([`ycrg-ses3`](https://data.cityofnewyork.us/d/ycrg-ses3)) | the added checks on fixed-camera streets and new lanes | `data/external/dot_bus_lanes.csv` (all 4,068 source rows, geometry cut to midpoints), `data/external/route_corridor_flags.csv` (280), `results/corridors/segment_matches.csv` (2,965) | Yes: "no restrictions" ([NYC Open Data FAQ](https://www.nyc.gov/opendata/get-started/FAQs)); the dataset's own metadata has an empty licence field | seen live |
| MTA pages, city pages, news sites | outside dates; what others have found | `data/external/dates.csv` (87 rows), `docs/DATES.md`, `docs/PRIOR-ART.md`: dates, links, short notes | Facts, links: yes (judgement) | unverified: mta.info was not fetched (the site refuses automated requests); the news sites' terms were not read |

Credit, as a courtesy: Metropolitan Transportation Authority, via data.ny.gov (`ki2b-sg5y`, `cudb-vcni`, `r6db-kkzj`, `58t6-89vi`, `kufs-yh3x`, `kh8p-hcbm`), pulled 15 December 2026; NYC Department of Transportation, Bus Lanes - Local Streets, via NYC Open Data (`ycrg-ses3`). The tables here are reworked by the author; the agencies do not endorse them.

**Licences.** The code is under the MIT licence (`LICENSE`); the text and figures are under CC BY 4.0 (`LICENSE-TEXT.md`). Neither covers third-party data: the data above stay under their sources' terms.

## Tests

```bash
python -m pip install -e ".[dev]"
python -m pytest -q tests/
```

250 tests pass and none is skipped (2026-12-25, Linux, Python 3.12). They run offline from committed files and fixtures: the estimator on made-up data with a known answer, the date and series rules, the parsers, the page builder, the comparison helpers of `reproduce.py`, and the counts and wording of README, page and paper. `.github/workflows/tests.yml` is there to run the same two commands on every push and pull request (Ubuntu, Python 3.12) once GitHub Actions is switched on for this repository; nothing has run on GitHub so far (2026-12-25).

## Where things are

| Path | What it is |
|---|---|
| `SPEC.md` | The frozen method (sections 1 to 16) and the log of changes after the freeze |
| `results/verdict.json` | Every verdict and the numbers behind it |
| `results/confirm/`, `results/heldout/` | The frozen runs: monthly estimates, per-route cells, summaries |
| `results/robust/`, `corridors/`, `queens_phase/`, `repeat/`, `stretches/` | Checks added after the freeze |
| `reproduce.py` | Recomputes the results and compares them with the committed files |
| `checks/` | `registered.py` (the list of what was fixed in advance), `paper_numbers.py` (the paper against the result files), and `comparison_routes.py` and its output: which waiting routes the headline compares against (added 2026-12-23; a count, not an estimate), and `who_is_in_the_average.py` and its output: which routes, boroughs and start months carry the headline, and how much of the routes has bus lanes (added 2026-12-25; a description, not an estimate); `random_draws.py` and its output: how often the label "slower" survives other random draws (added 2026-12-25) |
| `paper/` | The paper, `paper.md`, and where each of its numbers comes from, `NUMBERS.md` |
| `dist/index.html` | The full write-up as one self-contained page; open it from disk |
| `src/nbc/` | The code: `estimator.py`, `study.py`, `run.py`, `verdict.py`, the post-freeze checks, `fetch.py`, `page.py` |
| `data/` | The committed inputs and `data/README.md`, which describes each file and query |
| `docs/README-NUMBERS.md` | Where every number in this README comes from |
| `docs/REDTEAM-2026-12-15.md` | Verdicts of the "red team", an AI session asked to break the result |
| `REGISTERED.md` | Every comparison, group, window and check fixed in advance, with its number |
| `docs/ERRATA.md` | Where the frozen `SPEC.md` or an old report says something the files do not bear out |
| `docs/` (rest) | Outside date sources, live spot checks, prior art, two earlier reports by AI sessions asked to break the result ("breaker") |
