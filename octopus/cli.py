"""Command line entry point: ``python -m octopus.cli <command>``."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from octopus.config import ConfigError, load_config


def cmd_validate(args: argparse.Namespace) -> int:
    roots = {}
    for spec in args.export or []:
        name, _, path = spec.partition("=")
        roots[name] = Path(path)
    try:
        reg = load_config(args.config, roots)
    except ConfigError as e:
        print(f"config invalid ({len(e.problems)} problems):", file=sys.stderr)
        for p in e.problems:
            print(f"  - {p}", file=sys.stderr)
        return 1
    print(
        f"config ok: {len(reg.indicators)} indicators, {len(reg.hypotheses)} hypotheses, "
        f"{len(reg.charts)} charts, {len(reg.warnings)} warnings"
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="octopus")
    p.add_argument("--config", default="config", type=Path)
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate", help="validate config and exports")
    v.add_argument("--export", action="append", help="repo=path to a research repo checkout")
    v.set_defaults(fn=cmd_validate)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
