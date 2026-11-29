# OuroAgentProfiles: agent instructions

Versioned Hermes Agent subagent profile distributions for OuroHub's multi-agent workflow (plan `AI-003`). Cloned inside OuroHub as a git submodule at `tools/agent-profiles` (`hub-only (private)` tier, hub hooks; OQ-1 A).

Full rules: OuroHub [AGENTS.md](https://github.com/Moins-Technologies-Inc/OuroHub/blob/main/AGENTS.md) (complete standards, workflow, hooks, build host, MCP servers, privacy). When this file and the hub differ, the stricter rule wins. Owner decisions cited by ID (OQ-1 to OQ-10, E216, E217, D2, D9) are in the hub's `plans/OWNER-QUESTIONS.md`, `plans/REQUIREMENTS.md`, and `plans/ouro-ai/AI-003-agent-profiles.md`.

## What this repository holds

- `base/SOUL.base.md`: single shared source for the owner's base persona text (OQ-8).
- `profiles/<type>/`: declarative Hermes profile distributions (`distribution.yaml`, `SOUL.md`, `config.yaml`, `.gitignore`). Not yet authored; profiles arrive in slices `AI-003d` and `AI-003e`.
- `docs/wiki/`: onboarding, release, and troubleshooting documentation.
- `scripts/validate-profiles.py` and `tests/`: standard-library-only static validator and unit tests.
- `scripts/test-disposable-routes.py`: disposable-home loopback-stub routing, refusal, and rollback harness (slice `AI-003c`).

## Binding profile rules

- **Persona changes (OQ-7 A):** Hermes refuses subagent writes to `SOUL.md`. Never bypass or retry a refusal. Authors draft `SOUL.proposal.md` starting with the exact bytes of `base/SOUL.base.md`, and the orchestrator applies the reviewed proposal to `SOUL.md` in the main chat with the owner's approval at the prompt.
- **`security-reviewer` boundary (OQ-6 D, OQ-9 B, OQ-3 A):** `security-reviewer` is authored as persona, skills, and result format only, is omitted on other developers' machines, and is **never** wired into `profile_routes` or any shipped allowlist or default developer install list. Track 2 reviews stay on today's procedure.
- **No child `agent.system_prompt`, `agent.disabled_toolsets`, `mcp.json`, or `skills/`:** persona lives only in `SOUL.md`; read-only is not enforced by profile config (`agent.disabled_toolsets` had no effect on routed children in `AI-003b` Part 1); `codebase-memory` MCP stays on the parent profile; hub skills are referenced via `skills.external_dirs: ["${OUROHUB_DIR}/skills"]` (OQ-5 A).

## What must never be committed here

- Credentials, API keys, OAuth tokens, `.env`, `.env.*`, `auth.json`, or account labels.
- Runtime Hermes state: `state.db*`, `hermes_state.db`, `response_store.db*`, `memories/`, `sessions/`, `logs/`, `plans/`, `workspace/`, `home/`, `*_cache/`, `local/`, `checkpoints/`, `backups/`, `cron/*` (other than `cron/jobs.json`), `skills/.*`.
- Machine names, user names, LAN addresses, private hostnames, absolute home paths, or the name, port, or URL of the owner's local provider application.
- Symlinks anywhere outside `.git`, Python bytecode (`__pycache__/`, `*.pyc`), or binary files outside the hub allow-list.
- OuroNexus material or code from private-tier commercial products.

## Standards and checks

- No Rust crate today. Scripts use system `python3` with the standard library only (no third-party packages).
- Hard cap of 800 lines on every new or changed text file.
- TDD: failing test first, RED run kept. A fresh reviewer passes every code change.
- Run the static validator from the repository root: `python3 -B scripts/validate-profiles.py`
- Run the validator unit tests from the repository root: `python3 -B -m unittest discover -s tests -v` (use `-B` so no `__pycache__` or `*.pyc` is left in the tree).
- Never touch `~/.hermes` during tests; all automated tests run against disposable temporary directories.

## Workflow

- Issue first (labelled), then a reviewed plan in the hub (`plans/ouro-ai/AI-003-agent-profiles.md`).
- Work in a separate git worktree on `<type>/<issue>-<slug>`; never commit feature work on `main`.
- Checkpoint commits and pushes on the branch at every sub-step (`wip(<stream-id>): <what> (#<issue>)`).
- Merge into `main` only after review PASS and authorisation; `git pull --no-rebase` before pushing. Commit as `Fakhri Daniel Hammami <daniel@moins.tech>`.
- Website sync (`moinstech2026`, OuroHub E520): on Phase 5 merge to `main`, whenever a new feature merges in a commercial app or a new public or commercial app is added, open an issue in `Moins-Technologies-Inc/moinstech2026` (labels: `feature` + priority `P0`–`P3`, default `P2`) with the feature or project description, source issue/plan link, and proposed designs for the owner to pick in chat or on GitHub (feeding new pages or `/work`; standard privacy rules apply).

## Hooks

- Hub tier (submodule inside the hub): `git config core.hooksPath "$(git rev-parse --show-superproject-working-tree)/scripts/hooks"`
- Hub tier (standalone clone next to the hub): `git config core.hooksPath <hub checkout>/scripts/hooks`
- Hooks run `scripts/leakguard.py` and the hub gate (`scripts/check.sh`). Emergency escape: `OURO_GATE_SKIP='<reason>'` (logged); `--no-verify` is forbidden.

## Build host

- Light checks (file edits, Python stdlib unit tests, `validate-profiles.py`, grep) may run locally. Any heavy run (builds, containers, browsers, full suites) runs on **the workstation** per hub `AGENTS.md` section 4.

## Skills

- Required: [github](https://github.com/Moins-Technologies-Inc/OuroHub/tree/main/skills/github), [requesting-code-review](https://github.com/Moins-Technologies-Inc/OuroHub/tree/main/skills/requesting-code-review), [git-hooks-actions-gate](https://github.com/Moins-Technologies-Inc/OuroHub/tree/main/skills/git-hooks-actions-gate).
- When writing or modifying scripts: [test-driven-development](https://github.com/Moins-Technologies-Inc/OuroHub/tree/main/skills/test-driven-development).

## Never

- Privileged applies (`sudo`, `pkexec`, polkit), installs on the owner's machines, force-push, history rewrites, `--no-verify` or any hook bypass, weakening a test or check to get green, writing to `~/.hermes` in automated tests, wiring `security-reviewer` into `profile_routes`, or committing credentials or private paths.
