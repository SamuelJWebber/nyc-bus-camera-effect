"""Fixture tests for nbc.repeat (SPEC.md section 14). The fixture tests/fixtures/repeat/violations.csv holds 13
hand-made vehicles V01..V13 (hash = sha256 of the label) whose answers are worked out by hand below."""

import hashlib
import io
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from nbc import repeat as R

FIX = Path(__file__).parent / "fixtures" / "repeat" / "violations.csv"


def h(label: str) -> str:
    return hashlib.sha256(label.encode()).hexdigest()


@pytest.fixture(scope="module")
def built():
    coder = R.VehicleCoder()
    df, qa = R.compact_frame(R.read_raw(FIX), coder)
    df = R.finish_compact([df])
    last_day = int(R.day_number([df["ts"].max()])[0])
    fines = R.fines_of(df)
    vs = R.vehicle_summary(fines, last_day)
    by_label = {f"V{i:02d}": coder.codes.get(h(f"V{i:02d}")) for i in range(1, 14)}
    vs = vs.set_index("veh")
    return {"df": df, "qa": qa, "fines": fines, "vs": vs, "code": by_label, "last_day": last_day, "coder": coder}


def row(b, label):
    return b["vs"].loc[b["code"][label]]


def test_compact_qa(built):
    qa = built["qa"]
    assert qa["rows"] == 32
    assert qa["vehicle_missing"] == 3
    assert qa["vehicle_missing_issued"] == 1
    assert qa["vehicle_not_64hex"] == 0
    assert qa["type_other"] == 0
    df = built["df"]
    assert df["ts"].is_monotonic_increasing
    assert df["veh"].dtype == np.int32
    assert int(df["issued"].sum()) == 25
    assert R.day_to_date(built["last_day"]) == "2025-12-31"


def test_exempt_records_ignored(built):
    # V08 has only exempt records: not a fined vehicle
    assert built["code"]["V08"] not in built["vs"].index
    # V06: exempt before, technical after; F1 is the fine, no repeat
    r = row(built, "V06")
    assert R.day_to_date(r["d1"]) == "2023-05-01"
    assert r["n_fines"] == 1 and not r["rep12"] and r["in_base"]
    # V13: exempt record 4 days after the fine is not a repeat
    r = row(built, "V13")
    assert not r["rep12"] and not r["rep_ever"] and r["in_base"]
    assert len(built["vs"]) == 12
    # the issued record without a hash is not a vehicle
    assert -1 not in built["vs"].index


def test_same_day_duplicate_not_a_repeat(built):
    r = row(built, "V02")
    assert r["n_fines"] == 2 and r["n_days"] == 1
    assert not r["rep12"] and not r["rep_ever"]
    assert r["same_day_dup"] and r["f1_day_dup"]
    assert r["rep12_incl_same_day"]


def test_day_365_counts_day_366_does_not(built):
    r3, r4 = row(built, "V03"), row(built, "V04")
    assert r3["gap2"] == 365 and r3["rep12"]
    assert r4["gap2"] == 366 and not r4["rep12"] and r4["rep_ever"]


def test_calendar_date_not_24_hours(built):
    r = row(built, "V09")  # 23:30 then 00:10 next day: a later calendar date, gap 1
    assert r["gap2"] == 1 and r["rep12"]


def test_base_rule(built):
    assert not row(built, "V05")["in_base"]  # F1 213 days before the last record
    assert not row(built, "V11")["in_base"]  # 364 days
    r10 = row(built, "V10")  # exactly 365 days: in, and its fine on the last day is a repeat
    assert r10["in_base"] and r10["gap2"] == 365 and r10["rep12"]
    assert int(built["vs"]["in_base"].sum()) == 10


