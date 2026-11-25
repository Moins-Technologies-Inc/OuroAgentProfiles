"""Strict YAML subset allow-list grammar unit tests (A2-02, A2-06)."""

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
    """Positive allow-list grammar tests and strict rejection checks with file:line."""

    def _with_bad_config(self, content: str) -> Path:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        write_text(pdir / "config.yaml", content)
        return root

    def test_yaml_allows_block_list_of_mappings_exact_indent(self) -> None:
        root = self._with_bad_config(
            "items:\n"
            "  - name: builder\n"
            '    description: "TDD code writer"\n'
            "  - name: reviewer\n"
            "    description: standards\n"
        )
        rc, out, err = self.run_cli(root)
        self.assertEqual(rc, 0, f"stdout:\n{out}\nstderr:\n{err}")

    def test_yaml_rejects_bad_indent_in_block_list_of_mappings(self) -> None:
        root = self._with_bad_config(
            "items:\n"
            "  - name: builder\n"
            "     description: wrong\n"
        )
        self.assert_has_code(
            "YAML_SYNTAX_ERROR",
            root,
            expected_path_substr="profiles/builder/config.yaml",
            expected_line=3,
        )

    def test_yaml_rejects_empty_sequence_item(self) -> None:
        root = self._with_bad_config("items:\n  -\n")
        self.assert_has_code(
            "YAML_SYNTAX_ERROR",
            root,
            expected_path_substr="profiles/builder/config.yaml",
            expected_line=2,
        )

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

    def test_yaml_rejects_quoted_keys(self) -> None:
        for line in ('"agent": 1\n', "'agent': 1\n"):
            with self.subTest(line=line):
                root = self._with_bad_config(line)
                self.assert_has_code(
                    "YAML_INVALID_KEY",
                    root,
                    expected_path_substr="profiles/builder/config.yaml",
                    expected_line=1,
                )

    def test_yaml_rejects_invalid_unquoted_keys(self) -> None:
        bad_keys = (
            ">bad: 1",
            "@bad: 1",
            "true: 1",
            "yes: 1",
            "null: 1",
            "123: a",
            "a}b: 1",
            "a.b: 1",
            "-bad: 1",
            "foo bar: 1",
        )
        for line in bad_keys:
            with self.subTest(line=line):
                root = self._with_bad_config(line + "\n")
                self.assert_has_code(
                    "YAML_INVALID_KEY",
                    root,
                    expected_path_substr="profiles/builder/config.yaml",
                    expected_line=1,
                )

    def test_yaml_rejects_empty_value_without_nested_block(self) -> None:
        for content in ("model:\n", "model:\nother: ok\n"):
            with self.subTest(content=content):
                root = self._with_bad_config(content)
                self.assert_has_code(
                    "YAML_EMPTY_VALUE",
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

    def test_yaml_rejects_literal_tab_inside_quotes(self) -> None:
        for line in ('note: foo "a\tb"\n', 'note: "a\tb"\n'):
            with self.subTest(line=repr(line)):
                root = self._with_bad_config(line)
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

    def test_yaml_rejects_unquoted_indicators(self) -> None:
        for val in ("@foo", "`foo", "?foo", "%foo", ",foo", ":foo", "- foo"):
            with self.subTest(val=val):
                root = self._with_bad_config(f"note: {val}\n")
                self.assert_has_code(
                    "YAML_UNQUOTED_SPECIAL",
                    root,
                    expected_path_substr="profiles/builder/config.yaml",
                    expected_line=1,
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
            "True", "False", "TRUE", "FALSE", "Null", "NULL", "null", "~",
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
        tokens = (
            "0x10", "-0x10", "+0x10", "0o10", "-0o10", "0b10", "-0b10",
            "1e5", ".inf", "-.inf", ".nan", "+1", "-1", "010", "1_000",
            "1.", "1.0_0", "1_000.5", "0.75",
        )
        for tok in tokens:
            with self.subTest(tok=tok):
                root = self._with_bad_config(f"num: {tok}\n")
                self.assert_has_code(
                    "YAML_UNQUOTED_SPECIAL",
                    root,
                    expected_path_substr="profiles/builder/config.yaml",
                    expected_line=1,
                )

    def test_yaml_rejects_dates_sexagesimal_spaces_and_urls_unquoted(self) -> None:
        vals = (
            "2026-11-25",
            "2026-11-25T12:00:00Z",
            "1:30",
            "Profile for builder",
            "trailing.",
            "http://127.0.0.1:8080/v1",
            "${OUROHUB_DIR}/skills",
        )
        for val in vals:
            with self.subTest(val=val):
                root = self._with_bad_config(f"val: {val}\n")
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

    def test_yaml_rejects_formfeed_bare_cr_and_unicode_line_separators(self) -> None:
        for ch in ("\x0c", "\x0b", "\x85", "\u2028", "\u2029", "\r"):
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

    def test_yaml_rejects_invalid_and_disallowed_double_quote_escapes(self) -> None:
        for esc in (r"\q", r"\n", r"\t", r"\r", r"\/"):
            with self.subTest(esc=esc):
                root = self._with_bad_config(f'a: "{esc}"\n')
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
