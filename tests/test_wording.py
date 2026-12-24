"""Wording an outside review asked for on 2026-12-23: what the interval rules out, and how spec came before result."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    text = (ROOT / rel).read_text(encoding="utf-8")
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", text) if rel.endswith(".html") else text.replace("`", ""))


def test_nobody_says_the_interval_rules_out_one_percent_itself():
    hi = json.loads((ROOT / "results/verdict.json").read_text(encoding="utf-8"))["verdict_set_A_plus_B"][
        "post_e0_11_pct"]["hi"]
    assert hi > 1.0  # so +1% itself is inside the interval
    for rel in ("README.md", "HANDOFF.md", "dist/index.html", "src/nbc/page.py"):
        assert not re.search(r"\+1(\.0)?% or more", _read(rel)), rel
    assert "rules out a gain of more than about +1%" in _read("README.md")


def test_readme_and_page_state_the_evidence_for_spec_before_result():
    for rel in ("README.md", "dist/index.html"):
        text = _read(rel)
        for part in ("frozen in commit c3b8e5c at 16:12:01 UTC", "commit c15366e at 16:12:48 UTC, 47 seconds later",
                     "The only evidence of that order in", "it does not show when the runs were started",
                     "changed after the freeze"):
            assert part in text, (rel, part)