def test_repeat_tables(built):
    t = R.repeat_tables(built["vs"].reset_index())
    ov = t[t["dimension"] == "overall"].iloc[0]
    assert ov["n_base"] == 10 and ov["n_repeat_12m"] == 5 and ov["share_repeat_12m"] == pytest.approx(0.5)
    assert ov["share_repeat_ever"] == pytest.approx(0.6)
    assert ov["share_12m_if_same_day_counted"] == pytest.approx(0.6)
    era = t[t["dimension"] == "era"].set_index("group")
    able = era.loc["ABLE era (F1 before 2024-06-20)"]
    ace = era.loc["ACE era (F1 from 2024-06-20)"]
    assert (able["n_base"], able["n_repeat_12m"]) == (7, 3)
    assert (ace["n_base"], ace["n_repeat_12m"]) == (3, 2)
    ty = t[t["dimension"] == "first_fine_type"].set_index("group")
    assert (ty.loc["bus_lane", "n_base"], ty.loc["bus_lane", "n_repeat_12m"]) == (7, 3)
    assert (ty.loc["double_parked", "n_base"], ty.loc["double_parked", "n_repeat_12m"]) == (1, 1)
    assert (ty.loc["bus_stop", "n_base"], ty.loc["bus_stop", "n_repeat_12m"]) == (2, 1)
    yr = t[t["dimension"] == "f1_year"].set_index("group")
    assert (yr.loc["2022", "n_base"], yr.loc["2022", "n_repeat_12m"]) == (1, 1)
    assert (yr.loc["2023", "n_base"], yr.loc["2023", "n_repeat_12m"]) == (6, 2)
    assert (yr.loc["2024", "n_base"], yr.loc["2024", "n_repeat_12m"]) == (3, 2)


def test_fines_per_vehicle(built):
    t, c = R.fines_per_vehicle(built["vs"].reset_index())
    t = t.set_index("fines_per_vehicle")
    assert t["vehicles"].to_dict() == {"1": 4, "2": 7, "3-4": 0, "5-9": 1, "10+": 0}
    assert t["fines"].to_dict() == {"1": 4, "2": 14, "3-4": 0, "5-9": 6, "10+": 0}
    assert c["fines"] == 24 and c["vehicles_fined"] == 12
    assert c["share_of_fines_to_vehicles_with_2plus"] == pytest.approx(20 / 24)
    assert c["share_of_fines_to_vehicles_with_5plus"] == pytest.approx(6 / 24)
    assert c["top_1pct_vehicles"] == 1 and c["top_1pct_share_of_fines"] == pytest.approx(6 / 24)


def test_same_day_stats(built):
    s = R.same_day_stats(built["fines"], built["vs"].reset_index())
    assert s["vehicles_with_2plus_fines_on_some_day"] == 2  # V02, V12
    assert s["vehicle_days_with_a_fine"] == 22
    assert s["vehicle_days_with_2plus_fines"] == 2
    assert s["fines_that_are_2nd_or_later_on_their_day"] == 2
    assert s["base_vehicles_with_2plus_fines_on_f1_day"] == 2


def test_time_to_second(built):
    t, q = R.time_to_second(built["vs"].reset_index())
    assert q["n"] == 5  # V03 365, V07 19, V09 1, V10 365, V12 60
    assert q["p50"] == 60
    assert t["vehicles"].sum() == 5
    assert t.loc[t["days_from"] == 1, "vehicles"].iloc[0] == 2  # 1 and 19
    assert t.loc[t["days_from"] == 361, "vehicles"].iloc[0] == 2  # 365, 365


def test_hazard(built):
    hz = R.hazard_table(built["vs"].reset_index(), built["last_day"])
    m0 = hz.iloc[0]
    assert (m0["at_risk"], m0["second_fines"]) == (12, 3)  # V05 (9 days), V07 (19), V09 (1)
    m1 = hz.iloc[1]
    assert (m1["at_risk"], m1["second_fines"]) == (9, 1)  # V12 on day 60
    assert m1["cumulative_repeat"] == pytest.approx(1 - (1 - 3 / 12) * (1 - 1 / 9))


def test_year_overlap(built):
    f = built["fines"]
    t, s = R.year_overlap(f["veh"].to_numpy(), f["ts"].dt.year.to_numpy())
    assert s["vehicles"] == 12
    assert s["share_seen_in_more_than_one_year"] == pytest.approx(5 / 12)  # V03, V04, V09, V10, V12
    p = t.set_index(["year_a", "year_b"])
    assert p.loc[(2023, 2024), "in_both"] == 3  # V03, V04, V12


