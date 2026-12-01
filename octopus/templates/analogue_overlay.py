"""analogue_overlay: current path vs a historical analogue, two panels.

Panel 1 (calendar-aligned): both paths normalised to 100 at their anchor dates
(current_start / analogue_start), x = trading sessions since the anchor.
Panel 2 (peak-aligned): x = sessions relative to each path's peak. The remainder
of the analogue path after the matching offset is rescaled onto today's close and
drawn dotted, labelled "illustration".

All annotations are computed (see ``annotations``), never typed in.

params:
  current_start, analogue_start, analogue_end: dates (required)
  analogue_peak_before: optional date; the analogue peak is searched in
                        [analogue_start, analogue_peak_before] (default: analogue_end)
  highlight_since: optional date; current data after it is drawn in yellow
  align: list, subset of [calendar, peak] (default both)
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
import pandas as pd

from octopus.templates.base import (
    C1,
    C2,
    HIGHLIGHT,
    MUTED,
    TEXT,
    RenderContext,
    RenderResult,
    footer,
    header,
    new_figure,
)


def normalise(s: pd.Series, anchor: Any) -> pd.Series:
    """Rebase to 100 at the last observation on or before ``anchor``; drop earlier dates."""
    a = pd.Timestamp(anchor)
    before = s[s.index <= a]
    if before.empty:
        raise ValueError(f"no observation on or before anchor {a.date()}")
    base_date = before.index[-1]
    out = s[s.index >= base_date] / before.iloc[-1] * 100.0
    return out


@dataclass
class PathStats:
    high: float
    high_date: str
    high_session: int
    low: float
    low_date: str
    low_session: int
    peak: float
    peak_date: str
    peak_session: int
    last: float
    last_date: str
    sessions: int


def path_stats(p: pd.Series, peak_until: Any | None = None) -> PathStats:
    q = p if peak_until is None else p[p.index <= pd.Timestamp(peak_until)]
    hi_i = int(np.argmax(p.to_numpy()))
    lo_i = int(np.argmin(p.to_numpy()))
    pk_i = int(np.argmax(q.to_numpy()))
    d = p.index
    return PathStats(
        high=float(p.iloc[hi_i]),
        high_date=d[hi_i].date().isoformat(),
        high_session=hi_i,
        low=float(p.iloc[lo_i]),
        low_date=d[lo_i].date().isoformat(),
        low_session=lo_i,
        peak=float(q.iloc[pk_i]),
        peak_date=d[pk_i].date().isoformat(),
        peak_session=pk_i,
        last=float(p.iloc[-1]),
        last_date=d[-1].date().isoformat(),
        sessions=len(p) - 1,
    )


def path_correlations(cur: pd.Series, ana: pd.Series) -> dict[str, float | int | None]:
    """Correlation of levels and of daily returns over the overlapping session count."""
    n = min(len(cur), len(ana))
    a = cur.to_numpy()[:n]
    b = ana.to_numpy()[:n]
    out: dict[str, float | int | None] = {"overlap_sessions": n}
    out["corr_levels"] = float(np.corrcoef(a, b)[0, 1]) if n >= 3 else None
    ra, rb = np.diff(a) / a[:-1], np.diff(b) / b[:-1]
    out["corr_returns"] = float(np.corrcoef(ra, rb)[0, 1]) if len(ra) >= 3 else None
    for k in ("corr_levels", "corr_returns"):
        if out[k] is not None and not math.isfinite(out[k]):
            out[k] = None
    return out


def annotations(
    cur: pd.Series, ana: pd.Series, analogue_peak_before: Any | None = None
) -> dict[str, Any]:
    """Every number printed on the chart. ``cur``/``ana`` are normalised paths."""
    cs = path_stats(cur)
    as_ = path_stats(ana, analogue_peak_before)
    days_from_peak = cs.sessions - cs.peak_session
    cur_dd = cs.last / cs.peak - 1.0
    k = as_.peak_session + days_from_peak
    ana_at_same = float(ana.iloc[k]) if k < len(ana) else None
    ana_dd_same = (ana_at_same / as_.peak - 1.0) if ana_at_same is not None else None
    ana_max_dd = float(ana.iloc[as_.peak_session :].min() / as_.peak - 1.0)
    return {
        "current": asdict(cs),
        "analogue": asdict(as_),
        "days_from_peak": days_from_peak,
        "current_drawdown": cur_dd,
        "analogue_drawdown_same_day": ana_dd_same,
        "analogue_max_drawdown_after_peak": ana_max_dd,
        **path_correlations(cur, ana),
    }


def illustration_path(
    cur: pd.Series, ana: pd.Series, cur_peak_session: int, ana_peak_session: int
) -> pd.Series:
    """Remainder of the analogue after the matching offset, rescaled onto today's close.

    Indexed by sessions relative to the current peak.
    """
    offset = (len(cur) - 1) - cur_peak_session
    k = ana_peak_session + offset
    if k >= len(ana) - 1:
        return pd.Series(dtype=float)
    rest = ana.iloc[k:].to_numpy() / ana.iloc[k] * cur.iloc[-1]
    x = np.arange(offset, offset + len(rest))
    return pd.Series(rest, index=x)


def render(ctx: RenderContext) -> RenderResult:
    c, p = ctx.chart, ctx.chart.params
    s = ctx.series[c.indicators[0]].dropna()
    cur = normalise(s, p["current_start"])
    ana_full = normalise(s, p["analogue_start"])
    ana = ana_full[ana_full.index <= pd.Timestamp(p["analogue_end"])]
    if len(ana) < 10 or len(cur) < 2:
        raise ValueError("not enough history for the analogue window")
    peak_before = p.get("analogue_peak_before")
    ann = annotations(cur, ana, peak_before)
    cs, as_ = ann["current"], ann["analogue"]
    align = p.get("align", ["calendar", "peak"])
    hl = pd.Timestamp(p["highlight_since"]) if p.get("highlight_since") else None

    fig, axes = new_figure(ncols=len(align))
    panels_out, data_panels = [], {}

    for mode in align:
        for target in ("combined", "single"):
            if target == "combined":
                ax = axes[align.index(mode)]
            else:
                pf, (ax,) = new_figure(1, width=8)
                panels_out.append(pf)
            if mode == "calendar":
                xc = np.arange(len(cur))
                xa = np.arange(len(ana))
                ax.set_xlabel(
                    f"sessions since anchor (current {p['current_start']}, "
                    f"analogue {p['analogue_start']})"
                )
                ax.set_title("Calendar-aligned (100 = anchor close)", fontsize=12)
            else:
                xc = np.arange(len(cur)) - cs["peak_session"]
                xa = np.arange(len(ana)) - as_["peak_session"]
                ax.set_xlabel("sessions from peak")
                ax.set_title("Peak-aligned", fontsize=12)
                ax.axvline(0, color=MUTED, lw=0.8, ls=":")
            ax.plot(
                xa,
                ana.to_numpy(),
                color=C2,
                lw=1.6,
                label=f"analogue {p['analogue_start']} to {p['analogue_end']}",
            )
            if hl is not None:
                old = cur.index <= hl
                ax.plot(xc[old], cur.to_numpy()[old], color=C1, lw=2.0, label="current")
                new = cur.index >= cur.index[old][-1] if old.any() else ~old
                ax.plot(
                    xc[new],
                    cur.to_numpy()[new],
                    color=HIGHLIGHT,
                    lw=2.2,
                    label=f"since {hl.date()}",
                )
            else:
                ax.plot(xc, cur.to_numpy(), color=C1, lw=2.0, label="current")
            if mode == "peak":
                ill = illustration_path(cur, ana, cs["peak_session"], as_["peak_session"])
                if len(ill):
                    ax.plot(
                        ill.index,
                        ill.to_numpy(),
                        color=C2,
                        lw=1.4,
                        ls=":",
                        label="illustration (analogue rescaled to today)",
                    )
                    data_panels["illustration"] = [
                        [int(i), round(float(v), 4)] for i, v in ill.items()
                    ]
            ax.legend(
                loc="upper left",
                fontsize=9,
                facecolor="#1b2030",
                edgecolor="#2a3040",
                labelcolor=TEXT,
            )
            if target == "single":
                pf.subplots_adjust(top=0.9, bottom=0.12)

    def pct(x):
        return "n/a" if x is None else f"{x * 100:+.1f}%"

    def num(x):
        return "n/a" if x is None else f"{x:.2f}"

    lines = [
        f"current: high {cs['high']:.1f} ({cs['high_date']}), low {cs['low']:.1f} "
        f"({cs['low_date']}), last {cs['last']:.1f}",
        f"analogue: high {as_['high']:.1f} ({as_['high_date']}), low {as_['low']:.1f} "
        f"({as_['low_date']}), peak {as_['peak_date']}",
        f"{ann['days_from_peak']} sessions from current peak ({cs['peak_date']}); drawdown "
        f"{pct(ann['current_drawdown'])} vs analogue {pct(ann['analogue_drawdown_same_day'])} "
        f"at the same offset",
        f"path corr over {ann['overlap_sessions']} sessions: levels {num(ann['corr_levels'])}, "
        f"daily returns {num(ann['corr_returns'])}",
    ]
    title = c.title or f"{ctx.indicators[c.indicators[0]].name}: analogue overlay"
    header(fig, title, c.notes)
    fig.text(0.99, 0.965, "\n".join(lines), color=TEXT, fontsize=9.5, ha="right", va="top")
    fig.subplots_adjust(top=0.80, bottom=0.12, left=0.05, right=0.99, wspace=0.12)
    foot = footer(fig, ctx)
    data = {
        "chart_id": c.id,
        "template": "analogue_overlay",
        "notes": c.notes,
        "footer": foot,
        "params": {k: str(v) for k, v in p.items()},
        "annotations": ann,
        "annotation_text": lines,
        "current": [[d.strftime("%Y-%m-%d"), round(float(v), 4)] for d, v in cur.items()],
        "analogue": [[d.strftime("%Y-%m-%d"), round(float(v), 4)] for d, v in ana.items()],
        **data_panels,
    }
    return RenderResult(fig, panels_out, data)
