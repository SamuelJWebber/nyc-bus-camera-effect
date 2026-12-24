"""Fixture tests for nbc.fetch parsing / dedup / collapsing helpers. No network."""

import json
import re
from pathlib import Path

import pytest

from nbc import fetch

FIX = Path(__file__).parent / "fixtures" / "fetch"


def load(name):
    return fetch.read_csv(FIX / name)


# --- HTTP guard -------------------------------------------------------------


def test_http_get_refuses_other_hosts():
    with pytest.raises(ValueError):
        fetch.http_get("https://new.mta.info/whatever")


def test_user_agent_is_plain_project_name():
    assert fetch.USER_AGENT == "nyc-bus-cameras research"


def test_http_get_refuses_when_blocked(tmp_path, monkeypatch):
    blocked = tmp_path / "BLOCKED.txt"
    blocked.write_text("HTTP 429\n", encoding="utf-8")
    monkeypatch.setattr(fetch, "BLOCKED_FILE", blocked)
    with pytest.raises(fetch.SourceBlocked):
        fetch.http_get(fetch.BASE + "/resource/ki2b-sg5y.json")


def test_429_records_block_and_stops(tmp_path, monkeypatch):
    class Resp:
        status_code = 429
        url = fetch.BASE + "/resource/x.csv"
        text = "Too Many Requests"

    class Sess:
        calls = 0

        def get(self, url, params=None, timeout=None):
            Sess.calls += 1
            return Resp()

    monkeypatch.setattr(fetch, "BLOCKED_FILE", tmp_path / "raw" / "BLOCKED.txt")
    monkeypatch.setattr(fetch, "RAW", tmp_path / "raw")
    monkeypatch.setattr(fetch, "DATA", tmp_path)
    monkeypatch.setattr(fetch, "_SESSION", Sess())
    monkeypatch.setattr(fetch, "SLEEP_S", 0)
    with pytest.raises(fetch.SourceBlocked):
        fetch.http_get(fetch.BASE + "/resource/x.csv")
    assert Sess.calls == 1  # no retry on 429
    assert (tmp_path / "raw" / "BLOCKED.txt").exists()
    assert "HTTP 429" in (tmp_path / "README.md").read_text(encoding="utf-8")
    with pytest.raises(fetch.SourceBlocked):  # and nothing more goes out
        fetch.http_get(fetch.BASE + "/resource/x.csv")
    assert Sess.calls == 1


# --- treatment --------------------------------------------------------------


def test_split_route_on_slash():
    assert fetch.split_route("SIM1/SIM1C") == ["SIM1", "SIM1C"]
    assert fetch.split_route(" m15+ ") == ["M15+"]
    assert fetch.split_route("BX28/BX28") == ["BX28"]


def test_build_treatment_rows():
    out = fetch.build_treatment(load("ki2b_sample.csv"))
    keys = {(r["route"], r["program"]): r for r in out}
    assert len(out) == 5
    assert keys[("SIM1", "ACE")]["implementation_date"] == "2026-12-07"
    assert keys[("SIM1C", "ACE")]["raw_route"] == "SIM1/SIM1C"
    assert keys[("M15+", "ABLE")]["implementation_date"] == "2019-10-07"
    assert keys[("M15+", "ACE")]["implementation_date"] == "2024-06-20"
    assert ("B62", "ACE") in keys  # stripped and upper-cased
    assert [r["implementation_date"] for r in out] == sorted(r["implementation_date"] for r in out)


# --- route-month speeds -----------------------------------------------------


def test_dedup_speeds_sums_trip_type_duplicates():
    tidy, report = fetch.dedup_speeds(load("cudb_sample.csv"))
    by = {(r["month"], r["route_id"], r["day_type"], r["period"]): r for r in tidy}
    assert len(tidy) == 5
    q = by[("2019-01-01", "Q44+", "1", "Peak")]
    assert q["n_source_rows"] == 2
    assert q["trip_types"] == "LCL/LTD|SBS"
    assert q["total_operating_time"] == pytest.approx(100)
    assert q["total_mileage"] == pytest.approx(900)
    assert q["average_speed"] == pytest.approx(9.0)  # 900 / 100, not the mean of 6 and 9.33
    assert len(report) == 1 and report[0]["route_id"] == "Q44+"


def test_dedup_speeds_keeps_single_rows_and_day_types():
    tidy, _ = fetch.dedup_speeds(load("cudb_sample.csv"))
    by = {(r["month"], r["route_id"], r["day_type"], r["period"]): r for r in tidy}
    assert by[("2019-01-01", "Q44+", "2", "Peak")]["n_source_rows"] == 1
    assert by[("2019-02-01", "Q44+", "1", "Peak")]["average_speed"] == pytest.approx(10)
    assert by[("2019-01-01", "M15", "1", "Peak")]["borough"] == "Manhattan"


