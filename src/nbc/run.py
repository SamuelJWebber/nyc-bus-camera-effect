"""Run the event studies of SPEC.md and write results/<stage>/.

    PYTHONPATH=src python3 -m nbc.run design      # first ten ABLE routes (settles [D] choices)
    PYTHONPATH=src python3 -m nbc.run confirm     # sets A, B, A+B (verdict), add-on; frozen spec only
    PYTHONPATH=src python3 -m nbc.run heldout     # ACE 2025-26; frozen spec only

`confirm` and `heldout` refuse to run unless SPEC.md says "Version: **v1" (frozen).
"""
from __future__ import annotations

import dataclasses
import json
import sys
import time

import numpy as np
import pandas as pd

from nbc import estimator, study
from nbc.study import Config, pct

SPEC = study.ROOT / "SPEC.md"


def frozen() -> bool:
    return "Version: **v1" in SPEC.read_text(encoding="utf-8")


def estimate(panel, routes, events, cfg: Config, control_rule="not_yet_treated_eventually", borough_match=True,
             extra_windows=None, balanced=None):
    windows = {"post": cfg.post_window, "pre": cfg.pre_window, "post_12_23": (12, 23)}
    if extra_windows:
        windows.update(extra_windows)
    res = estimator.estimate(
        panel[["route", "month", "y", "usable", "segment"]], routes, events,
        e_min=cfg.e_min, e_max=cfg.e_max, control_rule=control_rule, borough_match=borough_match,
        min_controls=cfg.min_controls, n_boot=cfg.n_boot, seed=cfg.seed, windows=windows, balanced=balanced)
    return res


def summary_dict(res, name):
    s = res.summaries.set_index("window").loc[name]
    return dict(est=float(s["estimate"]), lo=float(s["lo"]), hi=float(s["hi"]), se=float(s["se"]),
                n_e=int(s["n_e"]))


def as_pct(d):
    return {k: (round(pct(v), 2) if k in ("est", "lo", "hi") else v) for k, v in d.items()}


class Runner:
    def __init__(self, cfg: Config, stage: str):
        self.cfg = cfg
        self.stage = stage
        self.out = study.RESULTS / stage
        self.out.mkdir(parents=True, exist_ok=True)
        self.speeds = study.load_speeds(cfg)
        self.starts = study.camera_starts(cfg)
        self.routes = study.build_routes(self.speeds, self.starts)
        self.redesigns = study.structural_breaks(self.speeds)
        self._panels = {}
        self.log = {}

    def panel(self, outcome="y", covid_drop=None, v0_splits=False):
        cfg = self.cfg if covid_drop is None else dataclasses.replace(self.cfg, covid_drop=covid_drop)
        if v0_splits:
            cfg = dataclasses.replace(cfg, jump_threshold=0.25, redesign_mileage_threshold=0.10)
        key = (outcome, cfg.covid_drop, v0_splits)
        if key not in self._panels:
            self._panels[key] = study.build_panel(cfg, outcome, self.redesigns, speeds=self.speeds,
                                                  routes=self.routes)
        return self._panels[key]

    def run(self, name, events, outcome="y", control_rule="not_yet_treated_eventually", borough_match=True,
            covid_drop=None, save_curve=True, routes=None, extra_windows=None, balanced=None, v0_splits=False):
        t0 = time.time()
        p = self.panel(outcome, covid_drop, v0_splits)
        if events.empty:
            self.log[name] = {"n_events": 0}
            return None
        res = estimate(p, self.routes if routes is None else routes, events, self.cfg, control_rule,
                       borough_match, extra_windows, balanced)
        d = {w: summary_dict(res, w) for w in res.summaries["window"]}
        n_used = int(res.per_event.loc[res.per_event["used"], "event_id"].nunique()) if len(res.per_event) else 0
        pe = res.per_event
        n_post = int(pe.loc[pe["used"] & (pe["e"] >= 0), "event_id"].nunique()) if len(pe) else 0
        self.log[name] = {"n_events": int(len(events)), "n_events_with_estimates": n_used,
                          "n_events_with_post_estimates": n_post,
                          "summaries_logpoints": d, "summaries_pct": {k: as_pct(v) for k, v in d.items()},
                          "seconds": round(time.time() - t0, 1)}
        if save_curve:
            res.att.to_csv(self.out / f"att_{name}.csv", index=False, lineterminator="\n")
            res.per_event.to_csv(self.out / f"per_event_{name}.csv", index=False, lineterminator="\n")
        return res

    def save(self, extra=None):
        meta = {"stage": self.stage, "config": study.to_jsonable(dataclasses.asdict(self.cfg)),
                "runs": self.log, "cuts": self._panels.get(("y", self.cfg.covid_drop, False), pd.DataFrame()).attrs.get("cuts"),
                "cbd_routes": self._panels.get(("y", self.cfg.covid_drop, False), pd.DataFrame()).attrs.get("cbd_routes"),
                "redesigns_used": self.redesigns}
        if extra:
            meta.update(extra)
        self.starts.to_csv(self.out / "camera_starts.csv", index=False, lineterminator="\n")
        (self.out / "summary.json").write_text(json.dumps(study.to_jsonable(meta), indent=1), encoding="utf-8")


