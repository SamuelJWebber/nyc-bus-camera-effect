# New York's bus cameras: no speed gain found in the first year of fines, against routes still waiting for cameras

*Samuel J. Webber, December 2026. Every number is traced in [`NUMBERS.md`](NUMBERS.md). File names are given from the root of the repository.*

## 1. The question and the answer

**When a New York bus route got enforcement cameras, did its weekday buses get faster than buses on same-borough routes still waiting for cameras?** The cameras ride on the buses and fine vehicles that block a bus lane or a bus stop, or double park.

**No, not by more than about 1%.** On 23 of the 24 routes that got their first cameras in 2022-24, weekday buses in the first year of fines sped up 0.0% more than buses on same-borough routes still waiting for cameras on their buses (95% interval -0.9% to +1.0%; the last month used is October 2025). That is not proof of zero: the 0.0% averages one group of routes below zero and one above. And it is not cameras against no cameras: 24 of the 55 routes they are compared with run on streets that have the city's own fixed cameras.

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

[Everything fixed in advance, with its result](../REGISTERED.md): `REGISTERED.md`.

## 2. What others have done

This study compares camera routes only with same-borough routes still waiting for cameras, allows for their different start dates, and runs two false-alarm tests. It does not claim to be the first to do so. Searches on 15 and 25 December 2026 are logged in `docs/PRIOR-ART.md`; some sites refused to open. One public project, ace-bus-analytics, sets up a comparison with routes whose cameras had not started yet, but it is a demonstration on made-up data with a planted effect and gives no result on real data. [12] Figures below are the authors' own and were not checked.

- **The MTA, as reported in the press**, says buses with the cameras are 5% faster. No report seen gives a method or names comparison routes, and they disagree on what the figure covers. Streetsblog (2025) has buses that "move 5 percent faster and get into 20 percent fewer bus crashes in bus-only lanes and busways" [1]; amNewYork (2024) has "bus lane speeds" [10]; amNewYork (2025) has "routes that use ACE", the current camera programme [11]. The NYC Comptroller (2025) repeated the 5%. [3]
- **NYC DOT (2025)** counted bus-lane camera tickets for 2022 and 2023. It did not estimate what cameras did to speed. It called camera enforcement "a crucial element" of the gains from wider bus projects, and said their share is hard to separate out. [2]
- **Hook and Weinstock (2025)** compared peak-period speeds on 15 camera routes in three separate months, which they call an initial analysis, and followed a 16th, the B26, month by month. They found no gain. They had no comparison routes, and they dated some routes to 2024 that had carried cameras for years. [4]
- **Dataneers (2025)**, a student team, charted 43 camera routes before and after their cameras started and saw a gain of around 4-5%. That figure has no comparison routes and no statistical test. The team looked separately at six routes it took as having no cameras; at least two of them got cameras too, one in May 2025 and one in October 2026. [5]
- **TJ-Team (2025)**, another student team, set one camera route, the M101, against two parallel routes and found +1.8%. It has one camera route and no month-by-month comparison. [6]
- **Jankauskas (2026)**, a Columbia University course project finished in December 2026, compared 55 camera routes with routes that had no camera start within two years, 12 months before against 12 after. At the median, camera routes gained 0.6% (-0.1% to +0.9%) in rush-hour speed over their comparison routes, and the author could not reproduce the MTA's 5%. A table of other choices gives -0.11% to +0.60%, among them +0.45% against routes that never got cameras. The comparison is not limited to waiting routes, and no false-alarm test was found in it. [9]
- **González and Silva (2025)** studied cameras added to existing bus lanes in Santiago, Chile, with matched comparison routes. They found no effect and could rule out more than about +4%. Their cameras were fixed at intersections, on 12 routes with one start date. [7]

## 3. Data

All tables were pulled on 15 December 2026. The terms were read on 23 December 2026; this is a careful reading, not legal advice. "Seen live" means the terms page was read that day.

