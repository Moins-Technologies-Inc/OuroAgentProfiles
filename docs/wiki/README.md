# OuroAgentProfiles wiki

Living documentation for the `OuroAgentProfiles` repository (`tools/agent-profiles` inside OuroHub).

Note: no profile distributions under `profiles/` are authored yet. Profiles arrive in slices `AI-003d` and `AI-003e`, and the assisted `Antigravity-Tools` provider setup guide is completed in slice `AI-003g` after its `NOT VERIFIED` items are checked.

## Pages

- [onboarding.md](onboarding.md): prerequisites, installing from the hub checkout, shared skills configuration (OQ-5 A), provider setup and deliberate local fallback (OQ-8), and local overrides.
- [authoring.md](authoring.md): strict YAML subset grammar, quoting rules, and a valid profile config example.
- [release.md](release.md): semantic versions, signed tags, synchronizing `distribution.yaml`, persona proposals (OQ-7 A), and pre-release checks.
- [troubleshooting.md](troubleshooting.md): documented failure modes with explicit provenance (observed at runtime, read from Hermes 0.23.3 source/docs, or not run).
- [route-test.md](route-test.md): disposable-home integration route test (`scripts/test-disposable-routes.py`), isolation invariants, and safety prerequisites.
