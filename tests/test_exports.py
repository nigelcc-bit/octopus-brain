"""Research-repo exports replacing the seed hypotheses (docs/EXPORT_CONTRACT.md)."""

import shutil
from pathlib import Path

import pytest

from octopus.api import meta_payload
from octopus.config import ConfigError, load_config

ROOT = Path(__file__).resolve().parents[1]
EXPORT = ROOT / "tests" / "fixtures" / "exports" / "useless-data"
S4 = {"S4-T1", "S4-T2", "S4-T3"}


@pytest.fixture
def config_without_seeds(tmp_path):
    """The repo's config as it is now: no hypothesis seeds."""
    cfg = tmp_path / "config"
    shutil.copytree(ROOT / "config", cfg)
    assert not list((cfg / "hypotheses").glob("*.yaml"))
    return cfg


@pytest.fixture
def config_with_seeds(tmp_path):
    """The config as it was before 2026-12-08, with S4-T1..T3 seeded."""
    cfg = tmp_path / "seeded"
    shutil.copytree(ROOT / "config", cfg)
    for f in (EXPORT / "exports" / "hypotheses").glob("*.yaml"):
        shutil.copy(f, cfg / "hypotheses" / f.name)
    return cfg


def test_repo_config_has_no_seeds():
    assert not list((ROOT / "config" / "hypotheses").glob("*.y*ml"))


def test_seeds_deleted_and_exports_loaded_gives_zero_warnings(config_without_seeds):
    # fed-watchers / cipher-lab checked out but without exports/ (v1 state): fine, no warning.
    empty = config_without_seeds.parent / "empty-checkout"
    empty.mkdir()
    reg = load_config(
        config_without_seeds, {"useless-data": EXPORT, "fed-watchers": empty, "cipher-lab": empty}
    )
    assert set(reg.hypotheses) == S4
    assert all(reg.origins[("hypotheses", h)].startswith("export:useless-data:") for h in S4)
    assert reg.warnings == []
    assert reg.exports["useless-data"] == {
        "checked_out": True,
        "indicators": 0,
        "hypotheses": 3,
        "errors": 0,
    }
    assert reg.config_errors == []
    meta = meta_payload(reg, {}, {}, "2026-12-08T22:30:00+00:00", reg.warnings)
    assert meta["config_warnings"] == 0 and meta["counts"]["hypotheses"] == 3


def test_seeds_present_and_exports_loaded_warns_export_wins(config_with_seeds):
    """What the 2026-12-08 04:09 run showed: token working, seeds still present."""
    reg = load_config(config_with_seeds, {"useless-data": EXPORT})
    assert set(reg.hypotheses) == S4
    assert len(reg.warnings) == 3 and all("export wins" in w for w in reg.warnings)


def test_missing_checkout_is_a_visible_warning(config_with_seeds):
    """Every daily run through 2026-12-05 hit this: the token was not supplied."""
    reg = load_config(config_with_seeds, {"useless-data": EXPORT.parent / "missing"})
    assert len(reg.warnings) == 1 and "useless-data is missing" in reg.warnings[0]
    assert reg.exports["useless-data"]["checked_out"] is False
    assert set(reg.hypotheses) == S4  # served by the seeds in that setup


def test_validate_without_exports_is_fatal(config_without_seeds):
    """octopus-brain's own config is fatal: with no export roots at all, charts that
    reference S4-T* cannot be resolved (CI validates with the fixture exports)."""
    with pytest.raises(ConfigError, match="unknown hypothesis 'S4-T"):
        load_config(config_without_seeds)


def test_failed_checkout_skips_dependent_charts_not_the_run(config_without_seeds):
    reg = load_config(config_without_seeds, {"useless-data": EXPORT.parent / "missing"})
    assert reg.hypotheses == {}
    skipped = {e["path"] for e in reg.config_errors}
    assert skipped == {
        "config/charts/s4-t1-breakeven.yaml",
        "config/charts/s4-t2-term-premium.yaml",
        "config/charts/s4-t3-r2.yaml",
        "config/charts/s4-checklist.yaml",
    }
    assert all(
        e["repo"] == "octopus-brain" and "not provided by config or any export" in e["error"]
        for e in reg.config_errors
    )
    assert "nfci-percentile" in reg.charts  # unaffected charts still render


# ---------- invalid export beside a valid one ----------


def _repo_with_one_bad_export(tmp_path, bad_yaml: str, name: str = "S4-T9.yaml"):
    root = tmp_path / "ud"
    shutil.copytree(EXPORT, root)
    (root / "exports" / "hypotheses" / name).write_text(bad_yaml)
    return root


BAD_SCHEMA = """id: S4-T9
study_repo: useless-data
study_path: studies/x
frozen_commit: 596af1d
frozen_date: 2026-11-20
claim: "missing required fields and an unknown key"
indicators: [dgs10]
test: level_at_or_above
threshold_direction: breach_if_true
cadence: daily
review_by: 2027-03-31
visibility: public
surprise_field: 1
"""


