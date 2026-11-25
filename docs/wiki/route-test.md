# Disposable-home route test (`scripts/test-disposable-routes.py`)

Status: **written and statically checked only; NOT executed yet.** Do not run `scripts/test-disposable-routes.py` until it has passed an independent safety review and received explicit go-ahead from `<owner>`.

## Purpose

`scripts/test-disposable-routes.py` (with helper modules `scripts/disposable_harness.py` and `scripts/disposable_checks.py`) implements the disposable-home integration tests from plan `AI-003` section 1.9 against a clean Hermes source copy and an in-process loopback stub. It never touches the real Hermes home, never modifies this repository or the clean Hermes source copy, and never downloads plugins or contacts external endpoints.

Because `profiles/` is not yet populated in slice `AI-003c`, the `--fixtures` flag generates validator-compatible fixture profiles (using dummy `SOUL.md` text) inside the temporary directory so every check can run before real profiles arrive in slices `AI-003d` and `AI-003e`.

## Checks

| # | Check ID | Flag | What it tests |
|---|---|---|---|
| 1 | `install-and-info` | `--assert-install` | Installs every profile directory under `--profiles-root` (or `--fixtures`) from its local path into `<tmp_root>/profiles/<name>`, confirms `profile info` prints a `Version:` line, and confirms no `.git` directory was copied. |
| 2 | `update-preserves-user-data` | `--assert-update` | Copies one source profile into `<tmp_root>/update-source/` (never modifying the repository), installs it, plants sentinels in `local/override.yaml`, a dummy `.env` inside the disposable home only, `memories/MEMORY.md`, and a customised `config.yaml`, edits only the temporary copy's `SOUL.md`, runs `profile update`, and checks SHA-256 preservation of all four sentinels plus arrival of the new `SOUL.md`. |
| 3 | `fail-closed` | `--assert-fail-closed` | Copies `--plugin-source` into the disposable home, disables `advanced-delegation` while setting `delegation.backend: profile_routes`, dispatches a task through `delegate_task`, and asserts `0` wire calls reach the loopback stub and an error naming `profile_routes` is returned. |
| 4 | `refusals` | `--assert-refusals` | Enables `advanced-delegation` with a `profile_routes` allowlist containing one stub-bound sibling and one missing sentinel (excluding `security-reviewer` when present, else an installed unlisted fixture). Dispatches a 3-task batch and asserts that the missing profile and the installed-but-unlisted profile are each refused (`status == "error"`, `api_calls == 0`, `route.refused == true`, `0` wire calls) while the listed sibling succeeds against the loopback stub. |
| 5 | `rollback` | `--assert-rollback` | Confirms `config get delegation.backend` starts as `profile_routes`, runs `config set delegation.backend default`, and verifies both `config get delegation.backend` and on-disk `config.yaml` read back as `default`. |

If no `--assert-*` flag is given, all five checks run. No check asserts that a child profile narrows or removes inherited toolsets (observed not to work in `AI-003b` Part 1).

## Exit codes

- `0`: Every selected check reported `PASS` (no `FAIL`, no `NOT RUN`, no harness error).
- `1`: One or more selected checks reported `FAIL`, or an unexpected harness error occurred.
- `2`: Safety guard refusal (missing or unsafe `--out` or `--hermes-repo`, path inside the real Hermes home or this repository, blocked credential env var, `.env` or `.git` inside `--hermes-repo`, or a Hermes module resolving outside `--hermes-repo`).
- `3`: No `FAIL` and no harness error, but one or more selected checks reported `NOT RUN`.

## Safety prerequisites before running

Do not run the script until an independent safety review passes and `<owner>` approves execution.

### 1. Make a clean Hermes source copy (no `.git`, no `.env`)

Export a committed revision from `<hermes-checkout>` into an empty directory outside every repository and outside the real Hermes home:

```sh
mkdir -p "<artifacts-dir>/hermes-clean"
git -C "<hermes-checkout>" archive "<commit-sha>" | tar -x -C "<artifacts-dir>/hermes-clean"
```

Verify metadata only (never read any `.env` file):

