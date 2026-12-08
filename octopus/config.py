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
from typing import Any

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
    # Per research repo: {"checked_out": bool, "indicators": n, "hypotheses": n, "errors": n}
    exports: dict[str, dict[str, int | bool]] = field(default_factory=dict)
    # Non-fatal problems caused by research-repo exports: {"repo", "path", "error",
    # "vault"}. "vault" marks entries that must not be published (see publish/api).
    config_errors: list[dict[str, Any]] = field(default_factory=list)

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


def _validation_error(e: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(x) for x in err['loc']) or '<root>'}: {err['msg']}" for err in e.errors()
    )


def _load_export_kind(
    reg: Registry,
    kind: str,
    root: Path,
    repo: str,
    shadow: dict[tuple[str, str], tuple[Any, str]],
    failed: dict[tuple[str, str], dict[str, Any]],
) -> None:
    """Load one research repo's exports/<kind>/*.yaml. Never raises.

    A file that is not valid YAML, not a mapping, fails schema validation or
    repeats an id within the repo is skipped and recorded in reg.config_errors.
    """
    model = KIND_MODELS[kind]
    seen_here: set[str] = set()
    for path in _iter_yaml(root / "exports" / kind):
        rel = path.relative_to(root).as_posix()
        raw: Any = None
        err: str | None = None
        obj = None
        try:
            raw = yaml.safe_load(path.read_text())
        except yaml.YAMLError as e:
            err = f"invalid YAML: {str(e).splitlines()[0]}"
        if err is None and not isinstance(raw, dict):
            err = "expected a mapping at top level"
        if err is None:
            try:
                obj = model.model_validate(raw)
            except ValidationError as e:
                err = _validation_error(e)
        if err is None and obj.id in seen_here:
            err = f"duplicate {kind} id {obj.id!r} within export:{repo}"
        if err is not None:
            rid = raw.get("id") if isinstance(raw, dict) else None
            is_vault = isinstance(raw, dict) and raw.get("visibility") == Visibility.vault.value
            rec = {"repo": repo, "path": rel, "error": err, "vault": bool(is_vault)}
            log.warning("skipping export %s %s: %s", repo, rel, err)
            reg.config_errors.append(rec)
            if isinstance(rid, str) and (kind, rid) not in reg.table(kind):
                failed[(kind, rid)] = rec
            continue
        seen_here.add(obj.id)
        table = reg.table(kind)
        key = (kind, obj.id)
        if obj.id in table:
            msg = (
                f"{kind} id {obj.id!r} from export:{repo} overrides {reg.origins[key]} "
                "(export wins)"
            )
            log.warning(msg)
            reg.warnings.append(msg)
            shadow.setdefault(key, (table[obj.id], reg.origins[key]))
        table[obj.id] = obj
        reg.origins[key] = f"export:{repo}:{rel}"


@dataclass
class _Problem:
    kind: str  # indicators | hypotheses | charts
    id: str
    msg: str
    dep: tuple[str, str] | None = None  # the referenced object, if the problem is a reference
    soft: bool = False  # a chart -> hypothesis reference (hypotheses can come from exports)


def check_references(
    reg: Registry,
    known_tests: Iterable[str] | None = None,
    known_derive: Iterable[str] | None = None,
) -> list[str]:
    """Cross-object checks. Returns a list of problems (empty if fine)."""
    return [p.msg for p in _reference_problems(reg, known_tests, known_derive)]


def _reference_problems(
    reg: Registry,
    known_tests: Iterable[str] | None = None,
    known_derive: Iterable[str] | None = None,
) -> list[_Problem]:
    problems: list[_Problem] = []
    ind = reg.indicators

    def add(kind, oid, msg, dep=None, soft=False):
        problems.append(_Problem(kind, oid, msg, dep, soft))

    for i in ind.values():
        for dep in i.derived_from:
            if dep not in ind:
                add(
                    "indicators",
                    i.id,
                    f"indicator {i.id}: derived_from unknown indicator {dep!r}",
                    ("indicators", dep),
                )
            elif i.visibility == Visibility.public and ind[dep].visibility != Visibility.public:
                add(
                    "indicators",
                    i.id,
                    f"indicator {i.id}: public but derived from vault indicator {dep}",
                )
        if known_derive is not None and i.derive_fn and i.derive_fn not in set(known_derive):
            add("indicators", i.id, f"indicator {i.id}: unknown derive_fn {i.derive_fn!r}")
    tests = set(known_tests) if known_tests is not None else None
    for h in reg.hypotheses.values():
        for dep in h.indicators:
            if dep not in ind:
                add(
                    "hypotheses",
                    h.id,
                    f"hypothesis {h.id}: unknown indicator {dep!r}",
                    ("indicators", dep),
                )
            elif h.visibility == Visibility.public and ind[dep].visibility != Visibility.public:
                add("hypotheses", h.id, f"hypothesis {h.id}: public but uses vault indicator {dep}")
        if tests is not None and h.test not in tests:
            add("hypotheses", h.id, f"hypothesis {h.id}: unknown test {h.test!r}")
    for c in reg.charts.values():
        for dep in c.indicators:
            if dep not in ind:
                add("charts", c.id, f"chart {c.id}: unknown indicator {dep!r}", ("indicators", dep))
            elif c.visibility == Visibility.public and ind[dep].visibility != Visibility.public:
                add("charts", c.id, f"chart {c.id}: public but uses vault indicator {dep}")
        for hid in c.hypotheses:
            if hid not in reg.hypotheses:
                add(
                    "charts",
                    c.id,
                    f"chart {c.id}: unknown hypothesis {hid!r}",
                    ("hypotheses", hid),
                    soft=True,
                )
            elif (
                c.visibility == Visibility.public
                and reg.hypotheses[hid].visibility != Visibility.public
            ):
                add("charts", c.id, f"chart {c.id}: public but references vault hypothesis {hid}")
        if c.template.value == "checklist_scorecard":
            from octopus.signals import SIGNALS

            for spec in c.params.get("signals", []):
                if spec.get("fn") not in SIGNALS:
                    add("charts", c.id, f"chart {c.id}: unknown signal fn {spec.get('fn')!r}")
                src = str(spec.get("indicator", ""))
                if src.startswith("hyp:"):
                    if src[4:] not in c.hypotheses:
                        add("charts", c.id, f"chart {c.id}: signal uses {src} not in hypotheses")
                elif src not in c.indicators:
                    add("charts", c.id, f"chart {c.id}: signal indicator {src!r} not in indicators")
    return problems


