"""Shared isolation, clean-source guards, loopback stub, and Hermes helpers.

Reuses the safety core reviewed for the AI-003b Part 1 hermetic harness and
adds disposable-home cleanup ordering (LIFO atexit final sweep) plus an
in-tmp_root HERMES_INSTALL_ROOT stamp so clean git-archive snapshots can
evaluate distribution `hermes_requires` without modifying `--hermes-repo`.
"""
from __future__ import annotations

import atexit
from dataclasses import dataclass, field
import importlib.util
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any

# Prevent bytecode writes inside the repository or clean Hermes source copy.
sys.dont_write_bytecode = True

SAFE_BASE_ENV_ALLOWLIST: tuple[str, ...] = (
    "PATH", "USER", "LOGNAME", "LANG", "LC_ALL", "LC_CTYPE", "TERM",
)
BLOCKED_ENV_PREFIXES: tuple[str, ...] = (
    "ANTHROPIC_", "OPENAI_", "GEMINI_", "CLAUDE_", "GOOGLE_API_", "GOOGLE_APPLICATION_",
    "VERTEX_", "OPENROUTER_", "XAI_", "GROQ_", "DEEPSEEK_", "MISTRAL_", "COHERE_",
    "TOGETHER_", "FIREWORKS_", "PERPLEXITY_", "AZURE_OPENAI_", "AZURE_ANTHROPIC_",
    "AZURE_FOUNDRY_", "NOUS_", "MINIMAX_", "MOONSHOT_", "ZHIPU_", "DASHSCOPE_",
    "QWEN_", "KIMI_", "GLM_", "HUGGINGFACE_", "AWS_ACCESS_KEY", "AWS_SECRET_ACCESS_KEY",
    "AWS_SESSION_TOKEN", "AWS_BEARER_TOKEN_", "BWS_",
)
BLOCKED_ENV_EXACT: frozenset[str] = frozenset({
    "API_KEY", "GOOGLE_API_KEY", "GOOGLE_APPLICATION_CREDENTIALS", "AWS_PROFILE",
    "AWS_SHARED_CREDENTIALS_FILE", "AWS_WEB_IDENTITY_TOKEN_FILE",
    "GH_TOKEN", "GITHUB_TOKEN", "HF_TOKEN", "HERMES_API_KEY",
    "OP_SERVICE_ACCOUNT_TOKEN", "BW_SESSION",
})
BLOCKED_ENV_SUFFIXES: tuple[str, ...] = (
    "_API_KEY", "_OAUTH_TOKEN", "_ACCESS_TOKEN", "_SECRET_KEY",
    "_BOT_TOKEN", "_APP_TOKEN", "_BASE_URL",
)
ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")
SAFETY_EXIT_CODE = 99
RECOVERY_MARKERS: tuple[str, ...] = (
    ".update-incomplete",
    ".lazy-refresh-incomplete",
    ".hermes-update-zip-swap",
    ".git/hermes-update-pull",
)
_CORE_HERMES_MODULES: tuple[str, ...] = (
    "hermes_bootstrap", "hermes_cli", "hermes_cli.main", "hermes_constants",
    "hermes_yaml", "pm", "run_agent", "agent", "tools",
)
_CLI_SHIM = (
    "import importlib.util, json, pathlib, runpy, sys\n"
    "sys.dont_write_bytecode = True\n"
    "repo = pathlib.Path(sys.argv[1]).resolve()\n"
    "forbidden = [pathlib.Path(p).resolve(strict=False) for p in json.loads(sys.argv[2])]\n"
    "cli_args = sys.argv[3:]\n"
    "def _in(p, roots):\n"
    "    rp = pathlib.Path(p).resolve(strict=False)\n"
    "    return any(rp == r or r in rp.parents for r in roots)\n"
    "def _fail(msg):\n"
    "    sys.stderr.write(f'SAFETY REFUSAL: {msg}\\n')\n"
    "    sys.exit(99)\n"
    "if (repo / '.env').exists() or (repo / '.env').is_symlink():\n"
    "    _fail(f'clean source contains .env: {repo / \".env\"}')\n"
    "if (repo / '.git').exists() or (repo / '.git').is_symlink():\n"
    "    _fail(f'clean source contains .git: {repo / \".git\"}')\n"
    "def _is_ed(obj):\n"
    "    m = getattr(obj, '__module__', '') or ''\n"
    "    return '__editable__' in m and 'hermes' in m.lower()\n"
    "sys.meta_path[:] = [f for f in sys.meta_path if not _is_ed(f)]\n"
    "sys.path_hooks[:] = [h for h in sys.path_hooks if not _is_ed(h)]\n"
    "for _k in [k for k in sys.path_importer_cache if '__editable__' in str(k) or (k and _in(k, forbidden))]:\n"
    "    sys.path_importer_cache.pop(_k, None)\n"
    "sys.path[:] = [\n"
    "    p for p in sys.path\n"
    "    if p not in ('', '.') and '__editable__.hermes' not in p\n"
    "    and not _in(p, forbidden) and pathlib.Path(p).resolve(strict=False) != repo\n"
    "]\n"
    "sys.path.insert(0, str(repo))\n"
    "for mod in ('hermes_bootstrap', 'hermes_cli', 'hermes_cli.main', 'hermes_constants', 'pm'):\n"
    "    sp = importlib.util.find_spec(mod)\n"
    "    if sp is None or not sp.origin or not _in(sp.origin, [repo]) or _in(sp.origin, forbidden):\n"
    "        _fail(f'{mod} resolved outside clean source: {getattr(sp, \"origin\", None)}')\n"
    "sys.argv = [str(repo / 'hermes_cli' / 'main.py'), *cli_args]\n"
    "try:\n"
    "    runpy.run_module('hermes_cli.main', run_name='__main__', alter_sys=True)\n"
    "finally:\n"
    "    top = {\n"
    "        p.stem if p.is_file() else p.name for p in repo.iterdir()\n"
    "        if (p.is_file() and p.suffix == '.py') or (p.is_dir() and (p / '__init__.py').is_file())\n"
    "    }\n"
    "    bad = []\n"
    "    for name, m in list(sys.modules.items()):\n"
    "        f = getattr(m, '__file__', None)\n"
    "        if isinstance(f, str) and f:\n"
    "            if _in(f, forbidden) or (name.split('.', 1)[0] in top and not _in(f, [repo])):\n"
    "                bad.append(f'{name}={f}')\n"
    "        mp = getattr(m, '__path__', None)\n"
    "        if mp:\n"
    "            for entry in list(mp):\n"
    "                if isinstance(entry, str) and entry:\n"
    "                    if '__editable__' in entry or _in(entry, forbidden) or (name.split('.', 1)[0] in top and not _in(entry, [repo])):\n"
    "                        bad.append(f'{name}.__path__={entry}')\n"
    "    sf = sys.modules.get('hermes_cli._startup_fast')\n"
    "    if sf is not None and pathlib.Path(sf.project_root_str()).resolve(strict=False) != repo:\n"
    "        bad.append(f'project_root_str={sf.project_root_str()}')\n"
    "    if bad:\n"
    "        _fail('Hermes module(s) resolved outside clean source: ' + ', '.join(sorted(set(bad))[:8]))\n"
)


