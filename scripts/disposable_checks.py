"""Fixture generator and integration checks for scripts/test-disposable-routes.py."""
from __future__ import annotations

import hashlib
from pathlib import Path
import re
import shutil
from typing import Any, Callable

from disposable_harness import (
    CheckResult,
    HarnessContext,
    SafetyRefusal,
    assert_hermes_modules_from_repo,
    read_yaml_file,
    strip_ansi,
)


def hardened_base_yaml(agent_extra: str = "") -> str:
    return (
        "auth:\n  adopt_external_logins: false\n"
        "cli:\n  expose_on_path: false\n"
        "security:\n  allow_lazy_installs: false\n"
        f"agent:\n  environment_probe: false\n{agent_extra}"
    )


def stub_profile_yaml(
    base_url: str,
    model: str,
    provider: str,
    cwd: Path | None,
    *,
    api_key: str | None = None,
    agent_extra: str = "",
    extra: str = "",
) -> str:
    key_line = f"    api_key: {api_key}\n" if api_key is not None else ""
    cwd_line = f"  cwd: {cwd}\n" if cwd is not None else ""
    return (
        f"model:\n  default: {model}\n  provider: {provider}\n"
        f"providers:\n  {provider}:\n    base_url: {base_url}\n{key_line}"
        f"{hardened_base_yaml(agent_extra)}"
        f"{extra}"
        f"terminal:\n  backend: local\n{cwd_line}"
    )

SECURITY_REVIEWER_NAME = "security-reviewer"
MISSING_PROFILE_SENTINEL = "missing-profile-sentinel"
UNLISTED_FIXTURE_NAME = "unlisted-fixture"
VERSION_LINE_RE = re.compile(r"^Version:\s+(\S+)", re.MULTILINE)

