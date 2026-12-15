"""DOT fixed-camera corridors and DOT bus lanes per route, and robustness R13 (ADDED AFTER THE FREEZE).

    PYTHONPATH=src python3 -m nbc.corridors           # flags + R13 runs -> data/external/route_corridor_flags.csv,
                                                       #   results/corridors/
    PYTHONPATH=src python3 -m nbc.corridors flags     # flags only, no estimation
    PYTHONPATH=src python3 -m nbc.corridors fetch     # pull NYC DOT ycrg-ses3 again (3 requests) -> dot_bus_lanes.csv

Why. The study's controls are routes "still waiting for bus-mounted cameras", but many waiting routes already ran on
corridors with NYC DOT fixed (stationary) bus-lane cameras, or got new or changed DOT bus lanes in the study window,
and DOT bundles new lanes with cameras on treated routes (docs/DATES.md section 6 and "What should change" item 5).
SPEC v1 does not list R13; everything here is an after-freeze robustness check and is reported, not used to choose.

Matching rule (a route "runs along" street S on one timepoint-to-timepoint segment A -> B of data/route_segments.csv.gz,
both source months 2023-10 and 2025-10, both directions)
  N (names)    S is one of the cross streets of BOTH timepoint names ("1 AV/E 14 ST" -> "1 AV/E 23 ST": 1 AV), after
               normalisation (`normalise_street`) in the route's borough. Touches the DOT lanes on S whose midpoint is
               within N_TOUCH_M (150 m) of the chord segment.
  G (geometry) only for segments with no N street and road distance <= G_MAX_SINUOSITY (1.25) x the straight chord:
               DOT lane segments lying along the chord (midpoint inside it, bearing within G_ANGLE_DEG = 30 deg of the
               chord's) compete for 25 m slices of the chord, each slice going to the nearest lane. A lane may compete
               if its midpoint is within G_PERP_M (120 m) of the chord line, or within a wider band (the sagitta of the
               segment's road length over its chord, at most 600 m) if its street is named at one end of the segment
               or DOT labels it with this route (sbs_route1-3). A street whose lanes win >= 300 m and (>= 20% of the
               chord or >= 500 m) is matched; it touches the lanes that won slices. G is needed because timepoints are
               sparse (BX12+ has one segment from Broadway/Isham St to Westchester Av/Bruckner Blvd).
  L (labels)   a lane DOT labels with the route (SBS routes only) and not touched yet is given to the route's nearest
               segment.
Lanes carry their own borough, so geometry also settles the borough (Q24 on Brooklyn's Broadway does not pick up
Queens Broadway lanes). Measured errors: results/corridors/README.md.
  fixed_camera_corridor            the route touches a DOT lane on a street of docs/DATES.md section 6's fixed-camera
                                   list for that lane's borough (primary; needs a lane, so it is the bus-lane part of S)
  fixed_camera_corridor_name_only  the route runs along (rule N only) a street on the list of the route's borough,
                                   whether or not a DOT lane is near (the loose reading; reported beside the primary)
  bus_lane_years                   every non-zero year1/year2/year3 of the lanes the route touches
"""
from __future__ import annotations

import json
import math
import re
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from nbc import study

LANES_CSV = study.DATA / "external" / "dot_bus_lanes.csv"
FLAGS_CSV = study.DATA / "external" / "route_corridor_flags.csv"
OUT = study.RESULTS / "corridors"
SODA = "https://data.cityofnewyork.us/resource/ycrg-ses3.json"
VIEW = "https://data.cityofnewyork.us/api/views/ycrg-ses3.json"
USER_AGENT = "nyc-bus-cameras-study"
MAX_REQUESTS = 5

# Matching parameters (set once, before any estimate was looked at; see results/corridors/README.md)
N_TOUCH_M = 150.0  # rule N: lane midpoint within this distance of the chord segment
G_PERP_M = 120.0  # rule G: lane midpoint within this distance of the chord line (widened for winding segments)
G_PERP_MAX_M = 600.0  # ... up to this
G_ANGLE_DEG = 30.0  # rule G: lane bearing within this angle of the chord bearing
G_BIN_M = 25.0  # rule G: chord slices
G_MIN_SHARE = 0.20  # rule G: a street's lanes win at least this share of the chord and G_MIN_M metres,
G_MIN_M = 300.0
G_MIN_LONG_M = 500.0  # ... or at least this many metres whatever the share (long chords)
G_MAX_SINUOSITY = 1.25  # rule G is not applied when road distance / chord length exceeds this (chord says nothing)
MILE = 1609.344
LANE_CHANGE_FROM = 2018  # R13b: lanes opened or changed in this year or later

