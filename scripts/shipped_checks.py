"""Strict shipped-file rules ensuring security-reviewer is never routed or default-installed.

Rules applied to every regular UTF-8 file outside `tests/` (no blanket file exemptions):

1. Manifests (`.yaml`, `.yml`, `.json` outside `tests/`, outside
   `profiles/security-reviewer/`, and outside `.github/workflows/*.{yml,yaml}`):
   - Syntax errors fail closed (`YAML_*` or `JSON_SYNTAX_ERROR`).
   - Exact string `security-reviewer` must not occur as any key or scalar value
     anywhere in the document, at any depth, including top-level arrays.
   - Under `profiles/<other>/distribution.yaml` and `profiles/<other>/config.yaml`
     (`<other> != "security-reviewer"`), the string `security-reviewer` must not
     occur anywhere in the file.

2. Shell scripts, Makefiles, `.github/workflows/*.{yml,yaml}` workflow files,
   and EVERY fenced block in Markdown (tagged or not):
   - Joins `\\` line continuations and multi-line `(...)` arrays, strips `#`
     comments outside quotes (handling `\\` escapes outside quotes), and matches
     profile names with identifier boundaries (`(?<![A-Za-z0-9_-])...(?![A-Za-z0-9_-])`).
   - Flags `profile_routes` + `security-reviewer` (`SECURITY_REVIEWER_IN_ROUTE_ALLOWLIST`).
   - Flags `hermes profile install` + `security-reviewer`, or `hermes profile install`
     from a glob or variable over `profiles/` (`profiles/*`, `profiles/$x`,
     `profiles/${x}`, or a loop iterating over `profiles/*`) with NO guard-branch
     exemption (shipped install commands must list routed profile names explicitly).
   - Flags any list or loop header combining `security-reviewer` with any routed
     profile name (`plan-author`, `builder`, `reviewer`, `researcher`,
     `docs-writer`, `gate-runner`).
   - Tagged `yaml`/`yml`/`json` fences and untagged fences containing
     `security-reviewer` are also checked as manifests when they parse cleanly.

3. Python scripts (`.py` outside `tests/`):
   - Parsed with stdlib `ast` (syntax errors fail closed with `PYTHON_SYNTAX_ERROR`).
   - Ignores module/class/function docstrings; allows bare constant definitions
     and defensive equality/membership refusal checks (needed by the route test).
   - Flags top-level and nested list/tuple/set literals, `+` concatenations,
     `+=` augmented assignments, `.append(...)` / `.extend(...)` mutations,
     starred unpackings (`[*R, ...]`), dict keys/values (`profile_routes` or
     install keys or routed+adversarial keys), and `hermes profile install` calls
     or command strings that place `security-reviewer` (directly or through a
     module-level string constant) alongside any routed profile name or into an
     install command.

Known non-detected limits (residual static-analysis boundary):
   - Run-time string construction (f-strings, `"".join(...)`, string slicing,
     `format`, encoding/decoding) and dynamic comprehensions or function returns.
   - Indirection through environment variables, CLI arguments, or values read
     from external files at runtime.
   - Obfuscated shell indirection (`eval`, indirect variable expansion outside
     `profiles/$var`), or un-fenced prose commands in Markdown.
"""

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
PROFILES_VAR_RE = re.compile(
    r"(?<![A-Za-z0-9_-])profiles/\$(?:\{[A-Za-z_][A-Za-z0-9_]*\}|[A-Za-z_][A-Za-z0-9_]*)"
)
PROFILE_ROUTES_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_-])profile_routes(?![A-Za-z0-9_-])")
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


