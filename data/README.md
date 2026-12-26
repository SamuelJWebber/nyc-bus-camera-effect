# data/

Tidied pulls from data.ny.gov (the Socrata SODA API) for nyc-bus-camera-effect. These are pulls and
coverage checks only. Nothing here compares speeds before and after cameras, or camera routes
against other routes.

- Code: `src/nbc/fetch.py`. CLI: `PYTHONPATH=src python3 -m nbc.fetch <target>`, where target is
  `metadata`, `treatment`, `speeds`, `hourly`, `violations`, `segments`, `catalog` or `all`.
  Tests: `tests/test_fetch.py` (fixtures in `tests/fixtures/fetch/`, no network).
- Request rules the code enforces: it only contacts `https://data.ny.gov/`, sends the User-Agent
  `nyc-bus-cameras research`, uses no app token, waits 0.5 s between requests, and requests one
  month (or one aggregate) at a time. If data.ny.gov answers 429 or 403, it writes
  `data/raw/BLOCKED.txt`, appends a `## BLOCKED` note to this file and refuses all further requests.
- Resumable: raw month, window and segment files go under `data/raw/<id>/` (gitignored), and a month
  already on disk is skipped. Exceptions: a cudb-vcni or r6db-kkzj month whose source row count has
  changed is pulled again, the newest violations month is always pulled again, and so is any
  violations daily window that ends less than 3 days before today.
- `data/manifest.json` records the source id, exact query pattern, UTC pull time and row count of
  every output file. The code writes it.
- `data/external/` belongs to another worker and is not described here.

**429/403 status: none.** All pulls for the main result ran on 2026-12-15 between 15:59 and 16:14 UTC. The pulls
for the checks added later ran the same day, after the freeze: bus lanes 16:56, Queens 16:59 to 17:05 (both described
below), and the stretch queries (`results/stretches/README.md`). There was one
transient `ProxyError` from the local egress proxy during the violations daily windows. It was
retried once and succeeded. No HTTP error came from data.ny.gov.

## 1. The six datasets and what their columns mean

The full metadata is in `metadata/<id>.json`: column names, types and descriptions, the dataset
description, custom fields, and created, updated and published dates (epoch and `_utc`). Sample values
of `vehicle_id` (hashed licence plates) and `violation_id` are left out, and `fetch.py` never saves them
(since 2026-12-23). The MTA's attached Overview and Data Dictionary PDFs are listed with links in
`metadata/DOCUMENTS.md`; their text was removed from this repository on 2026-12-23. Rows last updated (`rowsUpdatedAt`): all
2026-12-11 or 12-12, except 58t6-89vi (static, 2025-01-24).

### ki2b-sg5y: MTA Bus Automated Camera Enforced Routes: Beginning October 2019
- `route`, `program` (ABLE = Automated Bus Lane Enforcement, the 2019 pilot; ACE = Automated Camera
  Enforcement, its 2024 expansion and rebrand, which added double-parking and bus-stop
  violations), `implementation_date`.
- **What `implementation_date` means.** The data dictionary says only "The date that the program
  took effect". Neither the overview nor the dictionary mentions a warning period or the first fine.
  What the data show (a coverage check, not a result): for 82 of the 99 route-program rows that have
  violation records, the earliest record in kh8p-hcbm falls on exactly this date. ABLE rows were
  checked against bus-lane records, ACE rows against bus-stop and double-parked records. So the date
  is **when the cameras start producing records**. kh8p-hcbm has no warning status, so these data
  cannot say whether the date is the start of a warning period or of fines.
  `violations_route_daily_start.csv.gz` is there for that check. The 17 exceptions are listed
  under `violation_days_first_last.csv` in section 2.
- 102 rows: 21 ABLE (2019-10-07 to 2023-11-08) and 81 ACE (2024-06-20 to 2026-12-07). **All 21 ABLE
  routes appear again under ACE**, dated 2024-06-20, 2024-09-16 or 2024-09-30.

### cudb-vcni: MTA Bus Speeds: Beginning 2015
- `month` (first of month), `borough` (one borough per route, assigned from the route letters),
  `day_type`, `trip_type` (EXP, LCL/LTD, SBS), `route_id` (SBS routes carry "+": `BX12+` is SBS,
  `BX12` is the local), `period`, `total_operating_time` (hours), `total_mileage` (miles),
  `average_speed` (mph, = mileage / time).
