import datetime as dt
import json
import re
from pathlib import Path

import pandas as pd
import pytest

from octopus.api import new_extremes
from octopus.config import load_config
from octopus.fetchers import FetchError
from octopus.publish import find_public_leaks
from octopus.report import load_observations
from octopus.runner import run_all
from octopus.schema import Source
from octopus.site import build_site
from octopus.store import Store
from tests.fixture_sources import FIXTURE_FETCHERS

ROOT = Path(__file__).resolve().parents[1]
TODAY = dt.date(2026, 12, 1)
RT = "2026-12-01T22:30:00+00:00"


def S(vals):
    return pd.Series(
        [float(v) for v in vals], index=pd.bdate_range("2026-01-05", periods=len(vals))
    )


# ---------- new extremes (hand-checked) ----------


def test_new_extremes():
    # Prior history 1..5, new obs [6] -> new all-history high of 6 vs 5.
    ev = new_extremes(S([1, 2, 3, 4, 5, 6]), 1)
    assert ev == [
        {
            "kind": "new_high",
            "window": "all_history",
            "date": "2026-01-12",
            "value": 6.0,
            "previous_extreme": 5.0,
            "history_start": "2026-01-05",
        }
    ]
    # New obs [0.5, 3]: low 0.5 beats prior min 1; high 3 does not beat 5.
    ev = new_extremes(S([1, 2, 5, 0.5, 3]), 2)
    assert [(x["kind"], x["value"]) for x in ev] == [("new_low", 0.5)]
    assert new_extremes(S([1, 2, 3]), 0) == []
    assert new_extremes(S([1, 2, 3]), 3) == []  # first fetch: no prior history


def test_new_52w_high_only():
    # 300 obs: early peak 100, then 260 obs at 10, then new obs 50.
    vals = [100] + [10] * 298 + [50]
    ev = new_extremes(S(vals), 1)
    assert [(x["kind"], x["window"], x["previous_extreme"]) for x in ev] == [
        ("new_high", "52w", 10.0)
    ]


# ---------- full run -> api -> site ----------


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    base = tmp_path_factory.mktemp("site")
    reg = load_config(ROOT / "config")
    store = Store(base / "public", base / "vault" / "data")
    obs = base / "vault/observations/2026/11/2026-11-27-pb-net-leverage"
    obs.mkdir(parents=True)
    (obs / "meta.yaml").write_text(
        "id: 2026-11-27-pb-net-leverage\nsource: PB\nas_of: 2026-11-27\ntitle: Net leverage\n"
        "values: {last: 48}\n"
    )
    (obs / "image.png").write_bytes(b"\x89PNG fake")

    def broken(ind, since=None, today=None):
        raise FetchError("HTTP 503")

    fetchers = {**FIXTURE_FETCHERS, Source.crypto_public: broken}
    res = run_all(reg, store, TODAY, fetchers=fetchers, run_time=RT)
    counts = build_site(store.public_root, base / "dist", reg)
    return reg, store, res, base / "dist", counts


def api(store, rel):
    return json.loads((store.public_root / "api" / rel).read_text())


def test_api_files_public_only(built):
    reg, store, _, _, _ = built
    h = api(store, "hypotheses.json")
    assert [x["id"] for x in h["hypotheses"]] == ["S4-T1", "S4-T2", "S4-T3"]
    s4t1 = h["hypotheses"][0]
    assert s4t1["status"] == "intact" and s4t1["study_url"].endswith(
        "useless-data/tree/main/studies/11-2026-fed-path-vs-term-premium"
    )
    assert s4t1["charts"] == ["s4-t1-breakeven"]
    ind = {i["id"]: i for i in api(store, "indicators/latest.json")["indicators"]}
    assert "spx" not in ind and "hy_oas" not in ind and "spx_massive" not in ind
    assert ind["dgs10"]["value"] == pytest.approx(4.94) and ind["dgs10"]["date"] == "2026-11-27"
    assert ind["btc_usd"]["stale"] is True and ind["btc_usd"]["status"] == "failed"
    assert find_public_leaks(store.public_root, reg) == []


def test_changes_and_meta_report_failures(built):
    _, store, _, _, _ = built
    ch = api(store, "changes/today.json")["changes"]
    types = {(c["type"], c["id"]) for c in ch}
    assert ("source_failed", "btc_usd") in types and ("source_failed", "btc_fee_p50") in types
    assert ("status_transition", "S4-T1") in types
    meta = api(store, "meta.json")
    assert meta["failed_sources"] == ["btc_fee_p50", "btc_usd"]
    assert meta["run_time"] == RT and meta["counts"]["charts"] == 5


