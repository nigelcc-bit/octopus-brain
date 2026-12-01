"""Render every chart to its visibility root: <root>/charts/<chart_id>/{chart.png,
panel_N.png, data.json}. One chart failing never stops the others."""

from __future__ import annotations

import datetime as dt
import logging
from typing import Any

import pandas as pd

from octopus.config import Registry
from octopus.store import Store
from octopus.templates import RenderContext, get_template

log = logging.getLogger(__name__)


def render_all(
    reg: Registry,
    store: Store,
    series: dict[str, pd.Series],
    states: dict[str, Any],
    stale: dict[str, bool],
    today: dt.date,
    only: set[str] | None = None,
) -> dict[str, dict[str, Any]]:
    results: dict[str, dict[str, Any]] = {}
    for c in reg.charts.values():
        if only and c.id not in only:
            continue
        rec: dict[str, Any] = {
            "id": c.id,
            "visibility": c.visibility.value,
            "template": c.template.value,
            "status": "ok",
            "error": None,
        }
        try:
            missing = [i for i in c.indicators if i not in series or len(series[i]) == 0]
            if missing:
                raise ValueError(f"no data for {missing}")
            ctx = RenderContext(
                chart=c,
                indicators=reg.indicators,
                series=series,
                hypotheses=reg.hypotheses,
                states=states,
                stale=stale,
                today=today,
            )
            res = get_template(c.template.value).render(ctx)
            res.data["visibility"] = c.visibility.value
            res.data["stale"] = sorted(i for i in c.indicators if stale.get(i))
            out = store.root(c.visibility) / "charts" / c.id
            files = res.save(out)
            rec["files"] = [f.name for f in files]
            rec["stale"] = res.data["stale"]
        except Exception as e:  # one chart must not stop the rest
            log.warning("chart %s failed: %s", c.id, e)
            rec.update(status="error", error=f"{type(e).__name__}: {e}")
        results[c.id] = rec
    return results
