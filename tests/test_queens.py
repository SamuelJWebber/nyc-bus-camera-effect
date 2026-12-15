"""Fixture tests for nbc.queens (no network, no real data): the Queens redesign phase classifier on small hand-made
timepoint tables, the per-route break list, and how study.split_segments applies it."""
import numpy as np
import pandas as pd
import pytest

from nbc import queens, study
from nbc.queens import FROZEN_EVENT, Rule
from nbc.study import Config

MONTHS = queens.MONTHS  # 2025-04 .. 2025-11

# Route pattern A (old) and B (new): timepoint b is replaced by d in both directions.
OLD = [("N", "a", "b", 1.0), ("N", "b", "c", 1.0), ("S", "c", "b", 1.0), ("S", "b", "a", 1.0)]
NEW = [("N", "a", "d", 1.2), ("N", "d", "c", 0.9), ("S", "c", "d", 0.9), ("S", "d", "a", 1.2)]
# half new: northbound changed, southbound not
MID = NEW[:2] + OLD[2:]
# b relabelled as b2 (same place, same distances)
RELABEL = [("N", "a", "b2", 1.0), ("N", "b2", "c", 1.0), ("S", "c", "b2", 1.0), ("S", "b2", "a", 1.0)]
XY = {"a": (0.0, 0.0), "b": (1000.0, 0.0), "b2": (1010.0, 5.0), "c": (2000.0, 0.0), "d": (1000.0, 800.0)}


def rows(route, month, pattern, trips, route_type="Local"):
    return [dict(month=month, route_id=route, direction=d, route_type=route_type, timepoint_stop_id=a,
                 next_timepoint_stop_id=b, road_distance=dist, stop_order=i + 1, trips=trips, n_rows=10)
            for i, (d, a, b, dist) in enumerate(pattern)]


def build(spec):
    """spec: route -> {month 'MM': [(pattern, trips, route_type), ...]}"""
    out = []
    for route, months in spec.items():
        for mm, parts in months.items():
            for part in parts:
                pattern, trips = part[0], part[1]
                rt = part[2] if len(part) > 2 else "Local"
                out += rows(route, f"2025-{mm}-01", pattern, trips, rt)
    return pd.DataFrame(out)


def every(pattern, trips=1000, months=("04", "05", "06", "07", "08", "09", "10", "11")):
    return {mm: [(pattern, trips)] for mm in months}


@pytest.fixture
def table():
    spec = {
        # phase 1: June has 2 days of the new pattern, July on all new
        "P1": {"04": [(OLD, 1000)], "05": [(OLD, 1000)], "06": [(OLD, 930), (NEW, 70)],
               **{mm: [(NEW, 1000)] for mm in ("07", "08", "09", "10", "11")}},
        # phase 2: August has 1 day of the new pattern, September on all new
        "P2": {**{mm: [(OLD, 1000)] for mm in ("04", "05", "06", "07")}, "08": [(OLD, 970), (NEW, 30)],
               **{mm: [(NEW, 1000)] for mm in ("09", "10", "11")}},
        "NONE": every(OLD),
        # changed in the phase-1 window and again at phase 2
        "BOTH": {"04": [(OLD, 1000)], "05": [(OLD, 1000)], "06": [(OLD, 1000)], "07": [(MID, 1000)],
                 "08": [(MID, 1000)], "09": [(NEW, 1000)], "10": [(NEW, 1000)], "11": [(NEW, 1000)]},
        "NEW1": {"06": [(NEW, 70)], **{mm: [(NEW, 1000)] for mm in ("07", "08", "09", "10", "11")}},
        "NEW2": {"08": [(NEW, 30)], **{mm: [(NEW, 1000)] for mm in ("09", "10", "11")}},
        "RET1": {mm: [(OLD, 1000)] for mm in ("04", "05", "06")},
        # School trips (a variant pair) stop in July and August: not a change
        "SCHOOL": {mm: [(OLD, 1000)] + ([] if mm in ("07", "08") else [([("N", "a", "x", 0.5)], 300, "School")])
                   for mm in ("04", "05", "06", "07", "08", "09", "10", "11")},
        # stop id b relabelled b2 at phase 2 (same place, same distance): not a change
        "RELAB": {**{mm: [(OLD, 1000)] for mm in ("04", "05", "06", "07", "08")},
                  **{mm: [(RELABEL, 1000)] for mm in ("09", "10", "11")}},
        "GAP": {mm: [(OLD, 1000)] for mm in ("04", "05", "07", "08", "09", "10", "11")},
    }
    return queens.classify(build(spec), XY)


