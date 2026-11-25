"""Unit tests for scripts/validate-profiles.py (stdlib unittest only)."""

from __future__ import annotations

import os
import re
import tempfile
import unittest
from pathlib import Path

from tests.fixture_helper import (
    BASE_SOUL_TEXT,
    PLAN_GITIGNORE_LINES,
    VALIDATOR_SCRIPT,
    add_valid_profile,
    make_base_repo,
    run_validator,
    valid_distribution_yaml,
    write_bytes,
    write_text,
)

FINDING_LINE_RE = re.compile(r"^[^:\s][^:]*:\d+: [A-Z0-9_]+: .+$")


class ValidateProfilesTestBase(unittest.TestCase):
    """Base class providing isolated temp repos and assertion helpers."""

    def make_temp_dir(self) -> Path:
        tmp = tempfile.TemporaryDirectory(prefix="ouro-validate-test-")
        self.addCleanup(tmp.cleanup)
        return Path(tmp.name)

    def run_cli(
        self,
        root: Path,
        extra_args: list[str] | None = None,
    ) -> tuple[int, str, str]:
        self.assertTrue(
            VALIDATOR_SCRIPT.is_file(),
            f"validator script does not exist yet: {VALIDATOR_SCRIPT}",
        )
        proc = run_validator(root, extra_args)
        return proc.returncode, proc.stdout, proc.stderr

    def assert_has_code(
        self,
        code: str,
        root: Path,
        extra_args: list[str] | None = None,
        *,
        expected_path_substr: str | None = None,
        expected_line: int | None = None,
    ) -> list[str]:
        rc, out, err = self.run_cli(root, extra_args)
        self.assertEqual(rc, 1, f"expected exit 1, got {rc}\nstdout:\n{out}\nstderr:\n{err}")
        lines = [line for line in out.splitlines() if line.strip()]
        matches = [line for line in lines if f": {code}: " in line]
        self.assertTrue(
            matches,
            f"expected finding code {code} in output:\n{out}\nstderr:\n{err}",
        )
        for m in matches:
            self.assertRegex(m, FINDING_LINE_RE)
        if expected_path_substr is not None:
            self.assertTrue(
                any(expected_path_substr in m for m in matches),
                f"expected path {expected_path_substr!r} in {matches}",
            )
        if expected_line is not None:
            self.assertTrue(
                any(f":{expected_line}: {code}: " in m for m in matches),
                f"expected line {expected_line} for {code} in {matches}",
            )
        return matches


