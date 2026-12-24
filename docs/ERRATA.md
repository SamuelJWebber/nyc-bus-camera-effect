# Errata

`SPEC.md` is the frozen method, so its text is not edited. Neither are the reports in `docs/`. This file lists the
places where one of them says something the committed files do not bear out. All entries are dated 2026-12-23. For
each it was checked that no estimate, interval or verdict depends on the wording.

| # | Where | What it says | What the files show | Does a result depend on it? |
|---|---|---|---|---|
| 1 | `SPEC.md`, line 6 | the confirmation and held-out sets "were not run before this commit" | The commits show an order: the freeze (`c3b8e5c`) comes 47 seconds before the first results (`c15366e`). No file or commit shows when the runs were started, so this sentence is a statement by the author, not something a reader can check. | No number does. How far the design counts as fixed in advance rests on it, and the README says so. |
| 2 | `SPEC.md`, section 3 | outside sources give a first fine "exactly 60 days later in all 14 batches with a dated source" | `data/external/dates.csv` has 13 such batches. 12 are 60 days; B44+ is 61 (2019-10-30 to 2019-12-30). None of the 13 dates the first fine of a route in the main result, where 60 days is assumed. "Changes after freeze", entry 3, corrects this in part. | No. The code adds 60 days for every route. B44+ is in the design sample, not in the verdict, and its month 0 is December 2019 either way. |
| 3 | `SPEC.md`, section 6 | robustness run R1 "covers" S79+ and S46 | It covers S79+ only; S46 has no estimate in any run. "Changes after freeze", entry 4, already says so. | No. S46 is counted as the one route of 24 without an estimate. |
| 4 | `SPEC.md`, design-sample record | before-and-after on the first ten routes "+3.4%" | `results/design/summary.json` holds 0.034016 log points, which is +3.5% as a percentage. "Changes after freeze", entry 6, already says so. | No. The design sample is not in the verdict. |
| 5 | `SPEC.md`, "Changes after freeze", entry 12 | held-out months 0 to 6: "-0.4% [-1.5, +0.5]" | `results/robust/summary.json` holds -0.41 (-1.45 to +0.47). README, page and paper give two places. | No. A rounding of a check added later. |
| 6 | `docs/BREAKER-ROUND1.md`, finding 6 | the M79+ "averages -7.1%" over its two months | The two cells in `results/confirm/per_event_AB_primary.csv` are -0.0622 and -0.0800 log points. Their mean is -0.0711, which is -6.9% as a percentage. `docs/REDTEAM-2026-12-15.md` gives -6.9%. The first report read log points as percent. | No. The estimate is made in log points and converted once, at the end. |
| 7 | `docs/REDTEAM-2026-12-15.md`, verdict 3 | "all 99 result CSVs match" | `results/confirm/` holds 84 CSV files and `results/heldout/` 28: 112 now, and 112 in the state that report checked (`8f54d25`). Why it counted 99 is not known. | No. `reproduce.py` compares all 112. |
| 8 | `docs/REDTEAM-2026-12-15.md`, verdict 5 | the "no" rules out effects "of about +1% or more" | The top of the interval is +1.02%, so it rules out a gain of more than about +1%, not +1% itself. | No. Wording only. |
| 9 | `SPEC.md`, section 16 | names a dated working note as an output | Working notes are left out of the public copy of this repository. | No. What the note reported is in `results/`, the README and the paper. |
