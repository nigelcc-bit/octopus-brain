"""Data fetchers, one module per source.

Every fetcher implements ``fetch(indicator, since) -> pd.Series`` returning a
float series on a tz-naive DatetimeIndex (one row per observation date),
sorted, without NaNs. ``since`` is a date to fetch from (inclusive) or None for
full history. Fetchers raise FetchError on any failure; they never return a
partial series silently.
"""

from __future__ import annotations

from collections.abc import Callable

from octopus.fetchers.base import FetchError
from octopus.schema import Source


def get_fetcher(source: Source) -> Callable:
    if source == Source.fred:
        from octopus.fetchers.fred import fetch
    elif source == Source.nyfed_acm:
        from octopus.fetchers.nyfed_acm import fetch
    elif source == Source.massive:
        from octopus.fetchers.massive import fetch
    elif source == Source.crypto_public:
        from octopus.fetchers.crypto_public import fetch
    else:
        raise FetchError(f"no fetcher for source {source}")
    return fetch


__all__ = ["FetchError", "get_fetcher"]
