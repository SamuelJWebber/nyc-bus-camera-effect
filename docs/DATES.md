# Dates the study must handle

Checked 2026-12-15 by a research worker (Claude Code, an AI session). Machine-readable version: `data/external/dates.csv`
(87 rows: one warning-start row and one first-fine row per camera batch, plus 19 other events).
"Opened" = page read; "search summary" = only a search engine's summary seen. mta.info was not fetched:
the site refuses automated requests; where only an mta.info press-release title is known, that is marked search summary.

## 1. Camera dates: what `implementation_date` means

**Finding: in data.ny.gov `ki2b-sg5y`, `implementation_date` is the first day of the 60-day warning period, not
the first fine. The first fine falls 60 days later.** The dataset's own column note only says "the date
that the program took effect". Evidence: 18 batches have a dated news or press source for the first fine. 16 fit the
rule exactly; B44+ and M14+ are 61 days. Six of the 18 were seen only as search summaries. **Two of the 18 date the
first fine of three routes in the main result** (BX41+, Q43 and BX19, exactly 60 days); for the other 21 of its 24
routes the 60 days is assumed. The warning period was not always clean: the MTA told NPR (2024-12-31, opened,
https://www.npr.org/2024/12/31/nx-s1-5213674/transit-systems-ai-cameras-bus-lanes) that about 3,000 tickets were
issued by accident during what should have been a warning period; it did not say on which routes.
(Corrected 2026-12-25, when more sources were opened: this file used to say 13 batches, none of them in the main result.)
(Corrected 2026-12-23: this file used to say "exactly" and "14 batches"; see `docs/ERRATA.md`.)

| Batch (ki2b-sg5y date) | Routes | Warning start (source) | First fine | Source status |
|---|---|---|---|---|
| ABLE 2019-10-07 | M15+ | 2019-10-07 | **2019-12-06** | opened (Mass Transit, MTA release 2019-12-09) |
| ABLE 2019-10-30 | B44+ | 2019-10-30 | **2019-12-30** | opened (Mass Transit, MTA release 2020-01-02) |
| ABLE 2019-11-21 | M14+ | announced 2019-11-20, 60-day grace | **2020-01-21** | opened (ABC7; Streetsblog 2020-01-20) |
| ABLE 2020-02-19 | B46+ | **2020-02-20** per Bklyner | 2020-04-20 derived (inside COVID) | opened (Bklyner 2020-02-19) |
| ABLE 2020-08-10 | M23+, M34+, M86+ | "Monday" = 2020-08-10 | 2020-10-09 derived | opened (Streetsblog 2020-08-07) |
| ABLE 2022-10-03 | Q44+ | 2022-10-03 | **2022-12-02** | opened (QNS 2022-11-29) |
| ABLE 2022-10-31 | S79+ | 2022-10-31 | **2022-12-30** | opened (Mass Transit, MTA release 2022-11-29) |
| ABLE 2022-11-18 | BX12+, BX41+ | 2022-11-18 | **2023-01-17** | opened (Mass Transit, MTA release 2022-11-29) |
| ABLE 2022-11-28 | Q43, BX19 | 2022-11-28 | **2023-01-27** | opened (Mass Transit, MTA release 2022-11-29) |
| ABLE 2022-12-12 → 2023-11-08 | B62/B42/B25, BX35, BX36, Q58, B26, Q54 | dataset only | +60 days derived | dataset opened; no news checked |
| ACE 2024-06-20 | the 14 ABLE routes then active | MTA release 2024-06-17 | **2024-08-19** | opened (NYC DOF: fine schedule "effective August 19, 2024") |
| ACE 2024-09-16 | Q43 B42 BX35 S79+ B35 B41 BX28 BX38 M101 S46 | **2024-09-16** | 2024-11-15 derived | opened (amNY 2024-09-16) |
| ACE 2024-09-30 | M86+ B25 B26 B82+ BX6+ M60+ M79+ Q5 Q53+ Q69 | **2024-09-30** | 2024-11-29 derived | opened (amNY 2024-09-16) |
| ACE 2025-05-19 | M2, M4 | dataset | **2025-07-18** | opened (amNY 2025-07-17) |
| ACE 2025-05-27 | BX5, M42, M100 | dataset | **2025-07-26** | search summary (MTA release title) |
| ACE 2025-09-15 | BX3, BX7, BX20, Q6 | dataset | **2025-11-14** | opened (amNY 2025-11-11; News 12 2025-11-14) |
| ACE 2025-10-13 | BX22, M96, M116, BX2 | dataset | **2025-12-12** | search summary (MTA release title) |
| ACE 2025-11-10 | B11, B63, BX15, BX9 | dataset | **2026-01-09** | opened (NY1 2026-01-09) |
| ACE 2026-02-16 | Q17, Q27 | dataset | **2026-04-17** | search summary (MTA release title) |
| ACE 2026-03-16 | B12, Q60 | dataset | **2026-05-15** | search summary (MTA release title) |
| ACE 2026-04-13 | M31, B15 | dataset | **2026-06-12** | search summary (MTA release title) |
| ACE 2025-12-08 | B60, B68, M57 | dataset | **2026-02-06** | search summary (MTA release title) |
| ACE 2026-05-11 | M7, Q80, Q10 | dataset | **2026-07-10** | opened (CBS News New York 2026-07-10) |
| ACE 2026-06-15 … 2026-10-12 | see CSV | dataset | +60 days derived | dataset opened |

Confidence: **high** that warning start = `implementation_date` and first fine = +60 days (16 of 18 dated batches
fit exactly, the other two are one day off; the 60 days is statutory per the MTA releases and People-Oriented Cities). Bold dates have a
dated source; the rest are derived. Small discrepancies: Bklyner puts B46+ at 02-20 (dataset 02-19); the MTA
board deck says BX35 cameras came "April 2023" (dataset 2023-05-01); Streetsblog (March 2025) expected M2/M4 on
April 28, 2025, the dataset and the July 18 fine date say May 19.

**The violation-data puzzles.** (a) B46+ detections from 2019-10-31 although its cameras started 2020-02-20:
Streetsblog (2020-08-07, opened) lumps B46 with the mid-October 2019 starters, so camera buses probably ran some
B46 trips (shared Brooklyn depot) or were tested before the official start. Unverified. Use 2020-02-20 as the
warning start; the early detections mean B46+ was partly exposed before. (b) M14+ detections from 2019-11-29 vs
dataset 2019-11-21: consistent with a slow fit-out of the fleet after the 2019-11-20 announcement. Using the
first fine month avoids both.

**Dataset change since the brief:** `ki2b-sg5y` now has **102** rows, not 99: three ACE routes dated
2026-12-07 (SIM1/SIM1C, SIM6, S61), after the speed data end (Oct 2026). Drop them.

**Design consequences.**
- Date the event at the first fine (= dataset date + 60 d). The warning months are a "partial treatment" window;
  show them in the event study rather than drop them silently (drivers do receive warning notices by mail).
- The 21 ABLE routes are treated a second time by ACE (new violation types) in June or Sept 2024. Either end the
  ABLE windows at 2024-06 or model ACE-on-ABLE as its own event.
- Several months hold more than one batch (e.g., Sept 2024, Nov 2022): cohorts by first-fine month, not by day.

## 2. Queens Bus Network Redesign

- **Phase 1: Sunday 2025-06-29** (routes without Sunday service: 2025-06-30). 16 new, 67 changed, 5 discontinued
  routes; about two-thirds of routes, "largely in Eastern Queens" (and Ridgewood), implemented **by bus depot**.
  Sources: Queens Daily Eagle 2025-04-09 (opened); MTA/Queens CB10 deck May 2025 (opened, nyc.gov).
- **Phase 2: Sunday 2025-08-31** (no-Sunday routes: 2025-09-02). 1 new, 37 changed, 1 discontinued; about
  one-third, "largely in Northwest and Southwest Queens". Same sources.
- Bus stop changes began **February 2025** and continued "through the fall" (CB10 deck, opened), so some routes
  changed stops months before their phase date.
- Route lists per phase: only the CB10 subset was found (Phase 1: Q3, Q51, Q112; Phase 2: Q7, Q8, Q9, Q10, Q11,
  Q24, Q37, Q52, Q56, Q60, Q80; express QM15-QM18). The full list is on mta.info only. Wikipedia refused (429).
- **"Route names changed": partly right.** Most local routes kept their numbers but many changed path; the deck
  says "some routes are getting new numbers"; new routes were added (e.g., Q98 Limited, QM65); express X63/X64/X68
  became QM63/QM64/QM68 (6sqft, opened). So the same route id can mean a different street path before and
  after mid-2025. The brief's rule (drop months where a route's scheduled mileage jumps) is the right fallback.
