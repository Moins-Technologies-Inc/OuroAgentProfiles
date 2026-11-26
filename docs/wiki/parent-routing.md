# Parent profile routing and shared skills

Guide for configuring the parent/orchestrator Hermes profile to route delegated tasks to OuroHub's six routed specialist profiles (plan `AI-003`, slice `AI-003f`).

## 1. Enable `advanced-delegation` in the parent profile

Install and enable the curated official plugin in whichever profile launches delegations (plugins install per profile under `<profile>/plugins/`):

```sh
hermes plugins install advanced-delegation --enable
```

- **Provenance:** plugin installation, enablement, and fail-closed refusal when disabled were **observed at runtime** in spike `AI-003a` (v1.2.0, `NousResearch/hermes-official-plugins`, `requires_hermes: ">=0.22.5"`, zero external Python dependencies).
- **Licence (validated):** **MIT License** (`NousResearch/hermes-official-plugins`, cleared for commercial internal use).

## 2. Apply `templates/parent-profile-routes.yaml`

Merge [templates/parent-profile-routes.yaml](../../templates/parent-profile-routes.yaml) into the parent/orchestrator profile's `config.yaml`, or configure the same values interactively with `hermes delegation config`, then verify with:

```sh
hermes delegation config --show
```

Key settings in `templates/parent-profile-routes.yaml`:

- `delegation.backend: profile_routes`: activates per-task routing by profile name (observed at runtime against a loopback stub in spike `AI-003a`; live unlisted-profile refusal observed in Gate 2, while live upstream model echo in `AI-003b` Part 2 was blocked by Anthropic 429 rate limits and deferred to dogfooding with `gemini`). When `advanced-delegation` is missing or disabled, Hermes fails closed with `0` wire calls rather than falling back to `default`.
- `delegation.inherit_mcp_toolsets: true`: lets routed children inherit the parent's `codebase-memory` MCP tools in single-profile CLI mode (read from Hermes 0.23.3 source, not run). Routed children do not connect MCP servers declared only in a child profile's `mcp.json`, so all profiles omit `mcp.json` and `codebase-memory` stays configured on the parent profile.
- `delegation.prefix_stagger_seconds: 0`: default off; may be raised locally (`0..60`) for prompt-cache warm-up on homogeneous same-profile batches (read from docs, not run).
- `delegation.backends.profile_routes.profiles`: explicit allowlist of the six routed profiles (`plan-author`, `builder`, `reviewer`, `researcher`, `docs-writer`, `gate-runner`). Their `config.yaml` files pin a three-tier Gemini 4 lineup on Google AI Studio (`provider: "gemini"`): `gemini-4-neon` (`plan-author`, `builder`), `gemini-4-hydrogen` (`researcher`, `docs-writer`, `gate-runner`), and `gemini-4-carbon` (`reviewer`). Missing or unlisted profiles are refused individually (`status: "error"`, `api_calls: 0`, `route.refused: true`) while valid siblings still run (observed at runtime in spike `AI-003a`, loopback stub; live unlisted-profile refusal observed in Gate 2).
- `delegation.max_concurrent_children`: intentionally omitted from the shared template because the shared slot cap is a local host setting.

## 3. Why `security-reviewer` stays out of `profile_routes` in v1

Under owner decisions **OQ-6 D** and **OQ-3 A** (plan section 5.2):

- On Hermes 0.23.3, a routed task's `route` block reports `backend`, `label`, `provider`, `model`, `reasoning_effort`, and `service_tier`, and does not establish the serving account or profile provenance (observed at runtime against a loopback stub in spike `AI-003a`; credential-borrowing and override bypass paths read from Hermes 0.23.3 source, not run).
- `security-reviewer` is authored under `profiles/security-reviewer/` as persona, skills, and result format only (**OQ-9 B**, zero model/provider/routing keys) and is omitted on other developers' machines (**OQ-3 A**).
- Never add `security-reviewer` to `delegation.backends.profile_routes.profiles` or to any default developer install list in v1. Track 2 adversarial reviews stay on today's procedure and escalate to the owner when the developer does not hold CVP access on their own account; linking `security-reviewer` to a provider/model/authentication tag is planned in `AI-004`.
- `scripts/validate-profiles.py` enforces this boundary statically and rejects any shipped YAML, JSON, shell, Python, or fenced Markdown manifest that places `security-reviewer` in `profile_routes` or a default install list.

