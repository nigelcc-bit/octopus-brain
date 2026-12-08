"""The US session a run belongs to.

The daily job runs at 22:30 UTC (Mon-Fri) with backups at 02:30 and 06:30 UTC
(Tue-Sat), because GitHub's scheduler can start runs hours late. All three cover
the same US trading day. A run's session date is its UTC timestamp minus
SESSION_OFFSET_HOURS:

    Mon 22:30 UTC -> Mon 14:30 -> Mon
    Tue 02:30 UTC -> Mon 18:30 -> Mon
    Tue 06:30 UTC -> Mon 22:30 -> Mon

The session date is the default "today" for a run (staleness, the cut-off for
the incomplete current UTC day, evaluation dates, expiry), so every run for one
session sees the same "today" and produces the same outputs from the same data.
"""

from __future__ import annotations

import datetime as dt

SESSION_OFFSET_HOURS = 8


def session_date(when: dt.datetime | str | None = None) -> dt.date:
    if when is None:
        when = dt.datetime.now(dt.UTC)
    if isinstance(when, str):
        when = dt.datetime.fromisoformat(when)
    if when.tzinfo is None:
        when = when.replace(tzinfo=dt.UTC)
    return (when.astimezone(dt.UTC) - dt.timedelta(hours=SESSION_OFFSET_HOURS)).date()
