"""Tree, symlink, line-cap, .gitignore, and privacy pattern tests."""

from __future__ import annotations

import os
import unittest

from tests.fixture_helper import (
    BASE_SOUL_TEXT,
    PLAN_GITIGNORE_LINES,
    ValidateProfilesTestBase,
    add_valid_profile,
    make_base_repo,
    write_text,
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


if __name__ == "__main__":
    unittest.main()
