# Onboarding

Recipient setup for OuroHub's versioned Hermes subagent profiles (`tools/agent-profiles`).

Note: all seven profiles under `profiles/` are authored (`AI-003d` and `AI-003e`). Live verification (`AI-003b` Part 2) remains not run, and the assisted `Antigravity-Tools` local provider setup steps are completed in slice `AI-003g` after checking two `NOT VERIFIED` items noted below.

## Prerequisites

- Hermes Agent `>=0.22.5` (observed baseline: `v0.23.3+1038.g90f0dc6`).
- File-based Hermes config (do not set `HERMES_CONFIG_BACKEND=remote`; remote config mode refuses `hermes profile install`, read from docs, not run).
- `codebase-memory` MCP configured in the parent/orchestrator profile (routed children do not connect MCP servers declared only in a child's `mcp.json`, read from Hermes 0.23.3 source, not run). Keep `delegation.inherit_mcp_toolsets: true` in parent `config.yaml` for CLI mode.
- `OUROHUB_DIR` exported in the shell or local `.env` pointing to your `<hub checkout>` so routed profiles can expand `${OUROHUB_DIR}/skills` without committing absolute paths (observed at runtime in `AI-003b` Part 1, stub endpoint).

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

The six routed profiles use a three-tier Gemini 4 lineup on `Antigravity-Tools`:

- **Gemini 4 Neon (`gemini-4-neon`)**: complex engineering and debugging (`plan-author`, `builder`).
- **Gemini 4 Hydrogen (`gemini-4-hydrogen`)**: everyday coding and agents (`researcher`, `docs-writer`, `gate-runner`).
- **Gemini 4 Carbon (`gemini-4-carbon`)**: long-horizon and deep verification (`reviewer`).

`security-reviewer` has no model or provider keys and stays out of `profile_routes` in v1 (planned to link to a provider/model/authentication tag in `AI-004`).

- **Default `Antigravity-Tools` route (setup guide pending `AI-003g`):** `Antigravity-Tools` is a custom provider entry targeting an OpenAI-compatible loopback endpoint served by a local desktop application running as a user service (architecture checked by the orchestrator on the owner's machine; keyless distributed custom provider entry honoured against a loopback stub in `AI-003b` Part 1). The real endpoint, developer sign-in, and two `NOT VERIFIED` items remain open until slice `AI-003g`: (1) identifying the local desktop application's source, licence, and whether each developer's use fits its terms; and (2) confirming whether `Antigravity-Tools` depends on uncommitted local changes in an installed third-party provider plugin. Assisted setup steps will be added here in `AI-003g` only after those checks pass.
- **Deliberate local fallback (OQ-8, E216):** if you cannot use `Antigravity-Tools`, make a deliberate local edit in each installed profile's `config.yaml` (never a silent fallback) to switch `model.provider` and `model.default` to `claude-opus-5-5` or a model of your choice. Local `config.yaml` edits survive `hermes profile update` unless `--force-config` is passed (observed at runtime, spike `AI-003a`). Under E216, a developer-chosen fallback model also counts on `reviewer` (non-model edits to `reviewer`, such as rewriting `SOUL.md`, and `security-reviewer` remain excluded).

## Install steps from the hub checkout (plan section 1.6)

Run these steps once a signed release tag `vX.Y.Z` is available (all seven profiles are authored under `profiles/`; `v1.0.0` is cut in `AI-003g`):

1. **Choose `Antigravity-Tools` or deliberate local fallback** as described above (assisted `Antigravity-Tools` setup arrives in `AI-003g`).
2. **Pull, verify the signed tag, and install the six routed profiles (OQ-4 A):**

   ```sh
   git -C <hub checkout>/tools/agent-profiles pull --ff-only
   git -C <hub checkout>/tools/agent-profiles tag -v vX.Y.Z
   hermes profile install <hub checkout>/tools/agent-profiles/profiles/<type> -y
   ```

   Run `hermes profile install` for each of `plan-author`, `builder`, `reviewer`, `researcher`, `docs-writer`, and `gate-runner` (observed at runtime in spike `AI-003a`). Omit `security-reviewer` on other developers' machines (OQ-3 A) and never wire it into `profile_routes` (OQ-6 D); Track 2 reviews escalate to the owner and require CVP access on the reviewer's own account.

3. **Configure credentials per profile:** a profile under `~/.hermes/profiles/<name>` with zero rows for a provider borrows `~/.hermes/auth.json` read-only (read from Hermes 0.23.3 source, not run). For other keys (including a local `Antigravity-Tools` key), copy `.env.EXAMPLE` to `.env` or run:

   ```sh
   hermes -p <name> auth add <provider>
   ```

4. **Inspect or tune per-profile model and terminal policy (optional, or apply Step 1 fallback):** inspect `<profile>/config.yaml` or run `hermes -p <name> config get model` (`config get` not run in spike `AI-003a`; `config.yaml` update preservation observed at runtime in spike `AI-003a`).
5. **Review shipped `SOUL.md`, skills, and cron jobs:** inspect `SOUL.md` (owner's base persona text from `base/SOUL.base.md` plus role section), confirm `skills.external_dirs`, and check `hermes -p <name> cron list` (profiles ship zero cron jobs; any shipped job installs `[paused]`, observed at runtime in `AI-003b` Part 1, stub endpoint).
6. **Install and enable `advanced-delegation` in the orchestrator profile** (observed at runtime, spike `AI-003a`; plugin licence check still `NOT VERIFIED`):

   ```sh
   hermes plugins install advanced-delegation --enable
   ```

7. **Enable `profile_routes` and configure the allowlist in the orchestrator profile** (observed at runtime, spike `AI-003a`): merge [templates/parent-profile-routes.yaml](../../templates/parent-profile-routes.yaml) into the parent `config.yaml` (see [parent-routing.md](parent-routing.md)) or run `hermes delegation config`, then inspect with:

   ```sh
   hermes delegation config --show
   ```

   Do not include `security-reviewer` in the allowlist.
8. **Activate the new schema** (read from Hermes 0.23.3 source, not run): start a fresh session (`/new` or a new `hermes chat`) or apply live with `/delegation profile_routes --now` (one parent prompt-cache miss). Restart the gateway with `hermes gateway restart` if a gateway is running.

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
