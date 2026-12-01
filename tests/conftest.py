import datetime as dt

import pytest

from octopus.schema import Hypothesis


@pytest.fixture
def hyp():
    def make(**kw):
        base = dict(
            id="H-1",
            study_repo="useless-data",
            study_path="studies/x",
            frozen_commit="596af1d",
            frozen_date=dt.date(2026, 11, 20),
            claim="c",
            indicators=["a"],
            test="level_at_or_above",
            params={"level": 1},
            threshold_direction="breach_if_true",
            persistence_sessions=3,
            cadence="daily",
            review_by=dt.date(2027, 3, 31),
            visibility="public",
        )
        base.update(kw)
        return Hypothesis.model_validate(base)

    return make
