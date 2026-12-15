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
    (tmp_path / "STOP-DATA-NY-GOV").write_text("x", encoding="utf-8")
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
    txt = (tmp_path / "STOP-DATA-NY-GOV").read_text(encoding="utf-8")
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


# ------------------------------------------------------------------------------------------------ warning-month selection
# (breaker round 2, finding 5: rank stretches by issued records in the warning months s..f-1, outside both means)

def _meta_x1(**kw):
    return dict(route="X1", set="B", group="primary", program="ACE", f=T("2024-11-01"), s=T("2024-09-01"),
                borough="Brooklyn", cbd=False, breaks=[], censor_from=pd.NaT, **kw)


def _raw_warn(n100=200, n101=150, n102=10):
    """Warning-month (2024-09..10) issued records, placed so the ranking differs from _raw_viol's f..f+5 one."""
    north = lambda m: str(40.7 + _north(m))  # noqa: E731
    return pd.DataFrame([
        dict(bus_route_id="X1", stop_id="w1", bus_stop_latitude=north(20), bus_stop_longitude="-73.955",
             violation_type="MOBILE BUS STOP", n=str(n100)),  # stretch 100-101
        dict(bus_route_id="X1", stop_id="w2", bus_stop_latitude=north(-20), bus_stop_longitude="-73.945",
             violation_type="MOBILE DOUBLE PARKED", n=str(n101)),  # stretch 101-102
        dict(bus_route_id="X1", stop_id="w3", bus_stop_latitude=north(15), bus_stop_longitude="-73.935",
             violation_type="MOBILE BUS LANE", n=str(n102)),  # stretch 102-103
    ])


GAINS = [0.00, 0.01, 0.05, 0.03]
MILES = {"100": 0.5, "101": 0.75, "102": 1.0, "103": 1.25}


def _wmean(keys, vals):
    return sum(MILES[k] * vals[k] for k in keys) / sum(MILES[k] for k in keys)


def test_warning_selection_ranks_by_warning_months_not_f_to_f5():
    gain = dict(zip(["100", "101", "102", "103"], GAINS))
    raw = _raw_route(GAINS)
    # f..f+5 fines put 102-103 and 103-104 high; warning-month records put 100-101 and 101-102 high
    row_f, st_f = S.analyse_route(_meta_x1(), raw, _raw_viol(), raw_vw=_raw_warn())
    row_w, st_w = S.analyse_route(_meta_x1(), raw, _raw_viol(), raw_vw=_raw_warn(), selection="warning_mile")
    assert row_f["eligible"] and row_w["eligible"]
    assert row_w["warning_window"] == "2024-09..2024-10"
    gf, gw = st_f.set_index("from_id")["group"], st_w.set_index("from_id")["group"]
    assert list(gf.loc[["100", "101", "102", "103"]]) == ["low", "low", "high", "high"]
    assert list(gw.loc[["100", "101", "102", "103"]]) == ["high", "high", "low", "low"]
    w = st_w.set_index("from_id")
    assert list(w.loc[["100", "101", "102", "103"], "fines"]) == [200, 150, 10, 0]
    assert w.loc["100", "intensity"] == pytest.approx(200 / 0.5)
    # known answers: the frozen D_r and its mirror image under the warning ranking
    d_frozen = _wmean(["102", "103"], gain) - _wmean(["100", "101"], gain)
    assert row_f["D_w"] == pytest.approx(d_frozen)
    assert row_w["D_w"] == pytest.approx(-d_frozen)
    # the frozen run also reports every selection's D_r on the same stretches
    assert row_f["D_w_warning_mile"] == pytest.approx(row_w["D_w"])
    assert row_f["D_w_frozen"] == pytest.approx(row_f["D_w"])
    assert row_f["share_stretches_same_group_frozen_vs_warning_trip_mile"] == pytest.approx(0.0)
    # the warning months never enter a mean, so the deltas are the same under both selections
    assert list(st_f["delta"]) == pytest.approx(list(st_w["delta"]))
    assert row_w["warn_fines_own_total"] == 360 and row_w["fines_own_total"] == 755