- Confidence: dates **high**; per-route phase **low** (fill from the speed data: look for the mileage/trip-time
  break in June-July or Sept 2025 per Queens route).
- Design consequence: Queens ACE cohorts fining from Nov 2025 on (Q6, Q17, Q27, Q60, Q10, Q80, Q8, Q101, Q25,
  Q63, Q66, Q65) have the redesign inside their pre-period; Q5, Q53+, Q69, Q43, Q44+, Q54, Q58 have it inside
  their post-period. All Queens routes as controls are disturbed June-Sept 2025.

## 3. Bronx Local Bus Network Redesign

- **Implemented 2022-06-26** (Sunday). Sources: MTA pages via search summary (one MTA archive page
  says June 22); Mass Transit "MTA set to launch redesigned Bronx Local Bus network" (search summary). Confidence
  high (the brief's "June 2022" is right).
- Changed routes per the MTA fact sheet (search summary): Bx4A, Bx11, Bx15, Bx18, Bx24, Bx25 (new), Bx29, Bx30,
  **Bx35, Bx36**, Bx40, Bx42, plus Q50 and M100 changes. **BX12+, BX41+, BX19 were not on the changed list.**
  BX35 (ABLE May 2023) and BX36 (June 2023) have the redesign 10-12 months before their warning start: keep their
  pre-period after July 2022 only.
- Bx12 SBS: eastbound rerouted onto a new Westchester Ave contraflow bus lane at Pelham Bay, **January 2023**
  (Streetsblog 2023-01-24, search summary), the same month as BX12+'s first ABLE fines. A confound.

## 4. Other redesigns

- **Brooklyn: not implemented.** Draft plan Dec 2022; the MTA page (updated 2026-05-29) still says planning
  (search summary). City corridor work instead: Flatbush Ave center-bus-lane reconstruction began ~2026-04-28
  (NYC DOT release, search summary): B41 post-period.
- **Staten Island express redesign: 2018-08-19** (express routes only; before the data). No Staten Island local
  redesign found for 2019-2026.

## 5. Congestion pricing

- **Start 2025-01-05.** Zone: Manhattan local streets **at or below 60th Street**, excluding FDR Drive, West Side
  Highway/Route 9A and the Hugh L. Carey Tunnel connections. Peak 5 a.m.-9 p.m. weekdays (9 a.m.-9 p.m. weekends)
  $9 E-ZPass; overnight 75% lower ($2.25). Source: NYC Public Advocate 2025-01-07 (opened). Confidence high.
- Consequence for the overnight placebo: 1-5 a.m. traffic in the zone was also tolled, at a lower rate.

## 6. Bus lanes, busways and fixed cameras near camera starts

| Event | Date | Camera route affected | Gap to that route's camera warning start | Source |
|---|---|---|---|---|
| 14th St busway (pilot) | 2019-10-03 | M14A+/M14D+ | 7 weeks before | INRIX (search summary); ABC7 2019-11-20 (opened) |
| Main St busway, Flushing | 2021-01-19 (fixed-camera fines 2021-04-09) | Q44+ | 21 months before | QNS (search summary) |
| 181st St busway, Manhattan | 2021-04-26 | BX35, BX36 | 25 / 26 months before | nyc.gov release title (search summary) |
| Jamaica Ave & Archer Ave busways | ~2021-10-24 soft opening; permanent Nov 2022 | Q54 (ABLE 2023-11), Q6, Q8 | ≥ 24 months | NY1/QNS (search summary) |
| Bx12 Westchester Ave contraflow lane | 2023-01 | BX12+ | 2 months after | Streetsblog (search summary) |
| Flatbush Ave reconstruction | 2026-04 | B41 | 19 months after | NYC DOT (search summary) |
| Broadway Bridge construction (MTA's explanation for slower routes) | 2026 (start not found) | routes crossing it, not verified | - | Gothamist via search summary |

DOT 2022-23 new or upgraded bus lanes, months not found (from the DOT 2024 camera report, opened): University
Ave and Gun Hill Rd (Bronx: BX3; BX28/BX38), 1st Ave, 3rd Ave (M15+, M101), Avenues A and D (M14A+/M14D+), 21st
St and Northern Blvd (Queens: Q69; Q66), Livingston St (Brooklyn). DOT says it "prioritizes bringing bus-mounted
and stationary cameras as soon as feasible after a new bus priority project", i.e., cameras and new lanes are
bundled by policy. Any of these within ±12 months of a route's first fine should be dated from the speed-by-segment
files before the route is counted.

**NYC DOT fixed (stationary) bus-lane cameras**, 188 locations through 2023 (DOT 2024 report, opened; starts since
Nov 2010; asterisk = corridor also had ABLE cameras):
- Brooklyn: Bedford Ave*, Church Ave, Flatlands Ave, Fulton St*, Glenwood Rd, Jay St*, Kings Highway, Nostrand
  Ave*, Pennsylvania Ave, Rockaway Pkwy*, Rogers Ave*, Smith St, Utica Ave*
- Manhattan: 181st St*, 125th St, 14th St*, 1st Ave*, 207th St, 23rd St*, 2nd Ave*, 34th St*, 3rd Ave, 42nd St,
  5th Ave, 86th St*, Allen St*, Broadway, Lexington Ave, Madison Ave
- Queens: Archer Ave*, Beach 59th St, Broadway*, Cross Bay Blvd, Fresh Pond Rd*, Hillside Ave*, Hoffman Dr,
  Jamaica Ave, Main St*, Merrick Blvd, Queens Blvd, Rockaway Beach Blvd, Sutphin Blvd*, Woodhaven Blvd
- Bronx: 149th St*, Bronx River Ave, E 161st St, E 163rd St, Fordham Rd*, Webster Ave*
- Staten Island: Hylan Blvd*
- Expansion announced 2020-08-07: Lexington, Fifth, Third, Madison Aves and 42nd St; Rockaway Beach Blvd and
  Broadway (Queens); Rockaway Pkwy and Fulton St (Brooklyn), "77 lines" (Streetsblog, opened).

Consequence: many would-be control routes (M1-M4, M42, M101-M103, M60/M100 on 125th St, B82 Kings Hwy, B6/B82
Flatlands, B35 Church Ave, Q52/Q53 Woodhaven, Q4/Q5 Merrick, BX6 161st/163rd) had fixed-camera bus-lane
enforcement before their own bus-mounted cameras. The treatment is "bus-mounted cameras added", not "enforcement
begins". Record a fixed-camera flag per route.

## 7. COVID and fares

- **2020-03-23**: rear-door boarding, fares not collected on local and SBS buses; **2020-08-31**: front-door
  boarding and fares resume (NY1/amNY, search summary). Network-wide. B46+ (derived first fine 2020-04-20) and
  M23+/M34+/M86+ (2020-10-09) fall in or right after this window: flag them, or drop 2020-03 to 2020-09.
- **Fare-free pilot 2023-09-24 to 2024-08-31** on BX18 (A/B), B60, M116, Q4, S46/S96 (amNY, CBS; search
  summary; sources differ by a day on the end). **S46's ACE warning began 2024-09-16, two weeks after fares
  returned**: S46 is confounded; drop it or flag it. Exclude all five from the control pool Sept 2023-Aug 2024.
- No 2025-26 fare-free programme found in effect (Mamdani proposals only; search summary).

## What should change in the study design

1. Event date = `ki2b-sg5y` date + 60 days (first fine). Say so in SPEC.md; keep the warning months visible.
2. ABLE routes have a second treatment (ACE, June/Sept 2024). Truncate or model it.
3. Drop or flag: B46+ (early detections; fines start in COVID), M23+/M34+/M86+ (COVID recovery), BX12+ (new
   contraflow lane the same month), M14+ (14th St busway 7 weeks earlier), S46 (fare-free pilot ended 2 weeks
   earlier), BX35/BX36 (Bronx redesign within 12 months).
4. Queens: route-specific redesign break in June-July or Sept 2025 (mileage jump); Queens 2025-26 cohorts have it
   in the pre-period.
5. Controls are "no bus-mounted cameras yet", many with fixed cameras. Add a fixed-camera flag; test the effect
   among controls without fixed cameras.
6. Drop the three 2026-12-07 rows (no speed data after Oct 2026).
