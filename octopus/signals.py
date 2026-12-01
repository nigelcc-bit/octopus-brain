"""Signal rules for checklist_scorecard. Each returns a boolean series (NA where
not computable) on the input's index. Every signal is a rule defined here, in code.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pandas as pd

SignalFn = Callable[[pd.Series, dict[str, Any]], pd.Series]
SIGNALS: dict[str, SignalFn] = {}


def register(fn: SignalFn) -> SignalFn:
    SIGNALS[fn.__name__] = fn
    return fn


def _b(cond: pd.Series, valid: pd.Series) -> pd.Series:
    out = cond.astype("boolean")
    out[~valid] = pd.NA
    return out


@register
def at_or_above(s: pd.Series, p: dict[str, Any]) -> pd.Series:
    return _b(s >= float(p["level"]), s.notna())


@register
def below(s: pd.Series, p: dict[str, Any]) -> pd.Series:
    return _b(s < float(p["level"]), s.notna())


@register
def rising(s: pd.Series, p: dict[str, Any]) -> pd.Series:
    """Above its value ``lookback`` observations earlier (default 5)."""
    d = s - s.shift(int(p.get("lookback", 5)))
    return _b(d > 0, d.notna())
