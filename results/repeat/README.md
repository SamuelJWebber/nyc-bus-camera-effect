# Repeat offending in the bus-camera violation file (SPEC.md section 14)

Generated 2026-12-15T17:21:12Z by `PYTHONPATH=src python3 -m nbc.repeat compute` from data.ny.gov `kh8p-hcbm`. Every number here is "seen on the data"; the code that makes them is fixture-proven (`tests/test_repeat.py`). All numbers are in `summary.json`; tables are in `tables/`. The warning-window count, the calendar-year table and the definitional variants are after-freeze changes (see "After-freeze changes").

## The answer

Two questions, two numbers. **(1) Of the vehicles fined by a bus camera, how many were fined again within a year?** Of the 1,108,752 vehicles whose first fine came at least a year before 2026-09-30 (the end of the last complete month), **39.8%** were fined again on a later day within 365 days of that first fine. That is the count as SPEC.md specifies it: every record the file marks "VIOLATION ISSUED" is a fine, and that includes the warning notices of each route's 60-day warning period, which the file also records as issued (12.9% of issued records up to the cut; for 17.5% of these vehicles the first "fine" was a warning). Without warning-window notices the share is **38.3%** of 1,002,003 vehicles. By era of the first fine: ABLE era 28.9% (27.1% without warnings), ACE era 43.9% (42.7%).

**(2) Of the vehicles fined in one calendar year, how many were fined exactly twice that year?** That is NYC DOT's published measure: for 2022 DOT reports 86% once, 9% twice, 5% three or more. It is one of the two published sources of the 9% the brief attributes to the MTA (`docs/PRIOR-ART.md` item 4); the other, an MTA statement that 9% received "more than one", gives no window, and no whole-year share of 2 or more fines here is near it (section 1c). This file gives 85.8% / 9.1% / 5.1% for 2022 (86.0% / 9.1% / 4.9% without warnings) and 78.5% / 12.9% / 8.6% for 2023 (79.6% / 12.6% / 7.8%; DOT 80% / 12% / 8%). The file reproduces DOT's 9%. The 39.8% answers the first question and is not comparable with the 9%: it follows each vehicle for 365 days from its own first fine and counts any second fine, where DOT counts within one calendar year and reports exactly two.

How the 12-month share is defined moves it by points; its binomial 95% interval (39.7% to 39.9%) only reflects sampling noise, and the base is a census. Counting a same-day second fine gives 41.3%; ignoring next-day fines, 39.1%; F1 may be a warning but the repeat must be a fine, 37.3%; the repeat must be the same violation type, 28.6%, or on the same route, 21.5% (section 1b). With no time limit, 49.3% of the base vehicles were fined again at some point. 44.6% of all fined vehicles have 2 or more fines, and they hold 78.4% of all fines; the top 1% of vehicles (16,109 vehicles, 17+ fines each) hold 13.2%. The hash looks stable over the whole file (no re-salt found).

## Data used

- 7,597,185 records (7,597,185 by the aggregate count), first record 2019-10-07 07:06:54, last record 2026-12-08 07:17:07; 87 of 87 months pulled complete; none missing.
- 4,143,278 fines (status "VIOLATION ISSUED"); 0 of them have no vehicle hash and are left out of the vehicle measures; 6,405 fall after the cut (2026-09-30) and are not used. 1,610,803 distinct vehicles fined up to the cut.
- Columns pulled: vehicle_id, first_occurrence, violation_type, violation_status, and a fifth, bus_route_id. SPEC.md section 2 names four columns; the route was added because the fines per 1,000 bus-miles (the last item of section 14) need each fine's route. It changes no repeat measure.
- Records enter the file only once processed, so the newest months are short. By issued fines per month the last complete month is **2026-09** (by all records: 2026-09); `tables/records_by_month.csv`, `tables/records_by_month_and_status.csv`, `tables/records_by_week_last_200_days.csv`.
- **Short month inside the cut: 2021-06** has 1,799 fines against a running median of 4,307 (3,526 records, 17.7% of them "TECHNICAL ISSUE/OTHER" against 10.0% in the median month); 12 days between 2021-06-04 and 2021-06-27 have under a quarter of the usual 173 fines a day. It is kept; vehicles whose 12 months include it had less chance of a recorded repeat (`tables/short_months_daily.csv`, `tables/records_by_month_and_status.csv`, `tables/repeat_12m_by_f1_month.csv`).
- **Short month inside the cut: 2022-09** has 2,691 fines against a running median of 6,265 (5,786 records, 14.0% of them "TECHNICAL ISSUE/OTHER" against 10.0% in the median month); 9 days between 2022-09-03 and 2022-09-25 have under a quarter of the usual 122 fines a day. It is kept; vehicles whose 12 months include it had less chance of a recorded repeat (`tables/short_months_daily.csv`, `tables/records_by_month_and_status.csv`, `tables/repeat_12m_by_f1_month.csv`).
- **Short month inside the cut: 2026-04** has 29,941 fines against a running median of 136,188 (280,521 records, 58.4% of them "TECHNICAL ISSUE/OTHER" against 10.0% in the median month); 21 days between 2026-04-04 and 2026-04-24 have under a quarter of the usual 4,488 fines a day. It is kept; vehicles whose 12 months include it had less chance of a recorded repeat (`tables/short_months_daily.csv`, `tables/records_by_month_and_status.csv`, `tables/repeat_12m_by_f1_month.csv`).