def check_manifest_struct(
    rel_path: str,
    obj: Any,
    emit: EmitFn,
    *,
    line_offset: int = 0,
    in_profile_routes: bool = False,
) -> bool:
    """Class 1: reject exact string `security-reviewer` as any key or value at any depth."""
    found = False
    code = "SECURITY_REVIEWER_IN_ROUTE_ALLOWLIST" if in_profile_routes else "SECURITY_REVIEWER_IN_INSTALL_LIST"
    msg = (
        "non-routed adversarial profile must never appear in route allowlist"
        if in_profile_routes
        else "non-routed adversarial profile must never appear in shipped manifest"
    )
    line = obj.line if isinstance(obj, YamlNode) else 1
    val = obj.value if isinstance(obj, YamlNode) else obj
    if val == "security-reviewer":
        emit(rel_path, line + line_offset, code, msg)
        return True
    if isinstance(val, dict):
        for key, raw_val in val.items():
            key_line = raw_val.key_line if isinstance(raw_val, YamlEntry) else line
            child = raw_val.node if isinstance(raw_val, YamlEntry) else raw_val
            next_pr = in_profile_routes or is_profile_routes_key(key)
            if key == "security-reviewer":
                k_code = "SECURITY_REVIEWER_IN_ROUTE_ALLOWLIST" if next_pr else "SECURITY_REVIEWER_IN_INSTALL_LIST"
                k_msg = (
                    "non-routed adversarial profile must never appear in route allowlist"
                    if next_pr
                    else "non-routed adversarial profile must never appear in shipped manifest"
                )
                emit(rel_path, key_line + line_offset, k_code, k_msg)
                found = True
            if check_manifest_struct(
                rel_path, child, emit, line_offset=line_offset, in_profile_routes=next_pr
            ):
                found = True
    elif isinstance(val, list):
        for item in val:
            if check_manifest_struct(
                rel_path, item, emit, line_offset=line_offset, in_profile_routes=in_profile_routes
            ):
                found = True
    return found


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


def _collect_ast_strings(
    node: ast.AST, aliases: dict[str, str], col_vars: dict[str, set[str]]
) -> set[str]:
    """Recursively collect resolved string literals from collections, +, and starred unpacks."""
    s = _resolve_ast_str(node, aliases)
    if s is not None:
        return {s}
    if isinstance(node, ast.Name):
        return set(col_vars.get(node.id, ()))
    if isinstance(node, ast.Starred):
        return _collect_ast_strings(node.value, aliases, col_vars)
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        out: set[str] = set()
        for elt in node.elts:
            out.update(_collect_ast_strings(elt, aliases, col_vars))
        return out
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _collect_ast_strings(node.left, aliases, col_vars) | _collect_ast_strings(
            node.right, aliases, col_vars
        )
    return set()


def _ast_contains_sec_rev(
    node: ast.AST, aliases: dict[str, str], col_vars: dict[str, set[str]]
) -> int | None:
    for s in _collect_ast_strings(node, aliases, col_vars):
        if SEC_REV_TOKEN_RE.search(s):
            return getattr(node, "lineno", 1)
    if isinstance(node, ast.Dict):
        for k, v in zip(node.keys, node.values):
            if k is not None:
                hit = _ast_contains_sec_rev(k, aliases, col_vars)
                if hit is not None:
                    return hit
            hit = _ast_contains_sec_rev(v, aliases, col_vars)
            if hit is not None:
                return hit
    return None


def _is_collection_expr(node: ast.AST) -> bool:
    return isinstance(node, (ast.List, ast.Tuple, ast.Set)) or (
        isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add)
    )


