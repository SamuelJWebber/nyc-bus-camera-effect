"""Wording fixed on 2026-12-23 after an AI review session: what the interval rules out, and how spec came before result."""
from __future__ import annotations

import importlib.util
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
    for rel in ("README.md", "paper/paper.md", "dist/index.html", "src/nbc/page.py"):
        assert not re.search(r"\+1(\.0)?% or more", _read(rel)), rel
    assert "No, not by more than about 1%." in _read("README.md")


def test_nothing_a_public_reader_gets_names_a_working_note():
    """SPEC.md is frozen and names one; docs/ERRATA.md says so. Working notes themselves are not in the public copy."""
    notes = re.compile(r"\b(BRIEF|RULES|HANDOFF|PUBLIC-READINESS)\.md\b|\bRUN-20\d\d|dist/screens")
    files = [ROOT / "README.md", ROOT / "REGISTERED.md", ROOT / "reproduce.py", ROOT / "dist/index.html"]
    files += [f for d in ("docs", "paper", "src", "checks", "tools", "data") for f in (ROOT / d).rglob("*")
              if f.suffix in (".md", ".py", ".json")]
    assert len(files) > 25
    for f in files:
        assert not notes.search(f.read_text(encoding="utf-8")), f.relative_to(ROOT)


def test_readme_and_page_state_the_evidence_for_spec_before_result():
    for rel in ("README.md", "dist/index.html"):
        text = _read(rel)
        for part in ("frozen in commit c3b8e5c at 16:12:01 UTC", "commit c15366e at 16:12:48 UTC, 47 seconds later",
                     "The only evidence of that order in", "it does not show when the runs were started",
                     "changed after the freeze"):
            assert part in text, (rel, part)


def test_one_disclosure_everywhere_and_no_reviewer_who_sounds_human():
    from nbc.page import DISCLOSURE
    for rel in ("README.md", "paper/paper.md", "dist/index.html"):
        text = _read(rel)
        assert DISCLOSURE in text, rel
        plain = re.sub(r"</?(code|strong)>|[`*]", "", text)
        assert ("history was rewritten: files and sample values were left out (working notes, sample identifiers and "
                "times, the texts of MTA documents, data tables with exact times, old screenshots, earlier prints of th") in plain, rel
        assert ("commits that only touched left-out files are gone, and words in files and commit messages were replaced "
                "or cut (names, paths, words from the working sessions, test-run tags, commit ids), in the frozen SPEC.md "
                "too (a working note's name and a commit id; no rule and no number)") in plain, rel
        limits = plain[plain.index({"README.md": "What this does not show", "paper/paper.md": "6. What this does not show",
                                    "dist/index.html": "What this can’t tell you"}[rel]):]
        assert ("The rules were committed 47 seconds before the first results. That proves the order in this history, not "
                "when the runs started.") in limits, rel
        assert "the order and times of the commits that remain are unchanged, and commit ids differ from the private original" in text, rel
        assert "github.com/SamuelJWebber" not in text, rel
        assert "no outside person has reviewed it." in text and "other than the author" not in text, rel  # says nothing of the author
        assert not re.search(r"(outside|independent|separate|another) review(er)?\b", text, re.I), rel


def _check(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "checks" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_first_screens_show_the_three_results_and_link_the_full_list():
    reg = _check("registered")
    assert reg.OUT.read_text(encoding="utf-8") == reg.build()
    assert all(-2 < d["lo"] and d["hi"] < 2 for d in reg.other_ways(reg.runs()).values())  # each reads "no"
    v = reg.load("results/verdict.json")
    st = reg.load("results/stretches/summary.json")["primary"]["headline_D_mile_weighted"]
    want = [reg.ci(v["set_A_ABLE_2022_23"]["post_e0_11_pct"]), reg.ci(v["set_B_ACE_2024_new_routes"]["post_e0_11_pct"]),
            reg.ci({k: st[f"{k}_pct"] for k in ("est", "lo", "hi")})]
    tops = {"README": _read("README.md").split("![Line chart")[0],
            "page": _read("dist/index.html").translate({0x2212: "-", 0x2013: "-", 0x2019: "'"})
            .split("month by month")[0],
            "paper": _read("paper/paper.md").split("## 2.")[0]}
    for where, text in tops.items():
        at = [text.index(x) for x in want]
        assert at == sorted(at), where  # the least flattering first
        n = v["verdict_set_A_plus_B"]
        assert f"On {n['n_events_with_post_estimates']} of the {n['n_events']} routes that got their first cameras in 2022-24," in text, where
        for part in ("no, slower", "cannot tell", "by the rule's label.", "This does not settle whether cameras slowed buses.",
                     "0.92% below their reference month", "+0.05% (-0.68% to +0.82%)", "2.80% short of it (-5.33% to -0.44%)",
                     "Both adjustments were added later", "; the last month used is October 2025)", "not by more than about 1%", "sped up 0.0% more than buses on same-borough routes still waiting",
                     "That is not proof of zero: the 0.0% averages one group of routes below zero and one above.",
                     "it is not cameras against no cameras: 24 of the 55 routes they are compared with run on streets that have the city's own fixed cameras.",
                     "by a rule fixed in advance", "Everything fixed in advance, with its result",
                     "computed from public records", "No outside person has reviewed this."):
            assert part in text, (where, part)
        assert "47 seconds" not in text, where  # it shows an order, not a reason to trust the result
    assert all("Samuel J. Webber, December 2026" in text for text in tops.values())
    assert b"/Author (Samuel J. Webber)" in (ROOT / "paper" / "paper.pdf").read_bytes()
    assert "nyc-bus-camera-effect" in tops["page"] and 'name = "nyc-bus-camera-effect"' in _read("pyproject.toml")


def test_the_numbers_in_the_paper_are_the_ones_in_the_files():
    mod = _check("paper_numbers")
    text = (ROOT / "paper" / "paper.md").read_text(encoding="utf-8")
    assert len(mod.expected()) > 40 and mod.missing(text) == []
    assert len(mod.missing(text.replace("+0.13% | -0.80% to +1.29%", "+0.14% | -0.80% to +1.29%"))) == 1
