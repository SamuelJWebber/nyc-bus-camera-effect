"""The counts of comparison routes: the committed output is what the script gives, and README and page quote it."""
from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "checks" / "comparison_routes.py"


def _script():
    spec = importlib.util.spec_from_file_location("comparison_routes", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _stored() -> dict:
    return json.loads(SCRIPT.with_suffix(".json").read_text(encoding="utf-8"))


def test_committed_output_is_what_the_script_gives():
    assert _script().compute() == _stored()


def test_pool_counts_equal_the_frozen_summaries():
    pool = _stored()["pool"]
    fl = json.loads((ROOT / "results/corridors/summary.json").read_text(encoding="utf-8"))["flags"]
    r11 = json.loads((ROOT / "results/robust/summary.json").read_text(encoding="utf-8"))["R11"]
    assert (pool["routes"], pool["either"]) == (fl["waiting_routes"], fl["waiting_either"])
    assert pool["shares_30pct_of_stops"] == r11["waiting_routes_before"] - r11["waiting_routes_after"]


def test_readme_figures_equal_the_output():
    d = _stored()
    y, p = d["first_year"], d["pool"]
    n, N = y["routes"], p["routes"]
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    want = [
        f"{n} routes serve as comparison routes in the first year of fines, and {y['either']} of those {n} "
        f"({y['either_pct']:.0f}%) run on",
        f"the {N} local routes that ever got cameras; {n} of those {N} serve as comparison routes",
        f"dropped ({y['shares_30pct_of_stops']} of the {n}; {p['shares_30pct_of_stops']} of the pool of {N}",
        f"fixed-camera streets dropped ({y['fixed_camera_street']} of the {n}; {p['fixed_camera_street']} of the pool",
        f"since 2018 dropped ({y['lane_opened_or_changed_since_2018']} of the {n}; "
        f"{p['lane_opened_or_changed_since_2018']} of the pool",
        f"Either of the two dropped ({y['either']} of the {n}; {p['either']} of the pool of {N})",
    ]
    missing = [w for w in want if w not in text]
    assert not missing, missing
    assert not re.search(r"\d+ of the \d+ waiting routes", text)


def test_page_figures_equal_the_output():
    y = _stored()["first_year"]
    text = re.sub(r"<[^>]+>", " ", (ROOT / "dist/index.html").read_text(encoding="utf-8"))
    assert (f"Of the {y['routes']} routes that serve as comparison routes in the first year of fines, "
            f"{y['fixed_camera_street']} run along") in text
    assert f"({y['either']} of the {y['routes']} dropped)" in text
