"""Tests for nbc.corridors (robustness R13, added after the SPEC v1 freeze).

Fixture tests for street-name normalisation and the chord geometry, and known route-street cases pinned on the real
files (data/route_segments.csv.gz, data/external/dot_bus_lanes.csv): routes that must match and routes that must not.
"""
import math
import re

import numpy as np
import pandas as pd
import pytest

from nbc import corridors as C
from nbc import study

# ------------------------------------------------------------------------------------------------ normalisation


@pytest.mark.parametrize("raw,boro,key", [
    ("EAST 14 STREET", "Manhattan", "14 ST"),
    ("W 14 ST", "Manhattan", "14 ST"),
    ("1 AVENUE", "Manhattan", "1 AV"),
    ("First Avenue", "Manhattan", "1 AV"),
    ("1ST AVE", "Manhattan", "1 AV"),
    ("181st St", "Manhattan", "181 ST"),
    ("AVENUE OF THE AMERICAS", "Manhattan", "6 AV"),
    ("F D R DRIVE", "Manhattan", "FDR DR"),
    ("FDR DR", "Manhattan", "FDR DR"),
    ("NOSTRAND AVENUE", "Brooklyn", "NOSTRAND AV"),
    ("Kings Highway", "Brooklyn", "KINGS HWY"),
    ("KINGS HY", "Brooklyn", "KINGS HWY"),
    ("ROCKAWAY PY", "Brooklyn", "ROCKAWAY PKWY"),
    ("AVENUE X", "Brooklyn", "AV X"),
    ("MC DONALD AV", "Brooklyn", "MCDONALD AV"),
    ("FLATBUSH AVENUE EXTENSION", "Brooklyn", "FLATBUSH AV EXT"),
    ("EAST FORDHAM ROAD", "Bronx", "FORDHAM RD"),
    ("W FORDHAM RD", "Bronx", "FORDHAM RD"),
    ("E 161st St", "Bronx", "161 ST"),
    ("PELHAM PARKWAY SOUTH", "Bronx", "PELHAM PKWY"),
    ("PELHAM PKY S", "Bronx", "PELHAM PKWY"),
    ("MERRICK BL", "Queens", "MERRICK BLVD"),
    ("HOYT AVENUE NORTH", "Queens", "HOYT AV"),
    ("B 104 ST", "Queens", "BEACH 104 ST"),
    ("Beach 59th St", "Queens", "BEACH 59 ST"),
    ("HYLAN BL", "Staten Island", "HYLAN BLVD"),
    ("ST NICHOLAS AV", "Manhattan", "SAINT NICHOLAS AV"),
])
def test_normalise_street(raw, boro, key):
    assert C.normalise_street(raw, boro) == key


def test_normalisation_keeps_different_streets_apart():
    """Brooklyn's E 14 St is not 14 St (Park Slope); East and West Broadway and East and West End Ave are different
    Manhattan streets; Brooklyn's Malcolm X Blvd is not Lenox Ave; a street called South St keeps its name."""
    n = C.normalise_street
    assert n("E 14 ST", "Brooklyn") != n("14 ST", "Brooklyn")
    assert n("E NEW YORK AV", "Brooklyn") != n("NEW YORK AV", "Brooklyn")
    assert n("EAST BROADWAY", "Manhattan") != n("BROADWAY", "Manhattan")
    assert n("W BROADWAY", "Manhattan") != n("BROADWAY", "Manhattan")
    assert n("EAST END AV", "Manhattan") != n("WEST END AV", "Manhattan")
    assert n("MALCOLM X BLVD", "Manhattan") == "LENOX AV"
    assert n("MALCOLM X BLVD", "Brooklyn") == "MALCOLM X BLVD"
    assert n("SOUTH ST", "Manhattan") == "SOUTH ST"