## Definitions

- **Fine (as specified, the headline)**: a record with status "VIOLATION ISSUED". Exempt (bus, emergency, commercial under 20 minutes, other), technical-issue and driver/vehicle-info-missing records are not fines and are ignored. The file has no warning status, so this count **includes warning notices**.
- **Warning-window notice**: an issued record dated before the first-fine date of the programme that covers its violation type on its route. ABLE covers bus-lane records on ABLE routes; ACE covers double-parking and bus-stop records on ABLE routes (the 2024 ACE-on-ABLE switch) and all types on routes whose cameras were ACE only. First-fine date = the route-programme's implementation date in `data/treatment.csv` (ki2b-sg5y) + 60 days, the exact day, not the month (SPEC.md section 3; NYC DOF's ACE fine schedule is effective 2024-08-19 = 2024-06-20 + 60). A label naming two routes (`BX28-BX38`, `Q10/Q80`) takes the earlier date. Dates per route and type: `tables/first_fine_dates.csv`.
- **Undated records**: 5,199 issued records up to the cut have no dated programme (by label: (no route label) 5,199; by year: 2019 3, 2020 5, 2022 5,191). They are **kept as fines** in both versions. 5,191 of them fall on days when no route was in a warning window for their violation type, so they cannot be warnings whatever route they were on; the other 8 cannot be placed.
- **Fine (warnings removed)**: an issued record that is not a warning-window notice.
- **F1**: a vehicle's first fine in the file. Its calendar date is the date part of first_occurrence, which the file gives in New York local time. Without warnings, F1 is the first fine dated on or after its programme's first-fine date, and a vehicle whose only notices were warnings is not in the base.
- **Repeat within 12 months**: another fine on a later calendar date, 1 to 365 days after F1's date. A second fine on F1's own date does not count; a fine on day 366 does not count. This answers "of the vehicles fined, how many were fined again within a year of their first fine?"
- **Base**: vehicles whose F1 date is at least 365 days before 2026-09-30, i.e. F1 on or before 2025-09-30, so every base vehicle's full year lies inside complete months (the right-censoring rule). Fines after the cut are not used anywhere in sections 1-5.
- **Calendar-year count (NYC DOT's definition)**: vehicles fined in a calendar year, by their number of fines in that same year: once, exactly twice, three or more. This answers "of the vehicles fined in a year, how many were fined exactly twice that year?" (section 1c).
- **ABLE era**: F1 before 2024-06-20 (bus-lane cameras on 21 routes); **ACE era**: F1 from 2024-06-20.

### After-freeze changes (2026-12-15, breaker round 2)

Made after SPEC v1 was frozen and after these results were first published; none changes the headline speed verdict, and the as-specified repeat count is unchanged.

1. **Warning notices (finding 4).** The as-specified count treats every issued record as a fine, warning notices included. A record-level warning-window flag is added and every repeat measure is also given without warning-window records (`repeat_12m_no_warnings`): 38.3% against 39.8%.
2. **The 9% (finding 1).** Earlier versions set the 12-month share beside the brief's 9% as if the two measured the same thing. They do not. DOT's calendar-year measure is now computed (`fines_by_calendar_year`, section 1c) and reproduces DOT's 2022 split; the 12-month share is no longer compared with the 9%.
3. **Intervals (finding 11).** The Wilson intervals stay in `summary.json` but are binomial noise on a census; the definitional variants (`repeat_12m.variants`, section 1b) are the uncertainty that matters.

### Change from SPEC wording

SPEC.md section 14 sets the base by "the file's last record" (2026-12-08). Taken literally that is unworkable here: the file's last months are not yet processed, so base vehicles with F1 up to 2025-12-08 would have follow-up years ending in near-empty months. The base and follow-up are cut at the end of the last complete month instead (on the manager's instruction of 2026-12-15). The literal version gives 39.6% of 1,202,494 (39.5% to 39.7%), against 39.8% of 1,108,752 with the cut (`tables/repeat_12m_spec_literal_last_record.csv`).

