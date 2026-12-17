from __future__ import annotations

import os
import shutil
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.lib.product_contract import (  # noqa: E402
    ProductRelease,
    load_product_release,
    payload_sha256,
    validate_product,
)
from scripts.lib.product_registry import load_registry, PRODUCT_README_NAMES  # noqa: E402

REGISTRY = load_registry(ROOT / "products.toml")


class ProductReleaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = ROOT
        self.registry = REGISTRY

    def test_unregistered_skill_is_rejected(self) -> None:
        errors = validate_product(self.root / "skills" / "not-registered", self.registry)
        self.assertIn("unlisted skill is not accepted: not-registered", errors)

    def test_registered_names_come_only_from_products_toml(self) -> None:
        source = (ROOT / "scripts/lib/product_contract.py").read_text(encoding="utf-8")
        self.assertNotIn("PRODUCT_NAMES =", source)
        self.assertEqual(self.registry.names, tuple(product.name for product in self.registry.products))

    def test_each_product_owns_an_independent_release_manifest(self) -> None:
        for name in self.registry.names:
            raw = tomllib.loads((ROOT / "skills" / name / "release.toml").read_text(encoding="utf-8"))
            release = load_product_release(ROOT / "skills" / name)
            self.assertIsInstance(release, ProductRelease)
            self.assertEqual(release.name, name)
            self.assertEqual(release.version, raw["version"])
            self.assertEqual(release.tag, f"{name}-v{raw['version']}")
            self.assertEqual(validate_product(release.root, self.registry), [])

    def test_one_product_version_can_change_without_changing_neighbors(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "how-it-works"
            shutil.copytree(ROOT / "skills" / "how-it-works", root)
            manifest = root / "release.toml"
            original = manifest.read_text(encoding="utf-8")
            version = load_product_release(root).version
            mutated = original.replace(f'version = "{version}"', 'version = "3.0.4"', 1)
            self.assertNotEqual(mutated, original)
            manifest.write_text(mutated, encoding="utf-8")
            errors = validate_product(root, self.registry)
            self.assertIn(f"release.toml version 3.0.4 != SKILL.md version {version}", errors)

    def test_payload_hash_changes_with_bytes_but_is_stable_across_copies(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            original = ROOT / "skills" / "korean-writing-editor"
            copy = Path(directory) / "korean-writing-editor"
            shutil.copytree(original, copy)
            self.assertEqual(payload_sha256(original), payload_sha256(copy))
            before = payload_sha256(copy)
            skill_md = copy / "SKILL.md"
            skill_md.write_text(skill_md.read_text(encoding="utf-8") + "\n", encoding="utf-8")
            self.assertNotEqual(before, payload_sha256(copy))


class ProductReleaseRejectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tempdir = tempfile.TemporaryDirectory()
        self.workspace = Path(self._tempdir.name)

    def tearDown(self) -> None:
        self._tempdir.cleanup()

    def _copy(self, name: str) -> Path:
        destination = self.workspace / name
        shutil.copytree(ROOT / "skills" / name, destination)
        return destination

    def test_rejects_invalid_semver(self) -> None:
        root = self._copy("korean-writing-editor")
        manifest = root / "release.toml"
        original = manifest.read_text(encoding="utf-8")
        version = load_product_release(root).version
        mutated = original.replace(f'version = "{version}"', 'version = "2.0"', 1)
        self.assertNotEqual(mutated, original)
        manifest.write_text(mutated, encoding="utf-8")
        errors = "\n".join(validate_product(root, REGISTRY))
        self.assertIn("invalid SemVer: 2.0", errors)

    def test_rejects_mismatched_directory_name(self) -> None:
        root = self._copy("korean-writing-editor")
        manifest = root / "release.toml"
        manifest.write_text(
            manifest.read_text(encoding="utf-8").replace(
                'name = "korean-writing-editor"',
                'name = "other-skill"',
            ),
            encoding="utf-8",
        )
        errors = "\n".join(validate_product(root, REGISTRY))
        self.assertIn("directory/release.toml name mismatch", errors)

    def test_rejects_missing_changelog(self) -> None:
        root = self._copy("how-it-works")
        (root / "CHANGELOG.md").unlink()
        errors = "\n".join(validate_product(root, REGISTRY))
        self.assertIn("missing CHANGELOG.md", errors)

    def test_rejects_missing_korean_readme(self) -> None:
        root = self._copy("how-it-works")
        readme = root / "README.md"
        if readme.is_file():
            readme.unlink()
        errors = "\n".join(validate_product(root, REGISTRY))
        self.assertIn("missing README.md", errors)

    def test_rejects_missing_english_readme(self) -> None:
        root = self._copy("korean-writing-editor")
        english = PRODUCT_README_NAMES["en"]
        (root / english).unlink()
        errors = "\n".join(validate_product(root, REGISTRY))
        self.assertIn(f"missing {english}", errors)

    def test_english_first_product_requires_korean_copy_and_rejects_readme_en(self) -> None:
        root = self._copy("how-it-works")
        self.assertEqual(validate_product(root, REGISTRY), [])
        (root / "README.ko.md").unlink()
        errors = "\n".join(validate_product(root, REGISTRY))
        self.assertIn("missing README.ko.md", errors)
        shutil.rmtree(root)
        root = self._copy("how-it-works")
        (root / "README.fr.md").write_text("# How It Works\n", encoding="utf-8")
        errors = "\n".join(validate_product(root, REGISTRY))
        self.assertIn("unexpected top-level file: README.fr.md", errors)

    def test_rejects_missing_license(self) -> None:
        root = self._copy("korean-writing-editor")
        (root / "LICENSE.txt").unlink()
        errors = "\n".join(validate_product(root, REGISTRY))
        self.assertIn("missing Apache license", errors)

    @unittest.skipIf(
        os.name == "nt" or not hasattr(os, "mkfifo"),
        "symlink and FIFO fixtures require Unix",
    )
    def test_rejects_symlink_and_special_file(self) -> None:
        root = self._copy("how-it-works")
        (root / "link.md").symlink_to("SKILL.md")
        os.mkfifo(root / "pipe")
        errors = "\n".join(validate_product(root, REGISTRY))
        self.assertIn("symlink is not allowed: link.md", errors)
        self.assertIn("special file is not allowed: pipe", errors)

    def test_rejects_unsafe_relative_link(self) -> None:
        root = self._copy("korean-writing-editor")
        skill_md = root / "SKILL.md"
        skill_md.write_text(
            skill_md.read_text(encoding="utf-8") + "\n[escape](../LICENSE)\n",
            encoding="utf-8",
        )
        errors = "\n".join(validate_product(root, REGISTRY))
        self.assertIn("broken relative link", errors)

    def test_rejects_unexpected_top_level_file(self) -> None:
        root = self._copy("korean-writing-editor")
        (root / "notes.txt").write_text("not part of the product\n", encoding="utf-8")
        errors = "\n".join(validate_product(root, REGISTRY))
        self.assertIn("unexpected top-level file: notes.txt", errors)

    def test_rejects_test_material_anywhere_in_the_payload(self) -> None:
        for relative in ("references/test_contract.py", "references/cases.json"):
            with self.subTest(relative=relative):
                root = self._copy("kws-api-guide")
                (root / relative).write_text("{}\n", encoding="utf-8")
                self.assertIn(
                    f"payload test/eval/maintainer file: {relative}",
                    validate_product(root, REGISTRY),
                )
                shutil.rmtree(root)

    def test_rejects_directory_frontmatter_name_mismatch(self) -> None:
        root = self._copy("how-it-works")
        skill_md = root / "SKILL.md"
        skill_md.write_text(
            skill_md.read_text(encoding="utf-8").replace(
                "name: how-it-works\n",
                "name: other-skill\n",
                1,
            ),
            encoding="utf-8",
        )
        errors = "\n".join(validate_product(root, REGISTRY))
        self.assertIn("directory/frontmatter name mismatch", errors)

    def test_multi_host_product_rejects_non_portable_frontmatter(self) -> None:
        root = self._copy("how-it-works")
        skill_md = root / "SKILL.md"
        skill_md.write_text(
            skill_md.read_text(encoding="utf-8").replace(
                "license: Apache-2.0\n",
                'license: Apache-2.0\nargument-hint: "<topic>"\n',
                1,
            ),
            encoding="utf-8",
        )
        errors = "\n".join(validate_product(root, REGISTRY))
        self.assertIn("non-portable frontmatter field: argument-hint", errors)

    def test_single_host_product_allows_non_portable_frontmatter(self) -> None:
        root = self._copy("korean-writing-editor")
        skill_md = root / "SKILL.md"
        skill_md.write_text(
            skill_md.read_text(encoding="utf-8").replace(
                "license: Apache-2.0\n",
                'license: Apache-2.0\nargument-hint: "<text>"\n',
                1,
            ),
            encoding="utf-8",
        )
        self.assertEqual(validate_product(root, REGISTRY), [])

    def test_openai_yaml_is_required_invocation_policy(self) -> None:
        root = self._copy("how-it-works")
        (root / "agents" / "openai.yaml").unlink()
        errors = validate_product(root, REGISTRY)
        self.assertEqual(errors, ["missing agents/openai.yaml"])

    def test_openai_yaml_default_prompt_must_use_current_product_name(self) -> None:
        root = self._copy("how-it-works")
        (root / "agents" / "openai.yaml").write_text(
            'interface:\n'
            '  display_name: "How It Works"\n'
            '  short_description: "Use $how-it-works in presentation copy"\n'
            '  default_prompt: "Explain this mechanism."\n'
            "policy:\n"
            "  allow_implicit_invocation: true\n",
            encoding="utf-8",
        )
        errors = "\n".join(validate_product(root, REGISTRY))
        self.assertIn("default_prompt must mention the skill", errors)


    def test_explicit_openai_yaml_rejects_implicit_invocation(self) -> None:
        root = self._copy("how-it-works")
        path = root / "agents" / "openai.yaml"
        path.write_text(
            path.read_text(encoding="utf-8").replace(
                "allow_implicit_invocation: false",
                "allow_implicit_invocation: true",
                1,
            ),
            encoding="utf-8",
        )
        errors = "\n".join(validate_product(root, REGISTRY))
        self.assertIn("invocation policy must be explicit-only", errors)

    def test_openai_policy_must_sit_under_the_policy_section(self) -> None:
        policy = "policy:\n  allow_implicit_invocation: false\n"
        cases = {
            "misnamed section": "polices:\n  allow_implicit_invocation: false\n",
            "wrong section": "  allow_implicit_invocation: false\n",
            "top-level key": "allow_implicit_invocation: false\n",
            "wrong indentation": "policy:\n    allow_implicit_invocation: false\n",
            "missing": "",
            "commented out": "policy:\n  # allow_implicit_invocation: false\n",
            "overridden later": policy + policy.replace("false", "true"),
            "unclosed quote": policy.replace("false", '"false'),
            "escaped closing quote": policy + '  note: "broken\\"\n',
            "quoted text, not a boolean": policy.replace("false", '"false"'),
        }
        for name in REGISTRY.names:
            path = self._copy(name) / "agents" / "openai.yaml"
            original = path.read_text(encoding="utf-8")
            self.assertIn(policy, original)
            for case, replacement in cases.items():
                with self.subTest(name=name, case=case):
                    path.write_text(original.replace(policy, replacement), encoding="utf-8")
                    self.assertNotEqual(validate_product(path.parents[1], REGISTRY), [])
            path.write_text(original, encoding="utf-8")
            self.assertEqual(validate_product(path.parents[1], REGISTRY), [])

    def test_private_run_material_is_rejected_from_the_payload(self) -> None:
        root = self._copy("how-it-works")
        for relative in (
            "references/receipts/sample.json",
            "references/.evidence/run.txt",
            "references/generated-media/a.txt",
            "references/Raw/Receipts/sample.json",
        ):
            with self.subTest(relative=relative):
                (root / relative).parent.mkdir(parents=True)
                (root / relative).write_text("{}", encoding="utf-8")
                self.assertIn(
                    f"payload test/eval/maintainer file: {relative}", validate_product(root, REGISTRY)
                )

    def test_every_product_must_disable_model_invocation(self) -> None:
        for name in REGISTRY.names:
            with self.subTest(name=name):
                root = self._copy(name)
                skill_md = root / "SKILL.md"
                original = skill_md.read_text(encoding="utf-8")
                for replacement in (
                    "",
                    "disable-model-invocation: false\n",
                    'disable-model-invocation: "true\n',
                    "disable-model-invocation: true\ndisable-model-invocation: false\n",
                    'disable-model-invocation: true\n"disable-model-invocation": false\n',
                ):
                    mutated = original.replace(
                        "disable-model-invocation: true\n", replacement, 1
                    )
                    self.assertNotEqual(mutated, original)
                    skill_md.write_text(mutated, encoding="utf-8")
                    self.assertIn(
                        "Claude Code invocation policy must be explicit-only",
                        validate_product(root, REGISTRY),
                    )

    def test_dated_release_validation_is_opt_in(self) -> None:
        from scripts.lib.product_contract import require_dated_changelog

        # A version still under Unreleased has no dated heading, and
        # validate_product must still pass; dating it satisfies the release check.
        root = self._copy("how-it-works")
        version = load_product_release(root).version
        changelog = root / "CHANGELOG.md"
        dated = changelog.read_text(encoding="utf-8")
        heading = f"## {version} - "
        if heading not in dated:
            dated = dated.replace("## Unreleased", f"## Unreleased\n\n{heading}2026-10-24", 1)
        undated = dated.replace(heading, "## Previously ", 1)
        changelog.write_text(undated, encoding="utf-8")
        self.assertEqual(validate_product(root, REGISTRY), [])
        self.assertIn(
            f"CHANGELOG.md missing dated release heading for {version}",
            require_dated_changelog(root),
        )
        changelog.write_text(dated, encoding="utf-8")
        self.assertEqual(require_dated_changelog(root), [])
        self.assertEqual(validate_product(root, REGISTRY), [])


class PayloadEntryTests(unittest.TestCase):
    def test_payload_entries_normalize_synthetic_executable_and_data_files(self) -> None:
        from scripts.lib.product_contract import payload_entries

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "run.py").write_bytes(b"#!/usr/bin/env python3\n")
            (root / "README.md").write_text("# Sample\n", encoding="utf-8")
            entries = {entry["path"]: entry for entry in payload_entries(root)}
            self.assertEqual(entries["run.py"]["mode"], "0755")
            self.assertEqual(entries["README.md"]["mode"], "0644")

    def test_payload_entries_are_sorted_with_normalized_modes(self) -> None:
        from scripts.lib.product_contract import payload_entries

        entries = payload_entries(ROOT / "skills" / "korean-writing-editor")
        paths = [entry["path"] for entry in entries]
        self.assertEqual(paths, sorted(paths))
        self.assertEqual(paths, sorted(set(paths)))
        for entry in entries:
            self.assertEqual(set(entry), {"path", "mode", "size", "sha256"})
            self.assertIn(entry["mode"], {"0644", "0755"})
            self.assertIsInstance(entry["size"], int)
            self.assertGreaterEqual(entry["size"], 0)
            self.assertRegex(entry["sha256"], r"^[0-9a-f]{64}$")
        by_path = {entry["path"]: entry for entry in entries}
        self.assertEqual(by_path["SKILL.md"]["mode"], "0644")
        self.assertIn("release.toml", by_path)
        self.assertIn("CHANGELOG.md", by_path)


if __name__ == "__main__":
    unittest.main()
