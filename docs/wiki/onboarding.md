# Onboarding

Recipient setup for OuroHub's versioned Hermes subagent profiles (`tools/agent-profiles`, release `v1.0.0`).

All seven profiles under `profiles/` are authored (`AI-003d`, `AI-003e`) and the six routed profiles ship with Google AI Studio (`provider: "gemini"`) as the default provider (`AI-003g`). In `AI-003b` Part 2 (Gate 2), live unlisted-profile refusal was observed while live upstream model echo was blocked by Anthropic 429 rate limits and deferred to dogfooding with `gemini`.

## Prerequisites

- Hermes Agent `>=0.22.5` (observed baseline: `v0.23.3+1038.g90f0dc6`).
- File-based Hermes config (do not set `HERMES_CONFIG_BACKEND=remote`; remote config mode refuses `hermes profile install`, read from docs, not run).
- `codebase-memory` MCP configured in the parent/orchestrator profile (routed children do not connect MCP servers declared only in a child's `mcp.json`, read from Hermes 0.23.3 source, not run). Keep `delegation.inherit_mcp_toolsets: true` in parent `config.yaml` for CLI mode.
- `OUROHUB_DIR` exported in the Hermes process or gateway daemon's environment pointing to your `<hub checkout>` so routed profiles can expand `${OUROHUB_DIR}/skills` without committing absolute paths (observed at runtime in `AI-003b` Part 1, stub endpoint). Note (observed during `v1.0.0` live dogfooding): Hermes expands `skills.external_dirs` via `os.path.expandvars()` against the Hermes worker process's `os.environ`, not a profile's local `.env`. If you run a local gateway daemon without `OUROHUB_DIR` in the daemon's environment, either export `OUROHUB_DIR` in the daemon/login environment and restart the gateway, or replace `${OUROHUB_DIR}/skills` with the local absolute path in each installed profile's `config.yaml` (preserved across `hermes profile update` without `--force-config`).

## Shared skills folder (OQ-5 A)

Each routed profile's `config.yaml` points directly at the hub checkout's skills directory with zero copied skills:

```yaml
skills:
  external_dirs:
    - "${OUROHUB_DIR}/skills"
```

- Routed-child expansion and indexing of `${OUROHUB_DIR}/skills` was observed at runtime (`AI-003b` Part 1, stub endpoint), meeting OQ-5 A's condition.
- `skills.auto_load` is skipped for delegated children (read from Hermes 0.23.3 source, not run), so each profile's `SOUL.md` names the skills to load with `skill_view`.
- Workspace `.agents/skills/` was not shown to reach routed children in `AI-003b` Part 1 (test-setup caveat); routed profiles do not rely on it.
- `skills.external_dirs` is not a write-protection boundary against `skill_manage` (read from docs, not run); every subagent `SOUL.md` forbids `skill_manage` mutations.

## Provider setup and deliberate local fallback (OQ-8)

The six routed profiles use a three-tier Gemini 4 lineup on Google AI Studio (canonical Hermes 0.23.3 provider ID `gemini`, `hermes_cli/auth.py:185`):

- **Gemini 4 Neon (`gemini-4-neon`)**: complex engineering and debugging (`plan-author`, `builder`; paid Google AI Studio API tier).
- **Gemini 4 Hydrogen (`gemini-4-hydrogen`)**: everyday coding and agents (`researcher`, `docs-writer`, `gate-runner`; free or paid Google AI Studio API tier).
- **Gemini 4 Carbon (`gemini-4-carbon`)**: long-horizon and deep verification (`reviewer`; paid Google AI Studio API tier).

`security-reviewer` has no model or provider keys and stays out of `profile_routes` in v1 (planned to link to a provider/model/authentication tag in `AI-004`).

- **Default Google AI Studio (`gemini`) route:** create a Google AI Studio API key (paid API tier for `gemini-4-neon` and `gemini-4-carbon`; free or paid tier for `gemini-4-hydrogen`). Supply the key as `GEMINI_API_KEY` or `GOOGLE_API_KEY` via `hermes auth add gemini` (stored in `~/.hermes/auth.json` and borrowed read-only by profiles with no provider rows of their own, read from Hermes 0.23.3 source, not run), via per-profile `hermes -p <name> auth add gemini`, or in a profile's local `.env`.
- **Deliberate local fallback and provider overrides (OQ-8, E216):** if you do not use Google AI Studio or prefer another backend, make a deliberate local edit in each installed profile's `config.yaml` (never a silent fallback) to override `model.provider` (for example, a local OpenAI-compatible provider or another configured Hermes provider) and `model.default` (such as `claude-opus-5-5` or any developer-chosen model). Local `config.yaml` edits survive `hermes profile update` unless `--force-config` is passed (observed at runtime, spike `AI-003a`). Under E216, a developer-chosen fallback model also counts on `reviewer` (non-model edits to `reviewer`, such as rewriting `SOUL.md`, and `security-reviewer` remain excluded).

## Install steps from the hub checkout (plan section 1.6)

Run these steps against a signed release tag `vX.Y.Z` (starting at `v1.0.0`):

1. **Prepare Google AI Studio (`gemini`) credentials or choose a deliberate local override** as described above (`GEMINI_API_KEY` or `GOOGLE_API_KEY`; paid API tier for `gemini-4-neon` and `gemini-4-carbon`, free or paid tier for `gemini-4-hydrogen`).
2. **Pull, verify the signed tag, and install the six routed profiles (OQ-4 A):**

   ```sh
   git -C <hub checkout>/tools/agent-profiles pull --ff-only
   git -C <hub checkout>/tools/agent-profiles tag -v vX.Y.Z
   hermes profile install <hub checkout>/tools/agent-profiles/profiles/<type> -y
   ```

   Run `hermes profile install` for each of `plan-author`, `builder`, `reviewer`, `researcher`, `docs-writer`, and `gate-runner` (observed at runtime in spike `AI-003a`). Omit `security-reviewer` on other developers' machines (OQ-3 A) and never wire it into `profile_routes` (OQ-6 D); Track 2 reviews escalate to the owner and require CVP access on the reviewer's own account.

3. **Configure credentials per profile:** a profile under `~/.hermes/profiles/<name>` with zero rows for a provider borrows `~/.hermes/auth.json` read-only (read from Hermes 0.23.3 source, not run). Configure Google AI Studio once with `hermes auth add gemini`, or configure per profile via `.env` (`GEMINI_API_KEY` or `GOOGLE_API_KEY`) or:

   ```sh
   hermes -p <name> auth add gemini
   ```

   If you override `model.provider` locally in Step 4, substitute that provider ID for `gemini`.

4. **Inspect or tune per-profile model and terminal policy (optional, or apply Step 1 fallback):** inspect `<profile>/config.yaml` or run `hermes -p <name> config get model` (`config get` not run in spike `AI-003a`; `config.yaml` update preservation observed at runtime in spike `AI-003a`).
5. **Review shipped `SOUL.md`, skills, and cron jobs:** inspect `SOUL.md` (owner's base persona text from `base/SOUL.base.md` plus role section), confirm `skills.external_dirs`, and check `hermes -p <name> cron list` (profiles ship zero cron jobs; any shipped job installs `[paused]`, observed at runtime in `AI-003b` Part 1, stub endpoint).
6. **Install and enable `advanced-delegation` in the orchestrator profile** (observed at runtime, spike `AI-003a`; **MIT License** validated in `NousResearch/hermes-official-plugins`, cleared for commercial internal use):

   ```sh
   hermes plugins install advanced-delegation --enable
   ```

7. **Enable `profile_routes` and configure the allowlist in the orchestrator profile** (observed at runtime, spike `AI-003a`): merge [templates/parent-profile-routes.yaml](../../templates/parent-profile-routes.yaml) into the parent `config.yaml` (see [parent-routing.md](parent-routing.md)) or run `hermes delegation config`, then inspect with:

   ```sh
   hermes delegation config --show
   ```

   Do not include `security-reviewer` in the allowlist.
8. **Activate the new schema** (read from Hermes 0.23.3 source, deferred to dogfooding with `gemini` after Anthropic 429 rate limits blocked Gate 2): start a fresh session (`/new` or a new `hermes chat`) or apply live with `/delegation profile_routes --now` (one parent prompt-cache miss). Restart the gateway with `hermes gateway restart` if a gateway is running.

## Local overrides and updates

- Machine-specific values belong only in `<profile_dir>/local/`, `.env`, or `auth.json`. Runtime SHA-256 checks in spike `AI-003a` observed that `hermes profile update` preserves `local/`, `memories/`, and `.env` (with and without `--force-config`); `sessions/` and `auth.json` are in Hermes's hard-exclusion list (read from Hermes 0.23.3 source, not run).
- To update installed profiles:

  ```sh
  git -C <hub checkout>/tools/agent-profiles pull --ff-only
  git -C <hub checkout>/tools/agent-profiles tag -v vX.Y.Z
  hermes profile update <type> -y
  ```

  Inspect versions with `hermes profile info <type>` and `hermes profile list`.
- To roll back routing: run `/delegation default` (or `/delegation default --now`; not run live), or run `hermes config set delegation.backend default` (observed at runtime in `AI-003b` Part 1, stub endpoint) and restart the gateway if active.