class SafetyRefusal(RuntimeError):
    """Raised when an isolation or clean-source guard refuses execution (exit code 2)."""


@dataclass
class CheckResult:
    check_id: str
    status: str  # "PASS" | "FAIL" | "NOT RUN"
    reason: str
    evidence: dict[str, Any] = field(default_factory=dict)
    harness_error: bool = False

    def to_dict(self, desc_map: dict[str, str]) -> dict[str, Any]:
        return {
            "id": self.check_id,
            "description": desc_map.get(self.check_id, ""),
            "status": self.status,
            "reason": self.reason,
            "evidence": self.evidence,
            "harness_error": self.harness_error,
        }


def strip_ansi(text: str) -> str:
    return ANSI_RE.sub("", text or "")


def compute_real_hermes_homes() -> list[Path]:
    """Resolve all candidate real Hermes home paths from env HOME and passwd."""
    homes: list[Path] = [Path.home()]
    try:
        pw_home = Path(pwd.getpwuid(os.getuid()).pw_dir)
        if pw_home not in homes:
            homes.append(pw_home)
    except (KeyError, OSError):
        pass
    suffix = os.environ.get("HERMES_DATA_DIR_SUFFIX", "")
    return list(dict.fromkeys(
        (b / n).resolve(strict=False) for b in homes for n in (".hermes" + suffix, ".hermes")
    ))


# Snapshot real Hermes home paths once at import time, before HOME is repointed.
REAL_HERMES_HOMES: list[Path] = compute_real_hermes_homes()


def real_hermes_homes() -> list[Path]:
    return list(REAL_HERMES_HOMES)