## 4. Shared skills integration (OQ-5 A)

Every profile under `profiles/` declares:

```yaml
skills:
  external_dirs:
    - "${OUROHUB_DIR}/skills"
```

None of the seven profiles ships a `skills/` directory or copies skills from OuroHub.

1. Set `OUROHUB_DIR` to your `<hub checkout>` in the environment of the Hermes process or gateway daemon (never committed):

   ```sh
   export OUROHUB_DIR="<hub checkout>"
   ```

   **Live dogfooding caveat (`v1.0.0`):** Hermes expands `skills.external_dirs` via `os.path.expandvars()` against the worker process's `os.environ`, **not** a profile's local `.env`. Under a running local gateway daemon whose environment does not export `OUROHUB_DIR`, `${OUROHUB_DIR}/skills` stays unexpanded and `skills_list()` silently returns `0` skills even when `OUROHUB_DIR` is set in `.env` or an interactive shell. Either export `OUROHUB_DIR` in the gateway/login environment and run `hermes gateway restart`, or set the local absolute `<hub checkout>/skills` path in each installed profile's `config.yaml` (preserved by `hermes profile update` without `--force-config`).

2. Routed-child expansion of `${OUROHUB_DIR}/skills` and indexing into `<available_skills>` and `skills_list()` was **observed at runtime** (`AI-003b` Part 1, stub endpoint), satisfying OQ-5 A's condition.
3. **Do not rely on workspace `.agents/skills/` for routed profiles:** in `AI-003b` Part 1 (stub endpoint), a repo's `.agents/skills/` was not shown to reach routed children (test-setup caveat: trust was recorded on the child profile and child working directory was not pinned). Routed profiles therefore load shared hub skills exclusively through `skills.external_dirs`.
4. `skills.auto_load` is skipped for delegated children (read from Hermes 0.23.3 source, not run), so each profile's `SOUL.md` explicitly names the skills to load via `skill_view`.
5. `skills.external_dirs` is not a write-protection boundary against `skill_manage` (read from docs, not run), so every subagent `SOUL.md` forbids `skill_manage` mutations.

## 5. Activation and rollback

### Activation

`delegate_task`'s tool schema (including the `profile` allowlist enum) is pinned in the parent session's cached prompt prefix (read from Hermes 0.23.3 source and docs; live verification deferred to dogfooding with `gemini` after Anthropic 429 rate limits blocked Gate 2). After changing `delegation.backend` or the allowlist:

- Start a fresh session (`/new` or a new `hermes chat`) to pick up the updated schema without a mid-session cache miss, or
- Apply live inside the current session with `/delegation profile_routes --now` (incurs one parent prompt-cache miss; read from docs, deferred to dogfooding with `gemini`).
- Restart the gateway (`hermes gateway restart`) if a gateway is running.

### Rollback

- **CLI rollback (observed at runtime in `AI-003b` Part 1, stub endpoint, and covered by `scripts/test-disposable-routes.py`):**

  ```sh
  hermes config set delegation.backend default
  hermes config get delegation.backend
  ```

  This persists `default` on disk and works even if `advanced-delegation` is disabled.
- **In-chat rollback (read from docs, deferred to dogfooding with `gemini`):** run `/delegation default` (applies on `/new`) or `/delegation default --now` (applies on the next turn with one parent prompt-cache miss).
- Restart the gateway (`hermes gateway restart`) if a gateway is active.