def test_invalid_export_is_skipped_and_reported(config_without_seeds, tmp_path):
    root = _repo_with_one_bad_export(tmp_path, BAD_SCHEMA)
    reg = load_config(config_without_seeds, {"useless-data": root})
    assert set(reg.hypotheses) == S4  # the valid exports beside it still load
    assert reg.warnings == []
    (err,) = reg.config_errors
    assert err["repo"] == "useless-data"
    assert err["path"] == "exports/hypotheses/S4-T9.yaml"
    assert "persistence_sessions: Field required" in err["error"]
    assert "surprise_field: Extra inputs are not permitted" in err["error"]
    assert reg.exports["useless-data"]["errors"] == 1
    assert reg.exports["useless-data"]["hypotheses"] == 3


def test_invalid_yaml_export_is_skipped(config_without_seeds, tmp_path):
    root = _repo_with_one_bad_export(tmp_path, "id: [unclosed\n", "broken.yaml")
    reg = load_config(config_without_seeds, {"useless-data": root})
    (err,) = reg.config_errors
    assert err["path"] == "exports/hypotheses/broken.yaml" and err["error"].startswith(
        "invalid YAML"
    )
    assert set(reg.hypotheses) == S4


def test_export_with_bad_reference_is_dropped_and_dependents_skipped(
    config_without_seeds, tmp_path
):
    root = tmp_path / "ud"
    shutil.copytree(EXPORT, root)
    p = root / "exports" / "hypotheses" / "S4-T2.yaml"
    p.write_text(p.read_text().replace("test: all_at_or_above", "test: no_such_test"))
    reg = load_config(config_without_seeds, {"useless-data": root})
    assert set(reg.hypotheses) == {"S4-T1", "S4-T3"}
    errs = {e["path"]: e for e in reg.config_errors}
    assert (
        errs["exports/hypotheses/S4-T2.yaml"]["error"]
        == "hypothesis S4-T2: unknown test 'no_such_test'"
    )
    chart = errs["config/charts/s4-t2-term-premium.yaml"]
    assert chart["repo"] == "octopus-brain"
    assert "export failed: useless-data exports/hypotheses/S4-T2.yaml" in chart["error"]
    assert "s4-t2-term-premium" not in reg.charts and "s4-t1-breakeven" in reg.charts


def test_bad_export_overriding_a_seed_restores_the_seed(tmp_path, config_with_seeds):
    root = tmp_path / "ud"
    shutil.copytree(EXPORT, root)
    p = root / "exports" / "hypotheses" / "S4-T1.yaml"
    p.write_text(p.read_text().replace("indicators: [t10yie, dgs10]", "indicators: [nope, dgs10]"))
    reg = load_config(config_with_seeds, {"useless-data": root})
    assert reg.origins[("hypotheses", "S4-T1")] == "config:S4-T1.yaml"  # seed back in place
    assert len(reg.warnings) == 2  # only S4-T2/T3 "export wins"
    assert [e["path"] for e in reg.config_errors] == ["exports/hypotheses/S4-T1.yaml"]


def test_own_config_stays_fatal_even_with_exports(tmp_path):
    cfg = tmp_path / "config"
    shutil.copytree(ROOT / "config", cfg)
    (cfg / "indicators" / "broken.yaml").write_text("id: broken\nname: B\n")
    with pytest.raises(ConfigError, match="broken.yaml: source: Field required"):
        load_config(cfg, {"useless-data": EXPORT})


def test_config_errors_reach_meta_changes_and_discord_but_not_vault_entries(
    config_without_seeds, tmp_path
):
    import json

    from octopus.notify import summary_text
    from octopus.runner import run_all
    from octopus.session import session_date
    from octopus.store import Store
    from tests.fixture_sources import FIXTURE_FETCHERS

    root = _repo_with_one_bad_export(tmp_path, BAD_SCHEMA)
    (root / "exports" / "hypotheses" / "V-1.yaml").write_text(
        "id: V-1\nvisibility: vault\nclaim: private and invalid\n"
    )
    reg = load_config(config_without_seeds, {"useless-data": root})
    assert {e["path"] for e in reg.config_errors} == {
        "exports/hypotheses/S4-T9.yaml",
        "exports/hypotheses/V-1.yaml",
    }
    store = Store(tmp_path / "public", tmp_path / "vault" / "data")
    rt = "2026-12-08T22:30:00+00:00"
    res = run_all(reg, store, session_date(rt), fetchers=FIXTURE_FETCHERS, run_time=rt)

    meta = json.loads((store.public_root / "api/meta.json").read_text())
    assert meta["config_errors"] == [
        {
            "repo": "useless-data",
            "path": "exports/hypotheses/S4-T9.yaml",
            "error": next(
                e["error"] for e in reg.config_errors if e["path"].endswith("S4-T9.yaml")
            ),
        }
    ]  # the vault-marked entry (V-1) is withheld from public output
    assert meta["counts"]["hypotheses"] == 3 and meta["config_warnings"] == 0
    assert meta["exports"]["useless-data"] == {
        "checked_out": True,
        "indicators": 0,
        "hypotheses": 3,
        "errors": 2,
    }
    changes = json.loads((store.public_root / "api/changes/today.json").read_text())
    ce = [c for c in changes["changes"] if c["type"] == "config_error"]
    assert [c["path"] for c in ce] == ["exports/hypotheses/S4-T9.yaml"]
    text = summary_text(meta, changes, "")
    assert "config error (skipped): useless-data exports/hypotheses/S4-T9.yaml:" in text
    assert "V-1" not in json.dumps(meta) and "V-1" not in json.dumps(changes)
    report = res["report"].read_text()
    assert "exports/hypotheses/V-1.yaml` (vault, not published)" in report
