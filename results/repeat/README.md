# Repeat offending in the bus-camera violation file (SPEC.md section 14)

Generated 2026-12-15T16:18:31Z by `PYTHONPATH=src python3 -m nbc.repeat compute` from data.ny.gov `kh8p-hcbm`. Every number here is "seen on the data"; the code that makes them is fixture-proven (`tests/test_repeat.py`). All numbers are in `summary.json`; tables are in `tables/`.

## The answer in one paragraph

Of the 214,999 vehicles whose first fine came at least a year before 2024-09-30 (the end of the last complete month), **23.7%** (95% interval 23.6% to 23.9%) were fined again on a later day within 365 days. That is above the MTA's quoted 9%, whose definition and source this project has not seen, so the two may not measure the same thing. With no time limit, 32.4% of the same vehicles were fined again at some point. 29.1% of all fined vehicles have 2 or more fines, and they hold 59.8% of all fines; the top 1% of vehicles (4,608 vehicles, 10+ fines each) hold 12.1%. The hash looks stable over the whole file (no re-salt found).

## Data used

- 1,269,595 records (7,597,185 by the aggregate count), first record 2019-10-07 07:06:54, last record 2024-09-30 23:58:47; 60 of 87 months pulled complete; missing: 2024-10, 2024-11, 2024-12, 2025-01, 2025-02, 2025-03, 2025-04, 2025-05, 2025-06, 2025-07, 2025-08, 2025-09, 2025-10, 2025-11, 2025-12, 2026-01, 2026-02, 2026-03, 2026-04, 2026-05, 2026-06, 2026-07, 2026-08, 2026-09, 2026-10, 2026-11, 2026-12.
- 813,022 fines (status "VIOLATION ISSUED"); 0 of them have no vehicle hash and are left out of the vehicle measures; 0 fall after the cut (2024-09-30) and are not used. 460,784 distinct vehicles fined up to the cut.
- Columns pulled: vehicle_id, first_occurrence, violation_type, violation_status, and a fifth, bus_route_id. SPEC.md section 2 names four columns; the route was added because the fines per 1,000 bus-miles (the last item of section 14) need each fine's route. It changes no repeat measure.
- Records enter the file only once processed, so the newest months are short. By issued fines per month the last complete month is **2024-09** (by all records: 2026-09); `tables/records_by_month.csv`, `tables/records_by_month_and_status.csv`, `tables/records_by_week_last_200_days.csv`.
- **Short month inside the cut: 2021-06** has 1,799 fines against a running median of 4,307. It is kept (the file gives no reason); vehicles whose 12 months include it had less chance of a recorded repeat. See `tables/records_by_month_and_status.csv`.
- **Short month inside the cut: 2022-09** has 2,691 fines against a running median of 6,265. It is kept (the file gives no reason); vehicles whose 12 months include it had less chance of a recorded repeat. See `tables/records_by_month_and_status.csv`.

## Definitions

- **Fine**: a record with status "VIOLATION ISSUED". Exempt (bus, emergency, commercial under 20 minutes, other), technical-issue and driver/vehicle-info-missing records are not fines and are ignored.
- **F1**: a vehicle's first fine in the file. Its calendar date is the date part of first_occurrence, which the file gives in New York local time.
- **Repeat within 12 months**: another fine on a later calendar date, 1 to 365 days after F1's date. A second fine on F1's own date does not count; a fine on day 366 does not count.
- **Base**: vehicles whose F1 date is at least 365 days before 2024-09-30, i.e. F1 on or before 2023-10-01, so every base vehicle's full year lies inside complete months (the right-censoring rule). Fines after the cut are not used anywhere in sections 1-5.
- **ABLE era**: F1 before 2024-06-20 (bus-lane cameras on 21 routes); **ACE era**: F1 from 2024-06-20.

### Change from SPEC wording

