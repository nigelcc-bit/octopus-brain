"""spread_threshold: series with the hypothesis threshold line(s), breach periods
shaded and a status badge.

params:
  start: first date shown (default: 2 years before the last observation)
  plot: "indicators" (default) or "value" (the test's headline value, e.g. rolling R^2)
  series: indicator ids to draw on the main axis (default: first chart indicator)
  levels: {indicator_id or "value": threshold}
  secondary: optional indicator id drawn on a right-hand axis
  value_label: label for plot=value
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from octopus.evaluate import aligned_frame, run_test
from octopus.templates.base import (
    BREACH,
    C1,
    C2,
    MUTED,
    STATUS_COLORS,
    TEXT,
    RenderContext,
    RenderResult,
    footer,
    header,
    new_figure,
    series_json,
    style_axes,
)

PALETTE = [C1, "#3ecf8e", C2, "#ffb020"]


def breach_periods(breach: pd.Series) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Contiguous runs where breach is True -> [(first_date, last_date)]."""
    b = breach.fillna(False).astype(bool)
    out, start, prev = [], None, None
    for d, v in b.items():
        if v and start is None:
            start = d
        if not v and start is not None:
            out.append((start, prev))
            start = None
        prev = d
    if start is not None:
        out.append((start, prev))
    return out


def render(ctx: RenderContext) -> RenderResult:
    c, p = ctx.chart, ctx.chart.params
    hid = c.hypotheses[0] if c.hypotheses else None
    h = ctx.hypotheses.get(hid) if hid else None
    test_out = run_test(h, aligned_frame(h, ctx.series)) if h else None
    last = max(ctx.series[i].index[-1] for i in c.indicators)
    start = pd.Timestamp(p.get("start", last - pd.DateOffset(years=2)))
    fig, (ax,) = new_figure(1)
    data: dict[str, Any] = {"chart_id": c.id, "template": "spread_threshold", "series": {}}
    levels = p.get("levels", {})
    if p.get("plot", "indicators") == "value":
        v = test_out["value"].dropna()
        v = v[v.index >= start]
        ax.plot(v.index, v.to_numpy(), color=C1, lw=1.8, label=p.get("value_label", "value"))
        data["series"]["value"] = series_json(v)
        if v.empty:
            ax.text(
                0.5,
                0.8,
                "no evaluable value yet",
                transform=ax.transAxes,
                ha="center",
                va="center",
                color=MUTED,
                fontsize=14,
            )
            ax.set_xlim(start, max(last, start + pd.Timedelta(days=30)))
            ax.set_ylim(0, 1)
    else:
        for i, sid in enumerate(p.get("series", [c.indicators[0]])):
            s = ctx.series[sid]
            s = s[s.index >= start]
            ax.plot(
                s.index, s.to_numpy(), color=PALETTE[i % 4], lw=1.8, label=ctx.indicators[sid].name
            )
            data["series"][sid] = series_json(s)
    for i, (k, lv) in enumerate(levels.items()):
        col = PALETTE[i % 4] if k != "value" else C1
        ax.axhline(float(lv), color=col, lw=1.1, ls="--", alpha=0.9)
        ax.annotate(
            f"{k} threshold {lv}",
            xy=(1.0, float(lv)),
            xycoords=("axes fraction", "data"),
            xytext=(-6, 4),
            textcoords="offset points",
            ha="right",
            color=col,
            fontsize=9,
        )
    data["levels"] = levels
    if p.get("secondary"):
        sid = p["secondary"]
        s2 = ctx.series[sid]
        s2 = s2[s2.index >= start]
        ax2 = ax.twinx()
        style_axes(ax2)
        ax2.grid(False)
        ax2.plot(
            s2.index,
            s2.to_numpy(),
            color=MUTED,
            lw=1.1,
            alpha=0.8,
            label=f"{ctx.indicators[sid].name} (rhs)",
        )
        ax2.legend(
            loc="upper right", fontsize=9, facecolor="#1b2030", edgecolor="#2a3040", labelcolor=TEXT
        )
        data["series"][sid] = series_json(s2)
    periods: list[list[str]] = []
    if test_out is not None:
        br = test_out["breach"]
        br = br[br.index >= start]
        for a, b in breach_periods(br):
            ax.axvspan(a, b + pd.Timedelta(days=1), color=BREACH, alpha=0.18, lw=0)
            periods.append([a.date().isoformat(), b.date().isoformat()])
        ax.axvline(pd.Timestamp(h.frozen_date), color=MUTED, lw=1, ls=":")
        ax.annotate(
            f"frozen {h.frozen_date}",
            xy=(pd.Timestamp(h.frozen_date), 1.0),
            xycoords=("data", "axes fraction"),
            xytext=(4, -14),
            textcoords="offset points",
            color=MUTED,
            fontsize=9,
        )
    data["breach_periods"] = periods
    ax.legend(
        loc="upper left", fontsize=9, facecolor="#1b2030", edgecolor="#2a3040", labelcolor=TEXT
    )
    # Status badge
    status = "n/a"
    if hid and hid in ctx.states:
        st = ctx.states[hid]
        status = st.status.value
        badge = f"{hid}: {status.upper()}"
        if st.streak:
            badge += f"  ({st.streak}/{h.persistence_sessions})"
        if h is not None and not h.pre_registered:
            fig.text(
                0.99,
                0.875,
                "post-hoc trigger (not pre-registered)",
                ha="right",
                va="top",
                fontsize=10,
                color=STATUS_COLORS["weakening"],
            )
        fig.text(
            0.99,
            0.955,
            badge,
            ha="right",
            va="top",
            fontsize=13,
            weight="bold",
            color="#0f1117",
            bbox=dict(boxstyle="round,pad=0.4", fc=STATUS_COLORS.get(status, MUTED), ec="none"),
        )
    data["status"] = status
    data["pre_registered"] = None if h is None else h.pre_registered
    title = c.title or (h.claim if h else ctx.indicators[c.indicators[0]].name)
    sub = c.notes or (h.notes if h else "")
    header(fig, title, sub)
    fig.subplots_adjust(top=0.84, bottom=0.1, left=0.05, right=0.95)
    data["footer"] = footer(fig, ctx, "shaded = rule breached (daily, before persistence)")
    data["hypothesis"] = hid
    return RenderResult(fig, [], data)
