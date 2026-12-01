import datetime as dt

import pandas as pd
import pytest

from octopus.status import Evaluation, HypState, Status, evaluation_dates, replay, step

D = dt.date


def evs(start, flags):
    """flags: string of 'B' breach, '.' no breach, 'E' error, one per day."""
    out, d = [], start
    for f in flags:
        b = {"B": True, ".": False, "E": None}[f]
        out.append(Evaluation(d, b, 1.0))
        d += dt.timedelta(days=1)
    return out


TODAY = D(2026, 12, 31)


@pytest.mark.parametrize(
    "flags, status, streak",
    [
        ("", Status.pending, 0),
        ("...", Status.intact, 0),
        ("..B", Status.weakening, 1),
        (".BB", Status.weakening, 2),
        ("BBB", Status.killed, 3),
        ("BB.B", Status.weakening, 1),  # non-breach resets the streak
        ("BBB..", Status.killed, 3),  # killed is terminal
        ("BBE", Status.error, 2),  # error keeps the streak, shows error
        ("BBEB", Status.killed, 3),  # error neither extends nor resets
        ("B.E.", Status.intact, 0),
    ],
)
def test_state_machine(hyp, flags, status, streak):
    h = hyp(persistence_sessions=3)
    s = replay(h, evs(D(2026, 12, 1), flags), TODAY)
    assert s.status == status
    assert s.streak == streak


def test_error_records_last_good_status(hyp):
    h = hyp(persistence_sessions=3)
    s = replay(h, evs(D(2026, 12, 1), "BEE"), TODAY)
    assert s.status == Status.error
    assert s.last_good_status == Status.weakening
    assert s.since == D(2026, 12, 2)  # status changed to error on day 2, not day 3


def test_since_tracks_last_change(hyp):
    h = hyp(persistence_sessions=2)
    s = replay(h, evs(D(2026, 12, 1), "..BB."), TODAY)
    assert s.status == Status.killed
    assert s.since == D(2026, 12, 4)


def test_persistence_one_kills_immediately(hyp):
    s = replay(hyp(persistence_sessions=1), evs(D(2026, 12, 1), ".B"), TODAY)
    assert s.status == Status.killed


def test_expiry_freezes_last_status(hyp):
    h = hyp(persistence_sessions=3, review_by=D(2026, 12, 3))
    s = replay(h, evs(D(2026, 12, 1), "BB"), D(2026, 12, 4))
    assert s.status == Status.expired
    assert s.frozen_status == Status.weakening
    # Evaluations after expiry are ignored.
    s2 = step(h, s, Evaluation(D(2026, 12, 5), True))
    assert s2 == s


def test_not_expired_on_review_date(hyp):
    h = hyp(review_by=D(2026, 12, 3))
    s = replay(h, evs(D(2026, 12, 1), ".."), D(2026, 12, 3))
    assert s.status == Status.intact


def test_evaluations_after_review_by_ignored(hyp):
    h = hyp(persistence_sessions=1, review_by=D(2026, 12, 2))
    s = replay(h, evs(D(2026, 12, 1), "..B"), D(2026, 12, 2))
    assert s.status == Status.intact


def test_expiry_from_error_freezes_last_good(hyp):
    h = hyp(review_by=D(2026, 12, 3))
    s = replay(h, evs(D(2026, 12, 1), ".E"), D(2027, 1, 1))
    assert s.frozen_status == Status.intact


def test_evaluate_from_keeps_pending(hyp):
    h = hyp(evaluate_from=D(2026, 12, 3), persistence_sessions=1)
    s = replay(h, evs(D(2026, 12, 1), "BB"), TODAY)
    assert s.status == Status.pending
    s = replay(h, evs(D(2026, 12, 1), "BBB"), TODAY)
    assert s.status == Status.killed


def test_out_of_order_evaluation_rejected(hyp):
    h = hyp()
    s = step(h, HypState(), Evaluation(D(2026, 12, 2), False))
    with pytest.raises(ValueError):
        step(h, s, Evaluation(D(2026, 12, 2), False))


def test_state_roundtrip(hyp):
    s = replay(hyp(), evs(D(2026, 12, 1), "BE"), TODAY)
    assert HypState.from_dict(s.to_dict()) == s


def test_evaluation_dates():
    # Tue 2026-12-01 .. Fri 2027-01-08 business days, minus holiday 2026-12-25.
    sess = pd.bdate_range("2026-12-01", "2027-01-08").drop(pd.Timestamp("2026-12-25"))
    today = D(2027, 1, 8)  # a Friday
    daily = evaluation_dates("daily", sess, today)
    assert len(daily) == len(sess) == 28
    weekly = evaluation_dates("weekly", sess, today)
    # Week of Jan 4-8 has not ended on Friday Jan 8 -> not evaluated yet.
    assert weekly == [
        D(2026, 12, 4),
        D(2026, 12, 11),
        D(2026, 12, 18),
        D(2026, 12, 24),
        D(2027, 1, 1),
    ]
    monthly = evaluation_dates("monthly", sess, today)
    assert monthly == [D(2026, 12, 31)]
    # Sessions after today are never evaluated.
    assert evaluation_dates("daily", sess, D(2026, 12, 2)) == [D(2026, 12, 1), D(2026, 12, 2)]
    assert evaluation_dates("daily", pd.DatetimeIndex([]), today) == []


def test_error_does_not_advance_last_evaluated(hyp):
    h = hyp(persistence_sessions=2)
    s = step(h, HypState(), Evaluation(D(2026, 12, 1), True))
    s = step(h, s, Evaluation(D(2026, 12, 5), None, message="acm stale"))
    assert s.status == Status.error and s.message == "acm stale"
    assert s.last_evaluated == D(2026, 12, 1)
    # Late data for Dec 2 arrives after the error: still evaluated.
    s = step(h, s, Evaluation(D(2026, 12, 2), True))
    assert s.status == Status.killed and s.last_evaluated == D(2026, 12, 2)
    assert s.last_good_status is None


def test_error_on_killed_stays_killed(hyp):
    h = hyp(persistence_sessions=1)
    s = replay(h, evs(D(2026, 12, 1), "BE"), TODAY)
    assert s.status == Status.killed
