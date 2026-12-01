"""Chart templates. Each module exposes ``render(ctx) -> RenderResult``."""

from __future__ import annotations

from importlib import import_module

from octopus.templates.base import RenderContext, RenderResult

NAMES = ("analogue_overlay", "spread_threshold", "level_percentile", "checklist_scorecard")


def get_template(name: str):
    if name not in NAMES:
        raise KeyError(f"unknown template {name!r}")
    return import_module(f"octopus.templates.{name}")


__all__ = ["NAMES", "RenderContext", "RenderResult", "get_template"]
