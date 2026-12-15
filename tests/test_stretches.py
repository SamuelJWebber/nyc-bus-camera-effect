"""Fixture tests for nbc.stretches (SPEC section 13). No network."""
import math

import numpy as np
import pandas as pd
import pytest

import nbc.stretches as S

T = pd.Timestamp


# ------------------------------------------------------------------------------------------------ geometry

def test_local_xy_scale():
    x, y = S.local_xy(40.701, -73.9, 40.7, -73.9)
    assert y == pytest.approx(111.195, rel=1e-3)  # 0.001 deg latitude ~ 111.2 m
    x, y = S.local_xy(40.7, -73.899, 40.7, -73.9)
    assert x == pytest.approx(111.195 * math.cos(math.radians(40.7)), rel=1e-3)
    assert y == pytest.approx(0.0)


def test_point_segment_distance_cases():
    # perpendicular foot inside the segment
    assert S.point_segment_distance(5, 3, 0, 0, 10, 0) == pytest.approx(3.0)
    # beyond the end: distance to the end point, not to the infinite line
    assert S.point_segment_distance(13, 4, 0, 0, 10, 0) == pytest.approx(5.0)
    assert S.point_segment_distance(-3, -4, 0, 0, 10, 0) == pytest.approx(5.0)
    # degenerate segment (both timepoints equal)
    assert S.point_segment_distance(3, 4, 0, 0, 0, 0) == pytest.approx(5.0)
    # vectorised over segments
    d = S.point_segment_distance(0, 1, np.array([0, 5]), np.array([0, 5]), np.array([10, 6]), np.array([0, 5]))
    assert d == pytest.approx([1.0, math.hypot(5, 4)])


def _segs():
    # two eastbound stretches along latitude 40.70 and one westbound copy of the first, ~1.7 km each
    return pd.DataFrame([
        dict(key="E|1|2", direction="E", lat0=40.70, lon0=-73.96, lat1=40.70, lon1=-73.94),
        dict(key="E|2|3", direction="E", lat0=40.70, lon0=-73.94, lat1=40.70, lon1=-73.92),
        dict(key="W|2|1", direction="W", lat0=40.7003, lon0=-73.94, lat1=40.7003, lon1=-73.96),
    ])


def _north(m):  # degrees of latitude for m metres
    return m / 111195.0


def test_nearest_assignment_and_150m_cutoff():
    pts = pd.DataFrame([
        dict(stop_id="a", lat=40.70 - _north(20), lon=-73.95, n=10),   # 20 m south of E|1|2 -> E|1|2
        dict(stop_id="b", lat=40.70 - _north(60), lon=-73.93, n=5),    # 60 m south of E|2|3
        dict(stop_id="c", lat=40.70 - _north(149), lon=-73.93, n=3),   # 149 m: inside the cut-off
        dict(stop_id="d", lat=40.70 - _north(151), lon=-73.93, n=7),   # 151 m: outside
        dict(stop_id="e", lat=40.70 + _north(30), lon=-73.95, n=2),    # nearer the westbound line (33 m north)
        dict(stop_id="f", lat=np.nan, lon=np.nan, n=4),                # no coordinates
    ])
    a = S.assign_points(pts, _segs()).set_index("stop_id")
    assert a.loc["a", "key"] == "E|1|2"
    assert a.loc["b", "key"] == "E|2|3"
    assert a.loc["c", "key"] == "E|2|3"
    assert a.loc["c", "dist_m"] == pytest.approx(149, abs=0.5)
    assert pd.isna(a.loc["d", "key"]) and a.loc["d", "dist_m"] == pytest.approx(151, abs=0.5)
    assert a.loc["e", "key"] == "W|2|1"  # nearest of either direction
    assert pd.isna(a.loc["f", "key"])


def test_direction_pooled_assignment_gives_each_direction():
    pts = pd.DataFrame([dict(stop_id="a", lat=40.70 - _north(20), lon=-73.95, n=10)])
    a = S.assign_points(pts, _segs(), by_direction=True)
    assert sorted(a["key"]) == ["E|1|2", "W|2|1"]


# ------------------------------------------------------------------------------------------------ split and D_r

def _route_table():
    return pd.DataFrame(dict(key=list("ABCD"), intensity=[0.0, 1.0, 5.0, 10.0], delta=[0.00, 0.01, 0.05, 0.07],
                             delta_pre=[0.01, 0.0, 0.01, 0.0], miles=[1.0, 3.0, 1.0, 3.0]))