def overnight_events(ev):
    return ev[ev["ref_month"] >= pd.Timestamp("2023-02-01")]


def standard_battery(r: Runner, label: str, ev: pd.DataFrame, which: str):
    """Primary, placebos, secondaries and robustness for one sample."""
    res = r.run(f"{label}_primary", ev)
    r.run(f"{label}_placebo12", study.build_events(r.starts, which, placebo_shift=12), extra_windows={"placebo": (0, 9)})
    ov = overnight_events(ev)
    if len(ov):
        night = r.run(f"{label}_overnight", ov, outcome="overnight")
        # SPEC 10: daytime from the same file on the same events: those with an overnight estimate
        used = set(night.per_event.loc[night.per_event["used"], "event_id"]) if night is not None else set()
        r.run(f"{label}_daytime_hourlyfile", ov[ov["event_id"].isin(used)], outcome="daytime")
    r.run(f"{label}_peak", ev, outcome="y_peak")
    r.run(f"{label}_offpeak", ev, outcome="y_offpeak")
    r.run(f"{label}_R1_never_too", ev, control_rule="not_yet_or_never")
    r.run(f"{label}_R4_covid_dropped", ev, covid_drop=True)
    r.run(f"{label}_R7_no_borough", ev, borough_match=False)
    r.run(f"{label}_R5_balanced_m12_p11", ev, balanced=(-12, 11))
    r.run(f"{label}_R6_no_coopened_lanes", ev[~ev["route"].isin(study.COOPENED_LANES)])
    r.run(f"{label}_R8_date_at_camera_start", study.build_events(r.starts, which, date_at="s"))
    r.run(f"{label}_R12_v0_mileage_splits", ev, v0_splits=True)
    # naive contrasts
    p = r.panel("y")
    try:
        ba = estimator.before_after(p, ev, pre=(-15, -4), post=(0, 11))
        r.log[f"{label}_naive_before_after"] = study.to_jsonable(ba)
    except Exception as exc:  # report, do not hide
        r.log[f"{label}_naive_before_after"] = {"error": repr(exc)}
    try:
        tw = estimator.twfe_static(p, r.routes, ev)
        r.log[f"{label}_naive_twfe_static"] = study.to_jsonable(tw)
        twe = estimator.twfe_event_study(p, r.routes, ev, e_min=r.cfg.e_min, e_max=r.cfg.e_max)
        twe.to_csv(r.out / f"twfe_{label}.csv", index=False, lineterminator="\n")
    except Exception as exc:
        r.log[f"{label}_naive_twfe"] = {"error": repr(exc)}
    return res


def main(argv):
    stage = argv[1] if len(argv) > 1 else "design"
    cfg = Config()
    if stage != "design" and not frozen():
        sys.exit("SPEC.md is not frozen (v1); confirm/heldout refuse to run.")
    r = Runner(cfg, stage)
    if stage == "design":
        ev = study.build_events(r.starts, "design")
        standard_battery(r, "design", ev, "design")
    elif stage == "confirm":
        for which in ("AB", "A", "B"):
            ev = study.build_events(r.starts, which)
            standard_battery(r, which, ev, which)
        r.run("addon_primary", study.build_events(r.starts, "addon"))
    elif stage == "heldout":
        ev = study.build_events(r.starts, "H")
        standard_battery(r, "H", ev, "H")
    r.save()
    print(json.dumps({k: v.get("summaries_pct", v) for k, v in r.log.items()}, indent=1, default=str)[:6000])


if __name__ == "__main__":
    main(sys.argv)
