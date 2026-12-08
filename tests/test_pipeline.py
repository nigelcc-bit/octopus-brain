import datetime as dt
from pathlib import Path

import pandas as pd
import pytest

from octopus.fetchers import FetchError
from octopus.pipeline import run_fetch
from octopus.schema import Source
from octopus.store import Store
from tests.conftest import repo_config
from tests.fixture_sources import FIXTURE_FETCHERS

ROOT = Path(__file__).resolve().parents[1]
TODAY = dt.date(2026, 12, 1)


@pytest.fixture
def reg():
    return repo_config()


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "public", tmp_path / "vault")


def test_full_offline_run(reg, store):
    series, runs = run_fetch(reg, store, TODAY, fetchers=FIXTURE_FETCHERS)
    assert {r.status for r in runs.values()} <= {"ok", "stale"}
    assert runs["dgs10"].status == "ok" and runs["dgs10"].last_date == "2026-11-27"
    # derived = dgs10 - dgs2 on common dates (2026-11-27: 4.94 - 4.69 = 0.25)
    assert series["ust_10s2s"].loc["2026-11-27"] == pytest.approx(0.25)
    # The fee fixture was recorded on 2026-12-01 and covers ~1 month.
    assert runs["btc_fee_p50"].status == "ok"


def test_failure_keeps_last_good_and_continues(reg, store):
    run_fetch(reg, store, TODAY, fetchers=FIXTURE_FETCHERS)
    before = store.read_series(reg.indicators["acm_tp10"])

    def broken(ind, since=None, today=None):
        raise FetchError("HTTP 503")

    f = {**FIXTURE_FETCHERS, Source.nyfed_acm: broken}
    series, runs = run_fetch(reg, store, TODAY + dt.timedelta(days=1), fetchers=f)
    r = runs["acm_tp10"]
    assert r.status == "failed" and "503" in r.error
    assert not r.usable
    pd.testing.assert_series_equal(series["acm_tp10"], before, check_freq=False)
    pd.testing.assert_series_equal(
        store.read_series(reg.indicators["acm_tp10"]), before, check_freq=False
    )
    assert runs["dgs10"].status == "ok"  # others continue


def test_crash_in_fetcher_is_isolated(reg, store):
    def crash(ind, since=None, today=None):
        raise ZeroDivisionError

    f = {**FIXTURE_FETCHERS, Source.crypto_public: crash}
    _, runs = run_fetch(reg, store, TODAY, fetchers=f)
    assert runs["btc_usd"].status == "failed" and runs["btc_usd"].error == "ZeroDivisionError"
    assert runs["dgs10"].status == "ok"


def test_empty_fetch_is_failure(reg, store):
    f = {
        **FIXTURE_FETCHERS,
        Source.nyfed_acm: lambda ind, since=None, today=None: pd.Series(dtype=float),
    }
    _, runs = run_fetch(reg, store, TODAY, fetchers=f)
    assert runs["acm_tp10"].status == "failed" and runs["acm_tp10"].error == "empty fetch"


def test_incremental_since_and_merge(reg, store):
    run_fetch(reg, store, TODAY, fetchers=FIXTURE_FETCHERS)
    seen = {}

    def fred_new(ind, since=None, today=None):
        seen[ind.id] = since
        return pd.Series([5.0], index=[pd.Timestamp("2026-11-30")])

    f = {**FIXTURE_FETCHERS, Source.fred: fred_new}
    series, runs = run_fetch(reg, store, TODAY, fetchers=f, only={"dgs10"})
    # last obs 2026-11-27 minus 14 days overlap
    assert seen["dgs10"] == dt.date(2026, 11, 13)
    assert runs["dgs10"].new_obs == 1
    assert series["dgs10"].iloc[-1] == 5.0
    assert series["dgs10"].loc["2026-11-27"] == pytest.approx(4.94)


def test_stale_flag(reg, store):
    _, runs = run_fetch(reg, store, dt.date(2027, 1, 15), fetchers=FIXTURE_FETCHERS)
    assert runs["dgs10"].status == "stale"
    assert "days old" in runs["dgs10"].error
    # derived from stale inputs is stale too
    assert runs["ust_10s2s"].status == "stale"


def test_future_dates_dropped(reg, store):
    f = {
        **FIXTURE_FETCHERS,
        Source.nyfed_acm: lambda ind, since=None, today=None: pd.Series(
            [1.0, 2.0], index=pd.to_datetime(["2026-11-30", "2026-12-05"])
        ),
    }
    series, _ = run_fetch(reg, store, TODAY, fetchers=f, only={"acm_tp10"})
    assert series["acm_tp10"].index[-1] == pd.Timestamp("2026-11-30")


def test_series_csv_round_trips_exactly(tmp_path):
    """Values written then read back are bit-identical (no float_precision option)."""
    import numpy as np

    from octopus.schema import Indicator
    from octopus.store import read_series_csv

    ind = Indicator.model_validate(
        dict(
            id="x",
            name="X",
            source="fred",
            source_id="X",
            tier=1,
            visibility="public",
            frequency="daily",
            units="x",
        )
    )
    rng = np.random.default_rng(3)
    vals = np.concatenate(
        [
            rng.normal(size=500) * 10.0 ** rng.integers(-8, 8, 500),
            [100.70694924330125, 0.1 + 0.2, 4.94, -0.0, 1e-300, 5e-324],
        ]
    )
    s = pd.Series(vals, index=pd.bdate_range("2020-01-01", periods=len(vals)))
    store = Store(tmp_path / "p", tmp_path / "v")
    store.write_series(ind, s)
    back = read_series_csv(store.series_path(ind))
    assert back.to_numpy().tobytes() == s.to_numpy().tobytes()
    assert (back.index == s.index).all()
