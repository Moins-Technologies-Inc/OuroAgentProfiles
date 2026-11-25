"""Strict allow-list YAML subset parser for OuroAgentProfiles (stdlib only).

Grammar (everything outside this grammar is rejected with file and line):

1. Encoding and lines:
   - UTF-8 with no leading BOM (\\ufeff).
   - Lines split strictly on \\r\\n or \\n. Bare \\r, tabs (anywhere, including
     inside quotes and comments), C0/C1 control characters, and Unicode line
     separators (\\u2028, \\u2029) are rejected.
   - Blank lines and `#` comments (at column 0 or preceded by a space outside
     quotes) are ignored.
   - Multi-document markers (`---`, `...`), directives (`%...`), anchors (`&`),
     aliases (`*`), merge keys (`<<`), tags (`!`), complex keys (`?`), and
     block scalars (`|`, `>`) are rejected.

2. Mapping keys:
   - Plain (unquoted) keys only, matching `^[A-Za-z_][A-Za-z0-9_-]*$`.
   - Must not be a YAML 1.1 or 1.2 reserved word in any letter case:
     `true`, `false`, `yes`, `no`, `on`, `off`, `y`, `n`, `null`, `~`.
   - No quoted keys, no dotted keys, and no duplicate keys in the same mapping.

3. Scalar values:
   - Plain (unquoted) scalars must be exactly one of:
     (a) lowercase `true` or `false` (boolean),
     (b) a non-negative decimal integer without leading zeros, sign, underscore,
         or dot: `^(?:0|[1-9][0-9]*)$`,
     (c) a safe word matching `^[A-Za-z][A-Za-z0-9_./-]*$`, not ending with `.`,
         and not a reserved word above in any letter case.
   - All other strings (spaces, colons, URLs, versions, leading digits, negative
     numbers, floats, dates, `${VAR}`, indicators, reserved words) MUST be
     quoted:
     - Double quotes `"..."`: only `\\\\` and `\\"` escapes are allowed.
     - Single quotes `'...'`: only `''` (literal `'`) escaping is allowed.
   - Quoted scalars are always strings.

4. Values and collections:
   - An empty value after `key:` is allowed only when a nested block follows
     (indented mapping/sequence or same-indent block sequence); otherwise it is
     rejected (write `""` or `[]`).
   - Flow collections: only the empty list `[]` and single-line flat lists of
     scalars `[v1, v2]` where each item obeys rule 3. No flow mappings or
     nested flow collections.
   - Block lists: `- <scalar>` (each item obeys rule 3) or block lists of
     mappings starting on `- <key>: <val>` with exactly one space after `-`,
     where every subsequent key of that mapping item sits at exact column
     `list_indent + 2` (and nested blocks under such keys at `> list_indent + 2`).
     Empty `-` items and nested block sequences are rejected.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*$")
NONNEG_INT_RE = re.compile(r"^(?:0|[1-9][0-9]*)$")
SAFE_WORD_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_./-]*$")
BLOCK_SCALAR_RE = re.compile(r"^[|>][+-]?\d*$")
LINE_SPLIT_RE = re.compile(r"\r\n|\n")

RESERVED_WORDS = frozenset(
    {"true", "false", "yes", "no", "on", "off", "y", "n", "null", "~"}
)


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


def split_lines_strict(text: str) -> list[str]:
    """Split text strictly on \\r\\n or \\n (never on \\x0b, \\x0c, \\u2028, etc.)."""
    if not text:
        return []
    lines = LINE_SPLIT_RE.split(text)
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def _check_line_chars(raw: str, lineno: int) -> None:
    """Reject tabs and disallowed control or Unicode line-separator characters anywhere."""
    for ch in raw:
        if ch == "\t":
            raise YamlError(lineno, "YAML_TAB_INDENT", "tabs are forbidden in YAML")
        code = ord(ch)
        if ch == "\r" or code < 0x20 or (0x7F <= code <= 0x9F) or ch in ("\u2028", "\u2029"):
            raise YamlError(
                lineno,
                "YAML_CONTROL_CHAR",
                "disallowed control or line-separator character in YAML",
            )


def _strip_comment(raw: str, lineno: int) -> str:
    """Strip inline `#` comments outside quotes and reject unclosed quotes."""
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
    if text.startswith("\ufeff"):
        raise YamlError(1, "YAML_BOM_FORBIDDEN", "UTF-8 BOM is forbidden in YAML")
    result: list[tuple[int, int, str]] = []
    for lineno, raw in enumerate(split_lines_strict(text), start=1):
        _check_line_chars(raw, lineno)
        stripped = raw.strip(" ")
        if stripped in ("---", "...") or raw.startswith("--- ") or raw.startswith("... "):
            raise YamlError(lineno, "YAML_MULTI_DOC", "multi-document markers are not supported")
        cleaned = _strip_comment(raw, lineno)
        if not cleaned.strip(" "):
            continue
        indent = len(cleaned) - len(cleaned.lstrip(" "))
        content = cleaned[indent:].rstrip(" ")
        if content.startswith("%"):
            raise YamlError(lineno, "YAML_SYNTAX_ERROR", "YAML directives are not supported")
        result.append((lineno, indent, content))
    return result


def _parse_double_quoted(raw: str, lineno: int) -> str:
    """Parse double-quoted string allowing only \\\\ and \\\" escapes."""
    chars: list[str] = []
    idx = 1
    length = len(raw)
    while idx < length:
        ch = raw[idx]
        if ch == "\\":
            idx += 1
            if idx >= length or raw[idx] not in ('"', "\\"):
                raise YamlError(
                    lineno,
                    "YAML_SYNTAX_ERROR",
                    'only \\\\ and \\" escapes are allowed in double-quoted strings',
                )
            chars.append(raw[idx])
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
    """Parse single-quoted string with doubled '' escaping."""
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
    """Parse `[]` or a single-line flat flow sequence of allowed scalars."""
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
    for idx, ch in enumerate(inner):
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
        if ch == ":" and (idx + 1 == len(inner) or inner[idx + 1] in (" ", ",")):
            raise YamlError(
                lineno,
                "YAML_UNSUPPORTED_FLOW",
                "flow mapping pair inside flow sequence is not supported; quote scalar or use block syntax",
            )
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
    """Parse a scalar strictly under the positive allow-list grammar."""
    val = raw.strip()
    if not val:
        raise YamlError(lineno, "YAML_EMPTY_VALUE", 'empty value is not allowed; quote "" or use []')
    if val[0] in ("&", "*"):
        raise YamlError(lineno, "YAML_ANCHOR_ALIAS", "anchors and aliases are not supported")
    if val[0] == "!":
        raise YamlError(lineno, "YAML_TAG_FORBIDDEN", "YAML tags are not supported")
    if val[0] in ("{", "}", "]"):
        raise YamlError(lineno, "YAML_UNSUPPORTED_FLOW", "flow mappings and stray delimiters are not supported")
    if val[0] == "[":
        if not allow_flow_seq:
            raise YamlError(lineno, "YAML_UNSUPPORTED_FLOW", "nested flow collections are not supported")
        return _parse_flow_sequence(val, lineno)
    if BLOCK_SCALAR_RE.match(val):
        raise YamlError(lineno, "YAML_UNSUPPORTED_BLOCK_SCALAR", "block scalars are not supported")
    if val[0] == '"':
        return YamlNode(_parse_double_quoted(val, lineno), lineno)
    if val[0] == "'":
        return YamlNode(_parse_single_quoted(val, lineno), lineno)
    if val == "true":
        return YamlNode(True, lineno)
    if val == "false":
        return YamlNode(False, lineno)
    if NONNEG_INT_RE.match(val):
        return YamlNode(int(val), lineno)
    if SAFE_WORD_RE.match(val) and not val.endswith(".") and val.lower() not in RESERVED_WORDS:
        return YamlNode(val, lineno)
    raise YamlError(
        lineno,
        "YAML_UNQUOTED_SPECIAL",
        f"unquoted value {val!r} is outside the allowed YAML subset; quote it as a string",
    )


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
    """Split a mapping line and enforce the positive mapping-key allow-list."""
    if text.startswith("? ") or text == "?":
        raise YamlError(lineno, "YAML_SYNTAX_ERROR", "complex keys are not supported")
    if text[0] in ("{", "[", "}", "]"):
        raise YamlError(lineno, "YAML_UNSUPPORTED_FLOW", "flow keys are not supported")
    colon_idx = _find_mapping_colon(text)
    if colon_idx <= 0:
        raise YamlError(lineno, "YAML_SYNTAX_ERROR", "expected 'key: value' mapping entry")
    raw_key = text[:colon_idx].strip()
    rest = text[colon_idx + 1 :].strip()
    if raw_key == "<<" or raw_key[0] in ("&", "*"):
        raise YamlError(lineno, "YAML_ANCHOR_ALIAS", "anchors, aliases, and merge keys are not supported")
    if raw_key[0] == "!":
        raise YamlError(lineno, "YAML_TAG_FORBIDDEN", "YAML tags are not supported")
    if not KEY_RE.match(raw_key) or raw_key.lower() in RESERVED_WORDS:
        raise YamlError(
            lineno,
            "YAML_INVALID_KEY",
            f"mapping key {raw_key!r} must be a plain identifier [A-Za-z_][A-Za-z0-9_-]* and not a reserved word",
        )
    return raw_key, rest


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
                raise YamlError(
                    lineno,
                    "YAML_EMPTY_VALUE",
                    'empty value after key requires a nested block; write "" or []',
                )
        else:
            val_node = _parse_scalar(rest, lineno)
            if idx < len(lines) and lines[idx][1] > base_indent:
                raise YamlError(lines[idx][0], "YAML_SYNTAX_ERROR", "unexpected indented block after scalar")
        mapping[key] = YamlEntry(key_line=lineno, node=val_node)
    return YamlNode(mapping, first_line), idx


