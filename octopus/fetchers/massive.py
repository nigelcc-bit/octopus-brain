"""Massive (formerly Polygon.io) aggregates fetcher. LICENSED: vault only.

Endpoint: GET https://api.massive.com/v2/aggs/ticker/{ticker}/range/1/day/{from}/{to}
Docs:     https://massive.com/docs/rest/indices/aggregates/custom-bars
          https://massive.com/docs/rest/stocks/aggregates/custom-bars
          https://massive.com/docs/rest/quickstart (auth)
Auth:     "Authorization: Bearer <key>" header (the key never appears in a URL).
Params:   adjusted=true, sort=asc, limit=50000
Response: {"status": "OK", "results": [{"t": ms epoch (window start, ET), "c": close, ...}],
           "next_url": optional, follow with the same header}
History (docs, 2026-12-01): indices data starts 2023-02-14; stocks history depends on plan.
Key:      MASSIVE_API_KEY environment variable.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pandas as pd

from octopus.fetchers.base import FetchError, http_get, require_env
from octopus.schema import Indicator

BASE = "https://api.massive.com"
MAX_PAGES = 50


def parse(payload: dict[str, Any]) -> pd.Series:
    status = payload.get("status")
    if status not in ("OK", "DELAYED"):
        raise FetchError(f"Massive status {status!r}")
    res = payload.get("results") or []
    if not res:
        return pd.Series(dtype=float)
    df = pd.DataFrame(res)
    if not {"t", "c"} <= set(df.columns):
        raise FetchError("Massive results missing 't'/'c'")
    # t is the window start in ms; daily bars are anchored to US/Eastern midnight.
    ts = pd.to_datetime(df["t"], unit="ms", utc=True).dt.tz_convert("America/New_York")
    idx = pd.DatetimeIndex(ts.dt.tz_localize(None).dt.normalize())
    s = pd.Series(df["c"].astype(float).to_numpy(), index=idx)
    return s.sort_index()


def fetch(ind: Indicator, since: dt.date | None = None, today: dt.date | None = None) -> pd.Series:
    key = require_env("MASSIVE_API_KEY")
    headers = {"Authorization": f"Bearer {key}"}
    start = (since or dt.date(2000, 1, 1)).isoformat()
    end = (today or dt.date.today()).isoformat()
    url = f"{BASE}/v2/aggs/ticker/{ind.source_id}/range/1/day/{start}/{end}"
    params: dict[str, Any] | None = {"adjusted": "true", "sort": "asc", "limit": 50000}
    parts = []
    for _ in range(MAX_PAGES):
        r = http_get(url, params=params, headers=headers)
        payload = r.json()
        parts.append(parse(payload))
        nxt = payload.get("next_url")
        if not nxt:
            break
        url, params = nxt, None
    else:
        raise FetchError(f"Massive pagination exceeded {MAX_PAGES} pages")
    parts = [p for p in parts if len(p)]
    if not parts:
        return pd.Series(dtype=float)
    s = pd.concat(parts).sort_index()
    return s[~s.index.duplicated(keep="last")]