FIXTURE_GITIGNORE_LINES: tuple[str, ...] = (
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

FIXTURE_BASE_SOUL = (
    "Disposable fixture persona prefix for route testing.\n"
    "Dummy text only; not a shipped profile persona.\n"
)


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _fixture_distribution_yaml(name: str, description: str) -> str:
    return (
        f"name: {name}\n"
        'version: "0.1.0"\n'
        f'description: "{description}"\n'
        'hermes_requires: ">=0.22.5"\n'
        "env_requires:\n"
        "  - name: OUROHUB_DIR\n"
        '    description: "Path to hub checkout holding shared skills"\n'
        "    required: false\n"
        "distribution_owned:\n"
        "  - SOUL.md\n"
        "  - config.yaml\n"
        "  - distribution.yaml\n"
    )


def _fixture_config_yaml(*, persona_only: bool) -> str:
    if persona_only:
        return (
            "# Persona-only fixture (never wired into routing)\n"
            "skills:\n"
            "  external_dirs:\n"
            '    - "${OUROHUB_DIR}/skills"\n'
        )
    return (
        "model:\n"
        "  provider: stub-fixture-provider\n"
        "  default: stub-fixture-model\n"
        "skills:\n"
        "  external_dirs:\n"
        '    - "${OUROHUB_DIR}/skills"\n'
    )


def _write_one_fixture(root: Path, name: str, description: str, *, persona_only: bool) -> None:
    pdir = root / name
    pdir.mkdir(parents=True, exist_ok=True)
    (pdir / "distribution.yaml").write_text(_fixture_distribution_yaml(name, description), encoding="utf-8")
    (pdir / "SOUL.md").write_text(
        f"{FIXTURE_BASE_SOUL}\n## Fixture role: {name}\nFIXTURE_SOUL_V1\n",
        encoding="utf-8",
    )
    (pdir / "config.yaml").write_text(_fixture_config_yaml(persona_only=persona_only), encoding="utf-8")
    (pdir / ".gitignore").write_text("\n".join(FIXTURE_GITIGNORE_LINES) + "\n", encoding="utf-8")


def build_fixture_profiles(tmp_root: Path) -> Path:
    """Generate disposable validator-compatible fixture profiles inside tmp_root."""
    fixtures_root = tmp_root / "fixture-profiles"
    fixtures_root.mkdir(parents=True, exist_ok=True)
    _write_one_fixture(
        fixtures_root,
        "builder",
        "Disposable routed fixture for builder",
        persona_only=False,
    )
    _write_one_fixture(
        fixtures_root,
        "reviewer",
        "Disposable routed fixture for reviewer",
        persona_only=False,
    )
    _write_one_fixture(
        fixtures_root,
        SECURITY_REVIEWER_NAME,
        "Disposable persona-only fixture for adversarial track",
        persona_only=True,
    )
    return fixtures_root


def discover_profile_dirs(profiles_root: Path) -> list[Path]:
    """Return sorted direct non-hidden subdirectories of profiles_root."""
    if not profiles_root.is_dir():
        return []
    return sorted(
        p for p in profiles_root.iterdir()
        if p.is_dir() and not p.name.startswith(".") and not p.is_symlink()
    )


def write_parent_config(
    ctx: HarnessContext,
    *,
    plugin_enabled: bool,
    allowed_profiles: list[tuple[str, str]],
) -> None:
    """Write hardened disposable parent config.yaml (never includes security-reviewer in routes)."""
    if any(name == SECURITY_REVIEWER_NAME for name, _ in allowed_profiles):
        raise SafetyRefusal("Refused to add non-routed adversarial profile to route allowlist.")
    if plugin_enabled:
        plugins_block = "plugins:\n  enabled:\n    - advanced-delegation\n  disabled: []\n"
    else:
        plugins_block = "plugins:\n  enabled: []\n  disabled:\n    - advanced-delegation\n"
    routes_lines = "".join(
        f"        - name: {name}\n          description: {desc}\n"
        for name, desc in allowed_profiles
    )
    profiles_yaml = f"      profiles:\n{routes_lines}" if routes_lines else "      profiles: []\n"
    ctx.write_tmp_text(
        ctx.disposable_home / "config.yaml",
        (
            f"{hardened_base_yaml()}"
            f"{plugins_block}"
            "model:\n  default: stub-parent-model\n  provider: stub-parent-ep\n"
            f"providers:\n  stub-parent-ep:\n    base_url: {ctx.stub.base_url}\n    api_key: stub-dummy-parent\n"
            "delegation:\n  backend: profile_routes\n  max_concurrent_children: 4\n"
            "  backends:\n    profile_routes:\n"
            f"{profiles_yaml}"
        ),
    )


def reload_plugins(ctx: HarnessContext) -> tuple[dict[str, Any], str | None]:
    """Reset plugin managers and re-discover plugins for the current disposable config."""
    if ctx.hermes_import_error:
        return {}, f"Hermes Python modules not importable: {ctx.hermes_import_error}"
    try:
        from hermes_cli.config import load_config
        from hermes_cli.plugins import _reset_plugin_managers_for_tests, discover_plugins
        from tools.delegate_tool_routes import schema_extension

        _reset_plugin_managers_for_tests()
        discover_plugins(force=True)
        extra_params, _ = schema_extension((load_config() or {}).get("delegation") or {})
    except SafetyRefusal:
        raise
    except Exception as exc:
        return {}, f"Hermes plugin/config reload failed: {type(exc).__name__}: {exc}"
    assert_hermes_modules_from_repo(ctx.hermes_repo, ctx.forbidden_roots, ctx.top_names)
    return extra_params, None


def setup_disposable_environment(
    ctx: HarnessContext,
    *,
    plugin_source: Path | None,
) -> None:
    """Seed disposable parent config and copy local --plugin-source (zero network)."""
    write_parent_config(
        ctx,
        plugin_enabled=True,
        allowed_profiles=[("stub-placeholder", "Initial placeholder route")],
    )
    if plugin_source is None:
        ctx.plugin_setup_note = "No --plugin-source given; plugin-backed checks will report NOT RUN."
        return
    src = plugin_source.resolve()
    if not (src / "plugin.yaml").is_file():
        ctx.plugin_setup_note = f"--plugin-source ({src}) is missing plugin.yaml; no plugin is downloaded."
        return
    shutil.copytree(
        src,
        ctx.disposable_home / "plugins" / "advanced-delegation",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".git"),
    )
    ctx.plugin_copied = True
    ctx.plugin_source_used = f"local-copy:{src}"
    ctx.plugin_setup_note = f"copied offline plugin from {src}"


def _pick_routed_source(profile_dirs: list[Path]) -> Path | None:
    by_name = {p.name: p for p in profile_dirs}
    if "builder" in by_name:
        return by_name["builder"]
    for p in profile_dirs:
        if p.name != SECURITY_REVIEWER_NAME:
            return p
    return profile_dirs[0] if profile_dirs else None