# Hand check, 2026-12-15, made after the matching rule was fixed: (route, street) -> (verdict, note). Judged from the
# timepoint names, the matched lanes' positions, DOT's own SBS labels and knowledge of the routes, not from route maps
# (mta.info is off limits), so "correct" means "consistent with everything at hand". Two parts are checked: a random
# draw of HAND_RANDOM_N route-street matches (seed HAND_RANDOM_SEED) and every match that sets a flag for a waiting
# route. A match not listed here is written as "not checked".
HAND_RANDOM_SEED = 20261215
HAND_RANDOM_N = 15
_C = "correct"
HAND_CHECK = {
    # random draw
    ("Q52+", "WOODHAVEN BLVD"): (_C, "Woodhaven SBS corridor; DOT labels the lanes Q52"),
    ("B2", "FLATBUSH AV"): (_C, "both timepoints on Flatbush Av (Av S to Av U, toward Kings Plaza)"),
    ("Q2", "HILLSIDE AV"): (_C, "every timepoint pair on Hillside Av"),
    ("Q53+", "WOODHAVEN BLVD"): (_C, "Woodhaven SBS corridor"),
    ("Q114", "ARCHER AV"): (_C, "both timepoints on Archer Av (Guy R Brewer Blvd to 160 St)"),
    ("BX36", "181 ST"): (_C, "Washington Bridge and W 181 St to the GWB terminal; DATES.md lists BX36 for the busway"),
    ("Q20", "MAIN ST"): (_C, "every timepoint pair on Main St"),
    ("S48", "VICTORY BLVD"): (_C, "Forest Av/Victory Blvd to St George runs down Victory Blvd; lanes near St George"),
    ("M106", "5 AV"): (_C, "5 Av/E 106 St to 5 Av/98 St"),
    ("M15+", "2 AV"): (_C, "southbound on 2nd Ave"),
    ("Q17", "MAIN ST"): (_C, "a few blocks of Main St in Flushing; but the touched lanes run ~1.3 km further south "
                             "than the Q17 does before it turns onto Kissena Blvd (extent overstated)"),
    ("BX3", "UNIVERSITY AV"): (_C, "every timepoint pair on University Av"),
    ("S79+", "HYLAN BLVD"): (_C, "Hylan SBS corridor"),
    ("M5", "6 AV"): (_C, "northbound on 6th Ave in Midtown"),
    ("Q77", "HILLSIDE AV"): (_C, "timepoints on Hillside Av"),
    # every flag-setting match of a waiting route (those above are not repeated)
    ("B103", "FULTON ST"): ("wrong", "G rule; B103 reaches Cadman Plaza by Livingston St/Boerum Pl, not the Fulton "
                                     "Mall one block north (the only fixed-camera street of B103)"),
    ("B25", "FULTON ST"): (_C, "Fulton St route"),
    ("B26", "FULTON ST"): (_C, "Fulton St route"),
    ("B35", "CHURCH AV"): (_C, "Church Av route"),
    ("B38", "FULTON ST"): ("unsure", "G rule; downtown loop may use the Fulton Mall or Livingston St"),
    ("B41", "FLATBUSH AV"): (_C, "Flatbush Av route"),
    ("B41", "FULTON ST"): ("wrong", "G rule; B41 enters Downtown Brooklyn on Livingston St, not the Fulton Mall one "
                                    "block north (B41's only fixed-camera street)"),
    ("B41", "LIVINGSTON ST"): (_C, "Livingston St into Downtown Brooklyn"),
    ("B42", "ROCKAWAY PKWY"): (_C, "Rockaway Pkwy shuttle"),
    ("B44+", "BEDFORD AV"): (_C, "southbound on Bedford Av; DOT labels B44"),
    ("B44+", "NOSTRAND AV"): (_C, "Nostrand Av SBS"),
    ("B44+", "ROGERS AV"): (_C, "southbound on Rogers Av; DOT labels B44"),
    ("B46+", "UTICA AV"): (_C, "Utica Av SBS"),
    ("B6", "GLENWOOD RD"): (_C, "both timepoints on Glenwood Rd"),
    ("B62", "JAY ST"): ("unsure", "G rule, York St to Smith/Livingston St; Jay St busway plausible, not confirmed"),
    ("B82+", "KINGS HWY"): (_C, "Kings Hwy SBS; DOT labels B82"),
    ("B82+", "PENNSYLVANIA AV"): (_C, "DOT labels B82"),
    ("B82+", "ROCKAWAY PKWY"): (_C, "DOT labels B82"),
    ("B9", "FLATBUSH AV"): (_C, "Flatbush Av/Av P to Kings Plaza"),
    ("BX11", "WASHINGTON BR"): (_C, "crosses the Washington Bridge to the GWB terminal"),
    ("BX12+", "207 ST"): (_C, "Inwood terminal on W 207 St; DOT labels BX12"),
    ("BX12+", "FORDHAM RD"): (_C, "Fordham Rd SBS; DOT labels BX12"),
    ("BX12+", "PELHAM PKWY"): (_C, "Bx12 SBS continues on Pelham Pkwy (2023 lanes, not labelled by DOT)"),
    ("BX19", "149 ST"): (_C, "145 St Bridge to E 149 St"),
    ("BX22", "FORDHAM RD"): (_C, "Pelham Pkwy to Fordham Rd at 3 Av"),
    ("BX28", "GUN HILL RD"): (_C, "Gun Hill Rd route"),
    ("BX3", "UNIVERSITY AV"): (_C, "University Av route"),
    ("BX35", "EDWARD L GRANT HWY"): (_C, "167 St/Edward L Grant Hwy route"),
    ("BX35", "WASHINGTON BR"): (_C, "crosses the Washington Bridge"),
    ("BX36", "WHITE PLAINS RD"): ("unsure", "G rule near Westchester Av; plausible, not confirmed"),
    ("BX38", "GUN HILL RD"): (_C, "Gun Hill Rd route"),
    ("BX41+", "WEBSTER AV"): (_C, "Webster Av SBS"),
    ("BX5", "STORY AV"): (_C, "Story Av route"),
    ("BX6+", "161 ST"): (_C, "161 St SBS; DOT labels BX6"),
    ("BX6+", "163 ST"): (_C, "DOT labels BX6"),
    ("BX9", "FORDHAM RD"): (_C, "Southern Blvd to Fordham Rd"),
    ("M101", "125 ST"): (_C, "125 St crosstown leg"),
    ("M101", "3 AV"): (_C, "3rd Ave"),
    ("M101", "LEXINGTON AV"): (_C, "Lexington Ave"),
    ("M14+", "14 ST"): (_C, "14th St"),
    ("M14+", "ALLEN ST"): (_C, "DOT labels these lanes M14 (not checked further)"),
    ("M15+", "1 AV"): (_C, "northbound on 1st Ave"),
    ("M15+", "ALLEN ST"): (_C, "Allen St south of Houston St"),
    ("M2", "5 AV"): (_C, "southbound 5th Ave"),
    ("M2", "MADISON AV"): (_C, "northbound Madison Ave"),
    ("M23+", "23 ST"): (_C, "23rd St SBS"),
    ("M34+", "34 ST"): (_C, "34th St SBS"),
    ("M4", "5 AV"): (_C, "southbound 5th Ave"),
    ("M4", "MADISON AV"): (_C, "northbound Madison Ave"),
    ("M42", "42 ST"): (_C, "42nd St crosstown"),
    ("M60+", "125 ST"): (_C, "125th St; DOT labels M60 (rule L)"),
    ("M86+", "5 AV"): ("unsure", "DOT labels a 5th Ave lane M86, but the M86 crosses 5th Ave rather than running on it"),
    ("M86+", "86 ST"): (_C, "86th St SBS"),
    ("M96", "96 ST"): (_C, "96th St crosstown"),
    ("Q17", "HILLSIDE AV"): (_C, "both timepoints on Hillside Av"),
    ("Q25", "MAIN ST"): (_C, "Kissena Blvd into Main St in Flushing; extent overstated like Q17"),
    ("Q27", "MAIN ST"): (_C, "both timepoints on Main St"),
    ("Q43", "HILLSIDE AV"): (_C, "Hillside Av route"),
    ("Q43", "JAMAICA AV"): ("unsure", "G rule near Jamaica Center; Archer Av or Jamaica Av"),
    ("Q44+", "ARCHER AV"): (_C, "DOT labels Q44"),
    ("Q44+", "HILLSIDE AV"): (_C, "DOT labels Q44"),
    ("Q44+", "JAMAICA AV"): (_C, "DOT labels Q44"),
    ("Q44+", "MAIN ST"): (_C, "Main St SBS and busway"),
    ("Q44+", "SUTPHIN BLVD"): (_C, "DOT labels Q44"),
    ("Q5", "MERRICK BLVD"): (_C, "Merrick Blvd route"),
    ("Q53+", "BROADWAY"): (_C, "Broadway to Woodside"),
    ("Q53+", "CONNECTOR"): (_C, "DOT labels Q53"),
    ("Q53+", "CROSS BAY BLVD"): (_C, "Cross Bay Blvd to the Rockaways"),
    ("Q53+", "HOFFMAN DR"): (_C, "DOT labels Q53"),
    ("Q53+", "QUEENS BLVD"): (_C, "DOT labels Q53"),
    ("Q53+", "ROCKAWAY BEACH BLVD"): (_C, "DOT labels Q53"),
    ("Q53+", "WOODHAVEN BLVD"): (_C, "Woodhaven SBS corridor"),
    ("Q54", "JAMAICA AV"): (_C, "Jamaica Av route"),
    ("Q58", "FRESH POND RD"): (_C, "Fresh Pond Rd"),
    ("Q6", "JAMAICA AV"): (_C, "Jamaica Center; DATES.md lists Q6 for the Jamaica Av busway"),
    ("Q6", "SUTPHIN BLVD"): (_C, "Sutphin Blvd route"),
    ("Q60", "QUEENS BLVD"): (_C, "Queens Blvd route"),
    ("Q63", "NORTHERN BLVD"): (_C, "both timepoints on Northern Blvd"),
    ("Q66", "NORTHERN BLVD"): (_C, "Northern Blvd route"),
    ("Q69", "21 ST"): (_C, "21st St route (DATES.md: 21st St lanes for Q69)"),
    ("Q8", "JAMAICA AV"): (_C, "Jamaica Center; DATES.md lists Q8 for the Jamaica Av busway"),
}
HAND_WRONG = {k for k, v in HAND_CHECK.items() if v[0] == "wrong"}
FEET = 0.3048

BOROUGHS = ("Manhattan", "Bronx", "Brooklyn", "Queens", "Staten Island")
DOT_BORO = {"MAN": "Manhattan", "MN": "Manhattan", "BX": "Bronx", "BK": "Brooklyn", "QNS": "Queens",
            "SI": "Staten Island", "BX, MN": "Bronx"}  # BX, MN = Washington Bridge; E/W are stripped in both

