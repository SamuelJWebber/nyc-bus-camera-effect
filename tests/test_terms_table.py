"""The "Data sources and terms" table: every row count it gives is the number of rows in the file it names."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
ROWS = {
    "data/speeds_route_month.csv.gz": 114_520, "data/hourly_route_month.csv.gz": 126_236,
    "data/route_cbd_share.csv": 336, "data/route_segments.csv.gz": 8_291,
    "data/external/queens_timepoint_pairs_2025.csv.gz": 11_565, "data/external/queens_timepoint_stops_2025.csv": 1_132,
    "results/stretches/per_stretch.csv": 318, "data/treatment.csv": 103, "data/violation_counts_route_month.csv": 29_644,
    "data/violations_route_daily_start.csv.gz": 135_142, "data/violation_days_first_last.csv": 210,
    "data/external/dot_bus_lanes.csv": 4_068, "data/external/route_corridor_flags.csv": 280,
    "results/corridors/segment_matches.csv": 2_965, "data/external/dates.csv": 87,
}


def _section() -> str:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    return text.split("## Data sources and terms")[1].split("\n## ")[0]


def test_row_counts_in_the_terms_table():
    sec = _section()
    for rel, n in ROWS.items():
        assert len(pd.read_csv(ROOT / rel, dtype=str)) == n, rel
        assert f"{n:,}" in sec, (rel, n)


def test_the_violation_tables_carry_no_vehicle_no_place_and_no_time_of_day():
    rels = [r for r in ROWS if r.startswith("data/violation")]
    assert len(rels) == 3
    for rel in rels:
        table = pd.read_csv(ROOT / rel, dtype=str)
        assert not any(table[c].str.contains(r"\d:\d\d", na=False).any() for c in table), rel
        cols = " ".join(table.columns).lower()
        assert not any(w in cols for w in ("vehicle", "plate", "latitude", "longitude", "stop")), (rel, cols)


def test_credit_and_licence_sentence():
    sec = _section()
    assert "MIT licence (`LICENSE`)" in sec and "CC BY 4.0 (`LICENSE-TEXT.md`)" in sec
    assert "Neither covers third-party data" in sec
    assert (ROOT / "LICENSE").read_text(encoding="utf-8").startswith("MIT License")
    assert "creativecommons.org/licenses/by/4.0/" in (ROOT / "LICENSE-TEXT.md").read_text(encoding="utf-8")
    assert "Metropolitan Transportation Authority, via data.ny.gov" in sec
    assert "NYC Department of Transportation" in sec and "via NYC Open Data" in sec
