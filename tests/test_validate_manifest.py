"""Manifest, SOUL.md, and config.yaml rule tests for scripts/validate-profiles.py."""

from __future__ import annotations

import unittest

from tests.fixture_helper import (
    BASE_SOUL_TEXT,
    ValidateProfilesTestBase,
    add_valid_profile,
    make_base_repo,
    valid_distribution_yaml,
    write_bytes,
    write_text,
)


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

    def test_realistic_profile_passes_strict_grammar(self) -> None:
        """Positive fixture from fix-2 brief: realistic config.yaml and distribution.yaml."""
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        write_text(
            pdir / "distribution.yaml",
            (
                "# Profile distribution manifest\n"
                "name: builder\n"
                'version: "0.1.0"\n'
                'description: "TDD code writer profile"\n'
                'hermes_requires: ">=0.22.5"\n'
                "env_requires:\n"
                "  - OUROHUB_DIR\n"
                "distribution_owned:\n"
                "  - SOUL.md\n"
                "  - config.yaml\n"
                "  - distribution.yaml\n"
            ),
        )
        write_text(
            pdir / "config.yaml",
            (
                "# Realistic profile configuration\n"
                "model:\n"
                '  route: "Antigravity-Tools/gemini-4-neon-high"  # quoted slash route\n'
                '  base_url: "http://127.0.0.1:8080/v1"\n'
                "  max_tokens: 4096\n"
                "  retries: 0\n"
                "  stream: true\n"
                "  debug: false\n"
                "delegation:\n"
                "  backends:\n"
                "    default:\n"
                "      enabled: true\n"
                "      max_children: 4\n"
                "tags: []\n"
                "notes:\n"
                '  - "first: quoted item"\n'
                "  - 'owner''s rule'\n"
                '  - "backslash \\\\ and quote \\""\n'
                "skills:\n"
                "  external_dirs:\n"
                '    - "${OUROHUB_DIR}/skills"\n'
            ),
        )
        rc, out, err = self.run_cli(root)
        self.assertEqual(rc, 0, f"stdout:\n{out}\nstderr:\n{err}")
        self.assertIn("1 profile checked, 0 findings", out)

    def test_distribution_invalid_root_list(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        write_text(pdir / "distribution.yaml", "- item1\n- item2\n")
        self.assert_has_code("DIST_INVALID_ROOT", root)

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

    def test_distribution_name_non_string(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        bad = valid_distribution_yaml("builder").replace("name: builder", "name: 123")
        write_text(pdir / "distribution.yaml", bad)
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

    def test_distribution_description_whitespace_only(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        bad = valid_distribution_yaml("builder").replace(
            'description: "Profile for builder"', 'description: "   "'
        )
        write_text(pdir / "distribution.yaml", bad)
        self.assert_has_code("DIST_DESCRIPTION_MISSING", root)

    def test_distribution_description_non_string_number(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        bad = valid_distribution_yaml("builder").replace(
            'description: "Profile for builder"', "description: 42"
        )
        write_text(pdir / "distribution.yaml", bad)
        self.assert_has_code("DIST_DESCRIPTION_MISSING", root)

    def test_distribution_description_yaml_bool_true(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        bad = valid_distribution_yaml("builder").replace(
            'description: "Profile for builder"', "description: true"
        )
        write_text(pdir / "distribution.yaml", bad)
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

    def test_distribution_owned_non_list(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        write_text(
            pdir / "distribution.yaml",
            'name: builder\nversion: "0.1.0"\ndescription: "x"\nhermes_requires: ">=0.22.5"\n'
            "distribution_owned: SOUL.md\n",
        )
        self.assert_has_code("DIST_OWNED_INVALID", root)

    def test_distribution_owned_non_string_item(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        write_text(
            pdir / "distribution.yaml",
            'name: builder\nversion: "0.1.0"\ndescription: "x"\nhermes_requires: ">=0.22.5"\n'
            "distribution_owned:\n  - SOUL.md\n  - 123\n  - distribution.yaml\n",
        )
        self.assert_has_code("DIST_OWNED_INVALID", root)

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
    """SOUL.md byte-prefix check and forbidden config keys."""

    def test_soul_differs_from_base_by_one_byte(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        altered = bytearray(BASE_SOUL_TEXT.encode("utf-8"))
        altered[0] = ord("s")
        write_bytes(pdir / "SOUL.md", bytes(altered) + b"\n## Role: builder\n")
        self.assert_has_code(
            "SOUL_BASE_PREFIX_MISMATCH",
            root,
            expected_path_substr="profiles/builder/SOUL.md",
        )

    def test_config_invalid_root_list(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        write_text(pdir / "config.yaml", "- not-a-mapping\n")
        self.assert_has_code("CONFIG_INVALID_ROOT", root)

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

    def test_config_bom_does_not_bypass_forbidden_keys(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        write_bytes(
            pdir / "config.yaml",
            b'\xef\xbb\xbfagent:\n  system_prompt: "injected"\n  disabled_toolsets: [terminal]\n',
        )
        self.assert_has_code(
            "YAML_BOM_FORBIDDEN",
            root,
            expected_path_substr="profiles/builder/config.yaml",
            expected_line=1,
        )

    def test_config_dotted_system_prompt_forbidden(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        write_text(pdir / "config.yaml", 'agent.system_prompt: "injected"\n')
        self.assert_has_code(
            "YAML_INVALID_KEY",
            root,
            expected_path_substr="profiles/builder/config.yaml",
            expected_line=1,
        )

    def test_config_dotted_disabled_toolsets_forbidden(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "reviewer")
        write_text(pdir / "config.yaml", "agent.disabled_toolsets: [terminal]\n")
        self.assert_has_code(
            "YAML_INVALID_KEY",
            root,
            expected_path_substr="profiles/reviewer/config.yaml",
            expected_line=1,
        )


if __name__ == "__main__":
    unittest.main()
