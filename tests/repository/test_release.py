from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import release  # noqa: E402
from scripts.lib.product_contract import load_product_release  # noqa: E402
from scripts.lib.product_registry import load_registry  # noqa: E402


REGISTRY = load_registry(ROOT / "products.toml")
NAME = "how-it-works"
OTHER = "kws-api-guide"


class GitFixture(unittest.TestCase):
    """A throwaway repository that holds real payloads at known versions."""

    def setUp(self) -> None:
        self._tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tempdir.cleanup)
        self.root = Path(self._tempdir.name) / "repo"
        self.root.mkdir()
        self.git("init", "-q", "-b", "main")
        for name in (NAME, OTHER):
            shutil.copytree(ROOT / "skills" / name, self.root / "skills" / name)
        for relative in release.SHARED_RELEASE_PATHS:
            target = self.root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / relative, target)
        self.set_version("1.0.0")
        self.commit("base")

    def git(self, *arguments: str) -> str:
        # No user configuration, hooks, or signing may reach the fixture.
        environment = {
            key: value for key, value in os.environ.items() if not key.startswith("GIT_")
        }
        environment.update(
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_SYSTEM=os.devnull,
            GIT_AUTHOR_NAME="Fixture",
            GIT_AUTHOR_EMAIL="fixture@example.invalid",
            GIT_COMMITTER_NAME="Fixture",
            GIT_COMMITTER_EMAIL="fixture@example.invalid",
        )
        return subprocess.run(
            ["git", "-C", str(self.root), "-c", "gc.auto=0", "-c", "maintenance.auto=false", *arguments],
            check=True,
            capture_output=True,
            text=True,
            env=environment,
        ).stdout.strip()

    def commit(self, message: str) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)

    def tag(self, version: str, name: str = NAME) -> None:
        self.git("tag", "-a", f"{name}-v{version}", "-m", f"{name} {version}")

    def set_version(self, version: str, name: str = NAME) -> None:
        skill = self.root / "skills" / name
        current = load_product_release(skill).version
        for relative, pattern in (
            ("release.toml", 'version = "{}"'),
            ("SKILL.md", 'version: "{}"'),
        ):
            path = skill / relative
            text = path.read_text(encoding="utf-8")
            self.assertIn(pattern.format(current), text)
            path.write_text(
                text.replace(pattern.format(current), pattern.format(version), 1),
                encoding="utf-8",
            )

    def edit_payload(self, name: str = NAME) -> None:
        path = self.root / "skills" / name / "references" / "extra.md"
        path.write_text("# Extra\n", encoding="utf-8")

    def version_errors(self, name: str = NAME) -> list[str]:
        return release.check_version(self.root, name)[0]


