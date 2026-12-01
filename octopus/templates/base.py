"""Shared theme and plumbing for templates.

Output for every chart: a 1600x700 PNG (dark theme), one PNG per panel for
narrow screens (panel_<n>.png, 800x700), and data.json with every plotted number.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from octopus.schema import Chart, Hypothesis, Indicator  # noqa: E402

FIG_W, FIG_H, DPI = 16, 7, 100  # 1600 x 700 px

BG = "#0f1117"
PANEL = "#151924"
GRID = "#2a3040"
TEXT = "#d7dce5"
MUTED = "#8b93a5"
C1 = "#4ea1ff"  # primary series
C2 = "#b08cff"  # secondary / analogue
HIGHLIGHT = "#ffd400"  # "since" highlight (yellow)
BREACH = "#ff5c5c"
OK = "#3ecf8e"
WARN = "#ffb020"

STATUS_COLORS = {
    "intact": OK,
    "weakening": WARN,
    "killed": BREACH,
    "expired": MUTED,
    "error": "#ff7ad9",
    "pending": MUTED,
}


@dataclass
class RenderContext:
    chart: Chart
    indicators: dict[str, Indicator]
    series: dict[str, pd.Series]
    hypotheses: dict[str, Hypothesis] = field(default_factory=dict)
    states: dict[str, Any] = field(default_factory=dict)  # HypState by id
    stale: dict[str, bool] = field(default_factory=dict)
    today: dt.date = field(default_factory=dt.date.today)


@dataclass
class RenderResult:
    figure: Any
    panels: list[Any]
    data: dict[str, Any]

    def save(self, out_dir: Path) -> list[Path]:
        out_dir.mkdir(parents=True, exist_ok=True)
        paths = [out_dir / "chart.png"]
        self.figure.savefig(paths[0], dpi=DPI, facecolor=BG)
        for i, p in enumerate(self.panels, 1):
            pp = out_dir / f"panel_{i}.png"
            p.savefig(pp, dpi=DPI, facecolor=BG)
            paths.append(pp)
        plt.close(self.figure)
        for p in self.panels:
            plt.close(p)
        import json

        (out_dir / "data.json").write_text(json.dumps(self.data, indent=1, default=str) + "\n")
        paths.append(out_dir / "data.json")
        return paths


def style_axes(ax) -> None:
    ax.set_facecolor(PANEL)
    for s in ax.spines.values():
        s.set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=10)
    ax.grid(True, color=GRID, linewidth=0.6, alpha=0.8)
    ax.xaxis.label.set_color(MUTED)
    ax.yaxis.label.set_color(MUTED)
    ax.title.set_color(TEXT)


def new_figure(ncols: int = 1, width: float = FIG_W, height: float = FIG_H, **kw):
    fig, axes = plt.subplots(1, ncols, figsize=(width, height), dpi=DPI, facecolor=BG, **kw)
    axes = list(axes) if ncols > 1 else [axes]
    for ax in axes:
        style_axes(ax)
    return fig, axes


def footer(fig, ctx: RenderContext, extra: str = "") -> str:
    """'As of' + source line, bottom-left. Returns the text."""
    parts = []
    for iid in ctx.chart.indicators:
        ind = ctx.indicators[iid]
        s = ctx.series.get(iid)
        last = s.index[-1].date().isoformat() if s is not None and len(s) else "n/a"
        flag = " STALE" if ctx.stale.get(iid) else ""
        parts.append(f"{ind.source.value}:{ind.source_id or ind.id} as of {last}{flag}")
    text = "  |  ".join(parts)
    if extra:
        text += "  |  " + extra
    fig.text(0.01, 0.012, text, color=MUTED, fontsize=9, ha="left", va="bottom")
    return text


def header(fig, title: str, subtitle: str = "") -> None:
    fig.text(0.01, 0.965, title, color=TEXT, fontsize=16, weight="bold", va="top")
    if subtitle:
        fig.text(0.01, 0.915, subtitle, color=MUTED, fontsize=10.5, va="top")


def series_json(s: pd.Series, decimals: int = 6) -> list[list[Any]]:
    return [[d.strftime("%Y-%m-%d"), round(float(v), decimals)] for d, v in s.dropna().items()]


def window(s: pd.Series, start: Any | None) -> pd.Series:
    return s[s.index >= pd.Timestamp(start)] if start else s
