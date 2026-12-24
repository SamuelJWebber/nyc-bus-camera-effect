# Everything that was fixed in advance, with its result

`SPEC.md` (sections 1 to 16, frozen before the first results were committed) names the groups, outcomes, windows,
false-alarm tests, other ways of doing the comparison, plain contrasts and side questions below. Each is listed, whichever way
it came out. Percent change in weekday speed against same-borough routes still waiting for cameras, months 0 to 11,
95% interval in brackets, unless a row says otherwise. Written by `checks/registered.py` from the files named
under each heading.

## The rule

Yes: at least +2%, an interval that excludes zero, a flat before-period (months -12 to -4) and two false-alarm tests that
pass. No: the whole interval between -2% and +2%. Cannot tell: anything else.

## Groups, outcomes, windows and false-alarm tests

Files: `results/verdict.json`; peak and off-peak hours, `results/confirm/summary.json` and `results/heldout/summary.json`.

| | Fixed in `SPEC.md` | Main result (24 routes) | 2022-23 group | 2024 group | Held out, 2025-26 |
|---|---|---|---|---|---|
| **Reading by the rule** | section 9 | **no** | **no, slower** | **cannot tell** | **no** |
| Camera routes with estimates | section 4 | 23 of 24 | 11 of 11 | 12 of 13 | 19 of 45 |
| All hours (the main outcome) | section 5 | -0.02% (-0.88% to +1.02%) | -0.87% (-1.67% to -0.05%) | +1.08% (-0.53% to +2.65%) | -0.14% (-0.92% to +0.66%) |
| Peak hours | sections 5, 12 (R2) | -0.11% (-0.94% to +0.81%) | -0.72% (-1.48% to +0.09%) | +0.71% (-0.96% to +2.20%) | -0.26% (-1.09% to +0.55%) |
| Off-peak hours | sections 5, 12 (R3) | +0.03% (-0.88% to +1.15%) | -1.02% (-1.85% to -0.18%) | +1.35% (-0.28% to +3.00%) | +0.18% (-0.43% to +0.89%) |
| Second year, months 12 to 23 | section 1 | -0.16% (-1.99% to +1.52%) | -0.89% (-2.19% to +0.20%) | +0.38% (-2.51% to +2.65%) | no month yet |
| Before cameras, months -12 to -4 | section 9 | -0.34% (-1.21% to +0.44%), flat | -0.92% (-1.63% to -0.33%), not flat | +0.19% (-1.40% to +1.46%), flat | +0.13% (-0.39% to +0.63%), flat |
| False alarm: every date 12 months early | section 10 | +0.18% (-0.59% to +0.93%), passes | -0.08% (-1.13% to +0.95%), passes | +0.38% (-0.70% to +1.32%), passes | -0.46% (-1.16% to +0.18%), passes |
| False alarm: 1 to 5 a.m. | section 10 | +0.94% (-0.48% to +2.44%), passes | -0.12% (-2.32% to +1.69%), passes | +1.57% (-0.25% to +3.33%), passes | -0.32% (-2.11% to +1.76%), passes |
| Daytime, same file and routes | section 10 | +0.78% (-0.63% to +2.15%) | +0.54% (-0.27% to +1.48%) | +0.99% (-1.16% to +2.93%) | +0.34% (-0.60% to +1.17%) |

**Secondary group (section 4).** Wider fines (ACE) added in 2024 to routes that already had bus-lane cameras:
+0.76% (-0.07% to +1.64%). No verdict was defined for it.

**Design sample (section 4).** The first ten camera routes, used to settle the open choices and not in the verdict:
-1.80% (-3.90% to +0.28%), which reads "cannot tell".

## Other ways of doing the comparison

Files: `results/confirm/summary.json`, `results/heldout/summary.json`; R10 and R11, `results/robust/summary.json`.

