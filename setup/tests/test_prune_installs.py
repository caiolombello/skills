"""Pruning selects current and legacy roots without touching the real home."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(shutil.which("bash") and shutil.which("readlink"), "shell tools unavailable")
class PruneInstallTests(unittest.TestCase):
    def test_default_scan_covers_both_opencode_roots_and_preserves_foreign_data(self):
        with tempfile.TemporaryDirectory(prefix="prune fixtures ") as folder:
            base = Path(folder)
            repo = base / "source"
            scripts = repo / "install-manifests"
            scripts.mkdir(parents=True)
            script = scripts / "prune-stale-installs.sh"
            shutil.copy2(ROOT / "install-manifests/prune-stale-installs.sh", script)
            (scripts / "codex-keep.txt").write_text("kept-skill\n")
            for name in ("kept-skill", "stale-skill"):
                skill = repo / name
                skill.mkdir()
                (skill / "SKILL.md").write_text("fixture\n")
            selected_home = base / "selected home"
            foreign = base / "foreign skill"
            foreign.mkdir()
            for suffix in ("skills", "skill"):
                target = selected_home / ".config/opencode" / suffix
                target.mkdir(parents=True)
                (target / "kept-skill").symlink_to(repo / "kept-skill")
                (target / "stale-skill").symlink_to(repo / "stale-skill")
                (target / "foreign-skill").symlink_to(foreign)
                (target / "real-skill").mkdir()
                (target / "real-skill/private.txt").write_text("preserve")
            command = ["bash", str(script), "--home", str(selected_home)]
            preview = subprocess.run(command, text=True, capture_output=True)
            self.assertEqual(preview.returncode, 0, preview.stderr)
            for suffix in ("skills", "skill"):
                target = selected_home / ".config/opencode" / suffix
                self.assertTrue((target / "stale-skill").is_symlink())
                self.assertIn(str(target), preview.stdout)
            applied = subprocess.run(command + ["--apply"], text=True, capture_output=True)
            self.assertEqual(applied.returncode, 0, applied.stderr)
            for suffix in ("skills", "skill"):
                target = selected_home / ".config/opencode" / suffix
                self.assertFalse((target / "stale-skill").is_symlink())
                self.assertTrue((target / "kept-skill").is_symlink())
                self.assertEqual((target / "foreign-skill").resolve(), foreign)
                self.assertEqual((target / "real-skill/private.txt").read_text(), "preserve")

    def test_chained_and_retired_links_leave_nothing_dangling(self):
        with tempfile.TemporaryDirectory(prefix="prune chain ") as folder:
            repo, home = Path(folder).resolve() / "source", Path(folder).resolve() / "home"
            (repo / "install-manifests").mkdir(parents=True)
            script = repo / "install-manifests/prune-stale-installs.sh"
            shutil.copy2(ROOT / "install-manifests/prune-stale-installs.sh", script)
            (repo / "install-manifests/codex-keep.txt").write_text("kept-skill\n")
            for name in ("kept-skill", "stale-skill"):
                (repo / name).mkdir()
                (repo / name / "SKILL.md").write_text("fixture\n")
            shared, claude = home / ".agents/skills", home / ".claude/skills"
            shared.mkdir(parents=True)
            claude.mkdir(parents=True)
            for name in ("kept-skill", "stale-skill", "retired-skill"):
                (shared / name).symlink_to(repo / name)
                (claude / name).symlink_to(shared / name)
            (claude / "foreign").symlink_to(home / "missing")
            (home / ".kiro").mkdir()
            (home / ".kiro/skills").symlink_to(shared)
            result = subprocess.run(["bash", str(script), "--home", str(home), "--apply"], text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual([path.name for path in shared.iterdir()], ["kept-skill"])
            self.assertEqual(sorted(path.name for path in claude.iterdir()), ["foreign", "kept-skill"])

    def test_keep_set_reads_all_manifests_like_the_installer(self):
        with tempfile.TemporaryDirectory(prefix="prune keep ") as folder:
            base = Path(folder)
            repo = base / "physical source"
            scripts = repo / "install-manifests"
            scripts.mkdir(parents=True)
            shutil.copy2(ROOT / "install-manifests/prune-stale-installs.sh", scripts / "prune-stale-installs.sh")
            # Installer parsing: inline comments, surrounding whitespace and CRLF.
            (scripts / "codex-keep.txt").write_bytes(b"# always-on\r\n  kept-skill   # inline\r\n")
            (scripts / "codex-on-demand.txt").write_text("on-demand-skill\n")
            (scripts / "codex-keep.local.txt").write_text("local-skill\n")
            (scripts / "codex-keep.local.example.txt").write_text("stale-skill\n")
            names = ("kept-skill", "on-demand-skill", "local-skill", "stale-skill")
            for name in names:
                (repo / name).mkdir()
                (repo / name / "SKILL.md").write_text("fixture\n")
            # Run through a symlinked checkout path; links point at the physical repo.
            alias = base / "alias"
            alias.symlink_to(repo, target_is_directory=True)
            script = alias / "install-manifests/prune-stale-installs.sh"
            home = base / "home"

            def prepare():
                if home.exists():
                    shutil.rmtree(home)
                target = home / ".agents/skills"
                target.mkdir(parents=True)
                for name in names:
                    (target / name).symlink_to(repo / name)
                return target

            target = prepare()
            result = subprocess.run(["bash", str(script), "--home", str(home), "--apply"],
                                    text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(sorted(p.name for p in target.iterdir()),
                             ["kept-skill", "local-skill", "on-demand-skill"], result.stdout)

            target = prepare()
            result = subprocess.run(["bash", str(script), "--home", str(home), "--apply", "--codex-keep-only"],
                                    text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(sorted(p.name for p in target.iterdir()), ["kept-skill", "local-skill"], result.stdout)


if __name__ == "__main__":
    unittest.main()
