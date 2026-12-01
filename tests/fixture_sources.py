"""Offline fetchers backed by tests/fixtures (recorded public data) or synthetic data.

Licensed series (SP500, BAMLH0A0HYM2, Massive) are never recorded: they get a
deterministic synthetic random walk so the public repo holds no licensed values.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from octopus.fetchers import crypto_public, fred, nyfed_acm
from octopus.schema import Source

FIX = Path(__file__).parent / "fixtures"
RECORDED_FRED = {"DGS10", "DGS2", "T10YIE", "THREEFYTP10", "NFCI"}


def synthetic(seed: int, start="2016-12-01", end="2026-11-30", level=100.0, vol=0.01):
    idx = pd.bdate_range(start, end)
    rng = np.random.default_rng(seed)
    return pd.Series(level * np.exp(np.cumsum(rng.normal(0, vol, len(idx)))), index=idx)


def fred_fixture(ind, since=None, today=None):
    if ind.source_id in RECORDED_FRED:
        s = fred.parse(json.loads((FIX / "fred" / f"{ind.source_id}.json").read_text()))
    else:
        s = synthetic(sum(map(ord, ind.source_id)))
    return s[s.index >= pd.Timestamp(since)] if since else s


def acm_fixture(ind, since=None, today=None):
    s = nyfed_acm.parse(pd.read_csv(FIX / "nyfed" / "acm_daily.csv"), ind.source_id)
    return s[s.index >= pd.Timestamp(since)] if since else s


def crypto_fixture(ind, since=None, today=None):
    if ind.source_params.get("endpoint") == "fee_rates":
        s = crypto_public.parse_fees(
            json.loads((FIX / "mempool" / "fee_rates_1m.json").read_text()),
            ind.source_params.get("field", "avgFee_50"),
        )
    else:
        s = crypto_public.parse_price(
            json.loads((FIX / "mempool" / "historical_price_usd.json").read_text())
        )
    if today:  # the live fetcher drops the incomplete current UTC day
        s = s[s.index < pd.Timestamp(today)]
    return s[s.index >= pd.Timestamp(since)] if since else s


def massive_fixture(ind, since=None, today=None):
    s = synthetic(7, start="2023-02-14", level=4000)
    return s[s.index >= pd.Timestamp(since)] if since else s


FIXTURE_FETCHERS = {
    Source.fred: fred_fixture,
    Source.nyfed_acm: acm_fixture,
    Source.crypto_public: crypto_fixture,
    Source.massive: massive_fixture,
}
