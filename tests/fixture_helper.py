"""Temporary fixture repository builder and base test case for validator tests."""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
VALIDATOR_SCRIPT = REPO_ROOT / "scripts" / "validate-profiles.py"
FINDING_LINE_RE = re.compile(r"^[^:\s][^:]*:\d+: [A-Z0-9_]+: .+$")

BASE_SOUL_TEXT = (
    "Size every response to fit the prompt. "
    "Favor concrete statements and report uncertainty plainly.\n"
)

PLAN_GITIGNORE_LINES = (
    "auth.json",
    ".env",
    ".env.EXAMPLE",
    "state.db*",
    "hermes_state.db",
    "response_store.db*",
    "memories/",
    "sessions/",
    "logs/",
    "plans/",
    "workspace/",
    "home/",
    "*_cache/",
    "local/",
    "checkpoints/",
    "backups/",
    "cron/*",
    "!cron/jobs.json",
    "skills/.*",
)

PLAN_GITIGNORE_TEXT = "\n".join(PLAN_GITIGNORE_LINES) + "\n"


def write_text(path: Path, text: str) -> None:
    """Create parent directories and write UTF-8 text."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_bytes(path: Path, data: bytes) -> None:
    """Create parent directories and write raw bytes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def make_base_repo(root: Path, *, include_base: bool = True) -> None:
    """Create a valid empty-profiles repository skeleton under root."""
    write_text(root / ".gitignore", PLAN_GITIGNORE_TEXT)
    write_text(root / "README.md", "# Fixture Repo\n")
    write_text(root / "docs" / "wiki" / "README.md", "# Wiki\n")
    if include_base:
        write_text(root / "base" / "SOUL.base.md", BASE_SOUL_TEXT)


def valid_distribution_yaml(name: str, version: str = "0.1.0") -> str:
    """Return a valid distribution.yaml for profile name."""
    return (
        f"name: {name}\n"
        f'version: "{version}"\n'
        f'description: "Profile for {name}"\n'
        'hermes_requires: ">=0.22.5"\n'
        "env_requires:\n"
        "  - OUROHUB_DIR\n"
        "distribution_owned:\n"
        "  - SOUL.md\n"
        "  - config.yaml\n"
        "  - distribution.yaml\n"
    )


def valid_config_yaml(persona_only: bool = False) -> str:
    """Return a valid config.yaml for a routed or persona-only profile."""
    if persona_only:
        return (
            "# Persona, skills, and result format only (OQ-9 B)\n"
            "skills:\n"
            "  external_dirs:\n"
            '    - "${OUROHUB_DIR}/skills"\n'
        )
    return (
        "model:\n"
        "  provider: Antigravity-Tools\n"
        "  default: gemini-4-neon-high\n"
        "skills:\n"
        '  external_dirs: ["${OUROHUB_DIR}/skills"]\n'
    )


def add_valid_profile(
    root: Path,
    name: str,
    *,
    persona_only: bool = False,
    version: str = "0.1.0",
) -> Path:
    """Populate a valid profile directory under root/profiles/<name>."""
    pdir = root / "profiles" / name
    write_text(pdir / "distribution.yaml", valid_distribution_yaml(name, version))
    write_text(pdir / "SOUL.md", BASE_SOUL_TEXT + f"\n## Role: {name}\n")
    write_text(pdir / "config.yaml", valid_config_yaml(persona_only=persona_only))
    write_text(pdir / ".gitignore", PLAN_GITIGNORE_TEXT)
    return pdir


def run_validator(
    root: Path | None,
    extra_args: list[str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Invoke scripts/validate-profiles.py against root (or default root if None)."""
    cmd = [sys.executable, "-B", str(VALIDATOR_SCRIPT)]
    if root is not None:
        cmd.extend(["--root", str(root)])
    if extra_args:
        cmd.extend(extra_args)
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


class ValidateProfilesTestBase(unittest.TestCase):
    """Base class providing isolated temp repos and assertion helpers."""

    def make_temp_dir(self) -> Path:
        tmp = tempfile.TemporaryDirectory(prefix="ouro-validate-test-")
        self.addCleanup(tmp.cleanup)
        return Path(tmp.name)

    def run_cli(
        self,
        root: Path | None,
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
