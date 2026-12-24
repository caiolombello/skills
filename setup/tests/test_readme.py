"""README index and artwork: complete grouping, explicit writes, stale detection."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ElementTree

import hermetic_git

SCRIPT = Path(__file__).resolve().parents[1] / "build_readme.py"
README = ("intro\n<!-- skill-count:start -->\n<!-- skill-count:end -->\nmiddle\n"
          "<!-- skill-index:start -->\n<!-- skill-index:end -->\nend\n")


class ReadmeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name)
        for name in ("alpha", "beta-tool"):
            (self.repo / name).mkdir()
            (self.repo / name / "SKILL.md").write_text(f"---\nname: {name}\ndescription: Use it.\n---\n")
        (self.repo / "install-manifests").mkdir()
        (self.repo / "install-manifests/codex-keep.txt").write_text("alpha\n")
        (self.repo / "README.md").write_text(README)
        (self.repo / "setup").mkdir()
        self.groups({"One": ["alpha"], "Two": ["beta-tool"]}, {"beta-tool": "tool"})

    def groups(self, groups, requires=None):
        (self.repo / "setup/catalog-groups.json").write_text(
            json.dumps({"groups": groups, "requires": requires or {}}))

    def run_cli(self, *args, code=0):
        result = subprocess.run([sys.executable, str(SCRIPT), "--repo", str(self.repo), *args],
                                capture_output=True, text=True, env=hermetic_git.git_env(self.repo))
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def test_check_reports_stale_files_without_writing(self):
        self.assertIn("README.md", self.run_cli(code=1))
        self.assertEqual((self.repo / "README.md").read_text(), README)
        self.assertFalse((self.repo / "assets").exists())

    def test_apply_is_idempotent_and_keeps_hand_written_text(self):
        self.run_cli("--apply")
        text = (self.repo / "README.md").read_text()
        self.assertIn("**[alpha](alpha/SKILL.md)**", text)
        self.assertIn("[beta-tool](beta-tool/SKILL.md)\\*", text)
        self.assertIn("skills-2-", text)
        self.assertTrue(text.startswith("intro\n") and "\nmiddle\n" in text and text.endswith("end\n"))
        self.run_cli()
        for theme in ("light", "dark"):
            ElementTree.parse(self.repo / f"assets/shelf-{theme}.svg")

    def test_every_skill_belongs_to_exactly_one_group(self):
        self.groups({"One": ["alpha"]})
        self.assertIn("not in any group: beta-tool", self.run_cli(code=2))
        self.groups({"One": ["alpha", "beta-tool"], "Two": ["alpha", "gone"]})
        output = self.run_cli(code=2)
        self.assertIn("listed twice: alpha", output)
        self.assertIn("unknown skill: gone", output)

    def test_marketplace_gets_one_entry_per_area_and_keeps_packages(self):
        target = self.repo / ".claude-plugin/marketplace.json"
        target.parent.mkdir()
        package = {"name": "caio-frontend", "source": "./plugins/caio-frontend"}
        target.write_text(json.dumps({"name": "x", "plugins": [package, {"name": "old", "source": "./"}]}))
        self.assertIn("exactly one area", self.run_cli("--apply", code=2))
        data = {"groups": {"One": ["alpha"], "Two": ["beta-tool"]}, "requires": {}, "areas": {"one": "One", "frontend": "Two"}}
        (self.repo / "setup/catalog-groups.json").write_text(json.dumps(data))
        self.run_cli("--apply")
        entries = json.loads(target.read_text())["plugins"]
        self.assertEqual(entries[0], package)
        self.assertEqual([(entry["name"], entry["skills"]) for entry in entries[1:]], [("caio-one", ["./alpha"])])
        self.run_cli()

    def test_missing_marker_is_an_error(self):
        (self.repo / "README.md").write_text("no markers\n")
        self.assertIn("skill-count", self.run_cli("--apply", code=2))


if __name__ == "__main__":
    unittest.main()