def test_stop_streets():
    assert C.stop_streets("1 AV/E 14 ST", "Manhattan") == {"1 AV", "14 ST"}
    assert C.stop_streets("1 AV/ E 97 ST", "Manhattan") == {"1 AV", "97 ST"}
    assert C.stop_streets("80 ST & MYRTLE AV", "Queens") == {"80 ST", "MYRTLE AV"}
    assert C.stop_streets("QUINTIN RD\\CONEY ISLAND AV", "Brooklyn") == {"QUINTIN RD", "CONEY ISLAND AV"}
    assert C.stop_streets(None) == set()


def test_fixed_camera_list_is_docs_dates_section_6():
    """The hard-coded corridor list is the one in docs/DATES.md section 6 (asterisks dropped), borough by borough."""
    text = (study.ROOT / "docs" / "DATES.md").read_text(encoding="utf-8")
    block = text.split("**NYC DOT fixed (stationary) bus-lane cameras**", 1)[1].split("Consequence:", 1)[0]
    items = re.findall(r"^- (.+?)(?=^- |\Z)", block, flags=re.M | re.S)
    listed = {}
    for it in items:
        head, rest = it.split(":", 1)
        listed[head.strip()] = [x.strip().rstrip("*") for x in " ".join(rest.split()).split(",")]
    for boro, names in C.FIXED_CAMERA_CORRIDORS.items():
        assert listed[boro] == names
    exp = next(v for k, v in listed.items() if k.startswith("Expansion announced 2020-08-07"))
    exp = " ".join(exp)  # "Lexington, Fifth, Third, Madison Aves and 42nd St; Rockaway Beach Blvd and Broadway ..."
    assert all(x in exp for x in ("Lexington", "Fifth", "Third", "Madison", "42nd St", "Rockaway Beach Blvd",
                                  "Rockaway Pkwy and Fulton St"))


# ------------------------------------------------------------------------------------------------ geometry


def test_chord_relation_and_cover():
    t, perp, dseg = C.chord_relation(0.0, 0.0, 100.0, 0.0, np.array([50.0, 150.0, -20.0]), np.array([10.0, 0.0, 5.0]))
    assert np.allclose(t, [0.5, 1.5, -0.2])
    assert np.allclose(perp, [10.0, 0.0, 5.0])
    assert np.allclose(dseg, [10.0, 50.0, math.hypot(20, 5)])
    assert C.interval_cover(np.array([0.0, 10.0, 50.0]), np.array([20.0, 30.0, 60.0]), 100.0) == pytest.approx(40.0)
    assert C.interval_cover(np.array([-10.0]), np.array([200.0]), 100.0) == pytest.approx(100.0)


def test_g_band():
    assert C.g_band(2000.0, 2000.0) == C.G_PERP_M  # straight
    assert C.G_PERP_M < C.g_band(2000.0, 2200.0) < C.G_PERP_MAX_M  # sqrt(3*2000*200/8) = 387
    assert C.g_band(2000.0, 2200.0) == pytest.approx(math.sqrt(3 * 2000 * 200 / 8))
    assert C.g_band(8000.0, 9000.0) == C.G_PERP_MAX_M


def test_g_assign_parallel_streets_compete():
    """Two parallel lane streets cover the whole chord; the nearer one wins every slice, the other is not matched."""
    L = 1000.0
    pos = np.arange(50.0, 1000.0, 100.0)
    n = len(pos)
    idx = np.arange(2 * n)
    out = list(C.g_assign(idx, np.concatenate([pos, pos]), np.full(2 * n, 50.0),
                          np.concatenate([np.full(n, 30.0), np.full(n, 250.0)]),
                          np.array(["NEAR ST"] * n + ["FAR ST"] * n), L))
    assert [k for k, _, _ in out] == ["NEAR ST"]
    assert out[0][2] == pytest.approx(1.0)
    assert out[0][1] == list(range(n))