def phase(t, r):
    return t.set_index("route").loc[r, "phase"]


def months_of(t, r):
    return t.set_index("route").loc[r, "break_months"]


# ---------------------------------------------------------------------------------------------------- mix change

def test_mix_change_identical_and_replaced():
    """Identical months move 0%; replacing timepoint b by d on every trip moves 100%, 4 of 4 pairs replaced."""
    mixes = queens.route_mixes(build({"R": {"05": [(OLD, 100)], "06": [(OLD, 300)], "07": [(NEW, 100)]}}))
    a, b, c = mixes[("R", "2025-05-01")], mixes[("R", "2025-06-01")], mixes[("R", "2025-07-01")]
    assert queens.mix_change(a, b, XY)["d"] == pytest.approx(0.0)  # more trips, same mix
    ch = queens.mix_change(a, c, XY)
    assert ch["d"] == pytest.approx(1.0) and ch["replaced"] == 4 and ch["added"] == 4 and ch["n_a"] == 4
    half = queens.mix_change(a, queens.route_mixes(build({"R": {"07": [(MID, 100)]}}))[("R", "2025-07-01")], XY)
    assert half["d"] == pytest.approx(0.5) and half["replaced"] == 2


def test_relabel_and_distance_rules():
    """A stop-id relabel within 60 m with the same distance is matched; a same-pair distance change of more than
    0.05 mi is a path change; a relabel whose new stop has no coordinates counts as a change."""
    mixes = queens.route_mixes(build({"R": {"05": [(OLD, 100)], "06": [(RELABEL, 100)]}}))
    a, b = mixes[("R", "2025-05-01")], mixes[("R", "2025-06-01")]
    ch = queens.mix_change(a, b, XY)
    assert ch["d"] == pytest.approx(0.0) and ch["relabels"] == 4
    assert queens.mix_change(a, b, {k: v for k, v in XY.items() if k != "b2"})["d"] == pytest.approx(1.0)
    far = dict(XY, b2=(1200.0, 0.0))  # 200 m away: a different stop
    assert queens.mix_change(a, b, far)["d"] == pytest.approx(1.0)
    longer = [(d, x, y, dist + (0.3 if d == "N" else 0.0)) for d, x, y, dist in OLD]
    c = queens.route_mixes(build({"R": {"07": [(longer, 100)]}}))[("R", "2025-07-01")]
    assert queens.mix_change(a, c, XY)["d"] == pytest.approx(0.5)
    assert queens.mix_change(a, None, XY)["d"] != queens.mix_change(a, None, XY)["d"]  # nan when a month is missing


# ---------------------------------------------------------------------------------------------------- classifier

def test_phase_one_two_none(table):
    """Pattern change between May and July = phase 1 (drop/split June, July); between July and September with May-July
    stable = phase 2 (drop/split August, September); no change = none (no Queens break)."""
    assert phase(table, "P1") == "1" and months_of(table, "P1") == "2025-06;2025-07"
    assert phase(table, "P2") == "2" and months_of(table, "P2") == "2025-08;2025-09"
    assert phase(table, "NONE") == "none" and months_of(table, "NONE") == ""
    ev = table.set_index("route").loc["P1", "evidence"]
    assert "2025-05 -> 2025-07: 4 of 4 replaced" in ev and "100% of trips moved" in ev


def test_changed_twice_or_months_missing_is_unclear(table):
    """A route that changed in both windows, or with a month missing, keeps the frozen four-month drop."""
    for r in ("BOTH", "GAP"):
        assert phase(table, r) == "unclear"
        assert months_of(table, r) == "2025-06;2025-07;2025-08;2025-09"


