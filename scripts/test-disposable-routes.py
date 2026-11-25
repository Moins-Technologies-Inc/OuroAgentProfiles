#!/usr/bin/env python3
"""Disposable-home integration route test for OuroAgentProfiles (AI-003c).

Exercises real Hermes profile distribution commands and `delegate_task`
(`profile_routes`) strictly from an explicit clean Hermes source copy
(`--hermes-repo`, e.g. `git archive` with no `.git` and no `.env`), against a
fresh disposable home (`<tmp>/profiles/test-main`), throwaway `HOME`
(`<tmp>/fake-home`), and an in-process loopback stub on
`127.0.0.1:<ephemeral-port>`.

Exit codes:
  0  Every selected check reported PASS (no FAIL, no NOT RUN, no harness error).
  1  One or more selected checks reported FAIL, or an unexpected harness error.
  2  Safety guard refusal (missing/invalid --out or --hermes-repo, real Hermes
     home collision, blocked credential env var, clean-source violation).
  3  No FAIL and no harness error, but one or more selected checks reported NOT RUN.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import http.server
import json
from pathlib import Path
import shutil
import signal
import socketserver
import sys
import tempfile
import threading
import traceback
from typing import Any

sys.dont_write_bytecode = True

_SCRIPT_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _SCRIPT_DIR.parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

from disposable_checks import (  # noqa: E402
    CHECK_SPECS,
    build_fixture_profiles,
    hardened_base_yaml,
    setup_disposable_environment,
)
from disposable_harness import (  # noqa: E402
    CheckResult,
    HarnessContext,
    SafetyRefusal,
    assert_hermes_modules_from_repo,
    collect_forbidden_hermes_roots,
    drain_hermes_teardown,
    enforce_startup_safety_guard,
    ensure_hermes_importable,
    expand_caller_path,
    hermes_top_level_names,
    prepare_install_stamp_dir,
    register_final_cleanup,
    safe_rmtree_disposable,
    scrub_process_env,
    select_safe_temp_base,
    validate_clean_hermes_repo,
    verify_disposable_paths,
    verify_hermes_runtime_isolation,
)


def _classify_auth_header(auth_header: str) -> str:
    clean = (auth_header or "").strip()
    if not clean:
        return "absent"
    if clean == "Bearer no-key-required":
        return "placeholder:Bearer no-key-required"
    if clean.startswith("Bearer stub-dummy-"):
        return f"dummy:{clean}"
    return f"present:{len(clean)}-chars"


def _parse_wire_request(path: str, headers: Any, body: dict[str, Any]) -> dict[str, Any]:
    raw_messages = body.get("messages")
    messages: list[Any] = raw_messages if isinstance(raw_messages, list) else []
    sys_parts: list[str] = []
    for msg in messages:
        if isinstance(msg, dict) and msg.get("role") == "system":
            c = msg.get("content", "")
            if isinstance(c, str):
                sys_parts.append(c)
            elif isinstance(c, list):
                sys_parts.append("\n".join(
                    b["text"] if isinstance(b, dict) and isinstance(b.get("text"), str) else json.dumps(b)
                    for b in c
                ))
            else:
                sys_parts.append(json.dumps(c))
    tool_names: set[str] = set()
    for item in body.get("tools") or []:
        if isinstance(item, dict):
            fn = item.get("function")
            name = fn.get("name") if isinstance(fn, dict) else item.get("name")
            if isinstance(name, str):
                tool_names.add(name)
    sys_prompt = "\n".join(sys_parts)
    return {
        "path": path,
        "model": str(body.get("model") or ""),
        "stream": bool(body.get("stream")),
        "message_count": len(messages),
        "system_prompt_len": len(sys_prompt),
        "tool_names": sorted(tool_names),
        "auth_summary": _classify_auth_header(headers.get("Authorization", "")),
    }


def _build_stub_reply(seq: int, rec: dict[str, Any]) -> tuple[bytes, str]:
    model = rec["model"]
    reply = f"stub-ok model={model} path={rec['path']} tools={len(rec['tool_names'])}"
    usage = {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20}
    if rec["stream"]:
        c1 = {
            "id": f"chatcmpl-ai003c-{seq}", "object": "chat.completion.chunk", "created": 1700000000,
            "model": model,
            "choices": [{"index": 0, "delta": {"role": "assistant", "content": reply}, "finish_reason": None}],
        }
        c2 = {
            "id": f"chatcmpl-ai003c-{seq}", "object": "chat.completion.chunk", "created": 1700000000,
            "model": model,
            "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}], "usage": usage,
        }
        sse = f"data: {json.dumps(c1)}\n\ndata: {json.dumps(c2)}\n\ndata: [DONE]\n\n"
        return sse.encode("utf-8"), "text/event-stream"
    payload = {
        "id": f"chatcmpl-ai003c-{seq}", "object": "chat.completion", "created": 1700000000, "model": model,
        "choices": [{"index": 0, "message": {"role": "assistant", "content": reply}, "finish_reason": "stop"}],
        "usage": usage,
    }
    return json.dumps(payload).encode("utf-8"), "application/json"


class _ReusableThreadingTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


class LoopbackStubServer:
    """In-process OpenAI-compatible loopback stub bound to 127.0.0.1:<ephemeral-port>."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._requests: list[dict[str, Any]] = []
        owner = self

        class _Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length", "0") or "0")
                raw = self.rfile.read(length) if length > 0 else b"{}"
                try:
                    body = json.loads(raw.decode("utf-8"))
                except json.JSONDecodeError:
                    body = {}
                rec = _parse_wire_request(self.path, self.headers, body)
                with owner._lock:
                    owner._requests.append(rec)
                    seq = len(owner._requests)
                data, ctype = _build_stub_reply(seq, rec)
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self._server = _ReusableThreadingTCPServer(("127.0.0.1", 0), _Handler)
        self.port: int = int(self._server.server_address[1])
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/v1"

    def custom_base_url(self, prefix: str) -> str:
        return f"http://127.0.0.1:{self.port}/{prefix.strip('/')}/v1"

    def snapshot_index(self) -> int:
        with self._lock:
            return len(self._requests)

    def requests_since(self, index: int) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._requests[index:])

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Disposable-home integration test for OuroAgentProfiles (clean Hermes copy + loopback stub).",
    )
    p.add_argument("--list", action="store_true", help="Print all checks and exit 0 without creating anything.")
    p.add_argument("--out", metavar="PATH", help="Mandatory JSON report path (must be outside repo and real Hermes home).")
    p.add_argument("--hermes-repo", metavar="PATH", help="Mandatory clean Hermes source copy (no .git, no .env).")
    p.add_argument("--plugin-source", metavar="PATH", help="Local advanced-delegation directory copied offline (no downloads).")
    p.add_argument("--profiles-root", metavar="PATH", help="Directory holding profile subdirectories (default: <repo>/profiles).")
    p.add_argument("--fixtures", action="store_true", help="Generate valid disposable fixture profiles inside the temp directory.")
    p.add_argument(
        "--hermes-version",
        default="0.23.3",
        metavar="X.Y.Z",
        help="Semver written to disposable HERMES_INSTALL_ROOT stamp when --hermes-repo has no install-stamp.json.",
    )
    p.add_argument("--assert-install", action="store_true", help="Run the install-and-info check.")
    p.add_argument("--assert-update", action="store_true", help="Run the update-preserves-user-data check.")
    p.add_argument("--assert-fail-closed", action="store_true", help="Run the fail-closed check.")
    p.add_argument("--assert-refusals", action="store_true", help="Run the refusals check.")
    p.add_argument("--assert-rollback", action="store_true", help="Run the rollback check.")
    p.add_argument("--keep", action="store_true", help="Keep the temporary disposable directory on exit.")
    return p.parse_args(argv)


