"""Reruns are idempotent: the backup crons (02:30 and 06:30 UTC) can run the whole
job again for the same session, and with no new data nothing but run_time changes."""

import json
import re
from pathlib import Path

import pytest

from octopus.api import merge_changes
from octopus.config import load_config
from octopus.notify import summary_text
from octopus.runner import run_all
from octopus.session import session_date
from octopus.store import Store
from tests.fixture_sources import FIXTURE_FETCHERS

ROOT = Path(__file__).resolve().parents[1]
RT_RE = re.compile(rb"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00")


def snapshot(base: Path) -> dict[str, bytes]:
    return {
        p.relative_to(base).as_posix(): p.read_bytes()
        for p in sorted(base.rglob("*"))
        if p.is_file()
    }


@pytest.mark.parametrize(
    "run_time, session",
    [
        ("2026-11-30T22:30:00+00:00", "2026-11-30"),  # Mon primary
        ("2026-12-01T02:30:00+00:00", "2026-11-30"),  # Tue 02:30 backup -> Mon session
        ("2026-12-01T06:30:00+00:00", "2026-11-30"),  # Tue 06:30 backup -> Mon session
        ("2026-12-01T08:00:00+00:00", "2026-12-01"),
        ("2026-12-05T06:30:00+00:00", "2026-12-04"),  # Sat backup -> Fri session
    ],
)
def test_session_date(run_time, session):
    assert session_date(run_time).isoformat() == session


def test_rerun_same_session_changes_only_run_time(tmp_path):
    reg = load_config(ROOT / "config")
    store = Store(tmp_path / "public", tmp_path / "vault" / "data")
    primary, backup = "2026-12-01T22:30:00+00:00", "2026-12-02T02:30:00+00:00"
    assert session_date(primary) == session_date(backup)
    run_all(reg, store, session_date(primary), fetchers=FIXTURE_FETCHERS, run_time=primary)
    a = snapshot(tmp_path)
    run_all(reg, store, session_date(backup), fetchers=FIXTURE_FETCHERS, run_time=backup)
    b = snapshot(tmp_path)

    assert set(a) == set(b), "no files added or removed"
    changed = sorted(k for k in a if a[k] != b[k])
    # Everything else, including series CSVs, state.json, status_history.parquet,
    # every chart PNG and data.json, and api/changes/today.json, is byte-identical.
    assert changed == [
        "public/api/hypotheses.json",
        "public/api/indicators/latest.json",
        "public/api/meta.json",
        "public/meta/fetch.json",
        "vault/data/meta/fetch.json",
        "vault/reports/latest.md",
    ]
    for k in changed:
        assert RT_RE.sub(b"RT", a[k]) == RT_RE.sub(b"RT", b[k]), f"{k} differs beyond run_time"
        assert primary.encode() in a[k] and backup.encode() in b[k]
    # No evaluation was appended twice.
    assert a["public/status/status_history.parquet"] == b["public/status/status_history.parquet"]


def test_backup_run_posts_nothing_already_posted(tmp_path):
    reg = load_config(ROOT / "config")
    store = Store(tmp_path / "public", tmp_path / "vault" / "data")
    primary, backup = "2026-12-01T22:30:00+00:00", "2026-12-02T06:30:00+00:00"
    run_all(reg, store, session_date(primary), fetchers=FIXTURE_FETCHERS, run_time=primary)
    api = store.public_root / "api"
    meta1 = json.loads((api / "meta.json").read_text())
    ch1 = json.loads((api / "changes/today.json").read_text())
    assert ch1["session"] == "2026-12-01" and ch1["changes"]
    assert summary_text(meta1, ch1, "") is not None  # primary posts its transition
    run_all(reg, store, session_date(backup), fetchers=FIXTURE_FETCHERS, run_time=backup)
    meta2 = json.loads((api / "meta.json").read_text())
    ch2 = json.loads((api / "changes/today.json").read_text())
    assert ch2 == ch1  # the session's change list is kept, not wiped
    assert summary_text(meta2, ch2, "") is None  # nothing new to post


def test_merge_changes_dedupes_within_session_and_resets_on_new_session():
    t1, t2, t3 = (
        "2026-12-01T22:30:00+00:00",
        "2026-12-02T02:30:00+00:00",
        "2026-12-02T22:30:00+00:00",
    )
    a = {
        "type": "status_transition",
        "id": "S4-T1",
        "from": "intact",
        "to": "weakening",
        "on": "2026-12-01",
        "message": "",
    }
    b = {"type": "source_failed", "id": "btc_usd", "error": "HTTP 503"}
    m1 = merge_changes(None, [a], t1)
    assert m1["session"] == "2026-12-01" and m1["run_time"] == t1
    m2 = merge_changes(m1, [a, b], t2)  # a seen again, b new
    assert [c["first_seen_run"] for c in m2["changes"]] == [t1, t2]
    assert m2["run_time"] == t2
    assert merge_changes(m2, [a, b], t2) == m2  # nothing new: identical
    m3 = merge_changes(m2, [], t3)  # next session
    assert m3 == {"schema_version": 2, "session": "2026-12-02", "run_time": t3, "changes": []}
