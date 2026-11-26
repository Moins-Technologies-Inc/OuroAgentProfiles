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

## `gemini` (Google AI Studio) API key missing, quota/tier rejected, or local override unreachable

- **Provenance:** canonical Hermes 0.23.3 provider ID `gemini` (`GOOGLE_API_KEY` / `GEMINI_API_KEY`) read from `hermes_cli/auth.py:185`; local `config.yaml` override preservation across `hermes profile update` observed at runtime (spike `AI-003a`); live Google AI Studio auth/quota responses deferred to dogfooding with `gemini` (Gate 2 live upstream echo was blocked by Anthropic 429 rate limits).
- **Symptom:** routed child fails credential lookup (`GEMINI_API_KEY` or `GOOGLE_API_KEY` missing), receives an API tier/quota or HTTP 429 error (for example, calling `gemini-4-neon` or `gemini-4-carbon` with a free-tier-only key), or fails to connect to a locally configured provider override.
- **Fix:**
  - For the shipped default (`provider: "gemini"`): configure `GEMINI_API_KEY` or `GOOGLE_API_KEY` with `hermes auth add gemini` (shared via `~/.hermes/auth.json`), `hermes -p <name> auth add gemini`, or the profile's local `.env`. Ensure the key is on a paid Google AI Studio API tier for `gemini-4-neon` (`plan-author`, `builder`) and `gemini-4-carbon` (`reviewer`); `gemini-4-hydrogen` (`researcher`, `docs-writer`, `gate-runner`) works on free or paid tiers.
  - For a deliberate local fallback or provider override (OQ-8, E216): edit `model.provider` and `model.default` in each installed profile's `config.yaml` (for example, `claude-opus-5-5`, another configured Hermes provider, or a local OpenAI-compatible provider), verify credentials or reachability for that provider, and never rely on a silent fallback. Local `config.yaml` edits survive `hermes profile update` unless `--force-config` is passed, and developer-chosen fallback models also count on `reviewer` under E216.

## Read-only subagent modifies repository files

- **Provenance:** child `agent.disabled_toolsets: [terminal]` observed FAIL at runtime (`AI-003b` Part 1, stub endpoint: routed child still received `terminal`); lack of per-task `toolsets` parameter read from docs, not run.
- **Symptom:** a read-only role (`reviewer`, `researcher`, or `security-reviewer`) edits tracked or untracked files in the repository.
- **Fix:** profiles do not enforce filesystem sandboxing or tool narrowing. Reject the task result, revert unauthorized edits after checking `git status` and `git diff`, and enforce read-only boundaries through `SOUL.md`, the delegation brief, child `terminal` policy, and post-task orchestrator diff checks.

## Subagent write to `SOUL.md` refused

- **Provenance:** observed at runtime (spike `AI-003a`).
- **Symptom:** `write_file` returns `BLOCKED: write to protected agent-instruction file(s) (SOUL.md)`.
- **Fix:** never bypass or retry via another tool. Write the draft to `SOUL.proposal.md`, and have the orchestrator apply the reviewed proposal to `SOUL.md` in the main chat with the owner's approval at the prompt (OQ-7 A).

## Session schema mismatch after editing `delegation.backend`

- **Provenance:** read from Hermes 0.23.3 source and docs; live `/delegation ... --now` verification deferred to dogfooding with `gemini` (`AI-003b` Part 2 live upstream echo was blocked by Anthropic 429 rate limits during Gate 2, while live unlisted-profile refusal was observed).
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

## `skills_list()` returns 0 skills in routed children (`${OUROHUB_DIR}/skills` unexpanded)

- **Provenance:** observed at runtime during `v1.0.0` owner-machine live dogfooding across all six routed profiles; confirmed in Hermes `agent/skill_utils.py` (`os.path.expandvars()`).
- **Symptom:** `hermes -p <type> skills list` shows the hub skills in a shell with `OUROHUB_DIR` exported, yet routed children report `0` skills (`skills_list()` returns `[]`).
- **Fix:** Hermes expands `skills.external_dirs` against the Hermes worker process's `os.environ`, not a profile's local `.env`. Export `OUROHUB_DIR` in the login/systemd environment of the Hermes gateway daemon and run `hermes gateway restart`, or replace `${OUROHUB_DIR}/skills` with the local absolute `<hub checkout>/skills` path in each installed profile's `config.yaml` (preserved across `hermes profile update` unless `--force-config` is passed).

## Remote config mode enabled

- **Provenance:** read from docs, not run.
- **Symptom:** `hermes profile install` refuses when `HERMES_CONFIG_BACKEND=remote` is set.
- **Fix:** disable remote config mode on local developer machines and use file-based Hermes configuration.
