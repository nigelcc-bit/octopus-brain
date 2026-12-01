"""Display formatting for the site. Never used for JSON: the API keeps raw values.

Rules, keyed on an indicator's ``units`` (case-insensitive) unless
``display_suffix`` overrides the suffix:

- "percent"            -> 0.61%      changes and gaps in basis points: "+12 bp"
- "percentage points"  -> 0.25 pp    changes and gaps in basis points
- "usd"                -> $59,258    changes as percent: "+3.2%"
- "index..."           -> bare number
- anything else        -> number + " " + units (e.g. "2.0 sat/vB")

Precision comes from ``Indicator.decimals`` (default 2). Thousands separators
are always used. The minus sign is U+2212 for display.
"""

from __future__ import annotations

import math

MINUS = "−"
BP_UNITS = {"percent", "percentage points"}


def _norm(units: str | None) -> str:
    return (units or "").strip().lower()


def is_bp_units(units: str | None) -> bool:
    return _norm(units) in BP_UNITS


def suffix_for(units: str | None, override: str | None = None) -> str:
    if override is not None:
        return override
    u = _norm(units)
    if u == "percent":
        return "%"
    if u == "percentage points":
        return " pp"
    if u == "usd" or u.startswith("index") or u == "":
        return ""
    return f" {units}"


def _num(v: float, decimals: int, sign: bool = False) -> str:
    s = f"{abs(v):,.{decimals}f}"
    if v < 0 and float(s.replace(",", "")) != 0:
        return MINUS + s
    if sign:
        return "+" + s if v > 0 and float(s.replace(",", "")) != 0 else "±" + s
    return s


def format_value(
    v: float | None, units: str | None, decimals: int = 2, suffix: str | None = None
) -> str:
    """0.611 percent -> "0.61%"; 59258.4 USD (0 dp) -> "$59,258"; -0.444 index -> "−0.44"."""
    if v is None or (isinstance(v, float) and not math.isfinite(v)):
        return "n/a"
    if _norm(units) == "usd" and suffix is None:
        body = f"{abs(v):,.{decimals}f}"
        return (MINUS if v < 0 else "") + "$" + body
    return _num(v, decimals) + suffix_for(units, suffix)


def format_bp(diff_in_units: float | None) -> str:
    """A difference in percent (or percentage points) shown in signed basis points."""
    if diff_in_units is None or not math.isfinite(diff_in_units):
        return "n/a"
    bp = diff_in_units * 100.0
    return _num(bp, 0, sign=True) + " bp"


def format_change(
    old: float | None,
    new: float | None,
    units: str | None,
    decimals: int = 2,
    suffix: str | None = None,
) -> str:
    """Signed change from old to new, in the natural unit for the series."""
    if old is None or new is None or not (math.isfinite(old) and math.isfinite(new)):
        return "n/a"
    if is_bp_units(units):
        return format_bp(new - old)
    if _norm(units) == "usd":
        if old == 0:
            return "n/a"
        return _num((new / old - 1.0) * 100.0, 1, sign=True) + "%"
    return _num(new - old, decimals, sign=True) + suffix_for(units, suffix)


def format_gap(gap: float | None, units: str | None, decimals: int = 2) -> str:
    """Signed value-minus-threshold: bp for percent-like units, else plain signed number."""
    if gap is None or not math.isfinite(gap):
        return "n/a"
    if is_bp_units(units):
        return format_bp(gap)
    return _num(gap, decimals, sign=True)
