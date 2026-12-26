"""Added on 2026-12-25: who carries the headline average, and that README, page and paper say what the 'no' is not."""
from __future__ import annotations

import csv
import gzip
import importlib.util
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "checks" / "who_is_in_the_average.py"
_spec = importlib.util.spec_from_file_location("who_is_in_the_average", SCRIPT)
who = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(who)
D = json.loads(SCRIPT.with_suffix(".json").read_text(encoding="utf-8"))
V = json.loads((ROOT / "results/verdict.json").read_text(encoding="utf-8"))
AFTER = {"README.md": "## How it was done", "paper/paper.md": "## 2.", "dist/index.html": "month by month"}
LIMITS = {"README.md": "What this does not show", "paper/paper.md": "6. What this does not show",
          "dist/index.html": "What this can't tell you"}


def _text(rel: str) -> str:
    t = (ROOT / rel).read_text(encoding="utf-8")
    t = re.sub(r"<[^>]+>", "", t) if rel.endswith(".html") else re.sub(r"[*`]", "", t)
    t = re.sub(r"\u2018([^\u2019]*)\u2019", r'"\1"', t).translate({0x2212: "-", 0x2013: "-", 0x201C: '"', 0x201D: '"', 0x2019: "'"})
    return re.sub(r"\s+", " ", t)


def _signed(x: float, places: int = 1) -> str:
    return f"{x:+.{places}f}%"


def test_committed_output_is_what_the_script_gives():
    assert who.build() == D


def test_the_weights_give_back_the_headline():
    d = who.cells("results/confirm/per_event_AB_primary.csv")
    assert d["w"].sum() == pytest.approx(1)
    assert D["headline_pct"] == V["verdict_set_A_plus_B"]["post_e0_11_pct"]["est"]
    assert D["routes"] == V["verdict_set_A_plus_B"]["n_events_with_post_estimates"]
    assert D["routes_of_2024"] == V["set_B_ACE_2024_new_routes"]["n_events_with_post_estimates"]
    assert sum(D["held_out_routes_by_borough"].values()) == V["held_out_ACE_2025_26"]["n_events_with_post_estimates"]
    assert D["reference_months_of_the_2024_group"] == ["2024-08-01"] and set(d.loc[d["set"] == "B", "camera_month"]) == {"2024-09-01"}


def test_the_rough_interval_by_route_is_close_to_the_published_one():
    """If it were not, the same shortcut by start month would say little."""
    rough, published = D["interval_if_each_route_is_one_piece"], V["verdict_set_A_plus_B"]["post_e0_11_pct"]
    assert abs(rough["lo"] - published["lo"]) < 0.25 and abs(rough["hi"] - published["hi"]) < 0.25


@pytest.mark.parametrize("rel", AFTER)
def test_the_first_screen_says_what_the_no_is_not(rel):
    top = _text(rel).split(AFTER[rel])[0]
    late, held = V["set_B_ACE_2024_new_routes"]["verdict"], V["held_out_ACE_2025_26"]["verdict"]
    assert (late, held) == ("cannot tell", "no") and set(D["months_per_manhattan_route"].values()) == {2}
    for part in (
            'Three things this "no" is not',
            f"{D['weight_pct_by_group']['2022-23']}% of the average rests on the routes of 2022-23, whose cameras fined only for "
            "blocked bus lanes",
            'For the routes of 2024, which began with the wider fines in use today, the rule says "cannot tell"',
            'The held-out routes of 2025-26, also with the wider fines, read "no", on thin evidence',
            f"Manhattan routes are {D['weight_pct_by_borough']['Manhattan']}% of the average: three routes, two months each. "
            f"The Bronx and Brooklyn are {D['weight_pct_bronx_and_brooklyn']}%",
            "Not a refutation of the MTA's +5%", "for whole routes or for bus lanes only", "This study measures whole routes",
            "added later, on 2026-12-25 (checks/who_is_in_the_average.py)"):
        assert part in top, (rel, part)


