"""Pydantic schemas for the four Octopus Brain objects.

Indicator, Hypothesis, Chart and Observation. Every YAML file under config/ (and
every research-repo export) is validated against one of these models.

Visibility rules enforced here (single-object checks):
- tier 3 => visibility must be "vault"
- licensed sources (massive) => visibility must be "vault"
Cross-object rules (a public chart may not use a vault indicator, etc.) are
enforced in octopus.config.
"""

from __future__ import annotations

import datetime as dt
import re
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-]*$")

# Sources whose data may never be published from the public repo.
LICENSED_SOURCES = frozenset({"massive"})


class Visibility(StrEnum):
    public = "public"
    vault = "vault"


class Source(StrEnum):
    fred = "fred"
    nyfed_acm = "nyfed_acm"
    massive = "massive"
    crypto_public = "crypto_public"
    derived = "derived"
    manual = "manual"


class Frequency(StrEnum):
    daily = "daily"
    weekly = "weekly"
    monthly = "monthly"
    quarterly = "quarterly"


DEFAULT_MAX_AGE_DAYS = {
    Frequency.daily: 7,
    Frequency.weekly: 14,
    Frequency.monthly: 45,
    Frequency.quarterly: 120,
}


class Cadence(StrEnum):
    daily = "daily"
    weekly = "weekly"
    monthly = "monthly"


class Template(StrEnum):
    analogue_overlay = "analogue_overlay"
    spread_threshold = "spread_threshold"
    level_percentile = "level_percentile"
    checklist_scorecard = "checklist_scorecard"


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    @field_validator("id", check_fields=False)
    @classmethod
    def _check_id(cls, v: str) -> str:
        if not ID_RE.match(v):
            raise ValueError(f"id {v!r} must match {ID_RE.pattern}")
        return v


class Indicator(_Base):
    id: str
    name: str
    source: Source
    source_id: str | None = None
    tier: Literal[1, 2, 3]
    visibility: Visibility
    frequency: Frequency
    units: str
    derived_from: list[str] = Field(default_factory=list)
    derive_fn: str | None = None
    # Free-text notes: licence limits, history limits, sign conventions.
    notes: str = ""
    # Optional source-specific options (e.g. ACM sheet, crypto endpoint/field).
    source_params: dict[str, Any] = Field(default_factory=dict)
    # Max calendar days between today and the last observation before the
    # series is flagged stale. Defaults by frequency (see DEFAULT_MAX_AGE_DAYS).
    max_age_days: int | None = Field(default=None, ge=1)
    # Rolling standard deviations above which a one-period move is flagged.
    jump_sigmas: float = Field(default=6.0, gt=0)
    # Display only (site and charts). JSON always carries raw, unrounded values.
    decimals: int = Field(default=2, ge=0, le=8)
    # Overrides the suffix derived from ``units`` (see octopus.fmt). "" = bare number.
    display_suffix: str | None = None

    @property
    def stale_after_days(self) -> int:
        return self.max_age_days or DEFAULT_MAX_AGE_DAYS[self.frequency]

    @model_validator(mode="after")
    def _rules(self) -> Indicator:
        if self.tier == 3 and self.visibility != Visibility.vault:
            raise ValueError(f"{self.id}: tier 3 indicators must have visibility 'vault'")
        if self.source.value in LICENSED_SOURCES and self.visibility != Visibility.vault:
            raise ValueError(
                f"{self.id}: source {self.source.value!r} is licensed; visibility must be 'vault'"
            )
        if self.source == Source.derived:
            if self.tier != 2:
                raise ValueError(f"{self.id}: derived indicators must be tier 2")
            if not self.derived_from or not self.derive_fn:
                raise ValueError(f"{self.id}: derived indicators need derived_from and derive_fn")
        else:
            if self.derived_from or self.derive_fn:
                raise ValueError(f"{self.id}: derived_from/derive_fn only allowed for derived")
            if self.source == Source.manual:
                if self.tier != 3:
                    raise ValueError(f"{self.id}: manual indicators must be tier 3")
            elif not self.source_id:
                raise ValueError(f"{self.id}: source_id is required for source {self.source}")
        if self.tier == 2 and self.source != Source.derived:
            raise ValueError(f"{self.id}: tier 2 is reserved for derived (rebuilt proxy) series")
        return self


class Hypothesis(_Base):
    id: str
    study_repo: str
    study_path: str
    frozen_commit: str
    frozen_date: dt.date
    claim: str
    indicators: list[str] = Field(min_length=1)
    test: str
    params: dict[str, Any] = Field(default_factory=dict)
    threshold_direction: Literal["breach_if_true", "breach_if_false"]
    persistence_sessions: int = Field(ge=1)
    cadence: Cadence
    review_by: dt.date
    visibility: Visibility
    # Optional: do not evaluate before this date (status stays "pending").
    evaluate_from: dt.date | None = None
    # False for monitoring triggers written after the study's results were known.
    # Shown as a "post-hoc trigger" badge on cards and exported in the bot API.
    pre_registered: bool = True
    notes: str = ""

    @field_validator("frozen_commit")
    @classmethod
    def _sha(cls, v: str) -> str:
        if not re.fullmatch(r"[0-9a-f]{7,40}", v):
            raise ValueError(f"frozen_commit {v!r} must be a 7-40 char hex sha")
        return v

    @model_validator(mode="after")
    def _dates(self) -> Hypothesis:
        if self.review_by <= self.frozen_date:
            raise ValueError(f"{self.id}: review_by must be after frozen_date")
        if self.evaluate_from and self.evaluate_from > self.review_by:
            raise ValueError(f"{self.id}: evaluate_from is after review_by")
        return self

    @property
    def study_url(self) -> str:
        return f"https://github.com/nigelcc-bit/{self.study_repo}/tree/main/{self.study_path}"


ANALOGUE_TEMPLATES = frozenset({Template.analogue_overlay})


class Chart(_Base):
    id: str
    template: Template
    indicators: list[str] = Field(min_length=1)
    params: dict[str, Any] = Field(default_factory=dict)
    notes: str = ""
    hypotheses: list[str] = Field(default_factory=list)
    visibility: Visibility
    title: str = ""

    @model_validator(mode="after")
    def _rules(self) -> Chart:
        if self.template in ANALOGUE_TEMPLATES and not self.notes.strip():
            raise ValueError(f"{self.id}: 'notes' is required for analogue templates")
        if self.template == Template.analogue_overlay:
            for k in ("current_start", "analogue_start", "analogue_end"):
                if k not in self.params:
                    raise ValueError(f"{self.id}: analogue_overlay needs params.{k}")
        return self


class Observation(_Base):
    """Manual tier 3 snapshot. Lives only in octopus-vault/observations/."""

    id: str
    source: str
    as_of: dt.date
    title: str
    values: dict[str, Any] = Field(default_factory=dict)
    relates_to: list[str] = Field(default_factory=list)
    note: str = ""

    # Observations are always vault-only; there is no visibility field to get wrong.
    @property
    def visibility(self) -> Visibility:
        return Visibility.vault


KIND_MODELS: dict[str, type[_Base]] = {
    "indicators": Indicator,
    "hypotheses": Hypothesis,
    "charts": Chart,
}
