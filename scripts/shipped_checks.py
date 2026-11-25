"""Three-class security-reviewer shipping checks (manifests, Python AST, shell/docs)."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path
from typing import Any, Callable

from yaml_subset import YamlEntry, YamlError, YamlNode, parse_yaml_strict, split_lines_strict

INSTALL_LIST_KEYS = frozenset({
    "default_install_profiles", "default_profiles", "install_profiles",
    "routed_profiles", "default_install",
})
ROUTED_PROFILE_NAMES = frozenset(
    {"plan-author", "builder", "reviewer", "researcher", "docs-writer", "gate-runner"}
)

SEC_REV_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_-])security-reviewer(?![A-Za-z0-9_-])")
ROUTED_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9_-])(?:" + "|".join(sorted(ROUTED_PROFILE_NAMES)) + r")(?![A-Za-z0-9_-])"
)
HERMES_INSTALL_RE = re.compile(r"(?<![A-Za-z0-9_-])hermes\s+profile\s+install(?![A-Za-z0-9_-])")
PROFILES_GLOB_RE = re.compile(r"(?<![A-Za-z0-9_-])profiles/\*(?![A-Za-z0-9_-])")
PROFILE_ROUTES_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_-])profile_routes(?![A-Za-z0-9_-])")
SHELL_GUARD_RE = re.compile(r"\b(?:continue|return|exit)\b|!=")
FENCE_OPEN_RE = re.compile(r"^\s*```([A-Za-z0-9_+-]*)\s*$")
FENCE_CLOSE_RE = re.compile(r"^\s*```\s*$")

EmitFn = Callable[[str, int, str, str], None]


def is_profile_routes_key(key: str) -> bool:
    return (
        key == "profile_routes"
        or key.startswith("profile_routes.")
        or ".profile_routes." in key
        or key.endswith(".profile_routes")
    )


def _find_security_reviewer_recursive(obj: Any) -> int | None:
    """Return source line (or 1 for JSON) if security-reviewer appears as any key or scalar."""
    if isinstance(obj, YamlNode):
        val = obj.value
        if val == "security-reviewer":
            return obj.line
        if isinstance(val, list):
            for item in val:
                hit = _find_security_reviewer_recursive(item)
                if hit is not None:
                    return hit
        elif isinstance(val, dict):
            for k, entry in val.items():
                if k == "security-reviewer":
                    return entry.key_line
                hit = _find_security_reviewer_recursive(entry.node)
                if hit is not None:
                    return hit
        return None
    if obj == "security-reviewer":
        return 1
    if isinstance(obj, list):
        return 1 if any(_find_security_reviewer_recursive(i) is not None for i in obj) else None
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "security-reviewer" or _find_security_reviewer_recursive(v) is not None:
                return 1
    return None


def _extract_string_members(obj: Any) -> list[tuple[str, int]]:
    """Extract (string, line) members from a list or dict keys in YAML/JSON."""
    val = obj.value if isinstance(obj, YamlNode) else obj
    out: list[tuple[str, int]] = []
    if isinstance(val, list):
        for item in val:
            iv = item.value if isinstance(item, YamlNode) else item
            il = item.line if isinstance(item, YamlNode) else 1
            if isinstance(iv, str):
                out.append((iv, il))
            elif isinstance(iv, dict):
                for dk, dv in iv.items():
                    dl = dv.key_line if isinstance(dv, YamlEntry) else il
                    dv_node = dv.node if isinstance(dv, YamlEntry) else dv
                    dv_val = dv_node.value if isinstance(dv_node, YamlNode) else dv_node
                    if isinstance(dv_val, str):
                        out.append((dv_val, dl))
                    out.append((dk, dl))
    elif isinstance(val, dict):
        for dk, dv in val.items():
            dl = dv.key_line if isinstance(dv, YamlEntry) else 1
            out.append((dk, dl))
    return out


def check_manifest_struct(
    rel_path: str,
    obj: Any,
    emit: EmitFn,
    *,
    is_profile_config: bool,
    line_offset: int = 0,
) -> None:
    """Class 1: walk parsed YAML/JSON for profile_routes or install lists with non-routed profile."""
    val = obj.value if isinstance(obj, YamlNode) else obj
    if isinstance(val, dict):
        for key, raw_val in val.items():
            child = raw_val.node if isinstance(raw_val, YamlEntry) else raw_val
            child_val = child.value if isinstance(child, YamlNode) else child
            if is_profile_routes_key(key):
                if key == "profile_routes" and isinstance(child_val, dict):
                    for sub_key in ("profiles", "default"):
                        if sub_key in child_val:
                            sub_raw = child_val[sub_key]
                            sub_target = sub_raw.node if isinstance(sub_raw, YamlEntry) else sub_raw
                            hit = _find_security_reviewer_recursive(sub_target)
                            if hit is not None:
                                emit(rel_path, hit + line_offset, "SECURITY_REVIEWER_IN_ROUTE_ALLOWLIST", "non-routed adversarial profile must never appear in route allowlist")
                else:
                    hit = _find_security_reviewer_recursive(child)
                    if hit is not None:
                        emit(rel_path, hit + line_offset, "SECURITY_REVIEWER_IN_ROUTE_ALLOWLIST", "non-routed adversarial profile must never appear in route allowlist")
            elif key in INSTALL_LIST_KEYS:
                hit = _find_security_reviewer_recursive(child)
                if hit is not None:
                    emit(rel_path, hit + line_offset, "SECURITY_REVIEWER_IN_INSTALL_LIST", "non-routed adversarial profile must never appear in a default install list")
            elif not is_profile_config and isinstance(child_val, (list, dict)):
                members = _extract_string_members(child)
                names = {name for name, _ in members}
                if "security-reviewer" in names and (names & ROUTED_PROFILE_NAMES):
                    sec_line = next(ln for name, ln in members if name == "security-reviewer")
                    emit(rel_path, sec_line + line_offset, "SECURITY_REVIEWER_IN_INSTALL_LIST", "non-routed adversarial profile combined with routed profiles in shipped list")
            check_manifest_struct(rel_path, child, emit, is_profile_config=is_profile_config, line_offset=line_offset)
    elif isinstance(val, list):
        for item in val:
            check_manifest_struct(rel_path, item, emit, is_profile_config=is_profile_config, line_offset=line_offset)


def _docstring_expr_ids(tree: ast.AST) -> set[int]:
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.body and isinstance(node.body[0], ast.Expr):
                val = node.body[0].value
                if isinstance(val, ast.Constant) and isinstance(val.value, str):
                    ids.add(id(val))
    return ids


def _resolve_ast_str(node: ast.AST, aliases: dict[str, str]) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name) and node.id in aliases:
        return aliases[node.id]
    return None


def _ast_contains_sec_rev(node: ast.AST, aliases: dict[str, str]) -> int | None:
    val = _resolve_ast_str(node, aliases)
    if val is not None and SEC_REV_TOKEN_RE.search(val):
        return getattr(node, "lineno", 1)
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        for elt in node.elts:
            hit = _ast_contains_sec_rev(elt, aliases)
            if hit is not None:
                return hit
    elif isinstance(node, ast.Dict):
        for k, v in zip(node.keys, node.values):
            if k is not None:
                hit = _ast_contains_sec_rev(k, aliases)
                if hit is not None:
                    return hit
            hit = _ast_contains_sec_rev(v, aliases)
            if hit is not None:
                return hit
    return None


def check_python_script(rel_path: str, text: str, emit: EmitFn) -> None:
    """Class 2: AST check for Python scripts (ignores docstrings and refusal guards)."""
    try:
        tree = ast.parse(text, filename=rel_path)
    except SyntaxError as err:
        emit(rel_path, err.lineno or 1, "PYTHON_SYNTAX_ERROR", f"invalid Python syntax: {err.msg}")
        return
    doc_ids = _docstring_expr_ids(tree)
    aliases: dict[str, str] = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
            if isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
                aliases[stmt.targets[0].id] = stmt.value.value
        elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) and stmt.value is not None:
            if isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
                aliases[stmt.target.id] = stmt.value.value

    reported: set[tuple[int, str]] = set()

    def report(line: int, code: str, msg: str) -> None:
        if (line, code) not in reported:
            reported.add((line, code))
            emit(rel_path, line, code, msg)

    for node in ast.walk(tree):
        if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            resolved = [s for elt in node.elts if (s := _resolve_ast_str(elt, aliases)) is not None]
            exact_set = set(resolved)
            if "security-reviewer" in exact_set and (exact_set & ROUTED_PROFILE_NAMES):
                report(node.lineno, "SECURITY_REVIEWER_IN_INSTALL_LIST", "Python collection combines non-routed adversarial profile with routed profiles")
            if {"hermes", "profile", "install"}.issubset(exact_set) and any(
                SEC_REV_TOKEN_RE.search(s) or PROFILES_GLOB_RE.search(s) for s in resolved
            ):
                report(node.lineno, "SECURITY_REVIEWER_IN_INSTALL_LIST", "install command list targets non-routed adversarial profile or unguarded wildcard")
        elif isinstance(node, ast.Dict):
            keys_str: set[str] = set()
            for k, v in zip(node.keys, node.values):
                if k is None:
                    continue
                ks = _resolve_ast_str(k, aliases)
                if ks is None:
                    continue
                keys_str.add(ks)
                if is_profile_routes_key(ks):
                    hit = _ast_contains_sec_rev(v, aliases)
                    if hit is not None:
                        report(hit, "SECURITY_REVIEWER_IN_ROUTE_ALLOWLIST", "non-routed adversarial profile must never appear in route allowlist")
                elif ks in INSTALL_LIST_KEYS:
                    hit = _ast_contains_sec_rev(v, aliases)
                    if hit is not None:
                        report(hit, "SECURITY_REVIEWER_IN_INSTALL_LIST", "non-routed adversarial profile must never appear in a default install list")
            if "security-reviewer" in keys_str and (keys_str & ROUTED_PROFILE_NAMES):
                report(node.lineno, "SECURITY_REVIEWER_IN_INSTALL_LIST", "Python dict combines non-routed adversarial profile with routed profiles")
        elif isinstance(node, ast.Call):
            tokens: list[str] = []
            for arg in node.args:
                s = _resolve_ast_str(arg, aliases)
                if s is not None:
                    tokens.append(s)
                elif isinstance(arg, (ast.List, ast.Tuple)):
                    tokens.extend(es for elt in arg.elts if (es := _resolve_ast_str(elt, aliases)) is not None)
            joined = " ".join(tokens)
            if HERMES_INSTALL_RE.search(joined) and (
                SEC_REV_TOKEN_RE.search(joined) or PROFILES_GLOB_RE.search(joined)
            ):
                report(node.lineno, "SECURITY_REVIEWER_IN_INSTALL_LIST", "install call targets non-routed adversarial profile or unguarded wildcard")
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in doc_ids:
            if HERMES_INSTALL_RE.search(node.value) and (
                SEC_REV_TOKEN_RE.search(node.value) or PROFILES_GLOB_RE.search(node.value)
            ):
                report(node.lineno, "SECURITY_REVIEWER_IN_INSTALL_LIST", "command string installs non-routed adversarial profile or unguarded wildcard")


def _strip_shell_comment(line: str) -> str:
    in_single = False
    in_double = False
    escaped = False
    out: list[str] = []
    for idx, ch in enumerate(line):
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
        if ch == "\\":
            out.append(ch)
            escaped = not escaped
            continue
        if ch == "#" and (idx == 0 or line[idx - 1].isspace()):
            break
        if ch == '"':
            in_double = True
        elif ch == "'":
            in_single = True
        out.append(ch)
    return "".join(out)


def _shell_logical_statements(text: str) -> list[tuple[int, str]]:
    """Join backslash line continuations and multi-line (...) arrays with starting line numbers."""
    raw_lines = split_lines_strict(text)
    joined: list[tuple[int, str]] = []
    idx = 0
    while idx < len(raw_lines):
        start_line = idx + 1
        line = raw_lines[idx]
        if start_line == 1 and line.startswith("#!"):
            idx += 1
            continue
        buf = _strip_shell_comment(line)
        while buf.rstrip().endswith("\\") and idx + 1 < len(raw_lines):
            idx += 1
            buf = buf.rstrip()[:-1] + " " + _strip_shell_comment(raw_lines[idx])
        joined.append((start_line, buf))
        idx += 1

    statements: list[tuple[int, str]] = []
    idx = 0
    while idx < len(joined):
        start_line, stmt = joined[idx]
        if "(" in stmt and ")" not in stmt:
            parts = [stmt]
            while idx + 1 < len(joined) and ")" not in joined[idx][1]:
                idx += 1
                parts.append(joined[idx][1])
                if ")" in joined[idx][1]:
                    break
            statements.append((start_line, " ".join(parts)))
        else:
            statements.append((start_line, stmt))
        idx += 1
    return statements


def check_shell_text(
    rel_path: str, text: str, emit: EmitFn, *, line_offset: int = 0
) -> None:
    """Class 3: word-boundary check over shell scripts, Makefiles, and fenced shell blocks."""
    statements = _shell_logical_statements(text)
    has_install = False
    glob_line: int | None = None
    has_sec_rev_guard = False

    for lineno, stmt in statements:
        if HERMES_INSTALL_RE.search(stmt):
            has_install = True
        if PROFILES_GLOB_RE.search(stmt) and glob_line is None:
            glob_line = lineno
        if SEC_REV_TOKEN_RE.search(stmt):
            if PROFILE_ROUTES_TOKEN_RE.search(stmt):
                emit(rel_path, lineno + line_offset, "SECURITY_REVIEWER_IN_ROUTE_ALLOWLIST", "non-routed adversarial profile must never appear in route allowlist")
            elif HERMES_INSTALL_RE.search(stmt):
                emit(rel_path, lineno + line_offset, "SECURITY_REVIEWER_IN_INSTALL_LIST", "non-routed adversarial profile must never be passed to profile install")
            elif ROUTED_TOKEN_RE.search(stmt):
                emit(rel_path, lineno + line_offset, "SECURITY_REVIEWER_IN_INSTALL_LIST", "non-routed adversarial profile combined with routed profiles in shell list")
            elif SHELL_GUARD_RE.search(stmt):
                has_sec_rev_guard = True

    if has_install and glob_line is not None and not has_sec_rev_guard:
        emit(
            rel_path,
            glob_line + line_offset,
            "SECURITY_REVIEWER_IN_INSTALL_LIST",
            "unguarded profiles wildcard passed to profile install would include non-routed adversarial profile",
        )


def check_markdown_fences(rel_path: str, text: str, emit: EmitFn) -> None:
    """Inspect fenced shell, YAML, and JSON blocks in Markdown docs."""
    lines = split_lines_strict(text)
    in_fence = False
    lang = ""
    fence_start = 0
    buf: list[str] = []
    for lineno, line in enumerate(lines, start=1):
        if not in_fence:
            m = FENCE_OPEN_RE.match(line)
            if m:
                in_fence = True
                lang = m.group(1).lower()
                fence_start = lineno
                buf = []
            continue
        if FENCE_CLOSE_RE.match(line):
            block = "\n".join(buf)
            if lang in ("sh", "bash", "shell", "zsh"):
                check_shell_text(rel_path, block, emit, line_offset=fence_start)
            elif lang in ("yaml", "yml") and SEC_REV_TOKEN_RE.search(block):
                try:
                    node = parse_yaml_strict(block)
                except YamlError:
                    node = None
                if node is not None:
                    check_manifest_struct(rel_path, node, emit, is_profile_config=False, line_offset=fence_start)
            elif lang == "json" and SEC_REV_TOKEN_RE.search(block):
                try:
                    data = json.loads(block)
                except json.JSONDecodeError:
                    data = None
                if data is not None:
                    check_manifest_struct(rel_path, data, emit, is_profile_config=False, line_offset=fence_start)
            in_fence = False
            continue
        buf.append(line)


def _is_shell_or_makefile(path: Path, text: str) -> bool:
    suffix = path.suffix.lower()
    if suffix in (".sh", ".bash", ".zsh", ".mk") or path.name == "Makefile":
        return True
    first = split_lines_strict(text)[0] if text else ""
    return first.startswith("#!") and any(sh in first for sh in ("/sh", "bash", "zsh", "dash"))


def check_shipped_lists(
    root: Path,
    regular_files: list[Path],
    file_cache: dict[Path, tuple[bytes, str]],
    parsed_configs: dict[Path, YamlNode],
    emit: EmitFn,
) -> None:
    """Apply the three-class security-reviewer shipping rule outside tests/."""
    for path in regular_files:
        parts = path.relative_to(root).parts
        if parts and parts[0] == "tests":
            continue
        cached = file_cache.get(path)
        if cached is None:
            continue
        text = cached[1]
        rel_path = path.relative_to(root).as_posix()
        suffix = path.suffix.lower()
        if suffix in (".yaml", ".yml"):
            if path in parsed_configs:
                check_manifest_struct(rel_path, parsed_configs[path], emit, is_profile_config=True)
                continue
            if len(parts) == 3 and parts[0] == "profiles" and parts[2] in ("distribution.yaml", "config.yaml"):
                continue
            try:
                node = parse_yaml_strict(text)
            except YamlError as err:
                emit(rel_path, err.line, err.code, err.message)
                continue
            if node is not None:
                check_manifest_struct(rel_path, node, emit, is_profile_config=False)
        elif suffix == ".json":
            if len(parts) >= 3 and parts[0] == "profiles" and path.name == "mcp.json":
                continue
            try:
                data = json.loads(text)
            except json.JSONDecodeError as err:
                emit(rel_path, err.lineno, "JSON_SYNTAX_ERROR", f"invalid JSON: {err.msg}")
                continue
            check_manifest_struct(rel_path, data, emit, is_profile_config=False)
        elif suffix == ".py":
            check_python_script(rel_path, text, emit)
        elif _is_shell_or_makefile(path, text):
            check_shell_text(rel_path, text, emit)
        elif suffix == ".md":
            check_markdown_fences(rel_path, text, emit)