def test_split_high_low_and_ties():
    t = _route_table()
    assert list(S.split_high_low(t["intensity"])) == ["low", "low", "high", "high"]
    # ties at the median go to low; a 3-stretch route puts the median stretch in low
    assert list(S.split_high_low(pd.Series([0.0, 0.0, 0.0, 2.0]))) == ["low", "low", "low", "high"]
    assert list(S.split_high_low(pd.Series([1.0, 2.0, 3.0]))) == ["low", "low", "high"]


def test_route_statistic_known_answer():
    t = _route_table()
    t["group"] = S.split_high_low(t["intensity"])
    # weighted: high (1*.05 + 3*.07)/4 = .065, low (1*0 + 3*.01)/4 = .0075
    assert S.route_statistic(t, "delta", "miles") == pytest.approx(0.065 - 0.0075)
    # unweighted: .06 - .005
    assert S.route_statistic(t, "delta", None) == pytest.approx(0.055)
    # placebo column: high (1*.01 + 3*0)/4 = .0025, low (1*.01 + 0)/4 = .0025
    assert S.route_statistic(t, "delta_pre", "miles") == pytest.approx(0.0)
    # no high stretch -> nan
    t2 = t.assign(group="low")
    assert np.isnan(S.route_statistic(t2, "delta", "miles"))


def test_demeaned_slope_ignores_route_levels():
    rows = []
    for r, level in (("R1", 0.5), ("R2", -0.3)):
        for x in (0.0, 1.0, 2.0, 4.0):
            rows.append(dict(route=r, log1p_intensity=x, delta=level + 0.02 * x))
    assert S.demeaned_slope(pd.DataFrame(rows)) == pytest.approx(0.02)


def test_bootstrap_is_seeded_and_degenerate_when_routes_equal():
    vals = {"a": 0.01, "b": 0.03, "c": -0.02, "d": 0.00}
    stat = lambda rs: float(np.mean([vals[r] for r in rs]))  # noqa: E731
    b1 = S.bootstrap_routes(list(vals), stat, n_boot=199)
    b2 = S.bootstrap_routes(list(vals), stat, n_boot=199)
    assert b1 == b2 and b1["est"] == pytest.approx(0.005) and b1["lo"] < b1["est"] < b1["hi"]
    same = S.bootstrap_routes(["a", "a2"], lambda rs: 0.01, n_boot=50)
    assert same["lo"] == same["hi"] == pytest.approx(0.01)


# ------------------------------------------------------------------------------------------------ windows

QUEENS = [T("2025-06-01"), T("2025-07-01"), T("2025-08-01"), T("2025-09-01")]


def test_window_queens_f_before_break_truncates_post():
    al = S.allowed_window(T("2024-11-01"), QUEENS, cbd=False, data_end=T("2026-11-01"))
    pre, post = S.window_counts(al)
    assert pre == 9 and post == 7  # post e = 0..6 = 2024-11 .. 2025-05
    assert max(m for e, m in al.items() if e >= 0) == T("2025-05-01")
    assert all(m not in QUEENS for m in al.values())


def test_window_queens_f_after_break_starts_pre_at_2025_10():
    al = S.allowed_window(T("2026-04-01"), QUEENS, cbd=False, data_end=T("2026-11-01"))
    pre_months = sorted(m for e, m in al.items() if -12 <= e <= -4)
    assert pre_months == [T("2025-10-01"), T("2025-11-01"), T("2025-12-01")]
    assert S.window_counts(al) == (3, 8)  # post 2026-04 .. 2026-11 (data end)
    # f inside the dropped window: nothing usable
    assert S.allowed_window(T("2025-07-01"), QUEENS, data_end=T("2026-11-01")) == {}


def test_window_cbd_fare_free_and_data_start():
    # CBD route: months from 2025-01 dropped
    al = S.allowed_window(T("2024-11-01"), (), cbd=True, data_end=T("2026-11-01"))
    assert S.window_counts(al) == (9, 2)
    # fare-free pilot route with f after the 2024-09 boundary: the whole pre window is in the pilot segment
    al = S.allowed_window(T("2024-11-01"), [T("2023-09-01"), T("2024-09-01")], data_end=T("2026-11-01"))
    assert S.window_counts(al) == (0, 12)
    # stretch data start 2023-01
    al = S.allowed_window(T("2023-06-01"), (), data_end=T("2026-11-01"))
    assert S.window_counts(al) == (2, 12)


def test_route_window_applies_ace_censor():
    meta = dict(f=T("2024-01-01"), breaks=QUEENS, cbd=False, censor_from=T("2024-06-01"))
    assert S.window_counts(S.route_window(meta, True)) == (9, 5)
    assert S.window_counts(S.route_window(meta, False)) == (9, 12)


