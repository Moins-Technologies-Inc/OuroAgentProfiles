"""security-reviewer non-routing and install-list tests (F-01, F-02, F-07, F-11)."""

from __future__ import annotations

import unittest

from tests.fixture_helper import (
    ValidateProfilesTestBase,
    add_valid_profile,
    make_base_repo,
    write_bytes,
    write_text,
)


class TestSecurityReviewerRules(ValidateProfilesTestBase):
    """Persona-only config and absence from profile_routes and install lists."""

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
        write_text(pdir / "config.yaml", "providers:\n  anthropic:\n    base_url: x\n")
        self.assert_has_code(
            "SECURITY_REVIEWER_ROUTING_CONFIG",
            root,
            expected_path_substr="profiles/security-reviewer/config.yaml",
            expected_line=1,
        )

    def test_security_reviewer_fallback_providers_forbidden(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "security-reviewer", persona_only=True)
        write_text(pdir / "config.yaml", "fallback_providers:\n  - anthropic\n")
        self.assert_has_code(
            "SECURITY_REVIEWER_ROUTING_CONFIG",
            root,
            expected_path_substr="profiles/security-reviewer/config.yaml",
            expected_line=1,
        )

    def test_security_reviewer_custom_providers_forbidden(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "security-reviewer", persona_only=True)
        write_text(pdir / "config.yaml", "custom_providers:\n  - local\n")
        self.assert_has_code(
            "SECURITY_REVIEWER_ROUTING_CONFIG",
            root,
            expected_path_substr="profiles/security-reviewer/config.yaml",
            expected_line=1,
        )

    def test_security_reviewer_delegation_forbidden(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "security-reviewer", persona_only=True)
        write_text(pdir / "config.yaml", "delegation:\n  backend: default\n")
        self.assert_has_code(
            "SECURITY_REVIEWER_ROUTING_CONFIG",
            root,
            expected_path_substr="profiles/security-reviewer/config.yaml",
            expected_line=1,
        )

    def test_security_reviewer_dotted_model_forbidden(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "security-reviewer", persona_only=True)
        write_text(pdir / "config.yaml", "model.default: claude-opus-5-5\n")
        self.assert_has_code(
            "SECURITY_REVIEWER_ROUTING_CONFIG",
            root,
            expected_path_substr="profiles/security-reviewer/config.yaml",
            expected_line=1,
        )

    def test_security_reviewer_bom_does_not_bypass_model_check(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "security-reviewer", persona_only=True)
        write_bytes(
            pdir / "config.yaml",
            b"\xef\xbb\xbfmodel:\n  provider: anthropic\n  default: claude\n",
        )
        self.assert_has_code(
            "YAML_BOM_FORBIDDEN",
            root,
            expected_path_substr="profiles/security-reviewer/config.yaml",
            expected_line=1,
        )

    def test_bom_routes_and_install_yaml_rejected(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_bytes(
            root / "examples" / "routes.yaml",
            b"\xef\xbb\xbfprofile_routes:\n  profiles:\n    - security-reviewer\n",
        )
        self.assert_has_code(
            "YAML_BOM_FORBIDDEN",
            root,
            expected_path_substr="examples/routes.yaml",
            expected_line=1,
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

    def test_profile_routes_default_security_reviewer(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(
            root / "examples" / "routes.yaml",
            "profile_routes:\n  default: security-reviewer\n",
        )
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_ROUTE_ALLOWLIST",
            root,
            expected_path_substr="examples/routes.yaml",
            expected_line=2,
        )

    def test_profile_routes_dict_keyed_by_security_reviewer(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(
            root / "examples" / "routes.yaml",
            "profile_routes:\n  profiles:\n    security-reviewer:\n      description: adv\n",
        )
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_ROUTE_ALLOWLIST",
            root,
            expected_path_substr="examples/routes.yaml",
            expected_line=3,
        )

    def test_profile_routes_profile_key_security_reviewer(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(
            root / "examples" / "routes.yaml",
            "profile_routes:\n  profiles:\n    - profile: security-reviewer\n",
        )
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_ROUTE_ALLOWLIST",
            root,
            expected_path_substr="examples/routes.yaml",
            expected_line=3,
        )

    def test_profile_routes_dotted_key_security_reviewer(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(
            root / "examples" / "routes.yaml",
            "delegation.backends.profile_routes.profiles:\n  - security-reviewer\n",
        )
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_ROUTE_ALLOWLIST",
            root,
            expected_path_substr="examples/routes.yaml",
        )

    def test_profile_config_with_profile_routes_security_reviewer(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        write_text(
            pdir / "config.yaml",
            "delegation:\n  backends:\n    profile_routes:\n      profiles:\n        - security-reviewer\n",
        )
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_ROUTE_ALLOWLIST",
            root,
            expected_path_substr="profiles/builder/config.yaml",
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

    def test_invalid_json_fails_closed(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(
            root / "examples" / "broken.json",
            '// comment invalid json\n{"profile_routes": {"profiles": ["security-reviewer"]}}\n',
        )
        self.assert_has_code(
            "JSON_SYNTAX_ERROR",
            root,
            expected_path_substr="examples/broken.json",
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

    def test_install_list_yaml_all_known_keys(self) -> None:
        for key in ("default_profiles", "install_profiles", "routed_profiles", "default_install"):
            with self.subTest(key=key):
                root = self.make_temp_dir()
                make_base_repo(root)
                write_text(
                    root / "examples" / "install.yaml",
                    f"{key}:\n  - security-reviewer\n",
                )
                self.assert_has_code(
                    "SECURITY_REVIEWER_IN_INSTALL_LIST",
                    root,
                    expected_path_substr="examples/install.yaml",
                )

    def test_install_list_yaml_arbitrary_key_profiles(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(
            root / "examples" / "install.yaml",
            "profiles:\n  - builder\n  - security-reviewer\n",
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
            '#!/bin/sh\nfor p in builder reviewer security-reviewer; do\n  hermes profile install "$p" -y\ndone\n',
        )
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_INSTALL_LIST",
            root,
            expected_path_substr="scripts/install-profiles.sh",
        )

    def test_root_shell_install_script_caught(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(
            root / "install.sh",
            "#!/bin/sh\nhermes profile install profiles/security-reviewer -y\n",
        )
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_INSTALL_LIST",
            root,
            expected_path_substr="install.sh",
        )

    def test_shell_glob_install_profiles_star_caught(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(
            root / "scripts" / "install-all.sh",
            '#!/bin/sh\nfor p in profiles/*; do\n  hermes profile install "$p" -y\ndone\n',
        )
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_INSTALL_LIST",
            root,
            expected_path_substr="scripts/install-all.sh",
        )

    def test_shell_multiline_array_and_backslash_continuation_caught(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(
            root / "scripts" / "install-multi.sh",
            (
                "#!/bin/bash\n"
                "PROFILES=(\n"
                "  builder\n"
                "  security-reviewer\n"
                ")\n"
                "hermes profile install \\\n"
                "  profiles/security-reviewer -y\n"
            ),
        )
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_INSTALL_LIST",
            root,
            expected_path_substr="scripts/install-multi.sh",
        )

    def test_makefile_install_security_reviewer_caught(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(
            root / "Makefile",
            "install:\n\thermes profile install profiles/security-reviewer -y\n",
        )
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_INSTALL_LIST",
            root,
            expected_path_substr="Makefile",
        )

    def test_shell_profile_routes_with_security_reviewer_caught(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(
            root / "scripts" / "wire-routes.sh",
            "#!/bin/sh\necho 'profile_routes: security-reviewer'\n",
        )
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_ROUTE_ALLOWLIST",
            root,
            expected_path_substr="scripts/wire-routes.sh",
        )

    def test_shell_defensive_guard_does_not_false_positive(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(
            root / "scripts" / "check-name.sh",
            '#!/bin/sh\nif [ "$1" = "security-reviewer" ]; then\n  exit 1\nfi\n',
        )
        rc, out, err = self.run_cli(root)
        self.assertEqual(rc, 0, f"stdout:\n{out}\nstderr:\n{err}")

    def test_python_script_install_list_caught(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(
            root / "scripts" / "install_all.py",
            'PROFILES = ["builder", "reviewer", "security-reviewer"]\n',
        )
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_INSTALL_LIST",
            root,
            expected_path_substr="scripts/install_all.py",
            expected_line=1,
        )

    def test_python_script_constant_alias_in_list_caught(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(
            root / "scripts" / "install_alias.py",
            'SEC = "security-reviewer"\nDEFAULT_SET = ("builder", SEC)\n',
        )
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_INSTALL_LIST",
            root,
            expected_path_substr="scripts/install_alias.py",
            expected_line=2,
        )

    def test_python_script_hermes_install_call_caught(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(
            root / "scripts" / "run_install.py",
            'import subprocess\nsubprocess.run(["hermes", "profile", "install", "profiles/security-reviewer", "-y"])\n',
        )
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_INSTALL_LIST",
            root,
            expected_path_substr="scripts/run_install.py",
        )

    def test_python_script_docstring_and_refusal_guard_allowed(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(
            root / "scripts" / "helper_checks.py",
            (
                '"""Refuses security-reviewer in routes."""\n'
                'SECURITY_REVIEWER_NAME = "security-reviewer"\n'
                "def check(allowed):\n"
                '    """Never includes security-reviewer in routes."""\n'
                "    if any(n == SECURITY_REVIEWER_NAME for n in allowed):\n"
                '        raise ValueError("refused")\n'
            ),
        )
        rc, out, err = self.run_cli(root)
        self.assertEqual(rc, 0, f"stdout:\n{out}\nstderr:\n{err}")

    def test_python_script_syntax_error_fails_closed(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(root / "scripts" / "broken.py", "def bad(:\n    pass\n")
        self.assert_has_code(
            "PYTHON_SYNTAX_ERROR",
            root,
            expected_path_substr="scripts/broken.py",
        )

    def test_docs_fenced_shell_install_security_reviewer_caught(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(
            root / "docs" / "wiki" / "bad-guide.md",
            "# Guide\n\n```sh\nhermes profile install profiles/security-reviewer -y\n```\n",
        )
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_INSTALL_LIST",
            root,
            expected_path_substr="docs/wiki/bad-guide.md",
        )


if __name__ == "__main__":
    unittest.main()
