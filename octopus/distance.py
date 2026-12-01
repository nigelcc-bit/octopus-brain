"""Distance to trigger, per hypothesis rule term.

For every rule input (or derived rule quantity, such as R²), a *term* reports the
latest available value, the threshold, the comparison that triggers, and the
signed gap ``value - threshold``. Each term uses its own series' latest
observation (inputs can have different publication lags). Rules built on an
aligned pair (R²) use the latest aligned session.

This is computed for every hypothesis regardless of status, including
``pending`` ones, so a card always shows how far each input is from its trigger.
It is a description of the latest data, not an evaluation: status still comes
only from evaluations at the hypothesis's cadence.

Output (raw, unrounded; JSON-safe):

    {"as_of": "YYYY-MM-DD" | None, "trigger_requires": "all", "inverted": bool,
     "terms": [{"label", "indicator", "units", "value", "as_of", "threshold",
                "trigger_if", "gap", "gap_bp", "triggered", "gauge_span", "note"}]}

``gap_bp`` is ``gap * 100`` when the term's units are percent or percentage
points, else None. ``triggered`` is whether this term's own condition holds now.
``inverted`` is True for ``breach_if_false`` hypotheses (the breach is the rule
NOT holding).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

import pandas as pd

from octopus.fmt import is_bp_units
from octopus.schema import Hypothesis, Indicator
from octopus.tests_registry import expanding_r2, rolling_r2

# Gauge half-width (value distance from threshold at which the dot hits the edge).
SPAN_LEVEL_BP = 1.0  # 100 bp for percent levels
SPAN_RISING_BP = 0.25  # 25 bp for "rising" comparisons
SPAN_R2 = 0.25

OPS: dict[str, Callable[[float, float], bool]] = {
    ">=": lambda v, t: v >= t,
    ">": lambda v, t: v > t,
    "<": lambda v, t: v < t,
}

DistanceFn = Callable[
    [dict[str, pd.Series], list[str], dict[str, Any], dict[str, Indicator]], list[dict]
]
DISTANCES: dict[str, DistanceFn] = {}


def register(name: str):
    def deco(fn: DistanceFn) -> DistanceFn:
        DISTANCES[name] = fn
        return fn

    return deco


def _last(s: pd.Series | None) -> tuple[float | None, str | None]:
    if s is None:
        return None, None
    s = s.dropna()
    if s.empty:
        return None, None
    return float(s.iloc[-1]), s.index[-1].date().isoformat()


def term(
    label: str,
    indicator: str | None,
    units: str,
    value: float | None,
    as_of: str | None,
    threshold: float | None,
    trigger_if: str,
    gauge_span: float,
    note: str = "",
) -> dict[str, Any]:
    ok = value is not None and threshold is not None and math.isfinite(value)
    gap = (value - threshold) if ok else None
    return {
        "label": label,
        "indicator": indicator,
        "units": units,
        "value": value,
        "as_of": as_of,
        "threshold": threshold,
        "trigger_if": trigger_if,
        "gap": gap,
        "gap_bp": gap * 100.0 if (gap is not None and is_bp_units(units)) else None,
        "triggered": OPS[trigger_if](value, threshold) if ok else None,
        "gauge_span": gauge_span,
        "note": note,
    }


def _label(ind: Indicator) -> str:
    """Short display label from the indicator id: kw_tp10 -> "KW TP10"."""
    return ind.id.replace("_", " ").upper()


def _level_span(units: str) -> float:
    return SPAN_LEVEL_BP if is_bp_units(units) else 1.0


@register("breakeven_rising_with_yield")
def _breakeven(series, cols, params, inds):
    be, y = inds[cols[0]], inds[cols[1]]
    v, d = _last(series.get(cols[0]))
    lb = int(params.get("rising_lookback", 5))
    ys = series.get(cols[1])
    yv, yd, prev = None, None, None
    if ys is not None:
        ys = ys.dropna()
        if len(ys) > lb:
            yv, yd = float(ys.iloc[-1]), ys.index[-1].date().isoformat()
            prev = float(ys.iloc[-1 - lb])
    return [
        term(
            _label(be), be.id, be.units, v, d, float(params["level"]), ">=", _level_span(be.units)
        ),
        term(
            f"{_label(y)} vs {lb} sessions earlier",
            y.id,
            y.units,
            yv,
            yd,
            prev,
            ">",
            SPAN_RISING_BP if is_bp_units(y.units) else 1.0,
            note=f"rising = above its level {lb} sessions earlier",
        ),
    ]


@register("all_at_or_above")
def _all_at_or_above(series, cols, params, inds):
    out = []
    for c, lv in zip(cols, params["levels"], strict=True):
        v, d = _last(series.get(c))
        out.append(
            term(
                _label(inds[c]), c, inds[c].units, v, d, float(lv), ">=", _level_span(inds[c].units)
            )
        )
    return out


@register("level_at_or_above")
def _level(series, cols, params, inds):
    v, d = _last(series.get(cols[0]))
    i = inds[cols[0]]
    return [
        term(_label(i), i.id, i.units, v, d, float(params["level"]), ">=", _level_span(i.units))
    ]


def _aligned(series, cols) -> pd.DataFrame | None:
    if any(series.get(c) is None or series[c].dropna().empty for c in cols):
        return None
    return pd.concat([series[c].rename(c) for c in cols], axis=1, join="inner").sort_index()


@register("rolling_r2_below")
def _rolling_r2(series, cols, params, inds):
    window = int(params.get("window", 60))
    df = _aligned(series, cols)
    v, d = (None, None) if df is None else _last(rolling_r2(df[cols[0]], df[cols[1]], window))
    lab = f"{window}-session R² of Δ{_label(inds[cols[0]])} on Δ{_label(inds[cols[1]])}"
    return [term(lab, None, "R²", v, d, float(params["level"]), "<", SPAN_R2)]


@register("expanding_r2_below")
def _expanding_r2(series, cols, params, inds):
    start = pd.Timestamp(params["start"])
    min_obs = int(params.get("min_obs", 20))
    lab = (
        f"R² of Δ{_label(inds[cols[0]])} on Δ{_label(inds[cols[1]])} "
        f"since {start.date().isoformat()}"
    )
    df = _aligned(series, cols)
    if df is None:
        return [
            term(lab, None, "R²", None, None, float(params["level"]), "<", SPAN_R2, note="no data")
        ]
    r2, n = expanding_r2(df[cols[0]], df[cols[1]], start)
    have = int(n.iloc[-1]) if len(n) else 0
    if have < min_obs:
        return [
            term(
                lab,
                None,
                "R²",
                None,
                None,
                float(params["level"]),
                "<",
                SPAN_R2,
                note=f"warm-up: {have}/{min_obs} daily changes since {start.date().isoformat()}",
            )
        ]
    v, d = _last(r2)
    return [
        term(
            lab,
            None,
            "R²",
            v,
            d,
            float(params["level"]),
            "<",
            SPAN_R2,
            note=f"{have} daily changes",
        )
    ]


def compute_distance(
    h: Hypothesis, series: dict[str, pd.Series], indicators: dict[str, Indicator]
) -> dict[str, Any]:
    fn = DISTANCES.get(h.test)
    terms = fn(series, list(h.indicators), h.params, indicators) if fn else []
    dates = [t["as_of"] for t in terms if t["as_of"]]
    return {
        "as_of": max(dates) if dates else None,
        "trigger_requires": "all",
        "inverted": h.threshold_direction == "breach_if_false",
        "terms": terms,
    }