def _walk_python_block(
    stmts: list[ast.stmt],
    aliases: dict[str, str],
    col_vars: dict[str, set[str]],
    doc_ids: set[int],
    report: Callable[[int, str, str], None],
) -> None:
    """Walk statements sequentially to track collection variables, +=, .append, and .extend."""
    local_cols = {k: set(v) for k, v in col_vars.items()}

    def check_collection_set(lineno: int, items: set[str]) -> None:
        if "security-reviewer" in items and (items & ROUTED_PROFILE_NAMES):
            report(lineno, "SECURITY_REVIEWER_IN_INSTALL_LIST", "Python collection combines non-routed adversarial profile with routed profiles")
        if {"hermes", "profile", "install"}.issubset(items) and any(
            SEC_REV_TOKEN_RE.search(s) or PROFILES_GLOB_RE.search(s) or PROFILES_VAR_RE.search(s)
            for s in items
        ):
            report(lineno, "SECURITY_REVIEWER_IN_INSTALL_LIST", "install command list targets non-routed adversarial profile or unguarded wildcard")

    def inspect_expr(expr: ast.AST) -> None:
        for node in ast.walk(expr):
            if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
                check_collection_set(node.lineno, _collect_ast_strings(node, aliases, local_cols))
            elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
                check_collection_set(node.lineno, _collect_ast_strings(node, aliases, local_cols))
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
                        hit = _ast_contains_sec_rev(v, aliases, local_cols)
                        if hit is not None:
                            report(hit, "SECURITY_REVIEWER_IN_ROUTE_ALLOWLIST", "non-routed adversarial profile must never appear in route allowlist")
                    elif ks in INSTALL_LIST_KEYS:
                        hit = _ast_contains_sec_rev(v, aliases, local_cols)
                        if hit is not None:
                            report(hit, "SECURITY_REVIEWER_IN_INSTALL_LIST", "non-routed adversarial profile must never appear in a default install list")
                if "security-reviewer" in keys_str and (keys_str & ROUTED_PROFILE_NAMES):
                    report(node.lineno, "SECURITY_REVIEWER_IN_INSTALL_LIST", "Python dict combines non-routed adversarial profile with routed profiles")
            elif isinstance(node, ast.Call):
                tokens: list[str] = []
                for arg in node.args:
                    tokens.extend(sorted(_collect_ast_strings(arg, aliases, local_cols)))
                joined = " ".join(tokens)
                if HERMES_INSTALL_RE.search(joined) and (
                    SEC_REV_TOKEN_RE.search(joined)
                    or PROFILES_GLOB_RE.search(joined)
                    or PROFILES_VAR_RE.search(joined)
                ):
                    report(node.lineno, "SECURITY_REVIEWER_IN_INSTALL_LIST", "install call targets non-routed adversarial profile or unguarded wildcard")
            elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in doc_ids:
                if HERMES_INSTALL_RE.search(node.value) and (
                    SEC_REV_TOKEN_RE.search(node.value)
                    or PROFILES_GLOB_RE.search(node.value)
                    or PROFILES_VAR_RE.search(node.value)
                ):
                    report(node.lineno, "SECURITY_REVIEWER_IN_INSTALL_LIST", "command string installs non-routed adversarial profile or unguarded wildcard")

    for stmt in stmts:
        if isinstance(stmt, ast.Assign):
            inspect_expr(stmt.value)
            if len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name) and _is_collection_expr(stmt.value):
                local_cols[stmt.targets[0].id] = _collect_ast_strings(stmt.value, aliases, local_cols)
        elif isinstance(stmt, ast.AnnAssign):
            if stmt.value is not None:
                inspect_expr(stmt.value)
                if isinstance(stmt.target, ast.Name) and _is_collection_expr(stmt.value):
                    local_cols[stmt.target.id] = _collect_ast_strings(stmt.value, aliases, local_cols)
        elif isinstance(stmt, ast.AugAssign):
            inspect_expr(stmt.value)
            if isinstance(stmt.op, ast.Add) and isinstance(stmt.target, ast.Name):
                merged = local_cols.get(stmt.target.id, set()) | _collect_ast_strings(stmt.value, aliases, local_cols)
                local_cols[stmt.target.id] = merged
                check_collection_set(stmt.lineno, merged)
        elif isinstance(stmt, ast.Expr):
            inspect_expr(stmt.value)
            call = stmt.value
            if (
                isinstance(call, ast.Call)
                and isinstance(call.func, ast.Attribute)
                and call.func.attr in ("append", "extend")
                and isinstance(call.func.value, ast.Name)
                and call.args
            ):
                added = _collect_ast_strings(call.args[0], aliases, local_cols)
                merged = local_cols.get(call.func.value.id, set()) | added
                local_cols[call.func.value.id] = merged
                check_collection_set(stmt.lineno, merged)
        elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            _walk_python_block(stmt.body, aliases, local_cols, doc_ids, report)
        elif isinstance(stmt, (ast.If, ast.For, ast.AsyncFor, ast.While)):
            inspect_expr(stmt.test if isinstance(stmt, (ast.If, ast.While)) else stmt.iter)
            _walk_python_block(stmt.body, aliases, local_cols, doc_ids, report)
            if stmt.orelse:
                _walk_python_block(stmt.orelse, aliases, local_cols, doc_ids, report)
        elif isinstance(stmt, (ast.With, ast.AsyncWith)):
            for item in stmt.items:
                inspect_expr(item.context_expr)
            _walk_python_block(stmt.body, aliases, local_cols, doc_ids, report)
        elif isinstance(stmt, ast.Try):
            _walk_python_block(stmt.body, aliases, local_cols, doc_ids, report)
            for handler in stmt.handlers:
                _walk_python_block(handler.body, aliases, local_cols, doc_ids, report)
            if stmt.orelse:
                _walk_python_block(stmt.orelse, aliases, local_cols, doc_ids, report)
            if stmt.finalbody:
                _walk_python_block(stmt.finalbody, aliases, local_cols, doc_ids, report)
        else:
            inspect_expr(stmt)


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

    _walk_python_block(tree.body, aliases, {}, doc_ids, report)


