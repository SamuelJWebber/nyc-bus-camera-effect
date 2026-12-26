# Prior art: do bus cameras speed up New York buses?

Searched 2026-12-15 by a research worker (Claude Code, an AI session). Searched again and sources reopened
2026-12-25 by another AI session; what changed is marked with that date. "Opened" = the page or PDF itself was read.
"Search summary" = only a search engine's summary or snippet was seen, so the figure may be wrong.
mta.info was not fetched: the site refuses automated requests. Sites that refused us today and were dropped:
nap.nationalacademies.org (403), a860-gpp.nyc.gov (403, NYC government publications portal),
gothamist.com (redirects to a paid gateway for bots, "tollbit"), en.wikipedia.org (429). The GitHub API was
also unavailable for listing an organisation's repositories (session scope), so READMEs were read as raw files.

## Verdict first

**This repository does not claim to be the first or the only study of its kind (changed 2026-12-25).** A Columbia
University course project, pushed on 2026-12-20, already compares New York camera routes with comparison routes over staggered starts, month by month, and also finds
no clear gain (row 17). None of the works read for this file has a result on real data from comparing camera routes only
with routes still waiting for cameras, and none was found to run a fake-early-start placebo or an overnight placebo.

**One project is a demonstration on made-up data.** https://github.com/puneethuofa/ace-bus-analytics turned up in the searches of
25 December 2026 and could not be opened at first; its README was read later that day. It says the repository "ships with a synthetic
dataset" that has the layout of the real camera data and a known effect planted in it. For each route's camera start it
compares speed, on-time performance and violations with routes whose cameras had not started yet, from 12 weeks before to
12 weeks after. The changes it reports are for the made-up data. It has scripts to fetch the real MTA data, and gives no result
on real data.

