import numpy as np
import pandas as pd
import pytest

from octopus.derive import DERIVE_FNS
from octopus.tests_registry import TESTS, rolling_r2

IDX = pd.bdate_range("2026-12-01", periods=8)


def test_breakeven_rising_with_yield_hand_checked():
    df = pd.DataFrame(
        {
            "be": [2.40, 2.45, 2.49, 2.50, 2.52, 2.48, 2.55, np.nan],
            "y": [4.00, 4.10, 4.05, 4.00, 4.20, 4.30, 3.90, 4.50],
        },
        index=IDX,
    )
    out = TESTS["breakeven_rising_with_yield"](
        df, ["be", "y"], {"level": 2.49, "rising_lookback": 1}
    )
    # row0: no prior yield -> NA
    # row1: be 2.45 < 2.49 -> False; row2: 2.49>=2.49 but y fell -> False
    # row3: 2.50, y fell -> False; row4: 2.52, y rose -> True
    # row5: 2.48 < level -> False; row6: 2.55 but y fell -> False; row7: be NA -> NA
    assert out["condition"].tolist() == [pd.NA, False, False, False, True, False, False, pd.NA]
    assert out["value"].iloc[4] == pytest.approx(2.52)


def test_all_at_or_above_hand_checked():
    df = pd.DataFrame(
        {"acm": [1.20, 1.22, 1.30, np.nan], "kw": [1.60, 1.49, 1.40, 1.6]}, index=IDX[:4]
    )
    out = TESTS["all_at_or_above"](df, ["acm", "kw"], {"levels": [1.22, 1.49]})
    assert out["condition"].tolist() == [False, True, False, pd.NA]
    # min margin: row0 min(-0.02, 0.11) = -0.02; row2 min(0.08, -0.09) = -0.09
    assert out["value"].iloc[0] == pytest.approx(-0.02)
    assert out["value"].iloc[1] == pytest.approx(0.0)
    assert out["value"].iloc[2] == pytest.approx(-0.09)


def test_rolling_r2_hand_checked():
    # dx = [1, -1, 2, 0], dy = 2*dx exactly -> R^2 = 1
    x = pd.Series([0, 1, 0, 2, 2], dtype=float)
    y = 2 * x + 5
    assert rolling_r2(y, x, 4).iloc[-1] == pytest.approx(1.0)
    # dx = [1, -1, 1, -1], dy = [1, 1, -1, -1] -> corr = 0 -> R^2 = 0
    x = pd.Series([0, 1, 0, 1, 0], dtype=float)
    y = pd.Series([0, 1, 2, 1, 0], dtype=float)
    assert rolling_r2(y, x, 4).iloc[-1] == pytest.approx(0.0)
    # dx = [1,2,3], dy = [1,3,2]: corr = 0.5 -> R^2 = 0.25
    x = pd.Series([0, 1, 3, 6], dtype=float)
    y = pd.Series([0, 1, 4, 6], dtype=float)
    r2 = rolling_r2(y, x, 3)
    assert r2.iloc[-1] == pytest.approx(0.25)
    assert r2.iloc[:3].isna().all()


def test_rolling_r2_below():
    x = pd.Series([0, 1, 3, 6], dtype=float, index=IDX[:4])
    y = pd.Series([0, 1, 4, 6], dtype=float, index=IDX[:4])
    out = TESTS["rolling_r2_below"](
        pd.DataFrame({"y": y, "x": x}), ["y", "x"], {"level": 0.43, "window": 3}
    )
    assert out["condition"].tolist() == [pd.NA, pd.NA, pd.NA, True]


def test_derive_spread_aligns():
    a = pd.Series([3.0, 4.0, 5.0], index=IDX[:3])
    b = pd.Series([1.0, 1.5], index=IDX[1:3])
    s = DERIVE_FNS["spread"](a, b)
    assert s.tolist() == [3.0, 3.5]
