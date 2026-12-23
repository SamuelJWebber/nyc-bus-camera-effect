"""Event-study estimator for staggered bus-camera starts (group-time DiD with not-yet-treated controls).

What it estimates
-----------------
For each camera event i (one route, one programme start) and each event time e (months since the start,
default -24..+24) the estimator asks: how much did this route's log speed change between its base month b
and month t = f + e, beyond the change seen over the same two months on comparison routes in the same
borough that did not yet have cameras? That is

    ATT_i(e) = [y_i(t) - y_i(b)]  -  mean over controls c of [y_c(t) - y_c(b)].

The headline curve ATT(e) is the plain (equal-weight) average of ATT_i(e) over the events for which it can
be computed at that e. Because the outcome is a log, 0.0488 means about +5 percent. Summary numbers
(for example "first year after the start") are plain averages of ATT(e) over a window of event times. No
covariates are used (unconditional parallel trends within borough).

Comparison (control) routes
---------------------------
A route c is a control for event i at month t only if all of these hold:
  * it is not the treated route, it is in the same borough (``borough_match=True``) and it is marked
    ``eligible_control`` (express routes and routes sharing a corridor with a treated route are not);
  * it is clean at both months compared: its first camera of ANY programme starts strictly after
    max(t, b) (plus ``anticipation`` months, default 0). With ``control_rule="not_yet_treated_eventually"``
    (the default) it must also get cameras at some point, so every control is a route "still waiting";
    ``"not_yet_or_never"`` also admits routes that never get cameras;
  * it has a usable, non-missing speed in both months and the same segment id in both (a route redesign
    or other structural break splits a route into segments, and no comparison crosses a break).
A route already given cameras is never a control, so an earlier camera route's own effect cannot leak into
a later route's estimate. ATT_i(e) is reported only if at least ``min_controls`` (default 3) controls exist.

Base period
-----------
Every comparison is made against one fixed base month b per event (a "universal" base period, taken from
the events table: usually the month before the first fine, or earlier if warning months might already move
speeds). Pre-start values ATT(e) for e < 0 therefore show how the treated route drifted relative to its
controls from b back to month f + e; if parallel trends hold they are near zero. ATT_i at t == b is 0 by
construction and is left out of summary windows.

The treated route's own months are used only if usable, in the same segment as b, and before
``censor_from`` (e.g. the start of a later programme on the same route, or, for a placebo, the true start).

Uncertainty
-----------
A route-cluster Bayesian bootstrap. Each draw gives every route one Exp(1) weight, shared across all roles:
the same weight multiplies the route in every control mean it enters and in the average over events (all
events of a route get that route's weight). Control means become weighted means, ATT^b(e) is the
weighted mean of ATT_i^b(e) over the events defined at e, and window summaries are averages of ATT^b(e).
Reported: the bootstrap standard error and the percentile interval (95% by default). Draws are reproducible
from ``seed``. With few treated routes at an event time the percentile interval can be too narrow.

Also here, for the report only: ``before_after`` (the MTA-style before/after average with no comparison
routes) and ``twfe_event_study`` / ``twfe_static`` (plain two-way fixed-effects regressions, which are
biased when effects differ across start dates or grow over time; they are labelled as the biased comparison).

Months may be given as ``pd.Timestamp`` (any day in the month), ``pd.Period('M')``, ``datetime64`` or
``"YYYY-MM"`` strings; internally they become integer month numbers (year * 12 + month - 1). Outputs use
``pd.Timestamp`` month starts.
"""

from __future__ import annotations

import dataclasses
from statistics import NormalDist
from typing import Mapping

import numpy as np
import pandas as pd

__all__ = [
    "CONTROL_RULES",
    "DEFAULT_WINDOWS",
    "EventStudyResult",
    "estimate",
    "summarize",
    "pretrend_test",
    "before_after",
    "twfe_event_study",
    "twfe_static",
    "month_index",
    "month_start",
]

CONTROL_RULES = ("not_yet_treated_eventually", "not_yet_or_never")
DEFAULT_WINDOWS: dict[str, tuple[int, int]] = {"pre": (-12, -2), "post": (0, 11), "post_12_23": (12, 23)}
_NEVER = np.int64(2**40)  # month number used for "never" / "no censoring"
_STD_EVENT_COLS = ("event_id", "route", "borough", "ref_month", "event_month", "censor_from")
TWFE_LABEL = "TWFE regression (biased comparison under staggered, changing effects)"


