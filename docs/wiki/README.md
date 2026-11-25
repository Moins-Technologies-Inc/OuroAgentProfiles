# OuroAgentProfiles wiki

Living documentation for the `OuroAgentProfiles` repository (`tools/agent-profiles` inside OuroHub).

Note: all seven profile distributions under `profiles/` are authored (`AI-003d` and `AI-003e`), and parent routing and shared skills setup are documented in [parent-routing.md](parent-routing.md) (`AI-003f`). Live verification (`AI-003b` Part 2) remains not run, and the assisted `Antigravity-Tools` provider setup guide is completed in slice `AI-003g` after its `NOT VERIFIED` items are checked.

## Pages

- [onboarding.md](onboarding.md): prerequisites, installing from the hub checkout, shared skills configuration (OQ-5 A), provider setup and deliberate local fallback (OQ-8), and local overrides.
- [parent-routing.md](parent-routing.md): parent/orchestrator `advanced-delegation` setup, `templates/parent-profile-routes.yaml` allowlist, shared skills (`OUROHUB_DIR`, OQ-5 A), activation, and rollback.
- [authoring.md](authoring.md): strict YAML subset grammar, quoting rules, and a valid profile config example.
- [release.md](release.md): semantic versions, signed tags, synchronizing `distribution.yaml`, persona proposals (OQ-7 A), and pre-release checks.
- [troubleshooting.md](troubleshooting.md): documented failure modes with explicit provenance (observed at runtime, read from Hermes 0.23.3 source/docs, or not run).
- [route-test.md](route-test.md): disposable-home integration route test (`scripts/test-disposable-routes.py`), isolation invariants, and safety prerequisites.
