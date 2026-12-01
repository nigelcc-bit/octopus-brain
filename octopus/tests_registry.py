"""Hypothesis test functions.

Each test takes a DataFrame (one column per indicator id, DatetimeIndex of
sessions, already aligned) plus the hypothesis params, and returns a
DataFrame indexed like the input with two columns:

- ``condition``: True/False where the rule could be computed, <NA> where an
  input was missing (the evaluator turns <NA> into an ``error`` status).
- ``value``: the headline number shown on cards and charts.

Whether ``condition == True`` is a breach depends on the hypothesis's
``threshold_direction`` (see octopus.status).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np
import pandas as pd

TestFn = Callable[[pd.DataFrame, list[str], dict[str, Any]], pd.DataFrame]
TESTS: dict[str, TestFn] = {}


def register(fn: TestFn) -> TestFn:
    TESTS[fn.__name__] = fn
    return fn


def _out(cond: pd.Series, value: pd.Series, valid: pd.Series) -> pd.DataFrame:
    c = cond.astype("boolean")
    c[~valid] = pd.NA
    return pd.DataFrame({"condition": c, "value": value.astype(float)})


@register
def breakeven_rising_with_yield(
    df: pd.DataFrame, cols: list[str], params: dict[str, Any]
) -> pd.DataFrame:
    """True when breakeven >= level AND the nominal yield is rising.

    cols = [breakeven, nominal_yield]. "Rising" means the nominal yield is
    higher than ``rising_lookback`` sessions earlier (default 5).
    """
    be, y = df[cols[0]], df[cols[1]]
    level = float(params["level"])
    lb = int(params.get("rising_lookback", 5))
    dy = y - y.shift(lb)
    valid = be.notna() & dy.notna()
    return _out((be >= level) & (dy > 0), be, valid)


@register
def all_at_or_above(df: pd.DataFrame, cols: list[str], params: dict[str, Any]) -> pd.DataFrame:
    """True when every column is >= its level. params.levels aligns with cols.

    value = the smallest margin (col - level), so value >= 0 <=> condition.
    """
    levels = [float(x) for x in params["levels"]]
    if len(levels) != len(cols):
        raise ValueError("all_at_or_above: params.levels must match indicators")
    margins = pd.concat([df[c] - lv for c, lv in zip(cols, levels, strict=True)], axis=1)
    valid = margins.notna().all(axis=1)
    m = margins.min(axis=1)
    return _out(m >= 0, m, valid)


@register
def level_at_or_above(df: pd.DataFrame, cols: list[str], params: dict[str, Any]) -> pd.DataFrame:
    """True when the single series is >= params.level."""
    s = df[cols[0]]
    return _out(s >= float(params["level"]), s, s.notna())


def rolling_r2(y: pd.Series, x: pd.Series, window: int) -> pd.Series:
    """R^2 of a univariate OLS of daily changes of y on daily changes of x.

    For a regression with intercept and one regressor, R^2 = corr(dy, dx)^2.
    Requires a full window of paired non-missing changes.
    """
    dy, dx = y.diff(), x.diff()
    pair = pd.concat([dy, dx], axis=1).dropna()
    r = pair.iloc[:, 0].rolling(window, min_periods=window).corr(pair.iloc[:, 1])
    return (r**2).reindex(y.index)


@register
def rolling_r2_below(df: pd.DataFrame, cols: list[str], params: dict[str, Any]) -> pd.DataFrame:
    """True when rolling R^2 of d(cols[0]) on d(cols[1]) is below params.level.

    params.window: sessions in the rolling window (default 60).
    """
    window = int(params.get("window", 60))
    r2 = rolling_r2(df[cols[0]], df[cols[1]], window)
    return _out(r2 < float(params["level"]), r2, r2.notna() & np.isfinite(r2))