# docs/DATES.md section 6 (DOT 2024 camera report): fixed bus-lane camera corridors through 2023, as written there.
FIXED_CAMERA_CORRIDORS = {
    "Brooklyn": ["Bedford Ave", "Church Ave", "Flatlands Ave", "Fulton St", "Glenwood Rd", "Jay St", "Kings Highway",
                 "Nostrand Ave", "Pennsylvania Ave", "Rockaway Pkwy", "Rogers Ave", "Smith St", "Utica Ave"],
    "Manhattan": ["181st St", "125th St", "14th St", "1st Ave", "207th St", "23rd St", "2nd Ave", "34th St", "3rd Ave",
                  "42nd St", "5th Ave", "86th St", "Allen St", "Broadway", "Lexington Ave", "Madison Ave"],
    "Queens": ["Archer Ave", "Beach 59th St", "Broadway", "Cross Bay Blvd", "Fresh Pond Rd", "Hillside Ave",
               "Hoffman Dr", "Jamaica Ave", "Main St", "Merrick Blvd", "Queens Blvd", "Rockaway Beach Blvd",
               "Sutphin Blvd", "Woodhaven Blvd"],
    "Bronx": ["149th St", "Bronx River Ave", "E 161st St", "E 163rd St", "Fordham Rd", "Webster Ave"],
    "Staten Island": ["Hylan Blvd"],
}
# Expansion announced 2020-08-07 (Streetsblog, docs/DATES.md section 6): corridors whose fixed cameras are newer.
EXPANSION_2020 = {
    "Manhattan": ["Lexington Ave", "5th Ave", "3rd Ave", "Madison Ave", "42nd St"],
    "Queens": ["Rockaway Beach Blvd", "Broadway"],
    "Brooklyn": ["Rockaway Pkwy", "Fulton St"],
}
# The speed file has BX18 as well as BX18A and BX18B: BX18 gets the segments of both branches.
SEGMENT_ALIASES = {"BX18A": "BX18", "BX18B": "BX18"}

# ------------------------------------------------------------------------------------------------ normalisation

SUFFIX = {
    "AV": "AV", "AVE": "AV", "AVENUE": "AV", "AVE.": "AV",
    "ST": "ST", "STREET": "ST", "STR": "ST",
    "BLVD": "BLVD", "BL": "BLVD", "BOULEVARD": "BLVD", "BLV": "BLVD",
    "RD": "RD", "ROAD": "RD",
    "PKWY": "PKWY", "PKY": "PKWY", "PY": "PKWY", "PARKWAY": "PKWY",
    "HWY": "HWY", "HY": "HWY", "HIGHWAY": "HWY",
    "EXPWY": "EXPY", "EXPY": "EXPY", "EXP": "EXPY", "EP": "EXPY", "EXPRESSWAY": "EXPY",
    "TPKE": "TPKE", "TPK": "TPKE", "TURNPIKE": "TPKE",
    "PL": "PL", "PLACE": "PL",
    "DR": "DR", "DRIVE": "DR",
    "LN": "LN", "LA": "LN", "LANE": "LN",
    "PLZ": "PLZ", "PLAZA": "PLZ", "PZ": "PLZ",
    "SQ": "SQ", "SQUARE": "SQ",
    "CT": "CT", "COURT": "CT",
    "TER": "TER", "TERR": "TER", "TERRACE": "TER",
    "CIR": "CIR", "CIRCLE": "CIR",
    "BR": "BR", "BRIDGE": "BR",
}
DIRS = {"E": "E", "EAST": "E", "W": "W", "WEST": "W", "N": "N", "NORTH": "N", "S": "S", "SOUTH": "S"}
ORDINAL_WORDS = {"FIRST": "1", "SECOND": "2", "THIRD": "3", "FOURTH": "4", "FIFTH": "5", "SIXTH": "6",
                 "SEVENTH": "7", "EIGHTH": "8", "NINTH": "9", "TENTH": "10", "ELEVENTH": "11", "TWELFTH": "12"}
# Same street, two names (Manhattan only; Brooklyn's Malcolm X Blvd is a different street).
ALIASES = {("Manhattan", "AV OF THE AMERICAS"): "6 AV", ("Manhattan", "MALCOLM X BLVD"): "LENOX AV"}
# In Manhattan and the Bronx "E 14 ST" and "W 14 ST" are one street split at Fifth Ave / Jerome Ave, so the E/W prefix is
# dropped there; except where E and W name different streets.
EW_SAME_STREET = ("Manhattan", "Bronx")
EW_DISTINCT = {"BROADWAY", "END AV"}  # East/West Broadway, East/West End Ave (Manhattan)


def normalise_street(raw: str, borough: str | None = None) -> str:
    """One street name -> a key. 'EAST 14 STREET' and 'E 14 ST' -> '14 ST' in Manhattan; 'First Avenue' -> '1 AV';
    'NOSTRAND AVENUE' -> 'NOSTRAND AV'; 'Kings Highway' -> 'KINGS HWY'; 'AVENUE X' -> 'AV X'."""
    s = str(raw).upper()
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"#\s*\d+", " ", s)
    s = re.sub(r"[.,']", " ", s)
    s = s.replace("-", " ")
    t = s.split()
    if not t:
        return ""
    t = [re.sub(r"^(\d+)(ST|ND|RD|TH)$", r"\1", x) for x in t]
    t = [ORDINAL_WORDS.get(x, x) if i < len(t) - 1 else x for i, x in enumerate(t)]
    out = []
    i = 0
    while i < len(t):
        if t[i] == "MC" and i + 1 < len(t):  # MC DONALD -> MCDONALD
            out.append("MC" + t[i + 1])
            i += 2
            continue
        j = i
        while j < len(t) and len(t[j]) == 1 and t[j].isalpha():
            j += 1
        if j - i >= 2:  # F D R -> FDR, J C PENNY -> JC PENNY
            out.append("".join(t[i:j]))
            i = j
            continue
        out.append(t[i])
        i += 1
    t = out
    if t[-1] in ("EXTENSION", "EXT") and len(t) >= 3:  # FLATBUSH AVENUE EXTENSION -> FLATBUSH AV EXT
        t = t[:-2] + [SUFFIX.get(t[-2], t[-2]), "EXT"]
    if t[0] in ("AVENUE", "AVE", "AV") and len(t) >= 2:  # Avenue X, Avenue of the Americas
        t[0] = "AV"
    elif t[0] == "ST" and len(t) >= 3:
        t[0] = "SAINT"
    elif t[0] == "FT" and len(t) >= 2:
        t[0] = "FORT"
    elif t[0] == "B" and len(t) >= 2 and t[1].isdigit():  # B 104 ST -> BEACH 104 ST (Rockaways)
        t[0] = "BEACH"
    if len(t) >= 3 and t[-1] in DIRS and t[-2] in SUFFIX:  # PELHAM PKWY S, HOYT AVENUE NORTH: side roads of
        t = t[:-1]  # one corridor; timepoint names mostly leave the side out
    if len(t) >= 2 and t[-1] in SUFFIX and t[0] != "AV":
        t[-1] = SUFFIX[t[-1]]
    if len(t) >= 2 and t[0] in DIRS:
        rest_is_suffix_only = len(t) == 2 and t[1] in SUFFIX.values()
        if not rest_is_suffix_only:  # SOUTH ST stays SOUTH ST
            t[0] = DIRS[t[0]]
    key = " ".join(t)
    if borough in EW_SAME_STREET and len(t) >= 2 and t[0] in ("E", "W"):
        core = " ".join(t[1:])
        if core not in EW_DISTINCT:
            key = core
    return ALIASES.get((borough, key), key)