## 1. Fined again within 12 months

As specified (warning notices counted as fines) and without warning-window notices. The Wilson 95% intervals are in `summary.json` and `tables/repeat_12m.csv`; on this census they are ±0.09 points overall and at most ±1.2 for any group, less than the definitional choices in section 1b move the share.

| group | base vehicles | fined again within 12 months | without warnings: base | without warnings: fined again | fined again ever (to the cut) |
|---|---:|---:|---:|---:|---:|
| first fine type: bus_lane | 427,140 | 33.4% | 407,141 | 32.1% | 49.4% |
| first fine type: bus_stop | 372,487 | 40.4% | 316,802 | 39.2% | 45.9% |
| first fine type: double_parked | 309,125 | 47.8% | 278,060 | 46.3% | 53.4% |
| f1 year: 2019 | 5,823 | 28.7% | 1,784 | 32.3% | 47.4% |
| f1 year: 2020 | 38,985 | 21.9% | 39,312 | 22.6% | 40.1% |
| f1 year: 2021 | 35,686 | 15.8% | 35,907 | 15.8% | 37.9% |
| f1 year: 2022 | 45,179 | 23.0% | 33,476 | 17.7% | 46.5% |
| f1 year: 2023 | 119,997 | 30.2% | 115,714 | 28.6% | 52.6% |
| f1 year: 2024 | 434,642 | 48.9% | 326,627 | 47.2% | 56.8% |
| f1 year: 2025 | 428,440 | 38.7% | 449,183 | 39.0% | 43.0% |
| era: ABLE era (F1 before 2024-06-20) | 304,409 | 28.9% | 285,968 | 27.1% | 48.8% |
| era: ACE era (F1 from 2024-06-20) | 804,343 | 43.9% | 716,035 | 42.7% | 49.5% |
| **all** | **1,108,752** | **39.8%** | 1,002,003 | 38.3% | 49.3% |

Without warnings: `tables/repeat_12m_no_warnings.csv` (SPEC-literal base: `tables/repeat_12m_no_warnings_spec_literal_last_record.csv`).

F1 year 2019 covers 7 October to 31 December only; F1 year 2025 covers F1 up to 2025-09-30 (the base rule); by F1 month: `tables/repeat_12m_by_f1_month.csv`. By the route of the first fine (routes with 500+ base vehicles): `tables/repeat_12m_by_first_route.csv`.

Counting a second fine on the same day as a repeat would give 41.3%. The hazard table (section 4), which uses every fined vehicle, gives a cumulative 39.6% by day 360 (39.6% on the base vehicles alone; all fined vehicles lean toward the ACE years, when more cameras ran).

Context, not the SPEC measure: the dataset's own overview calls a vehicle a recidivist if it has "more than 2 violations within a given time period". The share of base vehicles with 3 or more fines within 365 days of F1 (F1 included) is 22.2%; with 3 or more distinct fine dates, 20.9%. Among all vehicles fined up to the cut, 42.8% were fined again on a later day.

### 1a. Warning notices in the count

Up to the cut, 534,003 of 4,136,873 issued records (12.9%) fall in a warning window (59 of them dated before the implementation date itself). The 2024 ACE-on-ABLE switch alone gives 132,791 double-parking and bus-stop records on the June-batch ABLE routes dated 2024-06-20 to 2024-08-18, before DOF's fine schedule took effect (167,499 with the September-batch ABLE routes). For 194,003 of the 1,108,752 base vehicles (17.5%) the first "fine" is a warning (ABLE era (F1 before 2024-06-20): 9.0%; ACE era (F1 from 2024-06-20): 20.7%).