def _selected_checks(args: argparse.Namespace) -> list[tuple[str, str, Any]]:
    flag_map = {
        "install-and-info": args.assert_install,
        "update-preserves-user-data": args.assert_update,
        "fail-closed": args.assert_fail_closed,
        "refusals": args.assert_refusals,
        "rollback": args.assert_rollback,
    }
    if not any(flag_map.values()):
        return list(CHECK_SPECS)
    return [spec for spec in CHECK_SPECS if flag_map.get(spec[0], False)]


def print_summary_table(results: list[CheckResult]) -> None:
    print(f"\n{'CHECK':<30} {'STATUS':<9} REASON\n" + "-" * 100)
    for r in results:
        print(f"{r.check_id:<30} {r.status:<9} {r.reason}")
    counts = {s: sum(1 for r in results if r.status == s) for s in ("PASS", "FAIL", "NOT RUN")}
    print("-" * 100 + f"\nTotals: PASS={counts['PASS']}  FAIL={counts['FAIL']}  NOT RUN={counts['NOT RUN']}")


def _compute_exit_code(results: list[CheckResult], *, harness_error: bool) -> int:
    if harness_error or any(r.status == "FAIL" for r in results):
        return 1
    if not results or any(r.status == "NOT RUN" for r in results):
        return 3
    return 0


