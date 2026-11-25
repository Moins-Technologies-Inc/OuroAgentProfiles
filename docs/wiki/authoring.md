# Authoring profiles: YAML subset and quoting rules

`scripts/validate-profiles.py` validates every YAML file in this repository against a strict allow-list subset (`scripts/yaml_subset.py`). Anything not explicitly allowed is rejected so a file cannot be parsed differently by Hermes (PyYAML) or fail at install time.

## Quoting and syntax rules

1. **Encoding and whitespace:**
   - UTF-8 with no leading BOM.
   - Use spaces only; tabs are forbidden everywhere (including inside quotes and comments).
   - Line endings must be LF (`\n`) or CRLF (`\r\n`). Control characters and Unicode line separators are forbidden.
2. **Mapping keys:**
   - Unquoted plain identifiers only: `[A-Za-z_][A-Za-z0-9_-]*`.
   - No quoted keys, no dotted keys (`agent.system_prompt`), no duplicate keys in the same mapping, and no YAML reserved words (`true`, `false`, `yes`, `no`, `on`, `off`, `y`, `n`, `null`, `~` in any letter case).
3. **Unquoted scalar values (allow-list):**
   Only three forms are allowed without quotes:
   - Lowercase `true` or `false`.
   - Non-negative decimal integers without leading zeros, signs, underscores, or dots (`0`, `4`, `4096`).
   - Safe words starting with an ASCII letter followed by ASCII letters, digits, `_`, `.`, `/`, or `-`, not ending with `.`, and not a reserved word in any case (`builder`, `SOUL.md`, `Antigravity-Tools/gemini-4-neon-high`).
4. **Everything else must be quoted:**
   - Strings with spaces (`"TDD code writer"`), colons or URLs (`"http://127.0.0.1:8080/v1"`), version strings (`"0.1.0"`, `">=0.22.5"`), environment templates (`"${OUROHUB_DIR}/skills"`), negative numbers, floats, dates, indicator characters (`>`, `|`, `!`, `&`, `*`, `@`, etc.), and reserved words when meant as strings.
   - Double quotes (`"..."`) allow only `\\` and `\"` escapes.
   - Single quotes (`'...'`) allow only `''` for a literal apostrophe.
   - Quoted values are always strings.
5. **Empty values and collections:**
   - Leaving a value empty after `key:` is allowed only when a nested block follows. Write `""` for an empty string or `[]` for an empty list.
   - Flow syntax is limited to `[]` and single-line lists of allowed scalars (`["a", "b"]`). Flow mappings (`{...}`) and nested flow lists (`[[...]]`) are forbidden.
   - Block lists of mappings start on `- key: value` (one space after `-`) with subsequent keys aligned at exact column `list_indent + 2`. Nested block sequences, empty `-` items, anchors, aliases, tags, multi-document markers (`---`, `...`), directives, and block scalars (`|`, `>`) are forbidden.

## Valid example (`profiles/example/config.yaml`)

```yaml
# Example profile configuration following the strict YAML subset
model:
  route: "Antigravity-Tools/gemini-4-neon-high"
  base_url: "http://127.0.0.1:8080/v1"
  max_tokens: 4096
  stream: true
  debug: false
tags: []
notes:
  - "Quoted value with colon: allowed"
  - 'Single-quoted value with owner''s apostrophe'
skills:
  external_dirs:
    - "${OUROHUB_DIR}/skills"
```