def _strip_shell_comment(line: str) -> str:
    """Strip `#` comments outside quotes, handling `\\` escapes outside and inside double quotes."""
    in_single = False
    in_double = False
    out: list[str] = []
    idx = 0
    length = len(line)
    while idx < length:
        ch = line[idx]
        if in_double:
            out.append(ch)
            if ch == "\\" and idx + 1 < length:
                out.append(line[idx + 1])
                idx += 2
                continue
            if ch == '"':
                in_double = False
            idx += 1
            continue
        if in_single:
            out.append(ch)
            if ch == "'":
                in_single = False
            idx += 1
            continue
        if ch == "\\":
            out.append(ch)
            if idx + 1 < length:
                out.append(line[idx + 1])
                idx += 2
            else:
                idx += 1
            continue
        if ch == "#" and (idx == 0 or line[idx - 1].isspace()):
            break
        if ch == '"':
            in_double = True
        elif ch == "'":
            in_single = True
        out.append(ch)
        idx += 1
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
    """Class 3: strict word-boundary shell/Makefile check with no guard-branch exemption."""
    statements = _shell_logical_statements(text)
    has_install = False
    has_profile_routes = False
    emitted_route_allowlist = False
    glob_line: int | None = None
    first_sec_rev_line: int | None = None

    for lineno, stmt in statements:
        stmt_has_install = bool(HERMES_INSTALL_RE.search(stmt))
        if stmt_has_install:
            has_install = True
            if PROFILES_GLOB_RE.search(stmt) or PROFILES_VAR_RE.search(stmt):
                emit(
                    rel_path,
                    lineno + line_offset,
                    "SECURITY_REVIEWER_IN_INSTALL_LIST",
                    "install command must list routed profile names explicitly (no profiles glob or variable)",
                )
        if PROFILES_GLOB_RE.search(stmt) and glob_line is None:
            glob_line = lineno
        if PROFILE_ROUTES_TOKEN_RE.search(stmt):
            has_profile_routes = True
        if SEC_REV_TOKEN_RE.search(stmt):
            if first_sec_rev_line is None:
                first_sec_rev_line = lineno
            if PROFILE_ROUTES_TOKEN_RE.search(stmt):
                emit(rel_path, lineno + line_offset, "SECURITY_REVIEWER_IN_ROUTE_ALLOWLIST", "non-routed adversarial profile must never appear in route allowlist")
                emitted_route_allowlist = True
            elif stmt_has_install:
                emit(rel_path, lineno + line_offset, "SECURITY_REVIEWER_IN_INSTALL_LIST", "non-routed adversarial profile must never be passed to profile install")
            elif ROUTED_TOKEN_RE.search(stmt):
                emit(rel_path, lineno + line_offset, "SECURITY_REVIEWER_IN_INSTALL_LIST", "non-routed adversarial profile combined with routed profiles in shell list")

    if has_profile_routes and first_sec_rev_line is not None and not emitted_route_allowlist:
        emit(
            rel_path,
            first_sec_rev_line + line_offset,
            "SECURITY_REVIEWER_IN_ROUTE_ALLOWLIST",
            "non-routed adversarial profile must never appear in route allowlist",
        )

    if has_install and glob_line is not None:
        emit(
            rel_path,
            glob_line + line_offset,
            "SECURITY_REVIEWER_IN_INSTALL_LIST",
            "profiles wildcard combined with profile install is forbidden; list routed profile names explicitly",
        )