def test_dedup_speeds_all_rows_keep_borough():
    rows = [
        {"month": "2020-01-01", "borough": b, "day_type": "1", "trip_type": "LCL/LTD",
         "route_id": "ALL", "period": "Peak", "total_operating_time": "1", "total_mileage": "8",
         "average_speed": "8"}
        for b in ("Bronx", "Queens")
    ]
    tidy, report = fetch.dedup_speeds(rows)
    assert len(tidy) == 2 and not report


# --- hourly bands -----------------------------------------------------------


def test_hour_bands_cover_every_hour_once():
    hours = [h for hs in fetch.HOUR_BANDS.values() for h in hs]
    assert sorted(hours) == list(range(24))
    assert fetch.hour_band(0) == "h21_00"
    assert fetch.hour_band("23") == "h21_00"
    assert fetch.hour_band(1) == "h01_04"
    assert fetch.hour_band(4) == "h01_04"
    assert fetch.hour_band(5) == "h05_06"
    assert fetch.hour_band(9) == "h07_09"
    assert fetch.hour_band(15) == "h10_15"
    assert fetch.hour_band(18) == "h16_18"
    assert fetch.hour_band(20) == "h19_20"
    with pytest.raises(ValueError):
        fetch.hour_band(24)


def test_collapse_hours_sums_within_band():
    out = fetch.collapse_hours(load("r6db_sample.csv"))
    by = {(r["month"], r["route_id"], r["cbd_relation"], r["band"]): r for r in out}
    late = by[("2024-03-01", "M15", "CBD", "h21_00")]  # hours 0, 21, 23
    assert late["sum_mileage"] == pytest.approx(6)
    assert late["sum_time"] == pytest.approx(0.6)
    assert late["n_hours"] == 3
    night = by[("2024-03-01", "M15", "CBD", "h01_04")]
    assert night["sum_mileage"] == pytest.approx(9)
    am = by[("2024-03-01", "M15", "CBD", "h07_09")]  # Local + School at hour 8
    assert am["sum_mileage"] == pytest.approx(8)
    assert am["n_source_rows"] == 2 and am["n_hours"] == 1
    assert am["route_types"] == "Local|School"
    assert ("2024-03-01", "M15", "Non-CBD", "h07_09") in by
    assert ("2023-03-01", "M15", "CBD", "h07_09") in by
    total_in = sum(float(r["sum_mileage"]) for r in load("r6db_sample.csv"))
    assert sum(r["sum_mileage"] for r in out) == pytest.approx(total_in)


def test_cbd_share_uses_only_the_year():
    share = {r["route_id"]: r for r in fetch.cbd_share(load("r6db_sample.csv"), "2024")}
    # 2024 M15: CBD 1+2+3+4+5+6+7+1 = 29, Non-CBD 60; the 2023 row (1000 CBD) is ignored
    assert share["M15"]["mileage_cbd"] == pytest.approx(29)
    assert share["M15"]["mileage_total"] == pytest.approx(89)
    assert share["M15"]["cbd_share"] == pytest.approx(29 / 89, abs=1e-6)
    assert share["Q44"]["cbd_share"] == 0
    assert share["M15"]["n_months"] == 1


# --- months and dates -------------------------------------------------------


def test_month_helpers():
    assert fetch.month_floor("2024-03-17T05:00:00.000") == "2024-03-01"
    assert fetch.next_month("2024-12-01") == "2025-01-01"
    assert fetch.months_between("2019-10-07", "2020-01-02") == [
        "2019-10-01", "2019-11-01", "2019-12-01", "2020-01-01"]
    assert fetch.add_days("2024-06-20", -30) == "2024-05-21"
    assert fetch.month_literal("2024-03-01") == "'2024-03-01T00:00:00'"


def test_viol_month_query_is_one_month_aggregate():
    q = fetch.viol_month_query("2024-12-01")
    assert "first_occurrence >= '2024-12-01T00:00:00'" in q
    assert "first_occurrence < '2025-01-01T00:00:00'" in q
    assert "GROUP BY bus_route_id, violation_type, violation_status" in q


# --- violations -------------------------------------------------------------


