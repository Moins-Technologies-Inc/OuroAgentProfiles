"""Strict YAML subset parser for OuroAgentProfiles (stdlib only)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

INT_RE = re.compile(r"^-?(?:0|[1-9]\d*)$")
FLOAT_RE = re.compile(r"^-?(?:0|[1-9]\d*)\.\d+$")
BLOCK_SCALAR_RE = re.compile(r"^[|>][+-]?\d*$")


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
