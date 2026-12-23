# Values checked against the live source

Each row: one request to data.ny.gov (User-Agent "nyc-bus-cameras-study"), the value it returned, and the value in
the committed file. Proof level "seen live".

| Date (UTC) | Request | Live value | Committed file | Match |
|---|---|---|---|---|
| 2026-12-15 (manager, during the data pull) and again 2026-12-15 (breaker round 2) | `https://data.ny.gov/resource/cudb-vcni.json?$where=route_id='Q44+' AND month='2023-05-01T00:00:00' AND day_type='1'` | Off-Peak: LCL 73.892 h / 454.81 mi + SBS 6,809.179 h / 67,500.67 mi = 6,883.07 h / 67,955.49 mi; Peak 2,546.934 h / 22,797.33 mi | `data/speeds_route_month.csv.gz`, Q44+ 2023-05 weekday: Off-Peak 6,883.07 h / 67,955.49 mi; Peak 2,546.934 h / 22,797.33 mi | yes |
| 2026-12-15 (breaker round 2) | `https://data.ny.gov/resource/kh8p-hcbm.json`, counts by violation_status for first_occurrence in 2024-10 | 7 statuses | `cache/violations/` (gitignored), the same month | counts equal |

The second row's per-status counts are in the breaker's scratch notes, not kept; the check was that each status
count equals the cached month's.