def test_monthly_hash_check_flags_resalt():
    # 50 vehicles fined every month for 12 months; from month 7 every hash changes (re-salt)
    veh, ts = [], []
    for m in range(1, 13):
        for v in range(50):
            veh.append(v if m <= 6 else 1000 + v)
            ts.append(pd.Timestamp(2023, m, 5))
    g = R.monthly_hash_check(np.array(veh), pd.Series(ts), "x").set_index("month")
    assert g.loc["2023-07", "x_share_new"] == 1.0
    assert g.loc["2023-07", "x_share_seen_prev12m"] == 0.0
    assert g.loc["2023-06", "x_share_new"] == 0.0
    assert g.loc["2023-06", "x_share_seen_prev12m"] == 1.0


def test_split_route_label():
    assert R.split_route_label("BX28-BX38") == ["BX28", "BX38"]
    assert R.split_route_label("Q10/Q80") == ["Q10", "Q80"]
    assert R.split_route_label("M15+") == ["M15+"]
    assert R.split_route_label("") == []


def test_route_month_fines_split_half(built):
    rmf = R.route_month_fines(built["df"][built["df"]["issued"]])
    jun = rmf[(rmf["month"] == "2025-06")].set_index("route_id")["fines"]
    assert jun["BX28"] == pytest.approx(1.5) and jun["BX38"] == pytest.approx(0.5)
    assert rmf["fines"].sum() == pytest.approx(25)


def test_per_mile_curves():
    rmf = pd.DataFrame({"route_id": ["A1", "A1", "A1", "B2", "M14+"], "month": ["2024-06", "2024-07", "2024-07",
                        "2024-07", "2024-06"], "vtype": [0, 0, 1, 2, 0], "fines": [10.0, 20.0, 5.0, 8.0, 4.0]})
    speeds = pd.DataFrame({
        "month": ["2024-06-01", "2024-06-01", "2024-07-01", "2024-07-01", "2024-06-01", "2024-07-01",
                  "2024-06-01", "2024-06-01"],
        "route_id": ["A1", "A1", "A1", "A1", "B2", "B2", "M14A+", "M14D+"],
        "total_mileage": ["1000", "1000", "2500", "2500", "4000", "4000", "1000", "1000"]})
    treat = pd.DataFrame({"route": ["A1", "A1", "B2", "M14+"], "program": ["ABLE", "ACE", "ACE", "ABLE"],
                          "implementation_date": ["2024-06-03", "2024-09-01", "2024-07-15", "2024-06-01"]})
    rm, curve, info = R.per_mile_curves(rmf, speeds, treat, last_complete_month="2024-06")
    a = rm[(rm["route_id"] == "A1")].set_index("month")
    assert a.loc["2024-06", "k"] == 0 and a.loc["2024-07", "k"] == 1
    assert a.loc["2024-06", "bus_lane_per_1000mi"] == pytest.approx(5.0)  # 10 / 2,000 miles
    assert a.loc["2024-07", "all_types_per_1000mi"] == pytest.approx(5.0)  # 25 / 5,000
    m14 = rm[rm["route_id"] == "M14+"].iloc[0]
    assert m14["total_mileage"] == pytest.approx(2000) and m14["bus_lane_per_1000mi"] == pytest.approx(2.0)
    b = rm[(rm["route_id"] == "B2")].set_index("month")
    assert b.loc["2024-07", "k"] == 0 and b.loc["2024-07", "bus_stop_per_1000mi"] == pytest.approx(2.0)
    c = curve[(~curve["months_complete_only"]) & (curve["type"] == "bus_lane")].set_index(["start_era", "k"])
    assert c.loc[("ABLE", 0), "routes"] == 2 and c.loc[("ABLE", 0), "median"] == pytest.approx(3.5)
    cc = curve[curve["months_complete_only"] & (curve["start_era"] == "ACE")]
    assert cc.empty  # B2 starts 2024-07, after the last complete month


def test_last_complete_month():
    counts = {f"2026-{m:02d}": 300000 for m in range(1, 10)}
    counts.update({"2026-10": 100000, "2026-11": 70000, "2026-12": 10000})
    counts.update({f"2025-{m:02d}": 250000 for m in range(1, 13)})
    counts["2025-06"] = 3000  # an early dip must not end the file
    assert R.last_complete_month_from_counts(counts) == "2026-09"


def test_wilson():
    lo, hi = R.wilson(9, 100)
    assert lo < 0.09 < hi and lo == pytest.approx(0.0481, abs=1e-3)


# ------------------------------------------------------------------------------------------------- pulling (no network)


