"""Hypothesis status state machine.

Statuses:
- pending:   before the hypothesis's evaluate_from date (no looks taken yet).
- intact:    latest evaluation is not a breach.
- weakening: latest evaluation is a breach, but fewer than persistence_sessions in a row.
- killed:    a breach held for >= persistence_sessions consecutive evaluations.
             Terminal: the frozen claim has been falsified; later non-breaches do
             not revive it (see DECISIONS.md).
- expired:   the review_by date has passed. Evaluation stops; the status at expiry
             is frozen in ``frozen_status``.
- error:     latest evaluation could not be computed (missing or stale data). The
             last good status is kept in ``last_good_status`` but is NOT shown as
             current. An error clears at the next successful evaluation.

Errors neither extend nor reset the breach streak: a missing look is not evidence.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import asdict, dataclass, replace
from enum import StrEnum

import pandas as pd

from octopus.schema import Cadence, Hypothesis


class Status(StrEnum):
    pending = "pending"
    intact = "intact"
    weakening = "weakening"
    killed = "killed"
    expired = "expired"
    error = "error"


@dataclass(frozen=True)
class Evaluation:
    date: dt.date
    breach: bool | None  # None => could not evaluate (missing/stale data)
    value: float | None = None
    message: str = ""


@dataclass(frozen=True)
class HypState:
    status: Status = Status.pending
    streak: int = 0
    since: dt.date | None = None
    last_evaluated: dt.date | None = None
    last_value: float | None = None
    frozen_status: Status | None = None
    last_good_status: Status | None = None
    message: str = ""

    def to_dict(self) -> dict:
        d = asdict(self)
        for k in ("status", "frozen_status", "last_good_status"):
            d[k] = d[k].value if d[k] is not None else None
        for k in ("since", "last_evaluated"):
            d[k] = d[k].isoformat() if d[k] is not None else None
        return d

    @classmethod
    def from_dict(cls, d: dict) -> HypState:
        def st(x):
            return Status(x) if x else None

        def dd(x):
            return dt.date.fromisoformat(x) if x else None

        return cls(
            status=Status(d["status"]),
            streak=int(d.get("streak", 0)),
            since=dd(d.get("since")),
            last_evaluated=dd(d.get("last_evaluated")),
            last_value=d.get("last_value"),
            frozen_status=st(d.get("frozen_status")),
            last_good_status=st(d.get("last_good_status")),
            message=d.get("message", ""),
        )


def _with_status(state: HypState, new: Status, on: dt.date, **kw) -> HypState:
    since = state.since if new == state.status else on
    return replace(state, status=new, since=since, **kw)


def expire_if_due(h: Hypothesis, state: HypState, today: dt.date) -> HypState:
    """Freeze the status once today is past review_by."""
    if state.status == Status.expired or today <= h.review_by:
        return state
    frozen = state.status
    if frozen == Status.error:
        frozen = state.last_good_status or Status.pending
    return _with_status(
        state,
        Status.expired,
        h.review_by + dt.timedelta(days=1),
        frozen_status=frozen,
        message=f"review_by {h.review_by.isoformat()} passed; frozen at '{frozen.value}'",
    )


def step(h: Hypothesis, state: HypState, ev: Evaluation) -> HypState:
    """Apply one evaluation. Evaluations after review_by are ignored."""
    if state.status == Status.expired or ev.date > h.review_by:
        return state
    if h.evaluate_from and ev.date < h.evaluate_from:
        return state
    if ev.breach is None:
        # Errors are dated by the run, not by data. They do not advance
        # last_evaluated, so data sessions that arrive late are still evaluated.
        if state.status == Status.killed:
            return state
        good = state.last_good_status if state.status == Status.error else state.status
        return _with_status(
            state,
            Status.error,
            ev.date,
            last_good_status=good,
            message=ev.message or "data missing or stale",
        )
    if state.last_evaluated is not None and ev.date <= state.last_evaluated:
        raise ValueError(f"{h.id}: evaluation {ev.date} not after {state.last_evaluated}")
    if state.status == Status.killed:
        return replace(state, last_evaluated=ev.date, last_value=ev.value)
    if ev.breach:
        streak = state.streak + 1
        new = Status.killed if streak >= h.persistence_sessions else Status.weakening
        msg = f"breach {streak}/{h.persistence_sessions} consecutive evaluations"
    else:
        streak = 0
        new = Status.intact
        msg = ""
    return _with_status(
        state,
        new,
        ev.date,
        streak=streak,
        last_evaluated=ev.date,
        last_value=ev.value,
        last_good_status=None,
        message=ev.message or msg,
    )


def replay(h: Hypothesis, evaluations: list[Evaluation], today: dt.date) -> HypState:
    state = HypState()
    for ev in evaluations:
        state = step(h, state, ev)
    return expire_if_due(h, state, today)


def evaluation_dates(cadence: Cadence, sessions: pd.DatetimeIndex, today: dt.date) -> list[dt.date]:
    """Dates on which a hypothesis may be evaluated, given observed sessions.

    - daily:   every session.
    - weekly:  the last session of each Mon-Sun week, once that week has ended
               (today is after its Sunday), so late data cannot create a second look.
    - monthly: the last session of each calendar month, once the month has ended.

    Evaluating only at these dates caps the number of looks per hypothesis.
    """
    if len(sessions) == 0:
        return []
    s = pd.DatetimeIndex(sorted(set(pd.DatetimeIndex(sessions).normalize())))
    s = s[s <= pd.Timestamp(today)]
    if cadence == Cadence.daily:
        return [d.date() for d in s]
    if cadence == Cadence.weekly:
        periods = s.to_period("W-SUN")
        last = pd.Series(s, index=periods).groupby(level=0).max()
        return [d.date() for p, d in last.items() if pd.Timestamp(today) > p.end_time]
    if cadence == Cadence.monthly:
        periods = s.to_period("M")
        last = pd.Series(s, index=periods).groupby(level=0).max()
        return [d.date() for p, d in last.items() if pd.Timestamp(today) > p.end_time]
    raise ValueError(cadence)
