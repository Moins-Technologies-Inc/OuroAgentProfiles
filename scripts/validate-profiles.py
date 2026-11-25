#!/usr/bin/env python3
"""Static validator for OuroAgentProfiles (Python standard library only).

Checks plan AI-003 sections 1.6 and 1.9 without network access, subprocesses,
or symlink traversal. Exit codes: 0 = pass, 1 = findings, 2 = usage/error.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MAX_LINES = 800
REQUIRED_HERMES_VERSION = ">=0.22.5"
REQUIRED_PROFILE_FILES = ("distribution.yaml", "SOUL.md", "config.yaml", ".gitignore")
EXPECTED_DISTRIBUTION_OWNED = frozenset({"SOUL.md", "config.yaml", "distribution.yaml"})
SECURITY_REVIEWER_FORBIDDEN_CONFIG_KEYS = frozenset(
    {"model", "providers", "custom_providers", "fallback_providers", "delegation"}
)
INSTALL_LIST_KEYS = frozenset({
    "default_install_profiles", "default_profiles", "install_profiles",
    "routed_profiles", "default_install",
})
ROUTED_PROFILE_NAMES = frozenset(
    {"plan-author", "builder", "reviewer", "researcher", "docs-writer", "gate-runner"}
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
INT_RE = re.compile(r"^-?(?:0|[1-9]\d*)$")
FLOAT_RE = re.compile(r"^-?(?:0|[1-9]\d*)\.\d+$")
BLOCK_SCALAR_RE = re.compile(r"^[|>][+-]?\d*$")

PRIVACY_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("home-path", re.compile("/" + "home" + "/")),
    ("lan-192-168", re.compile("192" + r"\." + "168" + r"\.")),
    ("lan-10", re.compile("10" + r"\.[0-9]+\.")),
)


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    code: str
    message: str

    def format(self) -> str:
        return f"{self.path}:{self.line}: {self.code}: {self.message}"


@dataclass(frozen=True)
class YamlNode:
    value: Any
    line: int


@dataclass(frozen=True)
class YamlEntry:
    key_line: int
    node: YamlNode


class YamlError(Exception):
    def __init__(self, line: int, code: str, message: str) -> None:
        super().__init__(message)
        self.line = line
        self.code = code
        self.message = message


def _add(findings: list[Finding], path: str, line: int, code: str, msg: str) -> None:
    findings.append(Finding(path, line, code, msg))


def _strip_comment_and_check_tabs(raw: str, lineno: int) -> str:
    """Strip inline comments outside quotes; reject tabs and unclosed quotes."""
    in_single = False
    in_double = False
    escaped = False
    out: list[str] = []
    for idx, ch in enumerate(raw):
        if in_double:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_double = False
            continue
        if in_single:
            out.append(ch)
            if ch == "'":
                in_single = False
            continue
        if ch == "\t":
            raise YamlError(lineno, "YAML_TAB_INDENT", "tabs are forbidden in YAML")
        if ch == "#" and (idx == 0 or raw[idx - 1] == " "):
            break
        if ch == '"':
            in_double = True
        elif ch == "'":
            in_single = True
        out.append(ch)
    if in_single or in_double:
        raise YamlError(lineno, "YAML_SYNTAX_ERROR", "unclosed quoted string")
    return "".join(out)


def _preprocess_yaml(text: str) -> list[tuple[int, int, str]]:
    """Return non-empty (lineno, indent, stripped_text) tuples."""
    result: list[tuple[int, int, str]] = []
    for lineno, raw_line in enumerate(text.splitlines(), start=1):
        raw = raw_line.rstrip("\r")
        stripped = raw.strip()
        if stripped in ("---", "...") or raw.startswith("--- ") or raw.startswith("... "):
            raise YamlError(lineno, "YAML_MULTI_DOC", "multi-document markers are not supported")
        cleaned = _strip_comment_and_check_tabs(raw, lineno)
        if not cleaned.strip():
            continue
        indent = len(cleaned) - len(cleaned.lstrip(" "))
        content = cleaned[indent:].rstrip(" ")
        if content.startswith("%"):
            raise YamlError(lineno, "YAML_SYNTAX_ERROR", "YAML directives are not supported")
        result.append((lineno, indent, content))
    return result


def _parse_double_quoted(raw: str, lineno: int) -> str:
    chars: list[str] = []
    idx = 1
    length = len(raw)
    escapes = {'"': '"', "\\": "\\", "n": "\n", "t": "\t", "r": "\r", "/": "/"}
    while idx < length:
        ch = raw[idx]
        if ch == "\\":
            idx += 1
            if idx >= length or raw[idx] not in escapes:
                raise YamlError(lineno, "YAML_SYNTAX_ERROR", "invalid escape sequence")
            chars.append(escapes[raw[idx]])
            idx += 1
            continue
        if ch == '"':
            if raw[idx + 1 :].strip():
                raise YamlError(lineno, "YAML_SYNTAX_ERROR", "trailing text after quote")
            return "".join(chars)
        chars.append(ch)
        idx += 1
    raise YamlError(lineno, "YAML_SYNTAX_ERROR", "unclosed double-quoted string")


def _parse_single_quoted(raw: str, lineno: int) -> str:
    chars: list[str] = []
    idx = 1
    length = len(raw)
    while idx < length:
        ch = raw[idx]
        if ch == "'":
            if idx + 1 < length and raw[idx + 1] == "'":
                chars.append("'")
                idx += 2
                continue
            if raw[idx + 1 :].strip():
                raise YamlError(lineno, "YAML_SYNTAX_ERROR", "trailing text after quote")
            return "".join(chars)
        chars.append(ch)
        idx += 1
    raise YamlError(lineno, "YAML_SYNTAX_ERROR", "unclosed single-quoted string")


def _parse_flow_sequence(raw: str, lineno: int) -> YamlNode:
    """Parse a single-line flat flow sequence of scalars."""
    if not raw.endswith("]"):
        raise YamlError(lineno, "YAML_UNSUPPORTED_FLOW", "unclosed or multiline flow sequence")
    inner = raw[1:-1].strip()
    if not inner:
        return YamlNode([], lineno)
    parts: list[str] = []
    buf: list[str] = []
    in_single = False
    in_double = False
    escaped = False
    for ch in inner:
        if in_double:
            buf.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_double = False
            continue
        if in_single:
            buf.append(ch)
            if ch == "'":
                in_single = False
            continue
        if ch in ("[", "]", "{", "}"):
            raise YamlError(lineno, "YAML_UNSUPPORTED_FLOW", "nested flow collections are not supported")
        if ch == '"':
            in_double = True
            buf.append(ch)
        elif ch == "'":
            in_single = True
            buf.append(ch)
        elif ch == ",":
            token = "".join(buf).strip()
            if not token:
                raise YamlError(lineno, "YAML_SYNTAX_ERROR", "empty item in flow sequence")
            parts.append(token)
            buf = []
        else:
            buf.append(ch)
    last = "".join(buf).strip()
    if not last:
        raise YamlError(lineno, "YAML_SYNTAX_ERROR", "trailing comma in flow sequence")
    parts.append(last)
    return YamlNode([_parse_scalar(p, lineno, allow_flow_seq=False) for p in parts], lineno)


def _parse_scalar(raw: str, lineno: int, *, allow_flow_seq: bool = True) -> YamlNode:
    val = raw.strip()
    if not val:
        return YamlNode(None, lineno)
    if val[0] in ("&", "*"):
        raise YamlError(lineno, "YAML_ANCHOR_ALIAS", "anchors and aliases are not supported")
    if val[0] == "!":
        raise YamlError(lineno, "YAML_TAG_FORBIDDEN", "YAML tags are not supported")
    if val[0] in ("{", "}"):
        raise YamlError(lineno, "YAML_UNSUPPORTED_FLOW", "flow mappings are not supported")
    if val[0] == "[":
        if not allow_flow_seq:
            raise YamlError(lineno, "YAML_UNSUPPORTED_FLOW", "nested flow collections are not supported")
        return _parse_flow_sequence(val, lineno)
    if val[0] == "]":
        raise YamlError(lineno, "YAML_UNSUPPORTED_FLOW", "unexpected flow delimiter")
    if BLOCK_SCALAR_RE.match(val):
        raise YamlError(lineno, "YAML_UNSUPPORTED_BLOCK_SCALAR", "block scalars are not supported")
    if val[0] == '"':
        return YamlNode(_parse_double_quoted(val, lineno), lineno)
    if val[0] == "'":
        return YamlNode(_parse_single_quoted(val, lineno), lineno)
    if val[0] in ("@", "`", "?", "%"):
        raise YamlError(lineno, "YAML_SYNTAX_ERROR", "unsupported YAML token")
    if val in ("null", "~"):
        return YamlNode(None, lineno)
    if val == "true":
        return YamlNode(True, lineno)
    if val == "false":
        return YamlNode(False, lineno)
    if INT_RE.match(val):
        return YamlNode(int(val), lineno)
    if FLOAT_RE.match(val):
        return YamlNode(float(val), lineno)
    return YamlNode(val, lineno)


def _find_mapping_colon(text: str) -> int:
    in_single = False
    in_double = False
    escaped = False
    length = len(text)
    for idx, ch in enumerate(text):
        if in_double:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_double = False
            continue
        if in_single:
            if ch == "'":
                in_single = False
            continue
        if ch == '"':
            in_double = True
        elif ch == "'":
            in_single = True
        elif ch in ("[", "{"):
            return -1
        elif ch == ":" and (idx + 1 == length or text[idx + 1] == " "):
            return idx
    return -1


def _split_key_value(text: str, lineno: int) -> tuple[str, str]:
    if text.startswith("? ") or text == "?":
        raise YamlError(lineno, "YAML_SYNTAX_ERROR", "complex keys are not supported")
    colon_idx = _find_mapping_colon(text)
    if colon_idx <= 0:
        raise YamlError(lineno, "YAML_SYNTAX_ERROR", "expected 'key: value' mapping entry")
    raw_key = text[:colon_idx].strip()
    rest = text[colon_idx + 1 :].strip()
    if raw_key == "<<" or raw_key[0] in ("&", "*"):
        raise YamlError(lineno, "YAML_ANCHOR_ALIAS", "anchors, aliases, and merge keys are not supported")
    if raw_key[0] == "!":
        raise YamlError(lineno, "YAML_TAG_FORBIDDEN", "YAML tags are not supported")
    if raw_key[0] in ("{", "[", "}", "]"):
        raise YamlError(lineno, "YAML_UNSUPPORTED_FLOW", "flow keys are not supported")
    if raw_key[0] == '"':
        key = _parse_double_quoted(raw_key, lineno)
    elif raw_key[0] == "'":
        key = _parse_single_quoted(raw_key, lineno)
    else:
        key = raw_key
    if not key:
        raise YamlError(lineno, "YAML_SYNTAX_ERROR", "empty mapping key")
    return key, rest


def _parse_block(lines: list[tuple[int, int, str]], idx: int, base_indent: int) -> tuple[YamlNode, int]:
    text = lines[idx][2]
    if text == "-" or text.startswith("- "):
        return _parse_sequence(lines, idx, base_indent)
    return _parse_mapping(lines, idx, base_indent)


def _parse_mapping(lines: list[tuple[int, int, str]], idx: int, base_indent: int) -> tuple[YamlNode, int]:
    mapping: dict[str, YamlEntry] = {}
    first_line = lines[idx][0]
    while idx < len(lines):
        lineno, indent, text = lines[idx]
        if indent < base_indent:
            break
        if indent > base_indent:
            raise YamlError(lineno, "YAML_SYNTAX_ERROR", "unexpected indentation in mapping")
        if text == "-" or text.startswith("- "):
            break
        key, rest = _split_key_value(text, lineno)
        if key in mapping:
            raise YamlError(lineno, "YAML_DUPLICATE_KEY", f"duplicate mapping key {key!r}")
        idx += 1
        if not rest:
            if idx < len(lines) and lines[idx][1] > base_indent:
                val_node, idx = _parse_block(lines, idx, lines[idx][1])
            elif idx < len(lines) and lines[idx][1] == base_indent and (
                lines[idx][2] == "-" or lines[idx][2].startswith("- ")
            ):
                val_node, idx = _parse_sequence(lines, idx, base_indent)
            else:
                val_node = YamlNode(None, lineno)
        else:
            val_node = _parse_scalar(rest, lineno)
            if idx < len(lines) and lines[idx][1] > base_indent:
                raise YamlError(lines[idx][0], "YAML_SYNTAX_ERROR", "unexpected indented block after scalar")
        mapping[key] = YamlEntry(key_line=lineno, node=val_node)
    return YamlNode(mapping, first_line), idx


def _parse_sequence(lines: list[tuple[int, int, str]], idx: int, base_indent: int) -> tuple[YamlNode, int]:
    items: list[YamlNode] = []
    first_line = lines[idx][0]
    while idx < len(lines):
        lineno, indent, text = lines[idx]
        if indent < base_indent:
            break
        if indent > base_indent:
            raise YamlError(lineno, "YAML_SYNTAX_ERROR", "unexpected indentation in sequence")
        if not (text == "-" or text.startswith("- ")):
            break
        raw_after = text[2:] if text.startswith("- ") else ""
        rest = raw_after.lstrip(" ")
        extra_spaces = len(raw_after) - len(rest)
        idx += 1
        if not rest:
            if idx < len(lines) and lines[idx][1] > base_indent:
                item_node, idx = _parse_block(lines, idx, lines[idx][1])
            else:
                item_node = YamlNode(None, lineno)
        elif rest[0] not in ('"', "'", "[", "{", "&", "*", "!") and _find_mapping_colon(rest) > 0:
            item_indent = base_indent + 2 + extra_spaces
            sub_lines: list[tuple[int, int, str]] = [(lineno, item_indent, rest)]
            while idx < len(lines) and lines[idx][1] >= item_indent:
                sub_lines.append(lines[idx])
                idx += 1
            item_node, consumed = _parse_mapping(sub_lines, 0, item_indent)
            if consumed != len(sub_lines):
                raise YamlError(sub_lines[consumed][0], "YAML_SYNTAX_ERROR", "unexpected item content")
        else:
            item_node = _parse_scalar(rest, lineno)
            if idx < len(lines) and lines[idx][1] > base_indent:
                raise YamlError(lines[idx][0], "YAML_SYNTAX_ERROR", "unexpected indentation after item")
        items.append(item_node)
    return YamlNode(items, first_line), idx


def parse_yaml_strict(text: str) -> YamlNode | None:
    """Parse YAML strictly within the supported subset; return None if empty."""
    lines = _preprocess_yaml(text)
    if not lines:
        return None
    if lines[0][1] != 0:
        raise YamlError(lines[0][0], "YAML_SYNTAX_ERROR", "top-level YAML must start at column 0")
    node, consumed = _parse_block(lines, 0, 0)
    if consumed != len(lines):
        raise YamlError(lines[consumed][0], "YAML_SYNTAX_ERROR", "unexpected top-level content")
    return node


def _rel(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def _read_utf8_text(path: Path) -> str | None:
    raw = path.read_bytes()
    if b"\x00" in raw:
        return None
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _scan_tree(root: Path, findings: list[Finding]) -> list[Path]:
    """Walk root without following symlinks; check symlinks and 800-line cap."""
    regular_files: list[Path] = []
    stack = [root]
    while stack:
        current = stack.pop()
        for entry in sorted(os.scandir(current), key=lambda e: e.name):
            if current == root and entry.name == ".git":
                continue
            path = Path(entry.path)
            if entry.is_symlink():
                _add(findings, _rel(root, path), 1, "SYMLINK_FORBIDDEN", "symlink is not allowed in repository tree")
                continue
            if entry.is_dir(follow_symlinks=False):
                stack.append(path)
            elif entry.is_file(follow_symlinks=False):
                regular_files.append(path)
                text = _read_utf8_text(path)
                if text is not None:
                    line_count = len(text.splitlines())
                    if line_count > MAX_LINES:
                        _add(
                            findings,
                            _rel(root, path),
                            MAX_LINES + 1,
                            "FILE_TOO_LONG",
                            f"file has {line_count} lines (maximum is {MAX_LINES})",
                        )
    return regular_files


def _check_privacy_tree(root: Path, regular_files: list[Path], findings: list[Finding]) -> None:
    """Scan base/, profiles/, and docs/ for plan 1.9 privacy patterns."""
    for path in regular_files:
        parts = path.relative_to(root).parts
        if not parts or parts[0] not in ("base", "profiles", "docs"):
            continue
        text = _read_utf8_text(path)
        if text is None:
            continue
        rel_path = _rel(root, path)
        for lineno, line in enumerate(text.splitlines(), start=1):
            for label, pattern in PRIVACY_PATTERNS:
                if pattern.search(line):
                    _add(findings, rel_path, lineno, "PRIVACY_PATTERN", f"matches privacy pattern ({label})")
                    break


def _check_gitignore(root: Path, path: Path, findings: list[Finding]) -> None:
    """Verify a .gitignore covers every entry listed in plan 1.6."""
    rel_path = _rel(root, path)
    entries: dict[str, int] = {}
    for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        stripped = raw.strip()
        if stripped and not stripped.startswith("#"):
            entries.setdefault(stripped, lineno)
    for req in REQUIRED_GITIGNORE_ENTRIES:
        if req == ".env.EXAMPLE":
            if ".env.EXAMPLE" not in entries and ".env.*" not in entries:
                _add(findings, rel_path, 1, "GITIGNORE_ENTRY_MISSING", "missing '.env.EXAMPLE' (or '.env.*')")
            continue
        if req not in entries:
            _add(findings, rel_path, 1, "GITIGNORE_ENTRY_MISSING", f"missing required .gitignore entry {req!r}")
    if "cron/*" in entries and "!cron/jobs.json" in entries:
        if entries["!cron/jobs.json"] < entries["cron/*"]:
            _add(findings, rel_path, entries["!cron/jobs.json"], "GITIGNORE_NEGATION_ORDER", "'!cron/jobs.json' must follow 'cron/*'")


def _check_distribution_yaml(root: Path, profile_name: str, path: Path, findings: list[Finding]) -> None:
    rel_path = _rel(root, path)
    try:
        parsed = parse_yaml_strict(path.read_text(encoding="utf-8"))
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


def _check_config_yaml(root: Path, profile_name: str, path: Path, findings: list[Finding]) -> YamlNode | None:
    rel_path = _rel(root, path)
    try:
        parsed = parse_yaml_strict(path.read_text(encoding="utf-8"))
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

    if profile_name == "security-reviewer":
        for key in sorted(SECURITY_REVIEWER_FORBIDDEN_CONFIG_KEYS):
            if key in m:
                _add(findings, rel_path, m[key].key_line, "SECURITY_REVIEWER_ROUTING_CONFIG", f"security-reviewer is persona-only; {key!r} is forbidden")
    return parsed


def _mentions_security_reviewer(obj: Any) -> int | None:
    """Return source line (or 1 for JSON) if node/object names security-reviewer."""
    if isinstance(obj, YamlNode):
        val = obj.value
        if val == "security-reviewer":
            return obj.line
        if isinstance(val, list):
            for item in val:
                hit = _mentions_security_reviewer(item)
                if hit is not None:
                    return hit
        elif isinstance(val, dict) and "name" in val and val["name"].node.value == "security-reviewer":
            return val["name"].key_line
        return None
    if obj == "security-reviewer":
        return 1
    if isinstance(obj, list):
        return 1 if any(_mentions_security_reviewer(i) is not None for i in obj) else None
    if isinstance(obj, dict) and obj.get("name") == "security-reviewer":
        return 1
    return None


def _check_security_reviewer_struct(rel_path: str, obj: Any, findings: list[Finding]) -> None:
    """Walk parsed YAML or JSON for security-reviewer in routes or install lists."""
    val = obj.value if isinstance(obj, YamlNode) else obj
    if isinstance(val, dict):
        for key, raw_val in val.items():
            child = raw_val.node if isinstance(raw_val, YamlEntry) else raw_val
            child_val = child.value if isinstance(child, YamlNode) else child
            if key == "profile_routes" and isinstance(child_val, dict):
                for sub_key in ("profiles", "default"):
                    if sub_key in child_val:
                        sub_raw = child_val[sub_key]
                        sub_target = sub_raw.node if isinstance(sub_raw, YamlEntry) else sub_raw
                        hit = _mentions_security_reviewer(sub_target)
                        if hit is not None:
                            _add(findings, rel_path, hit, "SECURITY_REVIEWER_IN_ROUTE_ALLOWLIST", "security-reviewer must never appear in profile_routes")
            elif key in INSTALL_LIST_KEYS:
                hit = _mentions_security_reviewer(child)
                if hit is not None:
                    _add(findings, rel_path, hit, "SECURITY_REVIEWER_IN_INSTALL_LIST", "security-reviewer must never appear in a default install list")
            _check_security_reviewer_struct(rel_path, child, findings)
    elif isinstance(val, list):
        for item in val:
            _check_security_reviewer_struct(rel_path, item, findings)


def _check_shipped_lists(
    root: Path,
    regular_files: list[Path],
    parsed_configs: dict[Path, YamlNode],
    findings: list[Finding],
) -> None:
    """Check shipped YAML, JSON, and non-test scripts for security-reviewer lists."""
    for path in regular_files:
        rel_path = _rel(root, path)
        parts = path.relative_to(root).parts
        if parts and parts[0] == "tests":
            continue
        suffix = path.suffix.lower()
        if suffix in (".yaml", ".yml"):
            if path in parsed_configs:
                _check_security_reviewer_struct(rel_path, parsed_configs[path], findings)
                continue
            if len(parts) == 3 and parts[0] == "profiles" and parts[2] in ("distribution.yaml", "config.yaml"):
                continue
            try:
                node = parse_yaml_strict(path.read_text(encoding="utf-8"))
            except YamlError as err:
                _add(findings, rel_path, err.line, err.code, err.message)
                continue
            if node is not None:
                _check_security_reviewer_struct(rel_path, node, findings)
        elif suffix == ".json":
            if len(parts) >= 3 and parts[0] == "profiles" and path.name == "mcp.json":
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                continue
            _check_security_reviewer_struct(rel_path, data, findings)
        elif parts and parts[0] == "scripts":
            name = path.name
            if name == "validate-profiles.py" or name.startswith(("test-", "test_")) or "disposable_harness" in name:
                continue
            text = _read_utf8_text(path)
            if text is None:
                continue
            for lineno, raw in enumerate(text.splitlines(), start=1):
                code_part = raw.split("#", 1)[0]
                if "security-reviewer" not in code_part:
                    continue
                if "profile_routes" in code_part:
                    _add(findings, rel_path, lineno, "SECURITY_REVIEWER_IN_ROUTE_ALLOWLIST", "security-reviewer must never appear in profile_routes")
                elif "hermes profile install" in code_part or any(r in code_part for r in ROUTED_PROFILE_NAMES):
                    _add(findings, rel_path, lineno, "SECURITY_REVIEWER_IN_INSTALL_LIST", "security-reviewer must never appear in a default install list")


def validate_repository(root: Path, required_profiles: list[str]) -> tuple[int, list[Finding]]:
    """Run all static checks on root; return (profiles_checked, findings)."""
    findings: list[Finding] = []
    regular_files = _scan_tree(root, findings)
    _check_privacy_tree(root, regular_files, findings)

    root_gi = root / ".gitignore"
    if root_gi.exists() and not root_gi.is_symlink() and root_gi.is_file():
        _check_gitignore(root, root_gi, findings)

    base_soul_path = root / "base" / "SOUL.base.md"
    base_soul_bytes: bytes | None = None
    if not base_soul_path.exists() or base_soul_path.is_symlink() or not base_soul_path.is_file():
        _add(findings, "base/SOUL.base.md", 1, "BASE_SOUL_MISSING", "base/SOUL.base.md is missing")
    else:
        base_soul_bytes = base_soul_path.read_bytes()
        if not base_soul_bytes:
            _add(findings, "base/SOUL.base.md", 1, "BASE_SOUL_EMPTY", "base/SOUL.base.md must not be empty")

    profiles_dir = root / "profiles"
    profile_dirs: list[Path] = []
    if profiles_dir.exists() and not profiles_dir.is_symlink() and profiles_dir.is_dir():
        for entry in sorted(os.scandir(profiles_dir), key=lambda e: e.name):
            if not entry.is_symlink() and entry.is_dir(follow_symlinks=False):
                profile_dirs.append(Path(entry.path))

    found_names = {p.name for p in profile_dirs}
    for req_name in required_profiles:
        if req_name not in found_names:
            _add(findings, f"profiles/{req_name}", 1, "PROFILE_MISSING", f"required profile {req_name!r} not found")

    parsed_configs: dict[Path, YamlNode] = {}
    for pdir in profile_dirs:
        pname = pdir.name
        for fname in REQUIRED_PROFILE_FILES:
            fpath = pdir / fname
            if not fpath.exists() or fpath.is_symlink() or not fpath.is_file():
                _add(findings, _rel(root, fpath), 1, "REQUIRED_FILE_MISSING", f"required file {fname!r} is missing")

        for forbidden, code, msg in (
            ("mcp.json", "MCP_JSON_FORBIDDEN", "mcp.json is forbidden in profiles"),
            ("skills", "SKILLS_DIR_FORBIDDEN", "skills/ directory is forbidden in profiles"),
        ):
            target = pdir / forbidden
            if target.exists() or target.is_symlink():
                _add(findings, _rel(root, target), 1, code, msg)

        dist_path = pdir / "distribution.yaml"
        if dist_path.exists() and not dist_path.is_symlink() and dist_path.is_file():
            _check_distribution_yaml(root, pname, dist_path, findings)

        soul_path = pdir / "SOUL.md"
        if base_soul_bytes and soul_path.exists() and not soul_path.is_symlink() and soul_path.is_file():
            if not soul_path.read_bytes().startswith(base_soul_bytes):
                _add(findings, _rel(root, soul_path), 1, "SOUL_BASE_PREFIX_MISMATCH", "SOUL.md does not start with exact bytes of base/SOUL.base.md")

        config_path = pdir / "config.yaml"
        if config_path.exists() and not config_path.is_symlink() and config_path.is_file():
            parsed = _check_config_yaml(root, pname, config_path, findings)
            if parsed is not None:
                parsed_configs[config_path] = parsed

        gi_path = pdir / ".gitignore"
        if gi_path.exists() and not gi_path.is_symlink() and gi_path.is_file():
            _check_gitignore(root, gi_path, findings)

    _check_shipped_lists(root, regular_files, parsed_configs, findings)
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
