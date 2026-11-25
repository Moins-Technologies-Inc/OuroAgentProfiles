"""Tree, symlink, binary/UTF-8, line-cap, .gitignore, and privacy tests."""

from __future__ import annotations

import os
import unittest

from tests.fixture_helper import (
    BASE_SOUL_TEXT,
    PLAN_GITIGNORE_LINES,
    ValidateProfilesTestBase,
    add_valid_profile,
    make_base_repo,
    write_bytes,
    write_text,
)


class TestTreeGitignorePrivacyAndLimits(ValidateProfilesTestBase):
    """Symlinks, binary/unreadable handling, 800-line cap, .gitignore, and privacy."""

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
        os.symlink(root / "docs", root / "docs-link")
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

    def test_symlink_base_dir_not_followed(self) -> None:
        root = self.make_temp_dir()
        outside = self.make_temp_dir()
        write_text(outside / "SOUL.base.md", "OUTSIDE SECRET CONTENT\n")
        make_base_repo(root, include_base=False)
        os.symlink(outside, root / "base")
        add_valid_profile(root, "builder")
        rc, out, err = self.run_cli(root)
        self.assertEqual(rc, 1, f"stdout:\n{out}\nstderr:\n{err}")
        self.assertIn("base:1: SYMLINK_FORBIDDEN:", out)
        self.assertNotIn("SOUL_BASE_PREFIX_MISMATCH", out)

    def test_symlink_profiles_dir_not_followed(self) -> None:
        root = self.make_temp_dir()
        outside = self.make_temp_dir()
        add_valid_profile(outside, "builder")
        make_base_repo(root)
        os.symlink(outside / "profiles", root / "profiles")
        rc, out, err = self.run_cli(root)
        self.assertEqual(rc, 1, f"stdout:\n{out}\nstderr:\n{err}")
        self.assertIn("profiles:1: SYMLINK_FORBIDDEN:", out)
        self.assertIn("0 profiles checked", out)

    def test_symlink_profile_subdir_not_followed(self) -> None:
        root = self.make_temp_dir()
        outside = self.make_temp_dir()
        ext_profile = add_valid_profile(outside, "builder")
        make_base_repo(root)
        (root / "profiles").mkdir()
        os.symlink(ext_profile, root / "profiles" / "builder")
        rc, out, err = self.run_cli(root)
        self.assertEqual(rc, 1, f"stdout:\n{out}\nstderr:\n{err}")
        self.assertIn("profiles/builder:1: SYMLINK_FORBIDDEN:", out)
        self.assertIn("0 profiles checked", out)

    def test_nul_byte_doc_rejected(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        sample = b"\x00/" + b"home" + b"/secret/path\n" + b"x\n" * 900
        write_bytes(root / "docs" / "sneaky.md", sample)
        self.assert_has_code(
            "BINARY_OR_NON_UTF8_FORBIDDEN",
            root,
            expected_path_substr="docs/sneaky.md",
        )

    def test_nonutf8_doc_rejected(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        sample = b"\xff/" + b"home" + b"/user\n" + b"line\n" * 900
        write_bytes(root / "docs" / "bad.md", sample)
        self.assert_has_code(
            "BINARY_OR_NON_UTF8_FORBIDDEN",
            root,
            expected_path_substr="docs/bad.md",
        )

    def test_binary_file_in_profile_rejected(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        write_bytes(pdir / "blob.bin", b"\x00\x01\x02\x03")
        self.assert_has_code(
            "BINARY_OR_NON_UTF8_FORBIDDEN",
            root,
            expected_path_substr="profiles/builder/blob.bin",
        )

    def test_nonutf8_config_dist_gitignore_exit_1_not_crash(self) -> None:
        for fname in ("config.yaml", "distribution.yaml", ".gitignore"):
            with self.subTest(fname=fname):
                root = self.make_temp_dir()
                make_base_repo(root)
                pdir = add_valid_profile(root, "builder")
                write_bytes(pdir / fname, b"\xff\xfeinvalid\n")
                self.assert_has_code(
                    "BINARY_OR_NON_UTF8_FORBIDDEN",
                    root,
                    expected_path_substr=f"profiles/builder/{fname}",
                )

    def test_unreadable_file_and_dir_exit_1_not_crash(self) -> None:
        if os.geteuid() == 0:
            self.skipTest("chmod 000 is still readable by root")
        root = self.make_temp_dir()
        make_base_repo(root)
        bad_file = root / "docs" / "locked.md"
        write_text(bad_file, "secret\n")
        os.chmod(bad_file, 0o000)
        self.addCleanup(os.chmod, bad_file, 0o600)
        self.assert_has_code(
            "FILE_UNREADABLE",
            root,
            expected_path_substr="docs/locked.md",
        )

        root2 = self.make_temp_dir()
        make_base_repo(root2)
        bad_dir = root2 / "docs" / "locked-dir"
        bad_dir.mkdir(parents=True)
        os.chmod(bad_dir, 0o000)
        self.addCleanup(os.chmod, bad_dir, 0o700)
        self.assert_has_code(
            "FILE_UNREADABLE",
            root2,
            expected_path_substr="docs/locked-dir",
        )

    def test_unreadable_profiles_dir_exit_1_not_crash(self) -> None:
        if os.geteuid() == 0:
            self.skipTest("chmod 000 is still readable by root")
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = root / "profiles"
        pdir.mkdir()
        os.chmod(pdir, 0o000)
        self.addCleanup(os.chmod, pdir, 0o700)
        self.assert_has_code(
            "FILE_UNREADABLE",
            root,
            expected_path_substr="profiles",
        )

    def test_bom_in_soul_md_rejected(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        write_bytes(root / "docs" / "bom.md", b"\xef\xbb\xbf# Heading\n")
        self.assert_has_code(
            "BOM_FORBIDDEN",
            root,
            expected_path_substr="docs/bom.md",
            expected_line=1,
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

    def test_root_gitignore_missing_fails(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        (root / ".gitignore").unlink()
        self.assert_has_code(
            "REQUIRED_FILE_MISSING",
            root,
            expected_path_substr=".gitignore",
            expected_line=1,
        )

    def test_root_gitignore_missing_entry_fails(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        trimmed = [e for e in PLAN_GITIGNORE_LINES if e != "local/"]
        write_text(root / ".gitignore", "\n".join(trimmed) + "\n")
        self.assert_has_code(
            "GITIGNORE_ENTRY_MISSING",
            root,
            expected_path_substr=".gitignore",
        )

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

    def test_profile_gitignore_every_required_entry_checked(self) -> None:
        for missing in PLAN_GITIGNORE_LINES:
            with self.subTest(missing=missing):
                root = self.make_temp_dir()
                make_base_repo(root)
                pdir = add_valid_profile(root, "builder")
                trimmed = [e for e in PLAN_GITIGNORE_LINES if e != missing]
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

    def test_gitignore_duplicate_cron_after_negation_fails(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        dup = list(PLAN_GITIGNORE_LINES) + ["cron/*"]
        write_text(pdir / ".gitignore", "\n".join(dup) + "\n")
        self.assert_has_code(
            "GITIGNORE_NEGATION_ORDER",
            root,
            expected_path_substr="profiles/builder/.gitignore",
        )

    def test_gitignore_leading_space_not_stripped(self) -> None:
        root = self.make_temp_dir()
        make_base_repo(root)
        pdir = add_valid_profile(root, "builder")
        spaced = [" auth.json" if e == "auth.json" else e for e in PLAN_GITIGNORE_LINES]
        write_text(pdir / ".gitignore", "\n".join(spaced) + "\n")
        self.assert_has_code(
            "GITIGNORE_ENTRY_MISSING",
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

    def test_privacy_10_dot_private_ipv4_variants_caught(self) -> None:
        samples = (
            "The host is " + ".".join(("10", "42", "0", "9")) + ".",
            ".".join(("10", "0", "0", "1")),
            ".".join(("10", "255", "255", "254")),
            ".".join(("10", "0", "0", "0")) + "/8",
            "http://" + ".".join(("10", "1", "2", "3")) + ":8080/v1",
            "https://" + ".".join(("10", "1", "2", "3")) + "/api/v1",
            "Subnet " + ".".join(("10", "42", "0")),
            "Prefix " + ".".join(("10", "42", "0")) + ".",
            "Range " + ".".join(("10", "42")) + ".",
        )
        for sample in samples:
            with self.subTest(sample=sample):
                root = self.make_temp_dir()
                make_base_repo(root)
                write_text(root / "docs" / "wiki" / "net.md", f"{sample}\n")
                self.assert_has_code(
                    "PRIVACY_PATTERN",
                    root,
                    expected_path_substr="docs/wiki/net.md",
                    expected_line=1,
                )

    def test_privacy_10_dot_plan_verbatim_flags_version_string(self) -> None:
        """Documents accepted plan 1.9 verbatim pattern behaviour on 10.x.y version strings."""
        root = self.make_temp_dir()
        make_base_repo(root)
        ver = ".".join(("10", "2", "3"))
        write_text(root / "docs" / "wiki" / "versions.md", f"Requires tool {ver}\n")
        self.assert_has_code(
            "PRIVACY_PATTERN",
            root,
            expected_path_substr="docs/wiki/versions.md",
            expected_line=1,
        )


if __name__ == "__main__":
    unittest.main()
