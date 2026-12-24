"""Local artifact invariants; native runtime checks are reported separately."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "plugins/caio-frontend"


class BundleTests(unittest.TestCase):
    def load(self, path):
        return json.loads(path.read_text())

    def test_sources_and_licenses_are_synchronized(self):
        result = subprocess.run([sys.executable, str(ROOT / "setup/build_frontend.py")],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((ROOT / "ai-interface-design/LICENSE").read_bytes(),
                         (PACKAGE / "skills/ai-interface-design/LICENSE").read_bytes())

    def test_provider_manifests_agree_on_identity(self):
        paths = [PACKAGE / "plugin.json"] + [PACKAGE / name / "plugin.json"
                 for name in (".codex-plugin", ".claude-plugin", ".cursor-plugin")]
        versions = set()
        for path in paths:
            manifest = self.load(path)
            self.assertEqual(manifest["name"], PACKAGE.name)
            self.assertRegex(manifest["version"], r"^\d+\.\d+\.\d+$")
            versions.add(manifest["version"])
            self.assertTrue(manifest["author"]["name"])
            self.assertFalse(set(manifest) & {"hooks", "mcpServers", "apps"})
        self.assertEqual(len(versions), 1)

    def test_marketplace_roots_resolve_inside_repo(self):
        for directory in (".agents/plugins", ".claude-plugin", ".cursor-plugin"):
            manifest = self.load(ROOT / directory / "marketplace.json")
            self.assertEqual(manifest["name"], "caio-skills")
            entry, *areas = manifest["plugins"]
            # Only the Claude marketplace can expose root folders, one plugin per area.
            self.assertEqual(bool(areas), directory == ".claude-plugin")
            listed = [skill for area in areas for skill in area["skills"]]
            self.assertEqual(len(listed), len(set(listed)))
            for area in areas:
                self.assertEqual((area["source"], area["strict"]), ("./", False))
                self.assertFalse(set(area) & {"hooks", "mcpServers", "agents", "commands"})
            for skill in listed:
                self.assertRegex(skill, r"^\./[a-z0-9-]+$")
                self.assertTrue((ROOT / skill / "SKILL.md").is_file(), skill)
            self.assertEqual(entry["name"], PACKAGE.name)
            source = entry["source"]
            rel = source["path"] if isinstance(source, dict) else source
            self.assertNotIn("..", Path(rel).parts)
            self.assertEqual((ROOT / rel).resolve(), PACKAGE.resolve())

    def test_codex_paths_prompts_and_no_fake_assets(self):
        manifest = self.load(PACKAGE / ".codex-plugin/plugin.json")
        self.assertEqual(manifest["skills"], "./skills/")
        self.assertTrue((PACKAGE / manifest["skills"]).is_dir())
        interface = manifest["interface"]
        self.assertTrue(interface["displayName"])
        self.assertLessEqual(len(interface["defaultPrompt"]), 3)
        for prompt in interface["defaultPrompt"]:
            self.assertLessEqual(len(prompt), 128)
        self.assertFalse(set(interface) & {"privacyPolicyURL", "termsOfServiceURL", "logo", "composerIcon"})

    def test_payload_is_only_three_skills_without_runtime_hooks(self):
        names = {p.name for p in (PACKAGE / "skills").iterdir()}
        self.assertEqual(names, {"frontend-design", "frontend-development", "ai-interface-design"})
        for path in PACKAGE.rglob("*"):
            self.assertFalse(path.is_symlink())
            self.assertNotIn(path.name, {"hooks.json", ".mcp.json", "mcp.json", ".app.json"})
        for name in names:
            self.assertTrue((PACKAGE / "skills" / name / "SKILL.md").is_file())


    def test_generated_folders_are_ignored_in_a_temporary_tree(self):
        with tempfile.TemporaryDirectory(prefix="bundle tree ") as folder:
            root = Path(folder)
            (root / "setup").mkdir()
            for name in ("build_frontend.py", "install.py"):
                shutil.copy2(ROOT / "setup" / name, root / "setup" / name)
            (root / "LICENSE").write_text("license\n")
            for name in ("frontend-design", "frontend-development", "ai-interface-design"):
                (root / name / "scripts").mkdir(parents=True)
                (root / name / "SKILL.md").write_text(name + "\n")
            source = root / "frontend-design"
            (source / "node_modules/.bin").mkdir(parents=True)
            (source / "node_modules/.bin/tool").symlink_to(root / "absent")
            (source / "scripts/__pycache__").mkdir()
            (source / "scripts/__pycache__/lint.cpython-39.pyc").write_bytes(b"cache")
            (source / ".DS_Store").write_bytes(b"finder")
            run = lambda *args: subprocess.run([sys.executable, str(root / "setup/build_frontend.py"), *args],
                                               capture_output=True, text=True)
            self.assertNotEqual(run().returncode, 0)
            applied = run("--apply")
            self.assertEqual(applied.returncode, 0, applied.stdout + applied.stderr)
            checked = run()
            self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
            bundled = root / "plugins/caio-frontend/skills/frontend-design"
            self.assertTrue((bundled / "SKILL.md").is_file())
            for generated in ("node_modules", "scripts/__pycache__", ".DS_Store"):
                self.assertFalse((bundled / generated).exists(), generated)
            self.assertFalse((root / "setup/__pycache__").exists())


if __name__ == "__main__":
    unittest.main()
