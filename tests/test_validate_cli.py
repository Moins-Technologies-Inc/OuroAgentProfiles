"""CLI and happy-path unit tests for scripts/validate-profiles.py."""

from __future__ import annotations

import unittest
from pathlib import Path

from tests.fixture_helper import (
    FINDING_LINE_RE,
    ValidateProfilesTestBase,
    add_valid_profile,
    make_base_repo,
)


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

    def test_unknown_cli_flag_exits_2(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        rc, _out, err = self.run_cli(root, ["--does-not-exist"])
        self.assertEqual(rc, 2)
        self.assertTrue(err.strip())

    def test_default_root_exits_0_on_worktree(self) -> None:
        rc, out, err = self.run_cli(None)
        self.assertEqual(rc, 0, f"stdout:\n{out}\nstderr:\n{err}")
        profiles_dir = Path(__file__).resolve().parent.parent / "profiles"
        expected = (
            sum(1 for p in profiles_dir.iterdir() if p.is_dir())
            if profiles_dir.is_dir()
            else 0
        )
        noun = "profile" if expected == 1 else "profiles"
        self.assertIn(f"{expected} {noun} checked, 0 findings", out)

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


if __name__ == "__main__":
    unittest.main()
