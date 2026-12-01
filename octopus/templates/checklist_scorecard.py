"""checklist_scorecard: rows (snapshot dates) by signals, filled dot = signal on,
plus a total column. Every signal is a rule in octopus/signals.py.

The caption "signals chosen after the fact; n small" is always drawn.

params:
  signals: list of {label, indicator, fn, params}
           ``indicator`` may be "hyp:<id>" to use a hypothesis test's value series.
  rows: number of snapshot rows (default 12)
  row_freq: pandas offset alias for snapshot dates (default "W-FRI")
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from octopus.evaluate import aligned_frame, run_test
from octopus.signals import SIGNALS
from octopus.templates.base import (
    BREACH,
    GRID,
    MUTED,
    TEXT,
    RenderContext,
    RenderResult,
    footer,
    header,
    new_figure,
)

CAPTION = "signals chosen after the fact; n small"


def signal_series(ctx: RenderContext, spec: dict[str, Any]) -> pd.Series:
    src = spec["indicator"]
    if src.startswith("hyp:"):
        h = ctx.hypotheses[src[4:]]
        s = run_test(h, aligned_frame(h, ctx.series))["value"]
    else:
        s = ctx.series[src]
    return SIGNALS[spec["fn"]](s.dropna(), spec.get("params", {}))


def grid(ctx: RenderContext) -> pd.DataFrame:
    p = ctx.chart.params
    sigs = {spec["label"]: signal_series(ctx, spec) for spec in p["signals"]}
    nonempty = [s.index[-1] for s in sigs.values() if len(s)]
    if not nonempty:
        raise ValueError("no signal has any data")
    last = max(nonempty)
    dates = pd.date_range(end=last, periods=int(p.get("rows", 12)), freq=p.get("row_freq", "W-FRI"))
    rows = {}
    for d in dates:
        row = {}
        for label, s in sigs.items():
            upto = s[s.index <= d]
            row[label] = None if upto.empty or pd.isna(upto.iloc[-1]) else bool(upto.iloc[-1])
        rows[d] = row
    g = pd.DataFrame.from_dict(rows, orient="index")[list(sigs)]
    g["total"] = g.apply(lambda r: int(sum(1 for v in r if v is True)), axis=1)
    return g


def render(ctx: RenderContext) -> RenderResult:
    c = ctx.chart
    g = grid(ctx)
    sig_cols = [k for k in g.columns if k != "total"]
    fig, (ax,) = new_figure(1)
    ax.grid(False)
    nrow, ncol = len(g), len(sig_cols)
    for i, (_d, row) in enumerate(g.iterrows()):
        y = nrow - 1 - i
        for j, k in enumerate(sig_cols):
            v = row[k]
            if v is None or pd.isna(v):
                ax.text(j, y, "-", ha="center", va="center", color=MUTED, fontsize=12)
            else:
                ax.scatter(
                    [j],
                    [y],
                    s=260,
                    color=BREACH if v else "none",
                    edgecolors=BREACH if v else GRID,
                    linewidths=1.6,
                )
        ax.text(
            ncol + 0.2,
            y,
            f"{row['total']}/{ncol}",
            ha="left",
            va="center",
            color=TEXT,
            fontsize=11,
            weight="bold",
        )
    ax.set_xticks(list(range(ncol)) + [ncol + 0.45])
    ax.set_xticklabels(sig_cols + ["total"], fontsize=10, color=TEXT)
    ax.xaxis.tick_top()
    ax.set_yticks(range(nrow))
    ax.set_yticklabels([d.date().isoformat() for d in g.index[::-1]], fontsize=9.5)
    ax.set_xlim(-0.6, ncol + 1.0)
    ax.set_ylim(-0.7, nrow - 0.3)
    header(fig, c.title or "Checklist", c.notes)
    fig.text(0.99, 0.965, CAPTION, ha="right", va="top", color=MUTED, fontsize=11, style="italic")
    fig.subplots_adjust(top=0.78, bottom=0.08, left=0.1, right=0.97)
    foot = footer(fig, ctx)
    data = {
        "chart_id": c.id,
        "template": "checklist_scorecard",
        "caption": CAPTION,
        "signals": c.params["signals"],
        "rows": [
            {"date": d.date().isoformat(), **{k: (None if pd.isna(v) else v) for k, v in r.items()}}
            for d, r in g.iterrows()
        ],
        "notes": c.notes,
        "footer": foot,
    }
    return RenderResult(fig, [], data)