class FakeResp:
    def __init__(self, status, text, url="https://data.ny.gov/resource/kh8p-hcbm.csv?x"):
        self.status_code, self.text, self.url = status, text, url
        self.content = text.encode()


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.headers = {}

    def get(self, url, params=None, timeout=None):
        self.calls.append(dict(params or {}))
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    monkeypatch.setattr(R, "CACHE", tmp_path / "violations")
    monkeypatch.setattr(R, "STOP_FILE", tmp_path / "STOP-DATA-NY-GOV")
    monkeypatch.setattr(R, "OTHER_BLOCK_FILE", tmp_path / "other" / "BLOCKED.txt")
    monkeypatch.setattr(R, "SLEEP_S", 0.0)
    monkeypatch.setattr(R, "RETRY_PAUSE_S", 0.0)
    return tmp_path


def page(n, start=0):
    lines = [",".join(R.COLUMNS)]
    for i in range(start, start + n):
        lines.append(f'"{h(str(i))}","2024-03-01T00:00:{i % 60:02d}.000","MOBILE BUS LANE","VIOLATION ISSUED","M15+"')
    return "\n".join(lines) + "\n"


def test_pull_month_pages_and_resume(sandbox, monkeypatch):
    monkeypatch.setattr(R, "PAGE", 3)
    sess = FakeSession([FakeResp(200, page(3)), FakeResp(200, page(3, 3)), FakeResp(200, page(1, 6))])
    monkeypatch.setattr(R, "_session", [sess])
    meta = R.pull_month("2024-03", 7)
    assert meta["complete"] and meta["rows"] == 7 and meta["pages"] == 3
    assert [c["$offset"] for c in sess.calls] == [0, 3, 6]
    assert all(c["$order"] == ":id" and c["$select"] == ",".join(R.COLUMNS) for c in sess.calls)
    assert "first_occurrence >= '2024-03-01T00:00:00'" in sess.calls[0]["$where"]
    assert "first_occurrence < '2024-04-01T00:00:00'" in sess.calls[0]["$where"]
    assert R.month_complete("2024-03", 7)
    assert len(R.read_raw(R.month_file("2024-03"))) == 7


def test_timeout_retries_twice_then_smaller_page(sandbox, monkeypatch):
    import requests

    monkeypatch.setattr(R, "PAGE", 50000)
    t = requests.Timeout("slow")
    sess = FakeSession([t, t, t, FakeResp(200, page(2))])
    monkeypatch.setattr(R, "_session", [sess])
    meta = R.pull_month("2024-03", 2)
    assert meta["complete"]
    assert [c["$limit"] for c in sess.calls] == [50000, 50000, 50000, 20000]


def test_429_stops_and_writes_stop_file(sandbox, monkeypatch):
    sess = FakeSession([FakeResp(429, "Too Many Requests")])
    monkeypatch.setattr(R, "_session", [sess])
    with pytest.raises(R.PullStopped):
        R.pull_month("2024-03", 5)
    assert R.STOP_FILE.exists() and "HTTP 429" in R.STOP_FILE.read_text(encoding="utf-8")
    with pytest.raises(R.PullStopped):  # nothing more is asked once the stop file exists
        R.http_get({"$limit": 1})
    assert len(sess.calls) == 1


def test_other_workers_block_file_also_stops(sandbox, monkeypatch):
    R.OTHER_BLOCK_FILE.parent.mkdir(parents=True)
    R.OTHER_BLOCK_FILE.write_text("blocked", encoding="utf-8")
    sess = FakeSession([])
    monkeypatch.setattr(R, "_session", [sess])
    with pytest.raises(R.PullStopped):
        R.http_get({"$limit": 1})
    assert sess.calls == []


def test_three_plus_within_12m(built):
    r12 = row(built, "V12")  # 6 fines (5 dates) in 2023-02-01 .. 2024-01-31 window: 5 fines, 4 dates
    assert r12["n_fines_12m"] == 5 and r12["n_days_12m"] == 4 and r12["fines3_12m"] and r12["days3_12m"]
    r2 = row(built, "V02")
    assert r2["n_fines_12m"] == 2 and r2["n_days_12m"] == 1 and not r2["fines3_12m"]
    t = R.repeat_tables(built["vs"].reset_index())
    ov = t[t["dimension"] == "overall"].iloc[0]
    assert ov["share_3plus_fines_within_12m"] == pytest.approx(0.1)  # V12 only, of 10