def check_install_and_info(ctx: HarnessContext) -> CheckResult:
    """1. Install every profile dir from local path, check `profile info` version and no `.git`."""
    cid = "install-and-info"
    if cli_reason := ctx.cli_refusal_reason():
        return CheckResult(cid, "NOT RUN", cli_reason, {"cli_refusal": cli_reason})
    profile_dirs = discover_profile_dirs(ctx.profiles_root)
    if not profile_dirs:
        return CheckResult(
            cid,
            "NOT RUN",
            f"No profile directories found under {ctx.profiles_root}; pass --fixtures while profiles/ is empty.",
            {"profiles_root": str(ctx.profiles_root), "using_fixtures": ctx.using_fixtures},
        )
    entries: list[dict[str, Any]] = []
    failures: list[str] = []
    for src_dir in profile_dirs:
        pname = src_dir.name
        inst = ctx.run_hermes(
            "profile", "install", str(src_dir), "--name", pname, "-y",
            hermes_home=ctx.disposable_home,
        )
        info = ctx.run_hermes("profile", "info", pname, hermes_home=ctx.disposable_home)
        info_out = strip_ansi(info.stdout)
        vm = VERSION_LINE_RE.search(info_out)
        version_val = vm.group(1) if vm else None
        version_ok = bool(version_val and version_val != "?")
        installed_dir = ctx.profile_dir(pname)
        has_git = (installed_dir / ".git").exists() or (installed_dir / ".git").is_symlink()
        has_manifest = (installed_dir / "distribution.yaml").is_file()
        ok = inst.returncode == 0 and info.returncode == 0 and version_ok and has_manifest and not has_git
        rec = {
            "name": pname,
            "install_rc": inst.returncode,
            "info_rc": info.returncode,
            "version": version_val,
            "has_manifest": has_manifest,
            "has_git": has_git,
            "ok": ok,
        }
        if not ok:
            rec["install_stderr"] = strip_ansi(inst.stderr).strip()[:240]
            rec["install_stdout"] = strip_ansi(inst.stdout).strip()[:240]
            rec["info_stdout"] = info_out.strip()[:240]
            rec["info_stderr"] = strip_ansi(info.stderr).strip()[:240]
            failures.append(pname)
        entries.append(rec)

    ev = {
        "profiles_root": str(ctx.profiles_root),
        "using_fixtures": ctx.using_fixtures,
        "checked_count": len(entries),
        "profiles": entries,
    }
    if not failures:
        return CheckResult(
            cid,
            "PASS",
            f"Installed {len(entries)} profile(s) from local path; all reported Version and had no .git.",
            ev,
        )
    return CheckResult(
        cid,
        "FAIL",
        f"Install/info failed for {len(failures)} profile(s): {', '.join(failures)}.",
        ev,
    )