def stop_streets(name: str, borough: str | None = None) -> set[str]:
    """Cross streets of a timepoint name: '1 AV/E 14 ST' -> {'1 AV', '14 ST'} (Manhattan)."""
    if not isinstance(name, str) or not name.strip():
        return set()
    parts = re.split(r"[/\\&]", name)
    keys = {normalise_street(p, borough) for p in parts}
    return {k for k in keys if k}


def corridor_keys(lists: dict) -> dict[str, set[str]]:
    return {b: {normalise_street(x, b) for x in names} for b, names in lists.items()}


FIXED_KEYS = corridor_keys(FIXED_CAMERA_CORRIDORS)
EXPANSION_KEYS = corridor_keys(EXPANSION_2020)

# ------------------------------------------------------------------------------------------------ geometry

LAT0, LON0 = 40.70, -73.95
KX = 111_320.0 * math.cos(math.radians(LAT0))
KY = 110_574.0


def to_xy(lat, lon):
    return (np.asarray(lon, float) - LON0) * KX, (np.asarray(lat, float) - LAT0) * KY


def line_summary(coords: list) -> dict:
    """[[lon, lat], ...] -> midpoint along the line, axial bearing (0-180, east = 0, north = 90) and length in metres."""
    c = np.asarray(coords, float)
    x, y = to_xy(c[:, 1], c[:, 0])
    seg = np.hypot(np.diff(x), np.diff(y))
    L = float(seg.sum())
    if L == 0 or len(c) < 2:
        return dict(mid_lat=float(c[0, 1]), mid_lon=float(c[0, 0]), bearing_deg=np.nan, length_m=0.0)
    cum = np.concatenate([[0], np.cumsum(seg)])
    j = int(np.searchsorted(cum, L / 2) - 1)
    j = min(max(j, 0), len(seg) - 1)
    f = (L / 2 - cum[j]) / seg[j] if seg[j] > 0 else 0.0
    lat = c[j, 1] + f * (c[j + 1, 1] - c[j, 1])
    lon = c[j, 0] + f * (c[j + 1, 0] - c[j, 0])
    bearing = math.degrees(math.atan2(y[-1] - y[0], x[-1] - x[0])) % 180.0
    return dict(mid_lat=round(float(lat), 6), mid_lon=round(float(lon), 6), bearing_deg=round(bearing, 1),
                length_m=round(L, 1))


def chord_relation(ax, ay, bx, by, px, py):
    """Lane midpoints P vs chord A->B: projection t (0 at A, 1 at B), distance to the line, distance to the segment."""
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    if L2 == 0:
        d = np.hypot(px - ax, py - ay)
        return np.zeros_like(d), d, d
    t = ((px - ax) * dx + (py - ay) * dy) / L2
    perp = np.abs((px - ax) * dy - (py - ay) * dx) / math.sqrt(L2)
    tc = np.clip(t, 0, 1)
    dseg = np.hypot(px - (ax + tc * dx), py - (ay + tc * dy))
    return t, perp, dseg


def g_band(chord_m: float, road_m: float) -> float:
    """Rule G's band around the chord: G_PERP_M, widened for winding segments to the sagitta of a circular arc of
    the segment's road length over its chord, sqrt(3 L (s - L) / 8), capped at G_PERP_MAX_M."""
    extra = max(road_m - chord_m, 0.0)
    return float(min(max(G_PERP_M, math.sqrt(3.0 * chord_m * extra / 8.0)), G_PERP_MAX_M))


def g_assign(idx, pos, half, perp, keys, L):
    """Rule G: cut the chord into G_BIN_M slices; each slice goes to the nearest (smallest distance to the chord)
    candidate lane covering it, so parallel streets compete instead of all matching. A street is matched if its
    slices cover >= G_MIN_M metres and (>= G_MIN_SHARE of the chord or >= G_MIN_LONG_M metres); its lanes are
    those that won a slice.
    Yields (street key, lane row indices, share)."""
    nb = max(int(math.ceil(L / G_BIN_M)), 1)
    centres = (np.arange(nb) + 0.5) * (L / nb)
    cov = (np.abs(centres[None, :] - pos[:, None]) <= np.maximum(half, G_BIN_M / 2)[:, None])  # (lanes, bins)
    d = np.where(cov, perp[:, None], np.inf)
    win = np.argmin(d, axis=0)
    has = np.isfinite(d.min(axis=0))
    for k in sorted(set(keys)):
        lane_mask = keys == k
        bins_k = has & lane_mask[win]
        share = bins_k.sum() / nb
        covered = share * L
        if covered >= G_MIN_M and (share >= G_MIN_SHARE or covered >= G_MIN_LONG_M):
            won = sorted({int(idx[w]) for w in win[bins_k]})
            yield k, won, float(share)


def interval_cover(lo: np.ndarray, hi: np.ndarray, L: float) -> float:
    """Length of the union of [lo, hi] intervals clipped to [0, L]."""
    if len(lo) == 0:
        return 0.0
    lo, hi = np.clip(lo, 0, L), np.clip(hi, 0, L)
    order = np.argsort(lo)
    tot, cur_lo, cur_hi = 0.0, lo[order[0]], hi[order[0]]
    for a, b in zip(lo[order[1:]], hi[order[1:]]):
        if a > cur_hi:
            tot += cur_hi - cur_lo
            cur_lo, cur_hi = a, b
        else:
            cur_hi = max(cur_hi, b)
    return float(tot + cur_hi - cur_lo)


# ------------------------------------------------------------------------------------------------ DOT lanes

LANE_COLS = ["segmentid", "street", "boro", "facility", "direction", "bltrafdir", "rw_type", "hours", "days",
             "days_code", "lane_width", "lane_type1", "lane_type", "lane_type2", "lane_color", "sbs_route1",
             "sbs_route2", "sbs_route3", "open_dates", "year1", "year2", "year3", "chron_id_1", "last_updat",
             "mid_block", "shape_leng"]


def lanes_from_records(records: list[dict]) -> pd.DataFrame:
    """SODA rows of ycrg-ses3 -> one compact row per lane segment; geometry reduced to midpoint, bearing, length."""
    rows = []
    for i, r in enumerate(records):
        row = {c: r.get(c) for c in LANE_COLS}
        g = r.get("the_geom") or {}
        coords = [pt for part in g.get("coordinates", []) for pt in part]
        row.update(line_summary(coords) if coords else dict(mid_lat=np.nan, mid_lon=np.nan, bearing_deg=np.nan,
                                                             length_m=np.nan))
        row["row"] = i
        rows.append(row)
    df = pd.DataFrame(rows)
    for c in ("year1", "year2", "year3"):
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0).astype(int)
    df["shape_leng"] = pd.to_numeric(df["shape_leng"], errors="coerce").round(1)
    df["days_code"] = pd.to_numeric(df["days_code"], errors="coerce")
    return df[["row"] + LANE_COLS + ["mid_lat", "mid_lon", "bearing_deg", "length_m"]]


def fetch(out: Path = LANES_CSV, raw_dir: Path | None = None) -> pd.DataFrame:
    """Pull ycrg-ses3 in three requests (count, metadata, all rows). Stops on 429/403. Not run by main()."""
    import requests

    n_req = 0

    def get(url, params=None):
        nonlocal n_req
        if n_req >= MAX_REQUESTS:
            raise RuntimeError("request budget for data.cityofnewyork.us used up")
        n_req += 1
        r = requests.get(url, params=params, headers={"User-Agent": USER_AGENT}, timeout=180)
        if r.status_code in (429, 403):
            raise RuntimeError(f"data.cityofnewyork.us answered {r.status_code}: stop using the source today")
        r.raise_for_status()
        time.sleep(0.5)
        return r.json()

    n = int(get(SODA, {"$select": "count(*)"})[0]["count"])
    meta = get(VIEW)
    recs = get(SODA, {"$limit": str(n + 1000), "$order": ":id"})
    if len(recs) != n:
        raise RuntimeError(f"expected {n} rows, got {len(recs)}")
    if raw_dir is not None:
        raw_dir.mkdir(parents=True, exist_ok=True)
        (raw_dir / "ycrg-ses3.json").write_text(json.dumps(recs), encoding="utf-8")
        (raw_dir / "ycrg-ses3_meta.json").write_text(json.dumps(meta), encoding="utf-8")
    df = lanes_from_records(recs)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False, lineterminator="\n")
    return df


