"""Draw the README chart: speed change by month relative to the first fine, verdict set.

Reads results/confirm/att_AB_primary.csv (monthly estimates, log points, with 95% interval) and
results/verdict.json (first-year average and the route count). Hard-codes no result value.
Writes docs/img/event-study.png. Needs only matplotlib and the standard library.

    PYTHONUTF8=1 python tools/readme_chart.py
"""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ATT = ROOT / "results" / "confirm" / "att_AB_primary.csv"
VERDICT = ROOT / "results" / "verdict.json"
OUT = ROOT / "docs" / "img" / "event-study.png"
BAND = 2.0  # the "no" band of SPEC.md section 9, in percent (a rule, not a result)
POST = (0, 11)  # the headline window of SPEC.md section 9


def pct(x: float) -> float:
    """Log points -> percent change."""
    return 100.0 * (math.exp(x) - 1.0)


def signed(x: float, digits: int = 1) -> str:
    x = round(x, digits)
    if x == 0:
        return f"{0:.{digits}f}%"
    s = f"{x:+.{digits}f}"
    return s.replace("-", "−") + "%"


def main() -> None:
    rows = []
    with open(ATT, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["att"] == "" or int(r["n_events"]) == 0:
                continue
            rows.append((int(r["e"]), pct(float(r["att"])), pct(float(r["lo"])), pct(float(r["hi"])),
                         int(r["n_events"])))
    rows.sort()
    e = [r[0] for r in rows]
    est = [r[1] for r in rows]
    lo = [r[2] for r in rows]
    hi = [r[3] for r in rows]
    n = {r[0]: r[4] for r in rows}

    v = json.loads(VERDICT.read_text(encoding="utf-8"))["verdict_set_A_plus_B"]
    post = v["post_e0_11_pct"]
    n_routes = v["n_events_with_post_estimates"]

    blue, grey, ink = "#1f5fa8", "#6b6b6b", "#1a1a1a"
    fig, ax = plt.subplots(figsize=(10, 5.6), dpi=160)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    ax.axvspan(POST[0] - 0.5, POST[1] + 0.5, color="#f1ead9", zorder=0)
    ax.axhline(0, color=ink, lw=0.9, zorder=1)
    for y in (-BAND, BAND):
        ax.axhline(y, color=grey, lw=1.0, ls=(0, (5, 4)), zorder=1)
    ax.axvline(-0.5, color=ink, lw=0.9, ls=":", zorder=1)

    ax.fill_between(e, lo, hi, color=blue, alpha=0.18, lw=0, zorder=2, label="95% interval")
    ax.plot(e, est, color=blue, lw=2.0, marker="o", ms=3.6, zorder=3, label="Monthly estimate")

    ymax = 4.5
    ax.set_ylim(-ymax, ymax)
    ax.set_xlim(min(e) - 0.8, max(e) + 0.8)
    ax.set_xticks(list(range(-24, max(e) + 1, 6)))
    ax.set_yticks(range(-4, 5, 2))
    ax.set_yticklabels([signed(t, 0) if t else "0%" for t in range(-4, 5, 2)])
    ax.tick_params(labelsize=10.5, colors=ink)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)

    ax.set_xlabel("Months since the route's first fine (0 = month of the first fine)", fontsize=10.5, color=ink)
    ax.set_ylabel("Weekday bus speed against same-borough\nroutes still waiting for cameras (% change)",
                  fontsize=10.5, color=ink)

    ax.text(min(e) - 0.5, BAND + 0.12, f"+{BAND:.0f}%: the gain needed for “yes”",
            ha="left", va="bottom", fontsize=10.5, color=grey)
    ax.text(min(e) - 0.5, -BAND - 0.14,
            f"−{BAND:.0f}%: an interval inside ±{BAND:.0f}% reads “no”",
            ha="left", va="top", fontsize=10.5, color=grey)
    ax.text((POST[0] + POST[1]) / 2, ymax - 0.25,
            f"First year of fines: average {signed(post['est'])}\n"
            f"(95% interval {signed(post['lo'])} to {signed(post['hi'])})",
            ha="center", va="top", fontsize=10.5, color=ink, linespacing=1.35)
    ax.text(-1.0, -ymax + 0.25, "before the first fine", ha="right", va="bottom", fontsize=10.5, color=grey)
    ax.text(max(e) + 0.6, -ymax + 0.25,
            f"second year: {n[POST[1] + 1]} routes,\nfalling to {n[max(e)]}", ha="right", va="bottom",
            fontsize=10.5, color=grey)

    title = (f"Camera routes moved with waiting routes in the first year of fines "
             f"({signed(post['est'])}, {signed(post['lo'])} to {signed(post['hi'])})")
    fig.suptitle(title, x=0.012, y=0.985, ha="left", fontsize=13.5, fontweight="bold", color=ink)
    fig.text(0.012, 0.905,
             f"{n_routes} New York bus routes that got bus-mounted cameras in 2022–24, month by month, "
             f"against same-borough routes still waiting.",
             ha="left", va="top", fontsize=10.5, color=ink)
    ax.legend(loc="upper left", fontsize=10.5, frameon=False, ncol=2, bbox_to_anchor=(0.0, 1.02))
    fig.text(0.012, 0.012,
             f"Source: {ATT.relative_to(ROOT).as_posix()} (monthly estimates and intervals), "
             f"{VERDICT.relative_to(ROOT).as_posix()} (first-year average).\n"
             f"Routes in the estimate: {n[0]} at month 0, {n[POST[1]]} at month {POST[1]}.",
             ha="left", va="bottom", fontsize=10, color=grey)

    fig.subplots_adjust(left=0.105, right=0.985, top=0.84, bottom=0.185)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, dpi=160, facecolor="white", metadata={"Software": None})
    plt.close(fig)
    print(f"wrote {OUT.relative_to(ROOT).as_posix()} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