class VersionCheckTests(GitFixture):
    def test_no_tag_is_reported_as_not_compared(self) -> None:
        self.edit_payload()
        errors, status = release.check_version(self.root, NAME)
        self.assertEqual(errors, [])
        self.assertIn("not compared", status)

    def test_unchanged_right_after_a_tag_passes(self) -> None:
        self.tag("1.0.0")
        errors, status = release.check_version(self.root, NAME)
        self.assertEqual(errors, [])
        self.assertIn("unchanged since how-it-works-v1.0.0", status)

    def test_changed_payload_without_a_new_version_fails(self) -> None:
        self.tag("1.0.0")
        self.edit_payload()
        self.assertIn("version did not advance", "\n".join(self.version_errors()))
        self.commit("change")
        self.assertIn("version did not advance", "\n".join(self.version_errors()))
        self.assertEqual(self.version_errors(OTHER), [])

    def test_changed_payload_with_a_new_version_passes_more_than_once(self) -> None:
        self.tag("1.0.0")
        self.set_version("1.0.1")
        self.commit("first change")
        self.assertEqual(self.version_errors(), [])
        self.edit_payload()
        self.commit("second change, same unreleased version")
        self.assertEqual(self.version_errors(), [])

    def test_lower_version_fails(self) -> None:
        self.tag("1.0.0")
        self.set_version("0.9.9")
        self.assertIn("is lower than released 1.0.0", "\n".join(self.version_errors()))

    def test_tag_on_another_branch_is_ignored(self) -> None:
        self.tag("1.0.0")
        self.git("checkout", "-q", "-b", "elsewhere")
        self.set_version("2.0.0")
        self.commit("major elsewhere")
        self.tag("2.0.0")
        self.git("checkout", "-q", "main")
        errors, status = release.check_version(self.root, NAME)
        self.assertEqual(errors, [])
        self.assertIn("how-it-works-v1.0.0", status)

    def test_versions_are_compared_as_numbers(self) -> None:
        self.set_version("1.9.0")
        self.commit("1.9.0")
        self.tag("1.9.0")
        self.set_version("1.10.0")
        self.commit("1.10.0")
        self.tag("1.10.0")
        self.edit_payload()
        self.assertIn("how-it-works-v1.10.0", "\n".join(self.version_errors()))

    def test_executable_bit_does_not_look_like_a_change(self) -> None:
        tool = self.root / "skills" / NAME / "references" / "tool"
        tool.write_text("no shebang\n", encoding="utf-8")
        tool.chmod(0o755)
        self.commit("executable")
        self.tag("1.0.0")
        self.assertIn("unchanged", release.check_version(self.root, NAME)[1])

    def test_unreadable_repository_fails_closed(self) -> None:
        shutil.rmtree(self.root / ".git")
        self.assertNotEqual(self.version_errors(), [])


class ReleaseCheckTests(GitFixture):
    def date_changelog(self, version: str) -> None:
        path = self.root / "skills" / NAME / "CHANGELOG.md"
        text = path.read_text(encoding="utf-8")
        text = re.sub(rf"(?m)^## {re.escape(version)} - .*\n", "", text)
        path.write_text(
            text.replace("## Unreleased\n", f"## Unreleased\n\n## {version} - 2026-12-17\n", 1),
            encoding="utf-8",
        )

    def errors(self) -> str:
        return "\n".join(release.check_release(self.root, NAME, REGISTRY))

    def test_ready_product_passes_and_fails_again_once_tagged(self) -> None:
        self.set_version("7.0.0")
        self.date_changelog("7.0.0")
        self.commit("release 7.0.0")
        self.assertEqual(self.errors(), "")
        self.tag("7.0.0")
        self.assertIn("tag already exists: how-it-works-v7.0.0", self.errors())

    def test_requires_a_dated_changelog_heading(self) -> None:
        self.set_version("7.0.0")
        self.commit("undated")
        self.assertIn("CHANGELOG.md missing dated release heading for 7.0.0", self.errors())

    def test_requires_a_clean_tree(self) -> None:
        self.set_version("7.0.0")
        self.date_changelog("7.0.0")
        self.commit("release 7.0.0")
        self.edit_payload()
        self.assertIn("working tree is not clean", self.errors())

    def test_a_tag_on_another_branch_still_blocks_the_same_name(self) -> None:
        self.set_version("7.0.0")
        self.date_changelog("7.0.0")
        self.commit("release 7.0.0")
        self.git("checkout", "-q", "-b", "elsewhere")
        self.commit("elsewhere")
        self.tag("7.0.0")
        self.git("checkout", "-q", "main")
        self.assertIn("tag already exists", self.errors())


class CommandLineTests(unittest.TestCase):
    def test_check_versions_prints_one_status_per_product(self) -> None:
        completed = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "release.py"), "check-versions"],
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(len(completed.stdout.splitlines()), len(REGISTRY.names))

    def test_shared_release_paths_exist(self) -> None:
        for relative in release.SHARED_RELEASE_PATHS:
            self.assertTrue((ROOT / relative).is_file(), relative)


if __name__ == "__main__":
    unittest.main()