- **day_type: 1 = weekday, 2 = weekend.** This is stated in both the column description and the
  data dictionary.
- **Peak / Off-Peak.** The overview says: "Peak period is defined as 7 AM to 9 AM and 4 PM to 7 PM."
  Off-peak is not defined; presumably it is the other hours. Weekend rows (day_type 2) also carry
  Peak and Off-Peak. The release note v1.2.3 (2026-12-10) reads "documentation correction about
  included hours", which is the latest change to that sentence.
- Speed is end-to-end along the route, from Bus Time GPS. Routes with few trips are combined, and
  some atypical routes are missing.
- **The metadata descriptions of `total_operating_time` and `total_mileage` are swapped.** The data
  are not: mileage divided by time gives `average_speed`. I recomputed it, and on single-row keys the
  largest difference is 5e-7.
- Despite the title, **no rows before 2019-01 exist**. On 2026-09-03 the MTA removed the pre-2019
  data while it recalculates those years with the 2025 method. The 2019+ data were rebuilt on
  2025-08-01 with a new method.
- The overview flags these known breaks: April 2020 has no express routes and May 2020 is missing
  many express routes (COVID processing). The Queens Bus Network Redesign phased in on 2025-06-29 and
  2025-08-31, with renamed and new routes; **Q48 reuses a name for a different route**. On
  2025-12-16, "SBS school trips incorrectly grouped under LCL/LTD" was fixed, but see the duplicates
  in section 3.

### r6db-kkzj: MTA Central Business District Bus Speeds: Beginning 2023
- `month`, `day_type` (Weekday or Weekend), `hour_of_day` (0-23, 0 = midnight), `time_period`,
  `route_type` (Local, Limited, SBS, Express, School, School Limited), `route_id`, `cbd_relation`,
  `sum_mileage` (miles), `sum_time` (hours), `average_road_speed`.
- **cbd_relation.** A segment is a pair of consecutive timepoints. It is labelled "CBD" if *either*
  timepoint lies inside the Central Business District, and "Non-CBD" if neither does. The CBD is the
  congestion-pricing Congestion Relief Zone: Manhattan at and below 60th St, excluding the FDR Drive,
  the West Side Highway / Route 9A, the Battery Park Underpass and the surface part of the Hugh L.
  Carey Tunnel. A CBD segment can therefore extend well outside the zone, especially on express
  routes.
- **time_period** is "Peak" or "Overnight" in the CBD Tolling Program's sense. On weekday rows it is
  determined by the hour: Peak = hours 5-20 (5 a.m. to 9 p.m.) and Overnight = hours 21-23 and 0-4.
- Data from 2025-01-01 to 2025-01-04 are left out of the aggregation, because tolling began on
  2025-01-05.
- The description mentions "the number of bus trips", but **the dataset has no trip-count
  column**.
- Same GPS segment method (BM2) as the segment-speed datasets. Speeds include dwell time.
- route_id uses the same "+" convention for SBS as cudb-vcni. Every r6db-kkzj route_id is also in
  cudb-vcni.

### 58t6-89vi (2023-2024, static) and kufs-yh3x (2025 onward): MTA Bus Route Segment Speeds
- `year`, `month` (numbers), `timestamp` (year-month plus hour), `day_of_week`, `hour_of_day`,
  `route_id`, `direction` (N/S/E/W), `borough` (includes "Other"), `route_type`, `stop_order` (the
  stop sequence of the first timepoint of the pair), `timepoint_stop_id/name/latitude/longitude`,
  `next_timepoint_stop_id/name/latitude/longitude`, `road_distance` (miles), `average_travel_time`
  (minutes), `average_road_speed` (mph), **`bus_trip_count`** (the trip count column exists), plus
  two Socrata-generated georeference points.
