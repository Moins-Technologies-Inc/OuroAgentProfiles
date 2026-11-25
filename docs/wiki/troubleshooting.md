# Troubleshooting

Documented failure modes for OuroHub Hermes agent profiles (plan `AI-003`, sections 5.1, 5.2, and 8.5). Every entry states its provenance tier.

## `advanced-delegation` plugin missing or disabled

- **Provenance:** observed at runtime (spike `AI-003a`, loopback stub); gateway restart notice observed on `plugins disable`.
- **Symptom:** Hermes fails closed before dispatching any child (`0` wire calls) with an error naming `profile_routes`, `hermes plugins list`, and `hermes config set delegation.backend default`. It never falls back to `default` silently.
- **Fix:** install and enable the plugin in the orchestrator profile (`hermes plugins install advanced-delegation --enable`), verify with `hermes plugins list`, and restart the gateway (`hermes gateway restart`) if active. To roll back instead, run `hermes config set delegation.backend default` (observed at runtime, `AI-003b` Part 1, stub endpoint).

## Listed profile missing or unlisted profile requested

- **Provenance:** observed at runtime (spike `AI-003a`, loopback stub).
- **Symptom:** the individual task is refused (`status: "error"`, `api_calls: 0`, `route.refused: true`) while valid sibling tasks continue.
- **Fix:** inspect the installed profiles (`hermes profile list`) and the allowlist (`hermes delegation config --show`), then install the missing routed profile from `<hub checkout>/tools/agent-profiles/profiles/<type>` or correct the profile name in the brief.

## Track 2 (`security-reviewer`) routed through `profile_routes`

- **Provenance:** `route` fields observed at runtime (spike `AI-003a`, loopback stub); credential/override bypass paths read from Hermes 0.23.3 source, not run (plan section 5.2).
- **Symptom:** `security-reviewer` appears in `profile_routes` or a Track 2 task is dispatched via `profile_routes`.
- **Fix:** remove `security-reviewer` from `delegation.backends.profile_routes.profiles`. On Hermes 0.23.3, `route` metadata does not establish the serving account or profile provenance. Under OQ-6 D, `security-reviewer` stays out of `profile_routes`, Track 2 keeps today's procedure, and on other developers' machines `security-reviewer` is omitted and Track 2 escalates to the owner (OQ-3 A; requires CVP access on the reviewer's own account).

## `Antigravity-Tools` provider not configured or loopback endpoint unreachable

- **Provenance:** keyless distributed custom provider entry honoured against a loopback stub observed at runtime (`AI-003b` Part 1, stub endpoint); real unreachable-endpoint failure is **not run**; provider architecture checked by the orchestrator on the owner's machine.
- **Symptom:** routed child fails at provider lookup or loopback HTTP connect before the model call.
- **Fix:** start and sign into the local desktop user service once slice `AI-003g` settles the setup guide, or make a deliberate local `config.yaml` edit in each installed profile to use `claude-opus-5-5` or a model of your choice (OQ-8; never a silent fallback; counts on `reviewer` under E216).

## Read-only subagent modifies repository files

- **Provenance:** child `agent.disabled_toolsets: [terminal]` observed FAIL at runtime (`AI-003b` Part 1, stub endpoint: routed child still received `terminal`); lack of per-task `toolsets` parameter read from docs, not run.
- **Symptom:** a read-only role (`reviewer`, `researcher`, or `security-reviewer`) edits tracked or untracked files in the repository.
- **Fix:** profiles do not enforce filesystem sandboxing or tool narrowing. Reject the task result, revert unauthorized edits after checking `git status` and `git diff`, and enforce read-only boundaries through `SOUL.md`, the delegation brief, child `terminal` policy, and post-task orchestrator diff checks.

## Subagent write to `SOUL.md` refused

- **Provenance:** observed at runtime (spike `AI-003a`).
- **Symptom:** `write_file` returns `BLOCKED: write to protected agent-instruction file(s) (SOUL.md)`.
- **Fix:** never bypass or retry via another tool. Write the draft to `SOUL.proposal.md`, and have the orchestrator apply the reviewed proposal to `SOUL.md` in the main chat with the owner's approval at the prompt (OQ-7 A).

## Session schema mismatch after editing `delegation.backend`

- **Provenance:** read from Hermes 0.23.3 source and docs, not run (`AI-003b` Part 2 pending for live `/delegation ... --now`).
- **Symptom:** parent session rejects the `profile` parameter after `delegation.backend` was changed mid-session because the session's pinned tool schema has not been rebuilt.
- **Fix:** start a fresh session (`/new`) or apply live with `/delegation profile_routes --now` (one parent prompt-cache miss). Restart the gateway (`hermes gateway restart`) if active.

## Symlink inside distribution or target `skills/`

- **Provenance:** read from Hermes 0.23.3 source and docs, not run.
- **Symptom:** `hermes profile install` or `hermes profile update` refuses before writing any file.
- **Fix:** replace symlinks with real files or directories. Run `python3 -B scripts/validate-profiles.py` to detect any symlink in the repository tree outside `.git`.

## Subfolder git URL passed to `hermes profile install`

- **Provenance:** observed at runtime (spike `AI-003a`); source confirmation read from Hermes 0.23.3 source, not run.
- **Symptom:** `hermes profile install` exits 1 reporting no root `distribution.yaml` when passed a monorepo git URL or `#subdir` fragment.
- **Fix:** install from the local submodule path `<hub checkout>/tools/agent-profiles/profiles/<type>` (OQ-4 A).

## Secret or local state staged in git

- **Provenance:** hub pre-commit hook (`scripts/leakguard.py check --staged`); Hermes hard exclusions apply only at install/update time (read from Hermes 0.23.3 source, not run).
- **Symptom:** commit is blocked by `leakguard.py` naming `file:line` and rule.
- **Fix:** unstage the offending file, ensure the path is ignored in `.gitignore`, and never use `--no-verify`.

## Remote config mode enabled

- **Provenance:** read from docs, not run.
- **Symptom:** `hermes profile install` refuses when `HERMES_CONFIG_BACKEND=remote` is set.
- **Fix:** disable remote config mode on local developer machines and use file-based Hermes configuration.