class TestValidFixturesAndCli(ValidateProfilesTestBase):
    """Happy-path validation, zero profiles, --require-profiles, and CLI errors."""

    def test_valid_fixture_passes(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        add_valid_profile(root, "builder")
        add_valid_profile(root, "reviewer")
        rc, out, err = self.run_cli(root)
        self.assertEqual(rc, 0, f"stdout:\n{out}\nstderr:\n{err}")
        self.assertIn("2 profiles checked", out)

    def test_valid_security_reviewer_persona_only_passes(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        add_valid_profile(root, "security-reviewer", persona_only=True)
        rc, out, err = self.run_cli(root)
        self.assertEqual(rc, 0, f"stdout:\n{out}\nstderr:\n{err}")
        self.assertIn("1 profile checked", out)

    def test_zero_profiles_passes_and_reports_count(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        rc, out, err = self.run_cli(root)
        self.assertEqual(rc, 0, f"stdout:\n{out}\nstderr:\n{err}")
        self.assertIn("0 profiles checked", out)

    def test_require_profiles_fails_when_missing(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        add_valid_profile(root, "builder")
        self.assert_has_code(
            "PROFILE_MISSING",
            root,
            ["--require-profiles", "builder", "reviewer"],
            expected_path_substr="profiles/reviewer",
        )

    def test_require_profiles_passes_when_present(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        add_valid_profile(root, "builder")
        add_valid_profile(root, "reviewer")
        rc, out, err = self.run_cli(root, ["--require-profiles", "builder,reviewer"])
        self.assertEqual(rc, 0, f"stdout:\n{out}\nstderr:\n{err}")
        self.assertIn("2 profiles checked", out)

    def test_invalid_root_exits_2(self) -> None:
        root = self.make_temp_dir() / "nonexistent"
        rc, _out, err = self.run_cli(root)
        self.assertEqual(rc, 2)
        self.assertTrue(err.strip())

    def test_output_format_exact(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        (pdir / "SOUL.md").unlink()
        rc, out, _err = self.run_cli(root)
        self.assertEqual(rc, 1)
        lines = [line for line in out.splitlines() if line.strip()]
        self.assertGreaterEqual(len(lines), 2)
        self.assertRegex(lines[0], FINDING_LINE_RE)
        self.assertIn("1 profile checked", lines[-1])


class TestBaseAndRequiredFiles(ValidateProfilesTestBase):
    """Base SOUL.md presence and per-profile required/forbidden files."""

    def test_base_soul_missing(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root, include_base=False)
        self.assert_has_code(
            "BASE_SOUL_MISSING",
            root,
            expected_path_substr="base/SOUL.base.md",
        )

    def test_base_soul_empty(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(root / "base" / "SOUL.base.md", "")
        self.assert_has_code(
            "BASE_SOUL_EMPTY",
            root,
            expected_path_substr="base/SOUL.base.md",
        )

    def test_missing_distribution_yaml(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        (pdir / "distribution.yaml").unlink()
        self.assert_has_code(
            "REQUIRED_FILE_MISSING",
            root,
            expected_path_substr="profiles/builder/distribution.yaml",
        )

    def test_missing_soul_md(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        (pdir / "SOUL.md").unlink()
        self.assert_has_code(
            "REQUIRED_FILE_MISSING",
            root,
            expected_path_substr="profiles/builder/SOUL.md",
        )

    def test_missing_config_yaml(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        (pdir / "config.yaml").unlink()
        self.assert_has_code(
            "REQUIRED_FILE_MISSING",
            root,
            expected_path_substr="profiles/builder/config.yaml",
        )

    def test_missing_profile_gitignore(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        (pdir / ".gitignore").unlink()
        self.assert_has_code(
            "REQUIRED_FILE_MISSING",
            root,
            expected_path_substr="profiles/builder/.gitignore",
        )

    def test_mcp_json_forbidden(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        write_text(pdir / "mcp.json", "{}\n")
        self.assert_has_code(
            "MCP_JSON_FORBIDDEN",
            root,
            expected_path_substr="profiles/builder/mcp.json",
        )

    def test_skills_dir_forbidden(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        write_text(pdir / "skills" / "demo" / "SKILL.md", "# Demo\n")
        self.assert_has_code(
            "SKILLS_DIR_FORBIDDEN",
            root,
            expected_path_substr="profiles/builder/skills",
        )


class TestDistributionManifest(ValidateProfilesTestBase):
    """Schema validation of distribution.yaml fields."""

    def test_distribution_name_missing(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        text = "\n".join(
            line for line in valid_distribution_yaml("builder").splitlines()
            if not line.startswith("name:")
        ) + "\n"
        write_text(pdir / "distribution.yaml", text)
        self.assert_has_code("DIST_NAME_MISSING", root)

    def test_distribution_name_mismatch(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        write_text(pdir / "distribution.yaml", valid_distribution_yaml("reviewer"))
        self.assert_has_code("DIST_NAME_MISMATCH", root, expected_line=1)

    def test_distribution_version_missing(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        text = "\n".join(
            line for line in valid_distribution_yaml("builder").splitlines()
            if not line.startswith("version:")
        ) + "\n"
        write_text(pdir / "distribution.yaml", text)
        self.assert_has_code("DIST_VERSION_MISSING", root)

    def test_distribution_version_invalid(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        write_text(
            pdir / "distribution.yaml",
            valid_distribution_yaml("builder", version="v0.1"),
        )
        self.assert_has_code("DIST_VERSION_INVALID", root, expected_line=2)

    def test_distribution_description_missing(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        text = "\n".join(
            line for line in valid_distribution_yaml("builder").splitlines()
            if not line.startswith("description:")
        ) + "\n"
        write_text(pdir / "distribution.yaml", text)
        self.assert_has_code("DIST_DESCRIPTION_MISSING", root)

    def test_distribution_hermes_requires_missing(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        text = "\n".join(
            line for line in valid_distribution_yaml("builder").splitlines()
            if not line.startswith("hermes_requires:")
        ) + "\n"
        write_text(pdir / "distribution.yaml", text)
        self.assert_has_code("DIST_HERMES_REQUIRES_MISSING", root)

    def test_distribution_hermes_requires_wrong_value(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        bad = valid_distribution_yaml("builder").replace(">=0.22.5", ">=0.20.0")
        write_text(pdir / "distribution.yaml", bad)
        self.assert_has_code("DIST_HERMES_REQUIRES_INVALID", root, expected_line=4)

    def test_distribution_owned_missing(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        write_text(
            pdir / "distribution.yaml",
            'name: builder\nversion: "0.1.0"\ndescription: "x"\nhermes_requires: ">=0.22.5"\n',
        )
        self.assert_has_code("DIST_OWNED_MISSING", root)

    def test_distribution_owned_extra_item(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        bad = valid_distribution_yaml("builder") + "  - skills\n"
        write_text(pdir / "distribution.yaml", bad)
        self.assert_has_code("DIST_OWNED_INVALID", root)

    def test_distribution_owned_missing_item(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        bad = valid_distribution_yaml("builder").replace("  - distribution.yaml\n", "")
        write_text(pdir / "distribution.yaml", bad)
        self.assert_has_code("DIST_OWNED_INVALID", root)

    def test_distribution_owned_duplicate_item(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        bad = valid_distribution_yaml("builder") + "  - SOUL.md\n"
        write_text(pdir / "distribution.yaml", bad)
        self.assert_has_code("DIST_OWNED_INVALID", root)


class TestSoulAndConfigRules(ValidateProfilesTestBase):
    """SOUL.md byte-prefix check, forbidden config keys, and security-reviewer rules."""

    def test_soul_differs_from_base_by_one_byte(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        altered = bytearray(BASE_SOUL_TEXT.encode("utf-8"))
        altered[0] = ord("s")  # 'S' -> 's', one byte different
        write_bytes(pdir / "SOUL.md", bytes(altered) + b"\n## Role: builder\n")
        self.assert_has_code(
            "SOUL_BASE_PREFIX_MISMATCH",
            root,
            expected_path_substr="profiles/builder/SOUL.md",
        )

    def test_config_system_prompt_forbidden(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        write_text(
            pdir / "config.yaml",
            'agent:\n  system_prompt: "do not inject"\n',
        )
        self.assert_has_code(
            "CONFIG_SYSTEM_PROMPT_FORBIDDEN",
            root,
            expected_path_substr="profiles/builder/config.yaml",
            expected_line=2,
        )

    def test_config_disabled_toolsets_forbidden(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "reviewer")
        write_text(
            pdir / "config.yaml",
            "agent:\n  disabled_toolsets: [terminal]\n",
        )
        self.assert_has_code(
            "CONFIG_DISABLED_TOOLSETS_FORBIDDEN",
            root,
            expected_path_substr="profiles/reviewer/config.yaml",
            expected_line=2,
        )

    def test_security_reviewer_model_route_forbidden(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        add_valid_profile(root, "security-reviewer", persona_only=False)
        self.assert_has_code(
            "SECURITY_REVIEWER_ROUTING_CONFIG",
            root,
            expected_path_substr="profiles/security-reviewer/config.yaml",
        )

    def test_security_reviewer_providers_forbidden(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "security-reviewer", persona_only=True)
        write_text(
            pdir / "config.yaml",
            "fallback_providers:\n  - anthropic\n",
        )
        self.assert_has_code(
            "SECURITY_REVIEWER_ROUTING_CONFIG",
            root,
            expected_path_substr="profiles/security-reviewer/config.yaml",
        )

    def test_security_reviewer_in_profile_routes_allowlist_yaml(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(
            root / "examples" / "parent-config.yaml",
            (
                "delegation:\n"
                "  backend: profile_routes\n"
                "  backends:\n"
                "    profile_routes:\n"
                "      profiles:\n"
                "        - name: reviewer\n"
                "          description: standards\n"
                "        - name: security-reviewer\n"
                "          description: adversarial\n"
            ),
        )
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_ROUTE_ALLOWLIST",
            root,
            expected_path_substr="examples/parent-config.yaml",
        )

    def test_security_reviewer_in_profile_routes_allowlist_json(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(
            root / "examples" / "routes.json",
            '{"delegation": {"backends": {"profile_routes": {"profiles": ["builder", "security-reviewer"]}}}}\n',
        )
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_ROUTE_ALLOWLIST",
            root,
            expected_path_substr="examples/routes.json",
        )

    def test_security_reviewer_in_default_install_list_yaml(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(
            root / "examples" / "install.yaml",
            "default_install_profiles:\n  - builder\n  - security-reviewer\n",
        )
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_INSTALL_LIST",
            root,
            expected_path_substr="examples/install.yaml",
        )

    def test_security_reviewer_in_install_script(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(
            root / "scripts" / "install-profiles.sh",
            "#!/bin/sh\nfor p in builder reviewer security-reviewer; do\n  hermes profile install \"$p\" -y\ndone\n",
        )
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_INSTALL_LIST",
            root,
            expected_path_substr="scripts/install-profiles.sh",
        )


class TestTreeGitignorePrivacyAndLimits(ValidateProfilesTestBase):
    """Symlinks, 800-line cap, .gitignore coverage, and privacy patterns."""

    def test_symlink_file_forbidden(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        os.symlink(root / "base" / "SOUL.base.md", pdir / "linked.md")
        self.assert_has_code(
            "SYMLINK_FORBIDDEN",
            root,
            expected_path_substr="profiles/builder/linked.md",
        )

    def test_symlink_dir_forbidden(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        target = root / "docs"
        os.symlink(target, root / "docs-link")
        self.assert_has_code(
            "SYMLINK_FORBIDDEN",
            root,
            expected_path_substr="docs-link",
        )

    def test_broken_symlink_forbidden(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        os.symlink(root / "does-not-exist", root / "broken-link")
        self.assert_has_code(
            "SYMLINK_FORBIDDEN",
            root,
            expected_path_substr="broken-link",
        )

    def test_file_over_800_lines_fails(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(root / "docs" / "long.md", "line\n" * 801)
        self.assert_has_code(
            "FILE_TOO_LONG",
            root,
            expected_path_substr="docs/long.md",
        )

    def test_file_at_800_lines_passes(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(root / "docs" / "exact.md", "line\n" * 800)
        rc, out, err = self.run_cli(root)
        self.assertEqual(rc, 0, f"stdout:\n{out}\nstderr:\n{err}")

    def test_profile_gitignore_missing_entry(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        trimmed = [e for e in PLAN_GITIGNORE_LINES if e != "auth.json"]
        write_text(pdir / ".gitignore", "\n".join(trimmed) + "\n")
        self.assert_has_code(
            "GITIGNORE_ENTRY_MISSING",
            root,
            expected_path_substr="profiles/builder/.gitignore",
        )

    def test_profile_gitignore_env_glob_covers_env_example(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        replaced = [".env.*" if e == ".env.EXAMPLE" else e for e in PLAN_GITIGNORE_LINES]
        write_text(pdir / ".gitignore", "\n".join(replaced) + "\n")
        rc, out, err = self.run_cli(root)
        self.assertEqual(rc, 0, f"stdout:\n{out}\nstderr:\n{err}")

    def test_profile_gitignore_cron_negation_order(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        reordered = [e for e in PLAN_GITIGNORE_LINES if e not in ("cron/*", "!cron/jobs.json")]
        reordered.extend(["!cron/jobs.json", "cron/*"])
        write_text(pdir / ".gitignore", "\n".join(reordered) + "\n")
        self.assert_has_code(
            "GITIGNORE_NEGATION_ORDER",
            root,
            expected_path_substr="profiles/builder/.gitignore",
        )

    def test_privacy_home_path_in_docs(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        sample = "/" + "home" + "/example/file\n"
        write_text(root / "docs" / "wiki" / "leak.md", "ok\n" + sample)
        self.assert_has_code(
            "PRIVACY_PATTERN",
            root,
            expected_path_substr="docs/wiki/leak.md",
            expected_line=2,
        )

    def test_privacy_192_168_in_profile(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        ip = ".".join(("192", "168", "1", "20"))
        write_text(pdir / "SOUL.md", BASE_SOUL_TEXT + f"\nHost {ip}\n")
        self.assert_has_code(
            "PRIVACY_PATTERN",
            root,
            expected_path_substr="profiles/builder/SOUL.md",
        )

    def test_privacy_10_dot_in_base(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        ip = ".".join(("10", "42", "0", "9"))
        write_text(root / "base" / "SOUL.base.md", f"Endpoint {ip}\n")
        self.assert_has_code(
            "PRIVACY_PATTERN",
            root,
            expected_path_substr="base/SOUL.base.md",
            expected_line=1,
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
