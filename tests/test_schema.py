import pytest
from pydantic import ValidationError

from octopus.schema import Chart, Hypothesis, Indicator, Observation

IND = dict(
    id="x",
    name="X",
    source="fred",
    source_id="X",
    tier=1,
    visibility="public",
    frequency="daily",
    units="percent",
)
HYP = dict(
    id="S4-T1",
    study_repo="useless-data",
    study_path="s",
    frozen_commit="596af1d",
    frozen_date="2026-11-20",
    claim="c",
    indicators=["x"],
    test="t",
    threshold_direction="breach_if_true",
    persistence_sessions=5,
    cadence="daily",
    review_by="2027-03-31",
    visibility="public",
)


def test_valid_indicator():
    assert Indicator.model_validate(IND).tier == 1


@pytest.mark.parametrize(
    "patch, msg",
    [
        ({"tier": 3, "source": "manual", "source_id": None}, "tier 3"),
        ({"source": "massive"}, "licensed"),
        ({"source": "derived", "source_id": None, "tier": 2}, "derived_from"),
        ({"source": "derived", "tier": 1, "derived_from": ["a"], "derive_fn": "spread"}, "tier 2"),
        ({"source_id": None}, "source_id is required"),
        ({"tier": 2}, "tier 2 is reserved"),
        ({"derived_from": ["a"]}, "only allowed for derived"),
        ({"tier": 4}, "tier"),
        ({"frequency": "hourly"}, "frequency"),
        ({"visibility": "secret"}, "visibility"),
        ({"id": "bad id!"}, "must match"),
        ({"unknown_field": 1}, "Extra inputs"),
    ],
)
def test_indicator_failures(patch, msg):
    with pytest.raises(ValidationError, match=msg):
        Indicator.model_validate({**IND, **patch})


def test_vault_tier3_manual_ok():
    i = Indicator.model_validate(
        {**IND, "source": "manual", "source_id": None, "tier": 3, "visibility": "vault"}
    )
    assert i.visibility == "vault"


@pytest.mark.parametrize(
    "patch, msg",
    [
        ({"frozen_commit": "XYZ"}, "hex sha"),
        ({"review_by": "2026-11-01"}, "review_by must be after"),
        ({"persistence_sessions": 0}, "greater than or equal"),
        ({"cadence": "hourly"}, "cadence"),
        ({"threshold_direction": "sometimes"}, "threshold_direction"),
        ({"indicators": []}, "at least 1"),
        ({"evaluate_from": "2027-05-01"}, "evaluate_from"),
    ],
)
def test_hypothesis_failures(patch, msg):
    with pytest.raises(ValidationError, match=msg):
        Hypothesis.model_validate({**HYP, **patch})


def test_study_url():
    h = Hypothesis.model_validate(HYP)
    assert h.study_url == "https://github.com/nigelcc-bit/useless-data/tree/main/s"


def test_analogue_requires_notes_and_params():
    base = dict(
        id="c",
        template="analogue_overlay",
        indicators=["x"],
        visibility="public",
        params={
            "current_start": "2025-12-31",
            "analogue_start": "2017-12-31",
            "analogue_end": "2019-11-29",
        },
    )
    with pytest.raises(ValidationError, match="notes"):
        Chart.model_validate(base)
    with pytest.raises(ValidationError, match="analogue_start"):
        Chart.model_validate({**base, "notes": "n=1", "params": {"current_start": "2025-12-31"}})
    assert Chart.model_validate({**base, "notes": "n = 1"}).notes


def test_observation_is_always_vault():
    o = Observation.model_validate(
        dict(id="2026-12-01-x", source="PB", as_of="2026-11-27", title="t", values={"last": 48})
    )
    assert o.visibility == "vault"
    with pytest.raises(ValidationError):
        Observation.model_validate(
            dict(id="x", source="s", as_of="2026-11-27", title="t", visibility="public")
        )


def test_pre_registered_defaults_true_and_seeds_are_post_hoc():
    from pathlib import Path

    from octopus.config import load_config

    assert Hypothesis.model_validate(HYP).pre_registered is True
    reg = load_config(Path(__file__).resolve().parents[1] / "config")
    for hid in ("S4-T1", "S4-T2", "S4-T3"):
        h = reg.hypotheses[hid]
        assert h.pre_registered is False
        assert "not pre-registered" in h.notes
        assert "policy-path and real-rate repricing" in h.notes