Every other NYC number found is either a figure given without a method (the MTA's, in Streetsblog), a plain
before-and-after (student teams), a before-and-after with a handful of comparison routes and no formal test (student
datathon teams), or a descriptive count (Gothamist, People-Oriented Cities).

The method is not new either: **González & Silva (2025, Journal of Urban Economics)** studied cameras on bus lanes
**in Santiago, Chile** with a monthly event study and propensity-matched control routes. Their camera result is a
single start date (December 2016), 12 routes and fixed intersection cameras, so it is not a staggered design; the
Borusyak et al. imputation estimator appears only in their yearly regressions. They found no effect of cameras on
existing bus lanes (upper bound about +4%). So event-study evidence on bus-lane cameras with control routes is not
new. In New York, what this study does is compare camera routes only with same-borough routes still waiting for
cameras, and run the two placebos. (Corrected 2026-12-15 after another AI session, the "breaker", opened the PDF: an earlier version said
they "already ran exactly this kind of design", which overstated it. Details per the breaker's reading of the
PDF, docs/BREAKER-ROUND1.md finding 8.)

Closest New York work, in order:
0. **Tomas Jankauskas, Columbia University, STAT GR5702 final project, December 2026** (added 2026-12-25): 55 camera
   routes against routes with no camera start within two years, 12 months before and after, weekday rush hour;
   median +0.6% (-0.1% to +0.9%). A table of other choices gives -0.11% to +0.60%, among them +0.45% (-0.11% to +0.73%)
   against routes that never got cameras. https://github.com/TomasJank/nyc-bus-lane-cameras (report and code opened)
1. **Dataneers, Macaulay Honors College × MTA Datathon, fall 2025**: 43 ACE routes before and after, time aligned on
   each route's start, "around a 4-5% gain", no comparison routes in that figure and no test. Six non-ACE routes
   (their page says randomly picked; two of them, M42 and B1, got ACE cameras later, in 2025-05 and 2026-10) were
   looked at separately, mainly for congestion pricing. (Corrected 2026-12-25: this file used to say the 4-5% was
   against the six.) This is the project the brief remembered. https://mhc-datathon.github.io/Dataneers/ACE (opened)
2. **TJ-Team "Hunter on Time", same datathon**: M101 (ACE) against the parallel M102/M103 (no ACE) as a
   "placebo"/control check, plus t-tests; M101 +1.8% route-wide. One treated route, two controls, no event study.
   https://github.com/MHC-Datathon/TJ-Team (README opened)
3. **People-Oriented Cities, "How Much Faster Are We Moving?" (Hook & Weinstock, spring 2025)**: 15 ABLE/ACE
   routes, three snapshot months, which they call an "initial analysis", and a 16th, the B26, month by month; no control
   routes; found no speed gain. (opened)

None of these uses routes waiting for cameras as a control group in a staggered design, and none runs the two
placebos. If someone did it on real data, the searches of 2026-12-15 and 2026-12-25 did not show it. The demonstration on
made-up data named above sets up such a comparison, without a result on real data.

## New York items

| # | Item | Who, when | What it estimated | Control routes? | Placebo / pre-trend? | Number | Status |
|---|---|---|---|---|---|---|---|
| 1 | "Freeze Frame: Fixed Cameras Are Speeding Up Buses In And Out of Bus Lanes" https://nyc.streetsblog.org/2025/03/25/freeze-frame-bus-mounted-cameras-are-speeding-up-buses-in-and-out-of-bus-lanes | Streetsblog (Dave Colon) reporting an MTA board presentation, 2025-03-25 | No method given: "5% faster" on buses with the cameras | None named | No | "move 5 percent faster and get into 20 percent fewer bus crashes in bus-only lanes and busways" (corrected 2026-12-25: this file used to say "+5% citywide on camera routes", which the article does not); ~10% in bus lanes, ~20% on busways; BX35 +20% after cameras (Apr 2023) on top of +20% from the 181st St busway; segments of Q69 +22%, M101 +15%, Bx19 +12%; bus-stop blocking -40%; 9% repeat violators | opened |
| 2 | "SMILE! Bus lane cameras reduce collisions, speed up commutes" https://nyc.streetsblog.org/2023/04/25/smile-bus-lane-cameras-reduce-collisions-speed-up-commutes-according-to-mta-stats | Streetsblog, 2023-04-25, MTA figures | ABLE before-after | No | No | +5% speed, -25% crashes on ABLE routes | opened 2026-12-25 |
| 3 | NYC DOT, "New York City Bus Lane Camera Enforcement - 2024 Report" (covers 2022-23) https://www.nyc.gov/html/dot/downloads/pdf/bus-lane-camera-report.pdf | NYC DOT, 2025 (PDF metadata June 2025, read 2026-12-25) | Counts, not speeds; says SBS packages gave +15-31%, with cameras "a crucial element" of the gains but their share "difficult to isolate"; next report must give per-route before/after speeds (2024 law) | No | No | Of vehicles ticketed in 2022: 86% once, 9% twice, 5% 3+; 2023: 80/12/8. Lists the 188 fixed-camera locations and the 21 ABLE routes (see DATES.md) | opened |
| 4 | NYC Comptroller (Lander), "Behind Schedule: How New York City's Bus System Slow Rolls Riders" https://comptroller.nyc.gov/wp-content/uploads/documents/Behind-Schedule-Bus-Report.pdf | April 2025 | Review; repeats MTA's 5%; argues legal right-turns and drop-offs limit camera effect | No | No | "ACE ... produces limited improvements in bus speeds" | opened |
| 5 | People-Oriented Cities, "How Much Faster Are We Moving?" https://img1.wsimg.com/blobby/go/87d8897e-0526-4b64-8769-54eb32823548/How-Much-Faster-Are-We-Moving%20-%20Final.pdf | Walter Hook & Annie Weinstock, spring 2025 | Average peak-period speed, Oct 2023 / Mar 2024 / Oct 2024 on 15 camera routes; B26 monthly | No | No | "did not find any speed impact", said of 16 routes: the 15 and the B26; they call the work on the 15 an "initial analysis"; most of the 15 slowest in Oct 2024; B26 flat at ~6.1 mph. Note: it treats the June 2024 ACE start as the camera start on routes that had ABLE since 2019-23 | opened |
| 6 | Gothamist (Liam Quigley), "The MTA bus routes that slowed down after cameras began ticketing double-parked drivers" https://gothamist.com/news/the-mta-bus-routes-that-slowed-down-after-cameras-began-ticketing-double-parked-drivers | 2026-07-27 | Before-after per camera route | No | No | ≥9 camera routes slowed ≥2%; Bx36 flat (covered plates); MTA blames Broadway Bridge construction; MTA counters +5% across 67 routes; cameras wrote ~404k double-parking tickets in 2025 vs 387k by NYPD | search summary (page goes to a bot paywall; Streetsblog 2026-07-28 headlines also summary only) |
| 7 | Dataneers, MHC Datathon (Macaulay Honors College × MTA), "ACE" https://mhc-datathon.github.io/Dataneers/ACE | fall 2025 | % change in mph against the start month, 43 ACE routes averaged, time 0 = route start. Separately: 6 randomly chosen non-ACE routes (3 in the congestion zone incl. M12, M42; 3 in Brooklyn incl. B1, B100) around congestion pricing | None in the 4-5% figure | No test; notes a dip just before start | "around a 4-5% gain", held ~1 year; congestion pricing "stronger" | opened |
| 8 | TJ-Team, "Hunter on Time", MHC Datathon https://github.com/MHC-Datathon/TJ-Team | Sept 2025 | M101 before/after ACE, segment and P10 speeds | Yes: M102/M103 (parallel, no ACE) | Calls the M102/M103 check a "placebo"; t-test p=1e-114 (on trips, so overstated) | M101 +1.8% route-wide; four stretches +10.8%, +8.3%, +8.1% and +6.3% (corrected 2026-12-25: this file used to say "+8-11%", which leaves out the fourth); M15+ PM +38% with congestion pricing | opened (README) |
| 9 | JujutsuQuery, MHC Datathon https://github.com/MHC-Datathon/JujutsuQuery | 2025 | "Paradox score": routes with many violations and no speed gain | No | No | 477 of 557 "camera-enforced routes" (route-segments?) no faster; Q44+ -3.3%, M2 -3.8% | opened |
| 10 | Macaulay-Matrix, MHC Datathon https://github.com/MHC-Datathon/Macaulay-Matrix | 2025 | B41, B44+ (ACE) vs B6 (no ACE) in 2025 | 1 control | No | B6 sped up too; "ACE might not be as successful" | opened (README) |
| 11 | Data Sultans / MTA article "Cameras, commutes, and CUNY" https://www.mta.info/article/cameras-commutes-and-cuny ; same chart at https://furkanberatay.github.io/MTA_Project/ (404 on 2026-12-25) | MTA, after the 2025 datathon | CUNY-serving ACE routes pre/post vs CUNY non-ACE routes | Yes, loosely | No | ACE 7.6→8.3 mph; non-ACE 8.3→8.8 mph (so the difference is about +0.2 mph) | search summary |
| 12 | Other MHC datathon repos (51 in https://github.com/MHC-Datathon; 32 READMEs read, e.g. Mechanicus, Nova-Alpha, ZBGSS-Bearcat, Data-Knights, CIDD, Biggons) | 2025 | Violations, crashes, equity, Queens redesign | No staggered design found in any README | No | n/a. Data-Knights notes the Queens redesign broke their before/after | opened (READMEs) |
| 13 | NotReyReyes, "MTA Datathon 2025" https://notreyreyes.github.io/MTA-Datathon-2025-Repo/ | 2025 | CUNY routes 2023-24 | unclear | No | camera routes 8.6→8.1 mph | opened 2026-12-25 |
| 14 | MTA Open Data Challenge 2024 (winner "Gunther", a ridership dashboard) | MTA, Nov 2024 | No camera-speed entry found among winners | - | - | - | search summary |
| 15 | TCRP Research Results Digest 118, "Effects of Strategies to Enforce Bus Lanes" https://www.nationalacademies.org/publications/29526 | TRB, 2026 | Literature digest for the Transit Capacity manual; cites MTA's BX35 and no-bus-lane route figures and WMATA's "7-31%" for NYC | Compares bus-lane vs mixed-traffic segments (per summary) | Not known | Agency numbers | search summary (PDF host 403) |
| 16 | Planetizen, "AI-powered bus lane cameras are speeding up buses by up to 36%" https://www.planetizen.com/news/2025/08/135825-ai-powered-bus-lane-cameras-are-speeding-buses-36 | Aug 2025 | Repeats agency/vendor claims | No | No | "up to 36%", said of Los Angeles, not New York (corrected 2026-12-25) | refused (403); the figure is in https://urbanize.beehiiv.com/p/ai-cameras-make-city-buses-run-up-to-36-faster, opened |
| 17 | "Do bus lane cameras speed up NYC buses?" https://github.com/TomasJank/nyc-bus-lane-cameras (commit c1fc421) | Tomas Jankauskas, Columbia University, STAT GR5702 final project, 2026-12-20 | Each route's change, 12 months after the camera start against 12 before, minus the median change of comparison routes over the same months; 55 camera routes, weekday peak; also by stretch | Yes: routes with no camera start within two years either side, so routes long equipped are among them; not waiting routes only | Month-by-month path from -12 to +12; no placebo found | Median +0.6% (-0.1% to +0.9%); bus-lane stretches -0.5% (-1.3% to +0.6%); "I could not reproduce the 5%". Both intervals are in `report.Rmd`; the README has the two medians without them. The report also has a table of other choices, among them comparison routes that never got cameras: +0.45% (-0.11% to +0.73%) | opened 2026-12-25 (added that day) |

Also checked, nothing found: NYS Comptroller (DiNapoli) audits (subway camera maintenance only, no ABLE/ACE
audit); MTA Inspector General (no report found); NYU Rudin/Marron/Furman, CUNY, Columbia SIPA/QMSS/GSAPP and
Cornell Tech (no camera-speed study found; a Columbia thesis on bus service is qualitative); arXiv/SSRN/TRR
(nothing on NYC bus cameras); Medium/Substack (nothing found); TransitCenter/Riders Alliance (advocacy, MTA
figures). The MTA "UITP award" page (5-30% speed, -20% crashes, -40% stop blocking) is promotional.

## What the MTA's 5% covers (added 2026-12-25)

The press reports repeat one figure and describe it in different ways. None gives a method or a
comparison with other routes. The MTA's own calculation was not seen, so this file does not say which reading is right.

| Report (all opened 2026-12-25) | What it says | Reads as |
|---|---|---|
| Streetsblog, 2023-04-25 (item 2 above) | "Routes with 'automated bus lane enforcement,' or ABLE, has 5 percent faster bus speeds [...] over the four years that the bus-mounted camera program has been in operation" | whole routes, older cameras |
| amNewYork, 2024-09-16, https://www.amny.com/nyc-transit/mta-automated-camera-enforcement-warning-09162024/ | "Bus lane speeds have increased by 5% along ACE route" | bus lanes |
| NPR, 2024-12-31, https://www.npr.org/2024/12/31/nx-s1-5213674/transit-systems-ai-cameras-bus-lanes | "buses are 5% faster on the routes where it's been using the cameras" | whole routes |
| Streetsblog, 2025-03-25 (item 1 above) | "move 5 percent faster and get into 20 percent fewer bus crashes in bus-only lanes and busways"; two sentences on, 10 percent for bus lanes and 20 percent for busways | unclear |
| amNewYork, 2025-07-17, https://www.amny.com/nyc-transit/manhattan-bus-routes-ace-fines-07172025/ | "routes that use ACE on average have increased speeds by 5% with some corridors seeing gains as high as 30%" | whole routes |

## Outside New York: what effect size to expect

| Item | Where, when | Design | Number | Status |
|---|---|---|---|---|
| González & Silva, "JUE insight: Efficiency of bus priority infrastructure", J. Urban Econ. 146 (2025) 103751, https://economia.uc.cl/wp-content/uploads/2026/08/1-s2.0-S0094119025000166-main.pdf | Santiago, ~500 routes, 2016-19 | Monthly event study, propensity-matched controls; Borusyak-Jaravel-Spiess imputation for staggered starts | Cameras + fines added to existing curb bus lanes (Dec 2016, 12 routes): no effect, rules out more than +4%. Bus-only street with cameras: +5.4% peak, +4.7% off-peak | opened |
| SFMTA transit-only lane enforcement (forward-facing bus cameras, since 2008) https://www.itskrs.its.dot.gov/2020-b01514 | San Francisco | Agency before-after | Transit delay -3% to -20% by line | search summary |
| SEPTA / Hayden AI bus-mounted cameras https://www.planetizen.com/node/138049 | Philadelphia, from May 2025 | Agency before-after | Travel time -3% to -6% on camera bus routes; citywide bus times slightly slower in the same period (NBC10) | search summary |
| WMATA/DDOT Clear Lanes https://www.wmata.com/initiatives/plans-and-projects/bus-priority/clear-lanes.html | Washington DC, warnings July 2023, tickets Jan 2024 | Agency comparison against other lanes | "a net 13 percentage points" faster in enforced lanes, 2023 to 2025, "as buses slowed down everywhere else" | opened 2026-12-25 |
| CTA/CDOT Smart Streets https://chi.streetsblog.org/2026/01/28/stay-in-your-lane-or-pay-the-fine | Chicago; cameras on buses since Oct 2025 (other city vehicles from late 2024) | Pilot | No speed result yet; 87% of warned drivers not ticketed again | opened 2026-12-25 |
| LA Metro / LADOT bus lane enforcement https://www.metro.net/projects/ble-program/ | Los Angeles, 2024- | - | No speed evaluation found on the page; a newsletter repeats "up to 36%" without a method (row 16 above) | opened 2026-12-25 |
| DDOT, "Automated Enforcement of Bus Lanes and Zones" (2019) https://rosap.ntl.bts.gov/view/dot/62781/dot_62781_DS1.pdf ; MWCOG Bus Lane Enforcement Study (2017) | DC region | Reviews | Bus-mounted cameras judged the most effective tool; no causal speed estimate | search summary |

Calibration: among the papers read, the design closest to ours (Santiago) found **zero** for cameras on ordinary curb bus lanes and
about **+5%** only where cars were fully excluded. Agency before-afters elsewhere say 3-6% (SEPTA) or 3-20%
(SFMTA) with no control. The MTA's +5% comes without a method. So a true NYC effect of 0-3% on a route's monthly
average is the realistic prior, which sits right on the brief's ±2% "No" band: the study needs tight intervals
to say anything, and "cannot tell" is a likely honest outcome.

## Method reference

Callaway, B. and Sant'Anna, P. H. C. (2021), Difference-in-Differences with multiple time periods, Journal of
Econometrics 225(2), 200-230, https://doi.org/10.1016/j.jeconom.2020.12.001. Cited for the estimator's design. Added
2026-12-23. Title, authors, volume and pages match the Crossref record (2026-12-25), and the abstract was read
(https://arxiv.org/abs/1803.09015); the article itself was not.

## What this means for the study

1. **Say what the study does, not that nobody else did it, and name the Santiago paper.** The design is a known method (González & Silva) applied
   to New York's staggered route starts (102 rows in `ki2b-sg5y`, repeat starts included), with not-yet-treated controls and two placebos. Do not
   write "for the first time": see row 17 and the demonstration on made-up data (2026-12-25). Cite
   Dataneers as the plain before-and-after (4-5%, no comparison routes, no test).
2. **ABLE routes are treated twice.** All 21 ABLE routes got ACE (double parking + bus stops) in June or
   September 2024. People-Oriented Cities mis-dated these routes' camera start to 2024; do not repeat that. Treat
   the 2024 ACE switch on ABLE routes as a second, separate event (or end their window before it).
3. **Many "waiting" routes already had fixed DOT cameras** on their corridors since 2010-2020 (list in
   DATES.md). "Not yet treated" means "no bus-mounted cameras yet", not "no camera enforcement". Say so.
4. **Repeat offending:** the "9%" figure has at least two sources: DOT's 2022 count (9% of ticketed vehicles got
   exactly two, 5% got three or more, all cameras) and an MTA statement (Sept 2024; 2025 board deck) that 9%
   received more than one. Define the comparison exactly before computing it.