def is_inside_any(target: Path, roots: list[Path]) -> Path | None:
    resolved = target.expanduser().resolve(strict=False)
    for root in roots:
        r = root.expanduser().resolve(strict=False)
        if resolved == r or r in resolved.parents:
            return r
    return None


def find_blocked_provider_env_vars(environ: dict[str, str] | os._Environ[str]) -> list[str]:
    """Return sorted names of non-empty blocked credential/provider env vars (never values)."""
    return sorted(
        k for k, v in environ.items()
        if str(v or "").strip() and (
            k.upper() in BLOCKED_ENV_EXACT
            or any(k.upper().startswith(p) for p in BLOCKED_ENV_PREFIXES)
            or any(k.upper().endswith(s) for s in BLOCKED_ENV_SUFFIXES)
        )
    )


def expand_caller_path(raw: str) -> Path:
    """Expand env vars and `~` against the caller's original environment."""
    return Path(os.path.expanduser(os.path.expandvars(raw)))


def enforce_startup_safety_guard(
    out_path: Path | None,
    repo_root: Path,
    *,
    plugin_source: Path | None = None,
    profiles_root: Path | None = None,
) -> Path:
    """Refuse (exit 2) if --out/HERMES_HOME/inputs violate isolation or keys are set."""
    real_homes = real_hermes_homes()
    if out_path is None:
        raise SafetyRefusal("Pass --out <path> outside the repository and outside the real Hermes home.")
    if (hit := is_inside_any(out_path, real_homes)) is not None:
        raise SafetyRefusal(f"--out ({out_path}) resolves inside the real Hermes home ({hit}).")
    if (hit := is_inside_any(out_path, [repo_root])) is not None:
        raise SafetyRefusal(f"--out ({out_path}) resolves inside this repository ({hit}).")
    if raw_home := os.environ.get("HERMES_HOME", "").strip():
        expanded = expand_caller_path(raw_home)
        if (hit := is_inside_any(expanded, real_homes)) is not None:
            raise SafetyRefusal(f"HERMES_HOME ({expanded}) resolves inside the real Hermes home ({hit}).")
    if plugin_source is not None and (hit := is_inside_any(plugin_source, real_homes)) is not None:
        raise SafetyRefusal(f"--plugin-source ({plugin_source}) resolves inside the real Hermes home ({hit}).")
    if profiles_root is not None and (hit := is_inside_any(profiles_root, real_homes)) is not None:
        raise SafetyRefusal(f"--profiles-root ({profiles_root}) resolves inside the real Hermes home ({hit}).")
    if blocked := find_blocked_provider_env_vars(os.environ):
        raise SafetyRefusal(
            f"Provider credential env var(s) set (names only): {', '.join(blocked)}. Unset before running."
        )
    return out_path.resolve(strict=False)


def select_safe_temp_base() -> Path:
    """Pick a writable temp base outside real Hermes home WITHOUT calling tempfile.gettempdir()."""
    real_homes = real_hermes_homes()
    raw_candidates = [os.environ.get(k, "").strip() for k in ("TMPDIR", "TEMP", "TMP")]
    raw_candidates.extend(["/tmp", "/var/tmp"])
    for raw in raw_candidates:
        if not raw:
            continue
        cand = Path(raw)
        if cand.is_dir() and os.access(cand, os.W_OK | os.X_OK) and is_inside_any(cand, real_homes) is None:
            return cand.resolve()
    raise SafetyRefusal("Cannot locate a writable temporary base directory outside the real Hermes home.")


def verify_disposable_paths(tmp_root: Path, *paths: Path) -> None:
    real_homes = real_hermes_homes()
    for path in (tmp_root, *paths):
        if (hit := is_inside_any(path, real_homes)) is not None:
            raise SafetyRefusal(f"Disposable path ({path}) resolves inside the real Hermes home ({hit}).")


