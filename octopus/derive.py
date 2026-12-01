"""Tier 2 derived (rebuilt proxy) series.

A derived indicator lists ``derived_from`` (indicator ids) and ``derive_fn``
(a key of DERIVE_FNS). Each function receives the input series in the same
order as ``derived_from`` and returns one series.
"""

from __future__ import annotations

from collections.abc import Callable

import pandas as pd

DeriveFn = Callable[..., pd.Series]
DERIVE_FNS: dict[str, DeriveFn] = {}


def register(fn: DeriveFn) -> DeriveFn:
    DERIVE_FNS[fn.__name__] = fn
    return fn


def _align(*series: pd.Series) -> list[pd.Series]:
    df = pd.concat(series, axis=1, join="inner")
    return [df.iloc[:, i] for i in range(df.shape[1])]


@register
def spread(a: pd.Series, b: pd.Series) -> pd.Series:
    """a - b on common dates (e.g. 10y minus 2y)."""
    a, b = _align(a, b)
    return (a - b).rename(None)


@register
def ratio(a: pd.Series, b: pd.Series) -> pd.Series:
    """a / b on common dates."""
    a, b = _align(a, b)
    return (a / b).rename(None)
