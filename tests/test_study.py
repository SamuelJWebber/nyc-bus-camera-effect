"""Fixture tests for the study plumbing in nbc.study (no network, no real data)."""
import numpy as np
import pandas as pd
import pytest

from nbc import study
from nbc.study import Config


def test_route_root_and_express():
    """Same-number locals are found from SBS names; express prefixes are flagged, S79+ and BX routes are not."""
    assert study.route_root("M15+") == "M15"
    assert study.route_root("M14A") == "M14"
    assert study.route_root("BX12") == "BX12"
    assert study.is_express("SIM1C") and study.is_express("BXM2") and study.is_express("QM15") and study.is_express("X27")
    assert not study.is_express("S79+") and not study.is_express("BX12+") and not study.is_express("B103")


def _treat():
    return pd.DataFrame({
        "route": ["R1", "R1", "R2"],
        "program": ["ABLE", "ACE", "ACE"],
        "implementation_date": pd.to_datetime(["2020-02-19", "2024-06-20", "2024-09-30"]),
    })


def _viol():
    # R1 has 80 bus-lane records in 2019-10 (before its 2020-02 date) -> camera start moves to 2019-10.
    # R1 has 10 ACE-type records in 2024-05 (below the threshold) -> ACE start stays 2024-06.
    return pd.DataFrame({
        "bus_route_id": ["R1", "R1", "R1", "R2"],
        "month": pd.to_datetime(["2019-10-01", "2024-05-01", "2024-06-01", "2024-09-01"]),
        "violation_type": ["MOBILE BUS LANE", "MOBILE BUS STOP", "MOBILE BUS STOP", "MOBILE DOUBLE PARKED"],
        "violation_status": ["VIOLATION ISSUED"] * 4,
        "count": [80, 10, 500, 400],
    })


def test_testing_records_do_not_move_start():
    """Records that were never issued (camera testing) do not move the camera start earlier."""
    v = _viol()
    v.loc[0, "violation_status"] = "TECHNICAL ISSUE/OTHER"
    st = study.camera_starts(Config(), _treat(), v).set_index(["route", "program"])
    assert st.loc[("R1", "ABLE"), "s"] == pd.Timestamp("2020-02-01")


def test_camera_starts_detection_and_first_fine():
    """s moves earlier when the violation file shows >= threshold records earlier; f = month(impl + 60 days); b = s-1."""
    st = study.camera_starts(Config(), _treat(), _viol()).set_index(["route", "program"])
    r1 = st.loc[("R1", "ABLE")]
    assert r1["s"] == pd.Timestamp("2019-10-01") and r1["s_impl"] == pd.Timestamp("2020-02-01")
    assert r1["f"] == pd.Timestamp("2020-04-01")  # 2020-02-19 + 60 days = 2020-04-19
    assert r1["b"] == pd.Timestamp("2019-09-01")
    ace = st.loc[("R1", "ACE")]
    assert ace["s"] == pd.Timestamp("2024-06-01")  # 10 records < 50 do not move it
    assert ace["f"] == pd.Timestamp("2024-08-01")
    r2 = st.loc[("R2", "ACE")]
    assert r2["f"] == pd.Timestamp("2024-11-01") and r2["b"] == pd.Timestamp("2024-08-01")


def test_first_fine_override_wins():
    cfg = Config(first_fine_overrides={"R2|ACE": "2024-12-15"})
    st = study.camera_starts(cfg, _treat(), _viol()).set_index(["route", "program"])
    assert st.loc[("R2", "ACE"), "f"] == pd.Timestamp("2024-12-01")


def test_events_censor_and_placebo(monkeypatch):
    """An ABLE event is censored at the same route's ACE camera start; a placebo shifts b, s, f by 12 and censors at true s."""
    st = study.camera_starts(Config(), _treat(), _viol())
    monkeypatch.setattr(study, "SET_A", ["R1"])
    monkeypatch.setattr(study, "SET_B", ["R2"])
    ev = study.build_events(st, "AB").set_index("event_id")
    assert ev.loc["R1|ABLE", "censor_from"] == pd.Timestamp("2024-06-01")
    assert pd.isna(ev.loc["R2|ACE", "censor_from"])
    pl = study.build_events(st, "AB", placebo_shift=12).set_index("event_id")
    assert pl.loc["R2|ACE", "event_month"] == pd.Timestamp("2023-11-01")
    assert pl.loc["R2|ACE", "ref_month"] == pd.Timestamp("2023-08-01")
    assert pl.loc["R2|ACE", "censor_from"] == pd.Timestamp("2024-09-01")  # true camera start
    assert pl.loc["R1|ABLE", "censor_from"] == pd.Timestamp("2019-10-01")  # min(ACE start, true s)


def test_split_segments_finds_route_specific_jump_only():
    """A +40% mileage step on one route splits it; a borough-wide +40% step on every route does not."""
    months = pd.date_range("2021-01-01", periods=36, freq="MS")
    rows = []
    rng = np.random.default_rng(0)
    for r in range(6):
        for i, m in enumerate(months):
            mil = 1000 * (1 + 0.01 * rng.standard_normal())
            if i >= 12:
                mil *= 1.4  # borough-wide step: every route
            if r == 0 and i >= 24:
                mil *= 1.4  # route-specific step on R0
            rows.append(dict(route=f"R{r}", month=m, borough="X", mileage=mil, y=np.log(10.0), usable=True))
    panel = pd.DataFrame(rows)
    routes = pd.DataFrame({"route": [f"R{r}" for r in range(6)], "borough": "X"})
    out = study.split_segments(panel, routes, Config(jump_threshold=0.25), [])
    cuts = out.attrs["cuts"]
    assert list(cuts) == ["R0"]
    seg = out[out.route == "R0"].set_index("month")["segment"]
    assert seg.iloc[0] == 0 and seg.iloc[-1] == 1
    assert out[(out.route == "R0") & (~out.usable)].shape[0] == 1