# ------------------------------------------------------------------------------------------------ whole route (hand-made)

def _raw_route(gains):
    """Raw aggregate rows for 4 eastbound stretches over 2023-11 .. 2025-10 (f = 2024-11)."""
    keys = [("100", "101", -73.96, -73.95), ("101", "102", -73.95, -73.94),
            ("102", "103", -73.94, -73.93), ("103", "104", -73.93, -73.92)]
    rows = []
    for m in pd.period_range("2023-11", "2025-10", freq="M"):
        e = (m - pd.Period("2024-11", "M")).n
        for i, (a, b, lon0, lon1) in enumerate(keys):
            miles = 0.5 + 0.25 * i
            speed = 0.1 * (1 + 0.1 * i)  # miles per minute
            if e >= 0:
                speed *= math.exp(gains[i])
            trips = 1000
            rows.append(dict(route_id="X1", direction="E", timepoint_stop_id=a, next_timepoint_stop_id=b,
                             year=str(m.year), month=str(m.month), dist_x_trips=str(miles * trips),
                             min_x_trips=str(miles / speed * trips), trips=str(trips), n_rows="60",
                             road_distance_min=str(miles), road_distance_max=str(miles), lat0="40.7", lon0=str(lon0),
                             lat1="40.7", lon1=str(lon1), name0=f"S{a}", name1=f"S{b}"))
    # a fifth stretch present in only 6 of 24 months (route change): must be dropped by the 80% rule
    for m in pd.period_range("2023-11", "2024-04", freq="M"):
        rows.append(dict(route_id="X1", direction="E", timepoint_stop_id="900", next_timepoint_stop_id="901",
                         year=str(m.year), month=str(m.month), dist_x_trips="500", min_x_trips="5000", trips="1000",
                         n_rows="60", road_distance_min="0.5", road_distance_max="0.5", lat0="40.8", lon0="-73.9",
                         lat1="40.8", lon1="-73.89", name0="Z0", name1="Z1"))
    return pd.DataFrame(rows)


def _raw_viol():
    north = lambda m: str(40.7 + _north(m))  # noqa: E731
    return pd.DataFrame([
        dict(bus_route_id="X1", stop_id="s1", bus_stop_latitude=north(30), bus_stop_longitude="-73.935",
             violation_type="MOBILE BUS STOP", n="400"),   # stretch 102-103
        dict(bus_route_id="X1", stop_id="s2", bus_stop_latitude=north(-40), bus_stop_longitude="-73.925",
             violation_type="MOBILE DOUBLE PARKED", n="300"),  # stretch 103-104
        dict(bus_route_id="X1", stop_id="s3", bus_stop_latitude=north(10), bus_stop_longitude="-73.955",
             violation_type="MOBILE BUS LANE", n="5"),  # stretch 100-101
        dict(bus_route_id="X1", stop_id="s4", bus_stop_latitude=north(500), bus_stop_longitude="-73.94",
             violation_type="MOBILE BUS LANE", n="50"),  # 500 m off: unassigned
    ])


def test_analyse_route_known_answer():
    gains = [0.00, 0.01, 0.05, 0.03]  # high-violation stretches (102-103, 103-104) gain 5% and 3%
    meta = dict(route="X1", set="B", group="primary", program="ACE", f=T("2024-11-01"), borough="Brooklyn",
                cbd=False, breaks=[], censor_from=pd.NaT)
    row, st = S.analyse_route(meta, _raw_route(gains), _raw_viol())
    assert row["eligible"], row
    assert row["n_pre_months"] == 9 and row["n_post_months"] == 12
    assert row["n_stretches_all"] == 5 and row["n_stretches_dropped_presence"] == 1
    assert row["fines_own_total"] == 755 and row["fines_own_unassigned"] == 50
    assert row["unassigned_share_own"] == pytest.approx(50 / 755)
    st = st.set_index("from_id")
    assert list(st.loc[["100", "101", "102", "103"], "group"]) == ["low", "low", "high", "high"]
    assert st.loc["102", "fines"] == 400 and st.loc["103", "fines"] == 300 and st.loc["101", "fines"] == 0
    assert st.loc["102", "delta"] == pytest.approx(0.05)
    miles = {"100": 0.5, "101": 0.75, "102": 1.0, "103": 1.25}
    high = (1.0 * 0.05 + 1.25 * 0.03) / 2.25
    low = (0.5 * 0.0 + 0.75 * 0.01) / 1.25
    assert row["D_w"] == pytest.approx(high - low)
    assert row["D_u"] == pytest.approx(0.04 - 0.005)
    assert row["D_pre_w"] == pytest.approx(0.0, abs=1e-12)  # no change before f
    assert st.loc["101", "miles"] == pytest.approx(miles["101"])