- 11.66 M rows (58t6-89vi) and 11.17 M rows (kufs-yh3x). Timepoints can change from one schedule to
  the next. **One segment can have several road distances**, where a route-direction has more than
  one path between two timepoints (the MTA's example is the S51). GTFS typos occasionally mislabel
  stops (for example northbound M101, 2025-01). Some stop names and coordinates are null.

### kh8p-hcbm: MTA Bus Automated Camera Enforcement Violations: Beginning October 2019
- `violation_id`, `vehicle_id` (SHA-256 of the plate), `first_occurrence` (the first bus's capture),
  `last_occurrence` (the second bus's capture), `violation_status`, `violation_type` (MOBILE BUS
  LANE, MOBILE DOUBLE PARKED, MOBILE BUS STOP), `bus_route_id`, `violation_latitude/longitude` (taken
  from the second bus), `stop_id`, `stop_name`, `bus_stop_latitude/longitude` (nearest previous stop,
  mapped in 4 stages).
- Statuses: VIOLATION ISSUED (a Notice of Liability was sent), DRIVER/VEHICLE INFO MISSING (valid
  but not issuable, for example ghost or temporary plates), EXEMPT - BUS/PARATRANSIT, EXEMPT -
  COMMERCIAL UNDER 20 (commercial vehicles stopped under 20 min), EXEMPT - EMERGENCY VEHICLE, EXEMPT
  - OTHER, TECHNICAL ISSUE/OTHER (unreadable image and similar). False triggers are removed before
  publication, and **unprocessed occurrences are absent until they get a status**. There is no
  warning status. The MTA defines a recidivist as a vehicle with more than 2 violations in a period.
- Corridors that several routes share carry one route label, which is not necessarily the route the
  bus ran (see the overview's table). Examples: B25/B26 is labelled B25; M2/M4 is M2; Q43/Q44 SBS on
  Sutphin is Q44+; and **B35 bus-lane violations on Church Av are wrongly labelled S46**, which the
  MTA notes but does not correct.

## 2. Files

Unless noted, every file was pulled on 2026-12-15 (UTC) and keeps the source's route spellings.

| file | source | rows | coverage |
|---|---|---|---|
| `treatment.csv` | ki2b-sg5y | 103 (from 102) | 21 ABLE + 82 ACE, 2019-10-07 to 2026-12-07 |
| `speeds_route_month.csv.gz` | cudb-vcni | 114,520 (from 114,860) | 2019-01 to 2026-11, 95 months, 369 routes |
| `speeds_route_month_duplicates.csv` | cudb-vcni | 340 | the keys that were merged, with the source values |
| `hourly_route_month.csv.gz` | r6db-kkzj | 126,236 (from 402,659 weekday rows) | 2023-01 to 2026-11, 47 months, 336-352 routes a month |
| `route_cbd_share.csv` | r6db-kkzj | 336 | weekday 2024, all 12 months for every route |
| `violation_counts_route_month.csv` | kh8p-hcbm | 29,644 | 2019-10 to 2026-12 (to 12-08), 87 months, 7,597,185 records |
| `violation_days_first_last.csv` | kh8p-hcbm | 210 | 83 route labels (one of them null) x type |
| `violations_route_daily_start.csv.gz` | kh8p-hcbm | 135,142 | 99 route-program windows on 34 implementation dates |
| `route_segments.csv.gz` | 58t6-89vi, kufs-yh3x | 8,291 | 2023-10 (4,173 segments, 345 routes); 2025-10 (4,118, 355 routes) |
| `metadata/` | all six | 6 json + `DOCUMENTS.md` | metadata as of the pull; links to the MTA's 12 PDFs |
| `manifest.json` | — | — | machine-readable query, time and row count for each file |

### treatment.csv
- Query: `SELECT route, program, implementation_date ORDER BY implementation_date, route`, against
  `/resource/ki2b-sg5y.csv`, in one request. Pulled 16:00 UTC.
- Columns: `route` (split on "/", trimmed, upper-cased), `program`, `implementation_date`
  (YYYY-MM-DD), `raw_route` (as published).
- `SIM1/SIM1C` becomes 2 rows. No other route contains "/". No (route, program) pair is duplicated.
- Quirk: the camera table has **`M14+`**, but the speed files have **`M14A+` and `M14D+`** (from
  2019-06; before that `M14D` local). `M14+` matches nothing in cudb-vcni or r6db-kkzj, and it is
  the only treatment route that doesn't. All other treatment routes are spelled identically in the
  speed files.

### speeds_route_month.csv.gz
- Query (one request per month, so 95 requests):
  `SELECT month, borough, day_type, trip_type, route_id, period, total_operating_time, total_mileage, average_speed WHERE month = '<YYYY-MM-01T00:00:00>' ORDER BY route_id, day_type, period, trip_type, borough`.
  Each month's row count was checked against `SELECT month, count(*) GROUP BY month`. Pulled
  15:59-16:01 UTC.
- **Pull time in the manifest.** `manifest.json` dates this file 16:14:12 UTC, after the first results were committed (`c15366e`, 16:12:48); unpacked, its content is the same as in the 16:01:44 pull committed in `af0d95d`, before the freeze (same SHA-1, `d3c4faf39835eb4ac1b624130a6177c88285b41c`), so the data came before the results.
- Columns: `month` (YYYY-MM-01), `borough`, `day_type` ("1" = weekday, "2" = weekend), `route_id`,
  `period`, `trip_types` (trip types seen, joined by "|"), `total_operating_time`, `total_mileage`,
  `average_speed` (**recomputed** = total_mileage / total_operating_time), `n_source_rows`.
- **Duplicates.** 340 keys of (month, route_id, day_type, period) appeared under two trip_types. No
  key had more than 2 rows, and no key spanned two boroughs. They were merged by summing time and
  mileage. The full list is in `speeds_route_month_duplicates.csv`.
  - 312 keys are SBS routes with a small LCL/LTD part: Q44+ (97), B46+ (73), S79+ (72), B44+ (70),
    spread over 2019 to 2026. The LCL/LTD part is 0.03-1.7% of the key's mileage, median about 1%.
    This looks like the SBS school trips that the MTA's 2025-12-16 fix was meant to regroup (my
    reading; unverified).
  - 28 keys are express routes listed as both EXP and LCL/LTD: X27 and X28 in 2019-04 to 2019-06, X68
    in 2019-06, and QM63 in 2025-06 and 2025-07 (the QBNR start). Here the minority part is 4-48% of
    mileage.
- **Routes per month.** No month is missing from 2019-01 to 2026-11. Routes with any row: 330-337 a
  month in 2019-2024, except 2020-04 (326), 2020-05 (291) and 2021-07/08 (329); 345-355 from 2025-06
  (QBNR and the T-routes). Routes with weekday rows: usually 329-355, but **2020-04 has 179** (no
  express) and **2020-05 has 259** (many express missing).
- Coming and going: M14A+ and M14D+ start 2019-06, when M14D ends. SIM23 and SIM24 start 2022-01.
  BX25 and M125 start 2022-06. BX18A and BX18B replace BX18 from 2023-01. With QBNR, 19 routes start
  in 2025-06 (Q14, Q20, Q45, Q51, Q61, Q63, Q74, Q75, Q82, Q86, Q87, Q89, Q90, Q98, Q115, QM63, QM64,
  QM65, QM68) and Q80 in 2025-08. In 2025-06 Q15A, Q20A, Q20B, Q34, QM3, X63, X64 and X68 end, and in
  2025-08 Q21, SIM4X and SIM8X end. Temporary `T`-routes (T102, T113, T127, T321, T323, T354,
  T403, T426, T430, T464) and B102 run only a few months each in 2025-2026. These routes are in
  cudb-vcni but not in r6db-kkzj: B102, M14D, Q115, Q90, Q98, and all the T-routes.
- No `route_id = 'ALL'` rows exist, although the description mentions them.
- 208 route-months have a single key (one period only), and 48 have three.

### hourly_route_month.csv.gz
- Query (one request per month, so 47 requests):
  `SELECT month, day_type, hour_of_day, time_period, route_type, route_id, cbd_relation, sum_mileage, sum_time, average_road_speed WHERE month = '<YYYY-MM-01T00:00:00>' AND day_type = 'Weekday' ORDER BY route_id, cbd_relation, hour_of_day, route_type, time_period`.
  Each month's count was checked against `... WHERE day_type = 'Weekday' GROUP BY month`. Pulled
  16:02-16:04 UTC.
- **Weekday only.** Rows are collapsed per (month, route_id, cbd_relation, band), with `sum_mileage`
  and `sum_time` summed. The bands are: `h01_04` = hours 1-4 (1-5 a.m.), `h05_06` = 5-6, `h07_09` =
  7-9, `h10_15` = 10-15, `h16_18` = 16-18, `h19_20` = 19-20, `h21_00` = 21, 22, 23 and 0. Extra
  columns: `n_hours` (hours present in the band), `n_source_rows`, and `route_types` (summed over,
  joined by "|").
- Quirks: 114 routes carry more than one route_type during 2024 (Local plus School, or Limited plus
  Local). These are summed into one series per route and listed in `route_types`. Some bands are
  thin: express and part-time routes often have fewer than the band's full hours (see `n_hours`).
  2025-01 leaves out Jan 1-4.

### route_cbd_share.csv
- Computed from the same weekday month pulls (2024-01 to 2024-12, all hours) with no extra request.
  Columns: `route_id`, `mileage_cbd`, `mileage_total`, `cbd_share` (= CBD / total), `n_months`.
- 336 routes. 223 have share 0, 99 are in between, and 14 are 1.0 (Manhattan crosstown and
  local routes such as M8, M9, M23+, M34+ and B39). Remember that "CBD" means a segment with *either*
  end inside the zone.

### violation_counts_route_month.csv
- **One row** is one bus route label, one calendar month, one type of violation and one processing status: `n` is how
  many records of the source file fall there. 1,156 of the 29,644 rows count a single record.
- **Changed 2026-12-23.** Until then this table was `violations_route_month.csv` and had two more columns, the exact
  first and last time in each cell. In a cell of one that is the time of a single violation, which would pick out its
  record in the open source file. No code read the columns, so they are gone. The counts are the same.
  `docs/BREAKER-ROUND1.md` still uses the old name.
- Query (one request per calendar month of `first_occurrence`, so 87 requests):
  `SELECT bus_route_id, violation_type, violation_status, count(*) AS n, min(first_occurrence) AS first_occurrence_min, max(first_occurrence) AS first_occurrence_max WHERE first_occurrence >= '<month start>' AND first_occurrence < '<next month start>' GROUP BY bus_route_id, violation_type, violation_status ORDER BY bus_route_id, violation_type, violation_status`.
  Pulled 16:05-16:07 UTC.
- Columns: `bus_route_id`, `month`, `violation_type`, `violation_status`, `n`. A null shows as an empty string.
- Check: the counts sum to **7,597,185, equal to `SELECT count(*)`**.
- **The latest months are incomplete. Do not use 2026-10 onward as they stand.** VIOLATION ISSUED is
  157-172 k a month in 2026-06 to 2026-09, then **6,405 in 2026-10, 0 in 2026-11 and 0 in 2026-12**.
  All statuses together: about 290-310 k a month in 2026-07 to 2026-09, then 108 k in 2026-10, 71 k
  in 2026-11, and 10 k in 2026-12 (data end 2026-12-08). Records appear only once processed, and
  issued notices lag by 1-2 months or more.
- Null `bus_route_id`: 10,749 records, all MOBILE BUS LANE, 2019-10-25 to 2022-05-29 (ABLE era).
  Null `violation_status`: 184 records.
- Totals by status: VIOLATION ISSUED 4,143,278; TECHNICAL ISSUE/OTHER 1,000,979; DRIVER/VEHICLE INFO
  MISSING 631,474; EXEMPT - COMMERCIAL UNDER 20 618,504; EXEMPT - EMERGENCY VEHICLE 500,320; EXEMPT -
  BUS/PARATRANSIT 387,215; EXEMPT - OTHER 315,231. Totals by type: DOUBLE PARKED 3,099,933; BUS STOP
  2,687,824; BUS LANE 1,809,428.

### violation_days_first_last.csv
- **Changed 2026-12-23**, for the same reason: it was `violations_route_first_last.csv` and gave the first and last
  record to the second. It now gives the day.
- Derived from the per-month aggregates above, with no extra request: the minimum of monthly minima,
  the maximum of monthly maxima, and the sum of counts. One row per `bus_route_id` x
  `violation_type`, over all statuses. Columns: `bus_route_id`, `violation_type`, `first_day`, `last_day`, `n`.
- **Route labels that are not plain route ids:**
  - `BX28-BX38` (bus lane, from 2025-01-31, 10,477 records)
  - `BX12/BX22` (bus stop, 12 records)
  - `Q10/Q80` (22,834 records; Q10 and Q80 have no separate label)
  - `Q44?+` (a typo for Q44+, 10 records)
  - `B82` (31) and `BX6` (695), local labels on routes whose camera routes are B82+ and BX6+
  - the null label
- Treatment routes with no records yet: S61, SIM1, SIM1C, SIM6 (implemented 2026-12-07; the data end
  2026-12-08).
- **First record against implementation_date** (a coverage check; ABLE rows use bus-lane records,
  ACE rows use bus-stop and double-parked records, and labels are matched as in the daily file).
  The first record is on the implementation date for 82 of 99 route-program rows. The 17 exceptions,
  as days from the implementation date to the first record:
  - Earlier: B46+ ABLE -114 (first 2019-10-28), Q17 ACE -111 (2025-10-28), Q44+ ABLE -54
    (2022-08-10), Q44+ ACE -37 (2024-05-14), BX7 ACE -11, B44+ ABLE -5, M2 ACE -1.
  - Later: B11, BX19 ABLE, BX5, M96 and Q65 +1; M86+ ABLE +2; M34+ ABLE +3; B26 ABLE +7; M14+ ABLE
    and M23+ ABLE +8.
  - Records before the date may come from shared-corridor labels or from testing; this is
    unverified.

### violations_route_daily_start.csv.gz
- **One row** is one route-program start, one route label, one day, one type and one status; `n` counts the records.
  27,541 of the 135,142 rows count a single record. The day is the finest date; there is no time of day.
- Query: one request per implementation date D that has labels (33 requests; 2026-12-07 has
  none yet), covering every route that starts on D.
  `SELECT bus_route_id, date_trunc_ymd(first_occurrence) AS day, violation_type, violation_status, count(*) AS n WHERE bus_route_id IN (<labels>) AND first_occurrence >= D-30d AND first_occurrence < D+151d GROUP BY bus_route_id, day, violation_type, violation_status ORDER BY ...`.
  Pulled 16:08-16:09 UTC. Gzipped because the plain CSV is 10.9 MB.
- Columns: `route`, `program`, `implementation_date`, `bus_route_id` (the label matched),
  `day`, `days_from_implementation` (-30 to +150), `violation_type`, `violation_status`, `n`.
  **Sparse: days with zero records are absent.**
- Labels matched to a treatment route: the exact id, combined labels containing it (`BX28-BX38` for
  BX28 and for BX38, `Q10/Q80` for Q10 and for Q80, `BX12/BX22` for BX22), and `Q44?+` for Q44+. A
  combined label is therefore repeated under each of its routes, so do not add rows across routes
  without care. Local labels are never matched to SBS routes.
- A route on both ABLE and ACE gets two windows. In its ACE window, bus-lane records from ABLE are
  already running.
- Windows that end after today (ACE dates from 2026-07 on) are partial, and their last ~2 months lack
  VIOLATION ISSUED (see above).

### route_segments.csv.gz
- Query: one aggregate request per dataset-month (2 requests).
  `SELECT route_id, direction, stop_order, timepoint_stop_id, next_timepoint_stop_id, timepoint_stop_name, timepoint_stop_latitude, timepoint_stop_longitude, next_timepoint_stop_name, next_timepoint_stop_latitude, next_timepoint_stop_longitude, road_distance, route_type, borough, sum(bus_trip_count) AS bus_trip_count, count(*) AS n_rows WHERE year = <Y> AND month = <M> GROUP BY <all those columns>`.
  It runs against 58t6-89vi for 2023-10 (5,804 grouped rows, 53 s) and kufs-yh3x for 2025-10 (5,535
  grouped rows, 64 s). Pulled 16:10-16:11 UTC.
- These were then collapsed to **one row per (source_month, route_id, direction, stop_order,
  timepoint_stop_id, next_timepoint_stop_id)**:
  - `road_distance` is the trip-weighted mean, with `road_distance_min/max` and `n_distances`.
  - Names and coordinates come from the variant with the most trips.
  - `n_variants`, `bus_trip_count` (summed over hours and days of the month), `n_source_rows`,
    `route_types` and `borough` complete the row.
- Quirks: 857 segments (2023-10) and 811 (2025-10) have 2-6 different road distances (multiple
  paths). 1,375 rows mix route types (for example Local plus School). 2 rows have no stop names. One
  stop name carries an internal note ("MACKENZIE LOOP (no G-A-R: use 300000)").

## 3. An older route-level speed dataset for 2015-2018 (item 7): none found

- Searches: `data.ny.gov/api/catalog/v1?q=<q>&domains=data.ny.gov` for "bus speeds", "bus speed",
  "MTA bus speeds 2015", "speeds 2015-2019", "bus speed route 2015" and "speeds". The raw results
  are in `data/raw/catalog_bus_speeds.csv`. Nothing was pulled.
- **No separate route-level bus speed dataset covering 2015-2018 is listed.** The only speed
  datasets are cudb-vcni, r6db-kkzj, 58t6-89vi, kufs-yh3x, and 6p29-6xqn (taxi and for-hire speeds,
  not buses).
- cudb-vcni is *titled* "Beginning 2015", but its overview says the pre-2019 rows were **removed on
  2026-09-03**. The MTA is recalculating them with the new method and "intends to restore" them. Its
  release notes also say temporally bounded versions were combined into it on 2025-12-16, so the
  older split-off versions no longer appear in the catalog.
- Related datasets from the same family, which also start in 2015 or 2017 (id, name):
  - 6qwi-vjde, MTA Bus Service Delivered: Beginning 2015
  - v4z4-2h6n, MTA Bus Wait Assessment: Beginning 2015
  - 8mkn-d32t, MTA Bus Customer Journey-Focused Metrics: Beginning 2017 (additional travel and stop
    time, by route)

  None of them has speeds, and whether they still hold pre-2019 rows was not checked.
- cy9b-i9w9, MTA Key Performance Indicators: 2008-2021, has no indicator whose name contains
  "speed". This was checked with one aggregate query on indicator_name.

## Queens redesign phase per route (kufs-yh3x timepoints; after-freeze sensitivity check)

Added 2026-12-15 by a worker (Claude Code). This is not part of SPEC.md v1. Code: `src/nbc/queens.py`
(`python3 -m nbc.queens fetch` pulls; `python3 -m nbc.queens` rebuilds from the files below). Results and caveats are in
`results/queens_phase/README.md`.

- **Pull.** Pulled 2026-12-15 between 16:59 and 17:05 UTC from data.ny.gov `kufs-yh3x` only. The User-Agent was
  `nyc-bus-cameras-study`, with no token. There were 11 requests, all HTTP 200, with no 429 or 403:
  - one aggregate per month from 2025-04 to 2025-11:
    `SELECT route_id, direction, route_type, timepoint_stop_id, next_timepoint_stop_id, road_distance, min(stop_order), sum(bus_trip_count) AS trips, count(*) AS n_rows WHERE year = 2025 AND month = <M> AND route_id like 'Q%' AND route_id not like 'QM%' GROUP BY route_id, direction, route_type, timepoint_stop_id, next_timepoint_stop_id, road_distance`;
  - one per-month row count, which matches the sum of `n_rows` in every month;
  - two stop lists (timepoint and next timepoint: id, name, latitude, longitude).

  Raw JSON is in `data/raw/queens/` (gitignored). Queens locals are selected by route id because the dataset's
  `borough` field puts Q44+, Q52+, Q53+, Q70+, Q90, Q98 and Q115 under "Other".
- **`external/queens_timepoint_pairs_2025.csv.gz`**: 11,565 rows. Columns: month, route_id, direction, route_type,
  timepoint_stop_id, next_timepoint_stop_id, road_distance, stop_order, trips, n_rows. 2025-06 has more rows than the
  other months because it holds both networks (phase 1 began 2025-06-29).
- **`external/queens_timepoint_stops_2025.csv`**: 1,132 stop ids, with the most common name and coordinates of each.
  10 stop ids have no name or coordinates.
- **`external/queens_redesign_phase.csv`**: one row per Q route (104 rows: the 99 Queens local routes of the frozen
  window, plus Q92, Q93, Q96, Q97 and Q109, which are not in that list). The columns are:
  - `phase`: 1, 2, none, new_route, retired or unclear;
  - `evidence`: for example "pairs 2025-05 -> 2025-07: 8 of 20 replaced, 8 new, 31% of trips moved";
  - `months_compared`;
  - `break_months`: the months dropped and split in the sensitivity run;
  - the trip-weighted share of the pair mix that moved between month pairs (`d_05_07` etc.);
  - the weekday-mileage change from cudb-vcni against the Queens median (`mileage_change_p1`/`_p2`, log points).

  The rule is in the module docstring. Proof level: **seen on the data**. The data were checked against the CB10 deck's
  14 routes (10 agree, 3 unclear, 1 disagrees: Q37) and against the discontinued and new route counts in
  `docs/DATES.md`, which match.

## NYC DOT bus lanes (ycrg-ses3) and route corridor flags (after-freeze robustness R13)

Added 2026-12-15 by a worker (Claude Code). This is not part of SPEC.md v1. Code: `src/nbc/corridors.py`
(`python3 -m nbc.corridors fetch` pulls again; `python3 -m nbc.corridors` rebuilds the flags and runs R13 from the files
below). Results, the matching rule and its measured errors are in `results/corridors/README.md`.

- **Pull.** Pulled 2026-12-15 between 16:56:17 and 16:56:28 UTC from **data.cityofnewyork.us** (NYC Open Data, not
  data.ny.gov), dataset `ycrg-ses3`, "Bus Lanes - Local Streets" (NYC DOT). The User-Agent was
  `nyc-bus-cameras-study`, with no token. There were 3 requests, all HTTP 200, with no 429 or 403:
  - `SELECT count(*)` (4,068);
  - the view metadata (`/api/views/ycrg-ses3.json`): rows last updated 2026-04-06 15:44 UTC, created 2020-12-04;
  - all rows in one request (`$limit=5000&$order=:id`, 3.0 MB of JSON).

  The raw JSON was kept outside the repository and is not committed.
- **`external/dot_bus_lanes.csv`**: 4,068 rows, one per lane segment (a LION street segment, one direction or side).
  - Kept as published: `segmentid`, `street`, `boro` (MAN, BX, BK, QNS, SI; "BX, MN" for the Washington Bridge),
    `facility`, `direction`, `bltrafdir`, `rw_type`, `hours`, `days`, `days_code`, `lane_width`, `lane_type1`,
    `lane_type`, `lane_type2`, `lane_color`, `sbs_route1-3` (the SBS routes DOT says use the lane), `open_dates`,
    `chron_id_1`, `last_updat`, `mid_block` and `shape_leng` (feet).
  - `year1` (the year the lane went into effect), `year2` and `year3` (the years of the first two design or hours
    changes) are integers, with 0 meaning none or unknown. 16 rows have year1 = 0.
  - Geometry is reduced to `mid_lat`/`mid_lon` (the point halfway along the line), `bearing_deg` (start to end, 0-180,
    east = 0) and `length_m`. Length agrees with `shape_leng` to a median of 0.2 m.
  - `row` is the order of the pull.
- **`external/route_corridor_flags.csv`**: 280 rows, one per local (non-express) route of `study.build_routes`,
  using the study's route ids (M14A+/M14D+ are M14+; BX18 gets the segments of BX18A and BX18B). It is built from
  `route_segments.csv.gz` and the file above.
  - The columns are `fixed_camera_corridor` (and `_name_only`), `fixed_camera_corridors` ("Borough:STREET"),
    `fixed_camera_2020_expansion`, `bus_lane_first_year`, `bus_lane_years`, `bus_lane_streets`,
    `bus_lane_change_2018_on`, and the counts and shares of the route's timepoint segments and road distance on such
    streets.
  - Also: `waiting_control`, and for the verdict set `first_fine_month` and `lane_change_near_first_fine`.
  - The fixed-camera corridor list is the one in `docs/DATES.md` section 6 (DOT 2024 report).
  - Proof level: **seen on the data**. The matching error was measured by hand on 15 random matches plus every
    flag-setting match of a waiting route, and against DOT's own SBS labels.
