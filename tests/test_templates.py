"""Every template rendered against fixtures; computed annotations vs hand-checked values."""

import datetime as dt
import json
from pathlib import Path

import pandas as pd
import pytest
from PIL import Image

from octopus.config import load_config
from octopus.evaluate import run_evaluate
from octopus.pipeline import run_fetch
from octopus.render import render_all
from octopus.store import Store
from octopus.templates.analogue_overlay import annotations, illustration_path, normalise
from octopus.templates.checklist_scorecard import CAPTION
from octopus.templates.level_percentile import percentile_of_last
from octopus.templates.spread_threshold import breach_periods
from tests.fixture_sources import FIXTURE_FETCHERS

ROOT = Path(__file__).resolve().parents[1]
TODAY = dt.date(2026, 12, 1)


def S(vals, start="2026-01-05"):
    return pd.Series([float(v) for v in vals], index=pd.bdate_range(start, periods=len(vals)))


# ---------- analogue_overlay annotations (hand-checked) ----------

CUR = S([100, 110, 120, 108, 102])
ANA = S([100, 105, 125, 100, 90, 95, 110], start="2018-01-02")


def test_normalise_uses_last_obs_on_or_before_anchor():
    s = S([50, 55, 60])  # Mon 5, Tue 6, Wed 7 Jan 2026
    with pytest.raises(ValueError):
        normalise(s, "2026-01-04")  # Sunday before the first observation
    n = normalise(s, "2026-01-06")
    assert n.tolist() == [100.0, pytest.approx(109.0909, abs=1e-4)]
    # A non-trading anchor uses the last close before it (Sat 10 Jan -> Fri 9 Jan).
    s2 = S([50, 55, 60, 64, 80, 40])  # Mon 5 .. Mon 12 Jan
    n2 = normalise(s2, "2026-01-10")
    assert n2.index[0] == pd.Timestamp("2026-01-09") and n2.iloc[-1] == 50.0


def test_analogue_annotations_hand_checked():
    a = annotations(CUR, ANA)
    c, an = a["current"], a["analogue"]
    assert (c["high"], c["high_session"], c["low"], c["low_session"]) == (120, 2, 100, 0)
    assert (c["peak_session"], c["last"], c["sessions"]) == (2, 102, 4)
    assert (an["peak"], an["peak_session"]) == (125, 2)
    assert a["days_from_peak"] == 2
    assert a["current_drawdown"] == pytest.approx(102 / 120 - 1)  # -15.0%
    assert a["current_drawdown"] == pytest.approx(-0.15)
    assert a["analogue_drawdown_same_day"] == pytest.approx(-0.28)  # 90/125 - 1
    assert a["analogue_max_drawdown_after_peak"] == pytest.approx(-0.28)
    # Levels over 5 sessions: cov 370, ss 248 and 670 -> 370/sqrt(166160) = 0.90769
    assert a["overlap_sessions"] == 5
    assert a["corr_levels"] == pytest.approx(0.90769, abs=1e-4)
    # Returns: cur [.1, .0909, -.1, -.0556], ana [.05, .1905, -.2, -.1] -> 0.9266
    assert a["corr_returns"] == pytest.approx(0.9266, abs=1e-3)


def test_analogue_peak_window_restriction():
    # Restricting the peak search to the first 2 sessions moves the peak to 105 @ 1.
    a = annotations(CUR, ANA, analogue_peak_before=ANA.index[1])
    assert a["analogue"]["peak"] == 105 and a["analogue"]["peak_session"] == 1
    # Same offset (2 sessions after peak) -> session 3 -> 100/105 - 1
    assert a["analogue_drawdown_same_day"] == pytest.approx(100 / 105 - 1)
    # The overall high is still reported separately.
    assert a["analogue"]["high"] == 125


def test_illustration_path_rescaled_to_today():
    ill = illustration_path(CUR, ANA, cur_peak_session=2, ana_peak_session=2)
    # offset 2 -> analogue from session 4: [90, 95, 110] / 90 * 102
    assert ill.index.tolist() == [2, 3, 4]
    assert ill.tolist() == pytest.approx([102.0, 107.6667, 124.6667], abs=1e-4)
    assert illustration_path(CUR, ANA[:5], 2, 2).empty


# ---------- level_percentile (hand-checked) ----------


