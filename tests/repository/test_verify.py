from __future__ import annotations

import contextlib
import dataclasses
import importlib.util
import inspect
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from unittest import mock


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.lib.product_registry import load_registry  # noqa: E402
from scripts.lib.verification import (  # noqa: E402
    Stage,
    run_stage,
    run_stages,
    stages,
)

VERIFY_PATH = ROOT / "scripts" / "verify.py"
FULL_STAGE_NAMES = (
    "repository-contract",
    "version-check",
    "korean-writing-editor-contract",
    "korean-offline",
    "how-it-works-contract",
    "kws-api-guide-contract",
    "kws-book-writer-contract",
    "python-compile",
)

def load_verify() -> ModuleType:
    name = "scripts.verify"
    existing = sys.modules.get(name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(name, VERIFY_PATH)
    if spec is None or spec.loader is None:
        raise FileNotFoundError(VERIFY_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class VerifyModuleTests(unittest.TestCase):
    def test_verify_module_exists(self) -> None:
        self.assertTrue(VERIFY_PATH.is_file(), "scripts.verify does not exist")

    def test_repository_clis_explain_the_python_requirement_before_importing_tools(self) -> None:
        for name in ("verify.py", "release.py", "changed_targets.py"):
            with self.subTest(script=name):
                completed = subprocess.run(
                    [sys.executable, "-c",
                     "import runpy, sys; sys.version_info = (3, 9, 0); "
                     "runpy.run_path(sys.argv[1], run_name='__main__')",
                     str(ROOT / "scripts" / name)],
                    capture_output=True, text=True, check=False,
                )
                self.assertNotEqual(completed.returncode, 0)
                self.assertIn("Python 3.11 or newer", completed.stderr)
                self.assertNotIn("Traceback", completed.stderr)


class VerifyStageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = load_registry(ROOT / "products.toml")

    def _load(self) -> ModuleType:
        self.assertTrue(VERIFY_PATH.is_file(), "scripts.verify does not exist")
        return load_verify()

    def _selected(self, *, skill: str | None = None):
        return stages(ROOT, self.registry, skill=skill)

    def test_product_stage_order_comes_from_registry(self) -> None:
        product = self.registry.require("how-it-works")
        selected = stages(ROOT, self.registry, skill="how-it-works")
        self.assertEqual(tuple(stage.name for stage in selected), product.verify_stages)

    def test_product_stage_order_follows_replaced_registry_entry(self) -> None:
        product = dataclasses.replace(
            self.registry.require("how-it-works"),
            verify_stages=("python-compile", "how-it-works-contract"),
        )
        replaced = dataclasses.replace(
            self.registry,
            products=tuple(
                product if item.name == "how-it-works" else item
                for item in self.registry.products
            ),
        )
        selected = stages(ROOT, replaced, skill="how-it-works")
        self.assertEqual(tuple(stage.name for stage in selected), product.verify_stages)

    def test_full_run_contains_all_provider_free_gates(self) -> None:
        names = [stage.name for stage in self._selected()]
        self.assertEqual(names, list(FULL_STAGE_NAMES))

    def test_stages_take_no_profile_argument(self) -> None:
        self.assertEqual(
            tuple(inspect.signature(stages).parameters),
            ("root", "registry", "skill"),
        )

    def test_contract_discovery_runs_first(self) -> None:
        selected = self._selected()
        self.assertTrue(selected)
        self.assertEqual(selected[0].name, "repository-contract")
        argv = selected[0].argv
        self.assertEqual(argv[0], sys.executable)
        self.assertEqual(argv[1:4], ("-m", "unittest", "discover"))
        self.assertIn("tests/repository", argv)

    def test_every_stage_uses_sys_executable_and_list_argv(self) -> None:
        for stage in self._selected():
            self.assertIsInstance(stage.argv, tuple)
            self.assertTrue(stage.argv, stage.name)
            self.assertEqual(stage.argv[0], sys.executable)
            self.assertEqual(stage.cwd, ROOT)
            joined = " ".join(stage.argv)
            self.assertNotIn("&&", joined)
            self.assertNotIn("|", joined)
            self.assertNotIn(";", joined)

    def test_korean_offline_runs_full_scope_evaluator(self) -> None:
        stage = self._stage("korean-offline")
        self.assertEqual(stage.argv[0], sys.executable)
        self.assertTrue(stage.argv[1].replace("\\", "/").endswith(
            "tests/products/korean-writing-editor/offline/run.py"
        ))
        self.assertIn("--scope", stage.argv)
        self.assertIn("full", stage.argv)


    def test_python_compile_covers_scripts_skill_scripts_and_tests(self) -> None:
        stage = self._stage("python-compile")
        self.assertEqual(stage.argv[1:3], ("-m", "compileall"))
        paths = [part.replace("\\", "/") for part in stage.argv[3:]]
        self.assertTrue(any(part == "scripts" or part.endswith("/scripts") for part in paths))
        self.assertIn("tests", paths)
        expected_scripts = {
            (product.skill_path / "scripts").as_posix()
            for product in self.registry.products
            if (ROOT / product.skill_path / "scripts").is_dir()
        }
        self.assertEqual({part for part in paths if part.startswith("skills/")}, expected_scripts)
        self.assertFalse(any("*" in part for part in stage.argv))

    def test_run_stage_returns_subprocess_exit_code(self) -> None:
        ok = Stage(
            "repository-contract",
            (sys.executable, "-c", "raise SystemExit(0)"),
            cwd=ROOT,
        )
        failed = Stage(
            "korean-offline",
            (sys.executable, "-c", "raise SystemExit(5)"),
            cwd=ROOT,
        )
        self.assertEqual(run_stage(ok), 0)
        self.assertEqual(run_stage(failed), 5)

    def test_empty_stage_plan_is_rejected(self) -> None:
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            with mock.patch("scripts.lib.verification.run_stage") as run:
                self.assertNotEqual(run_stages(iter(())), 0)
        run.assert_not_called()
        self.assertIn("no verification stages selected", stderr.getvalue())

    def test_fail_fast_stops_and_names_the_failed_stage(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            marker = Path(tmp) / "later-stage-ran"
            stage_list = (
                Stage(
                    "repository-contract",
                    (sys.executable, "-c", "raise SystemExit(0)"),
                    cwd=ROOT,
                ),
                Stage(
                    "korean-offline",
                    (sys.executable, "-c", "raise SystemExit(3)"),
                    cwd=ROOT,
                ),
                Stage(
                    "python-compile",
                    (
                        sys.executable,
                        "-c",
                        "from pathlib import Path; Path(r'%s').write_text('ran', encoding='utf-8')"
                        % marker,
                    ),
                    cwd=ROOT,
                ),
            )
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                code = run_stages(stage_list)
            self.assertEqual(code, 3)
            self.assertIn("korean-offline", stderr.getvalue())
            self.assertFalse(marker.exists())

    def test_how_it_works_selection_runs_only_shared_and_how_it_works_gates(self) -> None:
        names = [stage.name for stage in self._selected(skill="how-it-works")]
        self.assertEqual(names, ["product-contract", "version-check", "how-it-works-contract", "python-compile"])


    def test_korean_selection_runs_only_shared_and_korean_gates(self) -> None:
        names = [
            stage.name
            for stage in self._selected(skill="korean-writing-editor")
        ]
        self.assertEqual(
            names,
            [
                "product-contract",
                "version-check",
                "korean-writing-editor-contract",
                "korean-offline",
                "python-compile",
            ],
        )


    def test_product_contract_runs_release_contract_module(self) -> None:
        stage = self._stage("product-contract", skill="how-it-works")
        self.assertEqual(stage.argv[0], sys.executable)
        self.assertEqual(
            stage.argv[1:4],
            ("-m", "unittest", "tests.repository.test_release_contract"),
        )

    def test_repository_flag_runs_only_the_repository_contract(self) -> None:
        verify = self._load()
        with mock.patch.object(verify, "run_stages", return_value=0) as run:
            self.assertEqual(verify.main(["--repository"]), 0)
        self.assertEqual([stage.name for stage in run.call_args.args[0]], ["repository-contract"])
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            verify.main(["--repository", "--skill", "how-it-works"])

    def test_version_check_covers_the_selected_product_or_all(self) -> None:
        self.assertEqual(
            self._stage("version-check").argv[1:], ("scripts/release.py", "check-versions")
        )
        self.assertEqual(
            self._stage("version-check", skill="how-it-works").argv[1:],
            ("scripts/release.py", "check-versions", "--product", "how-it-works"),
        )

    def test_full_run_covers_public_docs_through_repository_discovery(self) -> None:
        stage = self._stage("repository-contract")
        self.assertEqual(stage.argv[0], sys.executable)
        self.assertEqual(stage.argv[1:4], ("-m", "unittest", "discover"))
        self.assertIn("tests/repository", stage.argv)
        self.assertEqual(stage.argv[stage.argv.index("-p") + 1], "test_*.py")

    def test_korean_contract_runs_every_korean_unit_test(self) -> None:
        stage = self._stage("korean-writing-editor-contract", skill="korean-writing-editor")
        self.assertEqual(stage.argv[1:4], ("-m", "unittest", "discover"))
        self.assertIn("tests/products/korean-writing-editor", stage.argv)
        self.assertIn("test_*.py", stage.argv)

    def test_how_it_works_contract_runs_how_it_works_module(self) -> None:
        stage = self._stage("how-it-works-contract", skill="how-it-works")
        self.assertEqual(stage.argv[1:4], ("-m", "unittest", "discover"))
        self.assertIn("tests/products/how-it-works", stage.argv)
        self.assertEqual(stage.argv[stage.argv.index("-p") + 1], "test_*.py")


    def test_selected_stages_use_sys_executable_and_tuple_argv(self) -> None:
        selections = (*self.registry.names, None)
        for skill in selections:
            for stage in self._selected(skill=skill):
                self.assertIsInstance(stage.argv, tuple)
                self.assertTrue(stage.argv, stage.name)
                self.assertEqual(stage.argv[0], sys.executable)
                self.assertEqual(stage.cwd, ROOT)
                joined = " ".join(stage.argv)
                self.assertNotIn("&&", joined)
                self.assertNotIn("|", joined)
                self.assertNotIn(";", joined)

    def test_cli_rejects_unknown_skill(self) -> None:
        verify = self._load()
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            with self.assertRaises(SystemExit) as raised:
                verify.main(["--skill", "not-a-skill"])
        self.assertNotEqual(raised.exception.code, 0)

    def test_cli_defaults_to_full_run(self) -> None:
        verify = self._load()
        recorded: list[str | None] = []
        original = verify.stages

        def fake_stages(root, registry, skill: str | None = None):
            recorded.append(skill)
            return (
                Stage("test", (sys.executable, "-c", "raise SystemExit(0)"), cwd=ROOT),
            )

        verify.stages = fake_stages  # type: ignore[method-assign]
        try:
            self.assertEqual(verify.main([]), 0)
        finally:
            verify.stages = original  # type: ignore[method-assign]
        self.assertEqual(recorded, [None])

    def test_cli_passes_skill_selector(self) -> None:
        verify = self._load()
        recorded: list[str | None] = []
        original = verify.stages

        def fake_stages(root, registry, skill: str | None = None):
            recorded.append(skill)
            return (
                Stage("test", (sys.executable, "-c", "raise SystemExit(0)"), cwd=ROOT),
            )

        verify.stages = fake_stages  # type: ignore[method-assign]
        try:
            self.assertEqual(verify.main(["--skill", "how-it-works"]), 0)
        finally:
            verify.stages = original  # type: ignore[method-assign]
        self.assertEqual(recorded, ["how-it-works"])

    def _stage(self, name: str, *, skill: str | None = None):
        for stage in self._selected(skill=skill):
            if stage.name == name:
                return stage
        self.fail(f"selection {skill or 'full'!r} is missing stage {name!r}")


if __name__ == "__main__":
    unittest.main()
