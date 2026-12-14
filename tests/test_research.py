"""Research reports in octopus-vault/reports/: read-only for the job, never public."""

import datetime as dt
import os
import shutil
from pathlib import Path

import pytest
import yaml

from octopus.publish import find_public_leaks
from octopus.research import (
    assert_outside_reports,
    call_view,
    due_catalysts,
    load_research,
    render_section,
    research_ids,
    research_ids_from_dir,
)
from tests.conftest import repo_config

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures" / "research"
TODAY = dt.date(2026, 12, 12)


def test_synthetic_report_loads_with_real_shapes():
    load = load_research(FIX)
    assert load.problems == []
    (lr,) = load.reports
    r = lr.report
    assert (r.id, lr.slug, len(r.calls), len(r.catalysts)) == (
        "R-TEST-synthetic",
        "2099-01-synthetic",
        5,
        4,
    )
    assert r.calls[2].breaks_if == {"bull": "upside condition", "bear": "downside condition"}
    assert r.calls[3].resolve_by is None and r.calls[3].resolve_by_source is None
    assert r.extra_fields == ["evidence_labels", "pages", "prefix", "thesis"]
    assert research_ids(load) == {"R-TEST-synthetic", "ZZ-C1", "ZZ-C2", "ZZ-C3", "ZZ-C4", "ZZ-C5"}


def test_call_status_days_and_overdue():
    (lr,) = load_research(FIX).reports
    v = {c.id: call_view(lr.report.id, c, lr.resolutions.get(c.id), TODAY) for c in lr.report.calls}
    assert (v["ZZ-C1"].status, v["ZZ-C1"].days_to_resolve_by, v["ZZ-C1"].overdue) == (
        "open",
        8,
        False,
    )
    # Past resolve_by (2026-12-05), no resolution file -> overdue, 7 days late.
    assert (v["ZZ-C2"].status, v["ZZ-C2"].days_to_resolve_by, v["ZZ-C2"].overdue) == (
        "overdue",
        -7,
        True,
    )
    # Past resolve_by but a resolution file exists -> its outcome, not overdue.
    assert (v["ZZ-C3"].status, v["ZZ-C3"].overdue) == ("resolved_wrong", False)
    assert v["ZZ-C3"].resolution.source == "Synthetic filing"
    assert (v["ZZ-C4"].status, v["ZZ-C4"].days_to_resolve_by) == ("unresolvable", None)
    # report.yaml already final -> not overdue even without a resolution file.
    assert (v["ZZ-C5"].status, v["ZZ-C5"].overdue) == ("resolved_right", False)


def test_holding_resolution_is_not_overdue_but_shows_holding():
    (lr,) = load_research(FIX).reports
    from octopus.research import Resolution

    c2 = lr.report.calls[1]
    res = Resolution(date=dt.date(2026, 12, 6), outcome="holding", source="s")
    v = call_view(lr.report.id, c2, res, TODAY)
    assert (v.status, v.overdue) == ("holding", False)


def test_catalyst_window_is_today_to_plus_14_inclusive():
    due = due_catalysts(load_research(FIX), TODAY)
    assert [(d.isoformat(), c.event) for d, _, c in due] == [
        ("2026-12-12", "Today's event"),
        ("2026-12-26", "Day 14 event"),
    ]
    assert due[0][2].calls == ["ZZ-C1", "ZZ-C2"]


def test_render_section():
    text = "\n".join(render_section(load_research(FIX), TODAY))
    assert (
        "| ZZ-C2 | Inferred date, already past, no resolution file | **overdue** | "
        "2026-12-05 (inferred) | partial_starred | -7 |" in text
    )
    assert "| ZZ-C1 | Report-dated call, open, due soon | open | 2026-12-20 | filed | 8 |" in text
    assert "resolved_wrong (2026-12-03, Synthetic filing)" in text
    assert "- ZZ-C3 resolution note: Break condition met on the bear side." in text
    assert "- 2026-12-12 · Today's event: window start · tests ZZ-C1, ZZ-C2" in text
    assert "Day 15 event" not in text and "Yesterday's event" not in text
    assert "`R-TEST-synthetic`: evidence_labels, pages, prefix, thesis" in text


@pytest.fixture
def research_copy(tmp_path):
    d = tmp_path / "reports"
    shutil.copytree(FIX, d)
    return d