def test_route_labels_and_aliases(built):
    df = built["df"].copy()
    df["route"] = df["route"].astype(str)
    df.loc[df.index[:2], "route"] = ["B82", "Q44?+"]
    rmf = R.route_month_fines(df[df["issued"]])
    assert "B82" not in set(rmf["route_id"]) and "Q44?+" not in set(rmf["route_id"])
    t = R.route_label_table(df, {"M15+", "B44+", "BX28", "BX38", "B82+", "Q44+"}).set_index("label")
    assert t.loc["BX28-BX38", "action"] == "two routes: half to each"
    assert t.loc["B82", "credited_to"] == "B82+"
    assert t.loc["M15+", "action"] == "camera route"


FIXTURE_TREATMENT = """route,program,implementation_date,raw_route
M15+,ABLE,2019-10-07,M15+
B44+,ABLE,2019-10-30,B44+
M15+,ACE,2024-06-20,M15+
B44+,ACE,2024-06-20,B44+
BX28,ACE,2024-09-16,BX28
BX38,ACE,2024-09-16,BX38
"""

# ------------------------------------------------------------------------------------------- warning windows


WARN_TREATMENT = pd.DataFrame({
    "route": ["A1", "A1", "A2", "N2", "N3", "BX6+"],
    "program": ["ABLE", "ACE", "ABLE", "ACE", "ACE", "ACE"],
    "implementation_date": ["2022-12-12", "2024-06-20", "2022-12-12", "2024-09-16", "2024-09-30", "2024-09-30"]})
# First-fine dates (+60 days): A1 ABLE 2023-02-10, A1 ACE 2024-08-19, A2 ABLE 2023-02-10 (no ACE on A2),
# N2 ACE 2024-11-15, N3 ACE 2024-11-29, BX6+ ACE 2024-11-29.
# (time, type code, route label, warning?, undated?, programme code)
WARN_CASES = [
    ("2022-12-01 10:00", 0, "A1", True, False, 1),    # before ABLE's implementation date (camera testing)
    ("2023-02-09 23:59", 0, "A1", True, False, 1),    # last minute of the ABLE warning period
    ("2023-02-10 00:00", 0, "A1", False, False, 1),   # first-fine day, same month: the exact day decides
    ("2024-07-01 09:00", 0, "A1", False, False, 1),   # bus lane on an ABLE route: ACE does not restart its warnings
    ("2024-07-01 09:00", 1, "A1", True, False, 2),    # 2024 ACE-on-ABLE: double parking before 2024-08-19
    ("2024-08-18 23:00", 2, "A1", True, False, 2),    # bus stop, last day of the ACE warning period
    ("2024-08-19 08:00", 2, "A1", False, False, 2),   # ACE fines start
    ("2024-07-01 09:00", 1, "A2", False, True, 0),    # double parking on an ABLE route with no ACE date: undated
    ("2024-09-01 09:00", 0, "N2", True, False, 3),    # ACE-only route, bus lane, before implementation
    ("2024-11-14 12:00", 0, "N2", True, False, 3),    # ACE covers bus lane on an ACE-only route
    ("2024-11-15 12:00", 0, "N2", False, False, 3),
    ("2024-10-01 12:00", 2, "N2", True, False, 3),
    ("2024-11-10 12:00", 1, "N2-N3", True, False, 3),  # two-route label: the earlier first-fine date, 2024-11-15
    ("2024-11-20 12:00", 1, "N2-N3", False, False, 3),
    ("2024-11-20 12:00", 1, "N3", True, False, 3),     # N3 alone fines from 2024-11-29
    ("2024-11-20 12:00", 1, "BX6", True, False, 3),    # alias BX6 -> BX6+
    ("2024-11-20 12:00", 1, "", False, True, 0),       # no route label: undated, kept as a fine
    ("2024-11-20 12:00", 1, "Z9", False, True, 0),     # route not in the camera-start file
]


def warn_frame(categorical: bool) -> pd.DataFrame:
    route = [c[2] for c in WARN_CASES]
    return pd.DataFrame({
        "veh": np.arange(len(WARN_CASES), dtype=np.int32),
        "ts": pd.to_datetime([c[0] for c in WARN_CASES]),
        "vtype": np.array([c[1] for c in WARN_CASES], dtype=np.int8),
        "issued": True,
        "route": pd.Categorical(route) if categorical else route})