def test_route_labels_for_combined_labels():
    labels = ["BX28", "BX28-BX38", "BX38", "BX28-38", "M15+", "M15", "", "B35"]
    assert fetch.route_labels_for("BX28", labels) == ["BX28", "BX28-38", "BX28-BX38"]
    assert fetch.route_labels_for("BX38", labels) == ["BX28-38", "BX28-BX38", "BX38"]
    assert fetch.route_labels_for("M15+", labels) == ["M15+"]  # the local M15 is a different route
    assert fetch.route_labels_for("Q44+", labels) == []


def test_route_labels_for_slash_and_typo_labels():
    labels = ["Q10/Q80", "Q44?+", "Q44+", "BX12/BX22", "BX12+", "BX22", "B82", "B82+"]
    assert fetch.route_labels_for("Q10", labels) == ["Q10/Q80"]
    assert fetch.route_labels_for("Q80", labels) == ["Q10/Q80"]
    assert fetch.route_labels_for("Q44+", labels) == ["Q44+", "Q44?+"]
    assert fetch.route_labels_for("BX22", labels) == ["BX12/BX22", "BX22"]
    assert fetch.route_labels_for("BX12+", labels) == ["BX12+"]  # BX12/BX22 is the local BX12
    assert fetch.route_labels_for("B82+", labels) == ["B82+"]


def test_first_last_from_monthly():
    rows = [
        {"bus_route_id": "M15+", "violation_type": "MOBILE BUS LANE", "violation_status": "VIOLATION ISSUED",
         "n": "5", "first_occurrence_min": "2019-10-07T07:00:00.000", "first_occurrence_max": "2019-10-31T20:00:00.000"},
        {"bus_route_id": "M15+", "violation_type": "MOBILE BUS LANE", "violation_status": "TECHNICAL ISSUE/OTHER",
         "n": "2", "first_occurrence_min": "2019-10-08T07:00:00.000", "first_occurrence_max": "2019-10-30T07:00:00.000"},
        {"bus_route_id": "M15+", "violation_type": "MOBILE BUS LANE", "violation_status": "VIOLATION ISSUED",
         "n": "3", "first_occurrence_min": "2019-11-01T07:00:00.000", "first_occurrence_max": "2019-11-29T07:00:00.000"},
        {"bus_route_id": "M15+", "violation_type": "MOBILE BUS STOP", "violation_status": "VIOLATION ISSUED",
         "n": "1", "first_occurrence_min": "2024-06-20T07:00:00.000", "first_occurrence_max": "2024-06-20T07:00:00.000"},
    ]
    out = fetch.first_last_from_monthly(rows)
    assert len(out) == 2
    lane = out[0]
    assert lane["first_day"] == "2019-10-07"
    assert lane["last_day"] == "2019-11-29"
    assert lane["n"] == 10


# --- segments ---------------------------------------------------------------


def test_collapse_segments_merges_distance_variants():
    out = fetch.collapse_segments(load("segments_sample.csv"), "2023-10-01", "58t6-89vi")
    assert len(out) == 2
    s51 = [r for r in out if r["route_id"] == "S51"][0]
    assert s51["n_variants"] == 2 and s51["n_distances"] == 2
    assert s51["road_distance"] == pytest.approx((1.0 * 30 + 2.0 * 10) / 40, abs=1e-4)
    assert s51["road_distance_min"] == 1.0 and s51["road_distance_max"] == 2.0
    assert s51["bus_trip_count"] == 40 and s51["n_source_rows"] == 15
    assert s51["source_month"] == "2023-10-01"
    m15 = [r for r in out if r["route_id"] == "M15"][0]
    assert m15["timepoint_stop_name"] == "SOUTH FERRY" and m15["n_variants"] == 1


# --- metadata ---------------------------------------------------------------


def test_trim_metadata_keeps_columns_and_dates():
    full = {
        "id": "cudb-vcni", "name": "MTA Bus Speeds", "description": "d", "rowsUpdatedAt": 1765000000,
        "metadata": {"custom_fields": {"x": 1}, "attachments": [{"filename": "a.pdf", "assetId": "z"}]},
        "columns": [{"fieldName": "day_type", "name": "Day Type", "dataTypeName": "number",
                     "description": "Represents 1 as weekday and 2 as weekend.",
                     "cachedContents": {"non_null": 3, "null": 0, "top": [{"item": "1"}, {"item": "2"}]}}],
        "grants": ["dropped"],
    }
    t = fetch.trim_metadata(full)
    assert "grants" not in t
    assert t["columns"][0]["description"].startswith("Represents 1 as weekday")
    assert t["columns"][0]["top"] == ["1", "2"]
    assert t["rowsUpdatedAt_utc"].endswith("Z")
    assert t["attachments"][0]["filename"] == "a.pdf"


