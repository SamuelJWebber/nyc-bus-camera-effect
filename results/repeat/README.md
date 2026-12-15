# Repeat offending in the bus-camera violation file (SPEC.md section 14)

Generated 2026-12-15T16:50:52Z by `PYTHONPATH=src python3 -m nbc.repeat compute` from data.ny.gov `kh8p-hcbm`. Every number here is "seen on the data"; the code that makes them is fixture-proven (`tests/test_repeat.py`). All numbers are in `summary.json`; tables are in `tables/`.

## The answer in one paragraph

Of the 1,108,752 vehicles whose first fine came at least a year before 2026-09-30 (the end of the last complete month), **39.8%** (95% interval 39.7% to 39.9%) were fined again on a later day within 365 days. That is above the MTA's quoted 9%, whose definition and source this project has not seen, so the two may not measure the same thing. By era of the first fine: ABLE era 28.9% (304,409 vehicles), ACE era 43.9% (804,343 vehicles). With no time limit, 49.3% of the same vehicles were fined again at some point. 44.6% of all fined vehicles have 2 or more fines, and they hold 78.4% of all fines; the top 1% of vehicles (16,109 vehicles, 17+ fines each) hold 13.2%. The hash looks stable over the whole file (no re-salt found).

## Data used

- 7,597,185 records (7,597,185 by the aggregate count), first record 2019-10-07 07:06:54, last record 2026-12-08 07:17:07; 87 of 87 months pulled complete; none missing.
- 4,143,278 fines (status "VIOLATION ISSUED"); 0 of them have no vehicle hash and are left out of the vehicle measures; 6,405 fall after the cut (2026-09-30) and are not used. 1,610,803 distinct vehicles fined up to the cut.
- Columns pulled: vehicle_id, first_occurrence, violation_type, violation_status, and a fifth, bus_route_id. SPEC.md section 2 names four columns; the route was added because the fines per 1,000 bus-miles (the last item of section 14) need each fine's route. It changes no repeat measure.
- Records enter the file only once processed, so the newest months are short. By issued fines per month the last complete month is **2026-09** (by all records: 2026-09); `tables/records_by_month.csv`, `tables/records_by_month_and_status.csv`, `tables/records_by_week_last_200_days.csv`.
- **Short month inside the cut: 2021-06** has 1,799 fines against a running median of 4,307 (3,526 records, 17.7% of them "TECHNICAL ISSUE/OTHER" against 10.0% in the median month); 12 days between 2021-06-04 and 2021-06-27 have under a quarter of the usual 173 fines a day. It is kept; vehicles whose 12 months include it had less chance of a recorded repeat (`tables/short_months_daily.csv`, `tables/records_by_month_and_status.csv`, `tables/repeat_12m_by_f1_month.csv`).
- **Short month inside the cut: 2022-09** has 2,691 fines against a running median of 6,265 (5,786 records, 14.0% of them "TECHNICAL ISSUE/OTHER" against 10.0% in the median month); 9 days between 2022-09-03 and 2022-09-25 have under a quarter of the usual 122 fines a day. It is kept; vehicles whose 12 months include it had less chance of a recorded repeat (`tables/short_months_daily.csv`, `tables/records_by_month_and_status.csv`, `tables/repeat_12m_by_f1_month.csv`).
- **Short month inside the cut: 2026-04** has 29,941 fines against a running median of 136,188 (280,521 records, 58.4% of them "TECHNICAL ISSUE/OTHER" against 10.0% in the median month); 21 days between 2026-04-04 and 2026-04-24 have under a quarter of the usual 4,488 fines a day. It is kept; vehicles whose 12 months include it had less chance of a recorded repeat (`tables/short_months_daily.csv`, `tables/records_by_month_and_status.csv`, `tables/repeat_12m_by_f1_month.csv`).

## Definitions

