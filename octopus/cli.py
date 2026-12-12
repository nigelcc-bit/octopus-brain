"""Command line entry point: ``python -m octopus.cli <command>``."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from octopus.config import ConfigError, load_config
from octopus.session import session_date

EXPORTS_ENV = "OCTOPUS_EXPORTS"


def _export_roots(specs: list[str] | None) -> dict[str, Path]:
    """repo=path pairs from --export, else from $OCTOPUS_EXPORTS (comma-separated).

    Hypotheses come from the research repos' exports, so every command that loads
    config needs them. Missing checkouts are passed through: load_config records a
    config warning.
    """
    if not specs:
        specs = [x for x in os.environ.get(EXPORTS_ENV, "").split(",") if x.strip()]
    roots = {}
    for spec in specs:
        name, _, path = spec.strip().partition("=")
        roots[name] = Path(path)
    return roots


def _load(args: argparse.Namespace):
    return load_config(args.config, _export_roots(getattr(args, "export", None)))


def cmd_validate(args: argparse.Namespace) -> int:
    try:
        reg = _load(args)
    except ConfigError as e:
        print(f"config invalid ({len(e.problems)} problems):", file=sys.stderr)
        for p in e.problems:
            print(f"  - {p}", file=sys.stderr)
        return 1
    print(
        f"config ok: {len(reg.indicators)} indicators, {len(reg.hypotheses)} hypotheses, "
        f"{len(reg.charts)} charts, {len(reg.warnings)} warnings, "
        f"{len(reg.config_errors)} export errors"
    )
    for e in reg.config_errors:
        print(f"  export error (skipped): {e['repo']} {e['path']}: {e['error']}", file=sys.stderr)
    return 0


def cmd_fetch(args: argparse.Namespace) -> int:
    import datetime as dt

    from octopus.pipeline import run_fetch
    from octopus.publish import assert_public_tree_clean, write_fetch_meta
    from octopus.store import Store

    reg = _load(args)
    store = Store(args.public_root, args.vault_root)
    today = dt.date.fromisoformat(args.today) if args.today else session_date()
    only = set(args.only.split(",")) if args.only else None
    _, runs = run_fetch(reg, store, today, only=only)
    run_time = dt.datetime.now(dt.UTC).isoformat(timespec="seconds")
    write_fetch_meta(store, reg, runs, run_time)
    assert_public_tree_clean(store.public_root, reg)
    for r in runs.values():
        print(
            f"{r.id:14s} {r.status:7s} n={r.n:<6d} last={r.last_date} new={r.new_obs:<5d} "
            f"jumps={len(r.jumps)} {r.error or ''}"
        )
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    """fetch -> validate -> derive -> evaluate -> render, then write run outputs."""
    import datetime as dt

    from octopus.runner import run_all
    from octopus.store import Store

    reg = _load(args)
    store = Store(args.public_root, args.vault_root)
    today = dt.date.fromisoformat(args.today) if args.today else session_date()
    summary = run_all(
        reg,
        store,
        today,
        monitor_dir=args.vault_monitor,
        observations_dir=args.observations,
        research_dir=args.research_reports,
    )
    for line in summary["lines"]:
        print(line)
    return 0


def cmd_site(args: argparse.Namespace) -> int:
    from octopus.site import build_site

    reg = _load(args)
    counts = build_site(args.public_root, args.dist, reg)
    print(f"site built in {args.dist}: {counts}")
    return 0


def cmd_check_public(args: argparse.Namespace) -> int:
    from octopus.publish import find_public_leaks
    from octopus.research import research_ids_from_dir

    reg = _load(args)
    research = research_ids_from_dir(args.research_reports)
    problems = []
    for root in args.paths:
        problems += find_public_leaks(root, reg, research)
    for p in problems:
        print(f"LEAK: {p}", file=sys.stderr)
    print(
        f"checked {len(args.paths)} tree(s) against {len(research)} research ids: "
        f"{len(problems)} problems"
    )
    return 1 if problems else 0


def cmd_notify(args: argparse.Namespace) -> int:
    from octopus.notify import post_summary

    print(f"discord: {post_summary(args.api_dir)}")
    return 0


def add_export(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--export",
        action="append",
        help=f"repo=path to a research repo checkout (repeatable; default ${EXPORTS_ENV})",
    )


def add_roots(p: argparse.ArgumentParser) -> None:
    p.add_argument("--public-root", default="out/public", type=Path)
    p.add_argument("--vault-root", default="out/vault", type=Path)
    p.add_argument(
        "--today", help="override the session date (YYYY-MM-DD; default: UTC now minus 8h)"
    )


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="octopus")
    p.add_argument("--config", default="config", type=Path)
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate", help="validate config and exports")
    add_export(v)
    v.set_defaults(fn=cmd_validate)
    f = sub.add_parser("fetch", help="fetch, validate and derive all indicators")
    add_roots(f)
    f.add_argument("--only", help="comma-separated indicator ids")
    add_export(f)
    f.set_defaults(fn=cmd_fetch)
    r = sub.add_parser("run", help="full daily run: fetch, evaluate, render, publish files")
    add_roots(r)
    r.add_argument("--vault-monitor", type=Path, help="default: <vault-root>/../monitor")
    r.add_argument(
        "--research-reports",
        type=Path,
        help="read-only research reports (default: <vault-root>/../reports)",
    )
    r.add_argument("--observations", type=Path, help="default: <vault-root>/../observations")
    add_export(r)
    r.set_defaults(fn=cmd_run)
    cp = sub.add_parser("check-public", help="fail if any vault content is in these trees")
    cp.add_argument("paths", nargs="+", type=Path)
    cp.add_argument(
        "--research-reports", type=Path, help="octopus-vault/reports: also forbid report/call ids"
    )
    add_export(cp)
    cp.set_defaults(fn=cmd_check_public)
    n = sub.add_parser("notify", help="post a Discord summary if DISCORD_WEBHOOK_URL is set")
    n.add_argument("--api-dir", default="out/public/api", type=Path)
    n.set_defaults(fn=cmd_notify)
    s = sub.add_parser("site", help="build the static site from the public tree")
    s.add_argument("--public-root", default="out/public", type=Path)
    s.add_argument("--dist", default="site/dist", type=Path)
    add_export(s)
    s.set_defaults(fn=cmd_site)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )
    # urllib3 logs full request URLs (including query-string keys) at DEBUG.
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