def load_lanes(path: Path = LANES_CSV) -> pd.DataFrame:
    ln = pd.read_csv(path, dtype={"segmentid": str, "sbs_route1": str, "sbs_route2": str, "sbs_route3": str})
    ln["borough"] = ln["boro"].map(DOT_BORO)
    ln["key"] = [normalise_street(s, b) for s, b in zip(ln["street"], ln["borough"])]
    ln["x"], ln["y"] = to_xy(ln["mid_lat"], ln["mid_lon"])
    ln["fixed_camera_street"] = [k in FIXED_KEYS.get(b, set()) for k, b in zip(ln["key"], ln["borough"])]
    ln["expansion_2020_street"] = [k in EXPANSION_KEYS.get(b, set()) for k, b in zip(ln["key"], ln["borough"])]
    return ln


# ------------------------------------------------------------------------------------------------ routes

def load_segments(path: Path | None = None) -> pd.DataFrame:
    seg = pd.read_csv(path or study.DATA / "route_segments.csv.gz",
                      dtype={"route_id": str, "timepoint_stop_id": str, "next_timepoint_stop_id": str})
    seg["route"] = seg["route_id"].replace(study.ROUTE_ALIASES)
    extra = seg[seg["route"].isin(SEGMENT_ALIASES)].copy()  # BX18A/BX18B stay, and are copied as BX18
    extra["route"] = extra["route"].map(SEGMENT_ALIASES)
    seg = pd.concat([seg, extra], ignore_index=True)
    seg["source_month"] = seg["source_month"].str[:7]
    seg = seg.dropna(subset=["timepoint_stop_latitude", "timepoint_stop_longitude", "next_timepoint_stop_latitude",
                             "next_timepoint_stop_longitude"]).reset_index(drop=True)
    seg["seg_id"] = np.arange(len(seg))
    return seg


def sbs_label_routes(lanes: pd.DataFrame) -> list[set[str]]:
    """Per lane, the study route ids DOT says use it (sbs_route1-3: 'BX12' -> 'BX12+', 'M14 A' -> 'M14+')."""
    out = []
    for vals in zip(lanes["sbs_route1"], lanes["sbs_route2"], lanes["sbs_route3"]):
        s = set()
        for v in vals:
            if isinstance(v, str) and v.strip():
                raw = re.sub(r"\s+", "", v.strip().upper())
                s.add("M14+" if raw.startswith("M14") else raw + "+")
        out.append(s)
    return out


def match_segments(seg: pd.DataFrame, lanes: pd.DataFrame, route_borough: dict, use_labels: bool = True) -> pd.DataFrame:
    """One row per (route segment, street it runs along): rule N, G or L, the DOT lanes it touches and their facts.

    N  street in both timepoint names; touches lanes on it within N_TOUCH_M of the chord segment.
    G  segments with no N street and road/chord <= G_MAX_SINUOSITY: lanes along the chord (inside it, bearing within
       G_ANGLE_DEG) compete for chord slices. A lane may compete if it is within G_PERP_M of the chord line, or within
       the wider band `g_band` if its street is named at one end of the segment or (use_labels) DOT labels it with
       this route. A street that wins enough slices is matched (`g_assign`).
    L  (use_labels) a lane DOT labels with this route and not touched yet is given to the route's nearest segment.
    """
    lx, ly = lanes["x"].to_numpy(), lanes["y"].to_numpy()
    lkey = lanes["key"].to_numpy()
    lbear = lanes["bearing_deg"].to_numpy()
    llen = lanes["length_m"].to_numpy()
    labels = sbs_label_routes(lanes) if use_labels else [set()] * len(lanes)
    labelled = {}
    for i, s in enumerate(labels):
        for r in s:
            labelled.setdefault(r, []).append(i)
    rows = []
    nearest = {}  # route -> per labelled lane: (best distance, seg base row)
    for s in seg.itertuples(index=False):
        boro = route_borough.get(s.route, s.borough)
        a = stop_streets(s.timepoint_stop_name, boro)
        b = stop_streets(s.next_timepoint_stop_name, boro)
        ax, ay = to_xy(s.timepoint_stop_latitude, s.timepoint_stop_longitude)
        bx, by = to_xy(s.next_timepoint_stop_latitude, s.next_timepoint_stop_longitude)
        ax, ay, bx, by = float(ax), float(ay), float(bx), float(by)
        L = math.hypot(bx - ax, by - ay)
        t, perp, dseg = chord_relation(ax, ay, bx, by, lx, ly)
        base = dict(route=s.route, seg_id=s.seg_id, source_month=s.source_month, direction=s.direction,
                    stop_order=s.stop_order, from_stop=s.timepoint_stop_name, to_stop=s.next_timepoint_stop_name,
                    chord_m=round(L, 1), road_miles=s.road_distance)
        own = labelled.get(s.route, [])
        if own:
            best = nearest.setdefault(s.route, {})
            for i in own:
                if i not in best or dseg[i] < best[i][0]:
                    best[i] = (float(dseg[i]), base)
        both = sorted(a & b)
        if both:
            for k in both:
                hit = np.flatnonzero((lkey == k) & (dseg <= N_TOUCH_M))
                rows.append(dict(base, street=k, rule="N", lane_rows=hit.tolist(), cover_share=np.nan))
            continue
        if L < G_MIN_M:
            continue
        road_m = float(s.road_distance) * MILE if pd.notna(s.road_distance) else L
        if road_m > G_MAX_SINUOSITY * L:
            continue
        band = g_band(L, road_m)
        chord_bear = math.degrees(math.atan2(by - ay, bx - ax)) % 180.0
        dang = np.abs(((lbear - chord_bear) + 90.0) % 180.0 - 90.0)
        named = np.isin(lkey, list(a | b))
        mine = np.zeros(len(lkey), bool)
        mine[own] = True
        near = (perp <= G_PERP_M) | ((perp <= band) & (named | mine))
        along = near & (t >= 0) & (t <= 1) & (dang <= G_ANGLE_DEG)
        idx = np.flatnonzero(along)
        if not len(idx):
            continue
        for k, ii, share in g_assign(idx, t[idx] * L, llen[idx] / 2.0 * np.cos(np.radians(dang[idx])), perp[idx],
                                     lkey[idx], L):
            rows.append(dict(base, street=k, rule="G", lane_rows=ii, cover_share=round(share, 3),
                             g_band_m=round(band)))
    # L: labelled lanes the route has not touched yet go to its nearest segment
    touched = {}
    for r in rows:
        touched.setdefault(r["route"], set()).update(r["lane_rows"])
    for route, best in nearest.items():
        extra = {}
        for i, (d, base) in best.items():
            if i in touched.get(route, set()):
                continue
            extra.setdefault((base["seg_id"], lkey[i]), (base, []))[1].append(i)
        for (sid, k), (base, ii) in sorted(extra.items(), key=lambda kv: (kv[0][0], kv[0][1])):
            rows.append(dict(base, street=k, rule="L", lane_rows=sorted(ii), cover_share=np.nan))
    m = pd.DataFrame(rows)
    if m.empty:
        return m
    ln = lanes.reset_index(drop=True)

    def facts(ii):
        if not ii:
            return dict(n_lanes=0, lane_boroughs="", lane_years="", lane_first_year=np.nan, fixed_camera=False,
                        expansion_2020=False, lane_segmentids="")
        sub = ln.iloc[ii]
        yrs = sorted({int(y) for c in ("year1", "year2", "year3") for y in sub[c] if int(y) > 0})
        y1 = [int(y) for y in sub["year1"] if int(y) > 0]
        return dict(n_lanes=len(ii), lane_boroughs=";".join(sorted(set(sub["borough"].dropna()))),
                    lane_years=";".join(map(str, yrs)), lane_first_year=min(y1) if y1 else np.nan,
                    fixed_camera=bool(sub["fixed_camera_street"].any()),
                    expansion_2020=bool(sub["expansion_2020_street"].any()),
                    lane_segmentids=";".join(sorted(set(sub["segmentid"].astype(str)))))
    f = pd.DataFrame([facts(ii) for ii in m["lane_rows"]])
    m = pd.concat([m.drop(columns=["lane_rows"]), f], axis=1)
    m["fixed_camera_name_only"] = [r.rule == "N" and r.street in FIXED_KEYS.get(route_borough.get(r.route), set())
                                   for r in m.itertuples()]
    return m


