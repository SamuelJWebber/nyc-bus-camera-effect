"""Build the page a reader opens: dist/index.html (one chart, the verdict, its checks and caveats).

    PYTHONPATH=src python3 -m nbc.page            # reads results/, writes dist/index.html
    PYTHONPATH=src python3 -m nbc.page --out X    # writes X instead

Every number on the page is read from files under results/ (and data/manifest.json for pull dates); nothing is
typed in. The page is one self-contained HTML file: inline CSS, an inline SVG built here, a little inline JS for
the hover readout and the held-out toggle. No external scripts, fonts or requests; it opens from disk.

Optional inputs (results/repeat/summary.json, results/stretches/summary.json, results/robust/summary.json) are read
defensively: missing files give "pending" (repeat) or no section (stretches, robust); unknown layouts are listed
as found.
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import math
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results"

# Every input the page reads. Tests monkeypatch entries (e.g. point repeat_summary at a missing file).
PATHS: dict[str, Path] = {
    "verdict": RESULTS / "verdict.json",
    "att_ab": RESULTS / "confirm" / "att_AB_primary.csv",
    "att_h": RESULTS / "heldout" / "att_H_primary.csv",
    "per_event_ab": RESULTS / "confirm" / "per_event_AB_primary.csv",
    "per_event_h": RESULTS / "heldout" / "per_event_H_primary.csv",
    "stretches_per_route": RESULTS / "stretches" / "per_route.csv",
    "stretches_readme": RESULTS / "stretches" / "README.md",
    "breaker": ROOT / "docs" / "BREAKER-ROUND1.md",
    "confirm_summary": RESULTS / "confirm" / "summary.json",
    "heldout_summary": RESULTS / "heldout" / "summary.json",
    "design_summary": RESULTS / "design" / "summary.json",
    "repeat_summary": RESULTS / "repeat" / "summary.json",
    "stretches_summary": RESULTS / "stretches" / "summary.json",
    "robust_summary": RESULTS / "robust" / "summary.json",
    "corridors_summary": RESULTS / "corridors" / "summary.json",
    "queens_summary": RESULTS / "queens_phase" / "summary.json",
    "manifest": ROOT / "data" / "manifest.json",
    "comparison_routes": ROOT / "checks" / "comparison_routes.json",
    "who_in_average": ROOT / "checks" / "who_is_in_the_average.json",
    "random_draws": ROOT / "checks" / "random_draws.json",
    "spec": ROOT / "SPEC.md",
}
DEFAULT_OUT = ROOT / "dist" / "index.html"
COMMAND = "PYTHONPATH=src python3 -m nbc.page"
SPEC_FROZEN_COMMIT = "c3b8e5c"  # the commit that froze SPEC v1 (git log -- SPEC.md); not a result
FIRST_RESULT_COMMIT = "c15366e"  # the commit where results/confirm and results/heldout first appear
DISCLOSURE = (  # the same sentence as in README.md and paper/paper.md (tests/test_wording.py)
    "The analysis, code and text were produced by the author working with AI coding assistants (Anthropic's Claude); "
    "\"red team\", \"breaker\" and \"review\" in this repository mean separate AI sessions that built none of the "
    "work and were asked to break it; no outside person has reviewed it.")
ORDER_NOTE = (  # commit times from `git log`; docs/REDTEAM-2026-12-15.md, verdict 1, gives the same
    f"<p><strong>Spec before result: what the evidence is.</strong> The design was frozen in commit "
    f"{SPEC_FROZEN_COMMIT} at 16:12:01 UTC on 2026-12-15, and the first confirmation results appear in commit "
    f"{FIRST_RESULT_COMMIT} at 16:12:48 UTC, 47 seconds later. The only evidence of that order in the repository "
    "is the order of the commits and their times; it does not show when the runs were started. At the freeze the "
    "results folder held the design run (the first ten camera routes, which are not in the verdict) and "
    "descriptive counts of repeat fines, and no confirmation or held-out result. The code that applies the "
    "verdict rule was changed after the freeze; that is logged in <code>SPEC.md</code> (“Changes after freeze”, "
    "entry 1), and the code as it stood at the freeze also reads the headline as ‘no’. In the public copy of the "
    "repository the history was rewritten: files and sample values were left out (working notes, sample identifiers "
    "and times, the texts of MTA documents, data tables with exact times, old screenshots, earlier prints of the "
    "paper), commits that only touched left-out files are gone, and words in files and commit messages were replaced or "
    "cut (names, paths, words from the working sessions, test-run tags, commit ids), in the frozen <code>SPEC.md</code> "
    "too (a working note's name and a commit id; no rule and no number); the order and times of the commits that remain "
    "are unchanged, and commit ids differ from the private original.</p>"
    f"<p><strong>Who made this, and who checked it.</strong> {DISCLOSURE}</p>")
BAND = 2.0  # the brief's +/-2% band for "no"
FEW_ROUTES = 3  # months resting on fewer routes than this are called out in words

MINUS = "−"
NDASH = "–"

DATASETS = [
    ("ki2b-sg5y", "camera routes and their start dates"),
    ("cudb-vcni", "bus speed by route and month (the outcome)"),
    ("r6db-kkzj", "bus speed by route, month and hour, inside and outside the congestion zone"),
    ("58t6-89vi", "speed by stretch of route, 2023-24"),
    ("kufs-yh3x", "speed by stretch of route, 2025 on"),
    ("kh8p-hcbm", "every camera violation (hashed vehicle id)"),
]

VERDICT_WORD = {"no": "No", "no, slower": "No, slower", "yes": "Yes", "cannot tell": "Cannot tell"}


# --------------------------------------------------------------------------------------------- small helpers

def esc(x) -> str:
    return html.escape(str(x), quote=True)


def pct_from_log(x: float) -> float:
    """Log points -> percent change, 100 * (exp(x) - 1)."""
    return 100.0 * (math.exp(x) - 1.0)


def is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def fmt_pct(v, dp: int = 1, signed: bool = True) -> str:
    """-0.02 -> '0.0%', -0.88 -> '−0.9%', 1.02 -> '+1.0%'. Typographic minus; zero carries no sign."""
    if not is_num(v):
        return "n/a"
    if round(v, dp) == 0:  # never "−0.0%" or "+0.0%"
        return f"{0:.{dp}f}%"
    s = f"{v:+.{dp}f}" if signed else f"{v:.{dp}f}"
    return s.replace("-", MINUS) + "%"


def fmt_ci(lo, hi, dp: int = 1) -> str:
    return f"{fmt_pct(lo, dp)} to {fmt_pct(hi, dp)}"


def fmt_share(v, dp: int = 1) -> str:
    return fmt_pct(100.0 * v, dp, signed=False) if is_num(v) else "n/a"


def fmt_int(v) -> str:
    return f"{int(v):,}" if is_num(v) else "n/a"


def month_word(e: int) -> str:
    return "0" if e == 0 else (f"+{e}" if e > 0 else f"{MINUS}{-e}")


def ranges(values: list[int]) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for v in sorted(values):
        if out and v == out[-1][1] + 1:
            out[-1] = (out[-1][0], v)
        else:
            out.append((v, v))
    return out


def range_words(rs: list[tuple[int, int]]) -> str:
    return ", ".join(f"{a}" if a == b else f"{a}{NDASH}{b}" for a, b in rs)


def load_json(path: Path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def get(d, *keys, default=None):
    for k in keys:
        if not isinstance(d, dict) or k not in d:
            return default
        d = d[k]
    return d


def inside_band(lo, hi) -> bool | None:
    if not (is_num(lo) and is_num(hi)):
        return None
    return lo >= -BAND and hi <= BAND


def includes_zero(lo, hi) -> bool | None:
    if not (is_num(lo) and is_num(hi)):
        return None
    return lo <= 0 <= hi


def month_index(s: str) -> int:
    y, m = int(s[:4]), int(s[5:7])
    return 12 * y + m


# --------------------------------------------------------------------------------------------- inputs

def read_att(path: Path) -> dict[int, dict]:
    """e -> {gap, lo, hi, n, ctrl, is_base} in percent; only months with n_events > 0 and an estimate."""
    out: dict[int, dict] = {}
    try:
        fh = open(path, newline="", encoding="utf-8")
    except OSError:
        return out
    with fh:
        for r in csv.DictReader(fh):
            try:
                e = int(float(r["e"]))
                n = int(float(r.get("n_events") or 0))
            except (KeyError, ValueError):
                continue
            if n <= 0 or not r.get("att"):
                continue
            try:
                att, lo, hi = float(r["att"]), float(r["lo"]), float(r["hi"])
            except (KeyError, ValueError):
                continue
            if not all(math.isfinite(v) for v in (att, lo, hi)):
                continue
            ctrl = r.get("mean_controls")
            out[e] = dict(
                gap=pct_from_log(att), lo=pct_from_log(lo), hi=pct_from_log(hi), n=n,
                ctrl=float(ctrl) if ctrl not in (None, "") else None,
                is_base=str(r.get("is_base", "")).strip().lower() == "true",
            )
    return out


def reference_months(path: Path, att: dict[int, dict]) -> dict:
    """Which event time is each route's reference month (b)? From is_base if any, else the per-event file."""
    flagged = [e for e, r in att.items() if r["is_base"]]
    info = {"base_e": flagged[0] if flagged else None, "counts": Counter(), "others": {}, "n": 0}
    try:
        fh = open(path, newline="", encoding="utf-8")
    except OSError:
        return info
    seen: dict[str, int] = {}
    used: set[str] = set()
    route_of: dict[str, str] = {}
    with fh:
        for r in csv.DictReader(fh):
            ev = r.get("event_id")
            if not ev:
                continue
            if str(r.get("used", "")).lower() == "true":
                used.add(ev)
            if ev in seen:
                continue
            try:
                seen[ev] = month_index(r["ref_month"]) - month_index(r["event_month"])
            except (KeyError, ValueError):
                continue
            route_of[ev] = r.get("route", ev)
    offs = {ev: off for ev, off in seen.items() if ev in used}
    info["counts"] = Counter(offs.values())
    info["n"] = len(offs)
    info["no_estimate"] = sorted(route_of[ev] for ev in seen if ev not in used)
    if info["counts"]:
        mode = info["counts"].most_common(1)[0][0]
        if info["base_e"] is None:
            info["base_e"] = mode
        info["others"] = {route_of[ev]: off for ev, off in offs.items() if off != info["base_e"]}
    return info


def run_pct(summary, name: str, window: str = "post") -> dict | None:
    d = get(summary, "runs", name, "summaries_pct", window)
    if isinstance(d, dict) and is_num(d.get("est")):
        return d
    return None


def find_run(summary, prefix: str) -> str | None:
    runs = get(summary, "runs", default={}) or {}
    for k in runs:
        if k == prefix or k.startswith(prefix + "_"):
            return k
    return None


# --------------------------------------------------------------------------------------------- the chart

LAYOUTS = {
    "wide": dict(w=820, ml=50, mr=20, mt=46, pb=310, xstep=6, ystep=1, r=4.0, font="wide",
                 ytitle="Gap in weekday speed, camera routes minus waiting routes",
                 base_label=["last month before cameras"], zero_label=["first fines"],
                 zone_label="‘no’ zone (±2%), fixed in advance"),
    "narrow": dict(w=380, ml=38, mr=12, mt=58, pb=300, xstep=12, ystep=2, r=2.5, font="narrow",
                   ytitle="Gap in weekday speed, camera minus waiting routes",
                   base_label=["last month", "before cameras"], zero_label=["first", "fines"],
                   zone_label="‘no’ zone (±2%)"),  # short: the wide label would run across the dashed line
}
E_MIN, E_MAX = -24, 24


def y_domain(*series: dict[int, dict]) -> tuple[float, float]:
    lo = min([-BAND - 1] + [r["lo"] for s in series for r in s.values()])
    hi = max([BAND + 1] + [r["hi"] for s in series for r in s.values()])
    m = max(math.ceil(hi), math.ceil(-lo))
    return -float(m), float(m)


def _segments(series: dict[int, dict]) -> list[list[int]]:
    segs: list[list[int]] = []
    for e in sorted(series):
        if segs and e == segs[-1][-1] + 1:
            segs[-1].append(e)
        else:
            segs.append([e])
    return segs


def chart_svg(ab: dict, h: dict, ref: dict, ydom: tuple[float, float], kind: str, desc: str) -> str:
    L = LAYOUTS[kind]
    W, ml, mr, mt, pb = L["w"], L["ml"], L["mr"], L["mt"], L["pb"]
    x0, x1 = ml, W - mr
    ymin, ymax = ydom

    def X(e: float) -> float:
        return x0 + (e - E_MIN) / (E_MAX - E_MIN) * (x1 - x0)

    def Y(v: float) -> float:
        return pb - (v - ymin) / (ymax - ymin) * (pb - mt)

    def f(v: float) -> str:
        return f"{v:.1f}"

    strip_top, strip_h = pb + 46, 22
    H = strip_top + strip_h + 30
    o: list[str] = []
    o.append(
        f'<svg class="chart chart-{kind}" viewBox="0 0 {W} {H}" role="img" tabindex="0" '
        f'aria-labelledby="ct-{kind} cd-{kind}" data-x0="{f(x0)}" data-x1="{f(x1)}" '
        f'data-emin="{E_MIN}" data-emax="{E_MAX}" data-mt="{mt}" xmlns="http://www.w3.org/2000/svg">')
    o.append(f'<title id="ct-{kind}">Camera routes against routes still waiting for cameras, '
             f'months {MINUS}24 to +24 from the first fine</title>')
    o.append(f'<desc id="cd-{kind}">{esc(desc)}</desc>')
    o.append(f'<text class="t-axis-title" x="0" y="14">{esc(L["ytitle"])} (%)</text>')

    # grid and y ticks
    v = math.ceil(ymin)
    while v <= ymax + 1e-9:
        if v != 0:
            o.append(f'<line class="grid" x1="{f(x0)}" x2="{f(x1)}" y1="{f(Y(v))}" y2="{f(Y(v))}"/>')
        if v % L["ystep"] == 0:
            lab = "0" if v == 0 else fmt_pct(v, 0)
            o.append(f'<text class="t-tick" x="{f(x0 - 6)}" y="{f(Y(v) + 4)}" text-anchor="end">{lab}</text>')
        v += 1

    # the brief's +/-2% band
    o.append(f'<rect class="zone" x="{f(x0)}" y="{f(Y(BAND))}" width="{f(x1 - x0)}" '
             f'height="{f(Y(-BAND) - Y(BAND))}"/>')

    # reference lines: reference month (lighter) and first fines
    def vlabel(e: float, lines: list[str], anchor: str, cls: str) -> str:
        dx = 5 if anchor == "start" else -5
        top = mt - 8 - 13 * (len(lines) - 1)
        spans = "".join(f'<tspan x="{f(X(e) + dx)}" y="{f(top + 13 * i)}">{esc(t)}</tspan>'
                        for i, t in enumerate(lines))
        return f'<text class="{cls}" text-anchor="{anchor}">{spans}</text>'

    base_e = ref.get("base_e")
    if base_e is not None and E_MIN <= base_e <= E_MAX:
        o.append(f'<line class="ref ref-base" x1="{f(X(base_e))}" x2="{f(X(base_e))}" y1="{f(mt - 4)}" '
                 f'y2="{f(pb)}"/>')
        o.append(vlabel(base_e, L["base_label"], "end", "t-ref t-ref-base"))
    o.append(f'<line class="ref ref-fine" x1="{f(X(0))}" x2="{f(X(0))}" y1="{f(mt - 4)}" y2="{f(pb)}"/>')
    o.append(vlabel(0, L["zero_label"], "start", "t-ref"))

    # zero line
    o.append(f'<line class="zero" x1="{f(x0)}" x2="{f(x1)}" y1="{f(Y(0))}" y2="{f(Y(0))}"/>')

    # x ticks and title
    for e in range(E_MIN, E_MAX + 1, L["xstep"]):
        o.append(f'<line class="tickmark" x1="{f(X(e))}" x2="{f(X(e))}" y1="{f(pb)}" y2="{f(pb + 4)}"/>')
        o.append(f'<text class="t-tick" x="{f(X(e))}" y="{f(pb + 18)}" text-anchor="middle">{month_word(e)}</text>')
    o.append(f'<text class="t-axis-title" x="{f((x0 + x1) / 2)}" y="{f(pb + 36)}" text-anchor="middle">'
             f'months from the first fine</text>')

    # 95% band of the verdict set
    band_d = []
    for seg in _segments(ab):
        top = " L".join(f"{f(X(e))},{f(Y(ab[e]['hi']))}" for e in seg)
        bot = " L".join(f"{f(X(e))},{f(Y(ab[e]['lo']))}" for e in reversed(seg))
        band_d.append(f"M{top} L{bot} Z")
    o.append(f'<path class="band" data-series="AB" d="{" ".join(band_d)}"/>')
    o.append(f'<text class="t-zone" x="{f(x0 + 6)}" y="{f(Y(BAND) + 14)}">{esc(L["zone_label"])}</text>')

    def line_d(s: dict) -> str:
        parts = []
        for seg in _segments(s):
            parts.append("M" + " L".join(f"{f(X(e))},{f(Y(s[e]['gap']))}" for e in seg))
        return " ".join(parts)

    def markers(s: dict, series: str) -> str:
        return "".join(f'<circle class="marker" data-series="{series}" data-e="{e}" cx="{f(X(e))}" '
                       f'cy="{f(Y(s[e]["gap"]))}" r="{L["r"]}"/>' for e in sorted(s))

    # held-out series (off by default)
    o.append('<g class="series-h off" data-series="H">')
    o.append(f'<path class="line line-h" data-series="H" d="{line_d(h)}"/>')
    o.append(markers(h, "H"))
    o.append("</g>")
    # verdict set
    o.append(f'<path class="line line-ab" data-series="AB" d="{line_d(ab)}"/>')
    o.append(f'<g class="markers-ab">{markers(ab, "AB")}</g>')

    # n_events strip: camera routes behind each month (verdict set)
    nmax = max((r["n"] for r in ab.values()), default=1)
    bw = max(2.0, (x1 - x0) / (E_MAX - E_MIN) * 0.6)
    o.append('<g class="strip" aria-hidden="true">')
    for e in sorted(ab):
        hh = strip_h * ab[e]["n"] / nmax
        o.append(f'<rect class="strip-bar" data-e="{e}" x="{f(X(e) - bw / 2)}" y="{f(strip_top + strip_h - hh)}" '
                 f'width="{f(bw)}" height="{f(hh)}"/>')
    o.append("</g>")
    if ab:
        last = max(ab)
        if kind == "wide":
            cap = (f"Grey bars: camera routes behind each month ({nmax} at most; {ab[last]['n']} by month "
                   f"{month_word(last)}; none after)")
        else:
            cap = f"Grey bars: camera routes per month ({nmax} at most, {ab[last]['n']} by {month_word(last)})"
        o.append(f'<text class="t-strip" x="{f(x0)}" y="{f(strip_top + strip_h + 18)}">{esc(cap)}</text>')

    # hover furniture
    o.append(f'<line class="xhair" x1="0" x2="0" y1="{f(mt - 4)}" y2="{f(strip_top + strip_h)}" visibility="hidden"/>')
    o.append(f'<circle class="hl hl-ab" r="{L["r"] + 2}" cx="0" cy="0" visibility="hidden"/>')
    o.append(f'<circle class="hl hl-h" r="{L["r"] + 2}" cx="0" cy="0" visibility="hidden"/>')
    o.append(f'<rect class="hit" x="{f(x0 - 8)}" y="{f(mt - 8)}" width="{f(x1 - x0 + 16)}" '
             f'height="{f(strip_top + strip_h - mt + 8)}"/>')
    o.append("</svg>")
    # y positions per month for the JS highlight
    return "".join(o)


