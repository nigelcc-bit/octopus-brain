"""FRED API fetcher.

Endpoint: GET https://api.stlouisfed.org/fred/series/observations
Docs:     https://fred.stlouisfed.org/docs/api/fred/series_observations.html
Params:   series_id, api_key (required), file_type=json, observation_start=YYYY-MM-DD
Response: {"observations": [{"date": "YYYY-MM-DD", "value": "1.23", ...}, ...]}
Missing values are non-numeric strings (FRED uses "."); they are dropped.
Key:      FRED_API_KEY environment variable.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pandas as pd

from octopus.fetchers.base import FetchError, http_get, require_env
from octopus.schema import Indicator

URL = "https://api.stlouisfed.org/fred/series/observations"


def parse(payload: dict[str, Any]) -> pd.Series:
    obs = payload.get("observations")
    if not isinstance(obs, list):
        raise FetchError("FRED response has no 'observations' list")
    if not obs:
        return pd.Series(dtype=float)
    df = pd.DataFrame(obs)
    if not {"date", "value"} <= set(df.columns):
        raise FetchError("FRED observations missing 'date'/'value'")
    s = pd.Series(
        pd.to_numeric(df["value"], errors="coerce").to_numpy(),
        index=pd.to_datetime(df["date"], format="%Y-%m-%d"),
        dtype=float,
    )
    return s.dropna().sort_index()


def fetch(ind: Indicator, since: dt.date | None = None, today: dt.date | None = None) -> pd.Series:
    params = {
        "series_id": ind.source_id,
        "api_key": require_env("FRED_API_KEY"),
        "file_type": "json",
    }
    if since:
        params["observation_start"] = since.isoformat()
    r = http_get(URL, params=params)
    try:
        payload = r.json()
    except ValueError as e:
        raise FetchError("FRED response is not JSON") from e
    return parse(payload)
