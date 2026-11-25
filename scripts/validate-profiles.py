#!/usr/bin/env python3
"""Static validator for OuroAgentProfiles (Python standard library only).

Checks plan AI-003 sections 1.6 and 1.9 without network access, subprocesses,
or symlink traversal. Exit codes: 0 = pass, 1 = findings, 2 = usage/error.
"""

from __future__ import annotations

import argparse
import errno
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from shipped_checks import check_shipped_lists  # noqa: E402
from yaml_subset import (  # noqa: E402
    YamlEntry,
    YamlError,
    YamlNode,
    parse_yaml_strict,
    split_lines_strict,
)

MAX_LINES = 800
REQUIRED_HERMES_VERSION = ">=0.22.5"
REQUIRED_PROFILE_FILES = ("distribution.yaml", "SOUL.md", "config.yaml", ".gitignore")
EXPECTED_DISTRIBUTION_OWNED = frozenset({"SOUL.md", "config.yaml", "distribution.yaml"})
SECURITY_REVIEWER_FORBIDDEN_CONFIG_KEYS = frozenset(
    {"model", "providers", "custom_providers", "fallback_providers", "delegation"}
)
REQUIRED_GITIGNORE_ENTRIES = (
    "auth.json", ".env", ".env.EXAMPLE", "state.db*", "hermes_state.db",
    "response_store.db*", "memories/", "sessions/", "logs/", "plans/",
    "workspace/", "home/", "*_cache/", "local/", "checkpoints/", "backups/",
    "cron/*", "!cron/jobs.json", "skills/.*",
)

SEMVER_RE = re.compile(
    r"^(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)"
    r"(?:-(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)"
    r"(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*)?"
    r"(?:\+[0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*)?$"
)

PRIVACY_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("home-path", re.compile("/" + "home" + "/")),
    ("lan-192-168", re.compile("192" + r"\." + "168" + r"\.")),
    ("lan-10", re.compile(r"(?<![0-9.])10" + r"\.(?:[0-9]{1,3}\.){2}[0-9]{1,3}(?![0-9.])")),
)


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    code: str
    message: str

    def format(self) -> str:
        return f"{self.path}:{self.line}: {self.code}: {self.message}"


def _add(findings: list[Finding], path: str, line: int, code: str, msg: str) -> None:
    findings.append(Finding(path, line, code, msg))


def _rel(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def _has_symlink_component(root: Path, path: Path) -> bool:
    """Return True if any path component strictly inside root is a symlink."""
    cur = root
    for part in path.relative_to(root).parts:
        cur = cur / part
        if cur.is_symlink():
            return True
    return False


def _read_bytes_nofollow(root: Path, path: Path) -> tuple[bytes | None, OSError | None]:
    """Read path strictly without following any symlink component under root."""
    rel_parts = path.relative_to(root).parts
    if not rel_parts:
        return None, OSError(errno.EISDIR, "path is root directory")
    dir_fd: int | None = None
    try:
        dir_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
        for part in rel_parts[:-1]:
            next_fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=dir_fd)
            os.close(dir_fd)
            dir_fd = next_fd
        file_fd = os.open(rel_parts[-1], os.O_RDONLY | os.O_NOFOLLOW, dir_fd=dir_fd)
        try:
            chunks: list[bytes] = []
            while True:
                chunk = os.read(file_fd, 65536)
                if not chunk:
                    break
                chunks.append(chunk)
            return b"".join(chunks), None
        finally:
            os.close(file_fd)
    except OSError as exc:
        return None, exc
    finally:
        if dir_fd is not None:
            os.close(dir_fd)


