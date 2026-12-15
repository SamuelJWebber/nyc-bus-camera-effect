# nyc-bus-cameras

Did New York's bus-mounted enforcement cameras (ABLE from 2019; ACE from 2024) speed up weekday bus service relative to same-borough routes still waiting for cameras?

Self-contained dashboard: [`dist/index.html`](dist/index.html) (opens directly from disk with zero external requests).

## Headline verdict and held-out caveats

* **Verdict set (A + B, 24 routes; 23 with post-period estimates):** **No.** In the first year of fines (months `0..11` relative to each route's first-fine month), weekday bus speed moved **-0.02%** (`95%` route-cluster Bayesian bootstrap interval `-0.88% to +1.02%`) against same-borough routes still waiting for cameras, inside the `±2%` band for "no" `[seen on the data]`.
* **Placebos and pre-period (verdict set):** Pre-period (months `-12..-4`) `-0.34%` (`-1.21% to +0.44%`, flat); 12-months-early placebo `+0.18%` (`-0.59% to +0.93%`, pass); 1–5 a.m. overnight placebo `+0.94%` (`-0.48% to +2.44%`, 15 routes, pass, beside `+0.78%` daytime on the same routes) `[seen on the data]`.
* **Separate sets:**
  * **Set A (ABLE 2022–23, 11 routes):** `-0.87%` (`-1.67% to -0.05%`), `"no, slower"`, but its pre-period is not flat (`-0.92%`, `-1.63% to -0.33%`). Level-adjusted after-minus-before is `+0.05%` (`-0.68% to +0.82%`), while linear-trend adjustment (`-12..-4`) is `-2.80%` (`-5.33% to -0.44%`) `[seen on the data]`.
  * **Set B (ACE 2024 new routes, 13 routes, 12 with post estimates):** `+1.08%` (`-0.53% to +2.65%`), `"cannot tell"` `[seen on the data]`.
  * **Add-on (ACE added in 2024 to ABLE routes, secondary):** `+0.76%` (`-0.07% to +1.64%`) `[seen on the data]`.
* **Held-out routes (2025–26 ACE, 45 events, 19 with post estimates):** `-0.14%` (`-0.92% to +0.66%`), `"no"` — routes that got cameras in 2025–26 show no gain over their first six months or so either `[seen on the data]`. **Key caveats:**
  1. Route counts thin from 19 at month 0 to 8 at month 6, 4 at month 7, and 1 (`BX5`) at months `8–11` (`BX5` carries ~40% of the 12-month average). Over months `0–6` (`5+` routes every month), the estimate is `-0.41%` (`-1.45% to +0.47%`) `[seen on the data]`.
  2. Requiring waiting-route controls to be at least 6 months before their own camera start leaves 8 held-out routes at `-1.40%` (`-2.24% to -0.67%`, `"cannot tell"`) `[seen on the data]`.
  3. Held-out routes' pre-camera months already served in the waiting-route control pool for Set B (2024 ACE), so the two sets are not independent on the control side `[seen on the data]`.

## Robustness and secondary analyses

* **Robustness & sensitivity (`results/robust/summary.json`, `results/confirm/`):**
  * **R10 placebo in space (500 draws):** never-camera routes given camera dates yield `-0.81% to +0.82%` (permutation `p = 0.96`, `0%` outside `±2%`) `[seen on the data]`.
  * **Power (`power_placebo_step`, 500 draws):** injected steps on placebo draws read `"yes"` `46.8%` of the time at `+2.0%`, `86.6%` at `+2.5%`, and `"no"` `90.4%` of the time at `0%` `[seen on the data]`.
  * **Control anticipation buffers (`control_anticipation`):** on the verdict set AB, controls `>= 3`, `6`, `12` months from their own cameras yield `-0.07%`, `-0.02%`, `-0.23%` (all `"no"`) `[seen on the data]`.
  * **R11 shared-corridor controls dropped (`79 -> 65` waiting routes):** `-0.10%` (`-0.97% to +0.90%`) `[seen on the data]`.
  * **Pre-trend sensitivity on AB:** post-minus-pre level `+0.32%` (`-0.41% to +1.19%`, `"no"`); linear trend on `-24..-4` `+0.04%` (`-1.29% to +1.58%`, `"no"`); linear trend on `-12..-4` `-0.43%` (`-2.60% to +1.94%`, `"cannot tell"`) `[seen on the data]`.
  * **Before/after vs citywide trend:** MTA-style before/after on AB is `-0.11%`, vs `-0.42%` on same-borough never-camera routes over the same calendar months `[seen on the data]`.
* **DOT fixed cameras & bus lanes (`results/corridors/summary.json`, R13):** Dropping waiting controls on fixed-camera corridors (`42` routes) gives `0.00%` (`-0.86% to +1.10%`); dropping new-lane controls (`42` routes) gives `-0.01%` (`-0.90% to +1.06%`); dropping either (`53` routes) gives `+0.13%` (`-0.80% to +1.29%`) `[seen on the data]`.
* **Queens redesign phase sensitivity (`results/queens_phase/summary.json`):** Splitting each Queens route at its data-inferred phase (from `kufs-yh3x` timepoint pairs) instead of dropping June–September 2025 for all Queens locals reproduces `-0.02%` (`-0.88% to +1.02%`) on AB and `-0.14%` (`-0.92% to +0.66%`) on H `[seen on the data]`.
* **Within-route stretches (`results/stretches/summary.json`):** High-fine stretches minus low-fine stretches within camera routes give `+1.04%` (`-0.82% to +3.48%`) under the frozen rule, and `+0.69%` (`-1.28% to +3.21%`, no clear difference) when stretches are ranked by warning-month notices per bus trip-mile before fines begin `[seen on the data]`.
* **Repeat offending (`results/repeat/summary.json`):** Across `1,108,752` base vehicles through `2026-09-30`, `39.8%` received another fine on a later calendar day within 12 months (`38.3%` when warning-window notices are excluded); NYC DOT's calendar-year measure reproduces `85.8% / 9.1% / 5.1%` for 2022 (`86% / 9% / 5%` reported by DOT) `[seen on the data]`.
* **Estimator & plumbing checks:** All unit/integration test suites verify synthetic recovery, TWFE bias, censoring, segment splits, and parsing offline `[fixture-proven]`. Live SODA spot checks for `Q44+` May 2023 speeds and `kh8p-hcbm` October 2024 status counts are recorded in `docs/LIVE-CHECKS.md` `[seen live]`.

## Frozen spec rules (`SPEC.md`)

`SPEC.md` sections 1–16 are **frozen** at v1 (commit `c3b8e5c`, committed before any confirmation or held-out run).
* `results/verdict.json`, `results/confirm/`, and `results/heldout/` must not be modified without a formal re-run of the frozen spec.
* Any post-freeze checks, wording clarifications, or sensitivity additions are logged chronologically under `## Changes after freeze` at the end of `SPEC.md`.

## Offline reproduction

All tests and page/robustness rebuilds run 100% offline from committed `data/` and `results/` (no network requests):

```bash
# Run the full offline test suite
PYTHONPATH=src python -m pytest -v tests/

# Rebuild the self-contained dashboard (dist/index.html)
PYTHONPATH=src python -m nbc.page

# Re-run post-freeze robustness & sensitivity checks (writes results/robust/)
PYTHONPATH=src python -m nbc.robust
```

## Repository layout

* `SPEC.md` — Frozen v1 study specification and post-freeze changelog.
* `src/nbc/` — Python package (`estimator.py`, `study.py`, `run.py`, `verdict.py`, `robust.py`, `corridors.py`, `queens.py`, `repeat.py`, `stretches.py`, `fetch.py`, `page.py`).
* `tests/` — Offline pytest suite (`tests/fixtures/` for synthetic/fixture inputs).
* `data/` — Tidied committed inputs from `data.ny.gov` plus `data/external/` and `data/metadata/`.
* `results/` — Committed CSV and JSON outputs (`confirm/`, `heldout/`, `design/`, `robust/`, `corridors/`, `queens_phase/`, `repeat/`, `stretches/`, `verdict.json`).
* `dist/index.html` — Self-contained interactive HTML report.
* `docs/` — External date sources, live check records, prior art, and independent breaker reports.