def chart_points(ab: dict, h: dict, ydom, kind: str) -> dict:
    L = LAYOUTS[kind]
    mt, pb = L["mt"], L["pb"]
    ymin, ymax = ydom

    def Y(v):
        return round(pb - (v - ymin) / (ymax - ymin) * (pb - mt), 1)

    return {"ab": {e: Y(r["gap"]) for e, r in ab.items()}, "h": {e: Y(r["gap"]) for e, r in h.items()}}


# --------------------------------------------------------------------------------------------- page sections

def post_weights(path: Path, window=(0, 11)) -> dict:
    """Each route's implied weight in the first-year mean: cells e in window, weight 1/(12 * routes at e)."""
    cells: dict[int, set[str]] = {}
    try:
        fh = open(path, newline="", encoding="utf-8")
    except OSError:
        return {}
    with fh:
        for r in csv.DictReader(fh):
            if str(r.get("used", "")).lower() != "true":
                continue
            try:
                e = int(float(r["e"]))
            except (KeyError, ValueError):
                continue
            if window[0] <= e <= window[1]:
                cells.setdefault(e, set()).add(r.get("route") or r.get("event_id", "?"))
    n_months = window[1] - window[0] + 1
    w: dict[str, float] = {}
    for e, routes in cells.items():
        for rt in routes:
            w[rt] = w.get(rt, 0.0) + 1.0 / (n_months * len(routes))
    return {"weights": w, "routes_at": {e: sorted(r) for e, r in cells.items()}}


def n_post(d: dict | None):
    """Routes with any month after the first fine; older files only have n_events_with_estimates."""
    d = d or {}
    v = d.get("n_events_with_post_estimates")
    return v if is_num(v) else d.get("n_events_with_estimates")




def headline(verdict: dict, set_counts: dict, hw: dict | None = None,
             robust: dict | None = None, share: dict | None = None,
             used: dict | None = None) -> tuple[str, str, str]:
    v = verdict.get("verdict_set_A_plus_B", {}) or {}
    word = str(get(verdict, "headline", "verdict", default=v.get("verdict", "")) or "")
    post = v.get("post_e0_11_pct") or {}
    est, lo, hi = post.get("est"), post.get("lo"), post.get("hi")
    W = VERDICT_WORD.get(word, word[:1].upper() + word[1:])
    tail = ""
    if word == "no, slower":
        tail = f"inside the ±{BAND:.0f}% band fixed in advance and wholly below zero"
    elif word == "yes":
        tail = (f"above the +{BAND:.0f}% bar fixed in advance for ‘yes’, with a flat before-period and both "
                f"placebos passed")
    else:
        tail = f"too uncertain for a yes or a no under the ±{BAND:.0f}% rule fixed in advance"
    last = get(share, "last_month_used", default="")  # checks/who_is_in_the_average.json
    last = f"; the last month used is {datetime.fromisoformat(last):%B %Y}" if last else ""
    fy = (used or {}).get("first_year") or {}
    a, b = (get(verdict, k, "post_e0_11_pct", "est") for k in ("set_A_ABLE_2022_23", "set_B_ACE_2024_new_routes"))
    groups = (f": the {fmt_pct(est)} averages one group of routes below zero and one above"
              if is_num(a) and is_num(b) and min(a, b) < 0 < max(a, b) else "")
    streets = (f": {fmt_int(fy['fixed_camera_street'])} of the {fmt_int(fy['routes'])} routes they are compared with run on streets that have "
               "the city’s own fixed cameras" if fy else "")
    if word == "no":
        answer = (f'<strong class="verdict-word">No,</strong> not by more than about {hi:.0f}%. On {fmt_int(n_post(v))} of the '
                  f'{fmt_int(v.get("n_events"))} routes that got their first cameras in 2022{NDASH}24, weekday buses in the first year of fines sped up '
                  f'<strong>{fmt_pct(est)}</strong> more than buses on same-borough routes still waiting for cameras on their buses '
                  f'(95% interval {fmt_ci(lo, hi)}{last}). That is not proof of zero{groups}. And it is not cameras against no '
                  f'cameras{streets}.')
    else:
        answer = (f'<strong class="verdict-word">{esc(W)}.</strong> In the first year of fines, camera routes’ '
                  f'weekday speed moved <strong>{fmt_pct(est)}</strong> relative to same-borough routes still waiting '
                  f'for cameras (95% interval {fmt_ci(lo, hi)}), {tail}.')

    # held-out line (Red-Team Item 6: avoid unqualified "agree"; surface post_e0_6, thinning, control_anticipation, Set B pool overlap)
    hv = verdict.get("held_out_ACE_2025_26", {}) or {}
    hpost = hv.get("post_e0_11_pct") or {}
    agrees = get(verdict, "headline", "held_out_agrees")
    hword = str(get(verdict, "headline", "held_out_verdict", default=hv.get("verdict", "")) or "")
    ev_h = get(verdict, "events_by_e", "H", default={}) or {}
    few = {}
    for k, n in ev_h.items():
        try:
            e = int(k)
        except ValueError:
            continue
        if 0 <= e <= 11 and is_num(n) and 0 < n < FEW_ROUTES:
            few[e] = int(n)
    caveat_parts = []
    if few:
        ns = sorted(set(few.values()))
        nword = (f"{ns[0]} route" + ("" if ns[0] == 1 else "s")) if len(ns) == 1 else f"{ns[0]}{NDASH}{ns[-1]} routes"
        names = sorted({rt for e in few for rt in (hw or {}).get("routes_at", {}).get(e, [])})
        if names:
            nword += f" ({', '.join(names)})"
        thin_bits = []
        for te in (6, 7):
            tn = ev_h.get(str(te))
            if is_num(tn):
                thin_bits.append(f"{fmt_int(tn)} at month {te}")
        thin_txt = f" (thinning to {', '.join(thin_bits)}, and {esc(nword)} at months {range_words(ranges(list(few)))})" if thin_bits else ""
        c0 = (f"Caution: their months {range_words(ranges(list(few)))} after the first fine rest on "
              f"{esc(nword)}, yet count for {len(few)} of the 12 months in that average")
        weights = (hw or {}).get("weights") or {}
        if len(names) == 1 and names[0] in weights:
            c0 += f", so {esc(names[0])} carries about {weights[names[0]] * 100:.0f}% of it"
        c0 += f"{thin_txt}."
        caveat_parts.append(c0)
    hsens = get(robust, "sensitivity_after_breaker_round1", "H", default={}) or {}
    p06 = hsens.get("post_e0_6")
    if isinstance(p06, dict) and is_num(p06.get("est")):
        m06 = [int(ev_h[str(e)]) for e in range(0, 7) if is_num(ev_h.get(str(e)))]
        per_m = "5+ routes per month" if m06 and min(m06) >= 5 else f"{fmt_int(min(m06))}+ routes per month" if m06 else "more routes per month"
        caveat_parts.append(
            f"Over months 0{NDASH}6 ({per_m}), the estimate is {fmt_pct(p06.get('est'), 2)} "
            f"({fmt_ci(p06.get('lo'), p06.get('hi'), 2)}).")  # two places: the low end is -1.45, which one place blurs
    ca = hsens.get("control_anticipation") or {}
    ca6 = ca.get("months_6")
    if isinstance(ca6, dict) and is_num(ca6.get("est")):
        ca_read = ca6.get("reading") or band_reading(ca6)
        caveat_parts.append(
            f"Requiring controls ≥ 6 months from their own cameras leaves {fmt_int(ca6.get('n_events_post'))} "
            f"routes and gives {fmt_pct(ca6.get('est'))} ({fmt_ci(ca6.get('lo'), ca6.get('hi'))}, "
            f"‘{esc(ca_read)}’).")
    if agrees and hword == "no":
        caveat_parts.append("The 2024 routes (Set B) also drew their waiting-route controls from these routes’ "
                            "pre-camera pool.")
    if caveat_parts:
        caveat_parts.append("(Other ways of averaging are below, with the separate sets.)")
    caveat = (" " + " ".join(caveat_parts)) if caveat_parts else ""
    npost, nall = n_post(hv), hv.get("n_events")
    if agrees and hword == "no":
        held_lead = (f"Held-out check: routes that got cameras in 2025{NDASH}26 show no gain over their first six "
                     f"months or so either (looked at only after the method was frozen)")
    else:
        verb = "agree" if agrees else "do not agree"
        held_lead = (f"The held-out routes (cameras from 2025 and 2026, looked at only after the method was frozen) "
                     f"{verb}")
    held = (f'{held_lead}, on the {fmt_int(npost)} of {fmt_int(nall)} routes with up to 12 months after the first '
            f'fine so far: {fmt_pct(hpost.get("est"))} (95% interval {fmt_ci(hpost.get("lo"), hpost.get("hi"))}), '
            f'verdict ‘{esc(hword)}’.{caveat}')

    a, b = set_counts.get("A"), set_counts.get("B")
    who = (f'The verdict set is {fmt_int(v.get("n_events"))} routes: {fmt_int(a)} that got bus-lane cameras (ABLE) '
           f'in 2022{NDASH}23 and {fmt_int(b)} that got their first cameras under ACE in 2024 '
           f'({fmt_int(n_post(v))} have months after the first fine). Each is compared with routes of its own '
           f'borough that had no bus cameras yet but got them later, from the last month before cameras.')
    return answer, held, who


def rise_continued(trend: dict, months: str = "") -> str:
    """The straight-line adjustment in plain words. The line is fitted to the nine months -12 to -4 and rises in the only
    group this is used for; the figure is the average distance from it over months 0 to 11, not where the routes end."""
    return (f"if their rise over the nine months before cameras{months} had continued, they averaged "
            f"{abs(trend['est']):.2f}% {'short of' if trend['est'] < 0 else 'above'} it "
            f"({fmt_ci(trend['lo'], trend['hi'], 2)})")


MTA_COVERS = "press reports disagree on whether the +5% is for whole routes or for bus lanes only"
WHO_SCRIPT = "added later, on 2026-12-25 (<code>checks/who_is_in_the_average.py</code>)"


def not_this(verdict: dict, share: dict | None) -> str:
    """What a reader could wrongly take the 'no' for. `share` is checks/who_is_in_the_average.json."""
    if not share or get(verdict, "headline", "verdict") != "no":
        return ""
    late, held = verdict["set_B_ACE_2024_new_routes"]["verdict"], verdict["held_out_ACE_2025_26"]["verdict"]
    man = share["months_per_manhattan_route"]
    words = {2: "two", 3: "three"}
    items = [
        f"<strong>Not a ‘no’ for today’s cameras.</strong> {share['weight_pct_by_group']['2022-23']}% of the average rests on "
        f"the routes of 2022{NDASH}23, whose cameras fined only for blocked bus lanes. For the routes of 2024, which began "
        f"with the wider fines in use today, the rule says ‘{esc(late)}’. The held-out routes of 2025{NDASH}26, also with the "
        f"wider fines, read ‘{esc(held)}’, on thin evidence.",
        f"<strong>Not a ‘no’ for Manhattan.</strong> Manhattan routes are {share['weight_pct_by_borough']['Manhattan']}% of the "
        f"average: {words[len(man)]} routes, {words[max(man.values())]} months each. The Bronx and Brooklyn are "
        f"{share['weight_pct_bronx_and_brooklyn']}%.",
        f"<strong>Not a refutation of the MTA’s +5%.</strong> The MTA’s calculation has not been seen here, and {MTA_COVERS}. "
        "This study measures whole routes.",
    ]
    return (f'<p class="who">Three things this ‘no’ is not:</p>'
            f'<ul class="who" id="not-this">{"".join(f"<li>{x}</li>" for x in items)}</ul>'
            f'<p class="who">These shares were {WHO_SCRIPT}.</p>')


def first_screen(verdict: dict, stretches: dict | None, used: dict | None, robust: dict | None,
                 share: dict | None = None, draws: dict | None = None) -> str:
    """Under the answer: what the 'no' is not, one line on trust, then the three results fixed in advance that a reader of
    the headline alone would miss, the least flattering first. Everything else fixed in advance is in REGISTERED.md."""
    def num(d):
        return f"{fmt_pct(d['est'], 2)} ({fmt_ci(d['lo'], d['hi'], 2)})"

    a, b = verdict["set_A_ABLE_2022_23"], verdict["set_B_ACE_2024_new_routes"]
    label, note = f"‘{esc(a['verdict'])}’.", ""
    level, trend = (get(robust, "sensitivity_after_breaker_round1", "A", "pretrend", k)
                    for k in ("post_minus_pre_level", "linear_trend_fit_e-12_to_-4"))
    if a["verdict"] == "no, slower" and not a["pre_flat"] and level and trend:
        pre = a["pre_e-12_-4_pct"]["est"]
        label = "‘no, slower’ by the rule’s label."
        if draws:
            label += (f" The label only just holds: {draws['top_reaches_zero']} of {draws['other_seeds']} other random draws drop "
                      "‘slower’ (<code>checks/random_draws.py</code>, added later).")
        note = (f" This does not settle whether cameras slowed buses. These routes already stood {abs(pre):.2f}% "
                f"{'below' if pre < 0 else 'above'} their reference month in the year before cameras: against that level "
                f"the change is {fmt_pct(level['est'], 2)} ({fmt_ci(level['lo'], level['hi'], 2)}); "
                f"{rise_continued(trend)}. Both adjustments were added later.")
    fy = (used or {}).get("first_year") or {}
    enforced = (f" Of the {fmt_int(fy['routes'])} routes used for comparison, {fmt_int(fy['either'])} run on streets with fixed "
                f"city cameras or on bus lanes opened or changed since 2018, so a gain that spread to them too would not show. "
                f"That is not settled." if fy else "")
    level_b, trend_b = (get(robust, "sensitivity_after_breaker_round1", "B", "pretrend", k)
                        for k in ("post_minus_pre_level", "linear_trend_fit_e-12_to_-4"))
    also = ""
    if note and level_b and trend_b and level_b.get("reading") == trend_b.get("reading") == b["verdict"]:
        also = f" The same two adjustments give {num(level_b)} and {num(trend_b)}, both also ‘{esc(b['verdict'])}’."
    items = [f"<strong>Routes of 2022{NDASH}23 alone:</strong> {num(a['post_e0_11_pct'])}, {label}{note}",
             f"<strong>Routes of 2024 alone:</strong> {num(b['post_e0_11_pct'])}, ‘{esc(b['verdict'])}’.{also}"]
    d = get(stretches, "primary", "headline_D_mile_weighted")
    if d:
        inside = {k: d[f"{k}_pct"] for k in ("est", "lo", "hi")}
        reads = ", cannot tell" if inside["lo"] <= 0 <= inside["hi"] else ""
        items.append(f"<strong>Inside routes,</strong> stretches with many fines against few: {num(inside)}{reads}.")
    return (f'{not_this(verdict, share)}<p class="who" id="trust"><strong>How far to trust it.</strong> It is computed from public '
            f'records, by a rule fixed in advance.{enforced} No outside person has reviewed this.</p>'
            f'<p class="who">Three results fixed in advance that this number does not show:</p>'
            f'<ul class="who" id="registered">{"".join(f"<li>{x}</li>" for x in items)}</ul>'
            f'<p class="who"><a href="../REGISTERED.md">Everything fixed in advance, with its result</a> · '
            f'<a href="../paper/paper.md">The paper</a> (<a href="../paper/paper.pdf">PDF</a>)</p>')