def _scan_tree(
    root: Path, findings: list[Finding]
) -> tuple[list[Path], dict[Path, tuple[bytes, str]]]:
    """Walk root without following symlinks; check symlinks, binary/UTF-8, BOM, and line cap."""
    regular_files: list[Path] = []
    file_cache: dict[Path, tuple[bytes, str]] = {}
    stack = [root]
    while stack:
        current = stack.pop()
        try:
            entries = sorted(os.scandir(current), key=lambda e: e.name)
        except OSError as exc:
            rel_dir = _rel(root, current) if current != root else "."
            _add(findings, rel_dir, 1, "FILE_UNREADABLE", f"cannot list directory: {exc.strerror or exc}")
            continue
        for entry in entries:
            if current == root and entry.name == ".git":
                continue
            path = Path(entry.path)
            rel_path = _rel(root, path)
            if entry.is_symlink():
                _add(findings, rel_path, 1, "SYMLINK_FORBIDDEN", "symlink is not allowed in repository tree")
                continue
            if entry.is_dir(follow_symlinks=False):
                stack.append(path)
                continue
            if not entry.is_file(follow_symlinks=False):
                continue
            regular_files.append(path)
            raw, err = _read_bytes_nofollow(root, path)
            if err is not None:
                if err.errno != errno.ELOOP:
                    _add(findings, rel_path, 1, "FILE_UNREADABLE", f"cannot read file: {err.strerror or err}")
                continue
            assert raw is not None
            if b"\x00" in raw:
                _add(findings, rel_path, 1, "BINARY_OR_NON_UTF8_FORBIDDEN", "file contains NUL byte (binary files are forbidden)")
                continue
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                _add(findings, rel_path, 1, "BINARY_OR_NON_UTF8_FORBIDDEN", "file is not valid UTF-8")
                continue
            file_cache[path] = (raw, text)
            if text.startswith("\ufeff") and path.suffix.lower() not in (".yaml", ".yml"):
                _add(findings, rel_path, 1, "BOM_FORBIDDEN", "UTF-8 BOM is forbidden")
            line_count = len(split_lines_strict(text))
            if line_count > MAX_LINES:
                _add(findings, rel_path, MAX_LINES + 1, "FILE_TOO_LONG", f"file has {line_count} lines (maximum is {MAX_LINES})")
    return regular_files, file_cache


def _check_privacy_tree(
    root: Path,
    regular_files: list[Path],
    file_cache: dict[Path, tuple[bytes, str]],
    findings: list[Finding],
) -> None:
    """Scan base/, profiles/, and docs/ for privacy patterns."""
    for path in regular_files:
        parts = path.relative_to(root).parts
        if not parts or parts[0] not in ("base", "profiles", "docs"):
            continue
        cached = file_cache.get(path)
        if cached is None:
            continue
        rel_path = _rel(root, path)
        for lineno, line in enumerate(split_lines_strict(cached[1]), start=1):
            for label, pattern in PRIVACY_PATTERNS:
                if pattern.search(line):
                    _add(findings, rel_path, lineno, "PRIVACY_PATTERN", f"matches privacy pattern ({label})")
                    break


def _check_gitignore(
    root: Path, path: Path, file_cache: dict[Path, tuple[bytes, str]], findings: list[Finding]
) -> None:
    """Verify a .gitignore covers every plan 1.6 entry; preserve leading spaces and last cron/*."""
    cached = file_cache.get(path)
    if cached is None:
        return
    rel_path = _rel(root, path)
    last_seen: dict[str, int] = {}
    for lineno, raw in enumerate(split_lines_strict(cached[1]), start=1):
        trimmed = raw.rstrip(" \t\r")
        if trimmed and not trimmed.startswith("#"):
            last_seen[trimmed] = lineno
    for req in REQUIRED_GITIGNORE_ENTRIES:
        if req == ".env.EXAMPLE":
            if ".env.EXAMPLE" not in last_seen and ".env.*" not in last_seen:
                _add(findings, rel_path, 1, "GITIGNORE_ENTRY_MISSING", "missing '.env.EXAMPLE' (or '.env.*')")
            continue
        if req not in last_seen:
            _add(findings, rel_path, 1, "GITIGNORE_ENTRY_MISSING", f"missing required .gitignore entry {req!r}")
    if "cron/*" in last_seen and "!cron/jobs.json" in last_seen:
        if last_seen["!cron/jobs.json"] < last_seen["cron/*"]:
            _add(
                findings,
                rel_path,
                last_seen["cron/*"],
                "GITIGNORE_NEGATION_ORDER",
                "'!cron/jobs.json' must appear after the last 'cron/*'",
            )


