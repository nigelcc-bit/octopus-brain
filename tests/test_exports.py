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
    cfg = tmp_path / "config"
    shutil.copytree(ROOT / "config", cfg)
    shutil.rmtree(cfg / "hypotheses")
    return cfg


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
    assert reg.exports["useless-data"] == {"checked_out": True, "indicators": 0, "hypotheses": 3}
    meta = meta_payload(reg, {}, {}, "2026-12-08T22:30:00+00:00", reg.warnings)
    assert meta["config_warnings"] == 0 and meta["counts"]["hypotheses"] == 3


def test_seeds_present_and_exports_loaded_warns_export_wins():
    """What the next run shows once RESEARCH_READ_TOKEN works and the seeds still exist."""
    reg = load_config(ROOT / "config", {"useless-data": EXPORT})
    assert set(reg.hypotheses) == S4
    assert len(reg.warnings) == 3 and all("export wins" in w for w in reg.warnings)


def test_missing_checkout_is_a_visible_warning():
    """Every daily run through 2026-12-05 hit this: the token was not supplied."""
    reg = load_config(ROOT / "config", {"useless-data": EXPORT.parent / "missing"})
    assert len(reg.warnings) == 1 and "useless-data is missing" in reg.warnings[0]
    assert reg.exports["useless-data"]["checked_out"] is False
    assert set(reg.hypotheses) == S4  # still served by the seeds


def test_seeds_deleted_without_exports_fails_loudly(config_without_seeds):
    """Why the seeds must stay until the exports actually load: charts reference S4-T*."""
    with pytest.raises(ConfigError, match="unknown hypothesis 'S4-T"):
        load_config(config_without_seeds, {"useless-data": EXPORT.parent / "missing"})