- **Fine**: a record with status "VIOLATION ISSUED". Exempt (bus, emergency, commercial under 20 minutes, other), technical-issue and driver/vehicle-info-missing records are not fines and are ignored.
- **F1**: a vehicle's first fine in the file. Its calendar date is the date part of first_occurrence, which the file gives in New York local time.
- **Repeat within 12 months**: another fine on a later calendar date, 1 to 365 days after F1's date. A second fine on F1's own date does not count; a fine on day 366 does not count.
- **Base**: vehicles whose F1 date is at least 365 days before 2026-09-30, i.e. F1 on or before 2025-09-30, so every base vehicle's full year lies inside complete months (the right-censoring rule). Fines after the cut are not used anywhere in sections 1-5.
- **ABLE era**: F1 before 2024-06-20 (bus-lane cameras on 21 routes); **ACE era**: F1 from 2024-06-20.

### Change from SPEC wording

SPEC.md section 14 sets the base by "the file's last record" (2026-12-08). Taken literally that is unworkable here: the file's last months are not yet processed, so base vehicles with F1 up to 2025-12-08 would have follow-up years ending in near-empty months. The base and follow-up are cut at the end of the last complete month instead (on the manager's instruction of 2026-12-15). The literal version gives 39.6% of 1,202,494 (39.5% to 39.7%), against 39.8% of 1,108,752 with the cut (`tables/repeat_12m_spec_literal_last_record.csv`).

## 1. Fined again within 12 months

| group | base vehicles | fined again within 12 months | 95% interval | fined again ever (to the cut) |
|---|---:|---:|---:|---:|
| first fine type: bus_lane | 427,140 | 33.4% | 33.3% to 33.5% | 49.4% |
| first fine type: bus_stop | 372,487 | 40.4% | 40.3% to 40.6% | 45.9% |
| first fine type: double_parked | 309,125 | 47.8% | 47.6% to 47.9% | 53.4% |
| f1 year: 2019 | 5,823 | 28.7% | 27.6% to 29.9% | 47.4% |
| f1 year: 2020 | 38,985 | 21.9% | 21.5% to 22.3% | 40.1% |
| f1 year: 2021 | 35,686 | 15.8% | 15.4% to 16.1% | 37.9% |
| f1 year: 2022 | 45,179 | 23.0% | 22.6% to 23.4% | 46.5% |
| f1 year: 2023 | 119,997 | 30.2% | 29.9% to 30.5% | 52.6% |
| f1 year: 2024 | 434,642 | 48.9% | 48.7% to 49.0% | 56.8% |
| f1 year: 2025 | 428,440 | 38.7% | 38.6% to 38.9% | 43.0% |
| era: ABLE era (F1 before 2024-06-20) | 304,409 | 28.9% | 28.7% to 29.1% | 48.8% |
| era: ACE era (F1 from 2024-06-20) | 804,343 | 43.9% | 43.8% to 44.0% | 49.5% |
| **all** | **1,108,752** | **39.8%** | 39.7% to 39.9% | 49.3% |

F1 year 2019 covers 7 October to 31 December only; F1 year 2025 covers F1 up to 2025-09-30 (the base rule); by F1 month: `tables/repeat_12m_by_f1_month.csv`. By the route of the first fine (routes with 500+ base vehicles): `tables/repeat_12m_by_first_route.csv`.

Counting a second fine on the same day as a repeat would give 41.3%. The hazard table (section 4), which uses every fined vehicle, gives a cumulative 39.6% by day 360 (39.6% on the base vehicles alone; all fined vehicles lean toward the ACE years, when more cameras ran).

Context, not the SPEC measure: the dataset's own overview calls a vehicle a recidivist if it has "more than 2 violations within a given time period". The share of base vehicles with 3 or more fines within 365 days of F1 (F1 included) is 22.2%; with 3 or more distinct fine dates, 20.9%. Among all vehicles fined up to the cut, 42.8% were fined again on a later day.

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
- **The MTA's 9%** is quoted in BRIEF.md from search summaries; its source, definition (window, base, whether same-day fines count) and date were not seen by this project. It was not verified at source.
