"""Research reports in octopus-vault/reports/ (human-owned, READ-ONLY for the job).

Schema: octopus-vault/reports/FILING_GUIDE.md. Two kinds of filing:

    reports/YYYY-MM-<slug>/        full report: report.yaml required
    reports/YYYY-MM-DD-ql-<slug>/  quick lookup: report.yaml only if it makes a call
                                   (minimal: id, title, issued, current_version, calls)

A folder without report.yaml is ignored, except that a full-report folder
without one is listed as a problem. The job reads

    reports/<slug>/report.yaml                   calls, dashboard, catalysts, ...
    reports/<slug>/resolutions/<call-id>.yaml    date, outcome, source, note

and renders one private section of octopus-vault/monitor/latest.md. It never
writes, moves or deletes anything under reports/: see ``assert_outside_reports``
and tests/test_research.py. Nothing here is published: report ids and call ids
are added to the public-tree guard (``research_ids``).

Problems in these files are non-fatal: a report or resolution that does not
validate is skipped and listed in the section.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

CallStatus = Literal[
    "open", "holding", "broken", "resolved_right", "resolved_wrong", "unresolvable"
]
Outcome = Literal["holding", "broken", "resolved_right", "resolved_wrong"]
FINAL = {"broken", "resolved_right", "resolved_wrong", "unresolvable"}
CATALYST_WINDOW_DAYS = 14
QUICK_LOOKUP_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-ql-[A-Za-z0-9][A-Za-z0-9-]*$")
FULL_REPORT_RE = re.compile(r"^\d{4}-\d{2}-[A-Za-z][A-Za-z0-9-]*$")


def filing_kind(slug: str) -> str | None:
    """'quick lookup', 'full report', or None for a folder that is neither."""
    if QUICK_LOOKUP_RE.match(slug):
        return "quick lookup"
    if FULL_REPORT_RE.match(slug):
        return "full report"
    return None


# Top-level report.yaml fields documented in reports/FILING_GUIDE.md. Any other field
# is accepted (reports are free to carry more) and listed as "not in the schema".
DOCUMENTED_REPORT_FIELDS = {
    "id",
    "title",
    "issued",
    "current_version",
    "calls",
    "dashboard",
    "catalysts",
    "invalidation",
    "open_work",
}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ResearchCall(_Strict):
    """One falsifiable call in a report (FILING_GUIDE: calls[])."""

    id: str
    claim: str
    breaks_if: str | dict[str, str] | None = None
    resolve_by: dt.date | None = None
    resolve_by_source: Literal["report", "inferred"] | None = None
    evidence: Literal["filed", "partial_starred", "heavy_starred"]
    status: CallStatus
    resolution: Any = None
    supersedes: str | None = None

    @model_validator(mode="after")
    def _dates(self) -> ResearchCall:
        if self.resolve_by is not None and self.resolve_by_source is None:
            raise ValueError(f"{self.id}: resolve_by needs resolve_by_source (report|inferred)")
        return self


class Catalyst(_Strict):
    date: dt.date
    event: str
    why: str = ""
    calls: list[str] = Field(default_factory=list)


class ResearchReport(BaseModel):
    """report.yaml. Unknown top-level fields are kept, not rejected."""

    model_config = ConfigDict(extra="allow", frozen=True)

    id: str
    title: str
    issued: dt.date
    current_version: str
    calls: list[ResearchCall]
    dashboard: list[dict[str, Any]] = Field(default_factory=list)
    catalysts: list[Catalyst] = Field(default_factory=list)
    invalidation: list[Any] = Field(default_factory=list)
    open_work: list[Any] = Field(default_factory=list)

    @model_validator(mode="after")
    def _ids(self) -> ResearchReport:
        ids = [c.id for c in self.calls]
        dup = {i for i in ids if ids.count(i) > 1}
        if dup:
            raise ValueError(f"duplicate call ids {sorted(dup)}")
        known = set(ids)
        for cat in self.catalysts:
            bad = [c for c in cat.calls if c not in known]
            if bad:
                raise ValueError(f"catalyst {cat.date} {cat.event!r} names unknown calls {bad}")
        return self

    @property
    def extra_fields(self) -> list[str]:
        return sorted(self.model_extra or {})


class Resolution(_Strict):
    """reports/<slug>/resolutions/<call-id>.yaml (written by a human, read by the job)."""

    date: dt.date
    outcome: Outcome
    source: str = Field(min_length=1)
    note: str = ""


@dataclass
class LoadedReport:
    slug: str
    report: ResearchReport
    resolutions: dict[str, Resolution] = field(default_factory=dict)

    @property
    def kind(self) -> str:
        return filing_kind(self.slug) or "report"


@dataclass
class ResearchLoad:
    reports: list[LoadedReport] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def _err(e: Exception) -> str:
    if isinstance(e, ValidationError):
        return "; ".join(
            f"{'.'.join(str(x) for x in er['loc']) or '<root>'}: {er['msg']}" for er in e.errors()
        )
    return str(e).splitlines()[0]


def load_research(reports_dir: Path | None) -> ResearchLoad:
    """Read every reports/<slug>/report.yaml and its resolutions/. Never raises."""
    out = ResearchLoad()
    if reports_dir is None or not Path(reports_dir).is_dir():
        return out
    for d in sorted(p for p in Path(reports_dir).iterdir() if p.is_dir()):
        if filing_kind(d.name) == "full report" and not (d / "report.yaml").exists():
            out.problems.append(f"{d.name}/: full report without report.yaml (FILING_GUIDE)")
    for rp in sorted(Path(reports_dir).glob("*/report.yaml")):
        slug = rp.parent.name
        try:
            report = ResearchReport.model_validate(yaml.safe_load(rp.read_text()))
        except (yaml.YAMLError, ValidationError, ValueError) as e:
            out.problems.append(f"{slug}/report.yaml: {_err(e)}")
            continue
        lr = LoadedReport(slug, report)
        calls = {c.id for c in report.calls}
        for res_p in sorted((rp.parent / "resolutions").glob("*.y*ml")):
            rel = f"{slug}/resolutions/{res_p.name}"
            cid = res_p.stem
            if cid not in calls:
                out.problems.append(f"{rel}: no call {cid!r} in {report.id}")
                continue
            try:
                lr.resolutions[cid] = Resolution.model_validate(yaml.safe_load(res_p.read_text()))
            except (yaml.YAMLError, ValidationError, ValueError) as e:
                out.problems.append(f"{rel}: {_err(e)}")
        out.reports.append(lr)
    return out


def research_ids(load: ResearchLoad) -> set[str]:
    """Report ids and call ids: these must never appear in public output."""
    ids: set[str] = set()
    for lr in load.reports:
        ids.add(lr.report.id)
        ids |= {c.id for c in lr.report.calls}
    return ids


def research_ids_from_dir(reports_dir: Path | None) -> set[str]:
    """Ids for the public guard. Also reads ids from report files that fail validation,
    so a broken report.yaml cannot slip its ids past the guard."""
    ids = research_ids(load_research(reports_dir))
    if reports_dir is None or not Path(reports_dir).is_dir():
        return ids
    for rp in Path(reports_dir).glob("*/report.yaml"):
        try:
            raw = yaml.safe_load(rp.read_text())
        except yaml.YAMLError:
            continue
        if isinstance(raw, dict):
            if isinstance(raw.get("id"), str):
                ids.add(raw["id"])
            for c in raw.get("calls") or []:
                if isinstance(c, dict) and isinstance(c.get("id"), str):
                    ids.add(c["id"])
    return ids


@dataclass
class CallView:
    report_id: str
    call: ResearchCall
    status: str  # effective status shown
    resolution: Resolution | None
    days_to_resolve_by: int | None
    overdue: bool


def call_view(
    report_id: str, call: ResearchCall, res: Resolution | None, today: dt.date
) -> CallView:
    """Effective status: the resolution file's outcome if present, else report.yaml's status.

    Overdue: resolve_by has passed and there is no resolution file, and the
    report.yaml status is not already final (broken, resolved_*, unresolvable).
    """
    status = res.outcome if res is not None else call.status
    days = (call.resolve_by - today).days if call.resolve_by else None
    overdue = (
        call.resolve_by is not None
        and today > call.resolve_by
        and res is None
        and call.status not in FINAL
    )
    return CallView(report_id, call, "overdue" if overdue else status, res, days, overdue)


def due_catalysts(load: ResearchLoad, today: dt.date, days: int = CATALYST_WINDOW_DAYS):
    end = today + dt.timedelta(days=days)
    out = []
    for lr in load.reports:
        for c in lr.report.catalysts:
            if today <= c.date <= end:
                out.append((c.date, lr.report.id, c))
    return sorted(out, key=lambda x: (x[0], x[1], x[2].event))


def _md(s: Any) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ").strip()


def render_section(load: ResearchLoad, today: dt.date) -> list[str]:
    """Markdown lines for the private 'Research calls' section of monitor/latest.md."""
    lines = ["## Research calls (private: octopus-vault/reports/)", ""]
    if not load.reports and not load.problems:
        return lines + ["No reports found.", ""]
    for lr in load.reports:
        r = lr.report
        lines += [
            f"### {_md(r.title)}",
            "",
            f"`{r.id}` · {lr.kind} · issued {r.issued} · {r.current_version}"
            f" · folder `reports/{lr.slug}/`",
            "",
        ]
        lines += [
            "| call | claim | status | resolve_by | evidence | days to resolve_by |",
            "|---|---|---|---|---|---|",
        ]
        for c in r.calls:
            v = call_view(r.id, c, lr.resolutions.get(c.id), today)
            if c.resolve_by is None:
                rb = "none"
            else:
                rb = str(c.resolve_by) + (
                    " (inferred)" if c.resolve_by_source == "inferred" else ""
                )
            status = f"**{v.status}**" if v.overdue else v.status
            if v.resolution is not None:
                status += f" ({v.resolution.date}, {_md(v.resolution.source)})"
            days = "" if v.days_to_resolve_by is None else str(v.days_to_resolve_by)
            lines.append(f"| {c.id} | {_md(c.claim)} | {status} | {rb} | {c.evidence} | {days} |")
        lines.append("")
        notes = [(cid, res) for cid, res in lr.resolutions.items() if res.note]
        for cid, res in notes:
            lines.append(f"- {cid} resolution note: {_md(res.note)}")
        if notes:
            lines.append("")
    due = due_catalysts(load, today)
    lines += [
        f"### Catalysts due in the next {CATALYST_WINDOW_DAYS} days "
        f"({today} to {today + dt.timedelta(days=CATALYST_WINDOW_DAYS)})",
        "",
    ]
    if not due:
        lines.append("None.")
    for d, rid, c in due:
        why = f": {_md(c.why)}" if c.why else ""
        lines.append(
            f"- {d} · {_md(c.event)}{why} · tests {', '.join(c.calls) or 'no calls'} (`{rid}`)"
        )
    lines.append("")
    if load.problems:
        lines += ["### Report file problems (skipped)", ""] + [f"- {p}" for p in load.problems]
        lines.append("")
    extras = [
        (lr.report.id, lr.report.extra_fields) for lr in load.reports if lr.report.extra_fields
    ]
    if extras:
        lines += ["### Fields not in the FILING_GUIDE.md schema (kept, not used)", ""]
        lines += [f"- `{rid}`: {', '.join(f)}" for rid, f in extras]
        lines.append("")
    return lines


def assert_outside_reports(path: Path, reports_dir: Path | None) -> None:
    """The job must never write under reports/ (human-owned research)."""
    if reports_dir is None:
        return
    p, r = Path(path).resolve(), Path(reports_dir).resolve()
    if p == r or r in p.parents:
        raise ValueError(f"refusing to write under human-owned {r}: {p}")
