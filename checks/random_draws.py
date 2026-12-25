"""How often does the label of the routes of 2022-23, "no, slower", hang on the random draw?

Added later, exploratory (2026-12-25), after an AI session recounted the study and pointed at it. The 95% interval comes
from 1,999 random draws that start from one seed, fixed in advance (`study.Config.seed`). The label says "slower" only if
the top of the interval is below zero, and the top is -0.05%. This runs the same estimate with 200 other seeds, 1 to 200,
and counts how often the top reaches zero. It changes no result and writes nothing under results/.

    python checks/random_draws.py            # writes checks/random_draws.json and prints it
    python checks/random_draws.py --check    # compares with the committed file, writes nothing

Committed files only, no network.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nbc import estimator, study  # noqa: E402

OUT = Path(__file__).with_suffix(".json")
SEEDS = range(1, 201)


def build() -> dict:
    cfg = study.Config()
    speeds = study.load_speeds(cfg)
    starts = study.camera_starts(cfg)
    routes = study.build_routes(speeds, starts)
    panel = study.build_panel(cfg, "y", study.structural_breaks(speeds), speeds=speeds, routes=routes)
    panel = panel[["route", "month", "y", "usable", "segment"]]
    first, last = cfg.post_window

    def top(seed: int) -> float:
        """Top of the interval of the first year of fines, in percent, two places."""
        res = estimator.estimate(
            panel, routes, study.build_events(starts, "A"), e_min=first, e_max=last,
            control_rule="not_yet_treated_eventually", borough_match=True, min_controls=cfg.min_controls,
            n_boot=cfg.n_boot, seed=seed, windows={"post": cfg.post_window})
        return study.pct(res.summaries.set_index("window").loc["post", "hi"])

    frozen = json.loads((ROOT / "results/verdict.json").read_text(encoding="utf-8"))["set_A_ABLE_2022_23"]
    if round(top(cfg.seed), 2) != frozen["post_e0_11_pct"]["hi"]:
        sys.exit("the seed fixed in advance does not give back the committed interval")
    tops = [top(s) for s in SEEDS]
    return {
        "note": "Added later, exploratory (2026-12-25). No result is changed.",
        "group": "routes of 2022-23",
        "label_with_the_seed_fixed_in_advance": frozen["verdict"],
        "top_of_interval_pct": frozen["post_e0_11_pct"]["hi"],
        "other_seeds": len(tops),
        "top_reaches_zero": int(sum(x >= 0 for x in tops)),
        "lowest_top_pct": round(min(tops), 2),
        "highest_top_pct": round(max(tops), 2),
    }


def main() -> int:
    text = json.dumps(build(), indent=1) + "\n"
    if "--check" in sys.argv[1:]:
        if OUT.read_text(encoding="utf-8") != text:
            sys.exit(f"{OUT.name} differs from what the committed files give")
        print(f"{OUT.name}: the same")
        return 0
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