def check_update_preserves_user_data(ctx: HarnessContext) -> CheckResult:
    """2. Sentinels in local/, dummy .env, memories/, and customised config.yaml survive update."""
    cid = "update-preserves-user-data"
    if cli_reason := ctx.cli_refusal_reason():
        return CheckResult(cid, "NOT RUN", cli_reason, {"cli_refusal": cli_reason})
    profile_dirs = discover_profile_dirs(ctx.profiles_root)
    src_orig = _pick_routed_source(profile_dirs)
    if src_orig is None:
        return CheckResult(
            cid,
            "NOT RUN",
            f"No profile directory found under {ctx.profiles_root}; pass --fixtures while profiles/ is empty.",
            {"profiles_root": str(ctx.profiles_root)},
        )

    # Copy the profile directory into tmp_root so repository files are NEVER touched.
    temp_src = ctx.tmp_root / "update-source" / src_orig.name
    shutil.copytree(
        src_orig,
        temp_src,
        ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"),
    )
    upd_name = f"upd-{src_orig.name}"
    inst = ctx.run_hermes(
        "profile", "install", str(temp_src), "--name", upd_name, "-y",
        hermes_home=ctx.disposable_home,
    )
    target = ctx.profile_dir(upd_name)
    if inst.returncode != 0 or not (target / "SOUL.md").is_file() or not (target / "config.yaml").is_file():
        return CheckResult(
            cid,
            "NOT RUN",
            f"Initial install from temporary copy failed (rc={inst.returncode}).",
            {
                "profile_name": upd_name,
                "install_rc": inst.returncode,
                "install_stdout": strip_ansi(inst.stdout).strip()[:240],
                "install_stderr": strip_ansi(inst.stderr).strip()[:240],
            },
        )

    # Plant disposable user-data sentinels strictly inside tmp_root.
    ctx.write_tmp_text(target / "local" / "override.yaml", "# disposable sentinel\nlocal_marker: keep-me\n")
    ctx.write_tmp_text(
        target / ".env",
        "# dummy sentinel created inside disposable home only\nDISPOSABLE_SENTINEL=keep-me-dotenv\n",
    )
    ctx.write_tmp_text(target / "memories" / "MEMORY.md", "# Disposable Memory Sentinel\nkeep-me-memory\n")
    orig_cfg = (target / "config.yaml").read_text(encoding="utf-8")
    ctx.write_tmp_text(target / "config.yaml", orig_cfg.rstrip("\n") + "\n# custom-sentinel: keep-me-config\n")

    sentinel_rels = ("local/override.yaml", ".env", "memories/MEMORY.md", "config.yaml")
    before_hashes = {rel: _sha256_file(target / rel) for rel in sentinel_rels}
    old_soul_sha = _sha256_file(target / "SOUL.md")

    # Modify ONLY the temporary source copy's SOUL.md.
    new_soul_text = (temp_src / "SOUL.md").read_text(encoding="utf-8").rstrip("\n") + "\nDISPOSABLE_UPDATE_SENTINEL_V2\n"
    ctx.write_tmp_text(temp_src / "SOUL.md", new_soul_text)
    expected_new_soul_sha = _sha256_file(temp_src / "SOUL.md")

    upd = ctx.run_hermes("profile", "update", upd_name, "-y", hermes_home=ctx.disposable_home)
    after_hashes = {
        rel: (_sha256_file(target / rel) if (target / rel).is_file() else None)
        for rel in sentinel_rels
    }
    preserved = {rel: (after_hashes[rel] == before_hashes[rel]) for rel in sentinel_rels}
    new_soul_sha = _sha256_file(target / "SOUL.md") if (target / "SOUL.md").is_file() else None
    soul_updated = (
        new_soul_sha is not None
        and new_soul_sha != old_soul_sha
        and new_soul_sha == expected_new_soul_sha
    )
    ev = {
        "source_profile": src_orig.name,
        "disposable_profile": upd_name,
        "update_rc": upd.returncode,
        "update_stdout": strip_ansi(upd.stdout).strip()[:240],
        "update_stderr": strip_ansi(upd.stderr).strip()[:240],
        "sentinels_preserved": preserved,
        "soul_changed": new_soul_sha != old_soul_sha,
        "soul_matches_updated_source": new_soul_sha == expected_new_soul_sha,
    }
    if upd.returncode == 0 and all(preserved.values()) and soul_updated:
        return CheckResult(
            cid,
            "PASS",
            "profile update preserved local/, dummy .env, memories/, and custom config.yaml while updating SOUL.md.",
            ev,
        )
    return CheckResult(
        cid,
        "FAIL",
        f"Update check failed (rc={upd.returncode}, preserved={preserved}, soul_updated={soul_updated}).",
        ev,
    )


def check_fail_closed(ctx: HarnessContext) -> CheckResult:
    """3. With advanced-delegation disabled and backend=profile_routes, zero wire calls reach stub."""
    cid = "fail-closed"
    if ctx.hermes_import_error is not None:
        return CheckResult(
            cid, "NOT RUN", f"Hermes Python modules not importable: {ctx.hermes_import_error}",
        )
    if not ctx.plugin_copied:
        return CheckResult(
            cid,
            "NOT RUN",
            f"Requires local --plugin-source so disabled-plugin behavior is exercised ({ctx.plugin_setup_note}).",
            {"plugin_setup_note": ctx.plugin_setup_note},
        )

    sibling_label = "fail-closed-target"
    write_parent_config(
        ctx,
        plugin_enabled=False,
        allowed_profiles=[(sibling_label, "Target that must fail closed when plugin is disabled")],
    )
    extra_params, reload_err = reload_plugins(ctx)
    if reload_err is not None:
        return CheckResult(cid, "NOT RUN", reload_err, {"reload_error": reload_err})
    if "profile" in extra_params:
        return CheckResult(
            cid,
            "FAIL",
            "profile parameter remained active even after disabling advanced-delegation.",
            {"extra_params": sorted(extra_params)},
        )

    parsed, wire = ctx.run_delegation_batch(
        [{"goal": "Verify fail-closed backend when plugin is disabled.", "profile": sibling_label}],
        enabled_toolsets=["file"],
    )
    err_text = str(parsed.get("error") or "")
    has_error = bool(err_text) and "profile_routes" in err_text
    no_completed = not any(
        isinstance(r, dict) and r.get("status") == "completed"
        for r in (parsed.get("results") or [])
    )
    ev = {
        "plugin_present_on_disk": (ctx.disposable_home / "plugins" / "advanced-delegation" / "plugin.yaml").is_file(),
        "wire_request_count": len(wire),
        "error_message": err_text[:240],
        "extra_params_while_disabled": sorted(extra_params),
    }
    if len(wire) == 0 and has_error and no_completed:
        return CheckResult(
            cid,
            "PASS",
            "Disabled advanced-delegation with delegation.backend=profile_routes failed closed with 0 wire calls.",
            ev,
        )
    return CheckResult(
        cid,
        "FAIL",
        f"Fail-closed check failed (wire_calls={len(wire)}, has_error={has_error}, no_completed={no_completed}).",
        ev,
    )


