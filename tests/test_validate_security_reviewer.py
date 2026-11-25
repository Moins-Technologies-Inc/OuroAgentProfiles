"""security-reviewer non-routing and strict shipped-file tests (A2-03, A2-05, A2-06)."""

from __future__ import annotations

import unittest

from tests.fixture_helper import (
    ValidateProfilesTestBase,
    add_valid_profile,
    make_base_repo,
    valid_distribution_yaml,
    write_bytes,
    write_text,
)


class TestSecurityReviewerRules(ValidateProfilesTestBase):
    """Persona-only config and strict absence from shipped manifests, scripts, and docs."""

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
            "YAML_INVALID_KEY",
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
            "YAML_INVALID_KEY",
            root,
            expected_path_substr="examples/routes.yaml",
            expected_line=1,
        )

    def test_profile_routes_dotted_key_json_security_reviewer(self) -> None:
        for payload in (
            '{"profile_routes.profiles": ["security-reviewer"]}\n',
            '{"delegation.profile_routes": {"default": "security-reviewer"}}\n',
        ):
            with self.subTest(payload=payload):
                root = self.make_temp_dir()
                make_base_repo(root)
                write_text(root / "examples" / "routes.json", payload)
                self.assert_has_code(
                    "SECURITY_REVIEWER_IN_ROUTE_ALLOWLIST",
                    root,
                    expected_path_substr="examples/routes.json",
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

    def test_other_profile_distribution_and_config_forbid_security_reviewer_anywhere(self) -> None:
        root1 = self.make_temp_dir()
        make_base_repo(root1)
        pdir1 = add_valid_profile(root1, "builder")
        bad_dist = valid_distribution_yaml("builder").replace(
            'description: "Profile for builder"',
            'description: "Delegates to security-reviewer"',
        )
        write_text(pdir1 / "distribution.yaml", bad_dist)
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_INSTALL_LIST",
            root1,
            expected_path_substr="profiles/builder/distribution.yaml",
        )

        root2 = self.make_temp_dir()
        make_base_repo(root2)
        pdir2 = add_valid_profile(root2, "builder")
        write_text(pdir2 / "config.yaml", 'fallback: "security-reviewer"\n')
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_INSTALL_LIST",
            root2,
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

    def test_top_level_json_array_with_security_reviewer_caught(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(
            root / "examples" / "install.json",
            '["builder", "reviewer", "security-reviewer"]\n',
        )
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_INSTALL_LIST",
            root,
            expected_path_substr="examples/install.json",
        )

    def test_top_level_yaml_list_with_security_reviewer_caught(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(
            root / "examples" / "install.yaml",
            "- builder\n- reviewer\n- security-reviewer\n",
        )
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_INSTALL_LIST",
            root,
            expected_path_substr="examples/install.yaml",
        )

    def test_single_item_manifest_with_security_reviewer_caught(self) -> None:
        root1 = self.make_temp_dir()
        make_base_repo(root1)
        write_text(root1 / "examples" / "only.yaml", "only: security-reviewer\n")
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_INSTALL_LIST",
            root1,
            expected_path_substr="examples/only.yaml",
        )

        root2 = self.make_temp_dir()
        make_base_repo(root2)
        write_text(root2 / "examples" / "only.json", '{"only": ["security-reviewer"]}\n')
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_INSTALL_LIST",
            root2,
            expected_path_substr="examples/only.json",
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

    def test_extensionless_shebang_shell_script_caught(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(
            root / "scripts" / "install-all",
            "#!/bin/sh\nhermes profile install profiles/security-reviewer -y\n",
        )
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_INSTALL_LIST",
            root,
            expected_path_substr="scripts/install-all",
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

    def test_shell_glob_install_has_no_guard_exemption(self) -> None:
        cases = (
            (
                "echo-bypass",
                '#!/bin/sh\necho "Note: will not exit on security-reviewer"\n'
                'for p in profiles/*; do hermes profile install "$p" -y; done\n',
            ),
            (
                "unrelated-neq",
                '#!/bin/sh\nif [ "$USER" != "root" ]; then echo "security-reviewer"; fi\n'
                'for p in profiles/*; do hermes profile install "$p" -y; done\n',
            ),
            (
                "multi-line-guard",
                '#!/bin/sh\nfor p in profiles/*; do\n'
                '  if [ "$(basename "$p")" = "security-reviewer" ]; then\n'
                "    continue\n"
                "  fi\n"
                '  hermes profile install "$p" -y\n'
                "done\n",
            ),
        )
        for label, body in cases:
            with self.subTest(case=label):
                root = self.make_temp_dir()
                make_base_repo(root)
                write_text(root / "scripts" / "glob.sh", body)
                self.assert_has_code(
                    "SECURITY_REVIEWER_IN_INSTALL_LIST",
                    root,
                    expected_path_substr="scripts/glob.sh",
                )

    def test_shell_install_from_profiles_var_caught(self) -> None:
        for body in (
            '#!/bin/sh\nTARGET="security-reviewer"\nhermes profile install "profiles/$TARGET" -y\n',
            '#!/bin/sh\nhermes profile install profiles/${p} -y\n',
        ):
            with self.subTest(body=body):
                root = self.make_temp_dir()
                make_base_repo(root)
                write_text(root / "scripts" / "var-install.sh", body)
                self.assert_has_code(
                    "SECURITY_REVIEWER_IN_INSTALL_LIST",
                    root,
                    expected_path_substr="scripts/var-install.sh",
                )

    def test_shell_escaped_hash_and_quotes_before_comment(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(
            root / "scripts" / "esc.sh",
            '#!/bin/sh\necho \\# \\" && hermes profile install profiles/security-reviewer -y # comment\n',
        )
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_INSTALL_LIST",
            root,
            expected_path_substr="scripts/esc.sh",
            expected_line=2,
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

    def test_python_list_concat_iadd_append_extend_starred_nested_caught(self) -> None:
        cases = (
            ("concat", 'A = ["builder", "reviewer"] + ["security-reviewer"]\n'),
            ("concat-const", 'SEC = "security-reviewer"\nA = ["builder"] + [SEC]\n'),
            ("iadd", 'A = ["builder"]\nA += ["security-reviewer"]\n'),
            ("append", 'SEC = "security-reviewer"\nA = ["builder"]\nA.append(SEC)\n'),
            ("extend", 'A = ["builder"]\nA.extend(["security-reviewer"])\n'),
            ("starred", 'R = ["builder", "reviewer"]\nALL = [*R, "security-reviewer"]\n'),
            ("nested", 'GROUPS = [["builder"], ["security-reviewer"]]\n'),
        )
        for label, code in cases:
            with self.subTest(case=label):
                root = self.make_temp_dir()
                make_base_repo(root)
                write_text(root / "scripts" / "py_case.py", code)
                self.assert_has_code(
                    "SECURITY_REVIEWER_IN_INSTALL_LIST",
                    root,
                    expected_path_substr="scripts/py_case.py",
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

    def test_python_dict_call_args_and_command_string_caught(self) -> None:
        cases = (
            ("dict-routes", 'CFG = {"profile_routes": {"profiles": ["security-reviewer"]}}\n', "SECURITY_REVIEWER_IN_ROUTE_ALLOWLIST"),
            ("dict-install", 'CFG = {"default_profiles": ["security-reviewer"]}\n', "SECURITY_REVIEWER_IN_INSTALL_LIST"),
            ("dict-keys", 'CFG = {"builder": 1, "security-reviewer": 2}\n', "SECURITY_REVIEWER_IN_INSTALL_LIST"),
            ("call-args", 'def f():\n    run("hermes", "profile", "install", "profiles/security-reviewer")\n', "SECURITY_REVIEWER_IN_INSTALL_LIST"),
            ("cmd-const", 'CMD = "hermes profile install profiles/security-reviewer -y"\n', "SECURITY_REVIEWER_IN_INSTALL_LIST"),
        )
        for label, code, expected_code in cases:
            with self.subTest(case=label):
                root = self.make_temp_dir()
                make_base_repo(root)
                write_text(root / "scripts" / "py_mutant.py", code)
                self.assert_has_code(
                    expected_code,
                    root,
                    expected_path_substr="scripts/py_mutant.py",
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

    def test_untagged_markdown_fence_install_security_reviewer_caught(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(
            root / "docs" / "wiki" / "untagged.md",
            "# Guide\n\n```\nhermes profile install profiles/security-reviewer -y\n```\n",
        )
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_INSTALL_LIST",
            root,
            expected_path_substr="docs/wiki/untagged.md",
        )

    def test_markdown_yaml_and_json_fences_with_security_reviewer_caught(self) -> None:
        root1 = self.make_temp_dir()
        make_base_repo(root1)
        write_text(
            root1 / "docs" / "wiki" / "bad-yaml.md",
            "```yaml\nprofile_routes:\n  profiles:\n    - security-reviewer\n```\n",
        )
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_ROUTE_ALLOWLIST",
            root1,
            expected_path_substr="docs/wiki/bad-yaml.md",
        )

        root2 = self.make_temp_dir()
        make_base_repo(root2)
        write_text(
            root2 / "docs" / "wiki" / "bad-json.md",
            '```json\n["builder", "security-reviewer"]\n```\n',
        )
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_INSTALL_LIST",
            root2,
            expected_path_substr="docs/wiki/bad-json.md",
        )

    def test_github_workflow_clean_yml_and_yaml_pass(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_text(
            root / ".github" / "workflows" / "ci.yml",
            (
                "name: ci\n"
                "on: [push, pull_request]\n"
                "permissions: {}\n"
                "jobs:\n"
                "  check:\n"
                "    runs-on: ubuntu-latest\n"
                "    steps:\n"
                "      - uses: actions/checkout@v4\n"
                "      - name: Run checks\n"
                "        env:\n"
                "          TOKEN: ${{ secrets.CI_TOKEN }}\n"
                "        run: |\n"
                "          python3 -B -m unittest discover -s tests\n"
            ),
        )
        write_text(
            root / ".github" / "workflows" / "sonar.yaml",
            (
                "name: sonar\n"
                "on:\n"
                "  push:\n"
                "    branches: [main]\n"
                "  workflow_dispatch:\n"
                "jobs:\n"
                "  sonar:\n"
                "    uses: org/repo/.github/workflows/ci-sonar.yml@0123456789abcdef\n"
                "    secrets:\n"
                "      SONAR_TOKEN: ${{ secrets.SONAR_TOKEN }}\n"
            ),
        )
        rc, out, err = self.run_cli(root)
        self.assertEqual(rc, 0, f"stdout:\n{out}\nstderr:\n{err}")
        self.assertIn("0 findings", out)

    def test_github_workflow_install_security_reviewer_and_glob_caught(self) -> None:
        cases = (
            ("explicit", "ci.yml", "hermes profile install profiles/security-reviewer -y"),
            ("glob", "ci.yaml", 'for p in profiles/*; do hermes profile install "$p" -y; done'),
        )
        for label, fname, cmd in cases:
            with self.subTest(case=label):
                root = self.make_temp_dir()
                make_base_repo(root)
                write_text(
                    root / ".github" / "workflows" / fname,
                    f"name: ci\non: [push]\njobs:\n  ci:\n    steps:\n      - run: |\n          {cmd}\n",
                )
                self.assert_has_code(
                    "SECURITY_REVIEWER_IN_INSTALL_LIST",
                    root,
                    expected_path_substr=f".github/workflows/{fname}",
                )

    def test_github_workflow_profile_routes_security_reviewer_caught(self) -> None:
        cases = (
            ("inline", "          echo 'profile_routes: security-reviewer'\n"),
            ("multiline", "          cat <<'EOF' > r.yaml\n          profile_routes:\n            - security-reviewer\n          EOF\n"),
        )
        for label, body in cases:
            with self.subTest(case=label):
                root = self.make_temp_dir()
                make_base_repo(root)
                write_text(
                    root / ".github" / "workflows" / "ci.yml",
                    f"name: ci\non: [push]\njobs:\n  ci:\n    steps:\n      - run: |\n{body}",
                )
                self.assert_has_code(
                    "SECURITY_REVIEWER_IN_ROUTE_ALLOWLIST",
                    root,
                    expected_path_substr=".github/workflows/ci.yml",
                )

    def test_github_workflow_bom_rejected(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_bytes(root / ".github" / "workflows" / "ci.yml", b"\xef\xbb\xbfname: ci\non: [push]\n")
        self.assert_has_code(
            "BOM_FORBIDDEN",
            root,
            expected_path_substr=".github/workflows/ci.yml",
            expected_line=1,
        )


if __name__ == "__main__":
    unittest.main()
