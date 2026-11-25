# OuroAgentProfiles

Private, hub-only repository holding versioned Hermes Agent subagent profile distributions for OuroHub's multi-agent workflow (plan `AI-003`). Mounted in OuroHub as a git submodule at `tools/agent-profiles` (OQ-1 A, OQ-4 A).

See [AGENTS.md](AGENTS.md) for binding repository rules, [docs/wiki/README.md](docs/wiki/README.md) for onboarding, parent routing, releasing, and troubleshooting, and [docs/wiki/parent-routing.md](docs/wiki/parent-routing.md) for configuring `profile_routes` and shared skills.

## Status of the seven profile types

All seven profiles under `profiles/` are authored (`AI-003d` and `AI-003e`), alongside `base/SOUL.base.md`, `templates/parent-profile-routes.yaml`, wiki documentation, the static validator, and the disposable-home route test harness (`AI-003c`, `AI-003f`). Live verification (`AI-003b` Part 2), `Antigravity-Tools` setup verification, full feature-cycle dogfooding, and signed release `v1.0.0` remain pending (`AI-003g`):

| Profile | Role | Tier / model (`Antigravity-Tools`) | Routing status | Slice / status |
|---|---|---|---|---|
| `plan-author` | Feature plans, stubs, and owner decision briefs | Gemini 4 Neon (`gemini-4-neon`, complex engineering & debugging) | Routed (`profile_routes`) | Authored (`AI-003e`) |
| `builder` | Scoped implementation and fix rounds under TDD | Gemini 4 Neon (`gemini-4-neon`, complex engineering & debugging) | Routed (`profile_routes`) | Authored (`AI-003e`) |
| `reviewer` | Independent standards and correctness review (Track 1) | Gemini 4 Carbon (`gemini-4-carbon`, long-horizon & deep verification) | Routed (`profile_routes`) | Authored (`AI-003d`) |
| `security-reviewer` | Adversarial second-track review (Track 2) | None (persona/skills/format only, OQ-9 B) | Out of `profile_routes` in v1 (OQ-6 D; tag-based provider/model/authentication binding planned in `AI-004`); omitted on other developers' machines (OQ-3 A) | Authored (`AI-003d`) |
| `researcher` | Read-only inventory, mapping, and disposable spikes | Gemini 4 Hydrogen (`gemini-4-hydrogen`, everyday coding & agents) | Routed (`profile_routes`) | Authored (`AI-003d`) |
| `docs-writer` | User docs, wiki pages, and READMEs from observed evidence | Gemini 4 Hydrogen (`gemini-4-hydrogen`, everyday coding & agents) | Routed (`profile_routes`) | Authored (`AI-003e`) |
| `gate-runner` | Build-host gates, test suites, mutants, and evidence manifests | Gemini 4 Hydrogen (`gemini-4-hydrogen`, everyday coding & agents) | Routed (`profile_routes`) | Authored (`AI-003e`) |

The six routed profiles use a three-tier Gemini 4 lineup on `Antigravity-Tools`: `gemini-4-neon` for complex engineering and debugging (`plan-author`, `builder`), `gemini-4-hydrogen` for everyday coding and agents (`researcher`, `docs-writer`, `gate-runner`), and `gemini-4-carbon` for long-horizon and deep verification (`reviewer`). `security-reviewer` keeps zero model/provider keys and stays out of `profile_routes` in v1 (planned to link to a provider/model/authentication tag in `AI-004`). Developers who cannot use `Antigravity-Tools` can apply a deliberate local `config.yaml` fallback to `claude-opus-5-5` or a model of their choice (OQ-8; also counts on `reviewer` under E216).

## Layout

```text
tools/agent-profiles/                 # OuroAgentProfiles submodule in OuroHub
├── .gitignore                        # Excludes credentials, runtime state, local/, bytecode
├── AGENTS.md                         # Repo rules linking back to OuroHub AGENTS.md
├── README.md                         # Overview, quickstart, verification status
├── base/
│   └── SOUL.base.md                  # Single shared source for the owner's base persona text
├── docs/wiki/                        # Onboarding, parent routing, release, and troubleshooting guides
├── templates/
│   └── parent-profile-routes.yaml    # Parent delegation.backend: profile_routes allowlist (six routed profiles)
├── scripts/
│   ├── validate-profiles.py          # Stdlib static validator (YAML, prefix, caps, privacy, symlinks)
│   └── test-disposable-routes.py     # Disposable-home loopback-stub route/refusal/rollback test
├── tests/                            # Stdlib unit tests for scripts and profile integration
└── profiles/                         # Seven authored profiles (six routed plus persona-only Track 2)
```

## Quickstart: install and update from a local checkout (OQ-4 A)

All seven profiles are authored under `profiles/`; these commands apply once a signed tag `vX.Y.Z` is cut (`AI-003g`). Hermes does not install subfolders directly from a multi-profile git URL and does not run `git pull` on local directory updates (observed at runtime in spike `AI-003a`), so installs and updates run from the local hub submodule path.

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

   Omit `security-reviewer` on other developers' machines (OQ-3 A), and do not wire it into `profile_routes` (OQ-6 D). Full setup steps (including credentials, `advanced-delegation`, `profile_routes`, and provider setup/fallback) are in [docs/wiki/onboarding.md](docs/wiki/onboarding.md); parent routing setup and [templates/parent-profile-routes.yaml](templates/parent-profile-routes.yaml) are documented in [docs/wiki/parent-routing.md](docs/wiki/parent-routing.md).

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
| Seven authored profiles, `templates/parent-profile-routes.yaml`, and static/unit checks | Authored and statically verified (`AI-003d`, `AI-003e`, `AI-003f`) | All seven profiles pass `scripts/validate-profiles.py` and stdlib unit tests; full feature-cycle dogfooding and signed `v1.0.0` remain pending (`AI-003g`). |

## Running repository checks

```sh
python3 -B -m unittest discover -s tests -v
python3 -B scripts/validate-profiles.py
```
