# OuroAgentProfiles

Private, hub-only repository holding versioned Hermes Agent subagent profile distributions for OuroHub's multi-agent workflow (plan `AI-003`). Mounted in OuroHub as a git submodule at `tools/agent-profiles` (OQ-1 A, OQ-4 A).

See [AGENTS.md](AGENTS.md) for binding repository rules and [docs/wiki/README.md](docs/wiki/README.md) for onboarding, releasing, and troubleshooting.

## Status of the seven profile types

**No profile is authored yet.** This slice (`AI-003c`) delivers the repository skeleton, `base/SOUL.base.md`, wiki documentation, static validator, and disposable-home route test harness. The seven profiles arrive in later slices (`AI-003d` and `AI-003e`):

| Profile | Role | Tier (OQ-2 B) | Routing status | Planned slice |
|---|---|---|---|---|
| `plan-author` | Feature plans, stubs, and owner decision briefs | Stronger | Routed (`profile_routes`) | `AI-003e` (not yet authored) |
| `builder` | Scoped implementation and fix rounds under TDD | Stronger | Routed (`profile_routes`) | `AI-003e` (not yet authored) |
| `reviewer` | Independent standards and correctness review (Track 1) | Stronger | Routed (`profile_routes`) | `AI-003d` (not yet authored) |
| `security-reviewer` | Adversarial second-track review (Track 2) | None (persona/skills/format only, OQ-9 B) | **Never** wired into `profile_routes` (OQ-6 D); omitted on other developers' machines (OQ-3 A) | `AI-003d` (not yet authored) |
| `researcher` | Read-only inventory, mapping, and disposable spikes | Cheaper | Routed (`profile_routes`) | `AI-003d` (not yet authored) |
| `docs-writer` | User docs, wiki pages, and READMEs from observed evidence | Cheaper | Routed (`profile_routes`) | `AI-003e` (not yet authored) |
| `gate-runner` | Build-host gates, test suites, mutants, and evidence manifests | Cheaper | Routed (`profile_routes`) | `AI-003e` (not yet authored) |

Both routed tiers currently pin `Antigravity-Tools/gemini-4-neon-high` (OQ-2 B), with a deliberate local `config.yaml` fallback to `claude-opus-5-5` or a model of the developer's choice (OQ-8; also counts on `reviewer` under E216).

## Layout

```text
tools/agent-profiles/                 # OuroAgentProfiles submodule in OuroHub
├── .gitignore                        # Excludes credentials, runtime state, local/, bytecode
├── AGENTS.md                         # Repo rules linking back to OuroHub AGENTS.md
├── README.md                         # Overview, quickstart, verification status
├── base/
│   └── SOUL.base.md                  # Single shared source for the owner's base persona text
├── docs/wiki/                        # Onboarding, release, and troubleshooting guides
├── scripts/
│   ├── validate-profiles.py          # Stdlib static validator (YAML, prefix, caps, privacy, symlinks)
│   └── test-disposable-routes.py     # Disposable-home loopback-stub route/refusal/rollback test
├── tests/                            # Stdlib unit tests for scripts
└── profiles/                         # Not yet populated (arrives in slices AI-003d and AI-003e)
```

## Quickstart: install and update from a local checkout (OQ-4 A)

These commands apply once profiles are authored (`AI-003d` and `AI-003e`) and a signed tag `vX.Y.Z` is cut. Hermes does not install subfolders directly from a multi-profile git URL and does not run `git pull` on local directory updates (observed at runtime in spike `AI-003a`), so installs and updates run from the local hub submodule path.

### Install (six routed profiles)

1. Pull the submodule and verify the signed release tag:

   ```sh
   git -C <hub checkout>/tools/agent-profiles pull --ff-only
   git -C <hub checkout>/tools/agent-profiles tag -v vX.Y.Z
   ```