def test_line_summary():
    lat0, lon0 = 40.7, -73.95
    dlon = 100.0 / C.KX  # 100 m east
    s = C.line_summary([[lon0, lat0], [lon0 + dlon, lat0], [lon0 + 2 * dlon, lat0]])
    assert s["length_m"] == pytest.approx(200.0, abs=0.1)
    assert s["mid_lon"] == pytest.approx(lon0 + dlon, abs=1e-6)
    assert s["bearing_deg"] == pytest.approx(0.0, abs=0.1)


def test_lanes_from_records_drops_geometry():
    rec = {"street": "1 AVENUE", "boro": "MAN", "segmentid": "0012345", "year1": "1982", "year2": "2010", "year3": "0",
           "shape_leng": "300.5", "sbs_route1": "M15",
           "the_geom": {"type": "MultiLineString", "coordinates": [[[-73.98, 40.73], [-73.979, 40.731]]]},
           "shape_le_1": {"type": "MultiLineString", "coordinates": [[[1, 2], [3, 4]]]}}
    df = C.lanes_from_records([rec])
    assert "the_geom" not in df.columns and "shape_le_1" not in df.columns
    assert df.loc[0, "year1"] == 1982 and df.loc[0, "year3"] == 0
    assert 40.73 < df.loc[0, "mid_lat"] < 40.731 and df.loc[0, "length_m"] > 0


def _lanes(rows):
    """rows: (street, boro, lat, lon, bearing, length, year1, sbs)"""
    df = pd.DataFrame(rows, columns=["street", "boro", "mid_lat", "mid_lon", "bearing_deg", "length_m", "year1",
                                     "sbs_route1"])
    df["segmentid"] = [f"{i:07d}" for i in range(len(df))]
    df["year2"] = 0
    df["year3"] = 0
    df["sbs_route2"] = None
    df["sbs_route3"] = None
    df["borough"] = df["boro"].map(C.DOT_BORO)
    df["key"] = [C.normalise_street(s, b) for s, b in zip(df["street"], df["borough"])]
    df["x"], df["y"] = C.to_xy(df["mid_lat"], df["mid_lon"])
    df["fixed_camera_street"] = [k in C.FIXED_KEYS.get(b, set()) for k, b in zip(df["key"], df["borough"])]
    df["expansion_2020_street"] = False
    return df


def _seg(route, a, b, alat, alon, blat, blon, miles, boro="Manhattan"):
    return dict(route=route, seg_id=0, source_month="2025-10", direction="N", stop_order=1, borough=boro,
                timepoint_stop_name=a, next_timepoint_stop_name=b, timepoint_stop_latitude=alat,
                timepoint_stop_longitude=alon, next_timepoint_stop_latitude=blat, next_timepoint_stop_longitude=blon,
                road_distance=miles)


def test_match_rules_on_a_fixture_grid():
    """A north-south chord of ~1.1 km. N: both names carry X AV, so X AV lanes near it are touched and nothing else is
    looked at. G: an unnamed chord picks up a parallel lane street 60 m away, not one 250 m away (narrow band), unless
    that one is named at an end of the segment and the segment winds (wide band, here ~300 m)."""
    dlat = 100.0 / C.KY
    dlon = 100.0 / C.KX
    lat0, lon0 = 40.75, -73.98
    near = [("X AVENUE", "MAN", lat0 + (i + 0.5) * dlat, lon0 + 0.6 * dlon, 90.0, 100.0, 2019, None) for i in range(10)]
    far = [("Y AVENUE", "MAN", lat0 + (i + 0.5) * dlat, lon0 + 2.5 * dlon, 90.0, 100.0, 2020, None) for i in range(10)]
    lanes = _lanes(near + far)
    rb = {"R1": "Manhattan"}
    n_seg = pd.DataFrame([_seg("R1", "X AV/E 1 ST", "X AV/E 11 ST", lat0, lon0 + 0.6 * dlon, lat0 + 10 * dlat,
                               lon0 + 0.6 * dlon, 0.62)])
    m = C.match_segments(n_seg, lanes, rb)
    assert list(zip(m["street"], m["rule"])) == [("X AV", "N")]
    assert m.loc[0, "n_lanes"] == 10 and m.loc[0, "lane_years"] == "2019"
    g_seg = pd.DataFrame([_seg("R1", "P ST/E 1 ST", "Q ST/E 11 ST", lat0, lon0, lat0 + 10 * dlat, lon0, 0.62)])
    m = C.match_segments(g_seg, lanes, rb)
    assert list(zip(m["street"], m["rule"])) == [("X AV", "G")]
    lanes_y = _lanes(far)  # only the street 250 m away
    assert C.match_segments(g_seg, lanes_y, rb).empty  # narrow band, not named
    named = pd.DataFrame([_seg("R1", "Y AV/E 1 ST", "Q ST/E 11 ST", lat0, lon0, lat0 + 10 * dlat, lon0, 0.77)])
    assert C.g_band(1000.0, 0.77 * C.MILE) > 250  # winding: 1.24 km of road on a 1 km chord
    m = C.match_segments(named, lanes_y, rb)  # and named at one end
    assert list(zip(m["street"], m["rule"])) == [("Y AV", "G")]