def test_trim_metadata_never_saves_samples_of_identifier_columns():
    def col(field, name):
        return {"fieldName": field, "name": name, "cachedContents": {
            "non_null": 5, "null": 1, "smallest": "SECRET-1", "largest": "SECRET-9", "top": [{"item": "SECRET-5"}]}}

    private = [col("vehicle_id", "Vehicle ID"), col("violation_id", "Violation ID"), col("plate", "Plate"),
               col("x1", "License Plate"), col("summons_number", "Summons Number")]
    t = fetch.trim_metadata({"id": "kh8p-hcbm", "columns": private + [col("bus_route_id", "Bus Route ID")]})
    assert "SECRET" not in json.dumps(t["columns"][:-1])
    for c in t["columns"][:-1]:
        assert c["top"] == [] and c["smallest"] is None and c["largest"] is None and c["non_null"] == 5
        assert c["note"] == fetch.SAMPLES_WITHHELD
    assert t["columns"][-1]["top"] == ["SECRET-5"] and "note" not in t["columns"][-1]
    for public in ("violation_type", "violation_status", "stop_id", "route_id", "timepoint_stop_id"):
        assert not fetch.is_identifier(public)


def test_trim_metadata_never_saves_sample_times_of_single_violations():
    cc = {"non_null": 5, "null": 1, "smallest": "SECRET-1", "largest": "SECRET-9", "top": [{"item": "SECRET-5"}]}
    cols = [{"fieldName": f, "name": f, "dataTypeName": t, "cachedContents": cc} for f, t in
            (("first_occurrence", "calendar_date"), ("last_occurrence", "calendar_date"), ("other", "fixed_timestamp"))]
    t = fetch.trim_metadata({"id": "kh8p-hcbm", "columns": cols})
    assert "SECRET" not in json.dumps(t)
    assert all(c["note"] == fetch.TIMES_WITHHELD and c["non_null"] == 5 for c in t["columns"])
    # elsewhere a date column holds whole months or hours, not single events
    assert fetch.trim_metadata({"id": "cudb-vcni", "columns": cols})["columns"][0]["top"] == ["SECRET-5"]


def test_mta_documents_are_linked_not_committed():
    assert list(fetch.META.glob("*.txt")) == []
    table = (fetch.META / "DOCUMENTS.md").read_text(encoding="utf-8")
    n = 0
    for p in sorted(fetch.META.glob("*.json")):
        for a in json.loads(p.read_text(encoding="utf-8"))["attachments"]:
            assert f"/api/views/{p.stem}/files/{a['assetId']}" in table, a["filename"]
            n += 1
    assert n == 12 and len(re.findall(r"`[0-9a-f]{64}`", table)) == 12


def test_committed_metadata_holds_no_vehicle_or_fine_identifier():
    seen = []
    for p in sorted(fetch.META.glob("*.json")):
        text = p.read_text(encoding="utf-8")
        assert not re.search(r"(?<![0-9A-Za-z])[0-9a-fA-F]{40,}(?![0-9A-Za-z])", text), f"long hash in {p.name}"
        for c in json.loads(text)["columns"]:
            if fetch.is_identifier(c["fieldName"]):
                seen.append(c["fieldName"])
                assert c["top"] == [] and c["smallest"] is None and c["largest"] is None, (p.name, c["fieldName"])
    assert sorted(seen) == ["vehicle_id", "violation_id"]


def test_committed_metadata_holds_no_time_of_a_single_violation():
    text = (fetch.META / "kh8p-hcbm.json").read_text(encoding="utf-8")
    times = [c for c in json.loads(text)["columns"] if c["dataTypeName"] in fetch.TIME_TYPES]
    assert [c["fieldName"] for c in times] == ["first_occurrence", "last_occurrence"]
    for c in times:
        assert c["top"] == [] and c["smallest"] is None and c["largest"] is None and c["note"] == fetch.TIMES_WITHHELD
    assert not re.search(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d", text)


# --- csv helpers ------------------------------------------------------------


def test_write_read_csv_gz_roundtrip(tmp_path):
    rows = [{"a": 1, "b": "x"}, {"a": 2, "b": "y"}]
    p = tmp_path / "t.csv.gz"
    fetch.write_csv(p, rows)
    back = fetch.read_csv(p)
    assert back == [{"a": "1", "b": "x"}, {"a": "2", "b": "y"}]


def test_csv_gz_is_byte_stable(tmp_path):
    rows = [{"a": 1, "b": "x"}]
    p1, p2 = tmp_path / "a.csv.gz", tmp_path / "b.csv.gz"
    fetch.write_csv(p1, rows)
    fetch.write_csv(p2, rows)
    assert p1.read_bytes() == p2.read_bytes()