@pytest.mark.parametrize("rel", AFTER)
def test_both_groups_get_the_same_two_adjustments(rel):
    r = json.loads((ROOT / "results/robust/summary.json").read_text(encoding="utf-8"))["sensitivity_after_breaker_round1"]
    for d in (r["B"]["pretrend"][k] for k in ("post_minus_pre_level", "linear_trend_fit_e-12_to_-4")):
        assert d["reading"] == "cannot tell"
        assert f"{_signed(d['est'], 2)} ({_signed(d['lo'], 2)} to {_signed(d['hi'], 2)})" in _text(rel).split(AFTER[rel])[0], rel


@pytest.mark.parametrize("rel", LIMITS)
def test_the_limits_carry_the_sums(rel):
    t = _text(rel)
    limits = t[t.index(LIMITS[rel]):]
    part, whole = D["bus_lanes"]["covered_part"], D["bus_lanes"]["whole_stretch"]
    month = D["interval_if_each_start_month_is_one_piece"]
    top = V["set_B_ACE_2024_new_routes"]["post_e0_11_pct"]["hi"]
    assert V["verdict_set_A_plus_B"]["post_e0_11_pct"]["hi"] < part["plus_5_in_lanes_is_route_wide_pct"] < top
    for x in (f"about {part['share_of_length_pct']}% to {whole['share_of_length_pct']}% of the length of the {D['routes']} routes",
              f"about {_signed(part['plus_5_in_lanes_is_route_wide_pct'])} to {_signed(whole['plus_5_in_lanes_is_route_wide_pct'])} "
              "over a whole route",
              f"in {D['start_months']['all']} different months", f"The {D['routes_of_2024']} of 2024 all got them in one",
              f"roughly {_signed(month['lo'])} to {_signed(month['hi'])}: still \"no\"",
              f"only gains above about {month['hi']:.1f}%", "It says almost nothing about Manhattan"):
        assert x in limits, (rel, x)
    assert f"{D['camera_routes_on_streets_with_fixed_cameras']} of the {D['routes']}" in t, rel


def test_a_route_is_filed_under_one_borough_but_may_run_in_two():
    """The BX7 (held out) and the BX19 (main result) are Bronx routes with stops in Manhattan, so no text may say otherwise."""
    with gzip.open(ROOT / "data/route_segments.csv.gz", "rt", encoding="utf-8", newline="") as f:
        stops = {(r["route_id"], r["borough"], r["timepoint_stop_name"]) for r in csv.DictReader(f)}
    assert ("BX7", "Bronx", "BROADWAY/W 207 ST") in stops and ("BX19", "Bronx", "W 145 ST/BROADWAY") in stops
    for rel in LIMITS:
        t = _text(rel)
        assert "runs in Manhattan" not in t and "Manhattan is 2%" not in t, rel
        assert "such as the BX7 and the BX19, also run in Upper Manhattan" in t, rel


def test_nobody_claims_to_be_the_first_or_the_only_study():
    for rel in ("README.md", "paper/paper.md", "dist/index.html"):
        assert not re.search(r"first such|for the first time|only study|no other (New York )?study|found no study", _text(rel)), rel
    prior = _text("docs/PRIOR-ART.md")
    assert "One project is a demonstration on made-up data." in prior and "puneethuofa/ace-bus-analytics" in prior
    for rel in ("paper/paper.md", "dist/index.html"):
        assert "Jankauskas" in _text(rel) and "ace-bus-analytics" in _text(rel), rel
        assert "a demonstration on made-up data" in _text(rel) and "no result on real data" in _text(rel), rel


@pytest.mark.parametrize("rel", AFTER)
def test_the_label_that_only_just_holds_says_so(rel):
    """checks/random_draws.py takes minutes, so reproduce.py reruns it; here only the sentence is held to its output."""
    d = json.loads((ROOT / "checks/random_draws.json").read_text(encoding="utf-8"))
    a = V["set_A_ABLE_2022_23"]
    assert (d["label_with_the_seed_fixed_in_advance"], d["top_of_interval_pct"]) == (a["verdict"], a["post_e0_11_pct"]["hi"])
    assert 0 < d["top_reaches_zero"] < d["other_seeds"] and d["lowest_top_pct"] < 0 <= d["highest_top_pct"]
    assert (f"The label only just holds: {d['top_reaches_zero']} of {d['other_seeds']} other random draws drop \"slower\""
            in _text(rel).split(AFTER[rel])[0]), rel