def test_cls_follows_spec_rule():
    assert C._cls(-0.02, -0.88, 1.02) == "no"
    assert C._cls(-1.0, -1.9, -0.1) == "no, slower"
    assert C._cls(0.87, -0.24, 2.47) == "cannot tell"
    assert C._cls(3.0, 1.0, 5.0).startswith("yes-sized")
    assert C._cls(1.5, 0.2, 2.8) == "cannot tell"


# ------------------------------------------------------------------------------------------------ real files

PINNED = ["M15+", "M14+", "Q44+", "BX12+", "B44+", "BX2", "B63", "Q24", "M104", "BX28", "Q69", "M101"]


@pytest.fixture(scope="module")
def real():
    if not C.LANES_CSV.exists():
        pytest.skip("data/external/dot_bus_lanes.csv not present")
    cfg = study.Config()
    speeds = study.load_speeds(cfg)
    starts = study.camera_starts(cfg)
    routes = study.build_routes(speeds, starts)
    rb = dict(zip(routes["route"], routes["borough"]))
    lanes = C.load_lanes()
    seg = C.load_segments()
    seg = seg[seg["route"].isin(PINNED)].reset_index(drop=True)
    m = C.match_segments(seg, lanes, rb)
    m0 = C.match_segments(seg, lanes, rb, use_labels=False)
    ev = study.build_events(starts, "AB")
    flags = C.route_flags(routes[routes["route"].isin(PINNED)], seg, m, ev).set_index("route")
    return dict(m=m, m0=m0, flags=flags, lanes=lanes)


def _streets(m, route, with_lanes=True):
    x = m[m["route"] == route]
    if with_lanes:
        x = x[x["n_lanes"] > 0]
    return set(x["street"])


def test_lane_file(real):
    ln = real["lanes"]
    assert len(ln) == 4068
    assert {"mid_lat", "mid_lon", "bearing_deg", "length_m", "year1", "year2", "year3"} <= set(ln.columns)
    assert not {"the_geom", "shape_le_1"} & set(ln.columns)
    assert ln["borough"].notna().all()


def test_known_routes_match(real):
    """Pinned by hand: M15+ on 1st and 2nd Ave, M14+ on 14th St, Q44+ on Main St, BX12+ on Fordham Rd, B44+ on
    Nostrand, Rogers and Bedford Ave; all of them fixed-camera corridors in their borough."""
    m, f = real["m"], real["flags"]
    assert {"1 AV", "2 AV"} <= _streets(m, "M15+")
    assert "14 ST" in _streets(m, "M14+")
    assert "MAIN ST" in _streets(m, "Q44+")
    assert "FORDHAM RD" in _streets(m, "BX12+")
    assert {"NOSTRAND AV", "ROGERS AV", "BEDFORD AV"} <= _streets(m, "B44+")
    assert "Manhattan:1 AV" in f.loc["M15+", "fixed_camera_corridors"]
    assert "Manhattan:14 ST" in f.loc["M14+", "fixed_camera_corridors"]
    assert "Queens:MAIN ST" in f.loc["Q44+", "fixed_camera_corridors"]
    assert "Bronx:FORDHAM RD" in f.loc["BX12+", "fixed_camera_corridors"]
    assert "Brooklyn:NOSTRAND AV" in f.loc["B44+", "fixed_camera_corridors"]
    assert "2021" in f.loc["Q44+", "bus_lane_years"].split(";")  # Main St busway