def test_bad_files_are_skipped_and_listed(research_copy):
    res = research_copy / "2099-01-synthetic" / "resolutions"
    (res / "ZZ-C1.yaml").write_text("date: 2026-12-10\noutcome: maybe\nsource: s\n")
    (res / "ZZ-C9.yaml").write_text("date: 2026-12-10\noutcome: holding\nsource: s\n")
    (res / "ZZ-C2.yaml").write_text("date: 2026-12-10\noutcome: holding\n")  # no source
    bad = research_copy / "2099-02-broken"
    bad.mkdir()
    (bad / "report.yaml").write_text("id: R-TEST-broken\ncalls:\n  - {id: QQ-C1}\n")
    load = load_research(research_copy)
    assert [lr.slug for lr in load.reports] == ["2099-01-synthetic"]
    probs = "\n".join(load.problems)
    assert "resolutions/ZZ-C1.yaml: outcome: Input should be" in probs
    assert "resolutions/ZZ-C9.yaml: no call 'ZZ-C9'" in probs
    assert "resolutions/ZZ-C2.yaml: source: Field required" in probs
    assert "2099-02-broken/report.yaml:" in probs
    # Ids from an unparseable-as-model report are still guarded.
    assert {"R-TEST-broken", "QQ-C1"} <= research_ids_from_dir(research_copy)


def test_unknown_catalyst_call_rejects_report(research_copy):
    p = research_copy / "2099-01-synthetic" / "report.yaml"
    d = yaml.safe_load(p.read_text())
    d["catalysts"][0]["calls"] = ["ZZ-C99"]
    p.write_text(yaml.safe_dump(d))
    load = load_research(research_copy)
    assert load.reports == [] and "unknown calls ['ZZ-C99']" in load.problems[0]


# ---------- the job never writes under reports/ ----------


def tree_state(d: Path) -> dict[str, tuple]:
    out = {}
    for p in sorted(d.rglob("*")):
        st = p.stat()
        out[p.relative_to(d).as_posix()] = (
            p.is_dir(),
            st.st_mtime_ns,
            None if p.is_dir() else p.read_bytes(),
        )
    return out


def test_full_run_never_writes_under_reports(tmp_path):
    """Fails if any job path creates, modifies or deletes anything under reports/.

    The vault is laid out as in production, including the files the job used to
    own under reports/ (latest.md, charts/), which must now be left alone."""
    from octopus.runner import run_all
    from octopus.store import Store
    from tests.fixture_sources import FIXTURE_FETCHERS

    vault = tmp_path / "vault"
    reports = vault / "reports"
    shutil.copytree(FIX, reports)
    (reports / "latest.md").write_text("old job output, now human-owned\n")
    (reports / "charts" / "spx-2018-analogue").mkdir(parents=True)
    (reports / "charts" / "spx-2018-analogue" / "chart.png").write_bytes(b"old")
    old = 1_700_000_000_000_000_000
    for p in [reports, *reports.rglob("*")]:
        os.utime(p, ns=(old, old))
    before = tree_state(reports)

    store = Store(tmp_path / "public", vault / "data")
    rt = "2026-12-12T22:30:00+00:00"
    res = run_all(repo_config(), store, TODAY, fetchers=FIXTURE_FETCHERS, run_time=rt)

    assert tree_state(reports) == before
    assert reports.stat().st_mtime_ns == old
    monitor = vault / "monitor"
    assert res["report"] == monitor / "latest.md"
    md = res["report"].read_text()
    assert "## Research calls (private: octopus-vault/reports/)" in md
    assert "**overdue**" in md
    assert (monitor / "charts" / "spx-2018-analogue" / "chart.png").exists()
    # Nothing private reached the public tree.
    ids = research_ids_from_dir(reports)
    assert find_public_leaks(store.public_root, repo_config(), ids) == []
    assert not any(
        i in p.read_text(errors="replace") for p in store.public_root.rglob("*.json") for i in ids
    )


@pytest.mark.parametrize("target", ["reports", "reports/monitor", "reports/x/y/latest.md"])
def test_guard_refuses_paths_under_reports(tmp_path, target):
    with pytest.raises(ValueError, match="human-owned"):
        assert_outside_reports(tmp_path / target, tmp_path / "reports")
    assert_outside_reports(tmp_path / "monitor", tmp_path / "reports")  # fine


def test_report_writer_refuses_monitor_under_reports(tmp_path):
    from octopus.report import write_vault_report
    from octopus.store import Store

    with pytest.raises(ValueError, match="human-owned"):
        write_vault_report(
            Store(tmp_path / "p", tmp_path / "v"),
            tmp_path / "reports" / "m",
            tmp_path / "obs",
            repo_config(),
            {},
            TODAY,
            research_dir=tmp_path / "reports",
        )


def test_daily_workflow_never_stages_reports():
    wf = (ROOT / ".github" / "workflows" / "daily.yml").read_text()
    assert "git add -A data monitor" in wf
    for line in wf.splitlines():
        s = line.strip()
        if s.startswith(("git add", "git rm", "rm ", "mv ", "cp ")) or "> vault/reports" in s:
            assert "reports" not in s, line
    assert "--research-reports vault/reports" in wf  # read-only use: the guard


