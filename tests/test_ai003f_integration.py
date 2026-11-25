"""Integration tests for AI-003f: OQ-5 A skills, parent profile_routes template, and validator."""

from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path
from typing import Any

from tests.fixture_helper import (
    REPO_ROOT,
    ValidateProfilesTestBase,
    make_base_repo,
    write_text,
)

ALL_SEVEN_PROFILES = (
    "plan-author",
    "builder",
    "reviewer",
    "security-reviewer",
    "researcher",
    "docs-writer",
    "gate-runner",
)

ROUTED_SIX_PROFILES = (
    "plan-author",
    "builder",
    "reviewer",
    "researcher",
    "docs-writer",
    "gate-runner",
)

EXPECTED_EXTERNAL_SKILLS_DIRS = ["${OUROHUB_DIR}/skills"]
EXPECTED_MODEL_PROVIDER = "Antigravity-Tools"
EXPECTED_ROUTED_MODELS: dict[str, str] = {
    "plan-author": "gemini-4-neon",
    "builder": "gemini-4-neon",
    "researcher": "gemini-4-hydrogen",
    "docs-writer": "gemini-4-hydrogen",
    "gate-runner": "gemini-4-hydrogen",
    "reviewer": "gemini-4-carbon",
}
TEMPLATE_PATH = REPO_ROOT / "templates" / "parent-profile-routes.yaml"
GUIDE_PATH = REPO_ROOT / "docs" / "wiki" / "parent-routing.md"


