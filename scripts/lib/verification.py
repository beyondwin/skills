from __future__ import annotations

import dataclasses
import pathlib
import subprocess
import sys
from collections.abc import Iterable, Sequence

from scripts.lib.product_registry import ProductRegistry, contract_stage_name


ROOT = pathlib.Path(__file__).resolve().parents[2]
_SHARED_PRODUCT_STAGES = frozenset(
    {"product-contract", "version-check", "python-compile"}
)


@dataclasses.dataclass(frozen=True)
class Stage:
    name: str
    argv: tuple[str, ...]
    cwd: pathlib.Path = ROOT


def _python(*arguments: str) -> tuple[str, ...]:
    return (sys.executable, *arguments)


def _posix(*parts: str) -> str:
    return pathlib.PurePosixPath(*parts).as_posix()


def _compile_paths(root: pathlib.Path) -> tuple[str, ...]:
    paths = ["scripts", "tests"]
    skills_root = root / "skills"
    if skills_root.is_dir():
        for skill in sorted(path for path in skills_root.iterdir() if path.is_dir()):
            scripts_dir = skill / "scripts"
            if scripts_dir.is_dir():
                paths.append(_posix("skills", skill.name, "scripts"))
    return tuple(paths)


def _stage_map(
    root: pathlib.Path, registry: ProductRegistry, skill: str | None = None
) -> dict[str, Stage]:
    root = pathlib.Path(root)
    product_option = () if skill is None else ("--product", skill)
    return {
        "repository-contract": Stage(
            "repository-contract",
            _python("-m", "unittest", "discover", "-s", _posix("tests", "repository"), "-p", "test_*.py"),
            cwd=root,
        ),
        "korean-offline": Stage(
            "korean-offline",
            _python(
                _posix("tests", "products", "korean-writing-editor", "offline", "run.py"),
                "--scope",
                "full",
            ),
            cwd=root,
        ),
        "python-compile": Stage(
            "python-compile",
            _python("-m", "compileall", "-q", *_compile_paths(root)),
            cwd=root,
        ),
        "product-contract": Stage(
            "product-contract",
            _python("-m", "unittest", "tests.repository.test_release_contract"),
            cwd=root,
        ),
        "version-check": Stage(
            "version-check",
            _python(_posix("scripts", "release.py"), "check-versions", *product_option),
            cwd=root,
        ),
        **{
            contract_stage_name(product.name): Stage(
                contract_stage_name(product.name),
                _python("-m", "unittest", "discover", "-s", product.test_path.as_posix(), "-p", "test_*.py"),
                cwd=root,
            )
            for product in registry.products
        },
    }


def registered_stage_names(registry: ProductRegistry) -> frozenset[str]:
    return frozenset(_stage_map(ROOT, registry))


def _full_stage_names(registry: ProductRegistry) -> tuple[str, ...]:
    names: list[str] = ["repository-contract", "version-check"]
    seen = {"repository-contract", *_SHARED_PRODUCT_STAGES}
    for product in registry.products:
        for stage in product.verify_stages:
            if stage in seen:
                continue
            names.append(stage)
            seen.add(stage)
    names.append("python-compile")
    return tuple(names)


def stages(
    root: pathlib.Path,
    registry: ProductRegistry,
    skill: str | None = None,
) -> Sequence[Stage]:
    names: tuple[str, ...]
    if skill is not None:
        try:
            names = registry.require(skill).verify_stages
        except KeyError as exc:
            raise ValueError(f"unknown skill: {skill}") from exc
    else:
        names = _full_stage_names(registry)
    stage_map = _stage_map(root, registry, skill)
    return tuple(stage_map[name] for name in names)


def run_stage(stage: Stage) -> int:
    print(f"==> {stage.name}: {' '.join(stage.argv)}", flush=True)
    return subprocess.run(stage.argv, cwd=stage.cwd, check=False).returncode


def run_stages(stage_list: Iterable[Stage]) -> int:
    selected = tuple(stage_list)
    if not selected:
        print("FAILED: no verification stages selected", file=sys.stderr, flush=True)
        return 1
    for stage in selected:
        code = run_stage(stage)
        if code != 0:
            print(f"FAILED stage: {stage.name}", file=sys.stderr, flush=True)
            return code
    return 0