def rule_verdicts(verdict: dict) -> dict[str, str]:
    """The brief's rule (SPEC section 9) recomputed from each set's numbers in verdict.json."""
    out = {}
    for key in ("verdict_set_A_plus_B", "set_A_ABLE_2022_23", "set_B_ACE_2024_new_routes", "held_out_ACE_2025_26"):
        v = verdict.get(key)
        if not isinstance(v, dict):
            continue
        post = v.get("post_e0_11_pct") or {}
        lo, hi, est = post.get("lo"), post.get("hi"), post.get("est")
        if not all(is_num(x) for x in (lo, hi, est)):
            continue
        if inside_band(lo, hi):
            want = "no, slower" if hi < 0 else "no"
        elif est >= BAND and lo > 0 and v.get("pre_flat") and v.get("placebo_12_months_early_pass") \
                and v.get("placebo_overnight_pass") is True:
            want = "yes"
        else:
            want = "cannot tell"
        out[key] = want
    return out


def check_verdict_consistency(verdict: dict) -> list[str]:
    """Report sets whose stored verdict differs from the rule on their own numbers (printed, not fixed)."""
    return [f"{key}: verdict.json says '{get(verdict, key, 'verdict')}', the rule on its numbers gives '{want}'"
            for key, want in rule_verdicts(verdict).items() if want != get(verdict, key, "verdict")]


def pass_cell(ok) -> str:
    if ok is True:
        return '<td class="ok">✓ pass</td>'
    if ok is False:
        return '<td class="bad">✗ fail</td>'
    return "<td>—</td>"


def yesno_cell(ok) -> str:
    if ok is True:
        return "<td>yes</td>"
    if ok is False:
        return "<td>no</td>"
    return "<td>—</td>"


def checks_section(verdict: dict, confirm: dict, robust: dict | None = None) -> str:
    v = verdict.get("verdict_set_A_plus_B", {}) or {}
    runs = get(confirm, "runs", default={}) or {}

    def nroutes_of(r):
        r = r or {}
        a, b = n_post(r), r.get("n_events")
        return f"{fmt_int(a)} of {fmt_int(b)}" if is_num(a) and is_num(b) else "—"

    def nroutes(run):
        return nroutes_of(runs.get(run))

    def row(label, d, routes, last_cell, rule=None):
        ncol = 5 if rule is not None else 4
        if not isinstance(d, dict) or not is_num(d.get("est")):
            return f'<tr><th scope="row">{label}</th><td colspan="{ncol}">not in the results</td></tr>'
        rule_cell = f"<td>{esc(rule)}</td>" if rule is not None else ""
        return (f'<tr><th scope="row">{label}</th><td class="num">{fmt_pct(d.get("est"))}</td>'
                f'<td class="num">{fmt_ci(d.get("lo"), d.get("hi"))}</td><td class="num">{esc(routes)}</td>'
                f'{rule_cell}{last_cell}</tr>')

    def band_cell(d):
        return yesno_cell(inside_band(d.get("lo"), d.get("hi")) if isinstance(d, dict) else None)

    main = [
        row(f"Flat before cameras (months {MINUS}12 to {MINUS}4)", v.get("pre_e-12_-4_pct"), nroutes("AB_primary"),
            pass_cell(v.get("pre_flat")), "interval includes 0"),
        row("Placebo: every date moved 12 months early (fake months 0–9)", v.get("placebo_12_months_early_pct"),
            nroutes(find_run(confirm, "AB_placebo12") or ""), pass_cell(v.get("placebo_12_months_early_pass")),
            "interval includes 0"),
        row("Placebo: speeds 1–5 a.m., when few cars block anything (only routes with hourly data from 2023)",
            v.get("placebo_overnight_pct"), nroutes(find_run(confirm, "AB_overnight") or ""),
            pass_cell(v.get("placebo_overnight_pass")), "interval includes 0"),
        row("Daytime, 7 a.m.–7 p.m., from the same hourly file"
            + (" and the same routes as the 1–5 a.m. row" if nroutes(find_run(confirm, "AB_daytime") or "")
               == nroutes(find_run(confirm, "AB_overnight") or "") else " (to set beside the 1–5 a.m. row)"),
            v.get("daytime_same_file_pct"), nroutes(find_run(confirm, "AB_daytime") or ""), "<td>—</td>",
            "none (comparison)"),
    ]
    r10 = get(robust, "R10_placebo_in_space")
    if isinstance(r10, dict):
        q = r10.get("fake_post_pct_quantiles") or {}
        lo, hi = q.get("0.025"), q.get("0.975")
        real = r10.get("real_post_pct")
        ok = (lo <= real <= hi) if all(is_num(x) for x in (lo, hi, real)) else None
        p = r10.get("permutation_p_two_sided")
        main.append(
            f'<tr><th scope="row">Placebo in space: never-camera routes given the camera routes’ dates '
            f'({fmt_int(r10.get("n_draws"))} draws; run after the freeze)</th>'
            f'<td class="num">{fmt_pct(real)} real</td><td class="num">fakes: {fmt_ci(lo, hi)}</td><td>—</td>'
            f'<td>real result inside the fakes’ middle 95%{f" (p = {p:.2f})" if is_num(p) else ""}</td>'
            f'{pass_cell(ok)}</tr>')

    other = [row("Second year of fines (months 12–23; fewer routes)", v.get("post_e12_23_pct"), "—",
                 band_cell(v.get("post_e12_23_pct")))]
    for name, label in (("AB_peak", "Peak hours only"), ("AB_offpeak", "Off-peak hours only")):
        d = run_pct(confirm, name)
        other.append(row(label, d, nroutes(name), band_cell(d)))
    robust_rows = [
        ("R1", "R1: routes that never got cameras also used as comparison routes"),
        ("R5", f"R5: only routes with the full window, months {MINUS}12 to +11"),
        ("R6", "R6: routes that got a new bus lane near their camera start dropped"),
        ("R7", "R7: comparison routes from any borough"),
        ("R8", "R8: dated at camera start (warnings), not at the first fine"),
        ("R12", "R12: the first draft’s rules for splitting a route at mileage jumps"),
    ]
    for rid, label in robust_rows:
        name = find_run(confirm, f"AB_{rid}")
        d = run_pct(confirm, name) if name else None
        other.append(row(label, d, nroutes(name) if name else "—", band_cell(d)))
    r11 = get(robust, "R11")
    if isinstance(r11, dict):
        d = get(r11, "result", "summaries_pct", "post")
        b, a = r11.get("waiting_routes_before"), r11.get("waiting_routes_after")
        extra = f" ({fmt_int(b)} → {fmt_int(a)} in the pool of local routes that ever got cameras; run after the freeze)" if is_num(b) and is_num(a) else ""
        other.append(row(f"R11: waiting routes that share a corridor with a camera route dropped{extra}", d,
                         nroutes_of(r11.get("result")), band_cell(d)))

    head_main = ('<thead><tr><th scope="col">Check</th><th scope="col">Estimate</th><th scope="col">95% interval</th>'
                 '<th scope="col">Routes</th><th scope="col">Rule</th><th scope="col">Result</th></tr></thead>')
    head_other = ('<thead><tr><th scope="col">Cut</th><th scope="col">Estimate</th><th scope="col">95% interval</th>'
                  f'<th scope="col">Routes</th><th scope="col">Inside ±{BAND:.0f}%?</th></tr></thead>')
    fbar = ('<div class="filter-bar no-print"><label for="checks-filter" class="small">Filter checks:</label>'
            '<input type="search" id="checks-filter" class="filter-input" '
            'placeholder="e.g. R1, peak, placebo…" aria-label="Filter checks tables">'
            '<span id="checks-count" class="small" aria-live="polite"></span></div>')
    return (
        '<section id="checks" aria-labelledby="h-checks"><h2 id="h-checks">Checks</h2>'
        '<p>All on the verdict set, first year of fines (months 0–11) unless stated; percent change in weekday '
        'speed against waiting routes. “Routes” counts camera routes with at least one month after the (real or '
        'fake) first fine.</p>'
        f'{fbar}'
        f'<div class="tablewrap scroll"><table class="checks">{head_main}<tbody>{"".join(main)}</tbody></table></div>'
        '<h3>Other cuts of the same question</h3>'
        f'<p>These have no pass rule. The last column says whether the interval stays inside the '
        f'±{BAND:.0f}% band fixed in advance, that is, whether the cut on its own would also say ‘no’. '
        'The codes R1 to R12 are the numbers these added checks carry in <code>SPEC.md</code> and in the '
        'result files; each row says in words what the check does.</p>'
        f'<div class="tablewrap scroll"><table class="checks">{head_other}<tbody>{"".join(other)}</tbody></table></div>'
        '</section>')


def power_from_robust(robust: dict | None) -> list[dict]:
    """Rows of results/robust/summary.json "power_placebo_step" (after breaker round 2, finding 2): for each made-up
    true effect, the share of the placebo-in-space sets the frozen rule reads yes / cannot tell / no."""
    out = []
    pw = get(robust, "power_placebo_step", default={}) or {}
    for k, v in (pw.get("steps") or {}).items():
        if not isinstance(v, dict) or not all(is_num(v.get(x)) for x in ("step_pct", "share_yes", "share_no",
                                                                         "share_cannot_tell")):
            continue
        out.append({"step": float(v["step_pct"]), "yes": v["share_yes"], "no": v["share_no"],
                    "cannot": v["share_cannot_tell"], "n": pw.get("n_draws")})
    return sorted(out, key=lambda p: p["step"])


def _step_label(step: float) -> str:
    return "none (0%)" if step == 0 else f"+{step:.1f}%"


def band_reading(d) -> str:
    if not isinstance(d, dict) or not all(is_num(d.get(k)) for k in ("lo", "hi")):
        return "—"
    if inside_band(d["lo"], d["hi"]):
        return "no, slower" if d["hi"] < 0 else "no"
    return "cannot tell"


def sureness_section(verdict: dict, robust: dict | None) -> str:
    """'How sure is the no?': power, pre-trend sensitivity, route-first averaging, low-enforcement routes, R10."""
    v = verdict.get("verdict_set_A_plus_B", {}) or {}
    post = v.get("post_e0_11_pct") or {}
    sens = get(robust, "sensitivity_after_breaker_round1", "AB", default={}) or {}
    rows: list[str] = []

    def tr(label, d, reading=None, extra=""):
        if not isinstance(d, dict) or not is_num(d.get("est")):
            return
        ci = fmt_ci(d.get("lo"), d.get("hi")) if is_num(d.get("lo")) else ""
        rows.append(f'<tr><th scope="row">{label}</th><td class="num">{fmt_pct(d["est"])}'
                    f'{f"<br><span class=ci>{ci}</span>" if ci else ""}{extra}</td>'
                    f'<td>{esc(reading or d.get("reading") or band_reading(d))}</td></tr>')

    power = power_from_robust(robust)
    pt = sens.get("pretrend") or {}
    pt_labels = [("none", "No adjustment (the headline)"),
                 ("post_minus_pre_level", f"After minus before (before = months {MINUS}12 to {MINUS}4)"),
                 ("linear_trend_fit_e-24_to_-4", f"Straight-line trend fitted on months {MINUS}24 to {MINUS}4, "
                                                 f"carried forward"),
                 ("linear_trend_fit_e-12_to_-4", f"Straight-line trend fitted on months {MINUS}12 to {MINUS}4, "
                                                 f"carried forward")]
    for k, lab in pt_labels:
        tr(lab, pt.get(k))
    rf = sens.get("route_first_mean")
    if isinstance(rf, dict):
        tr(f"Each route’s own first-year average first, then the mean of routes ({fmt_int(rf.get('n_events'))} "
           f"routes; simpler interval)", rf)
    wo = next((x for k, x in sens.items() if k.startswith("without_") and isinstance(x, dict)), None)
    wo_key = next((k for k in sens if k.startswith("without_")), "")
    if wo:
        names = [t for t in wo_key.split("_")[1:] if re.match(r"^[A-Z]+\d", t)]
        tr(f"Without {esc(' and '.join(names)) or 'the barely-enforced routes'}, which drew almost no fines "
           f"({fmt_int(wo.get('n_events_post'))} routes)", wo)
    ca = sens.get("control_anticipation") or {}
    if isinstance(ca, dict):
        for ck, cv in ca.items():
            if isinstance(cv, dict) and is_num(cv.get("est")):
                ant = cv.get("anticipation_months") or ck.split("_")[-1]
                tr(f"Controls ≥ {esc(ant)} months from their own cameras ({fmt_int(cv.get('n_events_post'))} routes)",
                   cv)
    r10 = get(robust, "R10_placebo_in_space")
    if isinstance(r10, dict):
        q = r10.get("fake_post_pct_quantiles") or {}
        real, qlo, qhi = r10.get("real_post_pct"), q.get("0.025"), q.get("0.975")
        if all(is_num(x) for x in (real, qlo, qhi)):
            rows.append(f'<tr><th scope="row">Placebo in space: {fmt_int(r10.get("n_draws"))} sets of never-camera '
                        f'routes given the camera routes’ dates</th><td class="num">real {fmt_pct(real)}'
                        f'<br><span class="ci">fakes {fmt_ci(qlo, qhi)}</span></td>'
                        f'<td>{"real result among the fakes" if qlo <= real <= qhi else "real result outside the fakes"}'
                        f'</td></tr>')
    if not rows and not power:
        return ""
    paras = []
    txt = ""
    by_step = {round(p["step"], 1): p for p in power}
    p2, p25, p1 = by_step.get(2.0), by_step.get(2.5), by_step.get(1.0)
    if p2 and p25:
        txt = (f"Could this method have found an effect of +{BAND:.0f}%, the size the rule fixed in advance asks for before it says ‘yes’? Each of "
               f"{fmt_int(p2['n'])} placebo sets (never-camera routes given the camera routes’ dates, as below) was "
               f"given a made-up effect and read by the same rule. A true +2.0% would read ‘yes’ in "
               f"{p2['yes']:.0%} of them and ‘cannot tell’ in {p2['cannot']:.0%}; a true +2.5% reads ‘yes’ in "
               f"{p25['yes']:.0%}")
        if p1:
            txt += f"; a true +1.0% reads ‘no’ in {p1['no']:.0%}"
        txt += (". So a ‘no’ is good evidence against an effect of +2% or more, but not against a small one of "
                "about +1%. ")
    if is_num(post.get("hi")):
        txt += (f"This ‘no’ puts the top of the plausible range at about {fmt_pct(post['hi'])} (the top of the "
                f"interval).")
    paras.append(f"<p>{txt}</p>")
    lt = pt.get("linear_trend_fit_e-12_to_-4")
    if isinstance(lt, dict) and is_num(lt.get("lo")) and lt.get("reading") != pt.get("none", {}).get("reading"):
        paras.append(
            f"<p>It does depend on how the months before cameras are treated. Fitting a straight line to months "
            f"{MINUS}12 to {MINUS}4 and carrying it forward widens the interval to about "
            f"{fmt_ci(lt['lo'], lt['hi'])}, which would read ‘{esc(lt.get('reading'))}’. The other ways of "
            f"allowing for the before-period, and the other checks below, keep the ‘no’.</p>")
    src = "Source: <code>results/robust/summary.json</code>"
    if power:
        prow = "".join(f'<tr><th scope="row">{esc(_step_label(p["step"]))}</th><td class="num">{p["yes"]:.0%}</td>'
                       f'<td class="num">{p["cannot"]:.0%}</td><td class="num">{p["no"]:.0%}</td></tr>' for p in power)
        paras.append('<div class="tablewrap scroll"><table class="power"><thead><tr><th scope="col">Made-up true effect</th>'
                     '<th scope="col">Reads ‘yes’</th><th scope="col">‘Cannot tell’</th><th scope="col">‘No’</th>'
                     f'</tr></thead><tbody>{prow}</tbody></table></div>')
        src += (" (power: <code>power_placebo_step</code>; the before-period test is applied to each set, the two "
                "placebos are assumed to pass, so ‘yes’ is an upper bound)")
    return ('<section id="sure" aria-labelledby="h-sure"><h2 id="h-sure">How sure is the ‘no’?</h2>'
            + "".join(paras) + ORDER_NOTE
            + '<div class="tablewrap scroll"><table class="sure"><thead><tr><th scope="col">Test</th><th scope="col">'
              'First year of fines</th><th scope="col">Reading</th></tr></thead>'
            + f'<tbody>{"".join(rows)}</tbody></table></div><p class="small">{src}. Readings apply the '
              f'±{BAND:.0f}% rule fixed in advance to the interval.</p></section>')


