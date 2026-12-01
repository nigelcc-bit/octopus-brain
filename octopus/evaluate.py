"""Evaluate hypotheses at their cadence and persist state + append-only history.

Sessions for a hypothesis are the dates on which *all* of its input indicators
have an observation (inner join), strictly after ``frozen_date`` (out of sample
only) and on or before today. Only sessions after ``last_evaluated`` that fall on
the hypothesis's cadence are evaluated, so each look happens once.

If any input indicator is not ``ok`` in this run (failed or stale), an error
evaluation dated ``today`` is applied after the data evaluations, so the card
shows ``error`` instead of silently keeping an old status.

Persistence (per visibility root):
- ``status/state.json``: {hypothesis_id: HypState dict}
- ``status/status_history.parquet``: one row per applied evaluation (append-only)
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass
from typing import Any

import pandas as pd

from octopus.config import Registry
from octopus.schema import Hypothesis, Visibility
from octopus.status import Evaluation, HypState, evaluation_dates, expire_if_due, step
from octopus.store import Store
from octopus.tests_registry import TESTS

HISTORY_COLUMNS = [
    "run_time",
    "hypothesis_id",
    "eval_date",
    "breach",
    "value",
    "status",
    "streak",
    "message",
]


@dataclass
class Transition:
    hypothesis_id: str
    visibility: str
    from_status: str
    to_status: str
    on: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


def aligned_frame(h: Hypothesis, series: dict[str, pd.Series]) -> pd.DataFrame:
    missing = [i for i in h.indicators if i not in series or len(series[i]) == 0]
    if missing:
        raise KeyError(f"no data for {missing}")
    cols = list(dict.fromkeys(h.indicators))
    return pd.concat([series[i].rename(i) for i in cols], axis=1, join="inner").sort_index()


def run_test(h: Hypothesis, df: pd.DataFrame) -> pd.DataFrame:
    """Test output plus a ``breach`` column (direction applied, <NA> if not computable)."""
    out = TESTS[h.test](df, list(h.indicators), h.params)
    cond = out["condition"].astype("boolean")
    out["breach"] = cond if h.threshold_direction == "breach_if_true" else ~cond
    return out


def evaluations_for(
    h: Hypothesis, state: HypState, series: dict[str, pd.Series], today: dt.date
) -> list[Evaluation]:
    df = aligned_frame(h, series)
    out = run_test(h, df)
    sessions = df.index[df.index > pd.Timestamp(h.frozen_date)]
    dates = evaluation_dates(h.cadence, sessions, today)
    if state.last_evaluated:
        dates = [d for d in dates if d > state.last_evaluated]
    if "warmup" in out.columns:
        warm = out["warmup"].fillna(False).astype(bool)
        dates = [d for d in dates if not warm.loc[pd.Timestamp(d)]]
    evs = []
    for d in dates:
        row = out.loc[pd.Timestamp(d)]
        b = row["breach"]
        v = None if pd.isna(row["value"]) else float(row["value"])
        if pd.isna(b):
            evs.append(Evaluation(d, None, v, "rule not computable on this date"))
        else:
            evs.append(Evaluation(d, bool(b), v))
    return evs


def _load_state(store: Store, vis: Visibility) -> dict[str, HypState]:
    p = store.root(vis) / "status" / "state.json"
    if not p.exists():
        return {}
    return {k: HypState.from_dict(v) for k, v in json.loads(p.read_text()).items()}


def _save_state(store: Store, vis: Visibility, states: dict[str, HypState]) -> None:
    p = store.path(vis, "status", "state.json")
    p.write_text(json.dumps({k: v.to_dict() for k, v in sorted(states.items())}, indent=1) + "\n")


def _append_history(store: Store, vis: Visibility, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    p = store.path(vis, "status", "status_history.parquet")
    new = pd.DataFrame(rows, columns=HISTORY_COLUMNS)
    new["breach"] = new["breach"].astype("boolean")
    new["value"] = new["value"].astype("float64")
    new["streak"] = new["streak"].astype("int64")
    if p.exists():
        new = pd.concat([pd.read_parquet(p), new], ignore_index=True)
    new.to_parquet(p, index=False)


def load_history(store: Store, vis: Visibility) -> pd.DataFrame:
    p = store.root(vis) / "status" / "status_history.parquet"
    return pd.read_parquet(p) if p.exists() else pd.DataFrame(columns=HISTORY_COLUMNS)


def run_evaluate(
    reg: Registry,
    store: Store,
    series: dict[str, pd.Series],
    usable: dict[str, bool],
    today: dt.date,
    run_time: str,
) -> tuple[dict[str, HypState], list[Transition]]:
    """Advance every hypothesis. Returns (state by id, transitions this run)."""
    all_states: dict[str, HypState] = {}
    transitions: list[Transition] = []
    for vis in (Visibility.public, Visibility.vault):
        states = _load_state(store, vis)
        rows: list[dict[str, Any]] = []
        for h in (h for h in reg.hypotheses.values() if h.visibility == vis):
            before = states.get(h.id, HypState())
            st = before
            try:
                evs = evaluations_for(h, st, series, today)
            except KeyError as e:
                evs = [Evaluation(today, None, None, str(e))]
            bad = [i for i in h.indicators if not usable.get(i, False)]
            if bad and not any(e.breach is None and e.date == today for e in evs):
                evs.append(Evaluation(today, None, None, f"inputs not ok: {', '.join(bad)}"))
            for ev in evs:
                new = step(h, st, ev)
                if new != st:
                    rows.append(
                        {
                            "run_time": run_time,
                            "hypothesis_id": h.id,
                            "eval_date": ev.date.isoformat(),
                            "breach": ev.breach,
                            "value": ev.value,
                            "status": new.status.value,
                            "streak": new.streak,
                            "message": new.message,
                        }
                    )
                st = new
            st = expire_if_due(h, st, today)
            if st.status != before.status:
                transitions.append(
                    Transition(
                        h.id,
                        vis.value,
                        before.status.value,
                        st.status.value,
                        (st.since or today).isoformat(),
                        st.message,
                    )
                )
            states[h.id] = st
            all_states[h.id] = st
        if any(h.visibility == vis for h in reg.hypotheses.values()):
            _save_state(store, vis, states)
            _append_history(store, vis, rows)
    return all_states, transitions


__all__ = [
    "Transition",
    "aligned_frame",
    "run_test",
    "evaluations_for",
    "run_evaluate",
    "load_history",
]