def test_known_routes_match_without_dot_labels(real):
    """Rules N and G alone (no DOT SBS labels) still find M15+, M14+, Q44+ and all three B44+ streets.
    BX12+'s Fordham Rd needs the label: no BX12+ timepoint names it and the chord runs up to 550 m off it."""
    m0 = real["m0"]
    assert {"1 AV", "2 AV"} <= _streets(m0, "M15+")
    assert "14 ST" in _streets(m0, "M14+")
    assert "MAIN ST" in _streets(m0, "Q44+")
    assert {"NOSTRAND AV", "ROGERS AV", "BEDFORD AV"} <= _streets(m0, "B44+")
    assert "FORDHAM RD" not in _streets(m0, "BX12+")


def test_known_routes_do_not_match(real):
    """Checked by hand. BX2 runs the Grand Concourse (no DOT lanes), not Webster Ave 300-500 m east; B63 runs Atlantic
    Ave, not Livingston St; M15+ goes down Water/South St, not Broadway. Q24 runs Broadway in Brooklyn, so it gets no
    Queens Broadway lanes or corridor. M104 runs Broadway on the Upper West Side, which has no bus lane: not a lane-confirmed fixed-camera corridor."""
    m, m0, f = real["m"], real["m0"], real["flags"]
    for mm in (m, m0):
        assert "WEBSTER AV" not in _streets(mm, "BX2")
        assert "LIVINGSTON ST" not in _streets(mm, "B63")
        assert "BROADWAY" not in _streets(mm, "M15+")
    assert not f.loc["BX2", "fixed_camera_corridor"]
    assert "Queens:BROADWAY" not in str(f.loc["Q24", "fixed_camera_corridors"])
    assert "BROADWAY" not in _streets(m, "Q24")
    assert not f.loc["M104", "fixed_camera_corridor"] and f.loc["M104", "fixed_camera_corridor_name_only"]


def test_bundling_classification(real):
    """R13d: lanes opened or changed in the first-fine year or the year before. BX28 (Gun Hill Rd 2023, first fine
    2024) and M101 (3rd Ave 2023) are bundled; Q69 (21st St 2022, first fine 2024) is not."""
    f = real["flags"]
    assert f.loc["BX28", "first_fine_month"].startswith("2024")
    assert f.loc["BX28", "lane_change_near_first_fine"]
    assert f.loc["M101", "lane_change_near_first_fine"]
    assert "2022" in f.loc["Q69", "bus_lane_years"].split(";")
    assert not f.loc["Q69", "lane_change_near_first_fine"]


def test_flags_file_one_row_per_local_route():
    if not C.FLAGS_CSV.exists():
        pytest.skip("flags not built")
    f = pd.read_csv(C.FLAGS_CSV)
    assert f["route"].is_unique
    cfg = study.Config()
    routes = study.build_routes(study.load_speeds(cfg), study.camera_starts(cfg))
    assert set(f["route"]) == set(routes.loc[~routes["express"], "route"])
    assert int(f["waiting_control"].sum()) == 79
    for c in ("fixed_camera_corridor", "fixed_camera_corridors", "bus_lane_first_year", "bus_lane_years",
              "bus_lane_streets", "n_segments_fixed_camera", "share_segments_fixed_camera", "share_distance_bus_lane"):
        assert c in f.columns