def _years(cells) -> list[int]:
    return sorted({int(y) for c in cells for y in str(c).split(";") if y})


def route_flags(routes: pd.DataFrame, seg: pd.DataFrame, matches: pd.DataFrame,
                events: pd.DataFrame | None = None) -> pd.DataFrame:
    """One row per local (non-express) study route."""
    loc = routes[~routes["express"]].copy()
    n_seg = seg.groupby("route")["seg_id"].nunique()
    dist = seg.groupby("route")["road_distance"].sum()
    seg_dist = seg.set_index("seg_id")["road_distance"]
    m = matches.copy() if len(matches) else pd.DataFrame(columns=["route", "seg_id"])
    out = []
    for r in loc.itertuples(index=False):
        mr = m[m["route"] == r.route]
        fx = mr[mr["fixed_camera"]] if len(mr) else mr
        fxn = mr[mr["fixed_camera_name_only"]] if len(mr) else mr
        bl = mr[mr["n_lanes"] > 0] if len(mr) else mr
        yrs = _years(bl["lane_years"]) if len(bl) else []
        y1 = bl["lane_first_year"].dropna() if len(bl) else pd.Series(dtype=float)
        tot_d = float(dist.get(r.route, np.nan))
        nseg = int(n_seg.get(r.route, 0))

        def share(sids):
            sids = set(sids)
            return (round(len(sids) / nseg, 3) if nseg else np.nan,
                    round(float(seg_dist.loc[list(sids)].sum()) / tot_d, 3) if nseg and tot_d > 0 else np.nan)
        fx_s, fx_d = share(fx["seg_id"]) if len(fx) else (0.0 if nseg else np.nan, 0.0 if nseg else np.nan)
        bl_s, bl_d = share(bl["seg_id"]) if len(bl) else (0.0 if nseg else np.nan, 0.0 if nseg else np.nan)

        def streets(df):
            if not len(df):
                return ""
            return ";".join(sorted({f"{b}:{s}" if b else s for s, b in zip(df["street"], df["lane_boroughs"])}))
        out.append(dict(
            route=r.route, borough=r.borough, eventually_treated=bool(r.eventually_treated),
            eligible_control=bool(r.eligible_control),
            waiting_control=bool(r.eventually_treated and r.eligible_control),
            first_camera_month=None if pd.isna(r.first_camera_month) else pd.Timestamp(r.first_camera_month).date().isoformat(),
            n_segments=nseg,
            fixed_camera_corridor=bool(len(fx)) if nseg else np.nan,
            fixed_camera_corridors=streets(fx),
            fixed_camera_2020_expansion=bool(fx["expansion_2020"].any()) if len(fx) else (False if nseg else np.nan),
            n_segments_fixed_camera=int(fx["seg_id"].nunique()) if len(fx) else 0,
            share_segments_fixed_camera=fx_s, share_distance_fixed_camera=fx_d,
            fixed_camera_corridor_name_only=bool(len(fxn)) if nseg else np.nan,
            fixed_camera_corridors_name_only=";".join(sorted(set(fxn["street"]))) if len(fxn) else "",
            bus_lane=bool(len(bl)) if nseg else np.nan,
            bus_lane_streets=streets(bl),
            bus_lane_first_year=int(y1.min()) if len(y1) else np.nan,
            bus_lane_years=";".join(map(str, yrs)),
            bus_lane_last_year=max(yrs) if yrs else np.nan,
            bus_lane_change_2018_on=bool(any(y >= LANE_CHANGE_FROM for y in yrs)) if nseg else np.nan,
            n_segments_bus_lane=int(bl["seg_id"].nunique()) if len(bl) else 0,
            share_segments_bus_lane=bl_s, share_distance_bus_lane=bl_d,
            n_dot_lane_segments=len({x for c in bl["lane_segmentids"] for x in str(c).split(";") if x}) if len(bl) else 0,
            rules_used="+".join(sorted(set(mr["rule"]))) if len(mr) else "",
            streets_run_along=";".join(sorted(set(mr["street"]))) if len(mr) else "",
        ))
    fl = pd.DataFrame(out)
    if events is not None and len(events):
        f = events.set_index("route")["event_month"]
        fl["verdict_set_event"] = fl["route"].isin(f.index)
        fl["first_fine_month"] = fl["route"].map(f).map(lambda x: None if pd.isna(x) else pd.Timestamp(x).date().isoformat())
        fl["lane_change_near_first_fine"] = [
            (bool({int(fm[:4]) - 1, int(fm[:4])} & set(_years([y]))) if isinstance(fm, str) else np.nan)
            for fm, y in zip(fl["first_fine_month"], fl["bus_lane_years"])]
    return fl


# ------------------------------------------------------------------------------------------------ checks

def normalisation_check(seg: pd.DataFrame, lanes: pd.DataFrame, route_borough: dict) -> pd.DataFrame:
    """Every DOT lane street: its key, and whether any timepoint name in a route of that borough has the same key;
    if not, the nearest-looking timepoint keys (same first word), to show where normalisation fails."""
    keys = {}
    for s in seg.itertuples(index=False):
        b = route_borough.get(s.route, s.borough)
        for nm in (s.timepoint_stop_name, s.next_timepoint_stop_name):
            for k in stop_streets(nm, b):
                keys.setdefault(k, set()).add(b)
    rows = []
    for (street, boro), g in lanes.groupby(["street", "borough"]):
        k = g["key"].iloc[0]
        found = k in keys
        similar = ""
        if not found:
            first = k.split()[0] if k else ""
            core = k.split()[1] if len(k.split()) > 1 and first in ("E", "W", "N", "S") else first
            similar = ";".join(sorted(x for x in keys if core and core in x.split())[:8])
        rows.append(dict(dot_street=street, borough=boro, key=k, n_lane_segments=len(g),
                         key_in_timepoint_names=found, timepoint_boroughs=";".join(sorted(keys.get(k, []))),
                         similar_timepoint_keys=similar))
    return pd.DataFrame(rows).sort_values(["key_in_timepoint_names", "borough", "dot_street"])


