"""The comparison helpers of reproduce.py: what counts as the same, and that a real difference is caught."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("reproduce", ROOT / "reproduce.py")
rep = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rep)


def test_number_gap():
    assert rep.number_gap(1.0, 1.0) == 0 and rep.number_gap(float("nan"), float("nan")) == 0
    assert rep.number_gap(0.5, 0.5 + 1e-12) < rep.TOL < rep.number_gap(0.5, 0.5 + 1e-6)
    assert rep.number_gap(1e6, 1e6 + 1e-5) < rep.TOL  # relative above 1
    assert rep.number_gap(1.0, float("nan")) == float("inf")


def test_json_ignores_run_times_only():
    a = {"seconds": 3.1, "x": [1, {"y": 0.25, "seconds": 9}], "s": "no", "f": True}
    b = {"seconds": 7.7, "x": [1, {"y": 0.25 + 1e-13}], "s": "no", "f": True}
    assert rep.compare_json(a, b)[1] == []
    for other in ({**b, "s": "yes"}, {**b, "f": 1}, {**b, "x": [1]}, {**b, "new": 1}, {**b, "x": [1, {"y": 0.26}]}):
        assert len(rep.compare_json(a, other)[1]) == 1, other


@pytest.mark.parametrize("new, ok", [
    ("r,e,att\nQ5,0,0.10000000000001\nM2,1,\n", True), ("r,e,att\nQ5,0,0.1001\nM2,1,\n", False),
    ("r,e,att\nQ6,0,0.1\nM2,1,\n", False), ("r,e,att\nQ5,0,0.1\n", False), ("r,e,b\nQ5,0,0.1\nM2,1,\n", False),
    ("r,e,att\nQ5,0,0.1\nM2,1,0\n", False),
])
def test_csv(tmp_path, new, ok):
    (tmp_path / "a.csv").write_text(new, encoding="utf-8")
    (tmp_path / "b.csv").write_bytes(b"r,e,att\r\nQ5,0,0.1\r\nM2,1,\r\n")
    assert (rep.compare_csv(tmp_path / "a.csv", tmp_path / "b.csv")[1] == []) is ok


def test_folder_must_hold_the_same_files(tmp_path):
    for d in ("new", "old"):
        (tmp_path / d).mkdir()
        (tmp_path / d / "a.json").write_text(json.dumps({"v": 1}), encoding="utf-8")
    assert rep.compare_folder(tmp_path / "new", tmp_path / "old")[0]
    (tmp_path / "old" / "b.csv").write_text("x\n1\n", encoding="utf-8")
    ok, note = rep.compare_folder(tmp_path / "new", tmp_path / "old")
    assert not ok and "b.csv" in note


def test_line_endings_and_build_time(tmp_path):
    (tmp_path / "a").write_bytes(b"x\r\ny\r\n")
    (tmp_path / "b").write_bytes(b"x\ny\n")
    (tmp_path / "c").write_bytes(b"x\nz\n")
    assert rep.same_text(tmp_path / "a", tmp_path / "b") and not rep.same_text(tmp_path / "a", tmp_path / "c")
    assert rep.strip_build_time("Built 2026-12-23 20:13 UTC by") == rep.strip_build_time("Built 2026-01-01 00:00 UTC by")


def test_a_failing_command_is_a_fail_and_the_next_step_still_runs(tmp_path, capsys):
    r = rep.Run(tmp_path)
    r.step("broken", ["-c", "raise SystemExit(3)"], lambda out: (True, "not reached"))
    r.step("wrong", ["-c", "print('hi')"], lambda out: (False, "differs"))
    r.step("fine", ["-c", "print('hi')"], lambda out: (True, rep.last_line(out)))
    lines = capsys.readouterr().out.splitlines()
    assert [x[:4] for x in lines] == ["FAIL", "FAIL", "PASS"] and "exit 3" in lines[0] and lines[2].endswith("hi")
    assert (r.passed, r.failed) == (1, 2)