SPEC.md section 14 sets the base by "the file's last record" (2024-09-30). Taken literally that is unworkable here: the file's last months are not yet processed, so base vehicles with F1 up to 2023-10-01 would have follow-up years ending in near-empty months. The base and follow-up are cut at the end of the last complete month instead (on the manager's instruction of 2026-12-15). The literal version gives 23.7% of 214,999 (23.6% to 23.9%), against 23.7% of 214,999 with the cut (`tables/repeat_12m_spec_literal_last_record.csv`).

## 1. Fined again within 12 months

| group | base vehicles | fined again within 12 months | 95% interval | fined again ever (to the cut) |
|---|---:|---:|---:|---:|
| first fine type: bus_lane | 214,999 | 23.7% | 23.6% to 23.9% | 32.4% |
| f1 year: 2019 | 5,823 | 28.7% | 27.6% to 29.9% | 40.6% |
| f1 year: 2020 | 38,985 | 21.9% | 21.5% to 22.3% | 31.8% |
| f1 year: 2021 | 35,686 | 15.8% | 15.4% to 16.1% | 26.4% |
| f1 year: 2022 | 45,179 | 23.0% | 22.6% to 23.4% | 32.1% |
| f1 year: 2023 | 89,326 | 27.8% | 27.5% to 28.1% | 34.7% |
| era: ABLE era (F1 before 2024-06-20) | 214,999 | 23.7% | 23.6% to 23.9% | 32.4% |
| **all** | **214,999** | **23.7%** | 23.6% to 23.9% | 32.4% |

Counting a second fine on the same day as a repeat would give 24.0%. The hazard table (section 4), which uses every fined vehicle, gives a cumulative 28.6% by day 360 (23.6% on the base vehicles alone; all fined vehicles lean toward the ACE years, when more cameras ran).

Context, not the SPEC measure: the dataset's own overview calls a vehicle a recidivist if it has "more than 2 violations within a given time period". The share of base vehicles with 3 or more fines within 365 days of F1 (F1 included) is 9.9%; with 3 or more distinct fine dates, 9.7%. Among all vehicles fined up to the cut, 28.0% were fined again on a later day.

## 2. Fines per vehicle (all vehicles fined up to 2024-09-30)

| fines per vehicle | vehicles | share of vehicles | share of fines |
|---|---:|---:|---:|
| 1 | 326,482 | 70.9% | 40.2% |
| 2 | 72,772 | 15.8% | 17.9% |
| 3-4 | 39,422 | 8.6% | 16.1% |
| 5-9 | 16,580 | 3.6% | 12.6% |
| 10+ | 5,528 | 1.2% | 13.3% |

Vehicles with 2+ fines get 59.8% of all fines; with 5+, 25.9%. Top 1% of vehicles: 12.1% of fines; top 10%: 36.2%. Most fines on one vehicle: 352. These counts mix vehicles first fined in 2019 with vehicles first fined last month; `tables/fines_per_vehicle_by_year.csv` gives the same within each calendar year.

## 3. Is the hash stable?

Share of fined vehicles fined in more than one calendar year: 11.4%; counting every record with a hash, 13.5%. Year pairs: `tables/hash_year_pairs_fines.csv`; month by month: `tables/hash_monthly.csv`.

No sign of a re-salted hash. A re-salt would make nearly every fined vehicle look new in one month and cut the share fined in the previous 12 months to about zero. Over 2020-10..2024-09 the share "new" peaks at 85.2% (2022-12) and the share fined in the previous 12 months never falls below 11.5% (2022-12). The largest one-month rise in the share new is 10.4 points (2022-10); the largest one-month fall in the share seen before is 8.0 points (2022-10). Compare these months with the camera expansions, which bring in drivers who had never driven a camera route. The repeat measures therefore use one window, the whole file up to the cut.

## 4. Time to the second fine

Among the 51,030 base vehicles fined again within 12 months, the second fine (first fine on a later date) came after a median of 54 days (quartiles 13 and 170; 10th and 90th percentiles 4 and 282); 18.6% within a week and 40.0% within 30 days. Distribution: `tables/time_to_second_fine.csv`.

