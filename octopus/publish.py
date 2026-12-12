"""Publishing helpers: run metadata and the public-tree guard.

The guard is the last line of defence for the public/private split. It walks
the public output tree before anything is pushed and fails if any file:
- is named after a vault indicator, hypothesis or chart id, or
- (JSON/CSV) mentions a vault id as a key, value or column, or
- (JSON) carries ``"source": "massive"`` or ``"visibility": "vault"``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from octopus.config import Registry
from octopus.schema import LICENSED_SOURCES, Visibility
from octopus.store import Store

TEXT_SUFFIXES = {".json", ".csv"}
# Files scanned for research report/call ids as plain substrings.
SCAN_SUFFIXES = {".json", ".csv", ".html", ".md", ".txt", ".js", ".svg", ".xml", ".webmanifest"}


class PublicLeakError(Exception):
    pass


def vault_ids(reg: Registry) -> set[str]:
    ids: set[str] = set()
    for table in (reg.indicators, reg.hypotheses, reg.charts):
        ids |= {k for k, v in table.items() if v.visibility == Visibility.vault}
    return ids


def _walk_json(obj: Any, bad: set[str], path: str, out: list[str]) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in bad:
                out.append(f"{path}: key {k!r} is a vault id")
            if k == "source" and v in LICENSED_SOURCES:
                out.append(f"{path}: licensed source {v!r}")
            if k == "visibility" and v == Visibility.vault.value:
                out.append(f"{path}: visibility 'vault' object")
            _walk_json(v, bad, f"{path}.{k}", out)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            _walk_json(v, bad, f"{path}[{i}]", out)
    elif isinstance(obj, str) and obj in bad:
        out.append(f"{path}: value {obj!r} is a vault id")


def find_public_leaks(
    public_root: Path, reg: Registry, research: set[str] | frozenset[str] = frozenset()
) -> list[str]:
    """``research``: private report ids and call ids (octopus.research.research_ids).
    They are distinctive strings (e.g. "XX-C1"), so besides exact matches they are
    searched as substrings in every text file, HTML included."""
    bad = vault_ids(reg) | set(research)
    problems: list[str] = []
    root = Path(public_root)
    if not root.exists():
        return problems
    for f in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = f.relative_to(root).as_posix()
        if f.stem in bad or any(part in bad for part in f.relative_to(root).parts[:-1]):
            problems.append(f"{rel}: file named after a vault id")
        if f.suffix == ".json":
            try:
                _walk_json(json.loads(f.read_text()), bad, rel, problems)
            except json.JSONDecodeError:
                problems.append(f"{rel}: invalid JSON")
        elif f.suffix == ".csv":
            cols = set(pd.read_csv(f, nrows=0).columns)
            if cols & bad:
                problems.append(f"{rel}: CSV columns {sorted(cols & bad)} are vault ids")
        if research and f.suffix in SCAN_SUFFIXES:
            text = f.read_text(errors="replace")
            hits = sorted(i for i in research if i in text)
            if hits:
                problems.append(f"{rel}: contains private research id(s) {hits}")
    return problems


def assert_public_tree_clean(
    public_root: Path, reg: Registry, research: set[str] | frozenset[str] = frozenset()
) -> None:
    problems = find_public_leaks(public_root, reg, research)
    if problems:
        raise PublicLeakError("vault content in public tree:\n" + "\n".join(problems))


def write_json(path: Path, obj: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, sort_keys=False, default=str) + "\n")
    return path


def write_fetch_meta(store: Store, reg: Registry, runs: dict, run_time: str) -> None:
    """Public meta lists public indicators only; vault meta lists everything."""
    for vis in (Visibility.public, Visibility.vault):
        items = [
            r.to_dict()
            for r in runs.values()
            if vis == Visibility.vault or reg.indicators[r.id].visibility == Visibility.public
        ]
        failed = [r["id"] for r in items if r["status"] in ("failed", "empty")]
        stale = [r["id"] for r in items if r["status"] == "stale"]
        write_json(
            store.path(vis, "meta", "fetch.json"),
            {"run_time": run_time, "failed": failed, "stale": stale, "indicators": items},
        )