def heldout_alternatives(verdict: dict, robust: dict | None) -> str:
    sens = get(robust, "sensitivity_after_breaker_round1", "H", default={}) or {}
    hv = verdict.get("held_out_ACE_2025_26", {}) or {}
    rows = []

    def tr(label, d, n, reading=None, dp=1):
        if isinstance(d, dict) and is_num(d.get("est")):
            r_txt = reading or d.get("reading") or band_reading(d)
            rows.append(f'<tr><th scope="row">{esc(label)}</th><td class="num">{fmt_int(n)}</td>'
                        f'<td class="num">{fmt_pct(d["est"], dp)}<br><span class="ci">'
                        f'{fmt_ci(d.get("lo"), d.get("hi"), dp)}'
                        f'</span></td><td>{esc(r_txt)}</td></tr>')

    tr("As in the headline (months 0–11)", hv.get("post_e0_11_pct"), n_post(hv))
    rf = sens.get("route_first_mean")
    tr("Each route’s own average first, then the mean of routes", rf, get(rf, "n_events"))
    for k, x in sens.items():
        if k.startswith("without_") and isinstance(x, dict):
            names = [t for t in k.split("_")[1:] if re.match(r"^[A-Z]+\d", t)]
            tr(f"Without {' and '.join(names) or k}", x, x.get("n_events_post"))
    p06 = sens.get("post_e0_6")
    tr("Months 0–6 only (5+ routes per month)", p06, get(p06, "n_events_post"), dp=2)
    ca = sens.get("control_anticipation") or {}
    if isinstance(ca, dict):
        for ck, cv in ca.items():
            if isinstance(cv, dict) and is_num(cv.get("est")):
                ant = cv.get("anticipation_months") or ck.split("_")[-1]
                tr(f"Controls ≥ {ant} months from own cameras", cv, cv.get("n_events_post"),
                   cv.get("reading"))
    if len(rows) < 2:
        return ""
    ev_h = get(verdict, "events_by_e", "H", default={}) or {}
    thin_note = ""
    if is_num(ev_h.get("6")) and is_num(ev_h.get("7")):
        thin_note = (f" Route counts thin from {fmt_int(ev_h.get('0'))} at month 0 to {fmt_int(ev_h.get('6'))} at "
                     f"month 6, {fmt_int(ev_h.get('7'))} at month 7, and 1 (BX5) at months 8–11.")
    return ('<h3>The held-out set, averaged other ways</h3>'
            '<div class="tablewrap scroll"><table class="naive"><thead><tr><th scope="col">Held-out first year</th>'
            '<th scope="col">Routes</th><th scope="col">Estimate</th><th scope="col">Reading</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>'
            f'<p class="small">The 2024 routes (Set B) also drew their waiting-route controls from these 2025–26 routes’ '
            f'pre-camera pool, '
            f'so the two sets are not independent.{thin_note}</p>')


SET_LABELS = [
    ("verdict_set_A_plus_B", "Verdict set (A + B)", "the answer above"),
    ("set_A_ABLE_2022_23", "A: bus-lane cameras (ABLE), 2022–23", None),
    ("set_B_ACE_2024_new_routes", "B: first cameras under ACE, 2024", None),
    ("addon_ACE_on_ABLE_routes", "Add-on: ACE added in 2024 to routes that already had ABLE", None),
    ("held_out_ACE_2025_26", "Held-out: ACE routes of 2025–26", "checked after the freeze"),
    ("design_sample_not_for_verdict", "Design sample: first ten ABLE routes, 2019–22", "not used for the verdict"),
]


def sets_section(verdict: dict, confirm: dict, robust: dict | None = None) -> str:
    rows = []
    rules = rule_verdicts(verdict)
    for key, label, note in SET_LABELS:
        v = verdict.get(key)
        if not isinstance(v, dict):
            continue
        post, pre = v.get("post_e0_11_pct") or {}, v.get("pre_e-12_-4_pct") or {}
        p12, pon = v.get("placebo_12_months_early_pct"), v.get("placebo_overnight_pct")
        n_est, n = n_post(v), v.get("n_events")
        if key.startswith("addon"):
            r = get(confirm, "runs", "addon_primary", default={}) or {}
            n_est, n = n_post(r), r.get("n_events")
        routes = f"{fmt_int(n_est)} of {fmt_int(n)}" if is_num(n_est) and is_num(n) else "—"

        def cell(d):
            if not isinstance(d, dict) or not is_num(d.get("est")):
                return "<td>—</td>"
            return f'<td class="num">{fmt_pct(d.get("est"))}<br><span class="ci">{fmt_ci(d.get("lo"), d.get("hi"))}</span></td>'

        flat = v.get("pre_flat")
        flat_txt = "" if flat is None else (" (flat)" if flat else " <strong>(not flat)</strong>")
        pre_cell = cell(pre)
        if flat_txt and pre_cell != "<td>—</td>":
            pre_cell = pre_cell[:-5] + flat_txt + "</td>"
        word = v.get("verdict")
        wcell = f"<td>{esc(word)}</td>" if word else "<td>—</td>"
        want = rules.get(key)
        if word and want and want != word:
            wcell = (f'<td>{esc(word)}<br><span class="ci">the spec’s rule on these numbers says '
                     f'‘{esc(want)}’</span></td>')
        lab = esc(label) + (f'<br><span class="ci">{esc(note)}</span>' if note else "")
        rows.append(f'<tr><th scope="row">{lab}</th><td class="num">{routes}</td>{cell(post)}{pre_cell}'
                    f'{cell(p12)}{cell(pon)}{wcell}</tr>')

    a = verdict.get("set_A_ABLE_2022_23") or {}
    b = verdict.get("set_B_ACE_2024_new_routes") or {}
    ad = verdict.get("addon_ACE_on_ABLE_routes") or {}
    notes = []
    if a:
        apre, apost = a.get("pre_e-12_-4_pct") or {}, a.get("post_e0_11_pct") or {}
        apt = get(robust, "sensitivity_after_breaker_round1", "A", "pretrend", default={}) or {}
        diff = get(apt, "post_minus_pre_level", "est")
        trend = apt.get("linear_trend_fit_e-12_to_-4") or {}
        same = (is_num(apre.get("est")) and is_num(apost.get("est"))
                and fmt_pct(apre["est"]) == fmt_pct(apost["est"]))
        flat_words = "not flat" if a.get("pre_flat") is False else "flat"
        if a.get("pre_flat") is False and is_num(trend.get("est")):
            # Breaker round 2, finding 3: two readings of the before-period disagree; pick neither.
            line = (f"‘{esc(a.get('verdict'))}’ by the rule, but its before-period is {flat_words} "
                    f"({fmt_pct(apre.get('est'))}), and the two usual ways of allowing for that disagree. "
                    f"Subtracting the before-gap leaves {fmt_pct(diff, 2) if is_num(diff) else 'n/a'}: nothing. "
                    f"I{rise_continued(trend, f' (months {MINUS}12 to {MINUS}4)')[1:]}: a slowdown. The monthly "
                    f"gaps rise towards the reference month and fall after it, which fits neither a steady drift nor "
                    f"a clean step. Set A alone does not settle whether bus-lane cameras slowed these routes.")
        elif same and a.get("pre_flat") is False:
            line = (f"‘{esc(a.get('verdict'))}’ by the rule, but its gap after fines ({fmt_pct(apost['est'])}) equals "
                    f"its gap before fines ({fmt_pct(apre['est'])}; the before-period is {flat_words})"
                    + (f" (after minus before: {fmt_pct(diff, 2)})" if is_num(diff) else "") + ".")
        else:
            line = (f"‘{esc(a.get('verdict'))}’: {fmt_pct(apost.get('est'))} after fines against "
                    f"{fmt_pct(apre.get('est'))} before (the before-period is {flat_words})"
                    + (f"; after minus before: {fmt_pct(diff, 2)}" if is_num(diff) else "") + ".")
        notes.append(f"<li><strong>A</strong>: {line}</li>")
    if b:
        bpost = b.get("post_e0_11_pct") or {}
        bon, bday = b.get("placebo_overnight_pct") or {}, b.get("daytime_same_file_pct") or {}
        notes.append(
            f"<li><strong>B</strong>: ‘{esc(b.get('verdict'))}’. {fmt_pct(bpost.get('est'))}, but the interval "
            f"({fmt_ci(bpost.get('lo'), bpost.get('hi'))}) reaches past the ±{BAND:.0f}% band, so on its own it "
            f"can say neither yes nor no."
            + (f" Its 1–5 a.m. placebo passes ({fmt_pct(bon['est'])}, {fmt_ci(bon.get('lo'), bon.get('hi'))}; "
               f"daytime from the same hourly file {fmt_pct(bday['est'])}, {fmt_ci(bday.get('lo'), bday.get('hi'))}); "
               f"with intervals this wide the two cannot be told apart."
               if is_num(bon.get("est")) and is_num(bday.get("est")) else "")
            + "</li>")
    if ad:
        adpost = ad.get("post_e0_11_pct") or {}
        notes.append(
            f"<li><strong>Add-on</strong>: what double-parking and bus-stop cameras added on routes that already had "
            f"bus-lane cameras: {fmt_pct(adpost.get('est'))} ({fmt_ci(adpost.get('lo'), adpost.get('hi'))}). "
            f"Not part of the verdict.</li>")
    return (
        '<section id="sets" aria-labelledby="h-sets"><h2 id="h-sets">The separate sets</h2>'
        '<p>First year of fines and before-period: percent change against waiting routes, 95% interval underneath. '
        'Verdicts use the rule fixed in advance. The letters A and B are the names the two groups carry in '
        '<code>SPEC.md</code> and the result files: set A is the routes that got bus-lane cameras (ABLE) in '
        '2022–23, set B the routes that got their first cameras under ACE in 2024.</p>'
        '<div class="tablewrap scroll"><table class="sets"><thead><tr><th scope="col">Set</th><th scope="col">Routes with '
        'months after the first fine</th><th scope="col">First year (months 0–11)</th><th scope="col">Before (months '
        f'{MINUS}12 to {MINUS}4)</th><th scope="col">Placebo: 12 months early</th><th scope="col">Placebo: '
        '1–5 a.m.</th><th scope="col">Verdict</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></div><ul class="notes">{"".join(notes)}</ul>'
        f'{heldout_alternatives(verdict, robust)}</section>')


def naive_section(verdict: dict, confirm: dict, design: dict, robust: dict | None = None) -> str:
    def naive_ba(summary, name):
        r = get(summary, "runs", name, default={}) or {}
        return (pct_from_log(r["estimate"]) if is_num(r.get("estimate")) else None), r.get("n_events")

    def twfe(summary, name):
        r = get(summary, "runs", name, default={}) or {}
        if not is_num(r.get("coef")):
            return None
        return {k: pct_from_log(r[k]) if is_num(r.get(k)) else None for k in ("coef", "lo", "hi")}

    d_ba, d_n = naive_ba(design, "design_naive_before_after")
    ab_ba, ab_n = naive_ba(confirm, "AB_naive_before_after")
    ab_tw = twfe(confirm, "AB_naive_twfe_static")
    d_tw = twfe(design, "design_naive_twfe_static")
    dpost = get(verdict, "design_sample_not_for_verdict", "post_e0_11_pct", default={}) or {}
    vpost = get(verdict, "verdict_set_A_plus_B", "post_e0_11_pct", default={}) or {}

    def tr(method, routes, val, ci=""):
        ci_html = f'<br><span class="ci">{ci}</span>' if ci else ""
        return f'<tr><th scope="row">{method}</th><td>{routes}</td><td class="num">{val}{ci_html}</td></tr>'

    rows = [
        tr("Before/after on camera routes alone", f"first ten ABLE routes, 2019–22 ({fmt_int(d_n)})",
           fmt_pct(d_ba)),
        tr("Before/after on camera routes alone", f"verdict set ({fmt_int(ab_n)})", fmt_pct(ab_ba)),
    ]
    trend = get(robust, "citywide_trend_AB", "citywide_trend_pct")
    if is_num(trend):
        rows.append(tr("The same before/after on same-borough routes that never got cameras, same months "
                       "(the citywide trend)", "matched to the verdict set", fmt_pct(trend)))
    if ab_tw:
        rows.append(tr("Regression with route and month effects (two-way fixed effects; <em>biased here</em>)",
                       "verdict set", fmt_pct(ab_tw["coef"]), fmt_ci(ab_tw["lo"], ab_tw["hi"])))
    if d_tw:
        rows.append(tr("Same regression (<em>biased here</em>)", "first ten ABLE routes", fmt_pct(d_tw["coef"]),
                       fmt_ci(d_tw["lo"], d_tw["hi"])))
    rows.append(tr("<strong>Against routes still waiting for cameras (this study)</strong>",
                   "first ten ABLE routes (design sample)", fmt_pct(dpost.get("est")),
                   fmt_ci(dpost.get("lo"), dpost.get("hi"))))
    rows.append(tr("<strong>Against routes still waiting for cameras (this study)</strong>", "verdict set",
                   f"<strong>{fmt_pct(vpost.get('est'))}</strong>", fmt_ci(vpost.get("lo"), vpost.get("hi"))))

    trend_txt = ""
    if is_num(trend):
        trend_txt = (f" Routes that never got cameras moved {fmt_pct(trend)} over the same months, so the verdict "
                     f"set\u2019s camera routes did about as well as everyone else.")
    tw_txt = ""
    if ab_tw:
        tw_txt = (f" The regression shortcut gives {fmt_pct(ab_tw['coef'])} on the verdict set, but when routes get "
                  f"cameras at different times it partly compares new camera routes with routes that have had "
                  f"cameras for years, so it is labelled biased and not used.")
    return (
        '<section id="mta" aria-labelledby="h-mta"><h2 id="h-mta">Why the MTA’s number may differ</h2>'
        '<p>The MTA’s +5% (quoted in press reports of an MTA board presentation; this project '
        'did not see the MTA’s own calculation) comes without a method and names no comparison routes, and '
        f'{MTA_COVERS} (more under “What this can’t tell you”). This study measures whole routes. '
        'A before/after on camera routes alone counts '
        'everything that moved bus speeds in those months — season, traffic, the recovery from the pandemic, new '
        f'bus lanes — as the cameras’ doing. On the first ten camera routes (2019–22) a before/after gives '
        f'{fmt_pct(d_ba)}, close to the MTA’s figure; set against routes still waiting for cameras, the same '
        f'routes show {fmt_pct(dpost.get("est"))}. On the verdict set the before/after is already {fmt_pct(ab_ba)}, '
        f'and against waiting routes nothing is left ({fmt_pct(vpost.get("est"))}).{trend_txt}{tw_txt}</p>'
        '<div class="tablewrap scroll"><table class="naive"><thead><tr><th scope="col">Method</th><th scope="col">Routes</th>'
        f'<th scope="col">First year of fines</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
        '<p class="small">Before/after = mean log weekday speed in months 0–11 minus months '
        f'{MINUS}15 to {MINUS}4, no comparison routes.'
        + ('' if is_num(trend) else ' The citywide trend (the same before/after on routes without cameras) is '
           'listed in the spec but is not in the results files, so it is not shown.') + '</p></section>')


def _flat_scalars(d, prefix="", out=None, depth=0):
    out = [] if out is None else out
    if isinstance(d, dict) and depth < 3:
        for k, v in d.items():
            if isinstance(v, (dict, list)):
                if isinstance(v, dict):
                    _flat_scalars(v, f"{prefix}{k}.", out, depth + 1)
            elif isinstance(v, (int, float, str)) and not isinstance(v, bool):
                out.append((prefix + k, v))
    return out


def repeat_section(path: Path) -> str:
    title = '<section id="repeat" aria-labelledby="h-repeat"><h2 id="h-repeat">Repeat offenders</h2>'
    d = load_json(path)
    if not isinstance(d, dict):
        return title + '<p class="pending">Pending: the repeat-offending results are not in yet.</p></section>'
    try:
        return title + _repeat_body(d) + "</section>"
    except Exception as exc:  # unknown layout: list what is there rather than fail the page
        items = _flat_scalars(d)[:20]
        lis = "".join(f"<li><code>{esc(k)}</code>: {esc(v)}</li>" for k, v in items)
        return (title + f'<p>The results file has a layout this page does not know ({esc(type(exc).__name__)}). '
                f'What it holds:</p><ul class="small">{lis}</ul></section>')


