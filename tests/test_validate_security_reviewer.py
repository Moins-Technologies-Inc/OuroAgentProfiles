"""security-reviewer non-routing and install-list tests."""

from __future__ import annotations

import unittest

from tests.fixture_helper import (
    ValidateProfilesTestBase,
    add_valid_profile,
    make_base_repo,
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


if __name__ == "__main__":
    unittest.main()