def test_analyse_route_queens_break_limits_post_months():
    meta = dict(route="X1", set="B", group="primary", program="ACE", f=T("2024-11-01"), borough="Queens",
                cbd=False, breaks=QUEENS, censor_from=pd.NaT)
    row, st = S.analyse_route(meta, _raw_route([0, 0, 0.05, 0.05]), _raw_viol())
    assert row["eligible"] and row["n_post_months"] == 7 and row["post_months"] == "2024-11..2025-05"


def test_analyse_route_too_few_months_is_ineligible():
    meta = dict(route="X1", set="B", group="primary", program="ACE", f=T("2024-11-01"), borough="Manhattan",
                cbd=True, breaks=[], censor_from=pd.NaT)
    row, st = S.analyse_route(meta, _raw_route([0, 0, 0, 0]), _raw_viol())
    assert not row["eligible"] and st is None and "2 post" in row["reason"]


# ------------------------------------------------------------------------------------------------ request rules

def test_http_refuses_other_hosts_and_stop_file(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "STOP_FILE", tmp_path / "STOP-DATA-NY-GOV")
    monkeypatch.setattr(S, "OTHER_BLOCK_FILES", ())
    with pytest.raises(ValueError):
        S.http_get("https://example.com/x")
    (tmp_path / "STOP-DATA-NY-GOV").write_text("x")
    with pytest.raises(S.SourceBlocked):
        S.http_get("https://data.ny.gov/resource/kh8p-hcbm.csv")


def test_http_429_writes_stop_file(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "STOP_FILE", tmp_path / "STOP-DATA-NY-GOV")
    monkeypatch.setattr(S, "OTHER_BLOCK_FILES", ())
    monkeypatch.setattr(S, "SLEEP_S", 0.0)

    class R:
        status_code = 429
        text = "Too Many Requests"
        url = "https://data.ny.gov/resource/kh8p-hcbm.csv?x"
        content = b""

    class Sess:
        headers = {}

        def get(self, url, params=None, timeout=None):
            return R()

    monkeypatch.setattr(S, "_session", Sess())
    with pytest.raises(S.SourceBlocked):
        S.http_get("https://data.ny.gov/resource/kh8p-hcbm.csv")
    txt = (tmp_path / "STOP-DATA-NY-GOV").read_text()
    assert "HTTP 429" in txt and "UTC" in txt
    with pytest.raises(S.SourceBlocked):  # and nothing more is requested
        S.http_get("https://data.ny.gov/resource/kh8p-hcbm.csv")


def test_user_agent_is_plain():
    assert S.USER_AGENT == "nyc-bus-cameras research"


def test_presence_counts_only_pre_and_post_months_and_path_change_flag():
    raw = _raw_route([0.0, 0.01, 0.05, 0.03])
    # stretch 100-101 missing in the warning months e = -3..-1 (2024-08..10): still present in 100% of used months
    warn = raw["timepoint_stop_id"].eq("100") & raw["year"].eq("2024") & raw["month"].isin(["8", "9", "10"])
    raw = raw[~warn].copy()
    # stretch 101-102 changes path (road distance +30%) from 2025-03: flagged, kept unless drop_path_change
    late = raw["timepoint_stop_id"].eq("101") & raw["year"].eq("2025") & raw["month"].astype(int).ge(3)
    raw.loc[late, "dist_x_trips"] = (raw.loc[late, "dist_x_trips"].astype(float) * 1.3).astype(str)
    raw.loc[late, "min_x_trips"] = (raw.loc[late, "min_x_trips"].astype(float) * 1.3).astype(str)
    meta = dict(route="X1", set="B", group="primary", program="ACE", f=T("2024-11-01"), borough="Brooklyn",
                cbd=False, breaks=[], censor_from=pd.NaT)
    row, st = S.analyse_route(meta, raw, _raw_viol())
    st = st.set_index("from_id")
    assert st.loc["100", "presence"] == pytest.approx(1.0)
    assert bool(st.loc["101", "path_change"]) and not bool(st.loc["102", "path_change"])
    assert row["n_stretches_used"] == 4 and row["n_stretches_path_change"] == 1
    row2, st2 = S.analyse_route(meta, raw, _raw_viol(), drop_path_change=True)
    assert row2["n_stretches_used"] == 3 and "101" not in set(st2["from_id"])