Monthly hazard of a second fine (30-day months since F1's date; at risk = not yet fined again and the whole month on or before the cut; all fined vehicles), `tables/hazard_second_fine.csv`:

| month since F1 | days | at risk | second fines | hazard | cumulative |
|---:|---|---:|---:|---:|---:|
| 0 | 1-30 | 405,300 | 47,965 | 11.83% | 11.8% |
| 1 | 31-60 | 320,472 | 13,372 | 4.17% | 15.5% |
| 2 | 61-90 | 278,745 | 7,532 | 2.70% | 17.8% |
| 3 | 91-120 | 255,260 | 5,559 | 2.18% | 19.6% |
| 4 | 121-150 | 242,911 | 4,580 | 1.89% | 21.1% |
| 5 | 151-180 | 230,036 | 4,007 | 1.74% | 22.5% |
| 6 | 181-210 | 218,186 | 3,640 | 1.67% | 23.8% |
| 7 | 211-240 | 207,098 | 3,175 | 1.53% | 24.9% |
| 8 | 241-270 | 195,650 | 2,675 | 1.37% | 26.0% |
| 9 | 271-300 | 183,952 | 2,286 | 1.24% | 26.9% |
| 10 | 301-330 | 174,886 | 2,101 | 1.20% | 27.8% |
| 11 | 331-360 | 167,211 | 1,860 | 1.11% | 28.6% |
| 12 | 361-390 | 158,726 | 1,678 | 1.06% | 29.3% |
| 13 | 391-420 | 150,406 | 1,448 | 0.96% | 30.0% |
| 14 | 421-450 | 142,984 | 1,258 | 0.88% | 30.6% |
| 15 | 451-480 | 135,986 | 1,205 | 0.89% | 31.2% |
| 16 | 481-510 | 129,631 | 1,181 | 0.91% | 31.9% |
| 17 | 511-540 | 123,249 | 1,185 | 0.96% | 32.5% |
| 18 | 541-570 | 115,422 | 996 | 0.86% | 33.1% |
| 19 | 571-600 | 106,267 | 850 | 0.80% | 33.6% |
| 20 | 601-630 | 97,428 | 650 | 0.67% | 34.1% |
| 21 | 631-660 | 89,014 | 521 | 0.59% | 34.5% |
| 22 | 661-690 | 84,159 | 430 | 0.51% | 34.8% |
| 23 | 691-720 | 80,114 | 365 | 0.46% | 35.1% |
| 24 | 721-750 | 77,994 | 371 | 0.48% | 35.4% |

## 5. Same-day duplicates

16,586 fined vehicles (3.6%) have 2 or more fines on the same calendar day at least once; 38,823 fines (4.8% of all fines) are a second or later fine on a vehicle's day. These are not repeats. Among base vehicles, 0.5% got 2+ fines on the day of their first fine.

## 6. Fines per 1,000 bus-miles by month since a route's camera start

Fines (all issued records, with or without a hash) by the record's route, divided by the route-month's mileage from `cudb-vcni` (`data/speeds_route_month.csv.gz`, summed over weekday and weekend and over Peak and Off-Peak). Camera start = month of the route's earliest implementation date in `data/treatment.csv`; ABLE-start and ACE-start routes are kept apart. 82 of 82 camera routes have mileage. `M14+` gets the mileage of `M14A+` and `M14D+`.

Route labels that are not simply a camera route (all in `tables/route_labels.csv`):

| label | fines | handling |
|---|---:|---|
| `(empty)` | 5,199 | no route label: left out of the per-mile rates |

Route-months after 2024-09 are short (processing lag); the curve is given with them (`months_complete_only = False`) and without them (`True`, the one to read and the one below).

Median (interquartile range) across routes, all fine types:

| months since start | ABLE-start routes | n | ACE-start routes | n |
|---:|---|---:|---|---:|
| 0 | 2.2 (0.2-20.0) | 21 | 18.3 (4.8-78.7) | 13 |
| 1 | 17.0 (1.9-23.4) | 21 |  | 0 |
| 2 | 11.7 (1.0-19.4) | 21 |  | 0 |
| 3 | 10.7 (0.8-19.1) | 21 |  | 0 |
| 4 | 6.9 (1.4-22.2) | 21 |  | 0 |
| 5 | 6.9 (0.9-19.3) | 21 |  | 0 |
| 6 | 6.5 (3.8-18.7) | 21 |  | 0 |
| 7 | 9.0 (2.8-20.0) | 21 |  | 0 |
| 8 | 8.4 (1.6-15.9) | 21 |  | 0 |
| 9 | 9.4 (2.4-16.3) | 21 |  | 0 |
| 10 | 12.9 (1.8-31.9) | 21 |  | 0 |
| 11 | 13.5 (2.9-24.7) | 20 |  | 0 |
| 12 | 12.6 (4.5-34.6) | 20 |  | 0 |
| 13 | 16.0 (6.9-35.5) | 19 |  | 0 |
| 14 | 11.8 (6.1-28.6) | 19 |  | 0 |
| 15 | 10.2 (3.8-25.3) | 18 |  | 0 |
| 16 | 9.3 (4.5-25.4) | 17 |  | 0 |
| 17 | 10.4 (2.1-19.1) | 16 |  | 0 |
| 18 | 10.8 (5.3-28.8) | 16 |  | 0 |
| 19 | 9.1 (2.7-37.6) | 16 |  | 0 |
| 20 | 11.0 (4.0-27.4) | 16 |  | 0 |
| 21 | 19.5 (6.9-50.1) | 16 |  | 0 |
| 22 | 27.3 (5.4-63.0) | 13 |  | 0 |
| 23 | 10.4 (4.1-14.9) | 9 |  | 0 |
| 24 | 9.9 (2.4-15.9) | 7 |  | 0 |
| 25 | 7.7 (1.5-13.5) | 7 |  | 0 |
| 26 | 6.6 (2.1-9.7) | 7 |  | 0 |
| 27 | 2.8 (2.2-7.4) | 7 |  | 0 |
| 28 | 5.9 (2.0-17.4) | 7 |  | 0 |
| 29 | 3.5 (2.5-13.7) | 7 |  | 0 |
| 30 | 4.6 (1.5-6.8) | 7 |  | 0 |
| 31 | 2.5 (0.9-7.6) | 7 |  | 0 |
| 32 | 9.5 (2.1-13.2) | 7 |  | 0 |
| 33 | 5.9 (1.5-16.8) | 7 |  | 0 |
| 34 | 4.1 (1.3-14.7) | 7 |  | 0 |
| 35 | 7.1 (1.4-12.7) | 7 |  | 0 |
| 36 | 7.9 (1.5-15.1) | 7 |  | 0 |

By type: `tables/fines_per_1000_miles_by_months_since_start.csv`; every route-month: `tables/fines_per_1000_miles_route_month.csv`. ABLE routes fine only bus-lane blocking until ACE adds double parking and bus stops on them from 2024-06-20, so their later months mix programmes.

## Caveats

- **Hashed ids.** A hash stands for a licence plate, not a car or a driver. A car that changes plates looks like a new vehicle; a hash of the plate number alone would merge cars from different states with the same number (the overview does not say whether the state is hashed with the plate). Neither can be checked.
- **Only fines count.** Exempt, technical-issue and info-missing records are excluded, so a vehicle caught twice but fined once is not a repeat, and vehicles that cannot be identified (ghost or temporary plates) are never in the base at all.
- **Caught again, not offended again.** The measure is being fined again by a bus camera. Camera coverage grew from 1 route in 2019 to about 100 in 2026, so a driver's chance of being caught again grew too; the ACE-era share is not directly comparable with the ABLE-era share.
- **Right-censoring** is handled by the 365-day base rule, with the file cut at 2024-09-30 because the newest months are not yet processed (see "Change from SPEC wording").
- **Left edge.** The file starts 2019-10-07, the first ABLE day, so F1 is the first camera fine on record.
- **The MTA's 9%** is quoted in BRIEF.md from search summaries; its source, definition (window, base, whether same-day fines count) and date were not seen by this project. It was not verified at source.
