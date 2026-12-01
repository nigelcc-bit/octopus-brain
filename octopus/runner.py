"""The daily run, in order: fetch -> validate -> derive -> evaluate -> render -> outputs."""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from typing import Any

from octopus.config import Registry
from octopus.evaluate import run_evaluate
from octopus.pipeline import run_fetch
from octopus.publish import assert_public_tree_clean, write_fetch_meta
from octopus.render import render_all
from octopus.store import Store


def run_all(
    reg: Registry,
    store: Store,
    today: dt.date,
    fetchers: dict[Any, Callable] | None = None,
    run_time: str | None = None,
) -> dict[str, Any]:
    run_time = run_time or dt.datetime.now(dt.UTC).isoformat(timespec="seconds")
    series, runs = run_fetch(reg, store, today, fetchers=fetchers)
    usable = {k: r.usable for k, r in runs.items()}
    states, transitions = run_evaluate(reg, store, series, usable, today, run_time)
    charts = render_all(reg, store, series, states, {k: not v for k, v in usable.items()}, today)
    write_fetch_meta(store, reg, runs, run_time)
    assert_public_tree_clean(store.public_root, reg)
    lines = [
        f"indicator {r.id:14s} {r.status:7s} last={r.last_date} {r.error or ''}"
        for r in runs.values()
    ]
    lines += [f"hypothesis {k:8s} {v.status.value:9s} {v.message}" for k, v in states.items()]
    lines += [f"chart {k:22s} {v['status']} {v['error'] or ''}" for k, v in charts.items()]
    return {
        "run_time": run_time,
        "series": series,
        "runs": runs,
        "states": states,
        "transitions": transitions,
        "charts": charts,
        "lines": lines,
    }
