"""Series validation: non-empty, expected frequency, absurd jumps, staleness.

Jumps are flagged, never dropped.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from octopus.schema import Frequency

# Accepted range for the median gap (calendar days) between observations.
FREQ_GAP_DAYS = {
    Frequency.daily: (1, 4),
    Frequency.weekly: (5, 9),
    Frequency.monthly: (25, 35),
    Frequency.quarterly: (80, 100),
}
JUMP_WINDOW = 60
JUMP_MIN_PERIODS = 20


@dataclass
class Jump:
    date: str
    value: float
    change: float
    sigmas: float


@dataclass
class Check:
    ok_frequency: bool
    median_gap_days: float | None
    jumps: list[Jump] = field(default_factory=list)
    last_date: str | None = None
    age_days: int | None = None
    stale: bool = False
    n: int = 0


def median_gap_days(s: pd.Series) -> float | None:
    if len(s) < 3:
        return None
    gaps = np.diff(s.index.values).astype("timedelta64[D]").astype(float)
    return float(np.median(gaps))


def check_frequency(s: pd.Series, freq: Frequency) -> tuple[bool, float | None]:
    g = median_gap_days(s)
    if g is None:
        return True, None  # too short to judge
    lo, hi = FREQ_GAP_DAYS[Frequency(freq)]
    return lo <= g <= hi, g


def flag_jumps(
    s: pd.Series, sigmas: float, since: pd.Timestamp | None = None, window: int = JUMP_WINDOW
) -> list[Jump]:
    """Flag one-period changes larger than ``sigmas`` rolling std of prior changes.

    The std uses the ``window`` changes *before* each point (shifted by one), so a
    jump cannot mask itself.
    """
    d = s.diff()
    sd = d.rolling(window, min_periods=JUMP_MIN_PERIODS).std().shift(1)
    z = (d.abs() / sd).replace([np.inf, -np.inf], np.nan)
    hit = z[z > sigmas]
    if since is not None:
        hit = hit[hit.index >= since]
    return [
        Jump(ts.strftime("%Y-%m-%d"), float(s[ts]), float(d[ts]), round(float(z[ts]), 2))
        for ts in hit.index
    ]


def check_series(
    s: pd.Series,
    freq: Frequency,
    max_age_days: int,
    today: dt.date,
    jump_sigmas: float,
    new_since: pd.Timestamp | None = None,
) -> Check:
    ok, gap = check_frequency(s, freq)
    if len(s) == 0:
        return Check(ok_frequency=ok, median_gap_days=gap, stale=True, n=0)
    last = s.index[-1].date()
    age = (today - last).days
    return Check(
        ok_frequency=ok,
        median_gap_days=gap,
        jumps=flag_jumps(s, jump_sigmas, since=new_since),
        last_date=last.isoformat(),
        age_days=age,
        stale=age > max_age_days,
        n=len(s),
    )