def test_first_fine_dates():
    ff = R.first_fine_dates(WARN_TREATMENT).set_index(["route", "vtype"])
    assert ff.loc[("A1", 0), "program"] == "ABLE" and ff.loc[("A1", 0), "first_fine"] == pd.Timestamp("2023-02-10")
    assert ff.loc[("A1", 1), "program"] == "ACE" and ff.loc[("A1", 1), "first_fine"] == pd.Timestamp("2024-08-19")
    assert ff.loc[("A1", 2), "first_fine"] == pd.Timestamp("2024-08-19")
    assert ff.loc[("N2", 0), "program"] == "ACE" and ff.loc[("N2", 0), "first_fine"] == pd.Timestamp("2024-11-15")
    assert ("A2", 0) in ff.index and ("A2", 1) not in ff.index and ("A2", 2) not in ff.index


@pytest.mark.parametrize("categorical", [True, False])
def test_warning_flags(categorical):
    df = warn_frame(categorical)
    wf = R.warning_flags(df, WARN_TREATMENT)
    assert wf["warning"].tolist() == [c[3] for c in WARN_CASES]
    assert wf["undated"].tolist() == [c[4] for c in WARN_CASES]
    assert wf["programme"].tolist() == [c[5] for c in WARN_CASES]
    assert wf.loc[12, "first_fine"] == pd.Timestamp("2024-11-15")  # N2-N3
    assert pd.isna(wf.loc[16, "first_fine"])


def test_warning_flags_real_dates_june_2024_ace_on_able():
    """The project's own dates: double parking on M15+ (ABLE 2019, ACE 2024-06-20) is a warning up to 2024-08-18,
    DOF's fine schedule taking effect 2024-08-19; its bus-lane records stay fines; on B35 (ACE only, 2024-09-16)
    bus-lane records are warnings until 2024-11-15."""
    treat = pd.read_csv(io.StringIO(FIXTURE_TREATMENT + "B35,ACE,2024-09-16,B35\n"), dtype=str)
    df = pd.DataFrame({"veh": np.arange(6, dtype=np.int32),
                       "ts": pd.to_datetime(["2024-08-18 18:00", "2024-08-19 07:00", "2024-07-15 08:00",
                                             "2019-12-05 08:00", "2024-11-14 08:00", "2024-11-15 08:00"]),
                       "vtype": np.array([1, 1, 0, 0, 0, 0], dtype=np.int8), "issued": True,
                       "route": pd.Categorical(["M15+", "M15+", "M15+", "M15+", "B35", "B35"])})
    assert R.warning_flags(df, treat)["warning"].tolist() == [True, False, False, True, True, False]


def test_warning_flags_drive_the_no_warning_repeat_measure(built):
    """Removing warning-window records changes F1 and repeats: V07's two ACE-on-ABLE notices on B44+ (2024-07-01,
    07-20) are its only fines, so V07 leaves the base."""
    treat = pd.read_csv(io.StringIO(FIXTURE_TREATMENT), dtype=str)
    df = built["df"].copy()
    df["warning"] = R.warning_flags(df, treat)["warning"].to_numpy()
    fines = R.fines_of(df)
    assert "warning" in fines.columns and int(fines["warning"].sum()) == 3
    vs = R.vehicle_summary(fines, built["last_day"]).set_index("veh")
    v07 = vs.loc[built["code"]["V07"]]
    assert v07["f1_warning"] and v07["rep12"] and not v07["rep12_fine_after_notice"]
    vs_nw = R.vehicle_summary(fines[~fines["warning"]].reset_index(drop=True), built["last_day"]).set_index("veh")
    assert built["code"]["V07"] not in vs_nw.index and built["code"]["V13"] not in vs_nw.index
    assert int(vs_nw["in_base"].sum()) == 8 and int(vs_nw.loc[vs_nw["in_base"], "rep12"].sum()) == 4