def test_site_pages(built):
    reg, _, _, dist, counts = built
    assert counts == {"hypotheses": 3, "charts": 5, "indicators": 9}
    index = (dist / "index.html").read_text()
    # Cards come before charts (mobile first).
    assert index.index('class="cards"') < index.index("Charts</h2>")
    assert "Data problems this run: btc_fee_p50, btc_usd" in index
    for c in (
        "s4-t1-breakeven",
        "s4-t2-term-premium",
        "s4-t3-r2",
        "nfci-percentile",
        "s4-checklist",
    ):
        page = (dist / "charts" / f"{c}.html").read_text()
        assert "as of" in page
        assert (dist / "charts" / c / "chart.png").exists()
    assert not (dist / "charts" / "spx-2018-analogue.html").exists()
    assert not (dist / "charts" / "hy-oas-percentile").exists()
    btc = (dist / "indicators" / "btc_usd.html").read_text()
    assert 'class="stale"' in btc and "HTTP 503" in btc
    nfci = (dist / "charts" / "nfci-percentile.html").read_text()
    assert "positive = tighter" in nfci
    assert 'class="panels"' in nfci  # two panels -> stackable images
    assert find_public_leaks(dist, reg) == []


def test_site_links_are_relative(built):
    _, _, _, dist, _ = built
    for page in dist.rglob("*.html"):
        for href in re.findall(r'(?:href|src)="([^"]+)"', page.read_text()):
            assert not href.startswith("/"), (page, href)


def test_pwa_assets(built):
    _, _, _, dist, _ = built
    m = json.loads((dist / "manifest.webmanifest").read_text())
    assert m["start_url"] == "./index.html" and {i["sizes"] for i in m["icons"]} >= {"192x192"}
    sw = (dist / "sw.js").read_text()
    assert "24 * 60 * 60 * 1000" in sw  # data never served > 1 day stale
    assert (dist / ".nojekyll").exists()


def test_vault_report(built):
    _, store, res, _, _ = built
    md = res["report"].read_text()
    assert res["report"] == store.vault_root.parent / "reports" / "latest.md"
    assert "![spx-2018-analogue](charts/spx-2018-analogue/chart.png)" in md
    assert (res["report"].parent / "charts/hy-oas-percentile/chart.png").exists()
    assert (
        "Net leverage" in md
        and "../observations/2026/11/2026-11-27-pb-net-leverage/image.png" in md
    )
    assert "| spx | vault |" in md


def test_observation_problems(tmp_path):
    d = tmp_path / "2026/11/wrong-folder"
    d.mkdir(parents=True)
    (d / "meta.yaml").write_text("id: other\nsource: s\nas_of: 2026-11-27\ntitle: t\n")
    bad = tmp_path / "2026/11/bad"
    bad.mkdir(parents=True)
    (bad / "meta.yaml").write_text("id: bad\nsource: s\n")
    old = tmp_path / "2026/01/old"
    old.mkdir(parents=True)
    (old / "meta.yaml").write_text("id: old\nsource: s\nas_of: 2026-01-02\ntitle: t\n")
    obs, problems = load_observations(tmp_path, TODAY, days=30)
    assert [o.obs.id for o in obs] == ["other"]  # old one outside 30 days
    assert any("does not match folder" in p for p in problems)
    assert any("bad/meta.yaml" in p for p in problems)


def test_site_static_assets_are_tracked_by_git():
    """Regression: the Python .gitignore template ignored /site, so CI had no assets."""
    import subprocess

    tracked = subprocess.run(
        ["git", "ls-files", "site/static"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.split()
    on_disk = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "site/static").iterdir())
    assert sorted(tracked) == on_disk


def test_post_hoc_badge_and_api_field(built):
    reg, store, _, dist, _ = built
    hs = {h["id"]: h for h in api(store, "hypotheses.json")["hypotheses"]}
    assert all(hs[k]["pre_registered"] is False for k in ("S4-T1", "S4-T2", "S4-T3"))
    index = (dist / "index.html").read_text()
    assert index.count('class="badge posthoc"') == 3
    assert "post-hoc trigger" in index
    assert hs["S4-T1"]["claim"].startswith("Breakevens are not driving the 10y higher")


