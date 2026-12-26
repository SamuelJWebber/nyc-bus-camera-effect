"""Tests for nbc.page: the page is built from the real results/ into a tmp dir and checked against the files."""
from __future__ import annotations

import csv
import json
import math
import re
import shutil
import subprocess
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

import pytest

from nbc import page

MINUS = "−"


def pct_str(v: float) -> str:
    """Independent of page.fmt_pct: one decimal, explicit sign, typographic minus; zero unsigned."""
    if round(v, 1) == 0:
        return "0.0%"
    return f"{v:+.1f}%".replace("-", MINUS)


class Tags(HTMLParser):
    """Collect start tags with their attributes and the <svg> they sit in."""

    def __init__(self):
        super().__init__()
        self.tags: list[tuple[str, dict, int | None]] = []
        self.svg_index = -1
        self.in_svg: int | None = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "svg":
            self.svg_index += 1
            self.in_svg = self.svg_index
        self.tags.append((tag, a, self.in_svg))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag == "svg":
            self.in_svg = None

    def handle_endtag(self, tag):
        if tag == "svg":
            self.in_svg = None


def need(path: Path):
    if not path.exists():
        pytest.skip(f"{path} not present")


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    for k in ("verdict", "att_ab", "att_h"):
        need(page.PATHS[k])
    out = tmp_path_factory.mktemp("dist") / "index.html"
    page.build(out)
    return out.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def verdict():
    need(page.PATHS["verdict"])
    return json.loads(page.PATHS["verdict"].read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def tags(built):
    p = Tags()
    p.feed(built)
    return p


def paragraph(html: str, pid: str) -> str:
    m = re.search(rf'<p[^>]*id="{pid}"[^>]*>(.*?)</p>', html, re.S)
    assert m, f"no paragraph #{pid}"
    return re.sub(r"<[^>]+>", "", m.group(1))


def zero_n_months(path: Path) -> set[int]:
    with open(path, newline="", encoding="utf-8") as fh:
        return {int(r["e"]) for r in csv.DictReader(fh) if int(float(r["n_events"] or 0)) == 0 or not r["att"]}


def drawn_months(path: Path) -> list[int]:
    with open(path, newline="", encoding="utf-8") as fh:
        return sorted(int(r["e"]) for r in csv.DictReader(fh) if int(float(r["n_events"] or 0)) > 0 and r["att"])


# --------------------------------------------------------------------------------------------- headline

def test_headline_verdict_word_and_numbers_match_verdict_json(built, verdict):
    ans = paragraph(built, "answer")
    word = verdict["headline"]["verdict"]
    assert ans.startswith(f"No, not by more than about {verdict['verdict_set_A_plus_B']['post_e0_11_pct']['hi']:.0f}%." if word == "no" else page.VERDICT_WORD[word] + ".")
    post = verdict["verdict_set_A_plus_B"]["post_e0_11_pct"]
    assert pct_str(post["est"]) in ans
    assert f"95% interval {pct_str(post['lo'])} to {pct_str(post['hi'])}" in ans
    if word == "no":
        v = verdict["verdict_set_A_plus_B"]
        assert f"On {v['n_events_with_post_estimates']} of the {v['n_events']} routes that got their first cameras" in ans
        with open(page.ROOT / "results" / "confirm" / "per_event_AB_primary.csv", newline="", encoding="utf-8") as fh:
            last = max(row["month"] for row in csv.DictReader(fh) if row["used"] == "True" and 0 <= int(row["e"]) <= 11)
        assert f"the last month used is {date.fromisoformat(last):%B %Y}" in ans


def test_held_out_line_matches_verdict_json(built, verdict):
    held = paragraph(built, "held-out")
    hv = verdict["held_out_ACE_2025_26"]
    h = hv["post_e0_11_pct"]
    n_post = hv.get("n_events_with_post_estimates", hv.get("n_events_with_estimates"))
    assert f"{n_post} of {hv['n_events']} routes" in held
    agrees = bool(verdict["headline"]["held_out_agrees"])
    hword = str(verdict["headline"]["held_out_verdict"])
    if agrees and hword == "no":
        assert "routes that got cameras in 2025–26 show no gain over their first six months or so either" in held
        assert "Set B" in held
    else:
        assert ("do not agree" in held) == (not agrees) and ("agree" in held)
    assert pct_str(h["est"]) in held and pct_str(h["lo"]) in held and pct_str(h["hi"]) in held
    few = sorted(int(e) for e, n in verdict["events_by_e"]["H"].items() if 0 <= int(e) <= 11 and 0 < n < page.FEW_ROUTES)
    if few:
        assert f"months {few[0]}–{few[-1]}" in held or f"months {few[0]}" in held
        n = verdict["events_by_e"]["H"][str(few[0])]
        assert f"rest on {n} route" in held
    robust = json.loads(page.PATHS["robust_summary"].read_text(encoding="utf-8")) if page.PATHS["robust_summary"].exists() else {}
    hsens = (robust.get("sensitivity_after_breaker_round1") or {}).get("H") or {}
    p06 = hsens.get("post_e0_6") or {}
    if p06:
        for k in ("est", "lo", "hi"):  # two places: the low end is -1.45 in the file
            assert f"{p06[k]:+.2f}%".replace("-", MINUS) in held
    ca6 = (hsens.get("control_anticipation") or {}).get("months_6") or {}
    if ca6:
        assert pct_str(ca6["est"]) in held
        assert "cannot tell" in held
        assert f"{ca6['n_events_post']} routes" in held


def test_fmt_pct():
    assert page.fmt_pct(-0.02) == "0.0%"
    assert page.fmt_pct(0.04) == "0.0%"
    assert page.fmt_pct(0.05, 2) == "+0.05%"
    assert page.fmt_pct(1.02) == "+1.0%"
    assert page.fmt_pct(-0.88) == f"{MINUS}0.9%"
    assert page.fmt_pct(None) == "n/a"
    assert page.fmt_pct(float("nan")) == "n/a"
    assert abs(page.pct_from_log(math.log(1.05)) - 5.0) < 1e-9


# --------------------------------------------------------------------------------------------- the chart

def test_svg_has_one_line_path_per_series(tags):
    svgs = {i for t, a, i in tags.tags if t == "svg" and "chart" in a.get("class", "")}
    assert svgs, "no chart svg"
    for i in svgs:
        lines = [a for t, a, s in tags.tags if t == "path" and s == i and "line" in a.get("class", "").split()]
        series = sorted(a.get("data-series") for a in lines)
        assert series == ["AB", "H"], f"svg {i}: line paths {series}"
        bands = [a for t, a, s in tags.tags if t == "path" and s == i and a.get("class") == "band"]
        assert len(bands) == 1
        svg_attrs = next(a for t, a, s in tags.tags if t == "svg" and s == i)
        assert svg_attrs.get("role") == "img" and svg_attrs.get("aria-labelledby")
    titles = [a for t, a, s in tags.tags if t in ("title", "desc") and s is not None]
    assert len(titles) == 2 * len(svgs)


def test_months_with_no_routes_are_not_drawn(tags):
    for key, series in (("att_ab", "AB"), ("att_h", "H")):
        empty = zero_n_months(page.PATHS[key])
        want = drawn_months(page.PATHS[key])
        svgs = {i for t, a, i in tags.tags if t == "svg" and "chart" in a.get("class", "")}
        for i in svgs:
            marks = sorted(int(a["data-e"]) for t, a, s in tags.tags
                           if t == "circle" and s == i and a.get("data-series") == series and "data-e" in a)
            assert marks == want
            assert not set(marks) & empty
            path = next(a["d"] for t, a, s in tags.tags
                        if t == "path" and s == i and a.get("data-series") == series and "line" in a.get("class", ""))
            assert len(re.findall(r"[ML]", path)) == len(want)
    # the verdict set really has empty months at the end (the case this test is about)
    assert zero_n_months(page.PATHS["att_ab"])


def test_base_month_marker_matches_per_event_reference(built):
    att = page.read_att(page.PATHS["att_ab"])
    ref = page.reference_months(page.PATHS["per_event_ab"], att)
    flagged = [e for e, r in att.items() if r["is_base"]]
    if flagged:
        assert ref["base_e"] == flagged[0]
    else:
        assert ref["base_e"] == ref["counts"].most_common(1)[0][0]
    assert "ref-base" in built


# --------------------------------------------------------------------------------------------- self-contained

def test_no_external_resources(built, tags):
    for t, a, _ in tags.tags:
        if t == "script":
            assert "http" not in (a.get("src") or ""), a
            assert "src" not in a, "page must not load scripts"
        if t == "link":
            assert "http" not in (a.get("href") or ""), a
        if t in ("img", "iframe", "source", "video", "audio"):
            assert "http" not in (a.get("src") or ""), a
    css = "".join(re.findall(r"<style>(.*?)</style>", built, re.S))
    assert "@import" not in css and "url(" not in css


# --------------------------------------------------------------------------------------------- optional inputs

def test_builds_without_optional_results(tmp_path, monkeypatch):
    for k in ("verdict", "att_ab", "att_h"):
        need(page.PATHS[k])
    for k in ("repeat_summary", "stretches_summary", "robust_summary"):
        monkeypatch.setitem(page.PATHS, k, tmp_path / "missing" / f"{k}.json")
    out = page.build(tmp_path / "index.html")
    html = out.read_text(encoding="utf-8")
    m = re.search(r'<section id="repeat".*?</section>', html, re.S)
    assert m and "Pending" in m.group(0)
    assert 'id="stretches"' not in html and 'id="robust"' not in html
    assert 'id="answer"' in html


def test_unknown_optional_layouts_do_not_break_the_page(tmp_path, monkeypatch):
    for k in ("verdict", "att_ab", "att_h"):
        need(page.PATHS[k])
    odd = tmp_path / "odd.json"
    odd.write_text(json.dumps({"headline": "something", "x": {"summaries_logpoints": {"est": 0.01, "lo": 0, "hi": 0.02},
                                                               "summaries_pct": {"est": 1.0, "lo": 0.0, "hi": 2.0}}}),
                   encoding="utf-8")
    for k in ("repeat_summary", "stretches_summary", "robust_summary"):
        monkeypatch.setitem(page.PATHS, k, odd)
    html = page.build(tmp_path / "index.html").read_text(encoding="utf-8")
    assert 'id="stretches"' in html and 'id="robust"' in html and 'id="repeat"' in html
    sec = re.search(r'<section id="robust".*?</section>', html, re.S).group(0)
    assert "logpoints" not in sec and "+1.0%" in sec


def test_verdict_rule_check_flags_mismatch():
    v = {"verdict_set_A_plus_B": {"verdict": "no", "post_e0_11_pct": {"est": -1.0, "lo": -1.8, "hi": -0.1}},
         "set_A_ABLE_2022_23": {"verdict": "no", "post_e0_11_pct": {"est": 0.0, "lo": -1.0, "hi": 1.0}}}
    w = page.check_verdict_consistency(v)
    assert len(w) == 1 and "no, slower" in w[0]


def test_stack_tables_labels_cells():
    t = ('<table class="checks"><thead><tr><th scope="col">Check</th><th scope="col">Estimate</th></tr></thead>'
         '<tbody><tr><th scope="row">a</th><td class="num">+1.0%</td></tr></tbody></table>')
    out = page.stack_tables(t)
    assert 'class="checks stack"' in out and 'data-label="Estimate"' in out and '<span class="cv">+1.0%</span>' in out


# --------------------------------------------------------------------------------------------- after breaker round 1

def test_no_signed_zero_anywhere(built):
    text = re.sub(r"<script.*?</script>", "", built, flags=re.S)
    assert f"{MINUS}0.0%" not in text and "+0.0%" not in text and "-0.0%" not in text


def test_route_counts_use_post_estimates(built):
    summ = json.loads(page.PATHS["confirm_summary"].read_text(encoding="utf-8"))
    r1 = next(v for k, v in summ["runs"].items() if k.startswith("AB_R1_"))
    if "n_events_with_post_estimates" not in r1:
        pytest.skip("results predate n_events_with_post_estimates")
    sec = re.search(r'<section id="checks".*?</section>', built, re.S).group(0)
    row = re.search(r"R1:.*?</tr>", sec, re.S).group(0)
    assert f"{r1['n_events_with_post_estimates']} of {r1['n_events']}" in row


def test_sureness_block(built, verdict):
    robust = json.loads(page.PATHS["robust_summary"].read_text(encoding="utf-8")) if page.PATHS["robust_summary"].exists() else {}
    pt = (robust.get("sensitivity_after_breaker_round1") or {}).get("AB", {}).get("pretrend")
    if not pt:
        pytest.skip("no pre-trend sensitivity in results/robust/summary.json")
    sec = re.search(r'<section id="sure".*?</section>', built, re.S)
    assert sec, "no 'How sure' section"
    text = re.sub(r"<[^>]+>", " ", sec.group(0))
    lt = pt["linear_trend_fit_e-12_to_-4"]
    assert f"{pct_str(lt['lo'])} to {pct_str(lt['hi'])}" in text
    assert pct_str(verdict["verdict_set_A_plus_B"]["post_e0_11_pct"]["hi"]) in text
    assert built.index('id="sure"') < built.index('id="checks"')
    power = page.power_from_robust(robust)
    if power:
        # placebo-based power (breaker round 2, finding 2), read from the robust file and cited
        assert "power_placebo_step" in sec.group(0)
        p2 = next(p for p in power if p["step"] == 2.0)
        assert f"A true +2.0% would read ‘yes’ in {p2['yes']:.0%}" in text


def test_power_from_robust_placebo_shares():
    robust = {"power_placebo_step": {"n_draws": 500, "steps": {
        "+0.0%": {"step_pct": 0.0, "share_yes": 0.0, "share_no": 0.9, "share_cannot_tell": 0.1},
        "+1.0%": {"step_pct": 1.0, "share_yes": 0.0, "share_no": 0.4, "share_cannot_tell": 0.6},
        "+2.0%": {"step_pct": 2.0, "share_yes": 0.45, "share_no": 0.0, "share_cannot_tell": 0.55},
        "+2.5%": {"step_pct": 2.5, "share_yes": 0.8, "share_no": 0.0, "share_cannot_tell": 0.2}}}}
    rows = page.power_from_robust(robust)
    assert [r["step"] for r in rows] == [0.0, 1.0, 2.0, 2.5]
    verdict = {"verdict_set_A_plus_B": {"post_e0_11_pct": {"est": 0.0, "lo": -0.9, "hi": 1.0}}}
    text = re.sub(r"<[^>]+>", " ", page.sureness_section(verdict, robust))
    assert "A true +2.0% would read ‘yes’ in 45%" in text
    assert "a true +2.5% reads ‘yes’ in 80%" in text and "a true +1.0% reads ‘no’ in 40%" in text
    # the old shifted-interval rows are gone (they could not fail)
    assert "power_synthetic_step" not in page.sureness_section(verdict, robust)
    assert page.power_from_robust({"power_synthetic_step": {"+2.5%": {"est": 2.48, "lo": 1.6, "hi": 3.55}}}) == []


def test_set_a_note_gives_both_readings(built, verdict):
    a = verdict.get("set_A_ABLE_2022_23") or {}
    if a.get("pre_flat") is not False:
        pytest.skip("set A pre-period is flat in these results")
    note = re.sub(r"<[^>]+>", "", re.search(r"<li><strong>A</strong>.*?</li>", built, re.S).group(0))
    assert pct_str(a["pre_e-12_-4_pct"]["est"]) in note and "not flat" in note
    # breaker round 2, finding 3: both readings shown, neither chosen
    assert "not a camera effect" not in note and "drift that was already there" not in note
    robust = json.loads(page.PATHS["robust_summary"].read_text(encoding="utf-8"))
    tr = robust["sensitivity_after_breaker_round1"]["A"]["pretrend"]["linear_trend_fit_e-12_to_-4"]
    assert f"averaged {-tr['est']:.2f}% short of it" in note and "does not settle" in note


def test_other_enforcement_parts_reads_r13_and_queens():
    pp = {"est": 0.1, "lo": -0.8, "hi": 1.3}
    corr = {"R13": {"waiting_routes": 79,
                    "AB_R13a_no_fixed_camera_controls": {"post_pct": pp, "n_waiting_dropped": 42},
                    "AB_R13b_no_new_lane_controls": {"post_pct": pp, "n_waiting_dropped": 41},
                    "AB_R13c_neither": {"post_pct": {"est": 0.13, "lo": -0.8, "hi": 1.29}, "n_waiting_dropped": 53},
                    "AB_R13d_lane_change_near_first_fine": {"post_pct": pp, "n_treated_routes_with_post_estimates": 5},
                    "AB_R13d_rest": {"post_pct": pp, "n_treated_routes_with_post_estimates": 18}}}
    queens = {"phase_counts_frozen_queens_window_routes": {"1": 34, "2": 15, "none": 5, "unclear": 24},
              "results": {"AB_queens_phase": {"post_e0_11_pct": pp}, "H_queens_phase": {"post_e0_11_pct": pp}}}
    text = re.sub(r"<[^>]+>", " ", " ".join(page.other_enforcement_parts(corr, queens)))
    assert "Of the 79 local routes that ever got cameras, 42 run along" in text and "(53 dropped) +0.1%" in text
    used = {"first_year": {"routes": 55, "fixed_camera_street": 24, "lane_opened_or_changed_since_2018": 29,
                           "either": 34}}
    with_used = re.sub(r"<[^>]+>", " ", " ".join(page.other_enforcement_parts(corr, queens, used)))
    assert "Of the 55 routes that serve as comparison routes in the first year of fines, 24 run along" in with_used
    assert "(34 of the 55 dropped) +0.1%" in with_used and "42, 41 and 53" in with_used
    assert "the 5 verdict-set routes" in text and "34 in the June phase" in text
    assert page.other_enforcement_parts(None, None) == []
    assert page.other_enforcement_parts({"R13": {"odd": 1}}, {"results": {}}) == []


def test_repeat_section_no_9pct_comparison_and_dot_measure(built):
    sec = re.search(r'<section id="repeat".*?</section>', built, re.S)
    if not sec or "Pending" in sec.group(0):
        pytest.skip("no repeat results")
    text = re.sub(r"<[^>]+>", " ", sec.group(0))
    # breaker round 2, finding 1: the 12-month share is not set against the 9%
    assert "against the MTA" not in text and "against the MTA’s" not in text
    d = json.loads(page.PATHS["repeat_summary"].read_text(encoding="utf-8"))
    y22 = next(y for y in d["fines_by_calendar_year"] if y["year"] == 2022)
    assert f"{100 * y22['share_2']:.1f}%" in text and "86% / 9% / 5%" in text
    # finding 4: the warnings-removed share sits beside the as-specified one
    assert f"{100 * d['repeat_12m_no_warnings']['overall']['share_repeat_12m']:.1f}%" in text


# --------------------------------------------------------------------------------------------- P0-P2 upgrades

def test_dist_matches_fresh_build(tmp_path):
    need(page.DEFAULT_OUT)
    out = page.build(tmp_path / "index.html").read_text(encoding="utf-8")
    disk = page.DEFAULT_OUT.read_text(encoding="utf-8")
    norm = lambda s: re.sub(r"Built \d{4}-\d{2}-\d{2} \d{2}:\d{2} UTC", "Built TIMESTAMP", s)
    assert norm(out) == norm(disk)


def test_embedded_js_passes_node_check(built, tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    scripts = re.findall(r"<script(?![^>]*application/json)[^>]*>(.*?)</script>", built, re.S)
    assert scripts, "no inline JS script found"
    for idx, src in enumerate(scripts):
        js_file = tmp_path / f"script_{idx}.js"
        js_file.write_text(src, encoding="utf-8")
        res = subprocess.run([node, "--check", str(js_file)], capture_output=True, text=True, encoding="utf-8")
        assert res.returncode == 0, res.stderr


def test_every_table_wrapped_in_tablewrap(built):
    tables = re.findall(r"<table\b", built)
    wrapped = re.findall(r'<div class="tablewrap scroll"><table\b', built)
    assert tables and len(wrapped) == len(tables)


def test_css_has_print_and_focus_visible(built):
    css = "".join(re.findall(r"<style>(.*?)</style>", built, re.S))
    assert "@media print" in css
    assert "overflow:visible" in css
    assert "break-inside:avoid" in css
    assert ":focus-visible" in css
    assert "overflow-wrap:anywhere" in css
    assert "--s2:#c84b0d" in css and "--axis:#767676" in css and "--strip:#8c8c8c" in css
    assert 'id="theme-toggle"' in built
    assert 'id="export-csv"' in built and 'id="export-json"' in built


def test_xss_escaping_in_optional_inputs(tmp_path, monkeypatch):
    for k in ("verdict", "att_ab", "att_h"):
        need(page.PATHS[k])
    xss = '<script>alert(1)</script>"><img src=x onerror=alert(1)>'
    rob = tmp_path / "robust.json"
    rob.write_text(json.dumps({
        "spec_note": xss,
        "R10_placebo_in_space": {"n_draws": 10, "fake_post_pct_quantiles": {"0.025": -1.0, "0.5": 0.0, "0.975": 1.0},
                                  "real_post_pct": 0.0, "permutation_p_two_sided": 0.9, "share_fake_outside_pm2pct": 0.0},
        "R11": {"rule": xss, "waiting_routes_before": 10, "waiting_routes_after": 8,
                "result": {"n_events": 24, "n_events_with_post_estimates": 23,
                           "summaries_pct": {"post": {"est": -0.1, "lo": -0.9, "hi": 0.8}}}},
        "sensitivity_after_breaker_round1": {
            "AB": {"pretrend": {"none": {"est": 0.0, "lo": -0.8, "hi": 0.8, "reading": xss}}},
            "H": {"without_XSS<script>": {"est": -0.1, "lo": -0.9, "hi": 0.7, "n_events_post": 10}},
        },
    }), encoding="utf-8")
    monkeypatch.setitem(page.PATHS, "robust_summary", rob)
    html = page.build(tmp_path / "index.html").read_text(encoding="utf-8")
    assert "<script>alert(1)</script>" not in html
    assert "<img src=x" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def test_limits_section_has_deterrence_and_dilution(built):
    sec = re.search(r'<section id="limits".*?</section>', built, re.S)
    assert sec
    text = re.sub(r"<[^>]+>", " ", sec.group(0))
    assert "Citywide deterrence" in text
    assert "within-route dilution" in text
    assert f"{MINUS}0.1%" in text and f"{MINUS}0.4%" in text
    assert "+0.7%" in text and f"{MINUS}1.3% to +3.2%" in text and "no clear difference" in text