def build_scrubbed_env(
    hermes_home: Path,
    tmp_dir: Path,
    fake_home: Path,
    *,
    hermes_repo: Path | None = None,
    managed_dir: Path | None = None,
    install_stamp_dir: Path | None = None,
    extra: dict[str, str] | None = None,
) -> dict[str, str]:
    """Build a minimal allowlisted environment with disposable HERMES_HOME, TMPDIR, and HOME."""
    real_homes = real_hermes_homes()
    for label, p in (("HERMES_HOME", hermes_home), ("TMPDIR", tmp_dir), ("HOME", fake_home)):
        if (hit := is_inside_any(p, real_homes)) is not None:
            raise SafetyRefusal(f"{label} ({p}) resolves inside the real Hermes home ({hit}).")
    env = {k: os.environ[k] for k in SAFE_BASE_ENV_ALLOWLIST if k in os.environ}
    env.update({
        "HOME": str(fake_home),
        "HERMES_HOME": str(hermes_home),
        "TMPDIR": str(tmp_dir),
        "TEMP": str(tmp_dir),
        "TMP": str(tmp_dir),
        "XDG_CONFIG_HOME": str(fake_home / ".config"),
        "XDG_CACHE_HOME": str(fake_home / ".cache"),
        "XDG_DATA_HOME": str(fake_home / ".local" / "share"),
        "NO_COLOR": "1",
        "HERMES_DISABLE_LAZY_INSTALLS": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONSAFEPATH": "1",
        "NO_PROXY": "127.0.0.1,localhost",
        "no_proxy": "127.0.0.1,localhost",
        "GIT_CONFIG_NOSYSTEM": "1",
    })
    if managed_dir is not None:
        # Absent dir inside tmp_root forces managed_scope.get_managed_dir() -> None.
        env["HERMES_MANAGED_DIR"] = str(managed_dir)
    if install_stamp_dir is not None:
        # Disposable stamp dir inside tmp_root lets version_info read a baseVersion
        # without modifying --hermes-repo (pm/paths.py:13-34).
        env["HERMES_INSTALL_ROOT"] = str(install_stamp_dir)
    if hermes_repo is not None:
        env["PYTHONPATH"] = str(hermes_repo)
    if extra:
        env.update(extra)
    if leaked := find_blocked_provider_env_vars(env):
        raise SafetyRefusal(f"Blocked env var(s) in scrubbed env (names only): {', '.join(leaked)}")
    return env


def scrub_process_env(
    disposable_home: Path,
    tmp_dir: Path,
    fake_home: Path,
    *,
    hermes_repo: Path | None = None,
    managed_dir: Path | None = None,
    install_stamp_dir: Path | None = None,
) -> None:
    """Scrub in-process os.environ and pin tempfile.tempdir before any Hermes import."""
    sys.dont_write_bytecode = True
    clean = build_scrubbed_env(
        disposable_home, tmp_dir, fake_home,
        hermes_repo=hermes_repo, managed_dir=managed_dir, install_stamp_dir=install_stamp_dir,
    )
    os.environ.clear()
    os.environ.update(clean)
    tempfile.tempdir = str(tmp_dir)
    if Path(tempfile.gettempdir()).resolve() != tmp_dir.resolve():
        raise SafetyRefusal(f"tempfile.gettempdir()={tempfile.gettempdir()}, expected {tmp_dir}.")