| | Fixed in `SPEC.md` | Main result (24 routes) | 2022-23 group | 2024 group | Held out, 2025-26 |
|---|---|---|---|---|---|
| R1: routes that never got cameras also serve as comparison routes | section 12 | -0.06% (-0.85% to +0.77%) | -0.66% (-1.38% to +0.05%) | +0.53% (-0.83% to +1.79%) | -0.44% (-1.33% to +0.21%) |
| R4: March 2020 to June 2021 left out | section 12 | -0.02% (-0.88% to +1.02%) | -0.87% (-1.67% to -0.05%) | +1.08% (-0.53% to +2.65%) | -0.14% (-0.92% to +0.66%) |
| R5: only camera routes with every month from -12 to 11 | section 12 | -0.17% (-1.35% to +1.32%) | -1.68% (-2.31% to -0.93%) | +1.36% (-0.66% to +3.32%) | -0.71% (-1.17% to -0.01%) |
| R6: camera routes with a bus lane opened near the same time left out | section 12 | +0.01% (-0.97% to +1.18%) | -0.87% (-1.67% to -0.05%) | +1.68% (-0.69% to +3.53%) | -0.19% (-0.99% to +0.63%) |
| R7: comparison routes from any borough | section 12 | +0.19% (-0.61% to +1.11%) | -0.48% (-1.21% to +0.19%) | +0.88% (-0.61% to +2.36%) | +0.16% (-0.61% to +0.91%) |
| R8: month 0 is the camera start, not the first fine | section 12 | +0.12% (-0.67% to +1.04%) | -0.71% (-1.46% to +0.08%) | +1.15% (-0.22% to +2.57%) | -0.29% (-1.13% to +0.47%) |
| R12: series split by the first draft's mileage rule | section 12 | -0.14% (-1.03% to +0.87%) | -0.85% (-1.65% to -0.02%) | +0.72% (-0.95% to +2.30%) | -0.14% (-0.92% to +0.66%) |

Every interval in the main-result column lies between -2% and +2%, so each reads "no". That is not so for the two
groups. In row R5 the held-out column rests on one route.

- R2 and R3 are the peak and off-peak rows above; R9 is the two groups on their own.
- R10 (listed in advance, run after the freeze): camera dates given 500 times to routes that never got cameras. 95% of the
  made-up results fall between -0.81% and +0.82%.
- R11 (listed in advance, run after the freeze): comparison routes that share 30% or more of their timed stops with a camera
  route left out. Main result -0.10% (-0.97% to +0.90%).

## Plain contrasts

Files: `results/confirm/summary.json`, `results/heldout/summary.json`; the never-camera routes, `results/robust/summary.json`.

| | Fixed in `SPEC.md` | Main result (24 routes) | 2022-23 group | 2024 group | Held out, 2025-26 |
|---|---|---|---|---|---|
| Before and after, no comparison routes | section 11 | -0.11% | -0.86% | +0.59% | -0.14% |
| Standard regression, named in advance as biased | section 11 | +1.69% (+0.46% to +2.93%) | +1.09% (-0.36% to +2.56%) | +2.10% (+0.33% to +3.91%) | +0.23% (-1.08% to +1.56%) |

Routes that never got cameras, over the main result's months: -0.42%.

## Side questions (sections 13 and 14)

Files: `results/stretches/summary.json`, `results/repeat/summary.json`.

- **Inside routes.** High-fine stretches minus low-fine stretches, as fixed in advance: +1.04% (-0.82% to +3.48%) on
  12 routes; held-out routes -0.47% (-1.24% to +0.29%) on 17. A second way of picking
  the stretches was added after these numbers were seen: +0.69% (-1.28% to +3.21%).
- **Repeat fines.** 39.8% of 1,108,752 vehicles were fined again within 12 months. The
  comparison planned with the MTA's 9% was dropped after the result was seen, because the 9% measures something else
  (`SPEC.md`, "Changes after freeze", entry 9). The rest is on the page.

## Chosen after seeing numbers

- **COVID months were kept** (`results/design/summary.json`) after both versions had been run on the ten design routes: -1.80% with them,
  +0.63% (-0.06% to +1.38%) without. In the main result it makes no difference (row R4).
- **The rule for cutting a route's series was replaced** after the first draft's mileage rule cut 151 of 364 routes. The
  first rule is row R12.
- The minimum of 3 comparison routes and the 5% congestion-zone share were kept as drafted. The rule that moves a start date
  earlier when 50 records come before it was narrowed to issued fines; with that, no start date moves.
- After the main result was seen: the twelve entries under "Changes after freeze". One moved a label, the 2022-23
  group's, from "no" to "no, slower". The others changed
  side figures, added checks or corrected text; none moves the main result.

## Named in advance and not done

- A second comparison inside the congestion zone only. Section 2 of `SPEC.md` names it as a use of the hourly file; it was
  never defined further and never run.
