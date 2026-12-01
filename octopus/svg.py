"""Tiny inline SVGs for the site, generated in Python (no JS)."""

from __future__ import annotations

import html
import math
from typing import Any

import pandas as pd

TRACK = "#2a3040"
TRIGGER_ZONE = "rgba(255,92,92,0.28)"
THRESH = "#d7dce5"
DOT_OK = "#4ea1ff"
DOT_HIT = "#ff5c5c"
LINE = "#4ea1ff"
END = "#ffd400"

W, H, PAD = 200, 14, 5


def gauge_x(gap: float | None, span: float) -> float | None:
    """x position (0..200) of the value; threshold at the centre (100).

    The dot reaches the edge (PAD or W-PAD) when |gap| >= span and is clamped there.
    """
    if gap is None or not math.isfinite(gap) or span <= 0:
        return None
    frac = max(-1.0, min(1.0, gap / span))
    return round(W / 2 + frac * (W / 2 - PAD), 1)


def gauge_svg(t: dict[str, Any]) -> str:
    """Horizontal gauge: shaded trigger side, threshold tick at the centre, value dot."""
    x = gauge_x(t.get("gap"), float(t.get("gauge_span") or 1.0))
    above = t.get("trigger_if") in (">=", ">")
    zone_x = W / 2 if above else 0
    title = html.escape(
        f"{t.get('label', '')}: value minus threshold; shaded side triggers", quote=True
    )
    parts = [
        f'<svg class="gauge" viewBox="0 0 {W} {H}" preserveAspectRatio="none" role="img" '
        f'aria-label="{title}"><title>{title}</title>',
        f'<rect x="0" y="4" width="{W}" height="6" rx="3" fill="{TRACK}"/>',
        f'<rect x="{zone_x}" y="4" width="{W / 2}" height="6" fill="{TRIGGER_ZONE}"/>',
        f'<rect x="{W / 2 - 0.75}" y="1" width="1.5" height="12" fill="{THRESH}"/>',
    ]
    if x is not None:
        col = DOT_HIT if t.get("triggered") else DOT_OK
        # A bar, not a circle: the gauge stretches horizontally with the card.
        parts.append(f'<rect x="{x - 1.5}" y="0.5" width="3" height="13" rx="1.5" fill="{col}"/>')
    parts.append("</svg>")
    return "".join(parts)


def sparkline_points(
    s: pd.Series, months: int = 6, width: int = 120, height: int = 28, pad: float = 2.0
) -> list[tuple[float, float]]:
    """Points of the last ``months`` of observations scaled into the box (y down)."""
    s = s.dropna()
    if s.empty:
        return []
    s = s[s.index >= s.index[-1] - pd.DateOffset(months=months)]
    if len(s) == 1:
        return [(width - pad, height / 2)]
    t0, t1 = s.index[0].value, s.index[-1].value
    lo, hi = float(s.min()), float(s.max())
    rng = (hi - lo) or 1.0
    pts = []
    for ts, v in s.items():
        x = pad + (ts.value - t0) / (t1 - t0) * (width - 2 * pad)
        y = pad + (1 - (float(v) - lo) / rng) * (height - 2 * pad)
        if hi == lo:
            y = height / 2
        pts.append((round(x, 1), round(y, 1)))
    return pts


def sparkline_svg(s: pd.Series | None, months: int = 6, label: str = "") -> str:
    if s is None:
        return ""
    pts = sparkline_points(s, months)
    if not pts:
        return ""
    lab = html.escape(label or f"last {months} months", quote=True)
    poly = " ".join(f"{x},{y}" for x, y in pts)
    ex, ey = pts[-1]
    return (
        f'<svg class="spark" viewBox="0 0 120 28" role="img" aria-label="{lab}">'
        f"<title>{lab}</title>"
        f'<polyline points="{poly}" fill="none" stroke="{LINE}" stroke-width="1.3" '
        f'stroke-linejoin="round"/><circle cx="{ex}" cy="{ey}" r="2" fill="{END}"/></svg>'
    )
