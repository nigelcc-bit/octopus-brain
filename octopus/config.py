"""Config loader: config/ first, then research-repo exports.

Load order (see docs/EXPORT_CONTRACT.md):
1. config/{indicators,hypotheses,charts}/*.yaml in this repo.
2. <export_root>/exports/{indicators,hypotheses}/*.yaml for each research repo.
If an id appears in both, the export wins and a warning is logged.
Duplicate ids inside one origin are an error.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from pydantic import ValidationError

from octopus.schema import KIND_MODELS, Chart, Hypothesis, Indicator, Visibility

log = logging.getLogger(__name__)

EXPORT_KINDS = ("indicators", "hypotheses")


class ConfigError(Exception):
    """Raised with every problem found, one per line."""

    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("\n".join(problems))


@dataclass
class Registry:
    indicators: dict[str, Indicator] = field(default_factory=dict)
    hypotheses: dict[str, Hypothesis] = field(default_factory=dict)
    charts: dict[str, Chart] = field(default_factory=dict)
    origins: dict[tuple[str, str], str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    # Per research repo: {"checked_out": bool, "indicators": n, "hypotheses": n}
    exports: dict[str, dict[str, int | bool]] = field(default_factory=dict)

    def table(self, kind: str) -> dict:
        return getattr(self, kind)


def _iter_yaml(d: Path) -> Iterable[Path]:
    if not d.is_dir():
        return []
    return sorted(p for p in d.iterdir() if p.suffix in (".yaml", ".yml"))


def _load_kind(
    reg: Registry, kind: str, d: Path, origin: str, override: bool, problems: list[str]
) -> None:
    model = KIND_MODELS[kind]
    seen_here: set[str] = set()
    for path in _iter_yaml(d):
        try:
            raw = yaml.safe_load(path.read_text())
        except yaml.YAMLError as e:
            problems.append(f"{path}: invalid YAML: {e}")
            continue
        if not isinstance(raw, dict):
            problems.append(f"{path}: expected a mapping at top level")
            continue
        try:
            obj = model.model_validate(raw)
        except ValidationError as e:
            for err in e.errors():
                loc = ".".join(str(x) for x in err["loc"]) or "<root>"
                problems.append(f"{path}: {loc}: {err['msg']}")
            continue
        oid = obj.id
        if oid in seen_here:
            problems.append(f"{path}: duplicate {kind} id {oid!r} within {origin}")
            continue
        seen_here.add(oid)
        table = reg.table(kind)
        if oid in table:
            if override:
                msg = (
                    f"{kind} id {oid!r} from {origin} overrides "
                    f"{reg.origins[(kind, oid)]} (export wins)"
                )
                log.warning(msg)
                reg.warnings.append(msg)
            else:
                problems.append(f"{path}: duplicate {kind} id {oid!r}")
                continue
        table[oid] = obj
        reg.origins[(kind, oid)] = f"{origin}:{path.name}"


def check_references(
    reg: Registry,
    known_tests: Iterable[str] | None = None,
    known_derive: Iterable[str] | None = None,
) -> list[str]:
    """Cross-object checks. Returns a list of problems (empty if fine)."""
    problems: list[str] = []
    ind = reg.indicators
    for i in ind.values():
        for dep in i.derived_from:
            if dep not in ind:
                problems.append(f"indicator {i.id}: derived_from unknown indicator {dep!r}")
            elif i.visibility == Visibility.public and ind[dep].visibility != Visibility.public:
                problems.append(f"indicator {i.id}: public but derived from vault indicator {dep}")
        if known_derive is not None and i.derive_fn and i.derive_fn not in set(known_derive):
            problems.append(f"indicator {i.id}: unknown derive_fn {i.derive_fn!r}")
    tests = set(known_tests) if known_tests is not None else None
    for h in reg.hypotheses.values():
        for dep in h.indicators:
            if dep not in ind:
                problems.append(f"hypothesis {h.id}: unknown indicator {dep!r}")
            elif h.visibility == Visibility.public and ind[dep].visibility != Visibility.public:
                problems.append(f"hypothesis {h.id}: public but uses vault indicator {dep}")
        if tests is not None and h.test not in tests:
            problems.append(f"hypothesis {h.id}: unknown test {h.test!r}")
    for c in reg.charts.values():
        for dep in c.indicators:
            if dep not in ind:
                problems.append(f"chart {c.id}: unknown indicator {dep!r}")
            elif c.visibility == Visibility.public and ind[dep].visibility != Visibility.public:
                problems.append(f"chart {c.id}: public but uses vault indicator {dep}")
        for hid in c.hypotheses:
            if hid not in reg.hypotheses:
                problems.append(f"chart {c.id}: unknown hypothesis {hid!r}")
            elif (
                c.visibility == Visibility.public
                and reg.hypotheses[hid].visibility != Visibility.public
            ):
                problems.append(f"chart {c.id}: public but references vault hypothesis {hid}")
        if c.template.value == "checklist_scorecard":
            from octopus.signals import SIGNALS

            for spec in c.params.get("signals", []):
                if spec.get("fn") not in SIGNALS:
                    problems.append(f"chart {c.id}: unknown signal fn {spec.get('fn')!r}")
                src = str(spec.get("indicator", ""))
                if src.startswith("hyp:"):
                    if src[4:] not in c.hypotheses:
                        problems.append(f"chart {c.id}: signal uses {src} not in hypotheses")
                elif src not in c.indicators:
                    problems.append(f"chart {c.id}: signal indicator {src!r} not in indicators")
    return problems


def load_config(
    config_dir: Path | str = "config",
    export_roots: dict[str, Path] | None = None,
    known_tests: Iterable[str] | None = None,
    known_derive: Iterable[str] | None = None,
) -> Registry:
    """Load and validate everything. Raises ConfigError listing every problem.

    export_roots maps research repo name -> local checkout root. Missing
    exports/ folders are skipped silently (v1: research repos have none yet).
    """
    config_dir = Path(config_dir)
    reg = Registry()
    problems: list[str] = []
    for kind in KIND_MODELS:
        _load_kind(reg, kind, config_dir / kind, "config", override=False, problems=problems)
    for repo, root in (export_roots or {}).items():
        if not Path(root).is_dir():
            # The workflow's read-only checkout failed (e.g. RESEARCH_READ_TOKEN unset).
            # Not fatal, but never silent: it counts as a config warning in meta.json.
            msg = f"export checkout for {repo} is missing (checkout failed?); exports not loaded"
            log.warning(msg)
            reg.warnings.append(msg)
            reg.exports[repo] = {"checked_out": False, "indicators": 0, "hypotheses": 0}
            continue
        for kind in EXPORT_KINDS:
            d = Path(root) / "exports" / kind
            _load_kind(reg, kind, d, f"export:{repo}", override=True, problems=problems)
        reg.exports[repo] = {
            "checked_out": True,
            **{
                kind: sum(
                    1
                    for (k, _), o in reg.origins.items()
                    if k == kind and o.startswith(f"export:{repo}:")
                )
                for kind in EXPORT_KINDS
            },
        }
    if known_tests is None or known_derive is None:
        # Late import to avoid a cycle; these registries import schema only.
        from octopus import derive, tests_registry

        known_tests = tests_registry.TESTS.keys() if known_tests is None else known_tests
        known_derive = derive.DERIVE_FNS.keys() if known_derive is None else known_derive
    problems += check_references(reg, known_tests, known_derive)
    if problems:
        raise ConfigError(problems)
    return reg