def test_redesign_split_only_when_mileage_changes():
    months = pd.date_range("2022-01-01", periods=12, freq="MS")
    rows = []
    for r, step in (("A", 1.0), ("B", 1.3)):
        for i, m in enumerate(months):
            mil = 1000 * (step if i >= 6 else 1.0)
            rows.append(dict(route=r, month=m, borough="Bx", mileage=mil, y=0.0, usable=True))
    panel = pd.DataFrame(rows)
    routes = pd.DataFrame({"route": ["A", "B"], "borough": "Bx"})
    # jump threshold high so only the redesign rule acts
    out = study.split_segments(panel, routes, Config(jump_threshold=5.0, redesign_mileage_threshold=0.10), [{"date": "2022-06-26", "routes": ["A", "B"]}])
    assert out.attrs["cuts"] == {"B": ["2022-06-01"]}
    assert not out[(out.route == "A") & (out.month == "2022-06-01")]["usable"].iloc[0]  # month dropped for both
    assert out[out.route == "A"]["segment"].max() == 0


@pytest.mark.parametrize("post,pre,plac,expected", [
    (dict(est=0.04, lo=0.01, hi=0.07), dict(est=0, lo=-0.01, hi=0.01), [True, True], "yes"),
    (dict(est=0.04, lo=0.01, hi=0.07), dict(est=0.03, lo=0.01, hi=0.05), [True, True], "cannot tell"),
    (dict(est=0.04, lo=0.01, hi=0.07), dict(est=0, lo=-0.01, hi=0.01), [True, False], "cannot tell"),
    (dict(est=0.04, lo=0.01, hi=0.07), dict(est=0, lo=-0.01, hi=0.01), [True, None], "cannot tell"),  # unrun placebo
    (dict(est=0.0, lo=-0.015, hi=0.015), dict(est=0, lo=-0.01, hi=0.01), [False], "no"),
    (dict(est=-0.05, lo=-0.08, hi=-0.02), dict(est=0, lo=-0.01, hi=0.01), [True], "cannot tell"),  # wider than band
    (dict(est=-0.0087, lo=-0.0168, hi=-0.0005), dict(est=0, lo=-0.01, hi=0.01), [True], "no, slower"),
    (dict(est=0.01, lo=-0.03, hi=0.05), dict(est=0, lo=-0.01, hi=0.01), [True], "cannot tell"),
])
def test_verdict_rule(post, pre, plac, expected):
    """SPEC section 9 thresholds, in percent of speed."""
    assert study.verdict(post, pre, plac) == expected


def test_default_redesign_split_is_unconditional_and_no_jump_rule():
    """Frozen-candidate default: every route a redesign lists is split at its month; mileage swings alone split nothing."""
    months = pd.date_range("2022-01-01", periods=12, freq="MS")
    rows = [dict(route=r, month=m, borough="Bx", mileage=1000 * (2.0 if (r == "C" and i >= 6) else 1.0), y=0.0, usable=True)
            for r in ("A", "C") for i, m in enumerate(months)]
    panel = pd.DataFrame(rows)
    routes = pd.DataFrame({"route": ["A", "C"], "borough": "Bx"})
    out = study.split_segments(panel, routes, Config(), [{"date": "2022-06-26", "routes": ["A"]}])
    assert out.attrs["cuts"] == {"A": ["2022-06-01"]}


def test_control_anticipation_regression():
    """Requiring controls >= k months from their own camera start drops near-start controls cleanly."""
    from nbc import estimator
    months = pd.date_range("2022-01-01", periods=15, freq="MS")
    # T starts at 2022-07 (b=2022-06); C1..C3 start at 2022-11 (4 months after t=2022-07), C4..C6 start at 2023-03 (8 months after)
    starts = {"T": "2022-07-01", "C1": "2022-11-01", "C2": "2022-11-01", "C3": "2022-11-01",
              "C4": "2023-03-01", "C5": "2023-03-01", "C6": "2023-03-01"}
    rows = [dict(route=r, month=m, borough="X", y=1.0, usable=True, segment=0) for r in starts for m in months]
    panel = pd.DataFrame(rows)
    routes = pd.DataFrame([dict(route=r, borough="X", first_camera_month=pd.Timestamp(s), eligible_control=True)
                           for r, s in starts.items()])
    ev = pd.DataFrame([dict(event_id="T|ACE", route="T", ref_month=pd.Timestamp("2022-06-01"),
                            event_month=pd.Timestamp("2022-07-01"))])
    r0 = estimator.estimate(panel, routes, ev, e_min=0, e_max=0, anticipation=0, n_boot=0)
    r6 = estimator.estimate(panel, routes, ev, e_min=0, e_max=0, anticipation=6, n_boot=0)
    assert len(r0.control_routes("T|ACE", 0)) == 6
    assert set(r6.control_routes("T|ACE", 0)) == {"C4", "C5", "C6"}

    robust_json = study.RESULTS / "robust" / "summary.json"
    if robust_json.exists():
        import json
        d = json.loads(robust_json.read_text(encoding="utf-8"))
        sens = d.get("sensitivity_after_breaker_round1") or {}
        assert "control_anticipation" in sens["AB"] and "control_anticipation" in sens["H"]
        assert set(sens["AB"]["control_anticipation"]) == {"months_3", "months_6", "months_12"}
        assert set(sens["H"]["control_anticipation"]) == {"months_3", "months_6"}
        h6 = sens["H"]["control_anticipation"]["months_6"]
        assert h6["n_events_post"] == 8 and h6["reading"] == "cannot tell"