def sbs_recall(matches: pd.DataFrame, lanes: pd.DataFrame) -> pd.DataFrame:
    """Check of rules N and G against DOT's own SBS labels (sbs_route1-3); pass matches made with use_labels=False,
    or the check is circular. Lane level: share of route X+'s labelled lane segments the matcher gives to X+
    (recall), and share of the lane segments matched to X+ that are labelled X (a lower bound on precision:
    unlabelled lanes truly on the route count against it). Street level: labelled streets found / missed."""
    labs = sbs_label_routes(lanes)
    by_route = {}
    for i, s in enumerate(labs):
        for r in s:
            by_route.setdefault(r, []).append(i)
    rows = []
    for route, ii in sorted(by_route.items()):
        mr = matches[(matches["route"] == route) & (matches["n_lanes"] > 0)] if len(matches) else matches
        seg_ids = {x for c in mr["lane_segmentids"] for x in str(c).split(";") if x}
        lab = lanes.iloc[ii]
        lab_seg = set(lab["segmentid"].astype(str))
        got = lab_seg & seg_ids
        lab_streets = set(lab["key"])
        m_streets = set(mr["street"])
        rows.append(dict(route=route, labelled_lane_segments=len(lab_seg), matched_to_route=len(got),
                         lane_recall=round(len(got) / len(lab_seg), 3) if lab_seg else np.nan,
                         matched_lane_segments=len(seg_ids),
                         share_matched_labelled=round(len(got) / len(seg_ids), 3) if seg_ids else np.nan,
                         labelled_streets=";".join(sorted(lab_streets)),
                         labelled_streets_found=";".join(sorted(lab_streets & m_streets)),
                         labelled_streets_missed=";".join(sorted(lab_streets - m_streets)),
                         other_lane_streets_matched=";".join(sorted(m_streets - lab_streets))))
    return pd.DataFrame(rows)


# ------------------------------------------------------------------------------------------------ R13 runs

def _cls(est, lo, hi):
    """SPEC section 9 class from the interval alone (placebos and pre-period not applied here)."""
    if lo >= -2.0 and hi <= 2.0:
        return "no, slower" if hi < 0 else "no"
    if est >= 2.0 and lo > 0:
        return "yes-sized (pre-period and placebos not applied)"
    return "cannot tell"


def run_summary(r, name: str) -> dict:
    lg = r.log[name]
    if not lg.get("n_events"):
        return {"n_events": 0}
    p = lg["summaries_pct"]["post"]
    pre = lg["summaries_pct"]["pre"]
    return {"post_pct": {k: p[k] for k in ("est", "lo", "hi")}, "pre_pct": {k: pre[k] for k in ("est", "lo", "hi")},
            "class": _cls(p["est"], p["lo"], p["hi"]), "n_events": lg["n_events"],
            "n_treated_routes_with_post_estimates": lg["n_events_with_post_estimates"]}


def waiting_by_borough(routes: pd.DataFrame) -> dict:
    w = routes[routes["eligible_control"] & routes["eventually_treated"]]
    return {b: int((w["borough"] == b).sum()) for b in BOROUGHS}


def post_cells(res, post=(0, 11)) -> pd.DataFrame:
    pe = res.per_event
    u = pe[(pe["e"] >= post[0]) & (pe["e"] <= post[1])]
    return u.groupby("event_id").agg(post_cells_used=("used", "sum"), min_controls_post=("n_controls", "min"),
                                     median_controls_post=("n_controls", "median")).reset_index()


def _true(series: pd.Series) -> pd.Series:
    return series.map(lambda v: v is True or v == True or v == "True")  # noqa: E712 (bool, np.bool_ or CSV text)


def route_street_pairs(matches: pd.DataFrame) -> pd.DataFrame:
    """One row per (route, street) with DOT lanes touched: rules, segments, lane boroughs and years, fixed camera."""
    m = matches[matches["n_lanes"] > 0]
    return m.groupby(["route", "street"]).agg(
        rules=("rule", lambda x: "".join(sorted(set(x)))), n_segments=("seg_id", "nunique"),
        lane_boroughs=("lane_boroughs", lambda x: ";".join(sorted({b for c in x for b in str(c).split(";") if b}))),
        lane_years=("lane_years", lambda x: ";".join(str(y) for y in _years(x))),
        fixed_camera=("fixed_camera", "any"),
        example=("from_stop", lambda x: f"{x.iloc[0]}")).reset_index()


def hand_check_table(matches: pd.DataFrame, flags: pd.DataFrame) -> pd.DataFrame:
    """The two hand-checked sets with their verdicts (see HAND_CHECK)."""
    pairs = route_street_pairs(matches)
    ex = matches[matches["n_lanes"] > 0].drop_duplicates(["route", "street"]).set_index(["route", "street"])
    pairs["example"] = [f"{ex.loc[(r, s), 'from_stop']} -> {ex.loc[(r, s), 'to_stop']}"
                        for r, s in zip(pairs["route"], pairs["street"])]
    rnd = pairs.sample(min(HAND_RANDOM_N, len(pairs)), random_state=HAND_RANDOM_SEED).assign(part="random")
    waiting = set(flags.loc[_true(flags["waiting_control"]), "route"])
    sets_flag = pairs["fixed_camera"] | pairs["lane_years"].map(lambda y: any(int(v) >= LANE_CHANGE_FROM
                                                                               for v in str(y).split(";") if v))
    wt = pairs[pairs["route"].isin(waiting) & sets_flag].assign(part="waiting_flag_setting")
    out = pd.concat([rnd, wt], ignore_index=True)
    v = [HAND_CHECK.get((r, s), ("not checked", "")) for r, s in zip(out["route"], out["street"])]
    out["verdict"] = [x[0] for x in v]
    out["note"] = [x[1] for x in v]
    return out[["part", "route", "street", "rules", "lane_boroughs", "lane_years", "fixed_camera", "n_segments",
                "example", "verdict", "note"]]


def hand_check_summary(hc: pd.DataFrame) -> dict:
    out = {}
    for part, g in hc.groupby("part"):
        n = len(g)
        k = g["verdict"].value_counts().to_dict()
        wrong, unsure = k.get("wrong", 0), k.get("unsure", 0)
        out[part] = {"n": n, "verdicts": {a: int(b) for a, b in k.items()},
                     "error_rate_wrong": round(wrong / n, 3) if n else None,
                     "error_rate_if_unsure_wrong": round((wrong + unsure) / n, 3) if n else None,
                     "wrong": [f"{r} {s}" for r, s in zip(g.loc[g["verdict"] == "wrong", "route"],
                                                           g.loc[g["verdict"] == "wrong", "street"])],
                     "unsure": [f"{r} {s}" for r, s in zip(g.loc[g["verdict"] == "unsure", "route"],
                                                            g.loc[g["verdict"] == "unsure", "street"])]}
    return out


def fixed_routes(matches: pd.DataFrame, exclude: set = frozenset()) -> set:
    """Routes with a lane-confirmed fixed-camera match, leaving out the (route, street) pairs in `exclude`."""
    m = matches[(matches["n_lanes"] > 0) & matches["fixed_camera"]]
    return {r for r, s in zip(m["route"], m["street"]) if (r, s) not in exclude}


