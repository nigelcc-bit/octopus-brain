"""Public crypto fetcher (mempool.space, no key).

Docs: https://mempool.space/docs/api/rest (JS-rendered; text checked 2026-12-01 in the
      site's API-docs bundle).

Price:  GET https://mempool.space/api/v1/historical-price?currency=USD
        "Returns bitcoin historical price denominated in main currencies. Available
        query parameters: currency, timestamp. If no parameter is provided, the full
        price history for all currencies is returned."
        Response: {"prices": [{"time": unix seconds, "USD": price}, ...]} (newest first,
        weekly granularity early in history, intraday recently).
        Daily value = last observation of each UTC day.

Fees:   GET https://mempool.space/api/v1/mining/blocks/fee-rates/:timePeriod
        timePeriod in 24h, 3d, 1w, 1m, 3m, 6m, 1y, 2y, 3y.
        Response: [{"avgHeight", "timestamp" (unix s), "avgFee_0", "avgFee_10", "avgFee_25",
        "avgFee_50", "avgFee_75", "avgFee_90", "avgFee_100"}], oldest first.
        "For other time periods [than 24h/3d/1w], percentiles are averages."
        Daily value = median of the chosen percentile field within each UTC day.
        Units: feerate (the docs do not state units; mempool reports feerates in sat/vB).

source_params:
  endpoint: historical_price | fee_rates   (default historical_price)
  currency: USD                            (historical_price)
  field: avgFee_50                         (fee_rates)
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pandas as pd

from octopus.fetchers.base import FetchError, http_get
from octopus.schema import Indicator

BASE = "https://mempool.space/api/v1"
FEE_FIELDS = {f"avgFee_{p}" for p in (0, 10, 25, 50, 75, 90, 100)}
PERIODS = [("1m", 28), ("3m", 88), ("6m", 180), ("1y", 360), ("2y", 725), ("3y", 1090)]


def _utc_day_index(seconds: pd.Series) -> pd.DatetimeIndex:
    ts = pd.to_datetime(seconds.astype("int64"), unit="s", utc=True)
    return pd.DatetimeIndex(ts.dt.tz_localize(None).dt.normalize())


def parse_price(payload: dict[str, Any], currency: str = "USD") -> pd.Series:
    prices = payload.get("prices")
    if not isinstance(prices, list):
        raise FetchError("mempool historical-price response has no 'prices' list")
    df = pd.DataFrame(prices)
    if df.empty:
        return pd.Series(dtype=float)
    if not {"time", currency} <= set(df.columns):
        raise FetchError(f"mempool prices missing 'time'/{currency!r}")
    df = df.sort_values("time")
    s = pd.Series(df[currency].astype(float).to_numpy(), index=_utc_day_index(df["time"]))
    s = s[s > 0]
    return s.groupby(level=0).last()


def parse_fees(payload: list[dict[str, Any]], field: str = "avgFee_50") -> pd.Series:
    if field not in FEE_FIELDS:
        raise FetchError(f"unknown fee field {field!r}")
    if not isinstance(payload, list):
        raise FetchError("mempool fee-rates response is not a list")
    df = pd.DataFrame(payload)
    if df.empty:
        return pd.Series(dtype=float)
    if not {"timestamp", field} <= set(df.columns):
        raise FetchError(f"mempool fee-rates missing 'timestamp'/{field!r}")
    s = pd.Series(df[field].astype(float).to_numpy(), index=_utc_day_index(df["timestamp"]))
    return s.groupby(level=0).median()


def period_for(since: dt.date | None, today: dt.date) -> str:
    if since is None:
        return "3y"
    age = (today - since).days
    for p, days in PERIODS:
        if age <= days:
            return p
    return "3y"


def fetch(ind: Indicator, since: dt.date | None = None, today: dt.date | None = None) -> pd.Series:
    today = today or dt.datetime.now(dt.UTC).date()
    sp = ind.source_params
    endpoint = sp.get("endpoint", "historical_price")
    if endpoint == "historical_price":
        cur = sp.get("currency", "USD")
        s = parse_price(http_get(f"{BASE}/historical-price", params={"currency": cur}).json(), cur)
    elif endpoint == "fee_rates":
        p = period_for(since, today)
        s = parse_fees(
            http_get(f"{BASE}/mining/blocks/fee-rates/{p}").json(), sp.get("field", "avgFee_50")
        )
    else:
        raise FetchError(f"unknown crypto_public endpoint {endpoint!r}")
    # Drop the current UTC day: it is not complete yet.
    s = s[s.index < pd.Timestamp(today)]
    if since:
        s = s[s.index >= pd.Timestamp(since)]
    return s
