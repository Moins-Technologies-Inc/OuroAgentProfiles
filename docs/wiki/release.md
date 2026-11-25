# Releasing

Versioning, persona updates, static validation, and signed-tag releases for `OuroAgentProfiles`.

## Semantic versions and signed tags

- Releases use semantic version tags (`v0.1.0`, `v1.0.0`).
- Keep the `version:` field in every `profiles/<type>/distribution.yaml` synchronized with the release version (`X.Y.Z` matching tag `vX.Y.Z`).
- Hermes `profile install` clones the default branch without ref pinning or signature verification (read from Hermes 0.23.3 source, not run). Every release tag must therefore be signed:

  ```sh
  git tag -s vX.Y.Z
  ```

- Recipients verify the signed tag before installing or updating:

  ```sh
  git -C <hub checkout>/tools/agent-profiles tag -v vX.Y.Z
  ```

## Updating personas (OQ-7 A, OQ-8)

- `base/SOUL.base.md` is the single shared source for the owner's base persona text. Because Hermes distributions reject symlinks (read from Hermes 0.23.3 source, not run), every `profiles/<type>/SOUL.md` is a real file whose leading bytes match `base/SOUL.base.md` exactly.
- Hermes's protected agent-instruction file guard refuses subagent writes to `SOUL.md` (observed at runtime, spike `AI-003a`). Authors draft persona changes in `SOUL.proposal.md`, and the orchestrator applies reviewed proposals to `SOUL.md` in the main chat with the owner's approval at the prompt (OQ-7 A).
- When `base/SOUL.base.md` changes, every `profiles/<type>/SOUL.md` must be updated through the same proposal/apply workflow before tagging; `scripts/validate-profiles.py` fails on any single-byte prefix mismatch.

## Pre-release checks

Run all checks from the repository root before tagging:

1. Unit tests for repository scripts:

   ```sh
   python3 -B -m unittest discover -s tests -v
   ```

2. Static repository validation (YAML strict subset, `distribution.yaml` schema and `distribution_owned`, `SOUL.base.md` exact byte prefix, forbidden keys/files, `security-reviewer` non-routing rule, `.gitignore` coverage, privacy patterns over `base/`, `profiles/`, and `docs/`, zero symlinks, and 800-line cap):

   ```sh
   python3 -B scripts/validate-profiles.py
   ```

   Pass `--require-profiles` with all seven profile names so missing profiles fail the check.
3. Leak guard on staged changes and release commit range (the staged check also runs automatically in the hub pre-commit hook):

   ```sh
   python3 <hub checkout>/scripts/leakguard.py check --staged
   python3 <hub checkout>/scripts/leakguard.py check --range <prev-tag>..HEAD
   ```

4. Confirm `git check-ignore` excludes `.env`, `auth.json`, `local/`, `memories/`, and `state.db` in every profile directory, and confirm no `__pycache__/` or `*.pyc` exists in the tree.
5. Run the disposable-home route, refusal, and rollback checks against a temporary `HERMES_HOME` (never `~/.hermes`; plan section 1.9, see [route-test.md](route-test.md)).
6. Before cutting `v1.0.0`, complete owner-machine dogfooding with `gemini` (including live upstream model echo deferred after Anthropic 429 rate limits blocked Gate 2), bump `version:` to `"1.0.0"` across all seven `profiles/<type>/distribution.yaml` files, and create the signed tag `git tag -s v1.0.0`.

## Announcing `--force-config` updates

`hermes profile update <type> -y` preserves each developer's local `config.yaml` by default (observed at runtime, spike `AI-003a`). If a release makes an intentional `config.yaml` default change (such as switching the shipped default provider to `gemini` in `v1.0.0` or updating the Gemini 4 tier lineup):

- Call it out explicitly in the release notes.
- Remind developers that passing `--force-config` overwrites deliberate local `model.provider` and `model.default` overrides (OQ-8, E216) so they can re-apply any local provider or model choice afterward.