def _check_distribution_yaml(
    root: Path,
    profile_name: str,
    path: Path,
    file_cache: dict[Path, tuple[bytes, str]],
    findings: list[Finding],
) -> None:
    cached = file_cache.get(path)
    if cached is None:
        return
    rel_path = _rel(root, path)
    try:
        parsed = parse_yaml_strict(cached[1])
    except YamlError as err:
        _add(findings, rel_path, err.line, err.code, err.message)
        return
    if parsed is None or not isinstance(parsed.value, dict):
        _add(findings, rel_path, 1, "DIST_INVALID_ROOT", "distribution.yaml must be a YAML mapping")
        return
    m: dict[str, YamlEntry] = parsed.value

    if "name" not in m or not isinstance(m["name"].node.value, str):
        _add(findings, rel_path, 1, "DIST_NAME_MISSING", "missing string 'name'")
    elif m["name"].node.value != profile_name:
        _add(findings, rel_path, m["name"].key_line, "DIST_NAME_MISMATCH", f"name does not match directory {profile_name!r}")

    if "version" not in m or not isinstance(m["version"].node.value, str):
        _add(findings, rel_path, 1, "DIST_VERSION_MISSING", "missing semantic version string 'version'")
    elif not SEMVER_RE.match(m["version"].node.value):
        _add(findings, rel_path, m["version"].key_line, "DIST_VERSION_INVALID", f"invalid semantic version {m['version'].node.value!r}")

    if "description" not in m or not isinstance(m["description"].node.value, str) or not m["description"].node.value.strip():
        _add(findings, rel_path, 1, "DIST_DESCRIPTION_MISSING", "missing non-empty string 'description'")

    if "hermes_requires" not in m or not isinstance(m["hermes_requires"].node.value, str):
        _add(findings, rel_path, 1, "DIST_HERMES_REQUIRES_MISSING", "missing string 'hermes_requires'")
    elif m["hermes_requires"].node.value != REQUIRED_HERMES_VERSION:
        _add(findings, rel_path, m["hermes_requires"].key_line, "DIST_HERMES_REQUIRES_INVALID", f"hermes_requires must be {REQUIRED_HERMES_VERSION!r}")

    if "distribution_owned" not in m:
        _add(findings, rel_path, 1, "DIST_OWNED_MISSING", "missing explicit 'distribution_owned' list")
    else:
        entry = m["distribution_owned"]
        items = entry.node.value
        if not isinstance(items, list) or not all(isinstance(i.value, str) for i in items):
            _add(findings, rel_path, entry.key_line, "DIST_OWNED_INVALID", "distribution_owned must be a list of file names")
        else:
            names = [i.value for i in items]
            if len(names) != len(set(names)) or set(names) != EXPECTED_DISTRIBUTION_OWNED:
                expected = ", ".join(sorted(EXPECTED_DISTRIBUTION_OWNED))
                _add(findings, rel_path, entry.key_line, "DIST_OWNED_INVALID", f"distribution_owned must list exactly [{expected}]")


def _check_config_yaml(
    root: Path,
    profile_name: str,
    path: Path,
    file_cache: dict[Path, tuple[bytes, str]],
    findings: list[Finding],
) -> YamlNode | None:
    cached = file_cache.get(path)
    if cached is None:
        return None
    rel_path = _rel(root, path)
    try:
        parsed = parse_yaml_strict(cached[1])
    except YamlError as err:
        _add(findings, rel_path, err.line, err.code, err.message)
        return None
    if parsed is None:
        return None
    if not isinstance(parsed.value, dict):
        _add(findings, rel_path, 1, "CONFIG_INVALID_ROOT", "config.yaml must be a YAML mapping")
        return None
    m: dict[str, YamlEntry] = parsed.value

    if "agent" in m and isinstance(m["agent"].node.value, dict):
        agent_map: dict[str, YamlEntry] = m["agent"].node.value
        if "system_prompt" in agent_map:
            _add(findings, rel_path, agent_map["system_prompt"].key_line, "CONFIG_SYSTEM_PROMPT_FORBIDDEN", "agent.system_prompt is forbidden")
        if "disabled_toolsets" in agent_map:
            _add(findings, rel_path, agent_map["disabled_toolsets"].key_line, "CONFIG_DISABLED_TOOLSETS_FORBIDDEN", "agent.disabled_toolsets is forbidden")

    if "agent.system_prompt" in m:
        _add(findings, rel_path, m["agent.system_prompt"].key_line, "CONFIG_SYSTEM_PROMPT_FORBIDDEN", "dotted key 'agent.system_prompt' is forbidden")
    if "agent.disabled_toolsets" in m:
        _add(findings, rel_path, m["agent.disabled_toolsets"].key_line, "CONFIG_DISABLED_TOOLSETS_FORBIDDEN", "dotted key 'agent.disabled_toolsets' is forbidden")

    if profile_name == "security-reviewer":
        for key, entry in m.items():
            head = key.split(".", 1)[0]
            if key in SECURITY_REVIEWER_FORBIDDEN_CONFIG_KEYS or head in SECURITY_REVIEWER_FORBIDDEN_CONFIG_KEYS:
                _add(findings, rel_path, entry.key_line, "SECURITY_REVIEWER_ROUTING_CONFIG", f"non-routed adversarial profile is persona-only; {key!r} is forbidden")
    return parsed