| year | issued records | in a warning window | share |
|---|---:|---:|---:|
| 2019 | 7,561 | 5,437 | 71.9% |
| 2020 | 63,446 | 669 | 1.1% |
| 2021 | 50,909 | 0 | 0.0% |
| 2022 | 65,649 | 15,543 | 23.7% |
| 2023 | 198,509 | 18,638 | 9.4% |
| 2024 | 973,561 | 339,874 | 34.9% |
| 2025 | 1,568,647 | 81,012 | 5.2% |
| 2026 | 1,208,591 | 72,830 | 6.0% |

| programme covering the record | issued records | in a warning window |
|---|---:|---:|
| no dated programme | 5,199 | 0 |
| ABLE (bus lane, ABLE routes) | 837,630 | 40,698 |
| ACE on ABLE routes (double parking, bus stop) | 1,505,423 | 167,499 |
| ACE on ACE-only routes (all types) | 1,788,621 | 325,806 |

By route label and programme: `tables/warning_window_by_route_label.csv`; by year: `tables/warning_window_by_year.csv`.

### 1b. How much the definition moves the 12-month share

| variant | fined again within 12 months | base vehicles | note |
|---|---:|---:|---|
| As specified (the headline): every "VIOLATION ISSUED" record is a fine, warning-window notices included; repeat = a fine 1-365 days after F1's date; base F1 at least 365 days before the cut (2026-09-30) (`as_specified`) | 39.8% | 1,108,752 |  |
| Warning-window notices removed: only records dated on or after the covering programme's first-fine date count, for F1 and for the repeat (`warnings_removed`) | 38.3% | 1,002,003 | repeat_12m_no_warnings.overall; vehicles whose only notices were warnings leave the base |
| SPEC-literal base: F1 at least 365 days before the file's last record (2026-12-08), all fines, no cut (`spec_literal_base`) | 39.6% | 1,202,494 | follow-up years of the last cohorts end in months the file has not yet filled |
| A second fine on F1's own date counts as a repeat (`same_day_counted`) | 41.3% | 1,108,752 |  |
| Fines on the day after F1 do not count: repeat = a fine 2-365 days after F1's date (`next_day_dropped`) | 39.1% | 1,108,752 | counting as non-repeaters all vehicles whose first later fine came the next day, even if fined again later in the year, gives 38.0% |
| Warnings removed and next-day fines not counted (`warnings_removed_next_day_dropped`) | 37.6% | 1,002,003 |  |
| F1 = first notice, warning or fine; the repeat must be a fine outside any warning window (`first_notice_then_fine`) | 37.3% | 1,108,752 | same base as the headline |
| The repeat must be the same violation type as F1 (`same_type`) | 28.6% | 1,108,752 |  |
| The repeat must be on F1's route (`same_route`) | 21.5% | 1,108,752 | camera routes grew from 1 to about 100; most repeats are on another route |

The first 7 answer the same question with different handling of warnings, the base and the day boundary: they span 37.3% to 41.3%. The last 2 ask a narrower question (the same kind of offence, the same route). `tables/repeat_12m_variants.csv`.

### 1c. Vehicles fined in a calendar year, by fines that year (NYC DOT's definition)

| year | vehicles fined | once | exactly 2 | 3 or more | 2 or more | without warnings: vehicles | once | exactly 2 | 3 or more | DOT reported (once / 2 / 3+) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 2019 (2019-10-07..2019-12-31) | 5,823 | 86.1% | 8.4% | 5.5% | 13.9% | 1,784 | 89.7% | 6.7% | 3.5% |  |
| 2020 | 40,308 | 80.9% | 10.5% | 8.6% | 19.1% | 39,825 | 80.9% | 10.5% | 8.6% |  |
| 2021 | 40,054 | 86.1% | 9.2% | 4.6% | 13.9% | 40,054 | 86.1% | 9.2% | 4.6% |  |
| 2022 | 50,940 | 85.8% | 9.1% | 5.1% | 14.2% | 38,932 | 86.0% | 9.1% | 4.9% | 86% / 9% / 5% |
| 2023 | 132,537 | 78.5% | 12.9% | 8.6% | 21.5% | 124,153 | 79.6% | 12.6% | 7.8% | 80% / 12% / 8% |
| 2024 | 488,969 | 65.0% | 17.5% | 17.6% | 35.0% | 369,035 | 69.9% | 16.6% | 13.5% |  |
| 2025 | 768,266 | 62.2% | 18.5% | 19.3% | 37.8% | 746,451 | 63.0% | 18.4% | 18.6% |  |
| 2026 (2026-01-01..2026-09-30) | 622,757 | 65.4% | 17.7% | 16.9% | 34.6% | 599,596 | 66.2% | 17.6% | 16.2% |  |

