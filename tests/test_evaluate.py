import datetime as dt

import pandas as pd
import pytest

from octopus.config import Registry
from octopus.evaluate import evaluations_for, load_history, run_evaluate
from octopus.schema import Hypothesis, Indicator
from octopus.status import HypState, Status
from octopus.store import Store

D = dt.date


def make_reg(**hkw):
    ind = Indicator.model_validate(
        dict(
            id="a",
            name="A",
            source="fred",
            source_id="A",
            tier=1,
            visibility="public",
            frequency="daily",
            units="x",
        )
    )
    h = dict(
        id="H",
        study_repo="r",
        study_path="p",
        frozen_commit="abcdef1",
        frozen_date=D(2026, 11, 20),
        claim="c",
        indicators=["a"],
        test="level_at_or_above",
        params={"level": 5},
        threshold_direction="breach_if_true",
        persistence_sessions=2,
        cadence="daily",
        review_by=D(2027, 3, 31),
        visibility="public",
    )
    h.update(hkw)
    return Registry(indicators={"a": ind}, hypotheses={"H": Hypothesis.model_validate(h)})


def series(vals, start="2026-11-16"):
    return {
        "a": pd.Series([float(v) for v in vals], index=pd.bdate_range(start, periods=len(vals)))
    }


def test_only_out_of_sample_sessions_are_evaluated():
    reg = make_reg()
    # Mon 16 .. Fri 27 Nov; frozen Fri 20 -> evaluate 23..27 only.
    evs = evaluations_for(reg.hypotheses["H"], HypState(), series([9] * 10), D(2026, 12, 1))
    assert [e.date for e in evs] == [D(2026, 11, d) for d in (23, 24, 25, 26, 27)]


def test_breach_if_false_direction():
    reg = make_reg(threshold_direction="breach_if_false")
    evs = evaluations_for(reg.hypotheses["H"], HypState(), series([1] * 6), D(2026, 12, 1))
    assert all(e.breach for e in evs)


def test_run_evaluate_incremental_and_append_only(tmp_path):
    reg = make_reg()
    store = Store(tmp_path / "p", tmp_path / "v")
    s = series([1, 1, 1, 1, 1, 1, 9, 1])  # 16..25 Nov: breach on 24th only
    st, tr = run_evaluate(reg, store, s, {"a": True}, D(2026, 11, 25), "run1")
    assert st["H"].status == Status.intact and st["H"].last_evaluated == D(2026, 11, 25)
    assert [(t.from_status, t.to_status) for t in tr] == [("pending", "intact")]
    h1 = load_history(store, "public")
    assert h1["eval_date"].tolist() == ["2026-11-23", "2026-11-24", "2026-11-25"]
    # Next day: two new breaching sessions -> killed (persistence 2).
    s2 = series([1, 1, 1, 1, 1, 1, 9, 1, 9, 9])
    st, tr = run_evaluate(reg, store, s2, {"a": True}, D(2026, 11, 27), "run2")
    assert st["H"].status == Status.killed
    assert [(t.from_status, t.to_status, t.on) for t in tr] == [("intact", "killed", "2026-11-27")]
    h2 = load_history(store, "public")
    assert len(h2) == 5 and h2["run_time"].tolist()[:3] == ["run1"] * 3  # appended, not rewritten
    # Re-running the same day adds nothing.
    run_evaluate(reg, store, s2, {"a": True}, D(2026, 11, 27), "run3")
    assert len(load_history(store, "public")) == 5


def test_stale_input_gives_error_then_recovers(tmp_path):
    reg = make_reg()
    store = Store(tmp_path / "p", tmp_path / "v")
    s = series([1] * 8)
    run_evaluate(reg, store, s, {"a": True}, D(2026, 11, 25), "r1")
    st, tr = run_evaluate(reg, store, s, {"a": False}, D(2026, 11, 26), "r2")
    assert st["H"].status == Status.error and "inputs not ok: a" in st["H"].message
    assert st["H"].last_good_status == Status.intact
    assert tr[0].to_status == "error"
    st, _ = run_evaluate(reg, store, series([1] * 10), {"a": True}, D(2026, 11, 27), "r3")
    assert st["H"].status == Status.intact and st["H"].last_evaluated == D(2026, 11, 27)


def test_missing_series_is_error(tmp_path):
    reg = make_reg()
    st, _ = run_evaluate(reg, Store(tmp_path / "p", tmp_path / "v"), {}, {}, D(2026, 12, 1), "r")
    assert st["H"].status == Status.error


def test_expiry_transition(tmp_path):
    reg = make_reg(review_by=D(2026, 11, 24))
    store = Store(tmp_path / "p", tmp_path / "v")
    st, tr = run_evaluate(reg, store, series([1] * 10), {"a": True}, D(2026, 12, 1), "r")
    assert st["H"].status == Status.expired and st["H"].frozen_status == Status.intact
    # Only sessions up to review_by were applied.
    assert st["H"].last_evaluated == D(2026, 11, 24)


