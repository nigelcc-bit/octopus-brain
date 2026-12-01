"""Display formatting (site only; JSON keeps raw values)."""

import math

import pytest

from octopus.fmt import MINUS, format_bp, format_change, format_gap, format_value, suffix_for

M = MINUS


@pytest.mark.parametrize(
    "v, units, dec, suffix, out",
    [
        (0.610993, "percent", 2, None, "0.61%"),
        (4.94, "percent", 2, None, "4.94%"),
        (59258.4, "USD", 0, None, "$59,258"),
        (1234567.891, "USD", 2, None, "$1,234,567.89"),
        (-1500, "USD", 0, None, f"{M}$1,500"),
        (2.0, "sat/vB", 1, None, "2.0 sat/vB"),
        (-0.444, "index (standard deviations)", 2, None, f"{M}0.44"),
        (0.25, "percentage points", 2, None, "0.25 pp"),
        (7344.73, "index", 2, None, "7,344.73"),
        (0.72, "R²", 2, "", "0.72"),
        (0.61, "percent", 3, " pct", "0.610 pct"),  # display_suffix override
        (-0.001, "percent", 2, None, "0.00%"),  # no "-0.00"
        (None, "percent", 2, None, "n/a"),
        (math.nan, "percent", 2, None, "n/a"),
    ],
)
def test_format_value(v, units, dec, suffix, out):
    assert format_value(v, units, dec, suffix) == out


def test_default_precision_is_two_dp():
    assert format_value(1.23456, "percent") == "1.23%"
    assert format_value(2.5, "widgets") == "2.50 widgets"


@pytest.mark.parametrize(
    "units, suffix",
    [
        ("percent", "%"),
        ("Percent", "%"),
        ("percentage points", " pp"),
        ("USD", ""),
        ("index", ""),
        ("index (standard deviations)", ""),
        ("sat/vB", " sat/vB"),
        ("", ""),
    ],
)
def test_suffix_for(units, suffix):
    assert suffix_for(units) == suffix


def test_bp_and_gaps():
    assert format_bp(-0.34) == f"{M}34 bp"
    assert format_bp(0.1234) == "+12 bp"
    assert format_bp(0.0) == "±0 bp"
    assert format_bp(None) == "n/a"
    assert format_gap(-0.6012, "percent") == f"{M}60 bp"
    assert format_gap(0.25, "percentage points") == "+25 bp"
    assert format_gap(0.29, "R²") == "+0.29"
    assert format_gap(-0.0123, "index", 3) == f"{M}0.012"


@pytest.mark.parametrize(
    "old, new, units, dec, out",
    [
        (4.80, 4.94, "percent", 2, "+14 bp"),
        (0.30, 0.25, "percentage points", 2, f"{M}5 bp"),
        (60000, 61920, "USD", 0, "+3.2%"),  # USD changes as percent
        (61920, 59258, "USD", 0, f"{M}4.3%"),
        (-0.40, -0.444, "index (standard deviations)", 2, f"{M}0.04"),
        (1.0, 2.0, "sat/vB", 1, "+1.0 sat/vB"),
        (None, 2.0, "percent", 2, "n/a"),
        (0, 5, "USD", 0, "n/a"),
    ],
)
def test_format_change(old, new, units, dec, out):
    assert format_change(old, new, units, dec) == out