# ---------- check-public covers report ids and call ids ----------


@pytest.mark.parametrize(
    "rel, content",
    [
        ("index.html", "<p>ZZ-C2 is overdue</p>"),
        ("api/x.json", '{"note": "see R-TEST-synthetic"}'),
        ("charts/a/data.json", '["ZZ-C1"]'),
        ("notes.md", "ZZ-C5"),
    ],
)
def test_check_public_catches_research_ids(tmp_path, rel, content):
    p = tmp_path / "pub" / rel
    p.parent.mkdir(parents=True)
    p.write_text(content)
    leaks = find_public_leaks(tmp_path / "pub", repo_config(), research_ids_from_dir(FIX))
    assert leaks and "private research id" in " ".join(leaks)


def test_check_public_cli_uses_research_reports(tmp_path, capsys):
    from octopus.cli import main

    pub = tmp_path / "pub"
    pub.mkdir()
    (pub / "index.html").write_text("ZZ-C3")
    env = "useless-data=" + str(ROOT / "tests/fixtures/exports/useless-data")
    os.environ["OCTOPUS_EXPORTS"] = env
    try:
        assert main(["--config", str(ROOT / "config"), "check-public", str(pub)]) == 0
        assert (
            main(
                [
                    "--config",
                    str(ROOT / "config"),
                    "check-public",
                    str(pub),
                    "--research-reports",
                    str(FIX),
                ]
            )
            == 1
        )
    finally:
        del os.environ["OCTOPUS_EXPORTS"]
    assert "against 6 research ids: 1 problems" in capsys.readouterr().out


# ---------- FILING_GUIDE.md: full reports and quick lookups ----------


def _quick_lookup(root: Path, slug: str, with_yaml: bool) -> Path:
    d = root / slug
    (d / "charts").mkdir(parents=True)
    (d / "NOTE.md").write_text("# Synthetic quick lookup\n")
    (d / "charts" / "x.csv").write_text("a,b\n1,2\n")
    if with_yaml:
        # The minimal form the guide allows: no dashboard, catalysts, etc.
        (d / "report.yaml").write_text(
            "id: QL-TEST-0115\ntitle: Synthetic quick lookup\nissued: 2026-12-14\n"
            "current_version: v1\ncalls:\n"
            "  - id: QL0115-C1\n    claim: Invented claim\n    breaks_if: metric above 1\n"
            "    resolve_by: 2027-01-15\n    resolve_by_source: report\n"
            "    evidence: filed\n    status: open\n    resolution: null\n"
        )
    return d


@pytest.mark.parametrize(
    "slug, kind",
    [
        ("2026-12-three-x", "full report"),
        ("2026-12-14-ql-gpu-rental", "quick lookup"),
        ("2026-12-14-ql-a", "quick lookup"),
        ("charts", None),
        ("monitor", None),
        ("2026-12", None),
    ],
)
def test_filing_kind(slug, kind):
    from octopus.research import filing_kind

    assert filing_kind(slug) == kind


def test_minimal_quick_lookup_report_loads(research_copy):
    _quick_lookup(research_copy, "2026-12-14-ql-synthetic", with_yaml=True)
    load = load_research(research_copy)
    assert load.problems == []
    ql = next(lr for lr in load.reports if lr.slug == "2026-12-14-ql-synthetic")
    assert ql.kind == "quick lookup"
    assert (ql.report.dashboard, ql.report.catalysts, ql.report.extra_fields) == ([], [], [])
    text = "\n".join(render_section(load, TODAY))
    assert "`QL-TEST-0115` · quick lookup · issued 2026-12-14 · v1" in text
    assert "`R-TEST-synthetic` · full report · issued 2026-12-01 · v1" in text
    assert "| QL0115-C1 | Invented claim | open | 2027-01-15 | filed | 34 |" in text  # 19 + 15
    # Quick-lookup call ids are private too.
    assert {"QL-TEST-0115", "QL0115-C1"} <= research_ids_from_dir(research_copy)


def test_quick_lookup_without_report_yaml_is_ignored(research_copy):
    _quick_lookup(research_copy, "2026-12-14-ql-reference-only", with_yaml=False)
    load = load_research(research_copy)
    assert [lr.slug for lr in load.reports] == ["2099-01-synthetic"]
    assert load.problems == []


def test_full_report_without_report_yaml_is_listed(research_copy):
    (research_copy / "2027-01-missing-yaml" / "v1").mkdir(parents=True)
    load = load_research(research_copy)
    assert load.problems == [
        "2027-01-missing-yaml/: full report without report.yaml (FILING_GUIDE)"
    ]
    assert "full report without report.yaml" in "\n".join(render_section(load, TODAY))