def _handle_termination_signal(signum: int, _frame: Any) -> None:
    raise SystemExit(128 + signum)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.list:
        print("OuroAgentProfiles disposable-home checks:")
        for i, (cid, desc, _) in enumerate(CHECK_SPECS, 1):
            print(f"  {i}. {cid:<28} {desc}")
        return 0

    selected = _selected_checks(args)
    out_arg = expand_caller_path(args.out) if args.out else None
    plugin_source_path = expand_caller_path(args.plugin_source) if args.plugin_source else None
    hermes_repo_arg = expand_caller_path(args.hermes_repo) if args.hermes_repo else None
    profiles_root_arg = expand_caller_path(args.profiles_root) if args.profiles_root else None
    hermes_bin = shutil.which("hermes")
    forbidden_roots = collect_forbidden_hermes_roots(hermes_bin)

    try:
        if args.fixtures and profiles_root_arg is not None:
            raise SafetyRefusal("Pass either --fixtures or --profiles-root, not both.")
        out_path = enforce_startup_safety_guard(
            out_arg,
            _REPO_ROOT,
            plugin_source=plugin_source_path,
            profiles_root=profiles_root_arg,
        )
        hermes_repo = validate_clean_hermes_repo(hermes_repo_arg, forbidden_roots, _REPO_ROOT)
        top_names = hermes_top_level_names(hermes_repo)
        temp_base = select_safe_temp_base()
    except SafetyRefusal as exc:
        print(f"SAFETY REFUSAL: {exc}", file=sys.stderr)
        return 2

    # Register SIGINT and SIGTERM before mkdtemp so cleanup runs on interruption.
    signal.signal(signal.SIGTERM, _handle_termination_signal)
    signal.signal(signal.SIGINT, _handle_termination_signal)
    tmp_root = Path(tempfile.mkdtemp(prefix="ouro-agent-profiles-test-", dir=str(temp_base)))
    # Register LIFO atexit sweep BEFORE any Hermes import so it runs after Hermes atexit hooks.
    register_final_cleanup(tmp_root, keep=args.keep)

    disposable_home = tmp_root / "profiles" / "test-main"
    tmp_sub = tmp_root / "tmp"
    fake_home = tmp_root / "fake-home"
    workspace_dir = tmp_root / "workspace"
    managed_dir = tmp_root / "no-managed-scope"
    stub: LoopbackStubServer | None = None
    harness_error, results = False, []

    try:
        for d in (
            disposable_home, tmp_sub, workspace_dir, fake_home,
            fake_home / ".config", fake_home / ".cache", fake_home / ".local" / "share",
        ):
            d.mkdir(parents=True, exist_ok=True)
        install_stamp_dir = prepare_install_stamp_dir(tmp_root, hermes_repo, args.hermes_version)
        verify_disposable_paths(tmp_root, disposable_home, tmp_sub, fake_home, workspace_dir, managed_dir)
        scrub_process_env(
            disposable_home,
            tmp_sub,
            fake_home,
            hermes_repo=hermes_repo,
            managed_dir=managed_dir,
            install_stamp_dir=install_stamp_dir,
        )

        # Seed hardened minimal config.yaml before importing any Hermes module (S-6).
        (disposable_home / "config.yaml").write_text(hardened_base_yaml(), encoding="utf-8")

        ensure_hermes_importable(hermes_repo, forbidden_roots)
        hermes_import_error: str | None = None
        try:
            verify_hermes_runtime_isolation(
                tmp_root,
                disposable_home,
                hermes_repo,
                forbidden_roots,
                top_names,
                install_stamp_dir=install_stamp_dir,
            )
        except SafetyRefusal:
            raise
        except Exception as exc:
            hermes_import_error = f"{type(exc).__name__}: {exc}"

        profiles_root = (
            build_fixture_profiles(tmp_root)
            if args.fixtures
            else (profiles_root_arg.resolve(strict=False) if profiles_root_arg else (_REPO_ROOT / "profiles"))
        )
        stub = LoopbackStubServer()
        ctx = HarnessContext(
            tmp_root=tmp_root,
            disposable_home=disposable_home,
            tmp_sub=tmp_sub,
            fake_home=fake_home,
            workspace_dir=workspace_dir,
            managed_dir=managed_dir,
            install_stamp_dir=install_stamp_dir,
            stub=stub,
            hermes_repo=hermes_repo,
            forbidden_roots=forbidden_roots,
            top_names=top_names,
            profiles_root=profiles_root,
            using_fixtures=bool(args.fixtures),
            hermes_import_error=hermes_import_error,
        )
        setup_disposable_environment(ctx, plugin_source=plugin_source_path)

        desc_map = {cid: desc for cid, desc, _ in CHECK_SPECS}
        for cid, _, fn in selected:
            try:
                results.append(fn(ctx))
                assert_hermes_modules_from_repo(hermes_repo, forbidden_roots, top_names)
            except SafetyRefusal:
                raise
            except Exception as exc:
                harness_error = True
                results.append(CheckResult(
                    cid,
                    "NOT RUN",
                    f"Unexpected harness error: {type(exc).__name__}: {exc}",
                    {"traceback": traceback.format_exc(limit=8)},
                    harness_error=True,
                ))

        exit_code = _compute_exit_code(results, harness_error=harness_error)
        report = {
            "schema_version": 1,
            "slice": "AI-003c disposable-home route test",
            "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "python_executable": sys.executable,
            "sys_prefix": sys.prefix,
            "disposable_home": str(disposable_home),
            "throwaway_home": str(fake_home),
            "tmp_root": str(tmp_root),
            "kept_tmp_root": bool(args.keep),
            "hermes_repo": str(hermes_repo),
            "install_stamp_dir": str(install_stamp_dir) if install_stamp_dir else None,
            "profiles_root": str(profiles_root),
            "using_fixtures": bool(args.fixtures),
            "selected_checks": [cid for cid, _, _ in selected],
            "plugin_source_used": ctx.plugin_source_used or None,
            "plugin_setup_note": ctx.plugin_setup_note,
            "checks": [r.to_dict(desc_map) for r in results],
            "harness_error": harness_error,
            "exit_code": exit_code,
        }
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(f"JSON report written to: {out_path}")
        print_summary_table(results)
        if args.keep:
            print(f"Disposable tmp_root kept at: {tmp_root}")
        return exit_code
    except SafetyRefusal as exc:
        print(f"SAFETY REFUSAL: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"HARNESS ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    finally:
        if stub is not None:
            stub.stop()
        drain_hermes_teardown()
        if not args.keep:
            safe_rmtree_disposable(tmp_root)


if __name__ == "__main__":
    raise SystemExit(main())