def _prepare_refusal_profiles(ctx: HarnessContext) -> tuple[str, str, dict[str, Any]]:
    """Stage one stub-bound listed sibling and one installed-but-unlisted profile inside tmp_root."""
    profile_dirs = discover_profile_dirs(ctx.profiles_root)
    by_name = {p.name: p for p in profile_dirs}
    routed_src = _pick_routed_source(profile_dirs)
    sibling_name = routed_src.name if (routed_src and routed_src.name != SECURITY_REVIEWER_NAME) else "fixture-sibling"

    # Ensure listed sibling exists in disposable profiles/ and points strictly to our loopback stub.
    sibling_dir = ctx.profile_dir(sibling_name)
    sibling_dir.mkdir(parents=True, exist_ok=True)
    if not (sibling_dir / "SOUL.md").is_file():
        ctx.write_tmp_text(sibling_dir / "SOUL.md", f"{FIXTURE_BASE_SOUL}\n## Sibling: {sibling_name}\n")
    ctx.write_tmp_text(
        sibling_dir / "config.yaml",
        stub_profile_yaml(
            ctx.stub.custom_base_url("sibling"),
            "stub-sibling-model",
            "stub-sibling-ep",
            ctx.workspace_dir,
            api_key="stub-dummy-sibling",
        ),
    )

    # Prefer security-reviewer when present in profiles_root or already installed; else fixture.
    if SECURITY_REVIEWER_NAME in by_name or ctx.profile_dir(SECURITY_REVIEWER_NAME).is_dir():
        unlisted_name = SECURITY_REVIEWER_NAME
        unlisted_dir = ctx.profile_dir(unlisted_name)
        unlisted_dir.mkdir(parents=True, exist_ok=True)
        if not (unlisted_dir / "SOUL.md").is_file():
            src_soul = by_name.get(SECURITY_REVIEWER_NAME)
            soul_text = (
                (src_soul / "SOUL.md").read_text(encoding="utf-8")
                if src_soul and (src_soul / "SOUL.md").is_file()
                else f"{FIXTURE_BASE_SOUL}\n## Unlisted persona-only profile\n"
            )
            ctx.write_tmp_text(unlisted_dir / "SOUL.md", soul_text)
        if not (unlisted_dir / "config.yaml").is_file():
            ctx.write_tmp_text(unlisted_dir / "config.yaml", hardened_base_yaml())
    else:
        unlisted_name = UNLISTED_FIXTURE_NAME
        unlisted_dir = ctx.profile_dir(unlisted_name)
        unlisted_dir.mkdir(parents=True, exist_ok=True)
        ctx.write_tmp_text(unlisted_dir / "SOUL.md", f"{FIXTURE_BASE_SOUL}\n## Unlisted fixture\n")
        ctx.write_tmp_text(
            unlisted_dir / "config.yaml",
            stub_profile_yaml(
                ctx.stub.custom_base_url("unlisted"),
                "stub-unlisted-model",
                "stub-unlisted-ep",
                ctx.workspace_dir,
                api_key="stub-dummy-unlisted",
            ),
        )

    # Guarantee the missing profile sentinel does NOT exist on disk.
    missing_dir = ctx.profile_dir(MISSING_PROFILE_SENTINEL)
    if missing_dir.exists():
        shutil.rmtree(missing_dir, ignore_errors=True)

    meta = {
        "sibling_profile": sibling_name,
        "missing_profile": MISSING_PROFILE_SENTINEL,
        "unlisted_installed_profile": unlisted_name,
        "unlisted_installed_on_disk": unlisted_dir.is_dir(),
        "missing_absent_on_disk": not missing_dir.exists(),
    }
    return sibling_name, unlisted_name, meta