# ----------------------------------------------------------------------------------------------- months
def month_index(values) -> np.ndarray:
    """Convert months (Timestamp / Period / datetime64 / 'YYYY-MM' / None) to int64 year*12+month-1.

    Missing values (None, NaT, NaN) become a very large number, read as "never" (no camera, no censoring).
    """
    s = pd.Series(values) if not isinstance(values, pd.Series) else values
    s = s.reset_index(drop=True)
    if isinstance(s.dtype, pd.PeriodDtype):
        ts = s.dt.to_timestamp()
    else:
        try:
            ts = pd.to_datetime(s)
        except (TypeError, ValueError):
            ts = pd.to_datetime(
                s.map(lambda x: x.to_timestamp() if isinstance(x, pd.Period) else x)  # mixed objects
            )
    out = np.full(len(s), _NEVER, dtype=np.int64)
    ok = ts.notna().to_numpy()
    if ok.any():
        out[ok] = ts[ok].dt.year.to_numpy().astype(np.int64) * 12 + ts[ok].dt.month.to_numpy() - 1
    return out


def month_start(idx) -> pd.Series:
    """Inverse of :func:`month_index`: int month numbers to month-start Timestamps (NaT for "never")."""
    idx = np.asarray(idx, dtype=np.int64)
    ok = idx < _NEVER
    year = np.where(ok, idx // 12, 1970)
    month = np.where(ok, idx % 12 + 1, 1)
    ts = pd.to_datetime(pd.DataFrame({"year": year, "month": month, "day": 1}))
    return ts.where(ok)


# --------------------------------------------------------------------------------------------- prepare
@dataclasses.dataclass
class _Prepared:
    route_names: np.ndarray  # (R,) sorted
    borough: np.ndarray  # (R,) int code
    borough_names: np.ndarray
    eligible: np.ndarray  # (R,) bool
    first_cam: np.ndarray  # (R,) int64 month number, _NEVER if never
    ever: np.ndarray  # (R,) bool
    t0: int
    Y: np.ndarray  # (R, T) float, NaN = missing or unusable
    SEG: np.ndarray  # (R, T) int64, -1 = missing
    ev: pd.DataFrame  # events with integer columns r, bor, b, f, c and original columns


def _prepare(panel: pd.DataFrame, routes: pd.DataFrame, events: pd.DataFrame | None) -> _Prepared:
    for col in ("route", "month", "y"):
        if col not in panel.columns:
            raise ValueError(f"panel lacks column {col!r}")
    for col in ("route", "borough", "first_camera_month", "eligible_control"):
        if col not in routes.columns:
            raise ValueError(f"routes lacks column {col!r}")
    routes = routes.copy()
    routes["route"] = routes["route"].astype(str)
    if routes["route"].duplicated().any():
        raise ValueError("routes has duplicated route ids")
    routes = routes.sort_values("route", kind="stable").reset_index(drop=True)
    names = routes["route"].to_numpy()
    R = len(names)
    rpos = pd.Series(np.arange(R), index=names)
    bor_codes, bor_names = pd.factorize(routes["borough"].astype(str), sort=True)
    first_cam = month_index(routes["first_camera_month"])
    ever = first_cam < _NEVER
    if "eventually_treated" in routes.columns:
        stated = routes["eventually_treated"].fillna(False).astype(bool).to_numpy()
        if (stated != ever).any():
            bad = names[stated != ever][:5]
            raise ValueError(f"eventually_treated disagrees with first_camera_month for routes {list(bad)}")
    eligible = routes["eligible_control"].fillna(False).astype(bool).to_numpy()

    p = panel.copy()
    p["route"] = p["route"].astype(str)
    p = p[p["route"].isin(rpos.index)]
    m = month_index(p["month"])
    if (m >= _NEVER).any():
        raise ValueError("panel has missing months")
    r = rpos.loc[p["route"].to_numpy()].to_numpy()
    if pd.Series(r * 10**7 + m).duplicated().any():
        raise ValueError("panel has duplicated (route, month) rows")
    t0 = int(m.min()) if len(m) else 0
    T = int(m.max() - t0 + 1) if len(m) else 1
    y = p["y"].to_numpy(dtype=float)
    usable = p["usable"].fillna(False).astype(bool).to_numpy() if "usable" in p.columns else np.ones(len(p), bool)
    seg = p["segment"].to_numpy() if "segment" in p.columns else np.zeros(len(p))
    seg = pd.Series(seg).fillna(-1).to_numpy().astype(np.int64)
    ok = usable & np.isfinite(y) & (seg >= 0)
    Y = np.full((R, T), np.nan)
    SEG = np.full((R, T), -1, dtype=np.int64)
    Y[r[ok], m[ok] - t0] = y[ok]
    SEG[r[ok], m[ok] - t0] = seg[ok]

    if events is None:
        ev = pd.DataFrame()
    else:
        for col in ("event_id", "route", "ref_month", "event_month"):
            if col not in events.columns:
                raise ValueError(f"events lacks column {col!r}")
        ev = events.reset_index(drop=True).copy()
        ev["route"] = ev["route"].astype(str)
        if ev["event_id"].duplicated().any():
            raise ValueError("events has duplicated event_id")
        missing = ~ev["route"].isin(rpos.index)
        if missing.any():
            raise ValueError(f"event routes not in routes table: {ev.loc[missing, 'route'].tolist()[:5]}")
        ev["r"] = rpos.loc[ev["route"].to_numpy()].to_numpy()
        ev["bor"] = bor_codes[ev["r"].to_numpy()]
        ev["borough"] = bor_names[ev["bor"].to_numpy()]  # the route's borough is authoritative
        ev["b"] = month_index(ev["ref_month"])
        ev["f"] = month_index(ev["event_month"])
        ev["c"] = month_index(ev["censor_from"]) if "censor_from" in ev.columns else _NEVER
        if (ev["b"] >= _NEVER).any() or (ev["f"] >= _NEVER).any():
            raise ValueError("every event needs ref_month and event_month")
    return _Prepared(names, bor_codes, np.asarray(bor_names), eligible, first_cam, ever, t0, Y, SEG, ev)


# --------------------------------------------------------------------------------------------- results
@dataclasses.dataclass
class EventStudyResult:
    """Output of :func:`estimate`.

    att: one row per event time e: att, se, lo, hi (percentile interval), n_events, mean_controls,
        is_base (True if e is the base month for every contributing event, so ATT(e) == 0 by construction).
    per_event: long table, one row per (event, e): month, treated_diff, control_mean, n_controls, att
        (NaN unless defined), used (enters the aggregate), plus the events table's label columns.
    summaries: one row per window: e_lo, e_hi, n_e (event times averaged), estimate, se, lo, hi.
    summary_draws: bootstrap draws (rows) of each window summary (columns), for combining across runs.
    att_draws: (B, len(e_grid)) bootstrap draws of ATT(e); NaN where ATT(e) is undefined.
    routes: route order of the bootstrap weights (weights are ``default_rng(seed).exponential(size=(B, R))``).
    """

    att: pd.DataFrame
    per_event: pd.DataFrame
    summaries: pd.DataFrame
    summary_draws: pd.DataFrame
    att_draws: np.ndarray
    e_grid: np.ndarray
    routes: np.ndarray
    settings: dict
    _control_mask: np.ndarray = dataclasses.field(repr=False)  # (R, N, nE) bool
    _event_ids: np.ndarray = dataclasses.field(repr=False)

    def control_routes(self, event_id, e: int) -> list[str]:
        """The routes in the control set C_i(t) for event ``event_id`` at event time ``e``."""
        pos = np.nonzero(self._event_ids == event_id)[0]
        if len(pos) != 1:
            raise KeyError(event_id)
        k = int(e) - int(self.e_grid[0])
        if not 0 <= k < len(self.e_grid):
            raise KeyError(e)
        return list(self.routes[self._control_mask[:, pos[0], k]])

    def summarize(self, windows: Mapping[str, tuple[int, int]], ci: float | None = None):
        """Window summaries for new windows from the stored ATT(e) draws: (table, draws)."""
        return summarize(self.att, self.att_draws, windows, ci=self.settings["ci"] if ci is None else ci)


def _interval(draws: np.ndarray, ci: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Bootstrap SE and percentile interval along axis 0 (NaN if fewer than 2 draws)."""
    shape = draws.shape[1:]
    if draws.shape[0] < 2:
        nan = np.full(shape, np.nan)
        return nan, nan.copy(), nan.copy()
    a = (1.0 - ci) / 2.0
    with np.errstate(invalid="ignore"):
        se = np.std(draws, axis=0, ddof=1)
        lo, hi = np.percentile(draws, [100 * a, 100 * (1 - a)], axis=0)
    return se, lo, hi


def summarize(att: pd.DataFrame, att_draws: np.ndarray, windows: Mapping[str, tuple[int, int]], ci: float = 0.95):
    """Average ATT(e) over windows of event times, with bootstrap SE and percentile interval.

    Only event times with ATT(e) defined and not the universal base month (``is_base``) are averaged.
    Returns (table, draws) where draws has one column per window.
    """
    e = att["e"].to_numpy()
    est = att["att"].to_numpy()
    usable = np.isfinite(est) & ~att["is_base"].to_numpy(bool)
    rows, draws = [], {}
    B = att_draws.shape[0]
    for name, (lo_e, hi_e) in windows.items():
        sel = usable & (e >= lo_e) & (e <= hi_e)
        n_e = int(sel.sum())
        point = float(est[sel].mean()) if n_e else np.nan
        d = att_draws[:, sel].mean(axis=1) if n_e and B else np.full(B, np.nan)
        se, lo, hi = _interval(d[:, None], ci)
        rows.append(dict(window=name, e_lo=lo_e, e_hi=hi_e, n_e=n_e, estimate=point,
                         se=float(se[0]), lo=float(lo[0]), hi=float(hi[0])))
        draws[name] = d
    return pd.DataFrame(rows), pd.DataFrame(draws)


def pretrend_test(result: EventStudyResult, window: tuple[int, int] = (-12, -2), ci: float | None = None) -> dict:
    """Pre-trend checks from the bootstrap draws of ATT(e) over a pre-start window of event times.

    Returns the window mean of ATT(e) (with SE and interval; this is just a summary window) and the
    least-squares slope of ATT(e) on e over the window, per month (with SE and interval). A flat pre-period
    has both near zero. Base-month event times (ATT == 0 by construction) are left out.
    """
    ci = result.settings["ci"] if ci is None else ci
    att = result.att
    e = att["e"].to_numpy()
    est = att["att"].to_numpy()
    sel = np.isfinite(est) & ~att["is_base"].to_numpy(bool) & (e >= window[0]) & (e <= window[1])
    out = dict(window=window, n_e=int(sel.sum()))
    if sel.sum() == 0:
        return out | dict(mean=np.nan, mean_se=np.nan, mean_lo=np.nan, mean_hi=np.nan,
                          slope=np.nan, slope_se=np.nan, slope_lo=np.nan, slope_hi=np.nan)
    D = result.att_draws[:, sel]
    m_draw = D.mean(axis=1)
    se, lo, hi = _interval(m_draw[:, None], ci)
    out |= dict(mean=float(est[sel].mean()), mean_se=float(se[0]), mean_lo=float(lo[0]), mean_hi=float(hi[0]))
    es = e[sel].astype(float)
    if sel.sum() >= 2:
        w = (es - es.mean()) / ((es - es.mean()) ** 2).sum()
        s_draw = D @ w
        se, lo, hi = _interval(s_draw[:, None], ci)
        out |= dict(slope=float(est[sel] @ w), slope_se=float(se[0]), slope_lo=float(lo[0]), slope_hi=float(hi[0]))
    else:
        out |= dict(slope=np.nan, slope_se=np.nan, slope_lo=np.nan, slope_hi=np.nan)
    return out


# -------------------------------------------------------------------------------------------- estimate
def estimate(
    panel: pd.DataFrame,
    routes: pd.DataFrame,
    events: pd.DataFrame,
    *,
    e_min: int = -24,
    e_max: int = 24,
    borough_match: bool = True,
    control_rule: str = "not_yet_treated_eventually",
    min_controls: int = 3,
    anticipation: int = 0,
    windows: Mapping[str, tuple[int, int]] | None = None,
    balanced: tuple[int, int] | None = None,
    n_boot: int = 1999,
    seed: int = 0,
    ci: float = 0.95,
    chunk: int = 250,
) -> EventStudyResult:
    """Group-time DiD event study with not-yet-treated, same-borough controls and a route-cluster bootstrap.

    panel: route, month, y (log speed), usable (bool), segment (int); borough is taken from ``routes``.
    routes: route, borough, first_camera_month (NaT = never), eligible_control, [eventually_treated].
    events: event_id, route, ref_month (base month b), event_month (f, event time 0), [censor_from],
        any other columns are labels carried into ``per_event``.
    e_min, e_max: event-time grid (inclusive).
    borough_match: controls must be in the treated route's borough.
    control_rule: "not_yet_treated_eventually" (controls get cameras later) or "not_yet_or_never".
    min_controls: ATT_i(e) is defined only with at least this many controls.
    anticipation: controls must have first_camera_month > max(t, b) + anticipation (0 = the plain rule).
    windows: name -> (e_lo, e_hi) summary windows (default ``DEFAULT_WINDOWS``).
    balanced: if (lo, hi), use only events with ATT_i(e) defined for every e in [lo, hi] (fixed composition).
    n_boot: bootstrap draws (0 = point estimates only). seed: numpy Generator seed. ci: interval level.
    chunk: bootstrap draws processed per matrix product (memory only; results do not depend on it).

    Cost: two (B x R) @ (R x K) products, K = number of defined (event, e) cells; 60 events x 49 event
    times x 400 routes x 2000 draws takes well under a second on a laptop-class CPU.
    """
    if control_rule not in CONTROL_RULES:
        raise ValueError(f"control_rule must be one of {CONTROL_RULES}")
    if e_max < e_min:
        raise ValueError("e_max < e_min")
    min_controls = max(int(min_controls), 1)  # a control mean needs at least one control
    windows = dict(DEFAULT_WINDOWS if windows is None else windows)
    prep = _prepare(panel, routes, events)
    ev = prep.ev
    R, T = prep.Y.shape
    N = len(ev)
    E = np.arange(e_min, e_max + 1, dtype=np.int64)
    nE = len(E)

    # padded arrays: column T is "outside the panel"
    Ypad = np.concatenate([prep.Y, np.full((R, 1), np.nan)], axis=1)
    Spad = np.concatenate([prep.SEG, np.full((R, 1), -1, dtype=np.int64)], axis=1)
    ev_r = ev["r"].to_numpy(np.int64) if N else np.zeros(0, np.int64)
    ev_b = ev["b"].to_numpy(np.int64) if N else np.zeros(0, np.int64)
    ev_f = ev["f"].to_numpy(np.int64) if N else np.zeros(0, np.int64)
    ev_c = ev["c"].to_numpy(np.int64) if N else np.zeros(0, np.int64)
    ev_bor = ev["bor"].to_numpy(np.int64) if N else np.zeros(0, np.int64)

    def col(month):
        i = month - prep.t0
        return np.where((i >= 0) & (i < T), i, T)

    t = ev_f[:, None] + E[None, :]  # (N, nE) calendar month of each cell
    ti, bi = col(t), col(ev_b)

    # treated differences
    y_t = Ypad[ev_r[:, None], ti]
    y_b = Ypad[ev_r, bi]
    s_t = Spad[ev_r[:, None], ti]
    s_b = Spad[ev_r, bi]
    D = y_t - y_b[:, None]
    okD = (np.isfinite(D) & (s_t == s_b[:, None]) & (s_b >= 0)[:, None]
           & (t < ev_c[:, None]) & (ev_b < ev_c)[:, None])

    # control differences, (R, N, nE)
    cand = prep.eligible[:, None] & (np.arange(R)[:, None] != ev_r[None, :])
    if borough_match:
        cand &= prep.borough[:, None] == ev_bor[None, :]
    if control_rule == "not_yet_treated_eventually":
        cand &= prep.ever[:, None]
    latest = np.maximum(t, ev_b[:, None]) + anticipation  # (N, nE)
    CD = Ypad[:, ti] - Ypad[:, bi][:, :, None]
    M = (cand[:, :, None]
         & (prep.first_cam[:, None, None] > latest[None, :, :])
         & np.isfinite(CD)
         & (Spad[:, ti] == Spad[:, bi][:, :, None])
         & (Spad[:, bi] >= 0)[:, :, None])
    CD = np.where(M, CD, 0.0)
    n_ctrl = M.sum(axis=0)  # (N, nE)
    with np.errstate(invalid="ignore", divide="ignore"):
        ctrl_mean = np.where(n_ctrl > 0, CD.sum(axis=0) / np.maximum(n_ctrl, 1), np.nan)

    defined = okD & (n_ctrl >= min_controls)
    if balanced is not None:
        sel = (E >= balanced[0]) & (E <= balanced[1])
        defined &= defined[:, sel].all(axis=1)[:, None]

    # compact the defined cells
    ki, ke = np.nonzero(defined)
    K = len(ki)
    CDk = CD[:, ki, ke]  # (R, K)
    Mk = M[:, ki, ke].astype(float)
    Dk = D[ki, ke]
    A = np.zeros((K, nE))
    A[np.arange(K), ke] = 1.0  # cell -> event time
    route_k = ev_r[ki]

    def aggregate(W: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """For weight rows W (B', R): per-cell ATT (B', K) and ATT(e) (B', nE)."""
        num = W @ CDk
        den = W @ Mk
        att_k = Dk[None, :] - num / den
        wk = W[:, route_k]
        with np.errstate(invalid="ignore", divide="ignore"):
            att_e = ((wk * att_k) @ A) / (wk @ A)
        return att_k, att_e

    att_k0, att_e0 = aggregate(np.ones((1, R)))
    att_e0 = att_e0[0]
    n_events = np.bincount(ke, minlength=nE)
    mean_controls = np.bincount(ke, weights=n_ctrl[ki, ke], minlength=nE) / np.maximum(n_events, 1)
    base_cell = (t == ev_b[:, None])
    not_base = np.bincount(ke, weights=(~base_cell[ki, ke]).astype(float), minlength=nE)
    is_base = (n_events > 0) & (not_base == 0)

    # bootstrap
    att_draws = np.full((n_boot, nE), np.nan)
    if n_boot > 0 and K > 0:
        rng = np.random.default_rng(seed)
        W = rng.exponential(1.0, size=(n_boot, R))
        for s in range(0, n_boot, chunk):
            _, att_draws[s:s + chunk] = aggregate(W[s:s + chunk])
    se, lo, hi = _interval(att_draws, ci)

    att_tab = pd.DataFrame(dict(
        e=E, att=att_e0, se=se, lo=lo, hi=hi, n_events=n_events,
        mean_controls=np.where(n_events > 0, mean_controls, np.nan), is_base=is_base,
    ))
    for c in ("se", "lo", "hi"):
        att_tab.loc[n_events == 0, c] = np.nan

    # per-event long table
    att_cell = np.full((N, nE), np.nan)
    att_cell[ki, ke] = att_k0[0]
    labels = [c for c in ev.columns if c not in _STD_EVENT_COLS + ("r", "bor", "b", "f", "c")]
    per_event = pd.DataFrame(dict(
        event_id=np.repeat(ev["event_id"].to_numpy() if N else [], nE),
        route=np.repeat(ev["route"].to_numpy() if N else [], nE),
        borough=np.repeat(ev["borough"].to_numpy() if N else [], nE),
        e=np.tile(E, N),
        month=month_start(t.ravel()).to_numpy(),
        ref_month=month_start(np.repeat(ev_b, nE)).to_numpy(),
        event_month=month_start(np.repeat(ev_f, nE)).to_numpy(),
        treated_diff=np.where(okD, D, np.nan).ravel(),
        control_mean=ctrl_mean.ravel(),
        n_controls=n_ctrl.ravel(),
        att=att_cell.ravel(),
        used=defined.ravel(),
    ))
    for c in labels:  # label columns pass through; a name clash with an output column gets a prefix
        per_event[c if c not in per_event.columns else f"label_{c}"] = np.repeat(ev[c].to_numpy(), nE)

    summ, summ_draws = summarize(att_tab, att_draws, windows, ci)
    settings = dict(e_min=e_min, e_max=e_max, borough_match=borough_match, control_rule=control_rule,
                    min_controls=min_controls, anticipation=anticipation, windows=windows,
                    balanced=balanced, n_boot=n_boot, seed=seed, ci=ci, n_events_total=N, n_routes=R)
    return EventStudyResult(att_tab, per_event, summ, summ_draws, att_draws, E, prep.route_names, settings,
                            M, ev["event_id"].to_numpy() if N else np.zeros(0))


# --------------------------------------------------------------------------------- naive comparisons
def before_after(
    panel: pd.DataFrame,
    events: pd.DataFrame,
    pre: tuple[int, int] = (-15, -4),
    post: tuple[int, int] = (0, 11),
    *,
    same_segment: bool = True,
    n_boot: int = 0,
    seed: int = 0,
    ci: float = 0.95,
) -> dict:
    """The MTA-style number: mean over events of [mean y over post months - mean y over pre months].

    No comparison routes, so anything that moved all routes (city trends, congestion pricing, seasons)
    is counted as an effect. Months are event times relative to event_month (inclusive windows); only
    usable, non-missing months before ``censor_from`` count, and with ``same_segment`` only months in the
    segment of the base month (or of the event month if the base month is missing). Optional route-cluster
    Bayesian bootstrap (``n_boot``) over events. Returns dict(estimate, se, lo, hi, n_events, per_event).
    """
    routes = (panel[["route"]].astype(str).drop_duplicates()
              .assign(borough="all", first_camera_month=pd.NaT, eligible_control=False))
    prep = _prepare(panel, routes, events)
    ev = prep.ev
    R, T = prep.Y.shape
    rows = []
    for k in range(len(ev)):
        r, b, f, c = (int(ev.at[k, x]) for x in ("r", "b", "f", "c"))
        months = np.arange(prep.t0, prep.t0 + T)
        y, s = prep.Y[r], prep.SEG[r]
        ok = np.isfinite(y) & (months < c)
        if same_segment:
            ref = None
            for mref in (b, f):
                if prep.t0 <= mref < prep.t0 + T and s[mref - prep.t0] >= 0:
                    ref = s[mref - prep.t0]
                    break
            if ref is not None:
                ok &= s == ref
        e = months - f
        in_pre = ok & (e >= pre[0]) & (e <= pre[1])
        in_post = ok & (e >= post[0]) & (e <= post[1])
        pre_m = y[in_pre].mean() if in_pre.any() else np.nan
        post_m = y[in_post].mean() if in_post.any() else np.nan
        rows.append(dict(event_id=ev.at[k, "event_id"], route=ev.at[k, "route"], r=r, n_pre=int(in_pre.sum()),
                         n_post=int(in_post.sum()), pre_mean=pre_m, post_mean=post_m, diff=post_m - pre_m))
    per = pd.DataFrame(rows)
    ok = per["diff"].notna() if len(per) else pd.Series(dtype=bool)
    d = per.loc[ok, "diff"].to_numpy()
    est = float(d.mean()) if len(d) else np.nan
    se = lo = hi = np.nan
    if n_boot > 0 and len(d):
        W = np.random.default_rng(seed).exponential(1.0, size=(n_boot, R))[:, per.loc[ok, "r"].to_numpy()]
        draws = (W @ d) / W.sum(axis=1)
        s_, l_, h_ = _interval(draws[:, None], ci)
        se, lo, hi = float(s_[0]), float(l_[0]), float(h_[0])
    return dict(estimate=est, se=se, lo=lo, hi=hi, n_events=int(len(d)),
                per_event=per.drop(columns="r") if len(per) else per, label="before/after, no comparison routes")


def _demean_two_way(X: np.ndarray, g1: np.ndarray, g2: np.ndarray, tol: float = 1e-11, max_iter: int = 10_000):
    """Residualise the columns of X on two sets of fixed effects by alternating projections."""
    X = X.astype(float, copy=True)
    n1, n2 = g1.max() + 1, g2.max() + 1
    c1 = np.bincount(g1, minlength=n1).astype(float)
    c2 = np.bincount(g2, minlength=n2).astype(float)
    for _ in range(max_iter):
        delta = 0.0
        for g, n, cnt in ((g1, n1, c1), (g2, n2, c2)):
            means = np.stack([np.bincount(g, weights=X[:, j], minlength=n) for j in range(X.shape[1])], axis=1)
            sub = (means / cnt[:, None])[g]
            X -= sub
            delta = max(delta, float(np.abs(sub).max()) if sub.size else 0.0)
        if delta < tol:
            break
    return X


def _twfe(panel, routes, events, *, static, e_min, e_max, ref, borough_month_fe, ci):
    prep = _prepare(panel, routes, events)
    R, T = prep.Y.shape
    ev = prep.ev.sort_values(["r", "f"], kind="stable").drop_duplicates("r")
    f_r = np.full(R, _NEVER)
    c_r = prep.first_cam.copy()  # routes with cameras but no event: drop their camera months
    has_ev = np.zeros(R, bool)
    f_r[ev["r"].to_numpy()] = ev["f"].to_numpy()
    c_r[ev["r"].to_numpy()] = ev["c"].to_numpy()
    has_ev[ev["r"].to_numpy()] = True
    r_idx, t_idx = np.nonzero(np.isfinite(prep.Y))
    month = t_idx + prep.t0
    keep = (has_ev | prep.eligible)[r_idx] & (month < c_r[r_idx])
    r_idx, t_idx, month = r_idx[keep], t_idx[keep], month[keep]
    y = prep.Y[r_idx, t_idx]
    seg = prep.SEG[r_idx, t_idx]
    unit = pd.factorize(r_idx.astype(np.int64) * 100_000 + seg)[0]
    tkey = prep.borough[r_idx].astype(np.int64) * 100_000 + month if borough_month_fe else month
    time = pd.factorize(tkey)[0]
    treated = has_ev[r_idx]
    e = np.where(treated, month - f_r[r_idx], 0)
    if static:
        terms = ["post"]
        X = (treated & (e >= 0)).astype(float)[:, None]
    else:
        E = np.arange(e_min, e_max + 1)
        if ref not in E:
            raise ValueError("ref must be inside [e_min, e_max]")
        eb = np.clip(e, e_min, e_max)
        terms = [int(x) for x in E if x != ref]
        X = np.stack([(treated & (eb == x)).astype(float) for x in terms], axis=1)
    Z = _demean_two_way(np.column_stack([y, X]), unit, time)
    yd, Xd = Z[:, 0], Z[:, 1:]
    beta, *_ = np.linalg.lstsq(Xd, yd, rcond=None)
    u = yd - Xd @ beta
    # cluster-robust (by route) variance
    XtX_inv = np.linalg.pinv(Xd.T @ Xd)
    G = np.unique(r_idx)
    scores = np.zeros((R, Xd.shape[1]))
    np.add.at(scores, r_idx, Xd * u[:, None])
    meat = scores.T @ scores
    n, k = Xd.shape
    adj = len(G) / max(len(G) - 1, 1) * (n - 1) / max(n - k, 1)
    V = adj * XtX_inv @ meat @ XtX_inv
    se = np.sqrt(np.clip(np.diag(V), 0, None))
    z = NormalDist().inv_cdf(0.5 + ci / 2)
    return terms, beta, se, z, int(n), int(has_ev.sum())


def twfe_event_study(panel, routes, events, *, e_min: int = -24, e_max: int = 24, ref: int = -1,
                     borough_month_fe: bool = False, ci: float = 0.95) -> pd.DataFrame:
    """BIASED COMPARISON: plain two-way fixed-effects event-study regression, for contrast only.

    y on route(-segment) fixed effects, month fixed effects (or borough-by-month with ``borough_month_fe``)
    and event-time dummies for e in [e_min, e_max] except ``ref``, with event times beyond the window binned
    into the end dummies. Each treated route uses its earliest event in ``events`` and its months from that
    event's ``censor_from`` on are dropped; routes with cameras but no event are dropped from their camera
    month on; never-treated routes enter only if ``eligible_control``. Under staggered starts with effects
    that change over time or differ by start date, already-treated routes act as controls and the
    coefficients are biased. Normal-approximation intervals from route-clustered standard errors.
    """
    terms, beta, se, z, n, n_tr = _twfe(panel, routes, events, static=False, e_min=e_min, e_max=e_max, ref=ref,
                                       borough_month_fe=borough_month_fe, ci=ci)
    out = pd.DataFrame(dict(e=terms, coef=beta, se=se))
    out = pd.concat([out, pd.DataFrame(dict(e=[ref], coef=[0.0], se=[np.nan]))]).sort_values("e")
    out["lo"], out["hi"] = out["coef"] - z * out["se"], out["coef"] + z * out["se"]
    out["label"] = TWFE_LABEL
    out.attrs.update(n_obs=n, n_treated_routes=n_tr, label=TWFE_LABEL)
    return out.reset_index(drop=True)


def twfe_static(panel, routes, events, *, borough_month_fe: bool = False, ci: float = 0.95) -> dict:
    """BIASED COMPARISON: static two-way fixed-effects DiD (one post-start dummy), for contrast only.

    Same sample and fixed effects as :func:`twfe_event_study`, with a single dummy for e >= 0.
    Returns dict(coef, se, lo, hi, n_obs, n_treated_routes, label).
    """
    _, beta, se, z, n, n_tr = _twfe(panel, routes, events, static=True, e_min=0, e_max=0, ref=0,
                                    borough_month_fe=borough_month_fe, ci=ci)
    return dict(coef=float(beta[0]), se=float(se[0]), lo=float(beta[0] - z * se[0]), hi=float(beta[0] + z * se[0]),
                n_obs=n, n_treated_routes=n_tr, label=TWFE_LABEL)
