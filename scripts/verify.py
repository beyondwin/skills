#!/usr/bin/env python3
"""Provider-free repository verification orchestrator."""

from __future__ import annotations

import argparse
import pathlib
import sys


if sys.version_info < (3, 11):
    raise SystemExit(
        "Repository tools require Python 3.11 or newer; "
        "run this command with python3.11 or newer."
    )

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.lib.product_registry import load_registry, validate_registry  # noqa: E402
from scripts.lib.verification import (  # noqa: E402
    registered_stage_names,
    run_stages,
    stages,
)


def build_parser(names: tuple[str, ...]) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--skill", choices=names, help="run one product's stages")
    scope.add_argument(
        "--repository",
        action="store_true",
        help="run only the repository contract (registry, links, public guides)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    registry = load_registry(ROOT / "products.toml")
    errors = validate_registry(ROOT, registry, registered_stage_names(registry))
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    parser = build_parser(registry.names)
    args = parser.parse_args(argv)
    selected = stages(ROOT, registry, skill=args.skill)
    if args.repository:
        selected = [stage for stage in selected if stage.name == "repository-contract"]
    return run_stages(selected)


if __name__ == "__main__":
    raise SystemExit(main())