def test_new_and_retired_routes(table):
    """A route first seen at a phase is new_route with that phase's two months dropped; one last seen at phase 1 is
    retired with June and July dropped."""
    assert phase(table, "NEW1") == "new_route" and months_of(table, "NEW1") == "2025-06;2025-07"
    assert phase(table, "NEW2") == "new_route" and months_of(table, "NEW2") == "2025-08;2025-09"
    assert phase(table, "RET1") == "retired" and months_of(table, "RET1") == "2025-06;2025-07"


def test_school_trips_and_relabels_are_not_changes(table):
    """School variants that stop for the summer, and a stop-id relabel at the same place, leave a route 'none'."""
    assert phase(table, "SCHOOL") == "none"
    assert phase(table, "RELAB") == "none"


def test_mileage_guard_and_unknown_route():
    """No timepoint change but weekday mileage up 40% against the Queens median: unclear, not none. A route with no
    pairs at all (not pulled) is unclear."""
    mixes = queens.route_mixes(build({"R": every(OLD)}))
    row = queens.classify_route("R", mixes, XY, {"mi_p1": float(np.log(1.4)), "mi_p2": 0.0})
    assert row["phase"] == "unclear" and "mileage" in row["evidence"]
    assert queens.classify_route("R", mixes, XY, {"mi_p1": float(np.log(1.1)), "mi_p2": 0.0})["phase"] == "none"
    assert queens.classify_route("T321", mixes, XY)["phase"] == "unclear"


def test_threshold_is_a_parameter():
    """A 7% move is no change at tau = 0.10 but a change at tau = 0.05."""
    small = OLD[:3] + [("S", "b", "e", 1.0)]  # one pair of four on 28% of trips -> 7% of trips move
    spec = {"R": {**{mm: [(OLD, 1000)] for mm in ("04", "05", "06")},
                  **{mm: [(OLD, 720), (small, 280)] for mm in ("07", "08", "09", "10", "11")}}}
    xy = dict(XY, e=(500.0, 900.0))
    assert queens.classify(build(spec), xy).loc[0, "phase"] == "none"
    assert queens.classify(build(spec), xy, rule=Rule(tau=0.05)).loc[0, "phase"] == "1"


# ---------------------------------------------------------------------------------------------------- breaks

def _frozen():
    q = ["Q1", "Q2", "Q3", "Q4", "Q5"]
    return ([{"event": "Bronx Local Bus Network Redesign implemented", "date": "2022-06-26", "routes": ["BX4A"]}]
            + [{"event": FROZEN_EVENT, "date": mm, "routes": q} for mm in queens.PHASE1_MONTHS + queens.PHASE2_MONTHS]
            + [{"event": "Queens Bus Network Redesign phase 2", "date": "2025-08-31", "routes": ["Q2"]}])


def _table():
    return pd.DataFrame({"route": ["Q1", "Q2", "Q3", "Q4"], "phase": ["1", "2", "none", "unclear"],
                         "break_months": ["2025-06;2025-07", "2025-08;2025-09", "", "2025-06;2025-07;2025-08;2025-09"]})


def test_per_route_breaks_replace_only_the_window():
    """The four all-Queens entries become per-route entries; other breaks are kept as they are; a route missing
    from the table keeps all four months; a 'none' route gets no Queens break."""
    out = queens.per_route_breaks(_frozen(), _table())
    assert not any(b["event"] == FROZEN_EVENT for b in out)
    assert out[0]["event"].startswith("Bronx") and out[1]["routes"] == ["Q2"]
    by = {b["date"]: b["routes"] for b in out if "per-route" in b["event"]}
    assert by == {"2025-06-01": ["Q1", "Q4", "Q5"], "2025-07-01": ["Q1", "Q4", "Q5"],
                  "2025-08-01": ["Q2", "Q4", "Q5"], "2025-09-01": ["Q2", "Q4", "Q5"]}
    assert all("Q3" not in b["routes"] for b in out)
    with pytest.raises(ValueError):
        queens.per_route_breaks(_frozen()[:1], _table())