def check_markdown_fences(rel_path: str, text: str, emit: EmitFn) -> None:
    """Inspect EVERY fenced block in Markdown (tagged or untagged)."""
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
            if lang in ("yaml", "yml"):
                if SEC_REV_TOKEN_RE.search(block):
                    try:
                        node = parse_yaml_strict(block)
                    except YamlError:
                        node = None
                    if node is not None:
                        check_manifest_struct(rel_path, node, emit, line_offset=fence_start)
            elif lang == "json":
                if SEC_REV_TOKEN_RE.search(block):
                    try:
                        data = json.loads(block)
                    except json.JSONDecodeError:
                        data = None
                    if data is not None:
                        check_manifest_struct(rel_path, data, emit, line_offset=fence_start)
            else:
                check_shell_text(rel_path, block, emit, line_offset=fence_start)
                if lang == "" and SEC_REV_TOKEN_RE.search(block):
                    try:
                        data = json.loads(block)
                    except json.JSONDecodeError:
                        data = None
                    if data is not None:
                        check_manifest_struct(rel_path, data, emit, line_offset=fence_start)
                    else:
                        try:
                            node = parse_yaml_strict(block)
                        except YamlError:
                            node = None
                        if node is not None:
                            check_manifest_struct(rel_path, node, emit, line_offset=fence_start)
            in_fence = False
            continue
        buf.append(line)


def _is_shell_or_makefile(path: Path, text: str) -> bool:
    suffix = path.suffix.lower()
    if suffix in (".sh", ".bash", ".zsh", ".mk") or path.name == "Makefile":
        return True
    first = split_lines_strict(text)[0] if text else ""
    return first.startswith("#!") and any(sh in first for sh in ("/sh", "bash", "zsh", "dash"))


def _is_github_workflow_yaml(parts: tuple[str, ...], suffix: str) -> bool:
    return (
        len(parts) == 3
        and parts[0] == ".github"
        and parts[1] == "workflows"
        and suffix in (".yaml", ".yml")
    )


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
        in_sec_rev_profile = len(parts) >= 2 and parts[0] == "profiles" and parts[1] == "security-reviewer"
        in_other_profile_yaml = (
            len(parts) == 3
            and parts[0] == "profiles"
            and parts[1] != "security-reviewer"
            and parts[2] in ("distribution.yaml", "config.yaml")
        )
        if _is_github_workflow_yaml(parts, suffix):
            scan_text = text
            if scan_text.startswith("\ufeff"):
                emit(rel_path, 1, "BOM_FORBIDDEN", "UTF-8 BOM is forbidden")
                scan_text = scan_text[1:]
            check_shell_text(rel_path, scan_text, emit)
        elif suffix in (".yaml", ".yml"):
            if in_sec_rev_profile:
                continue
            emitted_struct = False
            if path in parsed_configs:
                emitted_struct = check_manifest_struct(rel_path, parsed_configs[path], emit)
            elif len(parts) == 3 and parts[0] == "profiles" and parts[2] == "distribution.yaml":
                try:
                    node = parse_yaml_strict(text)
                except YamlError:
                    node = None
                if node is not None:
                    emitted_struct = check_manifest_struct(rel_path, node, emit)
            elif not (len(parts) == 3 and parts[0] == "profiles" and parts[2] == "config.yaml"):
                try:
                    node = parse_yaml_strict(text)
                except YamlError as err:
                    emit(rel_path, err.line, err.code, err.message)
                    continue
                if node is not None:
                    emitted_struct = check_manifest_struct(rel_path, node, emit)
            if in_other_profile_yaml and not emitted_struct:
                for lineno, line in enumerate(split_lines_strict(text), start=1):
                    if SEC_REV_TOKEN_RE.search(line):
                        emit(rel_path, lineno, "SECURITY_REVIEWER_IN_INSTALL_LIST", "non-routed adversarial profile must not appear in another profile's manifest")
                        break
        elif suffix == ".json":
            if in_sec_rev_profile:
                continue
            if len(parts) >= 3 and parts[0] == "profiles" and path.name == "mcp.json":
                continue
            try:
                data = json.loads(text)
            except json.JSONDecodeError as err:
                emit(rel_path, err.lineno, "JSON_SYNTAX_ERROR", f"invalid JSON: {err.msg}")
                continue
            check_manifest_struct(rel_path, data, emit)
        elif suffix == ".py":
            check_python_script(rel_path, text, emit)
        elif _is_shell_or_makefile(path, text):
            check_shell_text(rel_path, text, emit)
        elif suffix == ".md":
            check_markdown_fences(rel_path, text, emit)
