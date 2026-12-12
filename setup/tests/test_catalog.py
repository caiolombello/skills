"""Generated catalog behavior: deterministic output and explicit writes only."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import hermetic_git

SCRIPT = Path(__file__).resolve().parents[1] / "build_catalog.py"


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name)
        skill = self.repo / "demo-skill"
        skill.mkdir()
        (skill / "SKILL.md").write_text('---\nname: demo-skill\ndescription: "Use for tables | and [text]."\n---\nBody\n')
        (self.repo / "install-manifests").mkdir()
        (self.repo / "install-manifests/writing.txt").write_text("demo-skill\n")

    def run_cli(self, *args, code=0):
        result = subprocess.run([sys.executable, str(SCRIPT), "--repo", str(self.repo), *args],
                                capture_output=True, text=True, env=hermetic_git.git_env(self.repo))
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result

    def test_missing_catalog_check_does_not_create_it(self):
        self.run_cli(code=1)
        self.assertFalse((self.repo / "CATALOG.md").exists())

    def test_explicit_generation_and_stale_check(self):
        self.run_cli("--apply")
        catalog = self.repo / "CATALOG.md"
        first, mtime = catalog.read_text(), catalog.stat().st_mtime_ns
        self.assertIn("writing", first)
        self.assertIn("tables &#124; and", first)
        self.run_cli()
        self.run_cli("--apply")
        self.assertEqual(catalog.stat().st_mtime_ns, mtime)
        (self.repo / "install-manifests/writing.txt").write_text("")
        self.run_cli(code=1)
        self.assertEqual(catalog.read_text(), first)

    def test_catalog_symlink_is_refused(self):
        outside = self.repo / "private"
        outside.write_text("preserve")
        (self.repo / "CATALOG.md").symlink_to(outside)
        self.run_cli("--apply", code=2)
        self.assertEqual(outside.read_text(), "preserve")


    def test_gitignored_skill_is_never_listed(self):
        if not shutil.which("git"):
            self.skipTest("git unavailable")
        hermetic_git.git(self.repo, "init", "-q")
        (self.repo / ".gitignore").write_text("private-skill/\n")
        private = self.repo / "private-skill"
        private.mkdir()
        (private / "SKILL.md").write_text("---\nname: private-skill\ndescription: Local only.\n---\n")
        self.run_cli("--apply")
        catalog = (self.repo / "CATALOG.md").read_text()
        self.assertNotIn("private-skill", catalog)
        self.assertIn("[demo-skill](demo-skill/SKILL.md)", catalog)
        self.assertIn("1 source skills.", catalog)
        self.run_cli()

    def private_skill(self, repo):
        private = repo / "private-skill"
        private.mkdir()
        (private / "SKILL.md").write_text("---\nname: private-skill\ndescription: Local only.\n---\n")

    def test_gitignore_patterns_for_folder_contents_also_hide_the_skill(self):
        if not shutil.which("git"):
            self.skipTest("git unavailable")
        hermetic_git.git(self.repo, "init", "-q")
        self.private_skill(self.repo)
        for pattern in ("private-skill/*", "/private-skill/**", "private-skill/SKILL.md"):
            with self.subTest(pattern):
                (self.repo / ".gitignore").write_text(pattern + "\n")
                (self.repo / "CATALOG.md").unlink(missing_ok=True)
                self.run_cli("--apply")
                self.assertNotIn("private-skill", (self.repo / "CATALOG.md").read_text())

    def test_skill_ignored_by_an_enclosing_repository_is_hidden(self):
        if not shutil.which("git"):
            self.skipTest("git unavailable")
        outer = self.repo / "outer"
        inner = outer / "library"
        (inner / "demo-skill").mkdir(parents=True)
        (inner / "demo-skill/SKILL.md").write_text("---\nname: demo-skill\ndescription: Public.\n---\n")
        self.private_skill(inner)
        hermetic_git.git(outer, "init", "-q")
        (outer / ".gitignore").write_text("library/private-skill/\n")
        result = subprocess.run([sys.executable, str(SCRIPT), "--repo", str(inner), "--apply"],
                                capture_output=True, text=True, env=hermetic_git.git_env(outer))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("private-skill", (inner / "CATALOG.md").read_text())

    def test_checkout_git_cannot_inspect_fails_closed(self):
        self.private_skill(self.repo)
        (self.repo / ".gitignore").write_text("private-skill/\n")
        (self.repo / ".git").write_text("gitdir: /nonexistent\n")
        result = self.run_cli("--apply", code=2)
        self.assertIn("cannot be told apart", result.stderr)
        self.assertFalse((self.repo / "CATALOG.md").exists())


if __name__ == "__main__":
    unittest.main()