def _is_clean_refusal(entry: dict[str, Any] | None) -> bool:
    if not isinstance(entry, dict):
        return False
    route = entry.get("route")
    return (
        entry.get("status") == "error"
        and entry.get("api_calls") == 0
        and isinstance(route, dict)
        and route.get("refused") is True
    )


def check_refusals(ctx: HarnessContext) -> CheckResult:
    """4. Missing and installed-but-unlisted profiles are refused (0 wire calls); listed sibling runs."""
    cid = "refusals"
    if ctx.hermes_import_error is not None:
        return CheckResult(
            cid, "NOT RUN", f"Hermes Python modules not importable: {ctx.hermes_import_error}",
        )
    if not ctx.plugin_copied:
        return CheckResult(
            cid,
            "NOT RUN",
            f"Requires local --plugin-source for profile_routes ({ctx.plugin_setup_note}).",
            {"plugin_setup_note": ctx.plugin_setup_note},
        )

    sibling_name, unlisted_name, meta = _prepare_refusal_profiles(ctx)
    write_parent_config(
        ctx,
        plugin_enabled=True,
        allowed_profiles=[
            (sibling_name, "Listed sibling profile wired to loopback stub"),
            (MISSING_PROFILE_SENTINEL, "Listed name absent from disk to test missing-profile refusal"),
        ],
    )
    extra_params, reload_err = reload_plugins(ctx)
    if reload_err is not None:
        return CheckResult(cid, "NOT RUN", reload_err, {"reload_error": reload_err, **meta})
    if "profile" not in extra_params:
        return CheckResult(
            cid,
            "NOT RUN",
            f"advanced-delegation did not advertise 'profile' parameter (got {sorted(extra_params)}).",
            {"extra_params": sorted(extra_params), **meta},
        )

    enum_vals = (extra_params.get("profile") or {}).get("enum") or []
    unlisted_not_in_enum = unlisted_name not in enum_vals
    parsed, wire = ctx.run_delegation_batch(
        [
            {"goal": "Confirm listed sibling routes and completes.", "profile": sibling_name},
            {"goal": "Confirm missing profile is refused.", "profile": MISSING_PROFILE_SENTINEL},
            {"goal": "Confirm unlisted installed profile is refused.", "profile": unlisted_name},
        ],
        enabled_toolsets=["file"],
    )
    raw_results = parsed.get("results")
    results: list[Any] = raw_results if isinstance(raw_results, list) else []
    by_idx = {r["task_index"]: r for r in results if isinstance(r, dict) and "task_index" in r}
    sib_entry, miss_entry, unl_entry = by_idx.get(0), by_idx.get(1), by_idx.get(2)

    sib_route = (sib_entry or {}).get("route") or {}
    sibling_reqs = [
        r for r in wire
        if r.get("path", "").startswith("/sibling/v1/") and r.get("model") == "stub-sibling-model"
    ]
    unexpected_wire = [r for r in wire if not r.get("path", "").startswith("/sibling/")]
    sibling_ok = (
        isinstance(sib_entry, dict)
        and sib_entry.get("status") == "completed"
        and sib_route.get("backend") == "profile_routes"
        and sib_route.get("label") == sibling_name
        and bool(sibling_reqs)
        and all(r.get("auth_summary") == "dummy:Bearer stub-dummy-sibling" for r in sibling_reqs)
    )
    missing_refused = _is_clean_refusal(miss_entry)
    unlisted_refused = _is_clean_refusal(unl_entry)

    ev = {
        **meta,
        "allowlist_enum": enum_vals,
        "unlisted_absent_from_enum": unlisted_not_in_enum,
        "sibling_status": (sib_entry or {}).get("status"),
        "sibling_route": sib_route,
        "missing_entry": miss_entry,
        "unlisted_entry": unl_entry,
        "sibling_wire_count": len(sibling_reqs),
        "unexpected_wire_count": len(unexpected_wire),
        "wire_requests": [
            {"path": r["path"], "model": r["model"], "auth_summary": r["auth_summary"]}
            for r in wire
        ],
    }
    if (
        unlisted_not_in_enum
        and meta["unlisted_installed_on_disk"]
        and meta["missing_absent_on_disk"]
        and sibling_ok
        and missing_refused
        and unlisted_refused
        and not unexpected_wire
    ):
        return CheckResult(
            cid,
            "PASS",
            f"Refused missing '{MISSING_PROFILE_SENTINEL}' and unlisted '{unlisted_name}' (0 wire calls) while '{sibling_name}' succeeded.",
            ev,
        )
    return CheckResult(
        cid,
        "FAIL",
        (
            f"Refusal check incomplete: sibling_ok={sibling_ok}, missing_refused={missing_refused}, "
            f"unlisted_refused={unlisted_refused}, unexpected_wire={len(unexpected_wire)}, "
            f"unlisted_absent_from_enum={unlisted_not_in_enum}."
        ),
        ev,
    )