def test_pre_registered_card_has_no_posthoc_badge():
    from octopus.site import hypothesis_card

    h = {
        "id": "X",
        "claim": "c",
        "status": "intact",
        "since": None,
        "streak": 0,
        "persistence_sessions": 5,
        "last_evaluated": None,
        "last_value": None,
        "message": "",
        "review_by": "2027-03-31",
        "study_url": "u",
        "frozen_commit": "abc1234",
        "charts": [],
        "pre_registered": True,
    }
    assert "posthoc" not in hypothesis_card(h)
    assert "posthoc" in hypothesis_card({**h, "pre_registered": False})


# ---------- v1.1 polish ----------


def test_api_distance_and_indicator_stats(built):
    _, store, _, _, _ = built
    hs = {h["id"]: h for h in api(store, "hypotheses.json")["hypotheses"]}
    t1 = hs["S4-T1"]["distance"]
    assert [t["label"] for t in t1["terms"]] == ["T10YIE", "DGS10 vs 5 sessions earlier"]
    be = t1["terms"][0]
    # Recorded fixture: T10YIE 2.15 on 2026-11-30 -> gap -0.34, raw (unrounded) in JSON.
    assert be["value"] == 2.15 and be["as_of"] == "2026-11-30"
    assert be["gap_bp"] == pytest.approx(-34.0)
    # Pending hypotheses still carry distance terms from the latest values.
    assert hs["S4-T2"]["status"] == "pending"
    acm = hs["S4-T2"]["distance"]["terms"][0]
    assert acm["value"] == pytest.approx(0.6109925067598736)  # not rounded to 0.61
    ind = {i["id"]: i for i in api(store, "indicators/latest.json")["indicators"]}
    d = ind["dgs10"]
    # Fixture: DGS10 4.94 (2026-11-27); 1w ref 2026-11-20 = 4.92; 1m ref 2026-10-27 = 4.99
    assert d["change_1w_from"] == "2026-11-20" and d["change_1m_from"] == "2026-10-27"
    assert d["change_1w"] == pytest.approx(0.02) and d["change_1m"] == pytest.approx(-0.05)
    assert 0 <= d["percentile_full"] <= 100 and d["decimals"] == 2


def test_change_since_and_percentile_hand_checked():
    from octopus.api import change_since, percentile_full

    s = pd.Series(
        [1.0, 2.0, 3.0, 2.5],
        index=pd.to_datetime(["2026-10-01", "2026-11-01", "2026-11-24", "2026-12-01"]),
    )
    w = change_since(s, pd.DateOffset(weeks=1))
    assert (w["from_date"], w["change"]) == ("2026-11-24", -0.5)
    m = change_since(s, pd.DateOffset(months=1))
    assert (m["from_date"], m["change"]) == ("2026-11-01", 0.5)
    assert change_since(s, pd.DateOffset(years=1))["change"] is None
    assert percentile_full(s) == 75.0  # 1.0, 2.0, 2.5 <= 2.5 of 4


def test_cards_labels_and_distance(built):
    _, _, _, dist, _ = built
    index = (dist / "index.html").read_text()
    assert "status since" in index and "last evaluated" in index
    assert "last change" not in index and "last look" not in index
    assert index.count('class="distance"') == 3
    assert "−34 bp" in index  # T10YIE gap, display minus
    assert "warm-up: 0/20 daily changes since 2027-01-01" in index
    assert 'class="gauge"' in index


def test_indicator_table_columns_and_formatting(built):
    _, _, _, dist, _ = built
    index = (dist / "index.html").read_text()
    for col in ("<th>1w</th>", "<th>1m</th>", "pctile</th>", "<th>6m</th>"):
        assert col in index
    assert ">4.94%<" in index  # DGS10, 2 dp percent
    assert ">0.61%<" in index  # ACM TP10
    assert index.count('<svg class="spark"') >= 7
    # Sparklines and gauges are static SVG: the only script is the SW registration.
    assert index.count("<script") == 1 and 'src="app.js"' in index


def test_chart_thumbnails_use_panel_1(built):
    _, _, _, dist, _ = built
    index = (dist / "index.html").read_text()
    assert 'class="thumbs"' in index and '<ul class="list">' not in index
    assert 'src="charts/nfci-percentile/panel_1.png"' in index  # two-panel chart
    assert 'src="charts/s4-t1-breakeven/chart.png"' in index  # single-panel chart
    assert 'href="charts/s4-t1-breakeven.html"' in index


def test_ordinal():
    from octopus.site import ordinal

    assert [ordinal(n) for n in (1, 2, 3, 4, 11, 12, 13, 21, 22, 23, 101)] == [
        "1st",
        "2nd",
        "3rd",
        "4th",
        "11th",
        "12th",
        "13th",
        "21st",
        "22nd",
        "23rd",
        "101st",
    ]