def test_trip_mile_normalisation_uses_window_trips_and_falls_back():
    raw = _raw_route(GAINS)
    warn = raw["year"].eq("2024") & raw["month"].isin(["9", "10"])
    # 100-101 runs 10,000 trips a month in the warning months (others 1,000): exposure, not blocking
    m100 = warn & raw["timepoint_stop_id"].eq("100")
    for c in ("dist_x_trips", "min_x_trips", "trips"):
        raw.loc[m100, c] = (raw.loc[m100, c].astype(float) * 10).astype(str)
    # 103-104 has no rows in the warning months: its trips fall back to its mean over the used months (1,000)
    raw = raw[~(warn & raw["timepoint_stop_id"].eq("103"))].copy()
    vw = _raw_warn(n100=200, n101=150, n102=60)
    row_m, st_m = S.analyse_route(_meta_x1(), raw, _raw_viol(), raw_vw=vw, selection="warning_mile")
    row_t, st_t = S.analyse_route(_meta_x1(), raw, _raw_viol(), raw_vw=vw, selection="warning_trip_mile")
    t = st_t.set_index("from_id")
    assert t.loc["100", "trips_warn"] == pytest.approx(10000) and t.loc["103", "trips_warn"] == pytest.approx(1000)
    assert row_t["n_trips_fallback_warn"] == 1
    # records per 1,000 trip-miles = 1000 * records / (mean monthly trips * 2 warning months * miles)
    assert t.loc["100", "intensity"] == pytest.approx(1000 * 200 / (10000 * 2 * 0.5))  # 20
    assert t.loc["101", "intensity"] == pytest.approx(1000 * 150 / (1000 * 2 * 0.75))  # 100
    assert t.loc["102", "intensity"] == pytest.approx(1000 * 60 / (1000 * 2 * 1.0))    # 30
    assert t.loc["103", "intensity"] == pytest.approx(0.0)
    # per mile 100-101 is high (400 per mile); per trip-mile it drops to low and 102-103 rises
    gm = st_m.set_index("from_id")["group"]
    assert list(gm.loc[["100", "101", "102", "103"]]) == ["high", "high", "low", "low"]
    assert list(t.loc[["100", "101", "102", "103"], "group"]) == ["low", "high", "high", "low"]
    gain = dict(zip(["100", "101", "102", "103"], GAINS))
    assert row_t["D_w"] == pytest.approx(_wmean(["101", "102"], gain) - _wmean(["100", "103"], gain))
    # f..f+5 trips are all 1,000, so the frozen trip-mile ranking equals the frozen per-mile one
    assert list(t["group_frozen_trip_mile"]) == list(t["group_frozen"])


def test_warning_selection_needs_warning_counts():
    row, st = S.analyse_route(_meta_x1(), _raw_route(GAINS), _raw_viol(), raw_vw=None, selection="warning_trip_mile")
    assert not row["eligible"] and st is None and "warning-month" in row["reason"]
    # the frozen selection does not need them; the warning columns are then empty
    row, st = S.analyse_route(_meta_x1(), _raw_route(GAINS), _raw_viol(), raw_vw=None)
    assert row["eligible"] and np.isnan(row["D_w_warning_trip_mile"]) and st["fines_warn"].isna().all()
    with pytest.raises(ValueError):
        S.analyse_route(_meta_x1(), _raw_route(GAINS), _raw_viol(), selection="nonsense")