```sh
test ! -e "<artifacts-dir>/hermes-clean/.git" && test ! -e "<artifacts-dir>/hermes-clean/.env"
```

Because a `git archive` snapshot has neither `.git` nor `install-stamp.json`, the harness writes a disposable `install-stamp.json` (`updateMechanism: "external"`, `baseVersion: <hermes-version>`) strictly inside `<tmp_root>/install-stamp/` and points `HERMES_INSTALL_ROOT` at it when `--hermes-repo` has no `install-stamp.json`. This lets `profile install` evaluate `hermes_requires: ">=0.22.5"` without mutating `--hermes-repo`.

### 2. Choose the Hermes runtime Python interpreter

Resolve the committed venv interpreter read-only from the install metadata (never guess with `ls | head`, and never read `.env` or `auth.json`):

```sh
HERMES_PY="$(python3 -c '
import hashlib, json, pathlib, sys
checkout = str(pathlib.Path(sys.argv[1]).resolve())
key = hashlib.sha256(checkout.encode("utf-8")).hexdigest()[:16]
facts = pathlib.Path.home() / ".hermes" / "installs" / key / "facts.json"
env_dir = pathlib.Path(json.loads(facts.read_text(encoding="utf-8"))["packages"]["venv"]["environment"])
print(env_dir / "bin" / "python")
' "<hermes-checkout>")"
```

Verify that `"$HERMES_PY"` ends in `/venv/bin/python`. Plain system `python3` will not fail unsafely, but CLI and Hermes-import checks will report `NOT RUN` (exit `3`).

### 3. Prepare a local `--plugin-source` directory

Point `--plugin-source` at a local directory outside the real Hermes home that contains `advanced-delegation`'s `plugin.yaml` and Python files. The script copies that directory into `<tmp_root>/profiles/test-main/plugins/advanced-delegation` and never downloads plugins over the network.

### 4. Run from a clean shell (only after review and owner go-ahead)

Ensure no provider API key, token, or `*_BASE_URL` environment variables are exported, and pass an `--out` path outside this repository and outside the real Hermes home:

```sh
"$HERMES_PY" -B -P "<hub checkout>/tools/agent-profiles/scripts/test-disposable-routes.py" \
  --hermes-repo "<artifacts-dir>/hermes-clean" \
  --plugin-source "<local-advanced-delegation-dir>" \
  --fixtures \
  --out "<artifacts-dir>/route-test-report.json"
```

To run only the plan section 1.9 routing/refusal/rollback subset against authored profiles once `profiles/` is populated:

```sh
"$HERMES_PY" -B -P "<hub checkout>/tools/agent-profiles/scripts/test-disposable-routes.py" \
  --hermes-repo "<artifacts-dir>/hermes-clean" \
  --plugin-source "<local-advanced-delegation-dir>" \
  --profiles-root "<hub checkout>/tools/agent-profiles/profiles" \
  --assert-fail-closed --assert-refusals --assert-rollback \
  --out "<artifacts-dir>/route-test-report.json"
```

Useful optional flags:

- `--list`: print the five checks and exit `0` without creating any file or directory.
- `--keep`: preserve `<tmp_root>` on exit for post-run inspection.
- `--hermes-version X.Y.Z`: override the semver written into the disposable `<tmp_root>/install-stamp/install-stamp.json` (default `0.23.3`).

## Isolation invariants

