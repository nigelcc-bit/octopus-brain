import datetime as dt
import json
from pathlib import Path

import pandas as pd
import pytest
import requests

from octopus.fetchers import FetchError, base, crypto_public, fred, massive, nyfed_acm
from octopus.schema import Indicator

FIX = Path(__file__).parent / "fixtures"


def ind(**kw):
    d = dict(
        id="x",
        name="X",
        source="fred",
        source_id="DGS10",
        tier=1,
        visibility="public",
        frequency="daily",
        units="percent",
    )
    d.update(kw)
    return Indicator.model_validate(d)


def test_fred_parse_recorded_fixture():
    s = fred.parse(json.loads((FIX / "fred/DGS10.json").read_text()))
    assert s.index.is_monotonic_increasing
    assert s.notna().all()
    assert s.index[0] == pd.Timestamp("2025-01-02")
    # Recorded 2026-12-01: last DGS10 observation 2026-11-27 = 4.94
    assert s.index[-1] == pd.Timestamp("2026-11-27") and s.iloc[-1] == pytest.approx(4.94)


def test_fred_missing_values_dropped():
    s = fred.parse(
        {
            "observations": [
                {"date": "2026-01-01", "value": "."},
                {"date": "2026-01-02", "value": "4.1"},
            ]
        }
    )
    assert s.tolist() == [4.1]


def test_fred_bad_payload():
    with pytest.raises(FetchError):
        fred.parse({"error_message": "Bad Request"})


def test_fred_fetch_requires_key(monkeypatch):
    monkeypatch.delenv("FRED_API_KEY", raising=False)
    with pytest.raises(FetchError, match="FRED_API_KEY"):
        fred.fetch(ind())


def test_fred_fetch_params_and_no_key_in_errors(monkeypatch):
    monkeypatch.setenv("FRED_API_KEY", "secretkey123")
    seen = {}

    class R:
        status_code = 500

    def fake_get(url, params=None, headers=None, timeout=None):
        seen.update(url=url, params=params)
        return R()

    monkeypatch.setattr(base.requests, "get", fake_get)
    monkeypatch.setattr(base.time, "sleep", lambda s: None)
    with pytest.raises(FetchError) as e:
        fred.fetch(ind(), since=dt.date(2026, 11, 1))
    assert seen["params"]["observation_start"] == "2026-11-01"
    assert seen["params"]["file_type"] == "json"
    assert "secretkey123" not in str(e.value)
    assert "HTTP 500" in str(e.value)


def test_http_get_retries_then_succeeds(monkeypatch):
    calls = []

    class R:
        def __init__(self, code):
            self.status_code = code

    codes = iter([503, 429, 200])

    def fake_get(url, params=None, headers=None, timeout=None):
        calls.append(headers["User-Agent"])
        return R(next(codes))

    monkeypatch.setattr(base.requests, "get", fake_get)
    monkeypatch.setattr(base.time, "sleep", lambda s: None)
    assert base.http_get("https://x.test/a?k=1").status_code == 200
    assert len(calls) == 3


def test_http_get_does_not_retry_404_and_redacts(monkeypatch):
    class R:
        status_code = 404

    n = []
    monkeypatch.setattr(base.requests, "get", lambda *a, **k: n.append(1) or R())
    with pytest.raises(FetchError) as e:
        base.http_get("https://x.test/path?api_key=SECRET")
    assert len(n) == 1
    assert "SECRET" not in str(e.value) and "https://x.test/path" in str(e.value)


def test_http_get_network_error_message_has_no_url(monkeypatch):
    def boom(url, **k):
        raise requests.ConnectionError(f"failed {url}")

    monkeypatch.setattr(base.requests, "get", boom)
    monkeypatch.setattr(base.time, "sleep", lambda s: None)
    with pytest.raises(FetchError) as e:
        base.http_get("https://x.test/p?api_key=SECRET", retries=1)
    assert "SECRET" not in str(e.value)


def test_acm_parse_recorded_fixture():
    s = nyfed_acm.parse(pd.read_csv(FIX / "nyfed/acm_daily.csv"), "ACMTP10")
    # Recorded 2026-12-01: last ACMTP10 = 0.610993 on 2026-11-25
    assert s.index[-1] == pd.Timestamp("2026-11-25")
    assert s.iloc[-1] == pytest.approx(0.610993, abs=1e-6)


def test_acm_parse_missing_column():
    with pytest.raises(FetchError, match="ACMTP99"):
        nyfed_acm.parse(pd.DataFrame({"DATE": ["02-Jan-2025"], "ACMTP10": [1.0]}), "ACMTP99")


def test_mempool_price_daily_last_obs():
    payload = {
        "prices": [
            {"time": 1764633600 + 3600, "USD": 3},  # 2025-12-02 01:00 UTC
            {"time": 1764547200 + 7200, "USD": 2},  # 2025-12-01 02:00 UTC
            {"time": 1764547200, "USD": 1},  # 2025-12-01 00:00 UTC
        ]
    }
    s = crypto_public.parse_price(payload)
    assert s.to_dict() == {pd.Timestamp("2025-12-01"): 2.0, pd.Timestamp("2025-12-02"): 3.0}


def test_mempool_fees_daily_median_and_fixture():
    rows = [{"timestamp": 1764547200 + i * 600, "avgFee_50": v} for i, v in enumerate([1, 5, 3])]
    assert crypto_public.parse_fees(rows).tolist() == [3.0]
    s = crypto_public.parse_fees(json.loads((FIX / "mempool/fee_rates_1m.json").read_text()))
    assert len(s) >= 25 and (s >= 0).all()
    with pytest.raises(FetchError):
        crypto_public.parse_fees(rows, "avgFee_33")


@pytest.mark.parametrize("age, period", [(None, "3y"), (5, "1m"), (40, "3m"), (2000, "3y")])
def test_mempool_period_for(age, period):
    today = dt.date(2026, 12, 1)
    since = None if age is None else today - dt.timedelta(days=age)
    assert crypto_public.period_for(since, today) == period


def test_massive_pagination_header_auth(monkeypatch):
    monkeypatch.setenv("MASSIVE_API_KEY", "mkey")
    pages = [json.loads((FIX / f"massive/aggs_page{i}.json").read_text()) for i in (1, 2)]
    calls = []

    class R:
        def __init__(self, p):
            self.p = p

        def json(self):
            return self.p

    def fake_http_get(url, params=None, headers=None, **k):
        calls.append((url, params, headers))
        return R(pages[len(calls) - 1])

    monkeypatch.setattr(massive, "http_get", fake_http_get)
    i = ind(id="s", source="massive", source_id="I:SPX", visibility="vault")
    s = massive.fetch(i, dt.date(2026, 1, 1), today=dt.date(2026, 1, 5))
    assert calls[0][0].endswith("/v2/aggs/ticker/I:SPX/range/1/day/2026-01-01/2026-01-05")
    assert calls[0][1]["sort"] == "asc" and calls[1][1] is None  # next_url carries the cursor
    assert all(h["Authorization"] == "Bearer mkey" for _, _, h in calls)
    assert all("mkey" not in u for u, _, _ in calls)
    assert [d.strftime("%Y-%m-%d") for d in s.index] == ["2026-01-01", "2026-01-02", "2026-01-05"]
    assert s.tolist() == [100.5, 101.5, 102.0]


def test_massive_error_status():
    with pytest.raises(FetchError):
        massive.parse({"status": "ERROR", "error": "bad"})
