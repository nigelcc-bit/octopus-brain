"""The public/private split. These tests fail if vault content could reach the public tree."""

import datetime as dt
import json
from pathlib import Path

import pytest

from octopus.config import load_config
from octopus.pipeline import run_fetch
from octopus.publish import (
    PublicLeakError,
    assert_public_tree_clean,
    find_public_leaks,
    vault_ids,
    write_fetch_meta,
)
from octopus.schema import Visibility
from octopus.store import Store
from tests.fixture_sources import FIXTURE_FETCHERS

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def run(tmp_path):
    reg = load_config(ROOT / "config")
    store = Store(tmp_path / "public", tmp_path / "vault")
    _, runs = run_fetch(reg, store, dt.date(2026, 12, 1), fetchers=FIXTURE_FETCHERS)
    write_fetch_meta(store, reg, runs, "2026-12-01T22:30:00+00:00")
    return reg, store


def test_every_vault_indicator_lands_in_vault_only(run):
    reg, store = run
    vault = {i.id for i in reg.indicators.values() if i.visibility == Visibility.vault}
    assert {"spx", "hy_oas", "spx_massive"} <= vault
    public_files = {p.stem for p in store.public_root.rglob("*") if p.is_file()}
    vault_files = {p.stem for p in store.vault_root.rglob("*.csv")}
    assert not (public_files & vault)
    assert vault <= vault_files


def test_public_tree_is_clean_after_full_run(run):
    reg, store = run
    assert find_public_leaks(store.public_root, reg) == []
    meta = json.loads((store.public_root / "meta/fetch.json").read_text())
    assert not {i["id"] for i in meta["indicators"]} & vault_ids(reg)


def test_vault_meta_has_everything(run):
    reg, store = run
    meta = json.loads((store.vault_root / "meta/fetch.json").read_text())
    assert {i["id"] for i in meta["indicators"]} == set(reg.indicators)


@pytest.mark.parametrize(
    "rel, content",
    [
        ("series/spx.csv", "date,value\n2026-01-01,1\n"),
        ("charts/hy_oas/data.json", "{}"),
        ("api/x.json", json.dumps({"items": ["spx_massive"]})),
        ("api/y.json", json.dumps({"source": "massive"})),
        ("api/z.json", json.dumps([{"visibility": "vault"}])),
        ("api/w.csv", "date,hy_oas\n"),
    ],
)
def test_guard_catches_planted_leaks(run, rel, content):
    reg, store = run
    p = store.public_root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content)
    with pytest.raises(PublicLeakError):
        assert_public_tree_clean(store.public_root, reg)


def test_store_refuses_same_root(tmp_path):
    with pytest.raises(ValueError):
        Store(tmp_path / "x", tmp_path / "x")


def test_licensed_and_tier3_config_is_vault():
    reg = load_config(ROOT / "config")
    for i in reg.indicators.values():
        if i.source.value == "massive" or i.tier == 3:
            assert i.visibility == Visibility.vault, i.id
    # Copyrighted pre-approval series from FRED must stay in the vault.
    for sid in ("SP500", "BAMLH0A0HYM2"):
        for i in reg.indicators.values():
            if i.source_id == sid:
                assert i.visibility == Visibility.vault, i.id


def test_no_licensed_fixtures_in_repo():
    fix = ROOT / "tests" / "fixtures"
    names = {p.stem for p in fix.rglob("*") if p.is_file()}
    assert not names & {"SP500", "BAMLH0A0HYM2"}
