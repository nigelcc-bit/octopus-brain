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


# ---------- S4-T3: expanding R^2 from a start date (hand-checked) ----------

EXP_IDX = pd.to_datetime(
    ["2026-12-30", "2026-12-31", "2027-01-01", "2027-01-04", "2027-01-05", "2027-01-06"]
)
# Levels chosen so the daily changes from 2027-01-01 are dx = [1, 2, 3, 1], dy = [1, 3, 2, 1].
# The 2026-12-31 change (dx = -10, dy = +7) must be excluded.
EXP_X = pd.Series([10, 0, 1, 3, 6, 7], index=EXP_IDX, dtype=float)
EXP_Y = pd.Series([0, 7, 8, 11, 13, 14], index=EXP_IDX, dtype=float)


def test_expanding_r2_hand_checked():
    from octopus.tests_registry import expanding_r2

    r2, n = expanding_r2(EXP_Y, EXP_X, "2027-01-01")
    assert n.tolist() == [0, 0, 1, 2, 3, 4]
    assert r2.iloc[:3].isna().all()  # before start, and a single change has no correlation
    # 3 changes: dx [1,2,3], dy [1,3,2] -> corr 0.5 -> R^2 0.25
    assert r2.loc["2027-01-05"] == pytest.approx(0.25)
    # 4 changes: means 1.75/1.75, cov sum 1.75, ss 2.75 each -> corr 1.75/2.75 -> R^2 0.404959
    assert r2.loc["2027-01-06"] == pytest.approx((1.75 / 2.75) ** 2)
    assert r2.loc["2027-01-06"] == pytest.approx(0.404959, abs=1e-6)
    # Expanding, not rolling: a 3-change rolling window would give dx[2,3,1], dy[3,2,1] -> 0.25.
    assert r2.loc["2027-01-06"] != pytest.approx(0.25)


def test_expanding_r2_below_warmup_and_breach():
    df = pd.DataFrame({"y": EXP_Y, "x": EXP_X})
    out = TESTS["expanding_r2_below"](
        df, ["y", "x"], {"level": 0.43, "start": "2027-01-01", "min_obs": 4}
    )
    assert out["warmup"].tolist() == [True, True, True, True, True, False]
    # Warm-up sessions carry no value and no condition.
    assert out["value"].iloc[:5].isna().all() and out["condition"].iloc[:5].isna().all()
    # 2027-01-06: R^2 0.405 < 0.43 -> condition True
    assert bool(out["condition"].iloc[5]) is True
    assert out["value"].iloc[5] == pytest.approx(0.404959, abs=1e-6)
    out3 = TESTS["expanding_r2_below"](
        df, ["y", "x"], {"level": 0.43, "start": "2027-01-01", "min_obs": 3}
    )
    # min_obs 3: 2027-01-05 is evaluable with R^2 0.25 < 0.43
    assert out3["warmup"].tolist() == [True, True, True, True, False, False]
    assert out3["value"].loc["2027-01-05"] == pytest.approx(0.25)


def test_expanding_r2_default_min_obs_is_20():
    idx = pd.bdate_range("2026-12-28", periods=30)
    x = pd.Series(np.arange(30, dtype=float) ** 1.5, index=idx)
    y = 2 * x + np.sin(np.arange(30))
    out = TESTS["expanding_r2_below"](
        pd.DataFrame({"y": y, "x": x}), ["y", "x"], {"level": 0.43, "start": "2027-01-01"}
    )
    n_since = (idx >= "2027-01-01").cumsum()
    assert (out["warmup"].to_numpy() == (n_since < 20)).all()
