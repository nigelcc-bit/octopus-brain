"""Fetch -> validate -> derive, with per-indicator failure isolation.

For each indicator:
1. Read the last good history from the store (routed by visibility).
2. Fetch incrementally from (last date - overlap) so late revisions are picked up.
3. Merge (new values win on overlapping dates) and validate.
4. On any fetch failure keep the last good data, mark the indicator ``failed``
   (and therefore stale), and continue with the others.
Derived (tier 2) indicators are computed after their inputs.
"""

from __future__ import annotations

import datetime as dt
import logging
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any

import pandas as pd

from octopus import derive
from octopus.config import Registry
from octopus.fetchers import FetchError, get_fetcher
from octopus.schema import Indicator, Source
from octopus.store import Store
from octopus.validate import check_series

log = logging.getLogger(__name__)

OVERLAP_DAYS = 14
# Jumps reported in run metadata: those dated within this many calendar days of
# the series' last observation. Depends only on the data, not on the fetch window,
# so a rerun with no new data reports the same jumps.
JUMP_REPORT_DAYS = 30

FetchFn = Callable[..., pd.Series]


@dataclass
class IndicatorRun:
    id: str
    visibility: str
    source: str
    tier: int
    status: str = "ok"  # ok | stale | failed | empty
    error: str | None = None
    first_date: str | None = None
    last_date: str | None = None
    last_value: float | None = None
    n: int = 0
    new_obs: int = 0
    age_days: int | None = None
    ok_frequency: bool = True
    median_gap_days: float | None = None
    jumps: list[dict[str, Any]] = field(default_factory=list)
    new_since: str | None = None  # first date of observations added in this run

    @property
    def usable(self) -> bool:
        return self.status == "ok"

    # Per-run counters, kept in memory but not serialized: written metadata must be
    # identical when a rerun brings no new data.
    RUN_ONLY = ("new_obs", "new_since")

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        for k in self.RUN_ONLY:
            d.pop(k, None)
        return d


def _order(reg: Registry) -> list[Indicator]:
    """Base indicators first, then derived in dependency order."""
    done: set[str] = set()
    out: list[Indicator] = []
    pending = list(reg.indicators.values())
    while pending:
        progressed = False
        for ind in list(pending):
            if all(d in done for d in ind.derived_from):
                out.append(ind)
                done.add(ind.id)
                pending.remove(ind)
                progressed = True
        if not progressed:
            raise ValueError(f"cyclic derived_from among {[i.id for i in pending]}")
    return out


def _merge(prev: pd.Series | None, new: pd.Series) -> pd.Series:
    if prev is None or prev.empty:
        return new.sort_index()
    merged = new.combine_first(prev) if len(new) else prev
    return merged.sort_index()


def run_fetch(
    reg: Registry,
    store: Store,
    today: dt.date,
    fetchers: dict[Source, FetchFn] | None = None,
    only: set[str] | None = None,
) -> tuple[dict[str, pd.Series], dict[str, IndicatorRun]]:
    """Returns (series by id, run record by id). Never raises on a source failure."""
    series: dict[str, pd.Series] = {}
    runs: dict[str, IndicatorRun] = {}
    for ind in _order(reg):
        if only is not None and ind.id not in only:
            prev = store.read_series(ind)
            if prev is not None:
                series[ind.id] = prev
            continue
        run = IndicatorRun(ind.id, ind.visibility.value, ind.source.value, ind.tier)
        prev = store.read_series(ind)
        try:
            if ind.source == Source.derived:
                missing = [d for d in ind.derived_from if d not in series]
                if missing:
                    raise FetchError(f"inputs unavailable: {missing}")
                bad = [d for d in ind.derived_from if d in runs and not runs[d].usable]
                fn = derive.DERIVE_FNS[ind.derive_fn]
                merged = fn(*[series[d] for d in ind.derived_from]).dropna()
                if bad:
                    run.error = f"inputs not ok: {bad}"
                run.new_obs = len(merged) - (0 if prev is None else len(prev))
            else:
                since = None
                if prev is not None and len(prev):
                    since = (prev.index[-1] - pd.Timedelta(days=OVERLAP_DAYS)).date()
                fetch = (fetchers or {}).get(ind.source) or get_fetcher(ind.source)
                new = fetch(ind, since, today=today)
                if new is None or len(new) == 0:
                    raise FetchError("empty fetch")
                new = new[~new.index.duplicated(keep="last")].astype(float)
                new = new[new.index <= pd.Timestamp(today)]
                merged = _merge(prev, new)
                last_prev = prev.index[-1] if prev is not None and len(prev) else None
                run.new_obs = int((merged.index > last_prev).sum()) if last_prev else len(merged)
                if run.new_obs:
                    run.new_since = merged.index[-run.new_obs].date().isoformat()
        except (FetchError, KeyError, ValueError) as e:
            run.status = "failed"
            run.error = str(e)
            log.warning("indicator %s failed: %s", ind.id, e)
            merged = prev if prev is not None else pd.Series(dtype=float)
        except Exception as e:  # never let one source kill the run
            run.status = "failed"
            run.error = f"{type(e).__name__}"
            log.exception("indicator %s crashed", ind.id)
            merged = prev if prev is not None else pd.Series(dtype=float)

        jump_since = merged.index[-1] - pd.Timedelta(days=JUMP_REPORT_DAYS) if len(merged) else None
        chk = check_series(
            merged, ind.frequency, ind.stale_after_days, today, ind.jump_sigmas, jump_since
        )
        run.n = chk.n
        run.ok_frequency = chk.ok_frequency
        run.median_gap_days = chk.median_gap_days
        run.jumps = [asdict(j) for j in chk.jumps]
        run.last_date = chk.last_date
        run.age_days = chk.age_days
        if len(merged):
            run.first_date = merged.index[0].date().isoformat()
            run.last_value = float(merged.iloc[-1])
        if run.status == "ok":
            if chk.n == 0:
                run.status, run.error = "empty", "no data"
            elif chk.stale or run.error:
                run.status = "stale"
                run.error = run.error or (
                    f"last observation {chk.last_date} is {chk.age_days} days old "
                    f"(limit {ind.stale_after_days})"
                )
            elif not chk.ok_frequency:
                run.error = f"median gap {chk.median_gap_days} days unexpected for {ind.frequency}"
        if len(merged) and run.status != "failed":
            store.write_series(ind, merged)
        if len(merged):
            series[ind.id] = merged
        runs[ind.id] = run
    return series, runs