def test_breaks_in_split_segments_and_panel_check():
    """Through study.split_segments: phase 1 drops June-July and starts a new segment in August; phase 2 drops
    August-September; none keeps every month in one segment. verify_panel finds no mismatch, and finds one when the
    break list does not follow the table."""
    months = pd.date_range("2025-03-01", "2025-11-01", freq="MS")
    routes_ = ["Q1", "Q2", "Q3"]
    panel = pd.DataFrame([dict(route=r, month=mm, borough="Queens", mileage=1000.0, y=1.0, usable=True)
                          for r in routes_ for mm in months])
    routes = pd.DataFrame({"route": routes_, "borough": "Queens"})
    breaks = [b for b in queens.per_route_breaks(_frozen(), _table()) if not b["event"].startswith("Bronx")]
    p = study.split_segments(panel, routes, Config(), breaks).set_index(["route", "month"])
    u = lambda r, mm: bool(p.loc[(r, pd.Timestamp(mm)), "usable"])  # noqa: E731
    s = lambda r, mm: int(p.loc[(r, pd.Timestamp(mm)), "segment"])  # noqa: E731
    assert [u("Q1", mm) for mm in ("2025-05-01", "2025-06-01", "2025-07-01", "2025-08-01")] == [True, False, False, True]
    assert s("Q1", "2025-08-01") != s("Q1", "2025-05-01") and s("Q1", "2025-08-01") == s("Q1", "2025-11-01")
    assert [u("Q2", mm) for mm in ("2025-07-01", "2025-08-01", "2025-09-01", "2025-10-01")] == [True, False, False, True]
    assert s("Q2", "2025-07-01") == s("Q2", "2025-03-01") and s("Q2", "2025-10-01") != s("Q2", "2025-07-01")
    assert p.loc["Q3", "usable"].all() and p.loc["Q3", "segment"].nunique() == 1
    t = _table()[_table()["route"].isin(routes_)]
    others = [b for b in _frozen() if b["event"] != FROZEN_EVENT]
    assert queens.verify_panel(p.reset_index(), t, others) == []
    wrong = t.assign(break_months=["2025-06;2025-07", "", ""])  # pretend Q2 had no break
    bad = queens.verify_panel(p.reset_index(), wrong, [])
    assert {(b["route"], b["month"]) for b in bad} == {("Q2", "2025-08"), ("Q2", "2025-09")}


# ---------------------------------------------------------------------------------------------------- fetch rules

def test_query_is_one_month_queens_locals():
    q = queens.pair_query(2025, 7)
    assert "year = 2025 AND month = 7" in q and "route_id like 'Q%'" in q and "not like 'QM%'" in q
    assert "sum(bus_trip_count)" in q and "GROUP BY" in q and f"LIMIT {queens.LIMIT}" in q


class _Resp:
    def __init__(self, status, payload=None):
        self.status_code, self.text, self._p = status, "refused", payload

    def json(self):
        return self._p


def test_stop_on_429_and_user_agent(tmp_path, monkeypatch):
    """Only data.ny.gov with the plain study User-Agent; on a 429 BLOCKED.txt is written and no further request
    is made."""
    import requests

    calls = []

    def fake_get(url, params=None, headers=None, timeout=None):
        calls.append((url, headers))
        return _Resp(429)

    monkeypatch.setattr(queens, "RAW", tmp_path)
    monkeypatch.setattr(queens, "PAUSE_S", 0)
    monkeypatch.setattr(queens, "_N_REQUESTS", 0)
    monkeypatch.setattr(requests, "get", fake_get)
    with pytest.raises(queens.Blocked):
        queens._get(queens.pair_query(2025, 4))
    assert (tmp_path / "BLOCKED.txt").exists()
    url, headers = calls[0]
    assert url.startswith("https://data.ny.gov/resource/") and headers == {"User-Agent": "nyc-bus-cameras-study"}
    with pytest.raises(queens.Blocked):
        queens._get(queens.pair_query(2025, 5))
    assert len(calls) == 1
