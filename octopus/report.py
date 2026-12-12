"""Private vault monitor: octopus-vault/monitor/latest.md (+ monitor/charts/).

Lists every indicator (public and vault), vault hypotheses, vault charts (copied
into monitor/charts/<id>/), the research calls read from octopus-vault/reports/
(see octopus.research), and manual tier 3 observations from the last N days
(octopus-vault/observations/YYYY/MM/<id>/{image.png, meta.yaml}).

octopus-vault/reports/ is human-owned research: the job reads it and never
writes, moves or deletes anything under it. Never written to the public tree.
"""

from __future__ import annotations

import datetime as dt
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from octopus.config import Registry
from octopus.schema import Observation, Visibility
from octopus.store import Store


@dataclass
class LoadedObservation:
    obs: Observation
    folder: Path
    image: Path | None


def load_observations(
    obs_dir: Path, today: dt.date, days: int = 30
) -> tuple[list[LoadedObservation], list[str]]:
    out: list[LoadedObservation] = []
    problems: list[str] = []
    if not obs_dir.is_dir():
        return out, problems
    for meta in sorted(obs_dir.glob("*/*/*/meta.yaml")):
        try:
            o = Observation.model_validate(yaml.safe_load(meta.read_text()))
        except (ValidationError, yaml.YAMLError) as e:
            problems.append(f"{meta}: {str(e).splitlines()[0]}")
            continue
        if o.id != meta.parent.name:
            problems.append(f"{meta}: id {o.id!r} does not match folder {meta.parent.name!r}")
        if (today - o.as_of).days > days:
            continue
        img = meta.parent / "image.png"
        out.append(LoadedObservation(o, meta.parent, img if img.exists() else None))
    out.sort(key=lambda x: x.obs.as_of, reverse=True)
    return out, problems


def _rel(target: Path, start: Path) -> str:
    import os

    return Path(os.path.relpath(target, start)).as_posix()


def write_vault_report(
    store: Store,
    monitor_dir: Path,
    obs_dir: Path,
    reg: Registry,
    result: dict[str, Any],
    today: dt.date,
    research_dir: Path | None = None,
) -> Path:
    from octopus.research import assert_outside_reports, load_research, render_section

    assert_outside_reports(monitor_dir, research_dir)
    monitor_dir.mkdir(parents=True, exist_ok=True)
    rt = result["run_time"]
    lines = ["# Octopus Brain vault monitor", "", f"Run: {rt}", ""]

    lines += [
        "## Indicators",
        "",
        "| id | vis | status | last | value | note |",
        "|---|---|---|---|---|---|",
    ]
    for k, r in sorted(result["runs"].items()):
        v = "" if r.last_value is None else f"{r.last_value:g}"
        lines.append(
            f"| {k} | {r.visibility} | {r.status} | {r.last_date or ''} | {v} | {r.error or ''} |"
        )
    lines.append("")

    lines += [
        "## Hypotheses",
        "",
        "| id | vis | status | since | streak | message |",
        "|---|---|---|---|---|---|",
    ]
    for hid, st in sorted(result["states"].items()):
        h = reg.hypotheses[hid]
        lines.append(
            f"| {hid} | {h.visibility.value} | {st.status.value} | {st.since or ''} | "
            f"{st.streak}/{h.persistence_sessions} | {st.message} |"
        )
    lines.append("")

    lines += ["## Vault charts", ""]
    charts_out = monitor_dir / "charts"
    for c in sorted(
        (c for c in reg.charts.values() if c.visibility == Visibility.vault), key=lambda c: c.id
    ):
        rec = result["charts"].get(c.id, {})
        src = store.vault_root / "charts" / c.id
        lines.append(f"### {c.title or c.id}")
        if rec.get("status") == "ok" and (src / "chart.png").exists():
            dst = charts_out / c.id
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(src, dst)
            lines += [
                "",
                f"![{c.id}](charts/{c.id}/chart.png)",
                "",
                f"_{c.notes}_" if c.notes else "",
            ]
        else:
            lines += ["", f"Not rendered: {rec.get('error', 'no result')}"]
        lines.append("")

    obs, problems = load_observations(obs_dir, today)
    lines += ["## Config errors (research-repo exports, non-fatal)", ""]
    if not reg.config_errors:
        lines.append("None.")
    for ce in reg.config_errors:
        tag = " (vault, not published)" if ce.get("vault") else ""
        lines.append(f"- `{ce['repo']}` `{ce['path']}`{tag}: {ce['error']}")
    lines.append("")

    lines += render_section(load_research(research_dir), today)

    lines += ["## Observations (last 30 days)", ""]
    if not obs:
        lines.append("None.")
    for lo in obs:
        o = lo.obs
        lines += [f"### {o.as_of} {o.title}", "", f"Source: {o.source}  ", f"id: `{o.id}`  "]
        if o.values:
            lines.append("Values: " + ", ".join(f"{k}={v}" for k, v in o.values.items()) + "  ")
        if o.relates_to:
            lines.append("Relates to: " + ", ".join(o.relates_to) + "  ")
        if o.note:
            lines.append(f"Note: {o.note}")
        if lo.image:
            lines += ["", f"![{o.id}]({_rel(lo.image, monitor_dir)})"]
        lines.append("")
    if problems:
        lines += ["### Observation problems", ""] + [f"- {p}" for p in problems] + [""]

    path = monitor_dir / "latest.md"
    path.write_text("\n".join(lines) + "\n")
    return path
