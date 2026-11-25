# OuroAgentProfiles wiki

Living documentation for the `OuroAgentProfiles` repository (`tools/agent-profiles` inside OuroHub).

All seven profile distributions under `profiles/` are authored (`AI-003d`, `AI-003e`), ship with Google AI Studio (`gemini`) as the default provider and finalized `v1.0.0` guides (`AI-003g`), and document parent routing and shared skills setup in [parent-routing.md](parent-routing.md) (`AI-003f`). In `AI-003b` Part 2 (Gate 2), live unlisted-profile refusal was observed while live upstream model echo was blocked by Anthropic 429 rate limits and deferred to dogfooding with `gemini`.

## Pages

- [onboarding.md](onboarding.md): prerequisites, installing from the hub checkout, shared skills configuration (OQ-5 A), provider setup and deliberate local fallback (OQ-8), and local overrides.
- [parent-routing.md](parent-routing.md): parent/orchestrator `advanced-delegation` setup, `templates/parent-profile-routes.yaml` allowlist, shared skills (`OUROHUB_DIR`, OQ-5 A), activation, and rollback.
- [authoring.md](authoring.md): strict YAML subset grammar, quoting rules, and a valid profile config example.
- [release.md](release.md): semantic versions, signed tags, synchronizing `distribution.yaml`, persona proposals (OQ-7 A), and pre-release checks.
- [troubleshooting.md](troubleshooting.md): documented failure modes with explicit provenance (observed at runtime, read from Hermes 0.23.3 source/docs, or not run).
- [route-test.md](route-test.md): disposable-home integration route test (`scripts/test-disposable-routes.py`), isolation invariants, and safety prerequisites.