def _prune(
    reg: Registry,
    tests: Iterable[str],
    derive_fns: Iterable[str],
    shadow: dict[tuple[str, str], tuple[Any, str]],
    failed: dict[tuple[str, str], dict[str, Any]],
    exports_given: bool,
) -> list[str]:
    """Drop objects whose problems come from research-repo exports; return fatal problems.

    - An export object with any reference problem is dropped (restoring the config
      object it overrode, if any) and recorded in reg.config_errors.
    - A config object whose reference points at a dropped/failed export object is
      skipped and recorded. So is a chart whose hypothesis no config or export
      provides, when exports were given (hypotheses are expected from exports).
    - Everything else is a problem in octopus-brain's own config: fatal.
    Repeats until stable, since dropping one object can break its dependents.
    """
    while True:
        probs = _reference_problems(reg, tests, derive_fns)
        changed = False
        for p in probs:
            key = (p.kind, p.id)
            table = reg.table(p.kind)
            if p.id not in table:
                continue  # already dropped this round
            origin = reg.origins[key]
            obj = table[p.id]
            vault = getattr(obj, "visibility", None) == Visibility.vault
            if origin.startswith("export:"):
                _, repo, rel = origin.split(":", 2)
                rec = {"repo": repo, "path": rel, "error": p.msg, "vault": vault}
                del table[p.id]
                del reg.origins[key]
                if key in shadow:
                    table[p.id], reg.origins[key] = shadow.pop(key)
                    reg.warnings[:] = [
                        w
                        for w in reg.warnings
                        if not (w.startswith(f"{p.kind} id {p.id!r} from export:{repo} "))
                    ]
                reg.config_errors.append(rec)
                failed[key] = rec
                log.warning("dropping export %s %s: %s", repo, rel, p.msg)
                changed = True
            elif p.dep is not None and (p.dep in failed or (p.soft and exports_given)):
                cause = failed.get(p.dep)
                why = (
                    f" (export failed: {cause['repo']} {cause['path']})"
                    if cause
                    else " (not provided by config or any export)"
                )
                rel = f"config/{p.kind}/{origin.split(':', 1)[1]}"
                rec = {
                    "repo": "octopus-brain",
                    "path": rel,
                    "error": f"skipped: {p.msg}{why}",
                    "vault": vault,
                }
                del table[p.id]
                del reg.origins[key]
                reg.config_errors.append(rec)
                failed[key] = rec
                log.warning("skipping %s: %s%s", rel, p.msg, why)
                changed = True
        if not changed:
            return [p.msg for p in probs]


def load_config(
    config_dir: Path | str = "config",
    export_roots: dict[str, Path] | None = None,
    known_tests: Iterable[str] | None = None,
    known_derive: Iterable[str] | None = None,
) -> Registry:
    """Load and validate everything.

    octopus-brain's own config/ is fatal: any problem raises ConfigError listing
    every problem. Research-repo exports are not: an invalid export file is skipped
    and listed in ``reg.config_errors`` (repo, path, error), as are config objects
    that can no longer be built because an export failed.

    export_roots maps research repo name -> local checkout root. A missing checkout
    is a config warning; a checkout without exports/ is fine.
    """
    config_dir = Path(config_dir)
    reg = Registry()
    problems: list[str] = []
    for kind in KIND_MODELS:
        _load_kind(reg, kind, config_dir / kind, "config", override=False, problems=problems)
    shadow: dict[tuple[str, str], tuple[Any, str]] = {}
    failed: dict[tuple[str, str], dict[str, Any]] = {}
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
            _load_export_kind(reg, kind, Path(root), repo, shadow, failed)
        reg.exports[repo] = {"checked_out": True}
    if known_tests is None or known_derive is None:
        # Late import to avoid a cycle; these registries import schema only.
        from octopus import derive, tests_registry

        known_tests = tests_registry.TESTS.keys() if known_tests is None else known_tests
        known_derive = derive.DERIVE_FNS.keys() if known_derive is None else known_derive
    problems += _prune(reg, known_tests, known_derive, shadow, failed, bool(export_roots))
    if problems:
        raise ConfigError(problems)
    for repo, st in reg.exports.items():
        if not st.get("checked_out"):
            st["errors"] = 0
            continue
        for kind in EXPORT_KINDS:
            st[kind] = sum(
                1
                for (k, _), o in reg.origins.items()
                if k == kind and o.startswith(f"export:{repo}:")
            )
        st["errors"] = sum(1 for e in reg.config_errors if e["repo"] == repo)
    return reg