Largest gap to DOT's published (whole-percent) split: 2022, 0.2 points as specified and 0.1 without warnings; 2023, 1.5 points as specified and 0.6 without warnings. DOT's report covers its bus-lane camera tickets and, per `docs/PRIOR-ART.md` item 4, may include fixed cameras; this file has bus-mounted cameras only. An MTA statement also gives 9% for vehicles with "more than one" violation, window not given; in whole calendar years the share with 2 or more fines here is 13.9% to 37.8%, never near it. Across whole years the share fined exactly twice runs from 9.1% to 18.5%, rising as cameras spread to about 100 routes and add double parking and bus stops. Part-years are marked with their dates. `tables/fines_by_calendar_year.csv`.

## 2. Fines per vehicle (all vehicles fined up to 2026-09-30)

| fines per vehicle | vehicles | share of vehicles | share of fines |
|---|---:|---:|---:|
| 1 | 893,150 | 55.4% | 21.6% |
| 2 | 296,237 | 18.4% | 14.3% |
| 3-4 | 228,918 | 14.2% | 18.6% |
| 5-9 | 139,098 | 8.6% | 21.2% |
| 10+ | 53,400 | 3.3% | 24.3% |

Vehicles with 2+ fines get 78.4% of all fines; with 5+, 45.5%. Top 1% of vehicles: 13.2% of fines; top 10%: 41.7%. Most fines on one vehicle: 724. These counts mix vehicles first fined in 2019 with vehicles first fined last month; `tables/fines_per_vehicle_by_year.csv` gives the same within each calendar year.

## 3. Is the hash stable?

Share of fined vehicles fined in more than one calendar year: 25.7%; counting every record with a hash, 27.5%. Year pairs: `tables/hash_year_pairs_fines.csv`; month by month: `tables/hash_monthly.csv`.

No sign of a re-salted hash. A re-salt would make nearly every fined vehicle look new in one month and cut the share fined in the previous 12 months to about zero. Over 2020-10..2026-09 the share "new" peaks at 85.2% (2022-12) and the share fined in the previous 12 months never falls below 11.5% (2022-12). The largest one-month rise in the share new is 10.4 points (2022-10); the largest one-month fall in the share seen before is 8.0 points (2022-10). Compare these months with the camera expansions, which bring in drivers who had never driven a camera route. The repeat measures therefore use one window, the whole file up to the cut.

## 4. Time to the second fine

Among the 440,839 base vehicles fined again within 12 months, the second fine (first fine on a later date) came after a median of 61 days (quartiles 15 and 163; 10th and 90th percentiles 5 and 268); 15.5% within a week and 36.6% within 30 days. Distribution: `tables/time_to_second_fine.csv`.