1. **Mandatory clean source:** `--hermes-repo` is required and refused (exit `2`) if invalid, inside the real Hermes home, inside this repository, inside a live checkout or venv editable workspace, or containing `.env`, `.git`, or recovery markers (existence checks only; `.env` is never read).
2. **Editable-finder and cache stripping:** Both in-process (`ensure_hermes_importable`) and every CLI child (`_CLI_SHIM`) strip editable Hermes finders from `sys.meta_path` and `sys.path_hooks`, purge editable and forbidden entries from `sys.path_importer_cache`, pin `--hermes-repo` at `sys.path[0]`, and refuse (exit `2`) if any Hermes module or `__path__` resolves outside `--hermes-repo`.
3. **Scrubbed environment before import:** `select_safe_temp_base()` avoids `tempfile.gettempdir()`. `scrub_process_env()` clears `os.environ` to an allowlist and pins `HOME=<tmp_root>/fake-home`, `XDG_*` under `fake-home`, `TMPDIR`/`TEMP`/`TMP`/`tempfile.tempdir` to `<tmp_root>/tmp`, `HERMES_HOME=<tmp_root>/profiles/test-main`, `HERMES_MANAGED_DIR=<tmp_root>/no-managed-scope`, `HERMES_DISABLE_LAZY_INSTALLS=1`, `PYTHONDONTWRITEBYTECODE=1`, `PYTHONSAFEPATH=1`, `NO_PROXY=127.0.0.1,localhost`, and `GIT_CONFIG_NOSYSTEM=1` before importing any Hermes module.
4. **Hardened configs:** Every generated `config.yaml` sets `auth.adopt_external_logins: false`, `cli.expose_on_path: false`, `security.allow_lazy_installs: false`, and `agent.environment_probe: false`.
5. **Single child-process entry point, no launcher execution:** Every subprocess goes through `disposable_harness.run_cmd()`. The bare `hermes` launcher is never executed (only read-only inspected if found on `PATH` to populate forbidden roots).
6. **Complete cleanup and signals:** `SIGINT` and `SIGTERM` handlers are installed before `tempfile.mkdtemp()`. A final `atexit` sweep is registered before any Hermes import (LIFO order runs it after every Hermes `atexit` hook), and `finally:` stops the stub, drains `tools.browser_session_lifecycle.emergency_cleanup_all_sessions()` so `tools/browser_lightpanda.py` cannot recreate `profiles/test-main/cache/browser-use/lightpanda` at exit, and removes only `<tmp_root>` (unless `--keep` is set).

## Files and directories created

Everything except `--out` is created inside `<safe_tmp>/ouro-agent-profiles-test-<rand>/` and removed on exit unless `--keep` is set:

- `<tmp_root>/fake-home/{.config/,.cache/,.local/share/}` (throwaway `HOME` and `XDG_*`)
- `<tmp_root>/tmp/` (in-process and child `TMPDIR`/`TEMP`/`TMP` and `tempfile.tempdir`)
- `<tmp_root>/workspace/` (default child and CLI `cwd`)
- `<tmp_root>/install-stamp/install-stamp.json` (only when `--hermes-repo` has no `install-stamp.json`)
- `<tmp_root>/fixture-profiles/{builder,reviewer,security-reviewer}/` (only when `--fixtures` is set)
- `<tmp_root>/update-source/<profile>/` (temporary copy used by `update-preserves-user-data`)
- `<tmp_root>/profiles/test-main/` (`config.yaml`, copied `plugins/advanced-delegation/`, and Hermes runtime files created during checks)
- `<tmp_root>/profiles/<installed-profiles>/` (installed profiles and sentinels during checks)
- `--out <PATH>` (JSON report, required to be outside this repository and outside the real Hermes home)

## External commands executed

Every subprocess goes through `disposable_harness.run_cmd()` using `[sys.executable, "-B", "-P", "-c", _CLI_SHIM, <hermes-repo>, <forbidden-json>, ...]`:

1. `profile install <source-dir> --name <name> -y` (in `install-and-info` and `update-preserves-user-data`)
2. `profile info <name>` (in `install-and-info`)
3. `profile update <upd-name> -y` (in `update-preserves-user-data`)
4. `config get delegation.backend` (before and after rollback in `rollback`)
5. `config set delegation.backend default` (in `rollback`)

## Network statement

- **Loopback only:** An in-process HTTP server binds to `127.0.0.1:<ephemeral-port>` and stops in `finally:`.
- **Zero external network calls:** No plugin download, no package sync, and no external API endpoint is contacted. `NO_PROXY` and `no_proxy` are pinned to `127.0.0.1,localhost`, and any set provider credential or `*_BASE_URL` environment variable causes an immediate safety refusal (exit `2`).
