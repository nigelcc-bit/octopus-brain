"""level_percentile: a series plus its current percentile over several windows.

Percentile = share of observations in the window that are <= the latest value
(inclusive, 0-100). A window is "not covered" when the series' first observation
is after the window start (e.g. FRED's 3-year HY OAS history vs a post-2009
window); its percentile is still shown but labelled with the actual start.

params:
  windows: {label: start date or null for full sample}
           default {full: null, post-2009: 2009-01-01, post-2015: 2015-01-01}
  start: first date shown in the level panel (default: full sample)
  sign_note: optional text placed under the title (e.g. sign convention)
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from octopus.templates.base import (
    C1,
    HIGHLIGHT,
    MUTED,
    TEXT,
    RenderContext,
    RenderResult,
    footer,
    header,
    new_figure,
    series_json,
)

DEFAULT_WINDOWS = {"full sample": None, "post-2009": "2009-01-01", "post-2015": "2015-01-01"}


def percentile_of_last(s: pd.Series, start: Any | None) -> dict[str, Any]:
    s = s.dropna()
    w = s if start is None else s[s.index >= pd.Timestamp(start)]
    last = float(s.iloc[-1])
    pct = float((w <= last).mean() * 100.0) if len(w) else None
    covered = start is None or (len(s) and s.index[0] <= pd.Timestamp(start))
    return {
        "start": None if start is None else str(start),
        "actual_start": w.index[0].date().isoformat() if len(w) else None,
        "n": int(len(w)),
        "percentile": pct,
        "covered": bool(covered),
        "min": float(w.min()) if len(w) else None,
        "max": float(w.max()) if len(w) else None,
    }


def render(ctx: RenderContext) -> RenderResult:
    c, p = ctx.chart, ctx.chart.params
    iid = c.indicators[0]
    ind = ctx.indicators[iid]
    s = ctx.series[iid].dropna()
    windows = p.get("windows", DEFAULT_WINDOWS)
    stats = {label: percentile_of_last(s, start) for label, start in windows.items()}
    last_d, last_v = s.index[-1], float(s.iloc[-1])

    def draw_level(ax):
        v = s if not p.get("start") else s[s.index >= pd.Timestamp(p["start"])]
        ax.plot(v.index, v.to_numpy(), color=C1, lw=1.4)
        ax.scatter([last_d], [last_v], color=HIGHLIGHT, zorder=5, s=30)
        ax.annotate(
            f"{last_v:g} ({last_d.date()})",
            xy=(last_d, last_v),
            xytext=(-8, 10),
            textcoords="offset points",
            ha="right",
            color=HIGHLIGHT,
            fontsize=10,
        )
        ax.set_title(f"{ind.name} ({ind.units})", fontsize=12)

    def draw_bars(ax):
        labels = list(stats)
        vals = [stats[k]["percentile"] or 0.0 for k in labels]
        cols = [C1 if stats[k]["covered"] else MUTED for k in labels]
        ax.barh(labels, [100] * len(labels), color="#1b2030", height=0.55)
        bars = ax.barh(labels, vals, color=cols, height=0.55)
        ax.set_xlim(0, 100)
        ax.invert_yaxis()
        ax.set_xlabel("percentile of latest value within window")
        ax.set_title("Where the latest value sits", fontsize=12)
        for b, k in zip(bars, labels, strict=True):
            st = stats[k]
            txt = "n/a" if st["percentile"] is None else f"{st['percentile']:.0f}th pct"
            txt += f"  n={st['n']}"
            if not st["covered"]:
                txt += f"\nhistory starts {st['actual_start']}"
            ax.text(
                2,
                b.get_y() + b.get_height() / 2,
                txt,
                va="center",
                color=TEXT,
                fontsize=10,
                weight="bold",
            )

    fig, (a1, a2) = new_figure(2, gridspec_kw={"width_ratios": [2.2, 1]})
    draw_level(a1)
    draw_bars(a2)
    sub = " ".join(x for x in (p.get("sign_note", ""), c.notes) if x)
    header(fig, c.title or f"{ind.name}: level and percentile", sub)
    fig.subplots_adjust(top=0.82, bottom=0.12, left=0.05, right=0.98, wspace=0.18)
    foot = footer(fig, ctx)
    panels = []
    for draw in (draw_level, draw_bars):
        pf, (ax,) = new_figure(1, width=8)
        draw(ax)
        pf.subplots_adjust(top=0.9, bottom=0.12, left=0.14)
        panels.append(pf)
    data = {
        "chart_id": c.id,
        "template": "level_percentile",
        "indicator": iid,
        "latest": {"date": last_d.date().isoformat(), "value": last_v},
        "percentiles": stats,
        "sign_note": p.get("sign_note", ""),
        "notes": c.notes,
        "footer": foot,
        "series": series_json(s),
    }
    return RenderResult(fig, panels, data)