def test_variant_flags(built):
    vs = built["vs"]
    r9, r12 = row(built, "V09"), row(built, "V12")
    assert r9["rep12"] and not r9["rep12_excl_next_day"]  # its only repeat is the next calendar day
    assert r12["rep12_excl_next_day"] and r12["rep12_same_type"] and r12["rep12_same_route"]
    r5 = row(built, "V05")  # double parking on BX28-BX38, then on BX28: same type, another label
    assert r5["rep12_same_type"] and not r5["rep12_same_route"]
    r7 = row(built, "V07")  # double parking then bus stop on B44+: same route, another type
    assert r7["rep12_same_route"] and not r7["rep12_same_type"]
    assert int(vs["rep12_excl_next_day"].sum()) == int(vs["rep12"].sum()) - 1


# ------------------------------------------------------------------------------------------- calendar years


def test_fines_by_calendar_year():
    rows = [  # (vehicle, time, warning)
        (1, "2022-03-01 08:00", False),
        (2, "2022-04-01 08:00", False), (2, "2022-05-01 08:00", False),
        (3, "2022-04-01 08:00", False), (3, "2022-04-01 09:00", False), (3, "2022-09-01 08:00", False),
        (4, "2022-06-01 08:00", True), (4, "2022-10-01 08:00", False),  # one warning: 2 notices, 1 fine
        (5, "2022-06-02 08:00", True),  # only a warning: not a fined vehicle without warnings
        (6, "2022-12-31 23:59", False), (6, "2023-01-01 00:01", False),  # once in each year, not twice
        (1, "2023-02-01 08:00", False),
        (2, "2023-01-05 08:00", False), (2, "2023-02-05 08:00", False), (2, "2023-03-05 08:00", False),
        (2, "2023-12-31 08:00", False),
    ]
    fines = pd.DataFrame({"veh": [r[0] for r in rows], "ts": pd.to_datetime([r[1] for r in rows]),
                          "vtype": np.int8(0), "route": "A1", "warning": [r[2] for r in rows]})
    t = R.fines_by_calendar_year(fines).set_index("year")
    y22, y23 = t.loc[2022], t.loc[2023]
    assert (y22["n_vehicles"], y22["n_fines"]) == (6, 10)
    assert (y22["share_1"], y22["share_2"], y22["share_3plus"]) == pytest.approx((3 / 6, 2 / 6, 1 / 6))
    assert y22["share_2plus"] == pytest.approx(3 / 6)
    assert (y22["n_vehicles_no_warnings"], y22["n_fines_no_warnings"]) == (5, 8)
    assert (y22["share_1_no_warnings"], y22["share_2_no_warnings"], y22["share_3plus_no_warnings"]) == \
        pytest.approx((3 / 5, 1 / 5, 1 / 5))
    assert y22["share_of_fines_in_warning_windows"] == pytest.approx(2 / 10)
    assert (y23["n_vehicles"], y23["share_1"], y23["share_2"], y23["share_3plus"]) == \
        (3, pytest.approx(2 / 3), 0.0, pytest.approx(1 / 3))
    assert not y22["complete_year"] and y22["period"] == "2022-03-01..2022-12-31"
    assert y23["complete_year"] and y23["period"] == "2023-01-01..2023-12-31"
    assert (y22["dot_share_1"], y22["dot_share_2"], y22["dot_share_3plus"]) == (0.86, 0.09, 0.05)
    assert (y23["dot_share_1"], y23["dot_share_2"], y23["dot_share_3plus"]) == (0.80, 0.12, 0.08)
    # no warning column: the as-specified columns only
    t2 = R.fines_by_calendar_year(fines.drop(columns="warning")).set_index("year")
    assert "share_2_no_warnings" not in t2.columns and t2.loc[2022, "share_2"] == pytest.approx(2 / 6)


def test_dot_gap():
    c = {"share_1": 0.858, "share_2": 0.091, "share_3plus": 0.051,
         "dot_reported": {"share_1": 0.86, "share_2": 0.09, "share_3plus": 0.05}}
    assert R.dot_gap(c) == pytest.approx(0.2)