2. Install each of the six routed profiles (`plan-author`, `builder`, `reviewer`, `researcher`, `docs-writer`, `gate-runner`):

   ```sh
   hermes profile install <hub checkout>/tools/agent-profiles/profiles/<type> -y
   ```

   Omit `security-reviewer` on other developers' machines (OQ-3 A), and do not wire it into `profile_routes` (OQ-6 D). Full setup steps (including credentials, `advanced-delegation`, `profile_routes`, and provider setup/fallback) are in [docs/wiki/onboarding.md](docs/wiki/onboarding.md).

### Update

1. Pull the latest submodule commits:

   ```sh
   git -C <hub checkout>/tools/agent-profiles pull --ff-only
   ```

   (Or run `git submodule update --remote tools/agent-profiles` from `<hub checkout>`.)

2. Verify the signed release tag:

   ```sh
   git -C <hub checkout>/tools/agent-profiles tag -v vX.Y.Z
   ```

3. Update each installed profile:

   ```sh
   hermes profile update <type> -y
   ```

   Pass `--force-config` only when release notes announce an intentional `config.yaml` change; `--force-config` overwrites deliberate local fallback model overrides. Inspect installed versions with `hermes profile info <type>` and `hermes profile list`.

## Verification status (plan section 8.5)

| Area | Status | Notes |
|---|---|---|
| `advanced-delegation` v1.2.0 install and enable (`hermes plugins install advanced-delegation --enable`) | Observed at runtime (spike `AI-003a`) | Tested in disposable home; plugin licence check remains `NOT VERIFIED` (`AI-003b` Part 1 manual check). |
| `profile_routes` allowlist routing, missing/unlisted refusal, and fail-closed on disabled plugin | Observed at runtime (spike `AI-003a`, loopback stub) | Live upstream LLM call via `profile_routes` is not run (`AI-003b` Part 2 pending). |
| Local subfolder `hermes profile install` / `update` preserving `local/`, `memories/`, `.env`, and default `config.yaml` | Observed at runtime (spike `AI-003a`) | `sessions/` and `auth.json` hard exclusions read from Hermes 0.23.3 source, not run. |
| `skills.external_dirs: ["${OUROHUB_DIR}/skills"]` expansion and indexing in routed child | Observed at runtime (`AI-003b` Part 1, stub endpoint) | OQ-5 A condition met; workspace `.agents/skills/` was not shown to reach routed children (test-setup caveat). |
| Keyless custom provider entry in distributed `config.yaml` | Observed at runtime (`AI-003b` Part 1, stub endpoint) | Real `Antigravity-Tools` endpoint, developer sign-in, local desktop app source/licence/terms, and local plugin-change dependency are `NOT VERIFIED` (`AI-003g`). |
| CLI rollback (`hermes config set delegation.backend default` / `config get`) | Observed at runtime (`AI-003b` Part 1, stub endpoint) | Interactive `/delegation profile_routes --now`, `/delegation default`, and gateway restart are not run (`AI-003b` Part 2 pending). |
| `hermes skills trust` recording and paused cron install (`[paused]`) | Observed at runtime (`AI-003b` Part 1, stub endpoint) | Shipped profiles include zero cron jobs. |
| Child `agent.disabled_toolsets` narrowing inherited tools | Observed FAIL (`AI-003b` Part 1, stub endpoint) | Routed child still received `terminal`; read-only is not enforced by profile config and `agent.disabled_toolsets` is omitted. |
| `<profile>/SOUL.md` loading in routed child; child `mcp.json` ignored; `skills.auto_load` skipped; symlink rejection | Read from Hermes 0.23.3 source, not run | Live `<profile>/SOUL.md` pickup and sentinel echo are not run (`AI-003b` Part 2 pending). |
| Seven authored profiles and full feature-cycle dogfooding | Not yet implemented | Profiles arrive in `AI-003d` and `AI-003e`; dogfooding and `v1.0.0` in `AI-003g`. |

## Running repository checks

```sh
python3 -B -m unittest discover -s tests -v
python3 -B scripts/validate-profiles.py
```