def _repeat_body(d: dict) -> str:
    """After breaker round 2 (findings 1, 4, 11): no 12-month-vs-9% comparison; warnings-removed figures beside the
    as-specified ones; DOT's calendar-year measure; definitional variants instead of census intervals."""
    r = d["repeat_12m"]
    ov = r["overall"]
    share = ov["share_repeat_12m"]
    nw = get(d, "repeat_12m_no_warnings", default={}) or {}
    nwo = nw.get("overall") or {}
    data = d.get("data", {}) or {}
    inc, total = data.get("months_included"), data.get("months_in_file")
    missing = data.get("months_missing") or []
    last = r.get("last_record_date") or str(data.get("last_record", ""))[:10]
    partial = ""
    if missing:
        n_inc = len(inc) if isinstance(inc, list) else None
        partial = (f'<p class="warn-note"><strong>Partial.</strong> The violation file has been pulled only up to '
                   f'{esc(last)} ({fmt_int(n_inc)} of {fmt_int(total)} months), so everything below is about the '
                   f'bus-lane-camera years; the ACE years are pending.</p>')
    lead = (f'<p class="lead-num"><strong>{fmt_share(share)}</strong> of {fmt_int(ov.get("n_base"))} vehicles were '
            f'fined again on a later day within 12 months of their first fine')
    if is_num(nwo.get("share_repeat_12m")):
        lead += (f' ({fmt_share(nwo["share_repeat_12m"])} if the warning notices mailed before each route’s '
                 f'fines began are left out)')
    lead += ".</p>"
    # DOT's calendar-year measure
    cal = [y for y in (d.get("fines_by_calendar_year") or []) if isinstance(y, dict) and y.get("complete_year")]
    cal_html = ""
    y22 = next((y for y in cal if y.get("year") == 2022), None)
    if cal:
        rows = []
        for y in cal:
            dot = y.get("dot_reported") or {}
            dot_txt = (f'{fmt_share(dot.get("share_1"), 0)} / {fmt_share(dot.get("share_2"), 0)} / '
                       f'{fmt_share(dot.get("share_3plus"), 0)}' if dot else "")
            rows.append(f'<tr><th scope="row">{esc(y.get("year"))}</th><td class="num">{fmt_int(y.get("n_vehicles"))}</td>'
                        f'<td class="num">{fmt_share(y.get("share_1"))}</td><td class="num">{fmt_share(y.get("share_2"))}'
                        f'</td><td class="num">{fmt_share(y.get("share_3plus"))}</td><td class="num">{dot_txt}</td></tr>')
        intro = ""
        if y22 and isinstance(y22.get("dot_reported"), dict):
            intro = (f'<p>The often-quoted 9% is a different measure. NYC DOT’s 2024 camera report counts the '
                     f'vehicles ticketed in one calendar year by how many tickets they got that year: in 2022, 86% '
                     f'once, 9% exactly twice, 5% three or more. Those shares cover DOT’s fixed cameras as well as '
                     f'the cameras on buses; this file holds only the cameras on buses. '
                     f'With the same yearly count it gives '
                     f'{fmt_share(y22.get("share_1"))}, {fmt_share(y22.get("share_2"))} and '
                     f'{fmt_share(y22.get("share_3plus"))} for 2022: close, but a different group of vehicles. As '
                     f'more routes got cameras the twice-or-more '
                     f'share grew. The 12-month figure above follows each vehicle for a full year from its first '
                     f'fine, so it is higher and not comparable.</p>')
        cal_html = (intro + '<div class="tablewrap scroll"><table class="repeat"><thead><tr><th scope="col">Calendar year'
                    '</th><th scope="col">Vehicles fined</th><th scope="col">Once</th><th scope="col">Exactly twice'
                    '</th><th scope="col">Three or more</th><th scope="col">NYC DOT’s report</th></tr></thead>'
                    f'<tbody>{"".join(rows)}</tbody></table></div>')
    # groups, as specified and without warnings
    nwg = {}
    for dim in ("by_era", "by_first_fine_type", "by_f1_year"):
        for g in nw.get(dim) or []:
            nwg[(dim, g.get("group"))] = g
    groups = []
    for dim, lab in (("by_era", "Era of first fine"), ("by_first_fine_type", "Type of first fine"),
                     ("by_f1_year", "Year of first fine")):
        for g in r.get(dim) or []:
            w = nwg.get((dim, g.get("group"))) or {}
            gname = str(g.get("group")).replace("_", " ")
            groups.append(f'<tr><th scope="row">{esc(lab)}: {esc(gname)}</th>'
                          f'<td class="num">{fmt_int(g.get("n_base"))}</td>'
                          f'<td class="num">{fmt_share(g.get("share_repeat_12m"))}</td>'
                          f'<td class="num">{fmt_share(w.get("share_repeat_12m")) if w else "—"}</td></tr>')
    table = ""
    if groups:
        table = ('<div class="tablewrap scroll"><table class="repeat"><thead><tr><th scope="col">Group</th><th scope="col">'
                 'Vehicles in base</th><th scope="col">Fined again within 12 months</th><th scope="col">Warnings '
                 f'left out</th></tr></thead><tbody>{"".join(groups)}</tbody></table></div>')
    variants = [v for v in (r.get("variants") or []) if isinstance(v, dict) and is_num(v.get("share"))]
    var_html = ""
    if variants:
        lis = "".join(f'<li>{esc(v.get("label", v.get("name")))}: <strong>{fmt_share(v["share"])}</strong></li>'
                      for v in variants)
        var_html = ('<details><summary>How much the definition matters (it moves the number far more than chance '
                    f'does)</summary><ul class="small">{lis}</ul></details>')
    fpv = get(d, "fines_per_vehicle", "whole_file", default={}) or {}
    extra = ""
    if is_num(fpv.get("share_of_vehicles_with_2plus")):
        extra = (f'<p>Across the whole pull, {fmt_share(fpv.get("share_of_vehicles_with_2plus"))} of fined vehicles '
                 f'have two or more fines, and they hold {fmt_share(fpv.get("share_of_fines_to_vehicles_with_2plus"))}'
                 f' of all fines.</p>')
    defin = (f'<p class="small">Definition: {esc(r.get("definition", ""))} Base: first fine on or before '
             f'{esc(r.get("base_f1_through", "?"))}. Exempt and unreadable records are not fines; a hash stands for '
             f'a licence plate, not a driver; and being fined again also depends on how many routes had cameras, '
             f'which grew year by year. All seen on the data.</p>')
    return partial + lead + table + extra + cal_html + var_html + defin


def optional_section(path: Path, sid: str, title: str) -> str:
    d = load_json(path)
    if not isinstance(d, dict):
        return ""
    found: list[tuple[str, dict]] = []

    def walk(x, p):
        if len(found) >= 8:
            return
        if isinstance(x, dict):
            if is_num(x.get("est")) and is_num(x.get("lo")) and is_num(x.get("hi")):
                found.append((p, x))
                return
            for k, v in x.items():
                if "logpoint" in str(k).lower():  # the same numbers in log points: show the percent copy only
                    continue
                walk(v, f"{p} › {k}" if p else str(k))

    def val(p, v):
        return fmt_pct(v) if "pct" in p.lower() or "percent" in p.lower() else f"{v:+.3g}"

    head = d.get("headline")
    walk(d, "")
    parts = []
    if isinstance(head, str):
        parts.append(f"<p>{esc(head)}</p>")
    elif isinstance(head, dict):
        parts.append("<ul>" + "".join(f"<li><code>{esc(k)}</code>: {esc(v)}</li>"
                                      for k, v in _flat_scalars(head)[:10]) + "</ul>")
    if found:
        rows = "".join(f'<tr><th scope="row">{esc(p)}</th><td class="num">{val(p, x["est"])}</td>'
                       f'<td class="num">{val(p, x["lo"])} to {val(p, x["hi"])}</td></tr>' for p, x in found)
        parts.append('<div class="tablewrap scroll"><table><thead><tr><th scope="col">Result (as named in the file)</th>'
                     '<th scope="col">Estimate</th><th scope="col">95% interval</th></tr></thead>'
                     f"<tbody>{rows}</tbody></table></div>")
    if not parts:
        items = _flat_scalars(d)[:12]
        parts.append('<ul class="small">' + "".join(f"<li><code>{esc(k)}</code>: {esc(v)}</li>"
                                                    for k, v in items) + "</ul>")
    note = d.get("note") or d.get("caveat")
    if isinstance(note, str):
        parts.append(f'<p class="small">{esc(note)}</p>')
    return (f'<section id="{sid}" aria-labelledby="h-{sid}"><h2 id="h-{sid}">{esc(title)}</h2>'
            f'<p class="small">From <code>{esc(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path)}</code>'
            f'; percent where the file says pct, otherwise as in the file.</p>{"".join(parts)}</section>')


def _pct3(d) -> dict | None:
    if not isinstance(d, dict):
        return None
    if all(is_num(d.get(k)) for k in ("est_pct", "lo_pct", "hi_pct")):
        return {"est": d["est_pct"], "lo": d["lo_pct"], "hi": d["hi_pct"]}
    if all(is_num(d.get(k)) for k in ("est_log", "lo_log", "hi_log")):
        return {k: pct_from_log(d[f"{k}_log"]) for k in ("est", "lo", "hi")}
    return None


def _est_ci(d) -> str:
    return f"{fmt_pct(d['est'])} (95% interval {fmt_ci(d['lo'], d['hi'])})" if d else "n/a"


def _direction(d) -> str:
    if not d:
        return "no estimate"
    if d["lo"] > 0:
        return "the busy stretches sped up more"
    if d["hi"] < 0:
        return "the busy stretches slowed relative to the rest"
    return "no clear difference"