def test_pull_warning_violations_query_window_labels_and_user_agent(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "CACHE", tmp_path)
    calls = []

    def fake_soql(dataset, query, user_agent=None):
        calls.append((dataset, query, user_agent))
        return [dict(bus_route_id="B35", stop_id="1", bus_stop_latitude="40.6", bus_stop_longitude="-73.9",
                     violation_type="MOBILE BUS STOP", n="7")]

    monkeypatch.setattr(S, "soql", fake_soql)
    meta = dict(route="B35", s=T("2024-09-01"), f=T("2024-11-01"))
    v = S.pull_warning_violations(meta)
    assert len(v) == 1 and S.warning_violation_path(meta).name == "violwarn_B35_2024-09_2024-11.csv"
    ds, q, ua = calls[0]
    assert ds == "kh8p-hcbm" and ua == "nyc-bus-cameras-study"
    assert "first_occurrence >= '2024-09-01T00:00:00' AND first_occurrence < '2024-11-01T00:00:00'" in q
    assert "bus_route_id IN ('B35', 'S46')" in q and "violation_status = 'VIOLATION ISSUED'" in q
    assert q == S.violation_query(["B35", "S46"], T("2024-09-01"), T("2024-11-01"))  # same form as f..f+5
    side = S.warning_violation_path(meta).with_suffix(".json").read_text(encoding="utf-8")
    assert "nyc-bus-cameras-study" in side
    S.pull_warning_violations(meta)  # cached: no second request
    assert len(calls) == 1


def test_http_get_sends_the_given_user_agent(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "STOP_FILE", tmp_path / "STOP-DATA-NY-GOV")
    monkeypatch.setattr(S, "OTHER_BLOCK_FILES", ())
    monkeypatch.setattr(S, "SLEEP_S", 0.0)
    seen = []

    class R:
        status_code = 200
        content = b"ok"

    class Sess:
        headers = {}

        def get(self, url, params=None, timeout=None, headers=None):
            seen.append(headers)
            return R()

    monkeypatch.setattr(S, "_session", Sess())
    assert S.http_get("https://data.ny.gov/resource/kh8p-hcbm.csv", user_agent="nyc-bus-cameras-study") == b"ok"
    assert seen == [{"User-Agent": "nyc-bus-cameras-study"}]


def test_pull_all_stops_on_429_and_lists_routes_not_done(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "CACHE", tmp_path)
    monkeypatch.setattr(S, "pull_stretches", lambda meta: pd.DataFrame())
    monkeypatch.setattr(S, "pull_violations", lambda meta: pd.DataFrame())
    done = []

    def fake_warn(meta):
        if done:
            raise S.SourceBlocked("HTTP 429 from https://data.ny.gov/...")
        done.append(meta["route"])
        return pd.DataFrame()

    monkeypatch.setattr(S, "pull_warning_violations", fake_warn)
    rows = [dict(route=r, set="B", f=T("2024-11-01"), s=T("2024-09-01"), breaks=[], cbd=False, censor_from=pd.NaT)
            for r in ("R1", "R2", "R3")]
    status = S.pull_all(pd.DataFrame(rows), log=lambda *a: None)
    assert status["warning_pulled"] == ["R1"] and status["warning_not_pulled"] == ["R2", "R3"]
    assert "429" in status["blocked"]


# ------------------------------------------------------------------------------------------------ dataset switch (finding 10)

def test_same_dataset_window_keeps_months_of_fs_dataset():
    meta = dict(f=T("2024-11-01"), breaks=[], cbd=False, censor_from=pd.NaT)
    al = S.route_window(meta, same_dataset=True)
    assert all(m < T("2025-01-01") for m in al.values()) and S.window_counts(al) == (9, 2)
    meta = dict(f=T("2025-11-01"), breaks=[], cbd=False, censor_from=pd.NaT)
    al = S.route_window(meta, same_dataset=True)
    assert all(m >= T("2025-01-01") for m in al.values()) and S.window_counts(al) == (7, 12)
    assert S.stretch_dataset(T("2024-12-01")) == "58t6-89vi" and S.stretch_dataset(T("2025-01-01")) == "kufs-yh3x"