def _load_yaml_subset() -> Any:
    """Import scripts/yaml_subset.py without requiring scripts/ to be a package."""
    module_name = "_ouro_yaml_subset_ai003f"
    existing = sys.modules.get(module_name)
    if existing is not None:
        return existing
    module_path = REPO_ROOT / "scripts" / "yaml_subset.py"
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load module spec for {module_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def _unwrap_yaml(node: Any) -> Any:
    """Convert YamlNode/YamlEntry tree into plain Python dicts, lists, and scalars."""
    yaml_subset = _load_yaml_subset()
    if isinstance(node, yaml_subset.YamlEntry):
        return _unwrap_yaml(node.node)
    if isinstance(node, yaml_subset.YamlNode):
        val = node.value
        if isinstance(val, dict):
            return {k: _unwrap_yaml(v) for k, v in val.items()}
        if isinstance(val, list):
            return [_unwrap_yaml(item) for item in val]
        return val
    return node


def _parse_yaml_file(path: Path) -> Any:
    yaml_subset = _load_yaml_subset()
    text = path.read_text(encoding="utf-8")
    parsed = yaml_subset.parse_yaml_strict(text)
    return _unwrap_yaml(parsed)


class TestAi003fSkillsAndRoutesIntegration(ValidateProfilesTestBase):
    """Verify AI-003f skills integration, parent profile_routes template, guide, and validator."""

    def test_all_seven_profiles_exist(self) -> None:
        profiles_dir = REPO_ROOT / "profiles"
        self.assertTrue(profiles_dir.is_dir(), f"missing profiles directory: {profiles_dir}")
        discovered = sorted(
            p.name
            for p in profiles_dir.iterdir()
            if p.is_dir() and not p.is_symlink() and not p.name.startswith(".")
        )
        self.assertEqual(discovered, sorted(ALL_SEVEN_PROFILES))

    def test_all_seven_profiles_declare_external_skills_dir_without_copies_or_mcp(self) -> None:
        for name in ALL_SEVEN_PROFILES:
            with self.subTest(profile=name):
                pdir = REPO_ROOT / "profiles" / name
                self.assertTrue(pdir.is_dir(), f"missing profile directory: {pdir}")
                skills_dir = pdir / "skills"
                self.assertFalse(
                    skills_dir.exists() or skills_dir.is_symlink(),
                    f"profile {name!r} must not ship a skills/ directory",
                )
                mcp_json = pdir / "mcp.json"
                self.assertFalse(
                    mcp_json.exists() or mcp_json.is_symlink(),
                    f"profile {name!r} must not ship mcp.json",
                )
                cfg = _parse_yaml_file(pdir / "config.yaml")
                self.assertIsInstance(cfg, dict)
                skills_cfg = cfg.get("skills")
                self.assertIsInstance(skills_cfg, dict, f"missing skills block in {name}/config.yaml")
                self.assertEqual(
                    skills_cfg.get("external_dirs"),
                    EXPECTED_EXTERNAL_SKILLS_DIRS,
                    f"unexpected skills.external_dirs in {name}/config.yaml",
                )

    def test_routed_six_profiles_use_three_tier_gemini4_models(self) -> None:
        self.assertEqual(set(EXPECTED_ROUTED_MODELS), set(ROUTED_SIX_PROFILES))
        for name, expected_model in EXPECTED_ROUTED_MODELS.items():
            with self.subTest(profile=name):
                cfg = _parse_yaml_file(REPO_ROOT / "profiles" / name / "config.yaml")
                self.assertIsInstance(cfg, dict)
                model_cfg = cfg.get("model")
                self.assertIsInstance(model_cfg, dict, f"missing model block in {name}/config.yaml")
                self.assertEqual(
                    model_cfg.get("provider"),
                    EXPECTED_MODEL_PROVIDER,
                    f"unexpected model.provider in {name}/config.yaml",
                )
                self.assertEqual(
                    model_cfg.get("default"),
                    expected_model,
                    f"unexpected model.default in {name}/config.yaml",
                )

    def test_security_reviewer_has_no_model_key(self) -> None:
        cfg = _parse_yaml_file(REPO_ROOT / "profiles" / "security-reviewer" / "config.yaml")
        self.assertIsInstance(cfg, dict)
        self.assertNotIn("model", cfg)

    def test_parent_profile_routes_template_exists_and_parses_strict_yaml(self) -> None:
        self.assertTrue(
            TEMPLATE_PATH.is_file() and not TEMPLATE_PATH.is_symlink(),
            f"missing regular file: {TEMPLATE_PATH}",
        )
        parsed = _parse_yaml_file(TEMPLATE_PATH)
        self.assertIsInstance(parsed, dict)
        self.assertIn("delegation", parsed)

    def test_parent_profile_routes_template_delegation_settings(self) -> None:
        self.assertTrue(TEMPLATE_PATH.is_file(), f"missing template: {TEMPLATE_PATH}")
        parsed = _parse_yaml_file(TEMPLATE_PATH)
        delegation = parsed["delegation"]
        self.assertIsInstance(delegation, dict)
        self.assertEqual(delegation.get("backend"), "profile_routes")
        self.assertIs(delegation.get("inherit_mcp_toolsets"), True)
        self.assertEqual(delegation.get("prefix_stagger_seconds"), 0)

    def test_parent_profile_routes_template_lists_exact_six_routed_profiles(self) -> None:
        self.assertTrue(TEMPLATE_PATH.is_file(), f"missing template: {TEMPLATE_PATH}")
        parsed = _parse_yaml_file(TEMPLATE_PATH)
        profiles = parsed["delegation"]["backends"]["profile_routes"]["profiles"]
        self.assertIsInstance(profiles, list)
        names: list[str] = []
        for entry in profiles:
            self.assertIsInstance(entry, dict)
            name = entry.get("name")
            desc = entry.get("description")
            self.assertIsInstance(name, str)
            self.assertIsInstance(desc, str)
            self.assertTrue(desc.strip(), f"empty description for profile {name!r}")
            names.append(name)
        self.assertEqual(len(names), len(set(names)), f"duplicate profiles in template: {names}")
        self.assertEqual(names, list(ROUTED_SIX_PROFILES))

    def test_parent_profile_routes_template_excludes_security_reviewer(self) -> None:
        self.assertTrue(TEMPLATE_PATH.is_file(), f"missing template: {TEMPLATE_PATH}")
        raw_text = TEMPLATE_PATH.read_text(encoding="utf-8")
        self.assertNotIn("security-reviewer", raw_text)
        parsed = _parse_yaml_file(TEMPLATE_PATH)
        profiles = parsed["delegation"]["backends"]["profile_routes"]["profiles"]
        names = [entry["name"] for entry in profiles]
        self.assertNotIn("security-reviewer", names)

    def test_parent_profile_routes_template_rejects_security_reviewer_mutation(self) -> None:
        self.assertTrue(TEMPLATE_PATH.is_file(), f"missing template: {TEMPLATE_PATH}")
        root = self.make_temp_dir()
        make_base_repo(root)
        mutated = (
            TEMPLATE_PATH.read_text(encoding="utf-8").rstrip("\n")
            + "\n"
            + "        - name: security-reviewer\n"
            + '          description: "Mutated forbidden route"\n'
        )
        write_text(root / "templates" / "parent-profile-routes.yaml", mutated)
        self.assert_has_code(
            "SECURITY_REVIEWER_IN_ROUTE_ALLOWLIST",
            root,
            expected_path_substr="templates/parent-profile-routes.yaml",
        )

    def test_parent_routing_guide_exists_and_is_linked(self) -> None:
        self.assertTrue(
            GUIDE_PATH.is_file() and not GUIDE_PATH.is_symlink(),
            f"missing regular file: {GUIDE_PATH}",
        )
        wiki_readme = (REPO_ROOT / "docs" / "wiki" / "README.md").read_text(encoding="utf-8")
        repo_readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("parent-routing.md", wiki_readme)
        self.assertIn("docs/wiki/parent-routing.md", repo_readme)

    def test_repository_validator_passes_all_seven_profiles(self) -> None:
        rc, out, err = self.run_cli(
            REPO_ROOT,
            ["--require-profiles", *ALL_SEVEN_PROFILES],
        )
        self.assertEqual(rc, 0, f"stdout:\n{out}\nstderr:\n{err}")
        self.assertIn("7 profiles checked, 0 findings", out)


if __name__ == "__main__":
    unittest.main()
