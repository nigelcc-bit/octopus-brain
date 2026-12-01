"""Distance to trigger (hand-checked)."""

from pathlib import Path

import pandas as pd
import pytest

from octopus.config import load_config
from octopus.distance import DISTANCES, compute_distance
from octopus.svg import gauge_svg, gauge_x, sparkline_points, sparkline_svg
from octopus.tests_registry import TESTS

ROOT = Path(__file__).resolve().parents[1]
REG = load_config(ROOT / "config")


def S(vals, start="2026-11-02"):
    return pd.Series([float(v) for v in vals], index=pd.bdate_range(start, periods=len(vals)))


def test_every_test_has_a_distance_function():
    assert set(TESTS) <= set(DISTANCES)


def test_s4_t1_terms():
    t10 = S([2.30, 2.40, 2.45])  # last 2.45 on Wed 2026-11-04
    dgs10 = S([4.80, 4.70, 4.75, 4.90, 5.00, 5.10, 4.95])  # 5 sessions back: 4.70
    d = compute_distance(REG.hypotheses["S4-T1"], {"t10yie": t10, "dgs10": dgs10}, REG.indicators)
    be, rise = d["terms"]
    assert be["label"] == "T10YIE" and be["trigger_if"] == ">="
    assert be["value"] == 2.45 and be["threshold"] == 2.49 and be["as_of"] == "2026-11-04"
    assert be["gap"] == pytest.approx(-0.04) and be["gap_bp"] == pytest.approx(-4.0)
    assert be["triggered"] is False
    assert rise["value"] == 4.95 and rise["threshold"] == 4.70  # value 5 sessions earlier
    assert rise["gap_bp"] == pytest.approx(25.0) and rise["triggered"] is True
    assert rise["as_of"] == "2026-11-10"
    assert d["as_of"] == "2026-11-10" and d["trigger_requires"] == "all" and not d["inverted"]


def test_s4_t2_mixed_lags_use_each_inputs_latest():
    acm = S([1.10, 1.25], start="2026-11-24")  # latest 1.25 on 11-25 (above 1.22)
    kw = S([1.40], start="2026-11-20")  # latest 1.40 on 11-20 (below 1.49)
    d = compute_distance(REG.hypotheses["S4-T2"], {"acm_tp10": acm, "kw_tp10": kw}, REG.indicators)
    a, k = d["terms"]
    assert (a["label"], a["as_of"], a["gap_bp"], a["triggered"]) == (
        "ACM TP10",
        "2026-11-25",
        pytest.approx(3.0),
        True,
    )
    assert (k["label"], k["as_of"], k["gap_bp"], k["triggered"]) == (
        "KW TP10",
        "2026-11-20",
        pytest.approx(-9.0),
        False,
    )


def test_s4_t3_warmup_then_value():
    h = REG.hypotheses["S4-T3"]
    idx = pd.to_datetime(
        ["2026-12-30", "2026-12-31", "2027-01-01", "2027-01-04", "2027-01-05", "2027-01-06"]
    )
    x = pd.Series([10, 0, 1, 3, 6, 7], index=idx, dtype=float)
    y = pd.Series([0, 7, 8, 11, 13, 14], index=idx, dtype=float)
    (t,) = compute_distance(h, {"dgs10": y, "dgs2": x}, REG.indicators)["terms"]
    assert t["value"] is None and t["gap"] is None and t["triggered"] is None
    assert t["note"] == "warm-up: 4/20 daily changes since 2027-01-01"
    # With min_obs 4 the same data gives R^2 = (1.75/2.75)^2 = 0.404959 -> gap -0.025041.
    h4 = h.model_copy(update={"params": {**h.params, "min_obs": 4}})
    (t,) = compute_distance(h4, {"dgs10": y, "dgs2": x}, REG.indicators)["terms"]
    assert t["value"] == pytest.approx(0.404959, abs=1e-6)
    assert t["gap"] == pytest.approx(0.404959 - 0.43, abs=1e-6)
    assert t["gap_bp"] is None  # R^2 is not a percent
    assert t["trigger_if"] == "<" and t["triggered"] is True


def test_missing_input_gives_null_terms():
    d = compute_distance(REG.hypotheses["S4-T2"], {"acm_tp10": S([1.0])}, REG.indicators)
    assert d["terms"][1]["value"] is None and d["terms"][1]["gap"] is None


# ---------- gauge and sparkline geometry ----------


@pytest.mark.parametrize(
    "gap, span, x",
    [
        (0.0, 1.0, 100.0),
        (-0.34, 1.0, 67.7),
        (0.5, 1.0, 147.5),
        (-5, 1.0, 5.0),
        (5, 1.0, 195.0),
        (None, 1.0, None),
    ],
)
def test_gauge_x(gap, span, x):
    # Threshold at x=100; x = 100 + 95 * gap/span, clamped to [5, 195]. -0.34 -> 67.7.
    assert gauge_x(gap, span) == x


def test_gauge_svg_marks_trigger_side():
    above = gauge_svg(
        {"label": "a", "gap": -0.34, "gauge_span": 1.0, "trigger_if": ">=", "triggered": False}
    )
    assert '<rect x="100.0" y="4" width="100.0"' in above  # shaded right half
    below = gauge_svg(
        {"label": "b", "gap": 0.1, "gauge_span": 0.25, "trigger_if": "<", "triggered": False}
    )
    assert '<rect x="0" y="4" width="100.0"' in below  # shaded left half
    hit = gauge_svg(
        {"label": "c", "gap": 0.1, "gauge_span": 1, "trigger_if": ">=", "triggered": True}
    )
    assert "#ff5c5c" in hit.split("<rect")[-1]


def test_sparkline_last_six_months_scaled():
    s = pd.Series(
        [1.0, 100.0, 2.0, 4.0, 3.0],
        index=pd.to_datetime(
            ["2026-01-01", "2026-05-31", "2026-06-01", "2026-09-01", "2026-12-01"]
        ),
    )
    pts = sparkline_points(s, months=6)
    # 2026-01-01 and 2026-05-31 are more than 6 months before 2026-12-01: dropped.
    assert len(pts) == 3
    assert pts[0] == (2.0, 26.0)  # min (2.0) at the bottom-left
    assert pts[1][1] == 2.0  # max (4.0) at the top
    assert pts[2] == (118.0, 14.0)  # 3.0 is mid-range, last point at the right edge
    assert "<polyline" in sparkline_svg(s) and "<script" not in sparkline_svg(s)
    assert sparkline_svg(None) == "" and sparkline_points(pd.Series(dtype=float)) == []