def validate_repository(root: Path, required_profiles: list[str]) -> tuple[int, list[Finding]]:
    """Run all static checks on root; return (profiles_checked, findings)."""
    findings: list[Finding] = []
    regular_files, file_cache = _scan_tree(root, findings)
    _check_privacy_tree(root, regular_files, file_cache, findings)

    root_gi = root / ".gitignore"
    if not root_gi.exists() or _has_symlink_component(root, root_gi) or not root_gi.is_file():
        _add(findings, ".gitignore", 1, "REQUIRED_FILE_MISSING", "required root '.gitignore' is missing")
    else:
        _check_gitignore(root, root_gi, file_cache, findings)

    base_dir = root / "base"
    base_soul_path = base_dir / "SOUL.base.md"
    base_soul_bytes: bytes | None = None
    if not base_dir.is_symlink():
        if not base_soul_path.exists() or _has_symlink_component(root, base_soul_path) or not base_soul_path.is_file():
            _add(findings, "base/SOUL.base.md", 1, "BASE_SOUL_MISSING", "base/SOUL.base.md is missing")
        elif base_soul_path in file_cache:
            base_soul_bytes = file_cache[base_soul_path][0]
            if not base_soul_bytes:
                _add(findings, "base/SOUL.base.md", 1, "BASE_SOUL_EMPTY", "base/SOUL.base.md must not be empty")

    profiles_dir = root / "profiles"
    profile_dirs: list[Path] = []
    if profiles_dir.exists() and not profiles_dir.is_symlink() and profiles_dir.is_dir():
        try:
            for entry in sorted(os.scandir(profiles_dir), key=lambda e: e.name):
                if not entry.is_symlink() and entry.is_dir(follow_symlinks=False):
                    profile_dirs.append(Path(entry.path))
        except OSError:
            pass  # Already recorded as FILE_UNREADABLE during _scan_tree

    found_names = {p.name for p in profile_dirs}
    for req_name in required_profiles:
        if req_name not in found_names:
            _add(findings, f"profiles/{req_name}", 1, "PROFILE_MISSING", f"required profile {req_name!r} not found")

    parsed_configs: dict[Path, YamlNode] = {}
    for pdir in profile_dirs:
        pname = pdir.name
        for fname in REQUIRED_PROFILE_FILES:
            fpath = pdir / fname
            if not fpath.exists() or _has_symlink_component(root, fpath) or not fpath.is_file():
                _add(findings, _rel(root, fpath), 1, "REQUIRED_FILE_MISSING", f"required file {fname!r} is missing")

        for forbidden, code, msg in (
            ("mcp.json", "MCP_JSON_FORBIDDEN", "mcp.json is forbidden in profiles"),
            ("skills", "SKILLS_DIR_FORBIDDEN", "skills/ directory is forbidden in profiles"),
        ):
            target = pdir / forbidden
            if target.exists() or target.is_symlink():
                _add(findings, _rel(root, target), 1, code, msg)

        dist_path = pdir / "distribution.yaml"
        if dist_path in file_cache:
            _check_distribution_yaml(root, pname, dist_path, file_cache, findings)

        soul_path = pdir / "SOUL.md"
        if base_soul_bytes and soul_path in file_cache:
            if not file_cache[soul_path][0].startswith(base_soul_bytes):
                _add(findings, _rel(root, soul_path), 1, "SOUL_BASE_PREFIX_MISMATCH", "SOUL.md does not start with exact bytes of base/SOUL.base.md")

        config_path = pdir / "config.yaml"
        if config_path in file_cache:
            parsed = _check_config_yaml(root, pname, config_path, file_cache, findings)
            if parsed is not None:
                parsed_configs[config_path] = parsed

        gi_path = pdir / ".gitignore"
        if gi_path in file_cache:
            _check_gitignore(root, gi_path, file_cache, findings)

    check_shipped_lists(
        root,
        regular_files,
        file_cache,
        parsed_configs,
        lambda p, ln, code, msg: _add(findings, p, ln, code, msg),
    )
    findings.sort(key=lambda f: (f.path, f.line, f.code, f.message))
    return len(profile_dirs), findings


def _parse_args(argv: list[str]) -> argparse.Namespace:
    default_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Static validator for OuroAgentProfiles.")
    parser.add_argument("--root", type=Path, default=default_root, help="Repository root directory.")
    parser.add_argument(
        "--require-profiles",
        nargs="+",
        default=[],
        metavar="NAME",
        help="Profile directory names that must exist (space- or comma-separated).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    try:
        args = _parse_args(sys.argv[1:] if argv is None else argv)
        root: Path = args.root
        if not root.exists() or not root.is_dir():
            print(f"error: repository root is not a directory: {root}", file=sys.stderr)
            return 2
        required = [item.strip() for tok in args.require_profiles for item in tok.split(",") if item.strip()]
        profile_count, findings = validate_repository(root, required)
        for finding in findings:
            print(finding.format())
        p_label = "profile" if profile_count == 1 else "profiles"
        f_label = "finding" if len(findings) == 1 else "findings"
        print(f"{profile_count} {p_label} checked, {len(findings)} {f_label}")
        return 0 if not findings else 1
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 2
    except Exception as exc:  # pragma: no cover
        print(f"internal error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