def test_weekly_cadence_one_look_per_week(tmp_path):
    reg = make_reg(cadence="weekly")
    store = Store(tmp_path / "p", tmp_path / "v")
    s = series([1] * 15)  # 16 Nov .. 4 Dec
    st, _ = run_evaluate(reg, store, s, {"a": True}, D(2026, 12, 1), "r")
    # Week of 16-22 Nov has no session after the freeze; week of 23-29 Nov -> its last session.
    assert load_history(store, "public")["eval_date"].tolist() == ["2026-11-27"]


def test_vault_hypothesis_state_goes_to_vault(tmp_path):
    reg = make_reg(visibility="vault")
    reg.indicators["a"] = reg.indicators["a"].model_copy(update={"visibility": "vault"})
    store = Store(tmp_path / "p", tmp_path / "v")
    run_evaluate(reg, store, series([1] * 8), {"a": True}, D(2026, 11, 25), "r")
    assert (store.vault_root / "status/state.json").exists()
    assert not (store.public_root / "status").exists()


@pytest.mark.parametrize("hid", ["S4-T1", "S4-T2", "S4-T3"])
def test_s4_rules_on_recorded_fixtures(hid):
    """Hand-checked against the recorded FRED/ACM fixtures (2026-12-01)."""
    from pathlib import Path

    from octopus.config import load_config
    from octopus.evaluate import aligned_frame, run_test
    from tests.fixture_sources import FIXTURE_FETCHERS

    reg = load_config(Path(__file__).resolve().parents[1] / "config")
    h = reg.hypotheses[hid]
    ser = {i: FIXTURE_FETCHERS[reg.indicators[i].source](reg.indicators[i]) for i in h.indicators}
    out = run_test(h, aligned_frame(h, ser))
    if hid == "S4-T1":
        # 2026-11-27: T10YIE 2.15 < 2.49 -> no breach; value is the breakeven.
        assert out.loc["2026-11-27", "value"] == pytest.approx(2.15)
        assert not out.loc["2026-11-27", "breach"]
    elif hid == "S4-T2":
        # 2026-11-20: ACM 0.715277 - 1.22 = -0.5047; KW 0.8888 - 1.49 = -0.6012 -> min -0.6012
        assert out.loc["2026-11-20", "value"] == pytest.approx(-0.6012, abs=1e-4)
        assert not out.loc["2026-11-20", "breach"]
    else:
        # Fixtures end in Nov 2026: every session is warm-up for the 2027 expanding window.
        assert out["warmup"].all()
        assert out["value"].isna().all() and out["breach"].isna().all()


def test_expanding_r2_stays_pending_through_warmup(tmp_path):
    """S4-T3 shape: pending before evaluate_from and before min_obs changes, then evaluated."""
    import numpy as np

    from octopus.config import Registry as R

    a = Indicator.model_validate(
        dict(
            id="y",
            name="Y",
            source="fred",
            source_id="Y",
            tier=1,
            visibility="public",
            frequency="daily",
            units="x",
        )
    )
    b = a.model_copy(update={"id": "x", "source_id": "X"})
    h = Hypothesis.model_validate(
        dict(
            id="T3",
            study_repo="r",
            study_path="p",
            frozen_commit="abcdef1",
            frozen_date=D(2026, 11, 20),
            claim="c",
            indicators=["y", "x"],
            test="expanding_r2_below",
            params={"level": 0.43, "start": "2027-01-01", "min_obs": 5},
            threshold_direction="breach_if_true",
            persistence_sessions=2,
            cadence="daily",
            review_by=D(2027, 3, 31),
            evaluate_from=D(2027, 1, 1),
            visibility="public",
            pre_registered=False,
        )
    )
    reg = R(indicators={"y": a, "x": b}, hypotheses={"T3": h})
    idx = pd.bdate_range("2026-12-01", "2027-01-15")
    rng = np.random.default_rng(0)
    x = pd.Series(np.cumsum(rng.normal(size=len(idx))), index=idx)
    y = x * 2 + rng.normal(scale=0.01, size=len(idx))  # tightly coupled: R^2 ~ 1
    store = Store(tmp_path / "p", tmp_path / "v")
    ser = {"y": y, "x": x}
    ok = {"y": True, "x": True}
    # 2027-01-07: changes dated Jan 1, 4, 5, 6, 7 -> 5 obs -> first evaluation.
    st, _ = run_evaluate(reg, store, ser, ok, D(2027, 1, 6), "r1")
    assert st["T3"].status == Status.pending and st["T3"].last_evaluated is None
    st, _ = run_evaluate(reg, store, ser, ok, D(2027, 1, 7), "r2")
    assert st["T3"].status == Status.intact and st["T3"].last_evaluated == D(2027, 1, 7)
    assert st["T3"].last_value > 0.99
    assert load_history(store, "public")["eval_date"].tolist() == ["2027-01-07"]
