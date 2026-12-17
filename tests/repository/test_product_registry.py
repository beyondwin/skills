from __future__ import annotations

import dataclasses
import pathlib
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.lib.documentation import (  # noqa: E402
    active_markdown_paths,
)
from scripts.lib.product_registry import (  # noqa: E402
    load_registry,
    normalize_repo_path,
    PRODUCT_README_NAMES,
    validate_registry,
)
from scripts.lib.verification import registered_stage_names, run_stages, stages  # noqa: E402
from tests.repository.test_public_docs import CODEX_PRODUCTS  # noqa: E402


def _product(
    name: str = "sample-product",
    *,
    extra: str = "",
    omit: frozenset[str] = frozenset(),
    **fields: str,
) -> str:
    values = {
        "name": f'"{name}"',
        "display_name": '"Sample Product"',
        "skill_path": f'"skills/{name}"',
        "test_path": f'"tests/{name}"',
        "maintainer_docs": f'"docs/maintainers/{name}"',
        "supported_hosts": '["codex"]',
        "owned_paths": (
            "[\n"
            f'  "skills/{name}/",\n'
            f'  "tests/{name}/",\n'
            f'  "docs/maintainers/{name}/",\n'
            "]"
        ),
        "verify_stages": '["product-contract"]',
    }
    values.update(fields)
    lines = ["[[products]]"]
    for key in (
        "name",
        "display_name",
        "skill_path",
        "test_path",
        "maintainer_docs",
        "supported_hosts",
        "owned_paths",
        "verify_stages",
    ):
        if key in omit:
            continue
        lines.append(f"{key} = {values[key]}")
    if extra:
        lines.append(extra)
    return "\n".join(lines) + "\n"


def _registry(*products: str, schema_version: int = 1) -> str:
    return f"schema_version = {schema_version}\n\n" + "\n".join(products)


class RegistryParsingTests(unittest.TestCase):
    def test_repository_registry_preserves_product_order(self) -> None:
        raw = tomllib.loads((ROOT / "products.toml").read_text(encoding="utf-8"))
        registry = load_registry(ROOT / "products.toml")
        self.assertEqual(registry.names, tuple(item["name"] for item in raw["products"]))

    def test_explanation_product_has_measured_supported_hosts(self) -> None:
        product = load_registry(ROOT / "products.toml").require("how-it-works")
        self.assertEqual(product.display_name, "How It Works")
        self.assertEqual(product.supported_hosts, ("codex", "claude-code"))

    def test_registry_contains_no_version_or_command_fields(self) -> None:
        raw = tomllib.loads((ROOT / "products.toml").read_text(encoding="utf-8"))
        for product in raw["products"]:
            self.assertNotIn("version", product)
            self.assertNotIn("tag_prefix", product)
            self.assertNotIn("command", product)

    def test_windows_paths_are_normalized(self) -> None:
        self.assertEqual(
            normalize_repo_path(r"tests\\products\\how-it-works\\cases.json"),
            "tests/products/how-it-works/cases.json",
        )

    def test_leading_dot_github_path_is_preserved(self) -> None:
        self.assertEqual(
            normalize_repo_path(".github/workflows/verify.yml"),
            ".github/workflows/verify.yml",
        )
        self.assertEqual(normalize_repo_path("./scripts/lib/documentation.py"), "scripts/lib/documentation.py")

    def test_require_returns_the_named_product(self) -> None:
        product = load_registry(ROOT / "products.toml").require("how-it-works")
        self.assertEqual(product.name, "how-it-works")
        self.assertEqual(product.display_name, "How It Works")
        self.assertEqual(product.skill_path, pathlib.PurePosixPath("skills/how-it-works"))
        self.assertEqual(product.test_path, pathlib.PurePosixPath("tests/products/how-it-works"))
        self.assertEqual(
            product.maintainer_docs,
            pathlib.PurePosixPath("docs/maintainers/products/how-it-works"),
        )
        self.assertEqual(product.supported_hosts, ("codex", "claude-code"))
        self.assertEqual(
            product.owned_paths,
            (
                pathlib.PurePosixPath("skills/how-it-works"),
                pathlib.PurePosixPath("tests/products/how-it-works"),
                pathlib.PurePosixPath("docs/maintainers/products/how-it-works"),
            ),
        )
        self.assertEqual(
            product.verify_stages,
            ("product-contract", "version-check", "how-it-works-contract", "python-compile"),
        )

    def test_registry_types_are_frozen(self) -> None:
        registry = load_registry(ROOT / "products.toml")
        with self.assertRaises(dataclasses.FrozenInstanceError):
            registry.schema_version = 2  # type: ignore[misc]
        with self.assertRaises(dataclasses.FrozenInstanceError):
            registry.products[0].name = "renamed"  # type: ignore[misc]

    def test_rejects_top_level_and_required_list_gaps(self) -> None:
        valid = _registry(_product())
        invalid = [
            valid.replace("schema_version = 1", "schema_version = true", 1),
            "unexpected = 1\n" + valid,
        ]
        for field in ("supported_hosts", "owned_paths", "verify_stages"):
            invalid.append(_registry(_product(**{field: "[]"})))
        for field, value in (
            ("supported_hosts", '["codex", "codex"]'),
            ("verify_stages", '["product-contract", "product-contract"]'),
            ("supported_hosts", '[" "]'),
            ("verify_stages", '[""]'),
        ):
            invalid.append(_registry(_product(**{field: value})))
        for source in invalid:
            with self.subTest(source=source), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "products.toml"
                path.write_text(source, encoding="utf-8")
                with self.assertRaises(ValueError):
                    load_registry(path)