def test_percentile_of_last():
    s = S([1, 2, 3, 4, 5, 3])
    full = percentile_of_last(s, None)
    assert full["percentile"] == pytest.approx(400 / 6)  # 4 of 6 values <= 3
    w = percentile_of_last(s, s.index[2])
    assert w["percentile"] == 50.0 and w["n"] == 4 and w["covered"]  # [3,4,5,3]
    early = percentile_of_last(s, "2009-01-01")
    assert not early["covered"] and early["actual_start"] == "2026-01-05"


# ---------- spread_threshold ----------


def test_breach_periods():
    b = pd.Series(
        [False, True, True, pd.NA, True, False, True],
        index=pd.bdate_range("2026-01-05", periods=7),
        dtype="boolean",
    )
    got = [(a.date().isoformat(), z.date().isoformat()) for a, z in breach_periods(b)]
    assert got == [
        ("2026-01-06", "2026-01-07"),
        ("2026-01-09", "2026-01-09"),
        ("2026-01-13", "2026-01-13"),
    ]


# ---------- every template renders against fixtures ----------


@pytest.fixture(scope="module")
def rendered(tmp_path_factory):
    d = tmp_path_factory.mktemp("render")
    reg = load_config(ROOT / "config")
    store = Store(d / "public", d / "vault")
    series, runs = run_fetch(reg, store, TODAY, fetchers=FIXTURE_FETCHERS)
    usable = {k: r.usable for k, r in runs.items()}
    states, _ = run_evaluate(reg, store, series, usable, TODAY, "t")
    res = render_all(reg, store, series, states, {k: not v for k, v in usable.items()}, TODAY)
    return reg, store, res


def test_all_charts_render(rendered):
    reg, store, res = rendered
    assert set(res) == set(reg.charts)
    templates = {reg.charts[k].template.value for k in res}
    assert templates == {
        "analogue_overlay",
        "spread_threshold",
        "level_percentile",
        "checklist_scorecard",
    }
    for cid, r in res.items():
        assert r["status"] == "ok", (cid, r["error"])
        out = store.root(reg.charts[cid].visibility) / "charts" / cid
        with Image.open(out / "chart.png") as im:
            assert im.size == (1600, 700)
        data = json.loads((out / "data.json").read_text())
        assert data["chart_id"] == cid and "as of" in data["footer"]


def test_two_panel_charts_have_panel_pngs(rendered):
    reg, store, res = rendered
    for cid in ("nfci-percentile", "spx-2018-analogue"):
        out = store.root(reg.charts[cid].visibility) / "charts" / cid
        for n in (1, 2):
            with Image.open(out / f"panel_{n}.png") as im:
                assert im.size == (800, 700)


def test_vault_charts_only_in_vault(rendered):
    reg, store, _ = rendered
    assert (store.vault_root / "charts/spx-2018-analogue/chart.png").exists()
    assert (store.vault_root / "charts/hy-oas-percentile/chart.png").exists()
    assert not (store.public_root / "charts/spx-2018-analogue").exists()
    assert not (store.public_root / "charts/hy-oas-percentile").exists()


def test_checklist_caption_and_rows(rendered):
    _, store, _ = rendered
    d = json.loads((store.public_root / "charts/s4-checklist/data.json").read_text())
    assert d["caption"] == CAPTION == "signals chosen after the fact; n small"
    assert len(d["rows"]) == 12
    # Hand-checked from fixtures: DGS10 2026-11-13 = 4.88 vs 2026-11-06 = 4.75 -> rising.
    row = next(r for r in d["rows"] if r["date"] == "2026-11-13")
    assert row["DGS10 rising (5d)"] is True and row["total"] == 1


def test_spread_threshold_status_badge(rendered):
    _, store, _ = rendered
    d = json.loads((store.public_root / "charts/s4-t1-breakeven/data.json").read_text())
    assert d["status"] == "intact" and d["levels"] == {"t10yie": 2.49}
    d3 = json.loads((store.public_root / "charts/s4-t3-r2/data.json").read_text())
    assert d3["status"] == "pending"


def test_nfci_sign_note_on_chart(rendered):
    _, store, _ = rendered
    d = json.loads((store.public_root / "charts/nfci-percentile/data.json").read_text())
    assert "positive = tighter" in d["sign_note"]


def test_render_failure_isolated(tmp_path):
    reg = load_config(ROOT / "config")
    store = Store(tmp_path / "p", tmp_path / "v")
    # No series at all: every chart errors, nothing raises.
    res = render_all(reg, store, {}, {}, {}, TODAY)
    assert all(r["status"] == "error" for r in res.values())