def test_switch_link_removes_level_jump():
    month_of = {0: T("2024-11-01"), 1: T("2024-12-01"), 2: T("2025-01-01"), 3: T("2025-02-01"), 4: T("2025-03-01")}
    piv = pd.DataFrame({0: [0.0, np.nan], 1: [0.0, 0.2], 2: [0.1, 0.3], 3: [0.1, 0.3], 4: [0.15, 0.3]},
                       index=["a", "b"])
    out, jump = S.switch_link(piv, month_of)
    assert jump.loc["a"] == pytest.approx(0.1) and jump.loc["b"] == pytest.approx(0.1)
    assert list(out.loc["a"]) == pytest.approx([0.0, 0.0, 0.0, 0.0, 0.05])
    # a window inside one dataset is left alone
    same, none = S.switch_link(piv[[0, 1]], month_of)
    assert none is None and same.equals(piv[[0, 1]])


def test_dataset_switch_artefact_and_level_linked_check():
    # no real gains; from 2025-01 stretch 102-103 reads 8% faster (a dataset artefact)
    raw = _raw_route([0, 0, 0, 0])
    art = raw["timepoint_stop_id"].eq("102") & raw["year"].eq("2025")
    raw.loc[art, "min_x_trips"] = (raw.loc[art, "min_x_trips"].astype(float) / math.exp(0.08)).astype(str)
    row, _ = S.analyse_route(_meta_x1(), raw, _raw_viol())
    assert row["n_post_months_kufs_yh3x"] == 10 and row["n_pre_months_kufs_yh3x"] == 0
    assert row["D_w"] == pytest.approx(1.0 * 0.08 * 10 / 12 / 2.25)  # the artefact passes into D_r
    row2, st2 = S.analyse_route(_meta_x1(), raw, _raw_viol(), link_switch=True)
    assert row2["switch_linked"] and row2["D_w"] == pytest.approx(0.0, abs=1e-12)
    assert st2.set_index("from_id").loc["102", "switch_jump"] == pytest.approx(0.08)
    row3, _ = S.analyse_route(_meta_x1(), raw, _raw_viol(), same_dataset=True)
    assert not row3["eligible"] and "2 post" in row3["reason"]
    row4, _ = S.analyse_route(_meta_x1(), raw, _raw_viol(), same_dataset=True, min_months=2)
    assert row4["eligible"] and row4["n_post_months"] == 2 and row4["D_w"] == pytest.approx(0.0, abs=1e-12)


def test_few_routes_guard_drops_point_intervals():
    one = {"n_routes": 1, "headline_D_mile_weighted": {"est_log": 0.01, "lo_log": 0.01, "hi_log": 0.01,
                                                      "est_pct": 1.0, "lo_pct": 1.0, "hi_pct": 1.0}}
    g = S.few_routes_guard(one)
    assert g["headline_D_mile_weighted"] is None and g["single_route_values"]["headline_D_mile_weighted"]["est_pct"] == 1.0
    two = {"n_routes": 2, "headline_D_mile_weighted": {"est_log": 0.0}}
    assert S.few_routes_guard(two) is two


def test_low_trip_variant_stretches_dropped_check():
    raw = _raw_route(GAINS)
    # 103-104 is a short-turn variant: 100 trips a month instead of 1,000 (y unchanged)
    v = raw["timepoint_stop_id"].eq("103")
    for c in ("dist_x_trips", "min_x_trips", "trips"):
        raw.loc[v, c] = (raw.loc[v, c].astype(float) / 10).astype(str)
    row, st = S.analyse_route(_meta_x1(), raw, _raw_viol())
    assert row["n_stretches_low_trips"] == 1 and row["n_stretches_used"] == 4
    row2, st2 = S.analyse_route(_meta_x1(), raw, _raw_viol(), min_rel_trips=S.LOW_TRIP_SHARE)
    assert row2["n_stretches_used"] == 3 and "103" not in set(st2["from_id"])