def robustness(flags: pd.DataFrame, matches: pd.DataFrame) -> dict:
    from nbc.run import Runner
    from nbc.study import Config

    cfg = Config()
    r = Runner(cfg, "corridors")
    ev = study.build_events(r.starts, "AB")
    base = r.run("AB_primary_rerun", ev)
    fl = flags.set_index("route")
    waiting = set(r.routes.loc[r.routes["eligible_control"] & r.routes["eventually_treated"], "route"])
    fixed = waiting & set(fl.index[_true(fl["fixed_camera_corridor"])])
    fixed_name = waiting & set(fl.index[_true(fl["fixed_camera_corridor_name_only"])])
    lanes18 = waiting & set(fl.index[_true(fl["bus_lane_change_2018_on"])])
    assert fixed == waiting & fixed_routes(matches)
    fixed_hand = waiting & fixed_routes(matches, HAND_WRONG)
    no_seg = sorted(x for x in waiting if fl["n_segments"].get(x, 0) == 0)

    def drop(sset):
        rt = r.routes.copy()
        rt.loc[rt["route"].isin(sset), "eligible_control"] = False
        return rt

    out = {"note": "R13 is new, added after the SPEC v1 freeze; reported robustness, not used to choose. Verdict set "
                   "AB, primary outcome and estimator; controls are not-yet-treated same-borough waiting routes. "
                   "Percent = 100*(exp(x)-1); class from the SPEC section 9 interval rule only (pre-period and "
                   "placebos not applied). All numbers seen on the data.",
           "waiting_routes": len(waiting),
           "waiting_routes_without_segments": no_seg,
           "waiting_by_borough_primary": waiting_by_borough(r.routes)}
    out["AB_primary_rerun"] = run_summary(r, "AB_primary_rerun")
    cells0 = post_cells(base).rename(columns=lambda c: c if c == "event_id" else f"{c}_primary")
    hand_note = f"; hand-check corrections: {sorted(f'{a} {b}' for a, b in HAND_WRONG)} removed"
    specs = [
        ("AB_R13a_no_fixed_camera_controls", fixed,
         "drop as controls waiting routes on a DOT fixed-camera corridor (lane-confirmed)"),
        ("AB_R13a_name_only", fixed_name,
         "variant: drop waiting routes on a fixed-camera street by names alone (route's borough, no lane needed)"),
        ("AB_R13a_hand_corrected", fixed_hand, "R13a" + hand_note),
        ("AB_R13b_no_new_lane_controls", lanes18,
         f"drop as controls waiting routes whose matched DOT lanes opened or changed in {LANE_CHANGE_FROM} or later"),
        ("AB_R13c_neither", fixed | lanes18, "R13a and R13b together"),
        ("AB_R13c_hand_corrected", fixed_hand | lanes18, "R13c" + hand_note),
    ]
    per_event = []
    for name, sset, what in specs:
        rt = drop(sset)
        res = r.run(name, ev, routes=rt)
        d = run_summary(r, name)
        kept = sorted(waiting - sset)
        d.update(rule=what, n_waiting_dropped=len(sset), dropped=sorted(sset),
                 waiting_by_borough=waiting_by_borough(rt),
                 waiting_kept={b: [x for x in kept if fl["borough"].get(x) == b] for b in BOROUGHS})
        c = post_cells(res).merge(cells0, on="event_id", how="outer")
        c["run"] = name
        per_event.append(c)
        lost = c[c["post_cells_used"].fillna(0) < c["post_cells_used_primary"].fillna(0)]
        d["events_losing_post_cells"] = {e: [int(a), int(b)] for e, a, b in zip(
            lost["event_id"], lost["post_cells_used_primary"].fillna(0), lost["post_cells_used"].fillna(0))}
        d["boroughs_below_min_controls"] = {b: n for b, n in d["waiting_by_borough"].items()
                                            if n < r.cfg.min_controls}
        out[name] = d
    # R13d: treated side, bundling
    near = set(flags.loc[_true(flags["lane_change_near_first_fine"]), "route"])
    ev_near = ev[ev["route"].isin(near)]
    ev_rest = ev[~ev["route"].isin(near)]
    for name, e_sub, what in (("AB_R13d_lane_change_near_first_fine", ev_near,
                               "treated routes whose matched lanes opened/changed in the first-fine year or the year "
                               "before"),
                              ("AB_R13d_rest", ev_rest, "the other verdict-set routes")):
        r.run(name, e_sub)
        d = run_summary(r, name)
        d.update(rule=what, routes={x: {"first_fine_month": fl["first_fine_month"].get(x),
                                        "bus_lane_years": fl["bus_lane_years"].get(x)} for x in sorted(e_sub["route"])})
        out[name] = d
    per = pd.concat(per_event, ignore_index=True)
    per.to_csv(OUT / "per_event_post_cells.csv", index=False, lineterminator="\n")
    return out, r


def main(argv=None):
    argv = sys.argv if argv is None else argv
    mode = argv[1] if len(argv) > 1 else "all"
    if mode == "fetch":
        fetch()
        return
    OUT.mkdir(parents=True, exist_ok=True)
    cfg = study.Config()
    speeds = study.load_speeds(cfg)
    starts = study.camera_starts(cfg)
    routes = study.build_routes(speeds, starts)
    rb = dict(zip(routes["route"], routes["borough"]))
    lanes = load_lanes()
    seg = load_segments()
    seg = seg[seg["route"].isin(set(routes.loc[~routes["express"], "route"]))].reset_index(drop=True)
    matches = match_segments(seg, lanes, rb)
    matches.to_csv(OUT / "segment_matches.csv", index=False, lineterminator="\n")
    ev = study.build_events(starts, "AB")
    flags = route_flags(routes, seg, matches, ev)
    flags.to_csv(FLAGS_CSV, index=False, lineterminator="\n")
    norm = normalisation_check(seg, lanes, rb)
    norm.to_csv(OUT / "normalisation_check.csv", index=False, lineterminator="\n")
    rec = sbs_recall(match_segments(seg, lanes, rb, use_labels=False), lanes)
    rec.to_csv(OUT / "sbs_lane_recall.csv", index=False, lineterminator="\n")
    hc = hand_check_table(matches, flags)
    hc.to_csv(OUT / "hand_check.csv", index=False, lineterminator="\n")
    print(f"{len(flags)} local routes; fixed-camera corridor {int(_true(flags['fixed_camera_corridor']).sum())}; "
          f"bus lane {int(_true(flags['bus_lane']).sum())}")
    if mode == "flags":
        return
    out, r = robustness(flags, matches)
    w = flags[_true(flags["waiting_control"])]
    lab = rec[rec["route"].isin(set(flags["route"]))]
    n_lab = sum(len([s for s in str(x).split(";") if s and s != "nan"]) for x in lab["labelled_streets"])
    n_found = sum(len([s for s in str(x).split(";") if s and s != "nan"]) for x in lab["labelled_streets_found"])
    extra = {
        "flags": {"local_routes": len(flags), "waiting_routes": len(w),
                  "waiting_fixed_camera_corridor": int(_true(w["fixed_camera_corridor"]).sum()),
                  "waiting_fixed_camera_corridor_name_only": int(_true(w["fixed_camera_corridor_name_only"]).sum()),
                  "waiting_lane_opened_or_changed_2018_on": int(_true(w["bus_lane_change_2018_on"]).sum()),
                  "waiting_either": int((_true(w["fixed_camera_corridor"]) | _true(w["bus_lane_change_2018_on"])).sum()),
                  "local_fixed_camera_corridor": int(_true(flags["fixed_camera_corridor"]).sum()),
                  "local_with_dot_lanes": int(_true(flags["bus_lane"]).sum())},
        "matching_errors": {
            "hand_check": hand_check_summary(hc),
            "sbs_label_check_rules_N_G_only": {
                "routes": int(len(lab)), "labelled_streets": n_lab, "labelled_streets_found": n_found,
                "lane_recall_median": float(lab["lane_recall"].median()),
                "share_matched_labelled_median": float(lab["share_matched_labelled"].median())},
            "dot_streets_without_a_timepoint_key": int((~norm["key_in_timepoint_names"]).sum()),
            "dot_streets": int(len(norm))},
        "parameters": {k: globals()[k] for k in ("N_TOUCH_M", "G_PERP_M", "G_PERP_MAX_M", "G_ANGLE_DEG", "G_BIN_M",
                                                 "G_MIN_SHARE", "G_MIN_M", "G_MIN_LONG_M", "G_MAX_SINUOSITY",
                                                 "LANE_CHANGE_FROM")},
        "R13": out,
    }
    r.save(extra=extra)
    print(json.dumps(study.to_jsonable(extra), indent=1)[:8000])


if __name__ == "__main__":
    main()