Monthly hazard of a second fine (30-day months since F1's date; at risk = not yet fined again and the whole month on or before the cut; all fined vehicles), `tables/hazard_second_fine.csv`:

| month since F1 | days | at risk | second fines | hazard | cumulative |
|---:|---|---:|---:|---:|---:|
| 0 | 1-30 | 1,562,780 | 225,394 | 14.42% | 14.4% |
| 1 | 31-60 | 1,295,284 | 82,346 | 6.36% | 19.9% |
| 2 | 61-90 | 1,174,973 | 54,962 | 4.68% | 23.6% |
| 3 | 91-120 | 1,082,712 | 41,638 | 3.85% | 26.5% |
| 4 | 121-150 | 1,009,140 | 32,568 | 3.23% | 28.9% |
| 5 | 151-180 | 968,655 | 28,178 | 2.91% | 31.0% |
| 6 | 181-210 | 913,188 | 24,607 | 2.69% | 32.8% |
| 7 | 211-240 | 857,518 | 20,930 | 2.44% | 34.5% |
| 8 | 241-270 | 812,148 | 18,045 | 2.22% | 35.9% |
| 9 | 271-300 | 768,407 | 15,936 | 2.07% | 37.3% |
| 10 | 301-330 | 727,273 | 14,298 | 1.97% | 38.5% |
| 11 | 331-360 | 687,260 | 12,619 | 1.84% | 39.6% |
| 12 | 361-390 | 648,034 | 11,091 | 1.71% | 40.7% |
| 13 | 391-420 | 611,686 | 9,778 | 1.60% | 41.6% |
| 14 | 421-450 | 575,562 | 8,695 | 1.51% | 42.5% |
| 15 | 451-480 | 538,338 | 7,799 | 1.45% | 43.3% |
| 16 | 481-510 | 501,033 | 6,867 | 1.37% | 44.1% |
| 17 | 511-540 | 466,424 | 6,254 | 1.34% | 44.9% |
| 18 | 541-570 | 431,847 | 5,552 | 1.29% | 45.6% |
| 19 | 571-600 | 401,599 | 5,116 | 1.27% | 46.3% |
| 20 | 601-630 | 370,222 | 4,535 | 1.22% | 46.9% |
| 21 | 631-660 | 334,901 | 4,015 | 1.20% | 47.6% |
| 22 | 661-690 | 299,829 | 3,388 | 1.13% | 48.1% |
| 23 | 691-720 | 262,032 | 2,770 | 1.06% | 48.7% |
| 24 | 721-750 | 231,574 | 2,352 | 1.02% | 49.2% |

## 5. Same-day duplicates

119,856 fined vehicles (7.4%) have 2 or more fines on the same calendar day at least once; 252,050 fines (6.1% of all fines) are a second or later fine on a vehicle's day. These are not repeats. Among base vehicles, 3.0% got 2+ fines on the day of their first fine.

## 6. Fines per 1,000 bus-miles by month since a route's camera start

Fines (all issued records, with or without a hash) by the record's route, divided by the route-month's mileage from `cudb-vcni` (`data/speeds_route_month.csv.gz`, summed over weekday and weekend and over Peak and Off-Peak). Camera start = month of the route's earliest implementation date in `data/treatment.csv`; ABLE-start and ACE-start routes are kept apart. 82 of 82 camera routes have mileage. `M14+` gets the mileage of `M14A+` and `M14D+`.

Route labels that are not simply a camera route (all in `tables/route_labels.csv`):

| label | fines | handling |
|---|---:|---|
| `Q10/Q80` | 12,644 | two routes: half to each |
| `(empty)` | 5,199 | no route label: left out of the per-mile rates |
| `BX28-BX38` | 4,867 | two routes: half to each |
| `BX6` | 247 | credited to camera route BX6+ |
| `B82` | 17 | credited to camera route B82+ |
| `Q44?+` | 3 | credited to camera route Q44+ |
| `BX12/BX22` | 1 | two routes: half to each (a half on a non-camera route is left out) |

Calendar months with few fines (2021-06, 2022-09, 2026-04; see "Data used") pull down every route that is running in them, so a dip at one month-since-start shared by routes that started together (for example the ACE routes of September 2024 in April 2026) comes from the file, not from drivers.

Route-months after 2026-09 are short (processing lag); the curve is given with them (`months_complete_only = False`) and without them (`True`, the one to read and the one below).

Median (interquartile range) across routes, all fine types:

| months since start | ABLE-start routes | n | ACE-start routes | n |
|---:|---|---:|---|---:|
| 0 | 2.2 (0.2-20.0) | 21 | 17.4 (6.4-46.7) | 54 |
| 1 | 17.0 (1.9-23.4) | 21 | 60.1 (22.9-122.8) | 51 |
| 2 | 11.7 (1.0-19.4) | 21 | 69.4 (24.6-111.7) | 47 |
| 3 | 10.7 (0.8-19.1) | 21 | 65.0 (29.4-131.4) | 43 |
| 4 | 6.9 (1.4-22.2) | 21 | 55.3 (27.1-101.4) | 42 |
| 5 | 6.9 (0.9-19.3) | 21 | 63.6 (18.9-109.4) | 39 |
| 6 | 6.5 (3.8-18.7) | 21 | 49.6 (21.6-87.2) | 37 |
| 7 | 9.0 (2.8-20.0) | 21 | 42.6 (19.2-85.4) | 35 |
| 8 | 8.4 (1.6-15.9) | 21 | 45.6 (21.1-99.7) | 33 |
| 9 | 9.4 (2.4-16.3) | 21 | 52.7 (23.4-88.8) | 33 |
| 10 | 12.9 (1.8-31.9) | 21 | 51.4 (26.0-85.2) | 30 |
| 11 | 14.1 (3.3-33.0) | 21 | 40.0 (13.8-78.0) | 26 |
| 12 | 14.0 (5.4-37.9) | 21 | 46.9 (20.2-116.8) | 22 |
| 13 | 16.4 (9.5-53.0) | 21 | 37.9 (20.1-105.6) | 18 |
| 14 | 14.3 (8.6-44.7) | 21 | 37.3 (19.9-108.1) | 18 |
| 15 | 13.9 (7.8-41.2) | 21 | 45.2 (22.0-98.4) | 18 |
| 16 | 16.2 (6.3-49.4) | 21 | 52.9 (27.7-121.1) | 18 |
| 17 | 14.1 (5.9-46.3) | 21 | 70.5 (34.9-145.7) | 13 |
| 18 | 28.2 (7.7-36.2) | 21 | 42.2 (21.5-100.9) | 13 |
| 19 | 26.3 (7.6-49.1) | 21 | 8.5 (5.6-18.9) | 13 |
| 20 | 18.7 (7.9-46.9) | 21 | 43.8 (28.5-105.8) | 13 |
| 21 | 26.8 (9.4-58.0) | 21 | 50.8 (27.0-104.7) | 13 |
| 22 | 34.3 (11.1-97.0) | 21 | 43.9 (30.1-107.4) | 13 |
| 23 | 35.9 (12.7-86.9) | 21 | 47.8 (25.3-98.6) | 13 |
| 24 | 39.9 (15.2-82.2) | 21 | 51.6 (28.7-87.0) | 13 |
| 25 | 41.2 (11.8-85.4) | 21 |  | 0 |
| 26 | 37.0 (8.6-71.3) | 21 |  | 0 |
| 27 | 32.3 (9.3-72.8) | 21 |  | 0 |
| 28 | 35.7 (11.5-67.6) | 21 |  | 0 |
| 29 | 34.5 (10.2-76.6) | 21 |  | 0 |
| 30 | 31.8 (8.9-71.7) | 21 |  | 0 |
| 31 | 30.1 (5.3-58.5) | 21 |  | 0 |
| 32 | 36.6 (13.1-65.4) | 21 |  | 0 |
| 33 | 27.0 (7.8-65.0) | 21 |  | 0 |
| 34 | 25.2 (9.4-50.1) | 21 |  | 0 |
| 35 | 20.9 (9.5-44.0) | 20 |  | 0 |
| 36 | 31.3 (11.1-51.1) | 20 |  | 0 |

By type: `tables/fines_per_1000_miles_by_months_since_start.csv`; every route-month: `tables/fines_per_1000_miles_route_month.csv`. ABLE routes fine only bus-lane blocking until ACE adds double parking and bus stops on them from 2024-06-20, so their later months mix programmes.

## Caveats

- **Hashed ids.** A hash stands for a licence plate, not a car or a driver. A car that changes plates looks like a new vehicle; a hash of the plate number alone would merge cars from different states with the same number (the overview does not say whether the state is hashed with the plate). Neither can be checked.
- **Only fines count.** Exempt, technical-issue and info-missing records are excluded, so a vehicle caught twice but fined once is not a repeat, and vehicles that cannot be identified (ghost or temporary plates) are never in the base at all.
- **Caught again, not offended again.** The measure is being fined again by a bus camera. Camera coverage grew from 1 route in 2019 to about 100 in 2026, so a driver's chance of being caught again grew too; the ACE-era share is not directly comparable with the ABLE-era share.
- **Right-censoring** is handled by the 365-day base rule, with the file cut at 2026-09-30 because the newest months are not yet processed (see "Change from SPEC wording").
- **Left edge.** The file starts 2019-10-07, the first ABLE day, so F1 is the first camera fine on record.
- **The 9%.** NYC DOT's 2024 report (opened, `docs/PRIOR-ART.md`) defines its 9% as the share of vehicles ticketed in calendar 2022 that got exactly two tickets that year; section 1c reproduces it. The MTA's own 9% ("more than one") was not seen at source and its window is unknown. Neither is comparable with the 12-month share.
- **Warning notices** cannot be read from the file; they are dated by the 60-day rule, which outside sources date for several batches (`docs/DATES.md`) while the others are derived from it (SPEC.md "Changes after freeze" item 3). A warning period that ran longer or shorter on some route would move records between the two versions.