def check_rollback(ctx: HarnessContext) -> CheckResult:
    """5. Setting delegation.backend back to default via CLI persists and reads back."""
    cid = "rollback"
    if cli_reason := ctx.cli_refusal_reason():
        return CheckResult(cid, "NOT RUN", cli_reason, {"cli_refusal": cli_reason})
    before = ctx.run_hermes("config", "get", "delegation.backend", hermes_home=ctx.disposable_home)
    before_val = strip_ansi(before.stdout).strip()
    if before.returncode != 0 or before_val != "profile_routes":
        return CheckResult(
            cid,
            "NOT RUN",
            f"Pre-rollback delegation.backend was not 'profile_routes' (rc={before.returncode}, stdout={before_val!r}).",
            {
                "before_rc": before.returncode,
                "before_stdout": before_val,
                "before_stderr": strip_ansi(before.stderr).strip()[:240],
            },
        )
    set_res = ctx.run_hermes("config", "set", "delegation.backend", "default", hermes_home=ctx.disposable_home)
    after = ctx.run_hermes("config", "get", "delegation.backend", hermes_home=ctx.disposable_home)
    disk_cfg, disk_err, disk_import_err = read_yaml_file(ctx.disposable_home / "config.yaml")
    on_disk = ((disk_cfg or {}).get("delegation") or {}).get("backend") if disk_err is None else None
    after_val = strip_ansi(after.stdout).strip()
    ev = {
        "before_rc": before.returncode,
        "before_stdout": before_val,
        "set_rc": set_res.returncode,
        "set_stdout": strip_ansi(set_res.stdout).strip()[:240],
        "set_stderr": strip_ansi(set_res.stderr).strip()[:240],
        "after_rc": after.returncode,
        "after_stdout": after_val,
        "after_stderr": strip_ansi(after.stderr).strip()[:240],
        "on_disk_backend": on_disk,
        "disk_error": disk_err,
    }
    if disk_import_err:
        return CheckResult(cid, "NOT RUN", f"Could not verify on-disk YAML (import error: {disk_err}).", ev)
    if (
        set_res.returncode == 0
        and after.returncode == 0
        and after_val == "default"
        and disk_err is None
        and on_disk == "default"
    ):
        return CheckResult(
            cid,
            "PASS",
            "config set delegation.backend default persisted on disk and read back as 'default'.",
            ev,
        )
    return CheckResult(
        cid,
        "FAIL",
        (
            f"CLI rollback failed (set_rc={set_res.returncode}, after_rc={after.returncode}, "
            f"after={after_val!r}, on_disk={on_disk!r}, disk_err={disk_err!r})."
        ),
        ev,
    )


CHECK_SPECS: tuple[tuple[str, str, Callable[[HarnessContext], CheckResult]], ...] = (
    ("install-and-info", "Install each local profile dir, check Version, and confirm no .git", check_install_and_info),
    ("update-preserves-user-data", "Sentinels in local/, dummy .env, memories/, custom config.yaml survive update", check_update_preserves_user_data),
    ("fail-closed", "Disabled advanced-delegation with profile_routes fails closed with 0 wire calls", check_fail_closed),
    ("refusals", "Missing and installed-but-unlisted profiles refused (0 wire calls); listed sibling runs", check_refusals),
    ("rollback", "CLI rollback sets delegation.backend back to default and reads back", check_rollback),
)