def test_compute_all_end_to_end(tmp_path, monkeypatch, built):
    """The whole driver on the fixture: summary.json and README.md are written and carry the hand-worked answers."""
    cache = tmp_path / "cache" / "violations"
    cache.mkdir(parents=True)
    df = built["df"]
    df.to_parquet(cache / "compact.parquet", index=False)
    months = df["ts"].dt.to_period("M").astype(str)
    counts = {m: int(n) for m, n in months.value_counts().sort_index().items()}
    (cache / "month_counts.json").write_text(json.dumps({"counts": counts}), encoding="utf-8")
    (cache / "compact_qa.json").write_text(json.dumps({"months_included": sorted(counts), "months_missing": [],
                                                       "per_month": [{"vehicle_not_64hex": 0}]}), encoding="utf-8")
    monkeypatch.setattr(R, "CACHE", cache)
    monkeypatch.setattr(R, "COMPACT", cache / "compact.parquet")
    monkeypatch.setattr(R, "RESULTS", tmp_path / "results")
    monkeypatch.setattr(R, "ROOT", tmp_path)  # no speeds file here: item 6 is skipped and says so
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "treatment.csv").write_text(FIXTURE_TREATMENT, encoding="utf-8")
    S = R.compute_all()
    assert S["data"]["cut"] == "2025-12-31"
    ov = S["repeat_12m"]["overall"]
    assert (ov["n_base"], ov["n_repeat_12m"]) == (10, 5)
    assert S["repeat_12m"]["spec_literal"]["overall"]["n_base"] == 10
    assert S["per_1000_bus_miles"]["computed"] is False
    # Warning windows in the fixture: V07's double-parking (2024-07-01) and bus-stop (2024-07-20) fines on B44+ and
    # V13's bus-stop fine on M15+ (2024-08-01) are ACE-on-ABLE notices before ACE's first-fine date, 2024-08-19.
    # V07 and V13 have no other fine, so they leave the base; nobody else changes. Base 8, repeats 4 (V03, V09,
    # V10, V12).
    ww = S["warning_window"]
    assert ww["counts"]["issued_in_warning_windows"] == 3
    assert ww["counts"]["issued_records_through_cut"] == 25
    assert ww["counts"]["base_vehicles_whose_f1_is_a_warning"] == 2
    nw = S["repeat_12m_no_warnings"]["overall"]
    assert (nw["n_base"], nw["n_repeat_12m"]) == (8, 4)
    names = [v["name"] for v in S["repeat_12m"]["variants"]]
    assert names[:5] == ["as_specified", "warnings_removed", "spec_literal_base", "same_day_counted",
                         "next_day_dropped"]
    var = {v["name"]: v for v in S["repeat_12m"]["variants"]}
    assert (var["as_specified"]["share"], var["as_specified"]["n_base"]) == (pytest.approx(0.5), 10)
    assert (var["warnings_removed"]["share"], var["warnings_removed"]["n_base"]) == (pytest.approx(0.5), 8)
    assert var["same_day_counted"]["share"] == pytest.approx(0.6)  # + V02
    assert var["next_day_dropped"]["share"] == pytest.approx(0.4)  # V09's only repeat is the next day
    # V07: F1 a warning (2024-07-01), its only later notice a warning too: not a fine after notice
    assert var["first_notice_then_fine"]["share"] == pytest.approx(0.4)
    saved = json.loads((tmp_path / "results" / "summary.json").read_text(encoding="utf-8"))
    assert saved["repeat_12m"]["overall"]["share_repeat_12m"] == pytest.approx(0.5)
    # keys the page reads
    assert saved["fines_per_vehicle"]["whole_file"]["share_of_vehicles_with_2plus"] == pytest.approx(8 / 12)
    assert saved["repeat_12m"]["last_record_date"] == "2025-12-31"
    for key in ("mta_figure", "definition", "base_f1_through", "by_era", "by_first_fine_type", "by_f1_year"):
        assert key in saved["repeat_12m"] and key in saved["repeat_12m_no_warnings"]
    cy = {c["year"]: c for c in saved["fines_by_calendar_year"]}
    assert cy[2022]["dot_reported"] == {"share_1": 0.86, "share_2": 0.09, "share_3plus": 0.05}
    assert cy[2024]["dot_reported"] is None
    readme = (tmp_path / "results" / "README.md").read_text(encoding="utf-8")
    assert "**50.0%**" in readme and "Change from SPEC wording" in readme
    assert "against the MTA" not in readme and "After-freeze changes" in readme


def test_cut_off_transfer_is_retried(sandbox, monkeypatch):
    import requests

    cut = requests.exceptions.ChunkedEncodingError("Connection broken: IncompleteRead")
    sess = FakeSession([cut, FakeResp(200, page(2))])
    monkeypatch.setattr(R, "_session", [sess])
    meta = R.pull_month("2024-03", 2)
    assert meta["complete"] and len(sess.calls) == 2
