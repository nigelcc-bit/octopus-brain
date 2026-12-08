"""Static checks on the GitHub Actions workflows (security rules from the spec)."""

import re
from pathlib import Path

import pytest
import yaml

WF = Path(__file__).resolve().parents[1] / ".github" / "workflows"
FILES = sorted(WF.glob("*.yml"))


def load(p):
    d = yaml.safe_load(p.read_text())
    # YAML 1.1 parses the key `on` as True.
    d["on"] = d.pop(True, d.get("on"))
    return d


def test_expected_workflows():
    assert {p.name for p in FILES} == {"ci.yml", "daily.yml"}


@pytest.mark.parametrize("p", FILES, ids=lambda p: p.name)
def test_no_pull_request_target(p):
    assert "pull_request_target" not in p.read_text()


@pytest.mark.parametrize("p", FILES, ids=lambda p: p.name)
def test_actions_pinned_to_major(p):
    uses = re.findall(r"uses:\s*([^\s#]+)", p.read_text())
    assert uses
    for u in uses:
        assert re.fullmatch(r"[\w.-]+/[\w.-]+@v\d+", u), u


@pytest.mark.parametrize("p", FILES, ids=lambda p: p.name)
def test_explicit_minimal_permissions(p):
    d = load(p)
    top = d.get("permissions")
    assert top is not None, "top-level permissions must be set"
    assert top in ({}, {"contents": "read"})
    for name, job in d["jobs"].items():
        perms = job.get("permissions", top)
        for scope, level in perms.items():
            assert level in ("read", "write"), (name, scope)
            assert scope in {"contents", "pages", "id-token"}, (name, scope)


def test_daily_schedule_concurrency_and_dispatch():
    d = load(WF / "daily.yml")
    assert d["on"]["schedule"] == [
        {"cron": "30 22 * * 1-5"},
        {"cron": "30 2 * * 2-6"},
        {"cron": "30 6 * * 2-6"},
    ]
    assert "workflow_dispatch" in d["on"]
    assert d["concurrency"] == {"group": "daily", "cancel-in-progress": False}
    assert d["jobs"]["deploy"]["permissions"] == {"pages": "write", "id-token": "write"}
    assert d["jobs"]["run"]["permissions"] == {"contents": "write"}


def test_daily_secrets_only_in_env_and_tokens():
    text = (WF / "daily.yml").read_text()
    for line in text.splitlines():
        if "secrets." in line:
            stripped = line.strip()
            assert re.match(r"^(token|[A-Z_]+):\s*\$\{\{ secrets\.[A-Z_]+ \}\}$", stripped), line
    # Keys never echoed.
    assert not re.search(r"echo .*\$(FRED|MASSIVE|DISCORD|VAULT)", text)


def test_daily_step_order():
    d = load(WF / "daily.yml")
    names = [s.get("name", s.get("uses", "")) for s in d["jobs"]["run"]["steps"]]
    order = [
        "Run (fetch",
        "Build site",
        "Guard",
        "Push public data branch",
        "Push vault",
        "Upload Pages artifact",
    ]
    idx = [next(i for i, n in enumerate(names) if n.startswith(o)) for o in order]
    assert idx == sorted(idx)


def test_research_checkouts_read_only_and_non_fatal():
    d = load(WF / "daily.yml")
    for s in d["jobs"]["run"]["steps"]:
        repo = (s.get("with") or {}).get("repository", "")
        if repo.split("/")[-1] in {"useless-data", "fed-watchers", "cipher-lab"}:
            assert s["continue-on-error"] is True
            assert s["with"]["persist-credentials"] is False
            assert s["with"]["sparse-checkout"] == "exports"


PINNED = {
    "actions/checkout": "v7",
    "actions/setup-python": "v7",
    "actions/upload-pages-artifact": "v5",
    "actions/deploy-pages": "v5",
}


@pytest.mark.parametrize("p", FILES, ids=lambda p: p.name)
def test_actions_on_current_majors(p):
    """Majors checked against each action's releases page on 2026-12-08 (DECISIONS #52)."""
    for u in re.findall(r"uses:\s*([^\s#]+)", p.read_text()):
        name, ver = u.split("@")
        assert PINNED.get(name) == ver, u


def test_pages_artifact_keeps_dotfiles():
    d = load(WF / "daily.yml")
    step = next(
        s
        for s in d["jobs"]["run"]["steps"]
        if s.get("uses", "").startswith("actions/upload-pages-artifact@")
    )
    assert step["with"]["include-hidden-files"] is True
