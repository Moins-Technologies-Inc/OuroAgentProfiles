"""Strict YAML subset parser rejection unit tests."""

from __future__ import annotations

import unittest
from pathlib import Path

from tests.fixture_helper import (
    ValidateProfilesTestBase,
    add_valid_profile,
    make_base_repo,
    write_text,
)


class TestStrictYamlParserRejections(ValidateProfilesTestBase):
    """Strict YAML subset rejects unsupported constructs with file and line."""

    def _with_bad_config(self, content: str) -> Path:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        write_text(pdir / "config.yaml", content)
        return root

    def test_yaml_rejects_anchor(self) -> None:
        root = self._with_bad_config("defaults: &base\n  provider: x\n")
        self.assert_has_code(
            "YAML_ANCHOR_ALIAS",
            root,
            expected_path_substr="profiles/builder/config.yaml",
            expected_line=1,
        )

    def test_yaml_rejects_alias(self) -> None:
        root = self._with_bad_config("model:\n  provider: *base\n")
        self.assert_has_code(
            "YAML_ANCHOR_ALIAS",
            root,
            expected_path_substr="profiles/builder/config.yaml",
            expected_line=2,
        )

    def test_yaml_rejects_tag(self) -> None:
        root = self._with_bad_config("model:\n  provider: !!str foo\n")
        self.assert_has_code(
            "YAML_TAG_FORBIDDEN",
            root,
            expected_path_substr="profiles/builder/config.yaml",
            expected_line=2,
        )

    def test_yaml_rejects_multi_doc(self) -> None:
        root = self._with_bad_config("---\nmodel:\n  provider: x\n---\nother: y\n")
        self.assert_has_code(
            "YAML_MULTI_DOC",
            root,
            expected_path_substr="profiles/builder/config.yaml",
            expected_line=1,
        )

    def test_yaml_rejects_flow_mapping(self) -> None:
        root = self._with_bad_config("model: {provider: x}\n")
        self.assert_has_code(
            "YAML_UNSUPPORTED_FLOW",
            root,
            expected_path_substr="profiles/builder/config.yaml",
            expected_line=1,
        )

    def test_yaml_rejects_nested_flow_sequence(self) -> None:
        root = self._with_bad_config("skills:\n  external_dirs: [[a, b]]\n")
        self.assert_has_code(
            "YAML_UNSUPPORTED_FLOW",
            root,
            expected_path_substr="profiles/builder/config.yaml",
            expected_line=2,
        )

    def test_yaml_rejects_tabs(self) -> None:
        root = self._with_bad_config("model:\n\tprovider: x\n")
        self.assert_has_code(
            "YAML_TAB_INDENT",
            root,
            expected_path_substr="profiles/builder/config.yaml",
            expected_line=2,
        )

    def test_yaml_rejects_duplicate_key(self) -> None:
        root = self._with_bad_config("model:\n  provider: a\n  provider: b\n")
        self.assert_has_code(
            "YAML_DUPLICATE_KEY",
            root,
            expected_path_substr="profiles/builder/config.yaml",
            expected_line=3,
        )

    def test_yaml_rejects_block_scalar(self) -> None:
        root = self._with_bad_config("notes: |\n  line one\n")
        self.assert_has_code(
            "YAML_UNSUPPORTED_BLOCK_SCALAR",
            root,
            expected_path_substr="profiles/builder/config.yaml",
            expected_line=1,
        )

    def test_yaml_rejects_unclosed_quote(self) -> None:
        root = self._with_bad_config('model:\n  provider: "unclosed\n')
        self.assert_has_code(
            "YAML_SYNTAX_ERROR",
            root,
            expected_path_substr="profiles/builder/config.yaml",
            expected_line=2,
        )


if __name__ == "__main__":
    unittest.main()