class RegistryRejectionTests(unittest.TestCase):
    def _reject(self, contents: str, fragment: str) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "products.toml"
            path.write_text(contents, encoding="utf-8")
            with self.assertRaises(ValueError) as raised:
                load_registry(path)
            self.assertIn(fragment, str(raised.exception))

    def test_readme_primary_language_is_an_unknown_field(self) -> None:
        self._reject(
            _registry(_product(extra='readme_primary_language = "en"')),
            "extra field readme_primary_language",
        )

    def test_retired_host_values_are_rejected(self) -> None:
        for host in ("grok", "cursor"):
            with self.subTest(host=host):
                self._reject(
                    _registry(_product(supported_hosts=f'["{host}"]')),
                    f"unknown host {host}",
                )

    def test_malformed_registry_is_rejected(self) -> None:
        cases = (
            (
                "duplicate product name",
                _registry(
                    _product("sample-product"),
                    _product("sample-product", display_name='"Copy"'),
                ),
                "duplicate product name",
            ),
            (
                "duplicate skill_path",
                _registry(
                    _product("sample-product"),
                    _product(
                        "other-product",
                        skill_path='"skills/sample-product"',
                    ),
                ),
                "duplicate skill_path",
            ),
            (
                "duplicate owned paths",
                _registry(
                    _product("sample-product"),
                    _product(
                        "other-product",
                        owned_paths=(
                            "[\n"
                            '  "skills/other-product/",\n'
                            '  "tests/sample-product/",\n'
                            '  "docs/maintainers/other-product/",\n'
                            "]"
                        ),
                    ),
                ),
                "duplicate owned path",
            ),
            (
                "unknown hosts",
                _registry(_product(supported_hosts='["codex", "warp"]')),
                "unknown host",
            ),
            (
                "worker CLI binary as host",
                _registry(_product(supported_hosts='["codex", "agent"]')),
                "unknown host agent",
            ),
            (
                "absolute paths",
                _registry(
                    _product(skill_path='"/tmp/skills/sample-product"'),
                ),
                "path must be repository-relative",
            ),
            (
                "parent traversal",
                _registry(
                    _product(skill_path='"skills/../secrets/sample-product"'),
                ),
                "path must be repository-relative",
            ),
            (
                "wrong types",
                _registry(_product(supported_hosts='"codex"')),
                "supported_hosts",
            ),
            (
                "non-string list items",
                _registry(_product(supported_hosts='["codex", 1]')),
                "supported_hosts",
            ),
            (
                "extra keys",
                _registry(_product(extra='version = "1.0.0"')),
                "version",
            ),
            (
                "missing keys",
                _registry(_product(omit=frozenset({"display_name"}))),
                "display_name",
            ),
            (
                "non-schema-1",
                _registry(_product(), schema_version=2),
                "schema_version",
            ),
            (
                "malformed product name",
                _registry(_product("Sample_Product")),
                "name",
            ),
            (
                "owned path without trailing slash",
                _registry(
                    _product(
                        owned_paths=(
                            "[\n"
                            '  "skills/sample-product",\n'
                            '  "tests/sample-product/",\n'
                            '  "docs/maintainers/sample-product/",\n'
                            "]"
                        )
                    )
                ),
                "owned_paths",
            ),
        )
        for label, contents, fragment in cases:
            with self.subTest(label=label):
                self._reject(contents, fragment)

    def test_rejection_messages_name_the_field_and_product(self) -> None:
        self._reject(
            _registry(_product(extra='command = "true"')),
            "sample-product",
        )
        self._reject(
            _registry(_product(extra='command = "true"')),
            "command",
        )
        self._reject(
            _registry(_product(supported_hosts='["warp"]')),
            "sample-product",
        )


class RegistryValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = load_registry(ROOT / "products.toml")

    def test_registry_exactly_covers_product_directories(self) -> None:
        registry = load_registry(ROOT / "products.toml")
        self.assertEqual(
            {path.name for path in (ROOT / "skills").iterdir() if path.is_dir()},
            set(registry.names),
        )
        self.assertEqual(
            {path.name for path in (ROOT / "tests/products").iterdir() if path.is_dir()},
            set(registry.names),
        )
        self.assertEqual(
            {path.name for path in (ROOT / "docs/maintainers/products").iterdir() if path.is_dir()},
            set(registry.names),
        )

    def test_each_product_has_four_maintainer_guides(self) -> None:
        expected = {"contract.md", "testing.md", "compatibility.md", "release.md"}
        for product in self.registry.products:
            actual = {path.name for path in (ROOT / product.maintainer_docs).glob("*.md")}
            self.assertEqual(actual, expected, product.name)

    def test_current_registry_has_no_validation_errors(self) -> None:
        registry = load_registry(ROOT / "products.toml")
        self.assertEqual(
            validate_registry(ROOT, registry, registered_stage_names(registry)),
            [],
        )

    def test_unknown_registry_stage_fails_validation(self) -> None:
        broken = dataclasses.replace(
            self.registry,
            products=(dataclasses.replace(self.registry.products[0], verify_stages=("missing-stage",)),) + self.registry.products[1:],
        )
        self.assertIn("unknown verification stage: missing-stage", validate_registry(ROOT, broken, registered_stage_names(broken)))

    def test_a_new_product_needs_only_its_own_files_and_a_registry_entry(self) -> None:
        name = "demo-product"
        entry = _product(
            name,
            test_path=f'"tests/products/{name}"',
            maintainer_docs=f'"docs/maintainers/products/{name}"',
            verify_stages=f'["product-contract", "version-check", "{name}-contract", "python-compile"]',
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for relative, text in {
                "products.toml": _registry(entry),
                f"skills/{name}/SKILL.md": f"---\nname: {name}\n---\n",
                f"skills/{name}/release.toml": f'name = "{name}"\n',
                f"docs/maintainers/products/{name}/contract.md": "# Contract\n",
                f"tests/products/{name}/test_contract.py": (
                    "import pathlib, unittest\n"
                    "class T(unittest.TestCase):\n"
                    "    def test_ran(self):\n"
                    "        pathlib.Path('ran').touch()\n"
                ),
            }.items():
                (root / relative).parent.mkdir(parents=True, exist_ok=True)
                (root / relative).write_text(text, encoding="utf-8")
            registry = load_registry(root / "products.toml")
            self.assertEqual(
                validate_registry(root, registry, registered_stage_names(registry)), []
            )
            selected = [
                stage for stage in stages(root, registry, skill=name)
                if stage.name == f"{name}-contract"
            ]
            self.assertEqual(run_stages(selected), 0)
            self.assertTrue((root / "ran").is_file())

    def test_a_product_missing_a_required_stage_fails_validation(self) -> None:
        for product in self.registry.products:
            for stage in (
                "product-contract", "version-check", "python-compile", f"{product.name}-contract"
            ):
                with self.subTest(product=product.name, stage=stage):
                    without = dataclasses.replace(
                        product,
                        verify_stages=tuple(s for s in product.verify_stages if s != stage),
                    )
                    broken = dataclasses.replace(
                        self.registry,
                        products=tuple(
                            without if item.name == product.name else item
                            for item in self.registry.products
                        ),
                    )
                    self.assertIn(
                        f"product {product.name}: verify_stages must include {stage}",
                        validate_registry(ROOT, broken, registered_stage_names(broken)),
                    )

    def test_validate_registry_reports_missing_directories(self) -> None:
        registry = load_registry(ROOT / "products.toml")
        with tempfile.TemporaryDirectory() as directory:
            errors = validate_registry(
                Path(directory),
                registry,
                registered_stage_names(registry),
            )
        joined = "\n".join(errors)
        self.assertTrue(errors)
        self.assertIn("korean-writing-editor", joined)
        self.assertIn("missing", joined)


class RegistryDocumentationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = load_registry(ROOT / "products.toml")

    def test_active_markdown_paths_include_registered_product_docs(self) -> None:
        paths = {path.relative_to(ROOT).as_posix() for path in active_markdown_paths(ROOT)}
        for product in self.registry.products:
            for filename in PRODUCT_README_NAMES.values():
                self.assertIn(f"{product.skill_path.as_posix()}/{filename}", paths)
            for filename in ("contract.md", "testing.md", "compatibility.md", "release.md"):
                self.assertIn(f"{product.maintainer_docs.as_posix()}/{filename}", paths, product.name)

    def test_active_markdown_paths_exclude_historical_records(self) -> None:
        extras = [
            path.relative_to(ROOT).as_posix()
            for path in active_markdown_paths(ROOT)
            if path.relative_to(ROOT).as_posix().startswith("docs/research/")
            and path != ROOT / "docs/research/README.md"
        ]
        self.assertEqual(extras, [])

    def test_korean_and_english_docs_share_registry_install_and_host_facts(self) -> None:
        github_root = "https://github.com/beyondwin/skills/tree/main"
        for product in self.registry.products:
            install = f"{github_root}/{product.skill_path.as_posix()}"
            maintainer = product.maintainer_docs.as_posix()
            for filename in PRODUCT_README_NAMES.values():
                text = (ROOT / product.skill_path / filename).read_text(encoding="utf-8")
                self.assertIn(product.name, text, filename)
                self.assertIn(install, text, filename)
                self.assertIn(maintainer, text, filename)
                for host in product.supported_hosts:
                    self.assertIn(host, text.lower(), f"{product.name}/{filename}")
        shared_guides = (
            "installation.md",
            "compatibility.md",
            "safety-and-privacy.md",
            "verification.md",
        )
        codex_products = tuple(self.registry.require(name) for name in CODEX_PRODUCTS)
        how_it_works = self.registry.require("how-it-works")
        for language in ("ko", "en"):
            for guide in shared_guides:
                text = (ROOT / "docs" / "users" / language / guide).read_text(
                    encoding="utf-8"
                )
                label = f"{language}/{guide}"
                for product in self.registry.products:
                    self.assertIn(product.name, text, label)
                    readme = PRODUCT_README_NAMES[language]
                    self.assertIn(f"{product.skill_path.as_posix()}/{readme}", text, label)
            codex_text = (ROOT / "docs" / "users" / language / "install-codex.md").read_text(
                encoding="utf-8"
            )
            for product in codex_products:
                label = f"{language}/install-codex.md"
                self.assertIn(product.name, codex_text, label)
                readme = PRODUCT_README_NAMES[language]
                self.assertIn(f"{product.skill_path.as_posix()}/{readme}", codex_text, label)
            local_text = (ROOT / "docs" / "users" / language / "install-local.md").read_text(
                encoding="utf-8"
            )
            local_label = f"{language}/install-local.md"
            self.assertIn(how_it_works.name, local_text, local_label)
            self.assertIn(
                f"{how_it_works.skill_path.as_posix()}/"
                f"{PRODUCT_README_NAMES[language]}",
                local_text,
                local_label,
            )