| Source | What was used | Period | May it be republished? |
|---|---|---|---|
| MTA camera routes, [`ki2b-sg5y`](https://data.ny.gov/d/ki2b-sg5y) | camera start dates | October 2019 to December 2026 | Yes, [OPEN-NY terms](https://data.ny.gov/download/77gx-ii52) (seen live) |
| MTA bus speeds, [`cudb-vcni`](https://data.ny.gov/d/cudb-vcni) | the outcome: weekday miles and hours by route and month | January 2019 to November 2026 | Yes, same terms (seen live) |
| MTA speeds by hour, [`r6db-kkzj`](https://data.ny.gov/d/r6db-kkzj) | the night-time test; each route's share inside the congestion zone | January 2023 to November 2026 | Yes, same terms (seen live) |
| MTA speeds by stretch, [`58t6-89vi`](https://data.ny.gov/d/58t6-89vi) and [`kufs-yh3x`](https://data.ny.gov/d/kufs-yh3x) | later checks: inside routes, shared stops, the Queens redesign | from 2023 | Yes, same terms (seen live) |
| MTA camera violations, [`kh8p-hcbm`](https://data.ny.gov/d/kh8p-hcbm) | checks on start dates; the check inside routes | October 2019 to 8 December 2026 | Yes, same terms (seen live); only counts are committed |
| NYC DOT bus lanes, [`ycrg-ses3`](https://data.cityofnewyork.us/d/ycrg-ses3) | later checks: which waiting routes run on enforced or changed streets | last updated April 2026 | Yes, by the [NYC Open Data FAQ](https://www.nyc.gov/opendata/get-started/FAQs) (seen live); the dataset's own licence field is empty |
| The MTA's documents and column descriptions | what the columns mean | as of the pull | Cannot tell: the licence excludes third-party material (seen live); the documents are linked, not committed |
| MTA and city pages, news sites | outside dates and earlier findings | various | Facts and links, yes, as a judgement (unverified: these terms were not read) |

Speed is miles divided by hours, summed over all weekday service on a route in a month. It covers the whole route, end to end.

## 4. Method

### 4.1 Which routes got cameras

The main result covers 24 routes in two groups.

- **The 2022-23 group, 11 routes:** BX41+, Q43, BX19, B62, B42, B25, BX35, BX36, Q58, B26 and Q54. Their cameras fined for blocked bus lanes only (the MTA's ABLE programme).
- **The 2024 group, 13 routes:** B35, B41, BX28, BX38, M101, S46, B82+, BX6+, M60+, M79+, Q5, Q53+ and Q69. Their cameras also fined for double parking and blocked bus stops (the ACE programme).

**The clock starts at the first fine.** Cameras send warnings for 60 days before fines begin, so month 0 is the month of the camera start date plus 60 days. For 21 of these 24 routes the 60-day rule is assumed. An MTA release dates the first fine of the other three (BX41+, Q43 and BX19), and each comes exactly 60 days after the start date. Other datings move the result between -0.18% and +0.12%.

### 4.2 Which routes they are compared with

A comparison route must pass three tests. It is in the same borough. It is not an express route. And its own cameras, warning period included, start after the month being compared. A camera route needs at least 3 of them in a month, or that month is left empty. In the first year each comparison uses 5 to 16 routes, with a median of 13. One camera route, S46 on Staten Island, has no estimate. Its borough has too few waiting routes, and its last month before cameras falls inside a fare-free trial that no comparison may cross. That leaves 23 routes.

The MTA chose which routes got cameras and when. Nothing here shows the early routes would otherwise have moved like the later ones, apart from the before-period test, which the 2022-23 group fails.

### 4.3 How the estimate is made

1. For one camera route, take the change in its speed since its last month before cameras.
2. Take the same change, over the same two months, on each comparison route, and average it.
3. Subtract the second from the first. What is left is the camera route's own movement.
4. Average over camera routes, month by month, from 24 months before the first fine to 24 after.
5. The headline is the plain average of months 0 to 11.

Speeds are compared as logarithms, so changes are proportional, and are turned back into percentages at the end. This is a difference-in-differences event study, a simplified version of the one by Callaway and Sant'Anna (2021). [8] It differs in three ways: comparison routes come only from the same borough and only from routes that got cameras later; no route traits are adjusted for; and the interval is for the average, not for all months at once.

Because every month counts equally, a route with more months counts for more. Of the 23 routes, 13 reach month 11. A route leaves the estimate when a second camera programme starts on it, when a redesign or congestion pricing cuts its series, or when fewer than 3 comparison routes are left. Counting every route equally instead gives -0.20% (-1.24% to +0.85%), added later.

**Known shocks are cut out.** Routes with 5% or more of their miles inside the congestion zone are not used from January 2025. No comparison crosses the Bronx redesign of 2022, the Queens redesign of 2025 or the start or end of the fare-free trial.

**The interval.** The estimate is repeated 1,999 times, each time giving whole routes new random weights. The 95% interval holds the middle 95% of those results. On made-up data with a known answer, the estimator returns that answer (fixture-proven, `tests/test_estimator.py`).

### 4.4 The rule

- **Yes:** a gain of at least +2%, an interval that excludes zero, a flat before-period, and two false-alarm tests that pass.
- **No:** the whole interval lies between -2% and +2%.
- **Cannot tell:** anything else.

"Flat" means that the interval for months -12 to -4 includes zero. The two false-alarm tests (placebos) look where no camera effect should appear. One moves every date 12 months early. The other uses speeds from 1 to 5 a.m.

### 4.5 What was fixed in advance, and what shows it

The question, the groups, the comparison rule, the estimator, the headline window and the thresholds were frozen in `SPEC.md`, sections 1 to 16. The open choices, such as the minimum of 3 comparison routes, were settled on the first ten camera routes. Those ten are not in the result.

**Two choices were made after seeing what they did to those ten.** Months of the COVID period stay in: the ten read -1.80% with them and +0.63% (-0.06% to +1.38%) without. The first draft's rule for cutting a route's series was replaced, because it cut 151 of 364 routes. The main result reads "no" either way: -0.02% without the COVID months, -0.14% with the old rule.

**The evidence is the order of the commits.** The design was frozen in commit `c3b8e5c` at 16:12:01 UTC on 15 December 2026. The first confirmation results appear in commit `c15366e` at 16:12:48 UTC, 47 seconds later. The order and times of the commits are the only evidence of that order in the repository. They do not show when the runs were started. In the public copy of this repository the history was rewritten: files and sample values were left out (working notes, sample identifiers and times, the texts of MTA documents, data tables with exact times, old screenshots, earlier prints of this paper), commits that only touched left-out files are gone, and words in files and commit messages were replaced or cut (names, paths, words from the working sessions, test-run tags, commit ids), in the frozen `SPEC.md` too (a working note's name and a commit id; no rule and no number); the order and times of the commits that remain are unchanged, and commit ids differ from the private original.

**What changed after the freeze.** Twelve changes and added checks are logged at the end of `SPEC.md`. The code that applies the rule was one of them. The code as it stood at the freeze also reads the headline as "no". The change moved one label: the 2022-23 group went from "no" to "no, slower". Below, "added later" marks a check made after the result was known.

### 4.6 Who made this, and who checked it

The analysis, code and text were produced by the author working with AI coding assistants (Anthropic's Claude); "red team", "breaker" and "review" in this repository mean separate AI sessions that built none of the work and were asked to break it; no outside person has reviewed it.

## 5. Results

### 5.1 Camera routes moved with the waiting routes

![Line chart of the monthly estimate, from 24 months before the first fine to 20 after. The line stays within about 1.2 points of zero in every month. The shaded 95% interval includes zero in every month from the first fine on.](../docs/img/event-study.png)

*Figure 1. Weekday bus speed on camera routes against same-borough routes still waiting for cameras, by month since the first fine. Zero means the two moved together. The band is the 95% interval. The chart rests on 23 routes at month 0, 13 at month 11 and 3 at month 20.*

*Table 1. Change in weekday speed against waiting routes, average of the first year of fines. From `results/verdict.json`; seen on the data.*

| Routes | Routes with estimates | Change | 95% interval | Reading by the rule |
|---|---|---|---|---|
| Both groups together (the main result) | 23 of 24 | -0.02% | -0.88% to +1.02% | no |
| The 2022-23 group | 11 of 11 | -0.87% | -1.67% to -0.05% | no, slower; but its before-period is not flat |
| The 2024 group | 12 of 13 | +1.08% | -0.53% to +2.65% | cannot tell |
| Held out: first cameras in 2025-26 | 19 of 45 | -0.14% | -0.92% to +0.66% | no |

### 5.2 The tests fixed in advance pass

*Table 2. Checks fixed in advance, both groups together. From `results/verdict.json`; seen on the data.*

| Check | Change | 95% interval | Result |
|---|---|---|---|
| Before-period, months -12 to -4 | -0.34% | -1.21% to +0.44% | flat |
| Every date moved 12 months early | +0.18% | -0.59% to +0.93% | passes |
| Speeds from 1 to 5 a.m., 15 routes | +0.94% | -0.48% to +2.44% | passes |
| Daytime speeds, same file and routes | +0.78% | -0.63% to +2.15% | shown beside the night row |

For the two false-alarm tests, passing means that the interval includes zero. The night test is weak: its interval is wide, and it covers only 15 routes, because the hourly data start in January 2023.

Peak hours alone give -0.11% (-0.94% to +0.81%) and off-peak hours +0.03% (-0.88% to +1.15%). Seven other ways of making the comparison were named in advance: with never-camera routes added, without the COVID period, only routes with a full first year, without routes that got a new bus lane near the same time, with any borough, from the camera start instead of the first fine, and with the first draft's cutting rule. They run from -0.17% to +0.19%, all "no". `REGISTERED.md` gives each one, also by group. It names one planned comparison that was not run, inside the congestion zone only.

### 5.3 The two groups differ, and neither settles the question alone

The 2022-23 group reads "no, slower", but its before-period is not flat: -0.92% (-1.63% to -0.33%). The two usual ways of allowing for that disagree. Subtracting the before-period level leaves +0.05% (-0.68% to +0.82%). If their rise over the nine months before cameras (months -12 to -4) had continued, they averaged 2.80% short of it (-5.33% to -0.44%). Both were added later.

The 2024 group's before-period is flat, but its interval is too wide for the rule to call. The same two adjustments, also added later, give +0.89% (-0.42% to +2.46%) and +2.03% (-1.38% to +5.59%): both "cannot tell". Set against their own before-period levels, the groups stand at +0.05% and +0.89%, so this study does not show that the two kinds of camera work differently. Averaging each route first, then the routes, gives -0.70% (-1.65% to +0.26%) for 2022-23 and +0.26% (-1.69% to +2.24%) for 2024 (added later): the gap between the groups shrinks, because routes with few months then count as much as the others.

A third set was reported beside these: routes that already had bus-lane cameras and got the wider fines in 2024. They show +0.76% (-0.07% to +1.64%). No verdict was defined for them.

### 5.4 The held-out routes show no gain, on thin evidence

Routes that got cameras in 2025-26 were set aside in the design, then scored by the same frozen rule. Of the 19 with estimates, 8 are left at month 6 and 4 at month 7. Months 8 to 11 rest on one route, the BX5, which carries about 40% of the twelve-month average. Over months 0 to 6 alone the change is -0.41% (-1.45% to +0.47%), added later. Counting only waiting routes at least 6 months from their own cameras leaves 8 routes and gives -1.40% (-2.24% to -0.67%), which reads "cannot tell" (added later).

This is not an independent repeat. Before they got cameras, these routes were part of the comparison pool for the 2024 group.

### 5.5 The comparison routes are not unenforced

"Waiting" means waiting for cameras on the buses. The city also has fixed cameras on some streets. Of the 55 comparison routes in the first year, 24 run on streets with fixed cameras and 29 on bus lanes opened or changed since 2018. Counting either, it is 34 of 55. Most camera routes run on such streets too: 18 of the 23 are on streets with fixed cameras (added later).

This marks where a route runs. It does not show that a street was enforced in the month compared: the city's list has no start date for each street's cameras, and some began during the study. Routes were matched to streets by computer. In a hand check by the matching's own author, 2 of 85 matches that set a flag were wrong and 5 were unsure.

Dropping those routes from the comparison barely moves the estimate (Table 3).

*Table 3. The main result with other comparison routes. All added later; seen on the data. From `results/corridors/summary.json` and, for the last two rows, `results/robust/summary.json`.*

| Waiting routes dropped | Dropped, of the 55 | Change | 95% interval | Reading |
|---|---|---|---|---|
| On streets with fixed cameras | 24 | 0.00% | -0.86% to +1.10% | no |
| On bus lanes opened or changed since 2018 | 29 | -0.01% | -0.90% to +1.06% | no |
| Either of the two | 34 | +0.13% | -0.80% to +1.29% | no |
| Sharing 30% or more of their timed stops with a camera route | 11 | -0.10% | -0.97% to +0.90% | no |
| Less than 12 months from their own cameras | not counted | -0.23% | -1.00% to +0.59% | no |

The second and third rows rest on fewer comparisons: in each, three Queens camera routes keep 2 of their 7 first-year months.

### 5.6 A plain before-and-after gives a different answer on the early routes

A plain before-and-after sets months 0 to 11 against months -15 to -4, with no comparison routes. On the first ten camera routes, which started in 2019 to 2022, it gives +3.5%. That is nearer the 5% reported for the MTA. Set against waiting routes, the nine of those ten that have estimates show -1.80% (-3.90% to +0.28%), which reads "cannot tell". Those ten routes were used to settle the method and are not part of the answer. The MTA's own calculation was not seen, and its 5% may not be for whole routes (section 6).

On the 23 routes of the main result, the plain before-and-after is -0.11%. On routes that never got cameras it is -0.42% over the same months.

A standard regression with route and month effects gives +1.7% (+0.5% to +2.9%) on the main routes. The design named it in advance as biased here, because it partly compares new camera routes with routes that already have cameras.

### 5.7 The design could see about +2.5%, not +1%

Camera dates were given 500 times to routes that never got cameras, a made-up effect was added, and the rule was applied. This was added later.

*Table 4. How often the rule gives each reading when the true effect is known. From `results/robust/summary.json`; seen on the data, with made-up effects.*

| True effect | "yes", at most | "cannot tell" | "no" |
|---|---|---|---|
| 0% | 0.0% | 9.6% | 90.4% |
| +1.0% | 1.2% | 41.2% | 57.6% |
| +1.5% | 12.0% | 70.0% | 18.0% |
| +2.0% | 46.8% | 51.2% | 2.0% |
| +2.5% | 86.6% | 13.2% | 0.2% |
| +3.0% | 95.2% | 4.8% | 0.0% |

So the design would usually have caught +2.5% and would often have missed the +2% it asks for. A true +1.0% reads "no" more often than not. "At most" is there for two reasons: the false-alarm tests are assumed to pass, and the made-up intervals are narrower than the real one (1.71 points against 1.90).

With no effect added, 95% of these made-up results fall between -0.81% and +0.82%. The real -0.02% is ordinary among them.

## 6. What this does not show, worst first

- **It does not compare enforcement with no enforcement. This is the strongest objection, and it is not settled.** Many comparison routes run on streets with some enforcement already, and they share drivers with the camera routes. Any deterrence that spread across the city would land on both sides and be subtracted. Table 3 does not answer this: a driver who grows careful everywhere is careful on the remaining routes too. Speeds did not rise on routes that never got cameras (-0.42%). That limits a hidden shared gain only if nothing else slowed the city in those months, which was not tested. A separate AI review session (section 4.6) left this objection standing.
- **It does not show that cameras do nothing.** A gain of up to about one percent fits the data. That top of the interval depends on choices: other comparison routes put it between +0.6% and +1.3%, and removing a trend from the months before cameras puts it as high as +1.9%. When that session planted a true +1% in the camera routes' speeds, the rule read "cannot tell". So the "no" is about one point from "cannot tell".
- **One reasonable adjustment turns the answer to "cannot tell".** Carrying forward a straight line fitted to months -12 to -4 gives -0.43% (-2.60% to +1.94%). Two other adjustments keep "no": subtracting the before-period level gives +0.32% (-0.41% to +1.19%), and a line fitted to months -24 to -4 gives +0.04% (-1.29% to +1.58%). All were added later.
- **It does not settle the MTA's +5%.** The MTA's own calculation was not seen, and reports disagree on what the figure covers (section 2). If it is for bus lanes only: lanes run along about 36% to 44% of the length of the 23 routes, so +5% in the lanes alone would be about +1.8% to +2.2% over a whole route. The main interval (top +1.0%) leaves that out, by roughly a point; the interval of the 2024 routes (top +2.65%) does not. If it is for whole routes, +5% lies above every interval in Table 1, but inside the interval of one later adjustment of the 2024 routes (-1.38% to +5.59%). This is a rough sum, added later on 2026-12-25 (`checks/who_is_in_the_average.py`). It takes speed to be the same in and out of the lanes, and its list of lanes dates from April 2026.
- **Routes that started together count as separate evidence.** The 23 routes got their cameras in 8 different months. The 12 of 2024 all got them in one, September 2024, and all are measured from one month, August 2024. If routes that started together also share luck, the main interval is roughly -1.6% to +1.6%: still "no", but it then rules out only gains above about 1.6%. For the 2024 routes alone this cannot be worked out. In the study's favour, made-up camera routes given the same start dates spread only from -0.81% to +0.82% (section 5.7). A rough calculation, added later on 2026-12-25 (`checks/who_is_in_the_average.py`).
- **It says almost nothing about Manhattan.** The average has three Manhattan routes, with two months each: routes that enter the congestion zone are not used from January 2025, and too few others are left there to compare with. None of the held-out routes with estimates is a Manhattan route. A route counts here for the borough the MTA files it under; some Bronx routes, such as the BX7 and the BX19, also run in Upper Manhattan. Five Manhattan routes are among the first ten camera routes, which settled the method and are not in the answer. Staten Island has no estimate at all.
- **A whole-route average can hide a local gain.** A gain of 5% on a fifth of a route is 1% over the whole route. The one test inside routes, on 12 routes, compares the stretches that drew more fines with those that drew fewer. It cannot tell: +1.04% (-0.82% to +3.48%). A second way of picking the stretches, by warnings, was added after that was seen and gives +0.69% (-1.28% to +3.21%). Waiting could hide a gain too: if buses are held at stops to keep to an unchanged timetable, a faster ride would not show, and nothing in the files used here tells how often that happened.
- **Cameras and new bus lanes can arrive together.** This design cannot separate them. Five of the main routes had lanes opened or changed in the year of their first fine or the year before. They come out at +0.87% (-0.24% to +2.47%), too few routes to say more (added later).
- **Some routes show almost no fines.** The B62 and the B26 do for most of their first year. For the B26 this may be a matter of labels, because its shared street is filed under the B25. Without the two the change is +0.04% (-0.88% to +1.16%), added later.
- **The rules were committed 47 seconds before the first results.** That proves the order in this history, not when the runs started.
- **It says little about later years and nothing about other outcomes.** The second year rests on 13 routes, falling to 3. Its average is -0.16% (-1.99% to +1.52%) and it has no verdict. Weekends, crashes, ridership, reliability and blocked bus stops were not studied.

## 7. Reproducing it

```bash
python -m pip install -e ".[dev]"
python reproduce.py
```

The second command recomputes the results in a temporary copy of the repository and compares them with the committed files. It makes no network request. The verdict file must come back byte for byte; in every other table each number must match to within 1e-9. It also checks that the results quoted in this paper are the ones in the files, and it runs the tests.

Three AI review sessions checked the main result in their own way. One reran it and reports the same match (`docs/REDTEAM-2026-12-15.md`, verdict 3). Another rebuilt the estimate from the text of the specification, without this project's code, and matched all 835 route-by-month values (`docs/BREAKER-ROUND1.md`). The third did the same on 25 December 2026, for the main result and the held-out routes: the same values, with intervals that differ by up to 0.05 points from the random draws alone. It had seen the top of the main interval before counting, so it was not fully blind. Their scripts are not in the repository.

**Not recomputed:** the test inside routes, which needs stretch speeds and violation counts that are not committed, and the data tables themselves, which come from the agencies' sites and are revised there.

**Reuse.** The code is under the MIT licence, and the text and figures are under CC BY 4.0. Neither covers the agencies' data (section 3).

## 8. References

Links are as given in `docs/PRIOR-ART.md`, which records references 1 to 7 as opened on 15 December 2026 and references 9 to 12 on 25 December 2026. Reference 8 is cited for the method and was not opened for this paper.

1. Streetsblog NYC, "[Freeze Frame: Fixed Cameras Are Speeding Up Buses In And Out of Bus Lanes](https://nyc.streetsblog.org/2025/03/25/freeze-frame-bus-mounted-cameras-are-speeding-up-buses-in-and-out-of-bus-lanes)", 25 March 2025.
2. NYC DOT, "[New York City Bus Lane Camera Enforcement - 2024 Report](https://www.nyc.gov/html/dot/downloads/pdf/bus-lane-camera-report.pdf)", 2025.
3. NYC Comptroller, "[Behind Schedule: How New York City's Bus System Slow Rolls Riders](https://comptroller.nyc.gov/wp-content/uploads/documents/Behind-Schedule-Bus-Report.pdf)", April 2025.
4. Walter Hook and Annie Weinstock, People-Oriented Cities, "[How Much Faster Are We Moving?](https://img1.wsimg.com/blobby/go/87d8897e-0526-4b64-8769-54eb32823548/How-Much-Faster-Are-We-Moving%20-%20Final.pdf)", spring 2025.
5. Dataneers, Macaulay Honors College and MTA Datathon, "[ACE](https://mhc-datathon.github.io/Dataneers/ACE)", fall 2025.
6. TJ-Team, "[Hunter on Time](https://github.com/MHC-Datathon/TJ-Team)", Macaulay Honors College and MTA Datathon, September 2025 (README read).
7. González and Silva, "[JUE insight: Efficiency of bus priority infrastructure](https://economia.uc.cl/wp-content/uploads/2026/08/1-s2.0-S0094119025000166-main.pdf)", Journal of Urban Economics 146 (2025), 103751.
8. Callaway, B. and Sant'Anna, P. H. C. (2021), "[Difference-in-Differences with multiple time periods](https://doi.org/10.1016/j.jeconom.2020.12.001)", Journal of Econometrics 225(2), 200-230.
9. Tomas Jankauskas, "[Do bus lane cameras speed up NYC buses?](https://github.com/TomasJank/nyc-bus-lane-cameras)", final project, STAT GR5702, Columbia University, December 2026 (commit `c1fc421`).
10. amNewYork, "[MTA expands traffic enforcement program on 20 new bus routes this month](https://www.amny.com/nyc-transit/mta-automated-camera-enforcement-warning-09162024/)", 16 September 2024.
11. amNewYork, "[Motorists will be fined for improperly using bus lanes on 2 Manhattan routes starting Friday](https://www.amny.com/nyc-transit/manhattan-bus-routes-ace-fines-07172025/)", 17 July 2025.
12. puneethuofa, "[ACE Bus Lane Enforcement: Impact & Compliance Analytics](https://github.com/puneethuofa/ace-bus-analytics)", GitHub repository, August 2026 (README read).

**Data credit.** Metropolitan Transportation Authority, via data.ny.gov (`ki2b-sg5y`, `cudb-vcni`, `r6db-kkzj`, `58t6-89vi`, `kufs-yh3x`, `kh8p-hcbm`), pulled 15 December 2026; NYC Department of Transportation, Bus Lanes - Local Streets, via NYC Open Data (`ycrg-ses3`). The tables are reworked by the author; the agencies do not endorse them.
