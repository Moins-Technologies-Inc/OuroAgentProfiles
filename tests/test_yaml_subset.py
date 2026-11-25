"""Strict YAML subset parser rejection unit tests (F-02, F-03, F-10, F-11)."""

from __future__ import annotations

import unittest
from pathlib import Path

from tests.fixture_helper import (
    ValidateProfilesTestBase,
    add_valid_profile,
    make_base_repo,
    valid_distribution_yaml,
    write_bytes,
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

    def test_yaml_rejects_bom(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        write_bytes(pdir / "config.yaml", b"\xef\xbb\xbfmodel:\n  provider: x\n")
        self.assert_has_code(
            "YAML_BOM_FORBIDDEN",
            root,
            expected_path_substr="profiles/builder/config.yaml",
            expected_line=1,
        )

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

    def test_yaml_rejects_merge_key(self) -> None:
        root = self._with_bad_config("<<: value\n")
        self.assert_has_code(
            "YAML_ANCHOR_ALIAS",
            root,
            expected_path_substr="profiles/builder/config.yaml",
            expected_line=1,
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

    def test_yaml_rejects_doc_end_marker(self) -> None:
        root = self._with_bad_config("model:\n  provider: x\n...\n")
        self.assert_has_code(
            "YAML_MULTI_DOC",
            root,
            expected_path_substr="profiles/builder/config.yaml",
            expected_line=3,
        )

    def test_yaml_rejects_flow_mapping(self) -> None:
        root = self._with_bad_config("model: {provider: x}\n")
        self.assert_has_code(
            "YAML_UNSUPPORTED_FLOW",
            root,
            expected_path_substr="profiles/builder/config.yaml",
            expected_line=1,
        )

    def test_yaml_rejects_flow_key(self) -> None:
        root = self._with_bad_config("{a: 1}: x\n")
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

    def test_yaml_rejects_flow_seq_mapping_pair(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(
            root / "examples" / "routes.yaml",
            "delegation:\n  backends:\n    profile_routes:\n      profiles: [name: security-reviewer]\n",
        )
        self.assert_has_code(
            "YAML_UNSUPPORTED_FLOW",
            root,
            expected_path_substr="examples/routes.yaml",
            expected_line=4,
        )

    def test_yaml_rejects_flow_trailing_comma(self) -> None:
        root = self._with_bad_config("skills:\n  external_dirs: [a, ]\n")
        self.assert_has_code(
            "YAML_SYNTAX_ERROR",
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

    def test_yaml_rejects_tab_in_comment(self) -> None:
        root = self._with_bad_config("model: x # comment\twith tab\n")
        self.assert_has_code(
            "YAML_TAB_INDENT",
            root,
            expected_path_substr="profiles/builder/config.yaml",
            expected_line=1,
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

    def test_yaml_rejects_unquoted_gt_and_pipe_indicators(self) -> None:
        for bad_line in ("hermes_requires: >=0.22.5", "description: >not a block", "description: |not a block"):
            with self.subTest(bad_line=bad_line):
                root = self.make_temp_dir()
                make_base_repo(root)
                pdir = add_valid_profile(root, "builder")
                text = valid_distribution_yaml("builder")
                if bad_line.startswith("hermes_requires:"):
                    text = text.replace('hermes_requires: ">=0.22.5"', bad_line)
                else:
                    text = text.replace('description: "Profile for builder"', bad_line)
                write_text(pdir / "distribution.yaml", text)
                self.assert_has_code(
                    "YAML_UNQUOTED_SPECIAL",
                    root,
                    expected_path_substr="profiles/builder/distribution.yaml",
                )

    def test_yaml_rejects_plain_scalar_colon_space_and_trailing_colon(self) -> None:
        for val in ("foo: bar", "foo:"):
            with self.subTest(val=val):
                root = self._with_bad_config(f"note: {val}\n")
                self.assert_has_code(
                    "YAML_UNQUOTED_SPECIAL",
                    root,
                    expected_path_substr="profiles/builder/config.yaml",
                    expected_line=1,
                )

    def test_yaml_rejects_yaml11_booleans_and_cased_nulls(self) -> None:
        words = (
            "True", "False", "TRUE", "FALSE", "Null", "NULL",
            "yes", "Yes", "YES", "no", "No", "NO",
            "on", "On", "ON", "off", "Off", "OFF",
            "y", "Y", "n", "N",
        )
        for word in words:
            with self.subTest(word=word):
                root = self._with_bad_config(f"flag: {word}\n")
                self.assert_has_code(
                    "YAML_UNQUOTED_SPECIAL",
                    root,
                    expected_path_substr="profiles/builder/config.yaml",
                    expected_line=1,
                )

    def test_yaml_rejects_special_numeric_tokens(self) -> None:
        tokens = ("0x10", "0o10", "0b10", "1e5", ".inf", "-.inf", ".nan", "+1", "010", "1_000")
        for tok in tokens:
            with self.subTest(tok=tok):
                root = self._with_bad_config(f"num: {tok}\n")
                self.assert_has_code(
                    "YAML_UNQUOTED_SPECIAL",
                    root,
                    expected_path_substr="profiles/builder/config.yaml",
                    expected_line=1,
                )

    def test_yaml_rejects_inline_nested_sequence(self) -> None:
        root = self._with_bad_config("items:\n  - - a\n")
        self.assert_has_code(
            "YAML_NESTED_SEQUENCE",
            root,
            expected_path_substr="profiles/builder/config.yaml",
            expected_line=2,
        )

    def test_yaml_rejects_block_nested_sequence(self) -> None:
        root = self._with_bad_config("items:\n  -\n    - a\n")
        self.assert_has_code(
            "YAML_NESTED_SEQUENCE",
            root,
            expected_path_substr="profiles/builder/config.yaml",
            expected_line=3,
        )

    def test_yaml_rejects_formfeed_and_unicode_line_separators(self) -> None:
        for ch in ("\x0c", "\x0b", "\x85", "\u2028", "\u2029"):
            with self.subTest(ch=repr(ch)):
                root = self._with_bad_config(f"agent:\n  note: ok{ch}  system_prompt: hidden\n")
                self.assert_has_code(
                    "YAML_CONTROL_CHAR",
                    root,
                    expected_path_substr="profiles/builder/config.yaml",
                    expected_line=2,
                )

    def test_yaml_rejects_directive(self) -> None:
        root = self._with_bad_config("%YAML 1.2\nmodel: x\n")
        self.assert_has_code(
            "YAML_SYNTAX_ERROR",
            root,
            expected_path_substr="profiles/builder/config.yaml",
            expected_line=1,
        )

    def test_yaml_rejects_complex_key(self) -> None:
        root = self._with_bad_config("? key\n")
        self.assert_has_code(
            "YAML_SYNTAX_ERROR",
            root,
            expected_path_substr="profiles/builder/config.yaml",
            expected_line=1,
        )

    def test_yaml_rejects_invalid_escape(self) -> None:
        root = self._with_bad_config('a: "\\q"\n')
        self.assert_has_code(
            "YAML_SYNTAX_ERROR",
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