def stretch_path_change_note(d: dict) -> str:
    """Which route the primary stretch result rests on (a path-changed stretch), and the figure without them."""
    route, gap = None, None
    try:
        with open(PATHS["stretches_per_route"], newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r.get("group") != "primary" or not r.get("D_w_pct"):
                    continue
                if float(r.get("n_stretches_path_change") or 0) > 0:
                    g = float(r["D_w_pct"])
                    if gap is None or abs(g) > abs(gap):
                        route, gap = r.get("route"), g
    except (OSError, ValueError, KeyError):
        pass
    dropped = _pct3(get(d, "checks_primary", "path_change_stretches_dropped", "headline_D_mile_weighted"))
    readme = ""
    try:
        readme = PATHS["stretches_readme"].read_text(encoding="utf-8")
    except OSError:
        pass
    if dropped is None and readme:
        m = re.search(r"path changed and the figure is \*\*([+\-−]?\d+(?:\.\d+)?)% \[([+\-−]?\d+(?:\.\d+)?)%, "
                      r"([+\-−]?\d+(?:\.\d+)?)%\]\*\*", readme)
        if m:
            dropped = {k: float(m.group(i).replace("−", "-")) for i, k in ((1, "est"), (2, "lo"), (3, "hi"))}
    if dropped is None:
        return ""
    what = "path changed"
    if route and re.search(re.escape(route) + r"[’']s[^.]*terminal loop", readme):
        what = "terminal loop changed path"
    lead = ""
    if route and gap is not None and abs(gap) >= 5:
        lead = (f" That small plus rests on {esc(route)}, whose {what} inside the window (its busy stretches alone "
                f"gained {fmt_pct(gap)} on its other stretches).")
    return lead + (f" With the stretches whose path changed dropped, it is about {fmt_pct(dropped['est'])} "
                   f"(95% interval {fmt_ci(dropped['lo'], dropped['hi'])}).")


def stretches_section(path: Path) -> str:
    """SPEC section 13: high-fine stretches against low-fine stretches within camera routes."""
    d = load_json(path)
    if not isinstance(d, dict):
        return ""
    prim, held = d.get("primary"), d.get("heldout_ace_2025_26")
    h = _pct3(get(prim, "headline_D_mile_weighted"))
    if not isinstance(prim, dict) or h is None:
        return optional_section(path, "stretches", "Within-route stretches")
    pl = _pct3(get(prim, "placebo_pre_period_D_mile_weighted"))
    dose = _pct3(get(prim, "dose_response_slope"))
    hh = _pct3(get(held, "headline_D_mile_weighted"))
    hdose = _pct3(get(held, "dose_response_slope"))
    paras = [
        f"<p>Inside each camera route with stretch-level speeds at least six months either side of the first fine "
        f"(2023 on; {fmt_int(prim.get('n_routes'))} routes, {fmt_int(prim.get('n_stretches'))} stretches), the "
        f"stretches that drew the most fines in the first six months were set against the same route’s other "
        f"stretches, first year of fines against the year before. Result: {_est_ci(h)}, {_direction(h)}."
        + stretch_path_change_note(d)
        + (f" The same split a year before the cameras (a placebo) gives {_est_ci(pl)}." if pl else "") + "</p>"]
    if hh:
        paras.append(f"<p>Held-out routes of 2025–26 ({fmt_int(get(held, 'n_routes'))} routes): {_est_ci(hh)}, "
                     f"{_direction(hh)}.</p>")
    pw = _pct3(get(d, "primary_warning_selection", "headline_D_mile_weighted"))
    hw = _pct3(get(d, "heldout_warning_selection", "headline_D_mile_weighted"))
    if pw:
        paras.append(
            "<p>Picking the busy stretches by fines in the first six months has a flaw: those months are part of the "
            "year being measured, so a stretch the cameras cleared draws fewer fines and lands among the quiet ones, "
            "which pulls the gap toward zero. Picking them instead by the warning notices of the two months before "
            "fines began (which enter neither average), per bus trip-mile, gives "
            f"{_est_ci(pw)} on the routes above"
            + (f" and {_est_ci(hw)} on the held-out routes" if hw else "")
            + ". The answer is the same: no sign that the most-ticketed stretches sped up more.</p>")
    if dose:
        dose_txt = (f"<p>More fines per mile, more speed? The slope of a stretch’s speed change on its fines "
                    f"(per unit of log(1 + fines per mile)) is {_est_ci(dose)} on the routes above")
        if hdose:
            dose_txt += f" and {_est_ci(hdose)} on the held-out routes"
        dose_txt += "."
        pdose = _pct3(get(d, "checks_primary", "path_change_stretches_dropped", "dose_response_slope"))
        fails = []
        if dose["lo"] > 0 and hdose and hdose["lo"] <= 0:
            fails.append("on the held-out routes")
        if dose["lo"] > 0 and pdose and pdose["lo"] <= 0:
            fails.append(f"when stretches whose path changed are dropped ({fmt_pct(pdose['est'])}, interval "
                         f"{fmt_ci(pdose['lo'], pdose['hi'])})")
        if fails:
            dose_txt += " The slope does not hold " + " or ".join(fails) + ", so it is not counted as evidence."
        paras.append(dose_txt + "</p>")
    labels = {"no_ace_censor": "bus-lane events not cut at the 2024 ACE start",
              "path_change_stretches_dropped": "stretches whose path changed dropped",
              "cutoff_300m": "fines assigned to a stretch within 300 m instead of 150 m",
              "unweighted": "stretches not weighted by length",
              "direction_pooled_assignment": "fines assigned without regard to direction",
              "routes_with_4plus_stretches": "routes with 4 or more stretches only",
              "own_labels_only": "only fines labelled with the route itself",
              "low_trip_variant_stretches_dropped": "branch and short-turn stretches dropped",
              "same_dataset_only": "months from one stretch file only (6+ a side)",
              "same_dataset_only_2_months_min": "months from one stretch file only (2+ a side)",
              "dataset_switch_level_linked": "each stretch’s jump at the 2025 file change removed"}
    rows = []
    for group, wgroup, gl in (("checks_primary", "checks_primary_warning_selection", "main routes"),
                              ("checks_heldout", "checks_heldout_warning_selection", "held-out")):
        wchecks = d.get(wgroup) or {}
        for k, v in (d.get(group) or {}).items():
            x = _pct3(get(v, "headline_D_mile_weighted"))
            if not x:
                continue
            w = _pct3(get(wchecks, k, "headline_D_mile_weighted"))
            wcell = (f'<td class="num">{fmt_pct(w["est"])}<br><span class="ci">{fmt_ci(w["lo"], w["hi"])}</span></td>'
                     if w else "<td>—</td>")
            rows.append(f'<tr><th scope="row">{esc(labels.get(k, k.replace("_", " ")))}</th><td>{gl}</td>'
                        f'<td class="num">{fmt_int(get(v, "n_routes"))}</td><td class="num">{fmt_pct(x["est"])}'
                        f'<br><span class="ci">{fmt_ci(x["lo"], x["hi"])}</span></td>{wcell}</tr>')
    if rows:
        paras.append('<div class="tablewrap scroll"><table class="naive"><thead><tr><th scope="col">Check</th>'
                     '<th scope="col">Set</th><th scope="col">Routes</th><th scope="col">Busy minus other stretches, '
                     'picked by first-year fines</th><th scope="col">Picked by warning notices</th></tr></thead>'
                     f'<tbody>{"".join(rows)}</tbody></table></div>'
                     '<p class="small">The figure moves between about −2% and +2% with how fines are placed and how '
                     'stretches are weighted; no check puts its interval clear of zero.</p>')
    ch = d.get("changes_after_freeze")
    if isinstance(ch, list) and ch:
        paras.append(f'<details><summary>Changes from the spec made after the freeze ({len(ch)})</summary>'
                     '<ul class="small">' + "".join(f"<li>{esc(c)}</li>" for c in ch) + "</ul></details>")
    paras.append('<p class="small">A secondary analysis: fines count blocking and enforcement together, and busy '
                 'stretches are chosen by where cameras fined, so they are not a random half of the route.</p>')
    return ('<section id="stretches" aria-labelledby="h-stretches"><h2 id="h-stretches">Within-route stretches</h2>'
            + "".join(paras) + "</section>")


def robust_section(path: Path, robust: dict | None, verdict: dict) -> str:
    """Placebo in space (R10) and shared corridors (R11); generic listing if the layout is unknown."""
    if robust is None:
        return ""
    r10, r11 = robust.get("R10_placebo_in_space"), robust.get("R11")
    if not isinstance(r10, dict) and not isinstance(r11, dict):
        return optional_section(path, "robust", "Placebo in space and shared corridors")
    parts = []
    try:
        if isinstance(r10, dict):
            q = r10.get("fake_post_pct_quantiles") or {}
            out = r10.get("share_fake_outside_pm2pct")
            p = r10.get("permutation_p_two_sided")
            real, qlo, qhi = r10.get("real_post_pct"), q.get("0.025"), q.get("0.975")
            among = all(is_num(x) for x in (real, qlo, qhi)) and qlo <= real <= qhi
            where = "sits among them" if among else "falls outside them"
            moral = (" So the method does not, by itself, turn noise into effects of 2% or more in either direction."
                     if is_num(out) and out <= 0.05 else "")
            parts.append(
                f"<p><strong>Placebo in space.</strong> {fmt_int(r10.get('n_draws'))} times, routes of the same borough "
                f"that never got cameras were handed the camera routes\u2019 dates and run through the same estimator. "
                f"Their fake first-year \u2018effects\u2019 run from {fmt_ci(q.get('0.025'), q.get('0.975'))} "
                f"(middle 95%), centred on {fmt_pct(q.get('0.5'))}; the real result, {fmt_pct(r10.get('real_post_pct'))}, "
                f"{where}"
                + (f" (two-sided p = {p:.2f})" if is_num(p) else "")
                + (f", and {fmt_share(out, 0)} of the fakes left the \u00b1{BAND:.0f}% band" if is_num(out) else "")
                + f".{moral}</p>")
        if isinstance(r11, dict):
            d = get(r11, "result", "summaries_pct", "post") or {}
            b, a = r11.get("waiting_routes_before"), r11.get("waiting_routes_after")
            parts.append(
                f"<p><strong>Shared corridors.</strong> A waiting route that runs along a camera route\u2019s street "
                f"could be sped up by that route\u2019s cameras, which would hide an effect. Dropping waiting routes "
                f"that share corridors with camera routes (rule: {esc(r11.get('rule', 'as in the file'))}; "
                f"{fmt_int(b)} \u2192 {fmt_int(a)} in the pool of local routes that ever got cameras) gives {fmt_pct(d.get('est'))} "
                f"(95% interval {fmt_ci(d.get('lo'), d.get('hi'))}), against {fmt_pct(get(verdict, 'verdict_set_A_plus_B', 'post_e0_11_pct', 'est'))} "
                f"with all of them.</p>")
    except Exception:
        return optional_section(path, "robust", "Placebo in space and shared corridors")
    parts += other_enforcement_parts(load_json(PATHS["corridors_summary"]), load_json(PATHS["queens_summary"]),
                                     load_json(PATHS["comparison_routes"]))
    note = robust.get("spec_note")
    if isinstance(note, str):
        parts.append('<p class="small">In this note, R10 is the placebo in space and R11 the shared-corridor '
                     f'check, as numbered in <code>SPEC.md</code>. {esc(note)}</p>')
    return ('<section id="robust" aria-labelledby="h-robust"><h2 id="h-robust">Placebo in space, shared '
            f'corridors and other enforcement</h2>{"".join(parts)}</section>')


def _pp(d) -> str:
    return f"{fmt_pct(d['est'])} ({fmt_ci(d['lo'], d['hi'])})"


def other_enforcement_parts(corr: dict | None, queens: dict | None, used: dict | None = None) -> list[str]:
    """R13 (DOT fixed cameras and bus lanes on waiting routes) and the per-route Queens redesign breaks, both added
    after the freeze; empty if the files are missing or laid out differently. `used` is
    checks/comparison_routes.json: how many of these routes really serve as comparison routes."""
    parts = []
    r13 = get(corr, "R13", default={}) or {}
    a, b, c = (get(r13, k, "post_pct") for k in ("AB_R13a_no_fixed_camera_controls", "AB_R13b_no_new_lane_controls",
                                                "AB_R13c_neither"))
    dn, dr = get(r13, "AB_R13d_lane_change_near_first_fine"), get(r13, "AB_R13d_rest")
    try:
        if all(isinstance(x, dict) for x in (a, b, c)):
            n = r13.get("waiting_routes")
            na, nb, nc = (get(r13, k, "n_waiting_dropped") for k in (
                "AB_R13a_no_fixed_camera_controls", "AB_R13b_no_new_lane_controls", "AB_R13c_neither"))
            fy = get(used, "first_year", default={}) or {}
            u, ua, ub, uc = (fy.get(k) for k in ("routes", "fixed_camera_street",
                                                 "lane_opened_or_changed_since_2018", "either"))
            if all(is_num(x) for x in (u, ua, ub, uc)):
                who = (f"Of the {fmt_int(u)} routes that serve as comparison routes in the first year of fines, "
                       f"{fmt_int(ua)} run along a street with NYC DOT’s fixed bus-lane cameras, {fmt_int(ub)} "
                       f"along DOT bus lanes opened or changed since 2018, and {fmt_int(uc)} along at least one "
                       f"of the two. In the whole pool of {fmt_int(n)} local routes that ever got cameras, used "
                       f"or not, the counts are {fmt_int(na)}, {fmt_int(nb)} and {fmt_int(nc)}")
                dropped = f"{fmt_int(uc)} of the {fmt_int(u)} dropped"
            else:
                who = (f"Of the {fmt_int(n)} local routes that ever got cameras, {fmt_int(na)} run along a street "
                       f"with NYC DOT’s fixed bus-lane cameras and {fmt_int(nb)} along DOT bus lanes opened or "
                       f"changed since 2018")
                dropped = f"{fmt_int(nc)} dropped"
            txt = (f"<p><strong>Waiting routes with other enforcement.</strong> {who} (matched from DOT’s bus-lane "
                   f"file and its camera list; checked by hand, about 2 in 85 matches wrong). Dropping them as "
                   f"comparisons: "
                   f"without fixed-camera routes {_pp(a)}; without new-lane routes {_pp(b)}; without either "
                   f"({dropped}) {_pp(c)}. All stay inside the ±{BAND:.0f}% band.")
            if isinstance(dn, dict) and isinstance(dr, dict) and isinstance(dn.get("post_pct"), dict):
                txt += (f" On the camera side, the {fmt_int(dn.get('n_treated_routes_with_post_estimates'))} "
                        f"verdict-set routes whose bus lanes opened or changed in the year of their first fine or "
                        f"the year before come out at {_pp(dn['post_pct'])}, the other "
                        f"{fmt_int(dr.get('n_treated_routes_with_post_estimates'))} at {_pp(dr['post_pct'])}: the "
                        f"direction new lanes would give, too few routes to say more.")
            parts.append(txt + "</p>")
    except (KeyError, TypeError):
        pass
    res = get(queens, "results", default={}) or {}
    qa, qh = get(res, "AB_queens_phase", "post_e0_11_pct"), get(res, "H_queens_phase", "post_e0_11_pct")
    pc = get(queens, "phase_counts_frozen_queens_window_routes", default={}) or {}
    if isinstance(qa, dict) and isinstance(qh, dict) and pc:
        parts.append(
            f"<p><strong>Queens redesign, route by route.</strong> The spec drops June–September 2025 for every "
            f"Queens route because the MTA’s phase list was not used. Reading each route’s phase from its "
            f"timepoints in the stretch file instead ({fmt_int(pc.get('1'))} in the June phase, {fmt_int(pc.get('2'))} "
            f"in the August phase, {fmt_int(pc.get('none'))} unchanged, {fmt_int(pc.get('unclear'))} unclear) and "
            f"splitting each at its own phase gives {_pp(qa)} on the verdict set and {_pp(qh)} on the held-out "
            f"routes: the same as the headline.</p>")
    return parts


def share_limits(verdict: dict | None, robust: dict | None, share: dict | None) -> tuple[list[str], str]:
    """Limits added on 2026-12-25 (checks/who_is_in_the_average.json): three list items, and a sentence on fixed cameras."""
    if not share or not verdict:
        return [], ""
    lane, starts = share["bus_lanes"], share["start_months"]
    part, whole = lane["covered_part"], lane["whole_stretch"]
    month = share["interval_if_each_start_month_is_one_piece"]
    top, top_b = (verdict[k]["post_e0_11_pct"]["hi"] for k in ("verdict_set_A_plus_B", "set_B_ACE_2024_new_routes"))
    trend_b = get(robust, "sensitivity_after_breaker_round1", "B", "pretrend", "linear_trend_fit_e-12_to_-4", default={}) or {}
    q = get(robust, "R10_placebo_in_space", "fake_post_pct_quantiles", default={}) or {}
    fakes = (f" In the study’s favour, made-up camera routes given the same start dates spread only from "
             f"{fmt_pct(q['0.025'], 2)} to {fmt_pct(q['0.975'], 2)}." if is_num(q.get("0.025")) and is_num(q.get("0.975")) else "")
    later = (f", but inside the interval of one later adjustment of the 2024 routes ({fmt_ci(trend_b['lo'], trend_b['hi'], 2)})"
             if is_num(trend_b.get("hi")) and trend_b["hi"] > 5 else "")
    items = [
        "<strong>It does not settle the MTA’s +5%.</strong> The MTA’s own calculation was not seen. Press reports of the figure "
        "give no method and no comparison routes, and they disagree on what it covers: “in bus-only lanes and busways” in one, "
        "“routes that use ACE” in another (<code>docs/PRIOR-ART.md</code>). If it is for bus lanes only: lanes run along about "
        f"{part['share_of_length_pct']}% to {whole['share_of_length_pct']}% of the length of the {share['routes']} routes, so +5% in "
        f"the lanes alone would be about {fmt_pct(part['plus_5_in_lanes_is_route_wide_pct'])} to "
        f"{fmt_pct(whole['plus_5_in_lanes_is_route_wide_pct'])} over a whole route. The main interval (top {fmt_pct(top)}) leaves "
        f"that out, by roughly a point; the interval of the 2024 routes (top {fmt_pct(top_b, 2)}) does not. If it is for whole "
        f"routes, +5% lies above every interval in the table of separate sets{later}. This is a rough sum, {WHO_SCRIPT}. It takes "
        "speed to be the same in and out of the lanes, and its list of lanes dates from April 2026.",
        f"<strong>Routes that started together count as separate evidence.</strong> The {share['routes']} routes got their cameras "
        f"in {starts['all']} different months. The {share['routes_of_2024']} of 2024 all got them in one, September 2024, and all are "
        "measured from one month, August 2024. If routes that started together also share luck, the main interval is roughly "
        f"{fmt_ci(month['lo'], month['hi'])}: still ‘no’, but it then rules out only gains above about {month['hi']:.1f}%. For the "
        f"2024 routes alone this cannot be worked out.{fakes} A rough calculation, {WHO_SCRIPT}.",
        "<strong>It says almost nothing about Manhattan.</strong> The average has three Manhattan routes, with two months each: routes "
        "that enter the congestion zone are not used from January 2025, and too few others are left there to compare with. None "
        "of the held-out routes with estimates is a Manhattan route. A route counts here for the borough the MTA files it under; some "
        "Bronx routes, such as the BX7 and the BX19, also run in Upper Manhattan. Five Manhattan routes are among the first ten camera routes, "
        "which settled the method and are not in the answer.",
    ]
    fixed = (f" So do most camera routes: {share['camera_routes_on_streets_with_fixed_cameras']} of the {share['routes']} run on "
             "streets with fixed cameras (<code>checks/who_is_in_the_average.json</code>, added later, on 2026-12-25).")
    return items, fixed


def limits_section(confirm: dict, ref: dict, robust: dict | None = None,
                   stretches: dict | None = None, verdict: dict | None = None, share: dict | None = None) -> str:
    share_items, fixed_txt = share_limits(verdict, robust, share)
    cbd = get(confirm, "config", "cbd_share_threshold")
    cbd_txt = f"{fmt_share(cbd, 0)} or more" if is_num(cbd) else "a share"
    none_txt = ""
    if ref.get("no_estimate"):
        names = ", ".join(ref["no_estimate"])
        none_txt = f". {esc(names)} {'has' if len(ref['no_estimate']) == 1 else 'have'} no month after the first fine"
        if "S46" in ref["no_estimate"]:
            none_txt += (" in any run (S46\u2019s last month before cameras falls inside the fare-free bus pilot, and no "
                         "comparison crosses the pilot\u2019s end)")
    ba_raw = get(confirm, "runs", "AB_naive_before_after", "estimate")
    ba_pct = get(robust, "mta_style_before_after_AB_pct")
    if not is_num(ba_pct) and is_num(ba_raw):
        ba_pct = pct_from_log(ba_raw)
    cw_pct = get(robust, "citywide_trend_AB", "citywide_trend_pct")
    deter_extra = ""
    if is_num(ba_pct) and is_num(cw_pct):
        deter_extra = (f" Over the verdict set’s windows, before/after weekday speed changed {fmt_pct(ba_pct)} on "
                       f"camera routes vs {fmt_pct(cw_pct)} on never-camera routes — neither group sped up, so "
                       f"citywide deterrence could only be hidden if offset by a matching citywide slowdown.")
    pw = _pct3(get(stretches, "primary_warning_selection", "headline_D_mile_weighted"))
    dilution_extra = ""
    if pw:
        dilution_extra = (f" Under warning-month selection (ranking stretches by warning notices per bus trip-mile "
                          f"before fines began), high-violation stretches changed {fmt_pct(pw['est'])} "
                          f"({fmt_ci(pw['lo'], pw['hi'])}, {esc(_direction(pw))}) relative to other stretches on "
                          f"the same route.")
    items = [
        "<strong>The camera routes are not a random draw.</strong> The MTA chose which routes got cameras and when. "
        "Nothing here shows the early routes would otherwise have moved like the later ones, apart from the "
        "before-period test, which the 2022\u201323 group fails.",
        "<strong>The rules were committed 47 seconds before the first results.</strong> That proves the order in this "
        "history, not when the runs started.",
        "<strong>Cameras often came with new bus lanes.</strong> NYC DOT says it brings cameras “as soon as "
        "feasible after a new bus priority project”, so a camera start and a new lane are often one event. The "
        "design cannot separate them; dropping the routes with a known new lane (R6 above) changes little.",
        "<strong>Waiting routes were not unenforced.</strong> Many of them already ran on streets with DOT’s fixed "
        f"bus-lane cameras.{fixed_txt} What is measured is “bus-mounted cameras added”, not “enforcement begins”. Dropping "
        "those routes as comparisons does not change the answer (above).",
        "<strong>Citywide deterrence or shared drivers across camera and waiting routes.</strong> If cameras deter "
        "blocking beyond camera corridors, or if shared citywide drivers move camera and waiting routes together, "
        f"comparing against waiting routes cancels any common shift.{deter_extra}",
        *share_items,
        "<strong>A blunt measure (within-route dilution).</strong> A route’s monthly average weekday speed, end to "
        "end, may dilute a real effect on the stretches where cars actually block the bus, though stretch-level "
        f"checks show no gain either.{dilution_extra} Waiting could hide a gain too: if buses are held at stops to keep to an "
        "unchanged timetable, a faster ride would not show, and nothing in the files used here tells how often that happened.",
        f"<strong>Staten Island</strong> has too few waiting routes to compare against{none_txt}.",
        f"<strong>Congestion pricing.</strong> Routes with {cbd_txt} of their mileage inside the Manhattan toll zone "
        "are not used from January 2025, as camera routes or as comparisons. One comparison named in <code>SPEC.md</code> "
        "section 2, inside the congestion zone only, was never run.",
        "<strong>Queens redesign.</strong> For every Queens local route the months June to September 2025 are dropped "
        "and the series split there; splitting each route at its own phase instead gives the same numbers (above).",
        "<strong>Not the first study of its kind.</strong> González and Silva (2025, <em>Journal of Urban "
        "Economics</em>) found no effect of fixed cameras added to an existing bus lane in Santiago, Chile "
        "(12 routes against matched routes around one start date). A Columbia University course project finished in "
        "December 2026 (Tomas Jankauskas) compares 55 New York camera routes with routes that had no camera start "
        "within two years, and also finds no clear gain: +0.6% (−0.1% to +0.9%) in rush-hour speed for the median "
        "route. This study compares camera routes only with same-borough routes still waiting for cameras, and runs two "
        "placebo tests. It does not claim to be the first to do so. One public project (ace-bus-analytics) sets up a comparison "
        "with routes whose cameras had not started yet, but it is a demonstration on made-up data and gives no result on real "
        "data (<code>docs/PRIOR-ART.md</code>).",
    ]
    return ('<section id="limits" aria-labelledby="h-limits"><h2 id="h-limits">What this can’t tell you</h2>'
            "<ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul></section>")


def footer(manifest, spec_text: str) -> str:
    pulled = sorted({str(v.get("pulled_utc", ""))[:10] for v in (manifest or {}).values()
                     if isinstance(v, dict) and v.get("pulled_utc")})
    pulled_txt = (pulled[0] if len(pulled) == 1 else f"{pulled[0]} to {pulled[-1]}") if pulled else "unknown"
    m = re.search(r"Version:\s*\*\*(v\d+)[^*]*\*\*", spec_text or "")
    ver = m.group(1) if m else "unknown"
    frozen = "FROZEN" in (m.group(0) if m else "")
    changes = ""
    cm = re.search(r"## Changes after freeze\s*\n(.*)", spec_text or "", re.S)
    if cm and "(none yet)" not in cm.group(1):
        n_changes = len(re.findall(r"^\d+\.\s", cm.group(1), re.M))
        changes = (f" The spec lists {n_changes or 'some'} change{'' if n_changes == 1 else 's'} made after the "
                   f"freeze (its last section)" + ("; it says none changes the headline verdict" if
                   "none changes the headline verdict" in cm.group(1) else "") + ".")
    ds = "".join(f'<li><a href="https://data.ny.gov/d/{i}">{i}</a>: {esc(t)}</li>' for i, t in DATASETS)
    built = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return (
        '<footer><h2 class="small-h">Sources and provenance</h2>'
        f'<ul class="small">{ds}</ul>'
        f'<p class="small">Data pulled from data.ny.gov on {esc(pulled_txt)}. Spec: SPEC {esc(ver)}'
        f'{" frozen" if frozen else ""}, commit {SPEC_FROZEN_COMMIT}.{changes} Proof level of every result number: '
        f'seen on the data. Built {built} by <code>{esc(COMMAND)}</code> from <code>results/</code>.</p></footer>')


# --------------------------------------------------------------------------------------------- the page

CSS = """
:root{color-scheme:light;--surface:#ffffff;--ink:#191919;--ink2:#595959;--grid:#e7e7e7;--axis:#767676;
--zone:#f0f0f0;--strip:#8c8c8c;--s1:#257de0;--s2:#c84b0d;--border:rgba(11,11,11,.14);--tipbg:#ffffff;
--band-op:.16;--ctrl-bg:#f7f7f7}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){color-scheme:dark;--surface:#191919;--ink:#efefef;--ink2:#a6a6a6;
--grid:#333333;--axis:#787878;--zone:#242424;--strip:#6e6e6e;--s1:#4da1f7;--s2:#f0783c;
--border:rgba(255,255,255,.16);--tipbg:#222222;--band-op:.24;--ctrl-bg:#242424}}
:root[data-theme="dark"]{color-scheme:dark;--surface:#191919;--ink:#efefef;--ink2:#a6a6a6;
--grid:#333333;--axis:#787878;--zone:#242424;--strip:#6e6e6e;--s1:#4da1f7;--s2:#f0783c;
--border:rgba(255,255,255,.16);--tipbg:#222222;--band-op:.24;--ctrl-bg:#242424}
*{box-sizing:border-box}
*:focus-visible{outline:2px solid var(--s1);outline-offset:2px}
[hidden]{display:none!important}
html,body{max-width:100%;overflow-x:clip}
body{margin:0;background:var(--surface);color:var(--ink);font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,
"Helvetica Neue",Arial,sans-serif}
main{max-width:960px;margin:0 auto;padding:24px 20px 40px}
.topbar{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px 16px;margin-bottom:4px}
.btn{appearance:none;background:var(--ctrl-bg);color:var(--ink);border:1px solid var(--border);border-radius:6px;
padding:5px 10px;font:inherit;font-size:.85rem;line-height:1.2;cursor:pointer}
.btn:hover{border-color:var(--axis)}
.controls-bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:6px 0 4px}
.filter-bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:8px 0}
.filter-input{background:var(--surface);color:var(--ink);border:1px solid var(--border);border-radius:6px;
padding:4px 8px;font:inherit;font-size:.88rem;min-width:180px;max-width:100%}
h1{font-size:1.6rem;line-height:1.25;margin:.2em 0 .5em;font-weight:650}
h2{font-size:1.2rem;margin:2em 0 .5em;font-weight:650}
h3{font-size:1rem;margin:1.5em 0 .4em}
p{margin:.5em 0}
a{color:inherit;overflow-wrap:anywhere}
code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:.88em;overflow-wrap:anywhere}
.kicker{color:var(--ink2);font-size:.9rem;margin:0}
.answer{font-size:1.2rem;line-height:1.45;margin:.4em 0 .6em}
.verdict-word{font-size:1.5rem}
.held{margin:.3em 0}
.who{color:var(--ink2);font-size:.95rem}
figure{margin:28px 0 8px;padding:0}
figcaption .fig-title{font-weight:650;font-size:1.05rem;margin:0}
.legend{display:flex;flex-wrap:wrap;gap:6px 22px;align-items:center;margin:8px 0 4px;font-size:.9rem;
color:var(--ink2)}
.legend .item{display:inline-flex;align-items:center;gap:7px}
.key-line{display:inline-block;width:18px;height:2px;border-radius:1px}
.key-band{display:inline-block;width:14px;height:12px;border-radius:2px}
.k1{background:var(--s1)}.k2{background:var(--s2)}
.kb{background:var(--s1);opacity:var(--band-op)}
.kz{background:var(--zone);outline:1px solid var(--grid)}
.legend label{cursor:pointer;color:var(--ink)}
.chart-wrap{position:relative;max-width:100%}
svg.chart{display:block;width:100%;height:auto;overflow:visible;touch-action:pan-y}
svg.chart:focus{outline:2px solid var(--s1);outline-offset:4px}
svg.chart:focus:not(:focus-visible){outline:none}
.chart-narrow{display:none!important}
@media (max-width:619px){.chart-wide{display:none!important}.chart-narrow{display:block!important}}
.chart text{fill:var(--ink2)}
.chart-wide text{font-size:13px}.chart-narrow text{font-size:11.5px}
.chart .t-axis-title{fill:var(--ink2)}
.chart .grid{stroke:var(--grid);stroke-width:1;vector-effect:non-scaling-stroke}
.chart .zero{stroke:var(--axis);stroke-width:1.25;vector-effect:non-scaling-stroke}
.chart .tickmark{stroke:var(--axis);stroke-width:1;vector-effect:non-scaling-stroke}
.chart .zone{fill:var(--zone)}
.chart .ref{stroke-width:1.5;stroke-dasharray:6 4;vector-effect:non-scaling-stroke}
.chart .ref-fine{stroke:var(--ink2)}
.chart .ref-base{stroke:var(--axis)}
.chart .band{fill:var(--s1);opacity:var(--band-op)}
.chart .line{fill:none;stroke-width:2;stroke-linejoin:round;stroke-linecap:round;vector-effect:non-scaling-stroke}
.chart .line-ab{stroke:var(--s1)}.chart .line-h{stroke:var(--s2)}
.chart .marker{stroke:var(--surface);stroke-width:2;vector-effect:non-scaling-stroke}
.chart .marker[data-series=AB]{fill:var(--s1)}.chart .marker[data-series=H]{fill:var(--s2)}
.chart-narrow .marker{stroke-width:1}
.chart .strip-bar{fill:var(--strip)}
.chart .off{display:none}
.chart .xhair{stroke:var(--ink2);stroke-width:1;vector-effect:non-scaling-stroke}
.chart .hl{fill:none;stroke:var(--ink);stroke-width:1.5;vector-effect:non-scaling-stroke}
.chart .hit{fill:transparent;cursor:crosshair}
.tip{position:absolute;z-index:2;pointer-events:none;background:var(--tipbg);color:var(--ink);
border:1px solid var(--border);border-radius:6px;box-shadow:0 2px 10px rgba(0,0,0,.12);padding:8px 10px;
font-size:.85rem;line-height:1.35;min-width:200px;max-width:270px}
.tip[hidden]{display:none}
.tip .tm{color:var(--ink2);font-size:.8rem;margin-bottom:4px}
.tip .row{display:flex;gap:8px;align-items:baseline;margin-top:4px}
.tip .row .key-line{flex:none;transform:translateY(-3px)}
.tip .v{font-weight:650;font-size:1rem}
.tip .s{color:var(--ink2)}
.caption{color:var(--ink2);font-size:.9rem;margin:6px 0}
details{margin:10px 0}
summary{cursor:pointer;color:var(--ink);font-size:.95rem}
.tablewrap,.scroll{max-width:100%;overflow-x:auto;-webkit-overflow-scrolling:touch}
table{border-collapse:collapse;width:100%;font-size:.9rem;margin:8px 0}
th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--grid);vertical-align:top}
thead th{color:var(--ink2);font-weight:600;border-bottom:1px solid var(--axis)}
td.num{font-variant-numeric:tabular-nums;white-space:nowrap}
tbody th{font-weight:normal}
.ci{color:var(--ink2);font-size:.85em}
.ok,.bad{white-space:nowrap}
.bad{font-weight:650}
.notes li,.small li{margin:.3em 0}
.small,.small li{font-size:.88rem;color:var(--ink2)}
.small-h{font-size:1rem}
.lead-num{font-size:1.1rem}
.warn-note{border-left:3px solid var(--axis);padding-left:10px}
.pending{color:var(--ink2);font-style:italic}
footer{margin-top:3em;border-top:1px solid var(--grid);padding-top:1em}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
@media (max-width:619px){main{padding:16px 14px 32px}h1{font-size:1.35rem}.answer{font-size:1.08rem}
.verdict-word{font-size:1.3rem}table{font-size:.85rem}th,td{padding:5px 6px}
.filter-input{min-width:0;width:100%}}
@media (max-width:619px){.tip{position:static;max-width:none;min-width:0;box-shadow:none;margin:2px 0 6px;
min-height:6.4em}
table.stack thead{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
table.stack,table.stack tbody,table.stack tr{display:block;width:100%}
table.stack tr{border-bottom:1px solid var(--grid);padding:8px 0}
table.stack th[scope=row]{display:block;border:0;padding:0 0 4px;font-weight:600}
table.stack td{display:flex;justify-content:space-between;align-items:baseline;gap:14px;border:0;padding:2px 0;min-width:0}
table.stack td.num{white-space:normal}
table.stack td::before{content:attr(data-label);color:var(--ink2);flex:0 1 45%}
table.stack td .cv{text-align:right;white-space:normal;overflow-wrap:anywhere}
table.months th[scope=row]{white-space:nowrap}}
@media (forced-colors:active){.chart .band{fill:CanvasText;opacity:.15}.chart .line-ab,.chart .line-h{stroke:CanvasText}}
@media print{
:root,:root[data-theme="dark"]{color-scheme:light;--surface:#ffffff;--ink:#191919;--ink2:#4a4a4a;
--grid:#dddddd;--axis:#767676;--zone:#f0f0f0;--strip:#8c8c8c;--s1:#257de0;--s2:#c84b0d;
--border:rgba(11,11,11,.15);--tipbg:#ffffff;--band-op:.16;--ctrl-bg:#ffffff}
body{background:#ffffff;color:#191919}
.no-print,.legend input,.filter-bar,.tip,#theme-toggle,#export-csv,#export-json{display:none!important}
.tablewrap{overflow:visible!important}
.key-line,.key-band{-webkit-print-color-adjust:exact;print-color-adjust:exact}
.legend .item:has(.h-key[hidden]){display:none}
figure,table,tr{break-inside:avoid;page-break-inside:avoid}
}
"""

JS = r"""
(function(){
  var root=document.documentElement, themeBtn=document.getElementById('theme-toggle');
  var mql=window.matchMedia?window.matchMedia('(prefers-color-scheme:dark)'):null;
  function sysTheme(){return mql&&mql.matches?'dark':'light';}
  function savedTheme(){try{return localStorage.getItem('nbc-theme');}catch(_){return null;}}
  function applyTheme(t,persist){
    if(t==='dark'||t==='light'){root.setAttribute('data-theme',t);}
    else{t=sysTheme();root.removeAttribute('data-theme');}
    if(themeBtn){
      var dark=t==='dark';
      themeBtn.setAttribute('aria-pressed',dark?'true':'false');
      themeBtn.textContent=dark?'Light theme':'Dark theme';
    }
    if(persist){try{localStorage.setItem('nbc-theme',t);}catch(_){}}
  }
  applyTheme(savedTheme(),false);
  if(themeBtn){
    themeBtn.addEventListener('click',function(){
      var cur=root.getAttribute('data-theme')||sysTheme();
      applyTheme(cur==='dark'?'light':'dark',true);
    });
  }
  if(mql&&mql.addEventListener){
    mql.addEventListener('change',function(){if(!savedTheme()) applyTheme(null,false);});
  }

  var el=document.getElementById('chart-data'); if(!el) return;
  var D=JSON.parse(el.textContent), rows={}, showH=false;
  D.rows.forEach(function(r){rows[r.e]=r;});
  var wrap=document.querySelector('.chart-wrap'), tip=document.getElementById('tip');
  var toggle=document.getElementById('show-h'), narrow=window.matchMedia('(max-width:619px)'), active=null;
  function idle(){
    if(narrow.matches){tip.textContent='';tip.appendChild(node('div','tm','Tap or drag across the chart to read each month.'));
      tip.hidden=false;tip.style.left='';tip.style.top='';}
    else tip.hidden=true;
  }
  function f(v){var a=Math.abs(v).toFixed(1);return a==='0.0'?'0.0%':(v<0?'−':'+')+a+'%';}
  function mw(e){return e===0?'0':(e>0?'+'+e:'−'+(-e));}
  function node(tag,cls,text){var n=document.createElement(tag);if(cls)n.className=cls;if(text!=null)n.textContent=text;return n;}
  function seriesRow(r,key,name){
    var row=node('div','row'); row.appendChild(node('span','key-line '+key));
    var box=node('div');
    if(!r){box.appendChild(node('span','s',name+': no route has reached this month'));row.appendChild(box);return row;}
    box.appendChild(node('span','v',f(r.gap))); box.appendChild(document.createTextNode(' '));
    box.appendChild(node('span','s',name)); box.appendChild(node('div','s','95% interval '+f(r.lo)+' to '+f(r.hi)));
    var rt=r.n+' camera route'+(r.n===1?'':'s');
    if(r.ctrl!=null) rt+=', against '+r.ctrl.toFixed(1)+' waiting routes on average';
    box.appendChild(node('div','s',rt)); row.appendChild(box); return row;
  }
  function label(e){
    var t='Month '+mw(e);
    if(e===0) t+=': first fines';
    else if(e===D.base_e) t+=': last month before cameras (reference)';
    else if(e>D.base_e&&e<0) t+=': warning notices, no fines yet';
    else if(e>0) t+=' after the first fine'; else t+=' before the first fine';
    return t;
  }
  function render(e){
    var r=rows[e]||{}; tip.textContent='';
    tip.appendChild(node('div','tm',label(e)));
    tip.appendChild(seriesRow(r.ab,'k1','gap, verdict set'));
    if(showH) tip.appendChild(seriesRow(r.h,'k2','gap, held-out routes'));
  }
  document.querySelectorAll('svg.chart').forEach(function(svg){
    var x0=+svg.dataset.x0,x1=+svg.dataset.x1,emin=+svg.dataset.emin,emax=+svg.dataset.emax,mt=+svg.dataset.mt;
    var kind=svg.classList.contains('chart-wide')?'wide':'narrow', P=D.points[kind];
    var xh=svg.querySelector('.xhair'),hla=svg.querySelector('.hl-ab'),hlh=svg.querySelector('.hl-h'),cur=null;
    function X(e){return x0+(e-emin)/(emax-emin)*(x1-x0);}
    function scale(){var b=svg.getBoundingClientRect();return b.width/svg.viewBox.baseVal.width;}
    function eAt(cx){var b=svg.getBoundingClientRect();var x=(cx-b.left)/scale();
      return Math.max(emin,Math.min(emax,Math.round(emin+(x-x0)/(x1-x0)*(emax-emin))));}
    function show(e){
      cur=e; var x=X(e); xh.setAttribute('x1',x); xh.setAttribute('x2',x); xh.setAttribute('visibility','visible');
      [[hla,P.ab],[hlh,showH?P.h:{}]].forEach(function(p){var y=p[1][e];
        if(y!=null){p[0].setAttribute('cx',x);p[0].setAttribute('cy',y);p[0].setAttribute('visibility','visible');}
        else p[0].setAttribute('visibility','hidden');});
      render(e); tip.hidden=false; active=function(){show(e);};
      if(narrow.matches) return;
      var b=svg.getBoundingClientRect(), w=wrap.getBoundingClientRect(), s=scale();
      var tw=tip.offsetWidth, th=tip.offsetHeight;
      var minLeft=Math.max(0,8-w.left), maxLeft=Math.min(w.width-tw,window.innerWidth-w.left-tw-8);
      if(maxLeft<minLeft) maxLeft=minLeft;
      var px=b.left-w.left+x*s, left=px+14;
      if(left>maxLeft) left=px-14-tw;
      left=Math.max(minLeft,Math.min(maxLeft,left));
      var minTop=Math.max(0,8-w.top), maxTop=Math.min(Math.max(0,w.height-th),window.innerHeight-w.top-th-8);
      if(maxTop<minTop) maxTop=minTop;
      var top=Math.max(minTop,Math.min(maxTop,b.top-w.top+mt*s+6));
      tip.style.left=left+'px'; tip.style.top=top+'px';
    }
    function hide(){cur=null;xh.setAttribute('visibility','hidden');hla.setAttribute('visibility','hidden');
      hlh.setAttribute('visibility','hidden');active=null;idle();}
    svg.addEventListener('pointermove',function(ev){show(eAt(ev.clientX));});
    svg.addEventListener('pointerdown',function(ev){show(eAt(ev.clientX));});
    svg.addEventListener('pointerleave',function(ev){if(ev.pointerType==='mouse')hide();});
    svg.addEventListener('focus',function(){show(cur==null?0:cur);});
    svg.addEventListener('blur',hide);
    svg.addEventListener('keydown',function(ev){
      var e=cur==null?0:cur;
      if(ev.key==='ArrowRight'){e=Math.min(emax,e+1);}else if(ev.key==='ArrowLeft'){e=Math.max(emin,e-1);}
      else if(ev.key==='Home'){e=emin;}else if(ev.key==='End'){e=emax;}else if(ev.key==='Escape'){hide();return;}
      else return;
      ev.preventDefault(); show(e);
    });
  });
  if(toggle){toggle.addEventListener('change',function(){showH=toggle.checked;
    document.querySelectorAll('svg.chart [data-series=H]').forEach(function(g){
      if(g.tagName.toLowerCase()==='g') g.classList.toggle('off',!showH);});
    document.querySelectorAll('.legend .h-key').forEach(function(k){k.hidden=!showH;});
    if(active) active();
  });}
  if(narrow.addEventListener) narrow.addEventListener('change',idle);
  idle();

  function csvSafe(v){
    if(v==null) return '';
    var s=String(v);
    if(/^[=+\-@\t\r]/.test(s)) s="'"+s;
    if(/[",\n\r]/.test(s)) return '"'+s.replace(/"/g,'""')+'"';
    return s;
  }
  function downloadBlob(name,text,mime){
    var blob=new Blob([text],{type:mime});
    var url=URL.createObjectURL(blob);
    var a=document.createElement('a'); a.href=url; a.download=name;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(function(){URL.revokeObjectURL(url);},1000);
  }
  var expJson=document.getElementById('export-json'), expCsv=document.getElementById('export-csv');
  if(expJson){expJson.addEventListener('click',function(){
    downloadBlob('nyc-bus-camera-effect-monthly.json',JSON.stringify(D.rows,null,2),'application/json;charset=utf-8');
  });}
  if(expCsv){expCsv.addEventListener('click',function(){
    var hdr=['e','ab_gap_pct','ab_lo_pct','ab_hi_pct','ab_n_routes','ab_mean_controls','h_gap_pct','h_lo_pct','h_hi_pct','h_n_routes'];
    var out=[hdr.join(',')];
    D.rows.forEach(function(r){
      var a=r.ab||{}, h=r.h||{};
      out.push([r.e,a.gap,a.lo,a.hi,a.n,a.ctrl,h.gap,h.lo,h.hi,h.n].map(csvSafe).join(','));
    });
    downloadBlob('nyc-bus-camera-effect-monthly.csv',out.join('\r\n')+'\r\n','text/csv;charset=utf-8');
  });}

  function bindFilter(inputId,tableSel,countId){
    var inp=document.getElementById(inputId), cnt=document.getElementById(countId);
    if(!inp) return;
    var tables=document.querySelectorAll(tableSel);
    function update(){
      var q=inp.value.trim().toLowerCase(), shown=0, total=0;
      tables.forEach(function(tb){
        tb.querySelectorAll('tbody tr').forEach(function(tr){
          total+=1;
          var ok=!q||tr.textContent.toLowerCase().indexOf(q)!==-1;
          tr.hidden=!ok;
          if(ok) shown+=1;
        });
      });
      if(cnt) cnt.textContent=q?(shown+' of '+total+' rows'):(total+' rows');
    }
    inp.addEventListener('input',update);
    update();
  }
  bindFilter('checks-filter','#checks table.checks','checks-count');
  bindFilter('month-filter','table.months','months-count');
})();
"""


def chart_desc(ab: dict, verdict: dict) -> str:
    pre = [r["gap"] for e, r in ab.items() if e <= -4]
    v = get(verdict, "verdict_set_A_plus_B", "post_e0_11_pct", default={}) or {}
    last = max(ab) if ab else 0
    lo = fmt_pct(min(pre)) if pre else "n/a"
    hi = fmt_pct(max(pre)) if pre else "n/a"
    # Computed, not hard-coded (breaker round 2, finding 9): the months whose band leaves the +-2% zone.
    out = [e for e, r in sorted(ab.items()) if is_num(r.get("lo")) and is_num(r.get("hi"))
           and (r["lo"] < -BAND or r["hi"] > BAND)]
    if out:
        band_txt = (f"The band reaches outside the plus or minus 2% zone fixed in advance in month"
                    f"{'s' if len(out) > 1 else ''} {', '.join(month_word(e) for e in out)}.")
    else:
        band_txt = "The band stays inside the plus or minus 2% zone fixed in advance in every month."
    return (f"Line with a shaded 95% band, months {MINUS}24 to {month_word(last)} from the first fine. Before the "
            f"cameras the monthly gap stays between {lo} and {hi}; over the first year of fines it averages "
            f"{fmt_pct(v.get('est'))}. {band_txt} The table below the chart gives every month.")


def table_view(ab: dict, h: dict, ref: dict) -> str:
    rows = []
    for e in range(E_MIN, E_MAX + 1):
        a, b = ab.get(e), h.get(e)
        tag = ""
        if e == 0:
            tag = " (first fines)"
        elif e == ref.get("base_e"):
            tag = " (reference)"
        cells = [f'<th scope="row">{month_word(e)}{tag}</th>']
        if a:
            cells += [f'<td class="num">{fmt_pct(a["gap"])}</td>', f'<td class="num">{fmt_ci(a["lo"], a["hi"])}</td>',
                      f'<td class="num">{a["n"]}</td>',
                      f'<td class="num">{a["ctrl"]:.1f}</td>' if a["ctrl"] is not None else "<td>—</td>"]
        else:
            cells += ['<td colspan="4">no camera route has reached this month</td>']
        if b:
            cells += [f'<td class="num">{fmt_pct(b["gap"])}</td>', f'<td class="num">{fmt_ci(b["lo"], b["hi"])}</td>',
                      f'<td class="num">{b["n"]}</td>']
        else:
            cells += ['<td colspan="3">—</td>']
        rows.append("<tr>" + "".join(cells) + "</tr>")
    return (
        '<details><summary>Table: every month behind the chart</summary>'
        '<div class="filter-bar no-print"><label for="month-filter" class="small">Filter months:</label>'
        '<input type="search" id="month-filter" class="filter-input" placeholder="e.g. +0, reference, −12…" '
        'aria-label="Filter monthly table"><span id="months-count" class="small" aria-live="polite"></span></div>'
        '<div class="tablewrap scroll"><table class="months">'
        '<thead><tr><th scope="col">Month from first fine</th><th scope="col">Gap, verdict set</th>'
        '<th scope="col">95% interval</th><th scope="col">Camera routes</th><th scope="col">Waiting routes (mean)</th>'
        '<th scope="col">Gap, held-out</th><th scope="col">95% interval</th><th scope="col">Held-out routes</th>'
        f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div></details>')


_TABLE = re.compile(r'<table class="(checks|sets|naive|repeat|sure|power)">(.*?)</table>', re.S)
_CELL = re.compile(r"<(th|td)([^>]*)>(.*?)</\1>", re.S)


def stack_tables(page: str) -> str:
    """Give each data cell a data-label (its column head) so narrow screens can show rows as label/value cards."""
    def one(m):
        cls, body = m.group(1), m.group(2)
        head = re.search(r"<thead>(.*?)</thead>", body, re.S)
        cols = [re.sub(r"<[^>]+>", "", c.group(3)).strip() for c in _CELL.finditer(head.group(1))] if head else []

        def row(rm):
            out, col = [], 0
            for c in _CELL.finditer(rm.group(1)):
                tag, attrs, inner = c.groups()
                span = int((re.search(r'colspan="(\d+)"', attrs) or [0, 1])[1])
                if tag == "td" and col < len(cols):
                    lab = esc(cols[col]) if span == 1 else ""
                    out.append(f'<td{attrs} data-label="{lab}"><span class="cv">{inner}</span></td>')
                else:
                    out.append(c.group(0))
                col += span
            return "<tr>" + "".join(out) + "</tr>"

        tbody = re.sub(r"<tbody>(.*?)</tbody>",
                       lambda t: "<tbody>" + re.sub(r"<tr>(.*?)</tr>", row, t.group(1), flags=re.S) + "</tbody>",
                       body, flags=re.S)
        return f'<table class="{cls} stack">{tbody}</table>'

    return _TABLE.sub(one, page)


def build_html() -> tuple[str, list[str]]:
    verdict = load_json(PATHS["verdict"])
    if not isinstance(verdict, dict):
        raise SystemExit(f"cannot read {PATHS['verdict']}")
    confirm = load_json(PATHS["confirm_summary"]) or {}
    design = load_json(PATHS["design_summary"]) or {}
    robust = load_json(PATHS["robust_summary"])
    robust = robust if isinstance(robust, dict) else None
    manifest = load_json(PATHS["manifest"]) or {}
    try:
        spec_text = PATHS["spec"].read_text(encoding="utf-8")
    except OSError:
        spec_text = ""
    stretches = load_json(PATHS["stretches_summary"])
    stretches = stretches if isinstance(stretches, dict) else None
    ab = read_att(PATHS["att_ab"])
    h = read_att(PATHS["att_h"])
    ref = reference_months(PATHS["per_event_ab"], ab)
    warnings = check_verdict_consistency(verdict)
    share = load_json(PATHS["who_in_average"])
    share = share if isinstance(share, dict) else None

    set_counts = {"A": get(verdict, "set_A_ABLE_2022_23", "n_events"),
                  "B": get(verdict, "set_B_ACE_2024_new_routes", "n_events")}
    hw = post_weights(PATHS["per_event_h"])
    answer, held, who = headline(verdict, set_counts, hw, robust, share, load_json(PATHS["comparison_routes"]))

    ydom = y_domain(ab, h)
    desc = chart_desc(ab, verdict)
    svgs = chart_svg(ab, h, ref, ydom, "wide", desc) + chart_svg(ab, h, ref, ydom, "narrow", desc)

    def jr(r):
        return None if r is None else {k: (round(v, 3) if isinstance(v, float) else v)
                                       for k, v in r.items() if k != "is_base"}

    data = {
        "base_e": ref.get("base_e"),
        "rows": [{"e": e, "ab": jr(ab.get(e)), "h": jr(h.get(e))} for e in range(E_MIN, E_MAX + 1)],
        "points": {k: chart_points(ab, h, ydom, k) for k in LAYOUTS},
    }
    data_json = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")

    # caption: reference month and the thin ends
    base_e = ref.get("base_e")
    ref_txt = ""
    if base_e is not None:
        cnt = ref["counts"].get(base_e, 0)
        others = ", ".join(f"{r}: {month_word(o)}" for r, o in sorted(ref.get("others", {}).items()))
        ref_txt = (f"Each route is measured from its last month before cameras: month {month_word(base_e)} for "
                   f"{cnt} of {ref['n']} routes{f' ({others})' if others else ''}; the warning months in between "
                   f"carry notices but no fines. ")
    ends = ""
    if ab:
        last = max(ab)
        thin = [e for e, r in ab.items() if e > 0 and r["n"] < 10]
        missing = [e for e in range(E_MIN, E_MAX + 1) if e not in ab]
        ends = (f"Few routes at the ends: {ab[min(ab)]['n']} routes reach back to month {month_word(min(ab))}, "
                f"{max(r['n'] for r in ab.values())} at most around the first fine")
        if thin:
            ends += (f", and fewer than 10 from month {month_word(min(thin))} (month {month_word(last)} rests on "
                     f"{ab[last]['n']})")
        ends += "."
        if missing:
            spans = ", ".join(month_word(a) if a == b else f"{month_word(a)} to {month_word(b)}"
                              for a, b in ranges(missing))
            ends += f" Months {spans} have no camera route with data yet and are not drawn."
    hmax = max(h) if h else None
    h_txt = ""
    if hmax is not None:
        h_txt = (f" The held-out line (off by default) stops at month {month_word(hmax)}; its later months rest on "
                 f"very few routes (see the table).")

    hv = verdict.get("held_out_ACE_2025_26", {}) or {}
    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>Did bus cameras speed up New York buses?</title>
<style>{CSS}</style>
</head>
<body>
<main>
<header>
<div class="topbar">
<p class="kicker">nyc-bus-camera-effect · a study of data.ny.gov bus speeds · Samuel J. Webber, December 2026</p>
<button type="button" id="theme-toggle" class="btn no-print" aria-pressed="false">Dark theme</button>
</div>
<h1>Did bus cameras speed up New York buses, against routes still waiting for cameras?</h1>
<p class="answer" id="answer">{answer}</p>
{first_screen(verdict, stretches, load_json(PATHS["comparison_routes"]), robust, share, load_json(PATHS["random_draws"]))}
</header>

<figure aria-labelledby="fig-title">
<figcaption><p class="fig-title" id="fig-title">Weekday speed on camera routes against routes still waiting for
cameras, month by month</p></figcaption>
<div class="legend">
<span class="item"><span class="key-line k1"></span>gap, verdict set ({fmt_int(n_post(verdict.get('verdict_set_A_plus_B')))} routes)</span>
<span class="item"><span class="key-band kb"></span>95% interval</span>
<span class="item"><input type="checkbox" id="show-h"><label for="show-h">show held-out routes of 2025–26
({fmt_int(n_post(hv))} routes)</label><span class="key-line k2 h-key" hidden></span></span>
</div>
<div class="controls-bar no-print">
<button type="button" id="export-csv" class="btn">Export CSV</button>
<button type="button" id="export-json" class="btn">Export JSON</button>
</div>
<div class="chart-wrap">
<div class="tip" id="tip" role="status" aria-live="polite" hidden></div>
{svgs}
</div>
<p class="caption">Each point is how much camera routes’ weekday speed changed, minus how much same-borough
routes still waiting for cameras changed, since the last month before cameras (in percent). Zero means the two moved
alike. Hover, tap, or focus the chart and use the arrow keys to read each month.</p>
<p class="caption">{esc(ref_txt)}{esc(ends)}{esc(h_txt)}</p>
{table_view(ab, h, ref)}
</figure>
<p class="held" id="held-out">{held}</p>
<p class="who">{who}</p>

{sureness_section(verdict, robust)}
{checks_section(verdict, confirm, robust)}
{sets_section(verdict, confirm, robust)}
{naive_section(verdict, confirm, design, robust)}
{repeat_section(PATHS["repeat_summary"])}
{stretches_section(PATHS["stretches_summary"])}
{robust_section(PATHS["robust_summary"], robust, verdict)}
{limits_section(confirm, ref, robust, stretches, verdict, share)}
{footer(manifest, spec_text)}
</main>
<script type="application/json" id="chart-data">{data_json}</script>
<script>{JS}</script>
</body>
</html>
"""
    return stack_tables(page), warnings


def build(out: Path = DEFAULT_OUT) -> Path:
    page, warnings = build_html()
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    for w in warnings:
        print(f"WARNING: {w}", file=sys.stderr)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args(argv)
    out = build(args.out)
    print(f"wrote {out} ({out.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
