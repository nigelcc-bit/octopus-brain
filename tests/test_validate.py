import datetime as dt

import numpy as np
import pandas as pd

from octopus.validate import check_frequency, check_series, flag_jumps


def test_frequency_detection():
    daily = pd.Series(1.0, index=pd.bdate_range("2026-01-01", periods=30))
    weekly = pd.Series(1.0, index=pd.date_range("2026-01-02", periods=30, freq="W-FRI"))
    assert check_frequency(daily, "daily") == (True, 1.0)
    assert check_frequency(weekly, "weekly") == (True, 7.0)
    assert check_frequency(weekly, "daily")[0] is False
    assert check_frequency(daily.iloc[:2], "weekly") == (True, None)


def test_jump_flagged_not_dropped():
    # 40 alternating +-1 changes (std of changes ~1.01), then a +20 jump.
    vals = np.cumsum([0] + [1 if i % 2 else -1 for i in range(40)] + [20])
    s = pd.Series(vals.astype(float), index=pd.bdate_range("2026-01-01", periods=len(vals)))
    jumps = flag_jumps(s, sigmas=6)
    assert len(jumps) == 1
    j = jumps[0]
    assert j.date == s.index[-1].strftime("%Y-%m-%d") and j.change == 20.0
    # rolling std of the 40 prior +-1 changes (ddof=1): sqrt(40/39) = 1.0127; 20/1.0127 = 19.75
    assert j.sigmas == 19.75
    assert len(s) == 42  # nothing dropped
    assert flag_jumps(s, sigmas=25) == []
    assert flag_jumps(s, sigmas=6, since=s.index[-2] + pd.Timedelta(days=0)) == jumps


def test_jump_needs_min_history():
    s = pd.Series([1.0, 2.0, 100.0], index=pd.bdate_range("2026-01-01", periods=3))
    assert flag_jumps(s, 6) == []


def test_staleness():
    s = pd.Series(1.0, index=pd.bdate_range("2026-11-02", "2026-11-20"))
    c = check_series(s, "daily", 7, dt.date(2026, 11, 27), 6.0)
    assert (c.age_days, c.stale) == (7, False)
    c = check_series(s, "daily", 7, dt.date(2026, 11, 28), 6.0)
    assert (c.age_days, c.stale) == (8, True)
    empty = check_series(pd.Series(dtype=float), "daily", 7, dt.date(2026, 11, 28), 6.0)
    assert empty.stale and empty.n == 0