def _parse_sequence(lines: list[tuple[int, int, str]], idx: int, base_indent: int) -> tuple[YamlNode, int]:
    """Parse block list of scalars or block list of mappings (exact list_indent + 2 rule)."""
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
                next_line, _next_indent, next_text = lines[idx]
                if next_text == "-" or next_text.startswith("- "):
                    raise YamlError(next_line, "YAML_NESTED_SEQUENCE", "nested sequences are not supported")
            raise YamlError(lineno, "YAML_SYNTAX_ERROR", "empty sequence item is not supported")
        if rest == "-" or rest.startswith("- "):
            raise YamlError(lineno, "YAML_NESTED_SEQUENCE", "nested sequences are not supported")
        if rest[0] not in ('"', "'", "[", "{", "&", "*", "!") and _find_mapping_colon(rest) > 0:
            if extra_spaces != 0:
                raise YamlError(
                    lineno,
                    "YAML_SYNTAX_ERROR",
                    "sequence mapping item must use a single space after '-'",
                )
            item_indent = base_indent + 2
            sub_lines: list[tuple[int, int, str]] = [(lineno, item_indent, rest)]
            while idx < len(lines) and lines[idx][1] > base_indent:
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
    """Parse YAML strictly within the positive allow-list grammar; return None if empty."""
    lines = _preprocess_yaml(text)
    if not lines:
        return None
    if lines[0][1] != 0:
        raise YamlError(lines[0][0], "YAML_SYNTAX_ERROR", "top-level YAML must start at column 0")
    node, consumed = _parse_block(lines, 0, 0)
    if consumed != len(lines):
        raise YamlError(lines[consumed][0], "YAML_SYNTAX_ERROR", "unexpected top-level content")
    return node