def run_cmd(
    argv: list[str],
    *,
    hermes_home: Path,
    tmp_dir: Path,
    fake_home: Path,
    cwd: Path | None = None,
    timeout: int = 120,
    hermes_repo: Path | None = None,
    managed_dir: Path | None = None,
    install_stamp_dir: Path | None = None,
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Sole child-process entry point; always passes scrubbed env and disposable paths."""
    child_env = build_scrubbed_env(
        hermes_home, tmp_dir, fake_home,
        hermes_repo=hermes_repo, managed_dir=managed_dir,
        install_stamp_dir=install_stamp_dir, extra=extra_env,
    )
    assert child_env.get("HERMES_HOME") == str(hermes_home)
    assert child_env.get("HOME") == str(fake_home)
    assert child_env.get("HERMES_DISABLE_LAZY_INSTALLS") == "1"
    assert child_env.get("PYTHONDONTWRITEBYTECODE") == "1"
    return subprocess.run(
        argv, env=child_env, cwd=str(cwd) if cwd else None,
        capture_output=True, text=True, timeout=timeout, check=False,
    )


def detect_real_hermes_checkout(hermes_bin: str | None) -> Path | None:
    """Locate the live installed Hermes checkout read-only (never executes the launcher)."""
    if not hermes_bin:
        return None
    bin_path = Path(hermes_bin)
    try:
        text = bin_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        text = ""
    if m := re.search(r"exec\s+([^\s\"']+)/\.hermes/bin/hermes\b", text):
        cand = Path(m.group(1)).resolve()
        if (cand / "hermes_cli").is_dir():
            return cand
    return next(
        (
            p for p in bin_path.resolve().parents
            if (p / "hermes_cli").is_dir() and (p / "tools" / "delegate_tool.py").is_file()
        ),
        None,
    )


def collect_forbidden_hermes_roots(hermes_bin: str | None) -> list[Path]:
    """Collect live checkout and editable-install workspace roots that must NEVER be imported."""
    roots: list[Path] = []
    if live := detect_real_hermes_checkout(hermes_bin):
        roots.append(live.resolve(strict=False))
    for name, mod in list(sys.modules.items()):
        if "__editable__" in name and "hermes" in name.lower():
            mapping = getattr(mod, "MAPPING", None)
            if isinstance(mapping, dict):
                for val in mapping.values():
                    if isinstance(val, str) and val:
                        parent = Path(val).resolve(strict=False).parent
                        if parent not in roots:
                            roots.append(parent)
    sibling_ws = Path(sys.prefix).resolve(strict=False).parent / "workspace"
    if sibling_ws.is_dir() and sibling_ws not in roots:
        roots.append(sibling_ws)
    return list(dict.fromkeys(roots))


def check_no_repo_dotenv(repo: Path, context: str) -> None:
    """Metadata-only check (never reads bytes): refuse if `<repo>/.env` exists or is a symlink."""
    checkout_env = repo / ".env"
    if checkout_env.exists() or checkout_env.is_symlink():
        raise SafetyRefusal(
            f"Refusing ({context}): {checkout_env} exists; Hermes loads PROJECT_ROOT/.env with override=True."
        )


def check_no_repo_git(repo: Path, context: str) -> None:
    """Metadata-only check: refuse if `<repo>/.git` exists or is a symlink."""
    checkout_git = repo / ".git"
    if checkout_git.exists() or checkout_git.is_symlink():
        raise SafetyRefusal(
            f"Refusing ({context}): {checkout_git} exists; pass a clean git-archive copy without .git."
        )


def validate_clean_hermes_repo(
    explicit_repo: Path | None,
    forbidden_roots: list[Path],
    repo_root: Path,
) -> Path:
    """Require an explicit clean Hermes source copy without .env or .git."""
    if explicit_repo is None:
        raise SafetyRefusal(
            "Pass --hermes-repo <clean-source-dir>; refusing to fall back to live checkout or editable install."
        )
    repo = explicit_repo.resolve(strict=False)
    if not repo.is_dir() or not (repo / "hermes_cli" / "__init__.py").is_file() or not (repo / "run_agent.py").is_file():
        raise SafetyRefusal(f"--hermes-repo ({repo}) is not a valid Hermes source tree.")
    if (hit := is_inside_any(repo, real_hermes_homes())) is not None:
        raise SafetyRefusal(f"--hermes-repo ({repo}) resolves inside the real Hermes home ({hit}).")
    if (hit := is_inside_any(repo, forbidden_roots)) is not None:
        raise SafetyRefusal(f"--hermes-repo ({repo}) resolves inside a live/editable Hermes root ({hit}).")
    if (hit := is_inside_any(repo, [repo_root])) is not None:
        raise SafetyRefusal(f"--hermes-repo ({repo}) resolves inside this repository ({hit}).")
    check_no_repo_dotenv(repo, "startup")
    check_no_repo_git(repo, "startup")
    for marker in RECOVERY_MARKERS:
        if (repo / marker).exists() or (repo / marker).is_symlink():
            raise SafetyRefusal(f"--hermes-repo ({repo}) contains recovery marker {marker!r}.")
    return repo


def prepare_install_stamp_dir(
    tmp_root: Path,
    hermes_repo: Path,
    hermes_version: str,
) -> Path | None:
    """Write a disposable install-stamp.json in tmp_root when hermes_repo has none."""
    if (hermes_repo / "install-stamp.json").is_file():
        return None
    if not SEMVER_RE.match(hermes_version):
        raise SafetyRefusal(f"--hermes-version must be X.Y.Z semver, got {hermes_version!r}.")
    stamp_dir = tmp_root / "install-stamp"
    stamp_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "commit": "1" * 40,
        "baseVersion": hermes_version,
        "displayVersion": hermes_version,
        "source": "ci",
        "updateMechanism": "external",
    }
    (stamp_dir / "install-stamp.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return stamp_dir


def hermes_top_level_names(repo: Path) -> frozenset[str]:
    """All top-level Python module stems and package directory names in `repo`."""
    return frozenset(
        p.stem if p.is_file() else p.name
        for p in repo.iterdir()
        if (p.is_file() and p.suffix == ".py") or (p.is_dir() and (p / "__init__.py").is_file())
    )


def _is_editable_hermes_hook(obj: Any) -> bool:
    mod_name = getattr(obj, "__module__", "") or ""
    return "__editable__" in mod_name and "hermes" in mod_name.lower()


def ensure_hermes_importable(repo: Path, forbidden_roots: list[Path]) -> None:
    """Force clean-source precedence ahead of site-packages and strip editable Hermes finders."""
    sys.dont_write_bytecode = True
    sys.meta_path[:] = [f for f in sys.meta_path if not _is_editable_hermes_hook(f)]
    sys.path_hooks[:] = [h for h in sys.path_hooks if not _is_editable_hermes_hook(h)]
    for k in [
        k for k in sys.path_importer_cache
        if "__editable__" in str(k) or (k and is_inside_any(Path(k), forbidden_roots) is not None)
    ]:
        sys.path_importer_cache.pop(k, None)
    repo_resolved = repo.resolve(strict=False)
    sys.path[:] = [
        entry for entry in sys.path
        if entry not in ("", ".")
        and "__editable__.hermes" not in entry
        and is_inside_any(Path(entry), forbidden_roots) is None
        and Path(entry).resolve(strict=False) != repo_resolved
    ]
    sys.path.insert(0, str(repo_resolved))

    if importlib.util.find_spec("ruamel") is None:
        for anc in Path(sys.prefix).resolve().parents:
            if (pm_root := anc / "pm-runtime" / "generations").is_dir():
                for sp in sorted(pm_root.glob("*/lib/python*/site-packages")):
                    if str(sp) not in sys.path:
                        sys.path.append(str(sp))
                break

    for mod_name in _CORE_HERMES_MODULES:
        spec = importlib.util.find_spec(mod_name)
        origin = getattr(spec, "origin", None) if spec is not None else None
        if spec is None or not origin:
            raise SafetyRefusal(f"Core Hermes module {mod_name!r} not found under clean source {repo_resolved}.")
        origin_path = Path(origin).resolve(strict=False)
        if is_inside_any(origin_path, forbidden_roots) is not None or is_inside_any(origin_path, [repo_resolved]) is None:
            raise SafetyRefusal(
                f"Core Hermes module {mod_name!r} resolved to {origin_path}, outside clean source {repo_resolved}."
            )


def assert_hermes_modules_from_repo(
    repo: Path,
    forbidden_roots: list[Path],
    top_names: frozenset[str] | None = None,
) -> None:
    """Refuse if any loaded Hermes module resolves inside forbidden roots or outside `repo`."""
    repo_resolved = repo.resolve(strict=False)
    names = top_names if top_names is not None else hermes_top_level_names(repo_resolved)
    violations: list[str] = []
    for mod_name, mod in list(sys.modules.items()):
        top = mod_name.split(".", 1)[0]
        mfile = getattr(mod, "__file__", None)
        if isinstance(mfile, str) and mfile:
            p = Path(mfile).resolve(strict=False)
            if is_inside_any(p, forbidden_roots) is not None:
                violations.append(f"{mod_name}={p} (forbidden)")
            elif top in names and is_inside_any(p, [repo_resolved]) is None:
                violations.append(f"{mod_name}={p} (outside clean repo)")
        mpath = getattr(mod, "__path__", None)
        if mpath:
            for entry in list(mpath):
                if isinstance(entry, str) and entry:
                    if "__editable__" in entry:
                        violations.append(f"{mod_name}.__path__={entry} (editable)")
                        continue
                    p = Path(entry).resolve(strict=False)
                    if is_inside_any(p, forbidden_roots) is not None:
                        violations.append(f"{mod_name}.__path__={p} (forbidden)")
                    elif top in names and is_inside_any(p, [repo_resolved]) is None:
                        violations.append(f"{mod_name}.__path__={p} (outside clean repo)")
    if violations:
        raise SafetyRefusal(
            f"Loaded Hermes module(s) resolved outside clean source ({repo_resolved}): "
            f"{', '.join(sorted(set(violations))[:8])}"
        )


def verify_hermes_runtime_isolation(
    tmp_root: Path,
    disposable_home: Path,
    hermes_repo: Path,
    forbidden_roots: list[Path],
    top_names: frozenset[str],
    *,
    install_stamp_dir: Path | None = None,
) -> None:
    """Confirm Hermes resolves clean source, disposable HERMES_HOME, and empty auth pool."""
    check_no_repo_dotenv(hermes_repo, "pre-import")
    check_no_repo_git(hermes_repo, "pre-import")
    import hermes_cli
    from hermes_cli import _startup_fast
    from hermes_cli.auth import read_credential_pool
    from hermes_constants import get_default_hermes_root, get_hermes_home
    from pm import paths as pm_paths

    repo_resolved = hermes_repo.resolve(strict=False)
    expected_install = (install_stamp_dir or hermes_repo).resolve(strict=False)
    pkg_root = Path(hermes_cli.__file__).resolve().parent.parent
    check_no_repo_dotenv(pkg_root, "imported-hermes_cli")
    if pkg_root != repo_resolved:
        raise SafetyRefusal(f"hermes_cli loaded from {pkg_root}, expected clean source {repo_resolved}.")
    proj_root = Path(_startup_fast.project_root_str()).resolve(strict=False)
    if proj_root != repo_resolved:
        raise SafetyRefusal(f"project_root_str()={proj_root}, expected clean source {repo_resolved}.")
    if pm_paths.repo_root().resolve(strict=False) != repo_resolved:
        raise SafetyRefusal(f"pm.paths.repo_root()={pm_paths.repo_root()}, expected {repo_resolved}.")
    if pm_paths.install_root().resolve(strict=False) != expected_install:
        raise SafetyRefusal(f"pm.paths.install_root()={pm_paths.install_root()}, expected {expected_install}.")
    r_home = get_hermes_home().resolve(strict=False)
    r_root = get_default_hermes_root().resolve(strict=False)
    real_homes = real_hermes_homes()
    if r_home != disposable_home.resolve(strict=False) or r_root != tmp_root.resolve(strict=False):
        raise SafetyRefusal(f"Hermes resolved home={r_home}, root={r_root}; expected {disposable_home}, {tmp_root}.")
    if is_inside_any(r_home, real_homes) or is_inside_any(r_root, real_homes):
        raise SafetyRefusal("Hermes resolved home/root inside the real Hermes home.")
    if pool := read_credential_pool():
        raise SafetyRefusal(f"Disposable home saw non-empty credential pool providers: {sorted(pool)}.")
    assert_hermes_modules_from_repo(repo_resolved, forbidden_roots, top_names)


@dataclass
class HarnessContext:
    tmp_root: Path
    disposable_home: Path
    tmp_sub: Path
    fake_home: Path
    workspace_dir: Path
    managed_dir: Path
    install_stamp_dir: Path | None
    stub: Any
    hermes_repo: Path
    forbidden_roots: list[Path]
    top_names: frozenset[str]
    profiles_root: Path
    using_fixtures: bool
    plugin_copied: bool = False
    plugin_setup_note: str = ""
    plugin_source_used: str = ""
    hermes_import_error: str | None = None

    def profile_dir(self, name: str) -> Path:
        return self.tmp_root / "profiles" / name

    def cli_refusal_reason(self) -> str | None:
        """Return a reason string if safe clean-source CLI execution is unavailable, else None."""
        if sys.prefix == sys.base_prefix:
            return "Requires Hermes venv Python (sys.prefix != sys.base_prefix) to avoid PM sync."
        if self.hermes_import_error is not None:
            return f"Hermes Python modules not importable: {self.hermes_import_error}"
        check_no_repo_dotenv(self.hermes_repo, "pre-cli")
        check_no_repo_git(self.hermes_repo, "pre-cli")
        for marker in RECOVERY_MARKERS:
            if (self.hermes_repo / marker).is_file():
                return f"Clean source contains {marker}; refusing CLI run to avoid recovery."
        return None

    def run_hermes(
        self,
        *cli_args: str,
        hermes_home: Path,
        cwd: Path | None = None,
        timeout: int = 120,
    ) -> subprocess.CompletedProcess[str]:
        """Run Hermes CLI via `-B -P -c <_CLI_SHIM>` pinned strictly to clean `hermes_repo`."""
        if reason := self.cli_refusal_reason():
            raise SafetyRefusal(f"Refusing Hermes CLI invocation: {reason}")
        py_paths = [str(self.hermes_repo)]
        py_paths += [p for p in sys.path if "pm-runtime" in p and p not in py_paths]
        res = run_cmd(
            [
                sys.executable, "-B", "-P", "-c", _CLI_SHIM,
                str(self.hermes_repo),
                json.dumps([str(p) for p in self.forbidden_roots]),
                *cli_args,
            ],
            hermes_home=hermes_home,
            tmp_dir=self.tmp_sub,
            fake_home=self.fake_home,
            cwd=cwd or self.workspace_dir,
            timeout=timeout,
            hermes_repo=self.hermes_repo,
            managed_dir=self.managed_dir,
            install_stamp_dir=self.install_stamp_dir,
            extra_env={"PYTHONPATH": os.pathsep.join(py_paths)},
        )
        if res.returncode == SAFETY_EXIT_CODE or "SAFETY REFUSAL:" in (res.stderr or ""):
            raise SafetyRefusal(f"CLI clean-source guard tripped: {strip_ansi(res.stderr).strip()[:300]}")
        return res

    def write_tmp_text(self, path: Path, content: str) -> None:
        resolved, root_resolved = path.resolve(strict=False), self.tmp_root.resolve(strict=False)
        if resolved != root_resolved and root_resolved not in resolved.parents:
            raise SafetyRefusal(f"Refused write outside tmp_root: {path}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def run_delegation_batch(
        self,
        tasks: list[dict[str, Any]],
        *,
        enabled_toolsets: list[str],
        cwd: Path | None = None,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """Dispatch a delegate_task batch; snapshots stub requests AFTER parent init."""
        check_no_repo_dotenv(self.hermes_repo, "pre-run_agent")
        check_no_repo_git(self.hermes_repo, "pre-run_agent")
        import run_agent
        from run_agent import AIAgent
        from tools.delegate_tool import delegate_task

        if getattr(run_agent, "_loaded_env_paths", None):
            raise SafetyRefusal(f"run_agent loaded unexpected .env file(s): {run_agent._loaded_env_paths}")
        assert_hermes_modules_from_repo(self.hermes_repo, self.forbidden_roots, self.top_names)

        parent = AIAgent(
            model="stub-parent-model",
            provider="stub-parent-ep",
            base_url=self.stub.base_url,
            api_key="stub-dummy-parent",
            enabled_toolsets=enabled_toolsets,
            quiet_mode=True,
            skip_memory=True,
            skip_context_files=True,
            platform="cli",
            cwd=str(cwd or self.workspace_dir),
        )
        # Snapshot after parent init so parent metadata probes do not mask child wire counts.
        idx = self.stub.snapshot_index()
        try:
            raw = delegate_task(tasks=tasks, parent_agent=parent)
        finally:
            parent.close()
        assert_hermes_modules_from_repo(self.hermes_repo, self.forbidden_roots, self.top_names)
        parsed = json.loads(raw) if isinstance(raw, str) else raw
        return (parsed if isinstance(parsed, dict) else {"raw": parsed}), self.stub.requests_since(idx)


def drain_hermes_teardown() -> None:
    """Run idempotent Hermes browser teardown before tmp_root removal.

    AIAgent.close() imports tools.browser_session (via cleanup_browser), which
    registers tools.browser_session._atexit_cleanup. At interpreter exit that
    atexit hook calls tools.browser_lightpanda.reap_orphaned_lightpanda() ->
    _state_dir(), recreating `<HERMES_HOME>/cache/browser-use/lightpanda` after
    main()'s finally: rmtree. Running emergency_cleanup_all_sessions() first
    marks `_cleanup_done = True` so the later atexit call is a no-op.
    """
    if "tools.browser_session" not in sys.modules:
        return
    try:
        from tools.browser_session_lifecycle import emergency_cleanup_all_sessions, stop_cleanup_thread

        emergency_cleanup_all_sessions()
        stop_cleanup_thread()
    except Exception:
        pass


def safe_rmtree_disposable(tmp_root: Path) -> None:
    """Remove only the harness-created tmp_root, refusing any real Hermes home."""
    if is_inside_any(tmp_root, real_hermes_homes()) is not None:
        return
    if tmp_root.exists():
        shutil.rmtree(tmp_root, ignore_errors=True)


def register_final_cleanup(tmp_root: Path, *, keep: bool) -> None:
    """Register an atexit sweep BEFORE any Hermes import (LIFO -> runs last)."""
    if keep:
        return

    def _final_sweep() -> None:
        safe_rmtree_disposable(tmp_root)

    atexit.register(_final_sweep)


def read_yaml_file(path: Path) -> tuple[dict[str, Any] | None, str | None, bool]:
    """Read YAML via hermes_yaml.safe_load -> (data, err_str, is_import_error)."""
    try:
        from hermes_yaml import safe_load
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}", True
    try:
        data = safe_load(path.read_text(encoding="utf-8"))
        return (data if isinstance(data, dict) else {}), None, False
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}", False
