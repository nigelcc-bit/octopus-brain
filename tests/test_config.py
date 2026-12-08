import logging
import textwrap
from pathlib import Path

import pytest

from octopus.config import ConfigError, load_config
from tests.conftest import repo_config

ROOT = Path(__file__).resolve().parents[1]


def write(p: Path, text: str):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(textwrap.dedent(text))


IND_A = """
id: a
name: A
source: fred
source_id: A
tier: 1
visibility: public
frequency: daily
units: percent
"""

HYP_H = """
id: H
study_repo: useless-data
study_path: s
frozen_commit: abcdef1
frozen_date: 2026-11-20
claim: {claim}
indicators: [a]
test: level_at_or_above
params: {{level: 1}}
threshold_direction: breach_if_true
persistence_sessions: 2
cadence: daily
review_by: 2027-03-31
visibility: public
"""


def test_repo_config_is_valid():
    reg = repo_config()
    assert {"S4-T1", "S4-T2", "S4-T3"} <= set(reg.hypotheses)
    assert reg.hypotheses["S4-T3"].evaluate_from.isoformat() == "2027-01-01"


def test_export_overrides_config_with_warning(tmp_path, caplog):
    write(tmp_path / "config/indicators/a.yaml", IND_A)
    write(tmp_path / "config/hypotheses/h.yaml", HYP_H.format(claim="seed"))
    write(tmp_path / "ud/exports/hypotheses/h.yaml", HYP_H.format(claim="exported"))
    with caplog.at_level(logging.WARNING):
        reg = load_config(tmp_path / "config", {"useless-data": tmp_path / "ud"})
    assert reg.hypotheses["H"].claim == "exported"
    assert reg.origins[("hypotheses", "H")].startswith("export:useless-data")
    assert any("export wins" in w for w in reg.warnings)
    assert "export wins" in caplog.text


def test_missing_exports_folder_is_fine(tmp_path):
    write(tmp_path / "config/indicators/a.yaml", IND_A)
    reg = load_config(tmp_path / "config", {"fed-watchers": tmp_path / "nope"})
    assert list(reg.indicators) == ["a"]


def test_duplicate_within_config_is_error(tmp_path):
    write(tmp_path / "config/indicators/a.yaml", IND_A)
    write(tmp_path / "config/indicators/a2.yaml", IND_A)
    with pytest.raises(ConfigError, match="duplicate indicators id 'a'"):
        load_config(tmp_path / "config")


def test_all_problems_reported(tmp_path):
    write(tmp_path / "config/indicators/bad.yaml", "id: b\nname: B\n")
    write(tmp_path / "config/indicators/notyaml.yaml", "id: [unclosed\n")
    write(
        tmp_path / "config/charts/c.yaml",
        """
        id: c
        template: level_percentile
        indicators: [missing]
        visibility: public
    """,
    )
    with pytest.raises(ConfigError) as e:
        load_config(tmp_path / "config")
    text = str(e.value)
    assert "invalid YAML" in text
    assert "bad.yaml: source: Field required" in text
    assert "unknown indicator 'missing'" in text


def test_unknown_test_and_derive_fn(tmp_path):
    write(tmp_path / "config/indicators/a.yaml", IND_A)
    write(
        tmp_path / "config/indicators/d.yaml",
        """
        id: d
        name: D
        source: derived
        tier: 2
        visibility: public
        frequency: daily
        units: x
        derived_from: [a]
        derive_fn: nope
    """,
    )
    write(
        tmp_path / "config/hypotheses/h.yaml",
        HYP_H.format(claim="c").replace("level_at_or_above", "no_such_test"),
    )
    with pytest.raises(ConfigError) as e:
        load_config(tmp_path / "config")
    assert "unknown derive_fn 'nope'" in str(e.value)
    assert "unknown test 'no_such_test'" in str(e.value)


@pytest.mark.parametrize("kind", ["charts", "hypotheses", "derived"])
def test_public_object_cannot_use_vault_indicator(tmp_path, kind):
    write(
        tmp_path / "config/indicators/v.yaml",
        """
        id: v
        name: V
        source: massive
        source_id: "I:SPX"
        tier: 1
        visibility: vault
        frequency: daily
        units: index
    """,
    )
    if kind == "charts":
        write(
            tmp_path / "config/charts/c.yaml",
            """
            id: c
            template: level_percentile
            indicators: [v]
            visibility: public
        """,
        )
    elif kind == "hypotheses":
        write(tmp_path / "config/hypotheses/h.yaml", HYP_H.format(claim="c").replace("[a]", "[v]"))
    else:
        write(
            tmp_path / "config/indicators/d.yaml",
            """
            id: d
            name: D
            source: derived
            tier: 2
            visibility: public
            frequency: daily
            units: x
            derived_from: [v]
            derive_fn: spread
        """,
        )
    with pytest.raises(ConfigError, match="vault"):
        load_config(tmp_path / "config")
