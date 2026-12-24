"""Commands around the copy engine: status, update, uninstall, links, JSON and guided setup."""
import argparse
import contextlib
import io
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "setup"))
import discover  # noqa: E402
import install  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="skills with spaces ")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.home = self.root / "home"
        self.home.mkdir()
        self.repo = self.root / "library"
        (self.repo / "setup").mkdir(parents=True)
        for name in ("install.py", "discover.py", "signals.json"):
            shutil.copyfile(ROOT / "setup" / name, self.repo / "setup" / name)
        search = "search-skill-catalog"
        (self.repo / search).mkdir()
        shutil.copytree(ROOT / search / "scripts", self.repo / search / "scripts", ignore=install.IGNORE)
        shutil.copytree(ROOT / search / "assets", self.repo / search / "assets")
        self.skill(search, "Find skills")
        self.skill("terraform-iac-expert", "Use when changing Terraform code.")
        self.skill("diagnose", "Use when tests fail or a bug appears.")
        self.skill("code-review", "Use when reviewing a finished change.")
        (self.repo / "setup/catalog-groups.json").write_text(json.dumps({
            "areas": {"cloud": "Cloud", "review": "Review"},
            "groups": {"Cloud": ["terraform-iac-expert"], "Review": ["code-review", "diagnose", search]},
            "requires": {"terraform-iac-expert": "terraform"},
            "notes": {"terraform-iac-expert": "Applies through a pipeline."}}))

    def skill(self, name, description):
        (self.repo / name).mkdir(exist_ok=True)
        (self.repo / name / "SKILL.md").write_text(f"---\nname: {name}\ndescription: {description}\n---\nBody\n")

    def run_cli(self, *arguments, code=0, path=None):
        env = dict(os.environ, PATH=path or "/usr/bin:/bin")
        result = subprocess.run([sys.executable, str(self.repo / "setup/install.py"), "--home", str(self.home), *arguments],
                                capture_output=True, text=True, stdin=subprocess.DEVNULL, env=env)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result

    def json(self, *arguments, code=0, path=None):
        return json.loads(self.run_cli("--json", *arguments, code=code, path=path).stdout)

    def tree(self):
        return sorted(str(path.relative_to(self.home)) for path in self.home.rglob("*"))


class CommandTests(Base):
    def add(self, *names, provider="claude"):
        return self.json("--provider", provider, *[part for name in names for part in ("--skill", name)], "--apply")

    def test_reading_commands_write_nothing(self):
        (self.home / ".claude").mkdir()
        before = self.tree()
        for arguments in (["--status"], ["--list"], ["--recommend"], ["--update"], ["--list-providers"],
                          ["--provider", "auto", "--area", "review"],
                          ["--uninstall", "--provider", "claude", "--skill", "diagnose"]):
            self.run_cli(*arguments)
            self.assertEqual(self.tree(), before, arguments)
        self.assertFalse(list(self.repo.rglob("__pycache__")))

    def test_auto_uses_one_shared_folder_and_requires_a_client(self):
        self.assertIn("No client found", self.json("--provider", "auto", "--skill", "diagnose", code=1)["error"])
        for folder in (".claude", ".codex", ".cursor"):
            (self.home / folder).mkdir()
        targets = [op["target"] for op in self.json("--provider", "auto", "--skill", "diagnose")["operations"]]
        self.assertEqual(targets, [str(self.home / ".claude/skills/diagnose"), str(self.home / ".agents/skills/diagnose")])

    def test_uninstall_and_its_rollback(self):
        self.add("diagnose", "code-review")
        result = self.json("--uninstall", "--provider", "claude", "--skill", "diagnose", "--apply")
        self.assertEqual([op["action"] for op in result["operations"]], ["remove"])
        self.assertFalse((self.home / ".claude/skills/diagnose").exists())
        self.assertTrue((self.home / ".claude/skills/code-review").exists())
        self.assertEqual(self.json("--status")["roots"][0]["skills"], {"code-review": "current"})
        self.run_cli("--rollback", result["transaction"], "--apply")
        self.assertEqual(self.json("--status")["roots"][0]["skills"], {"code-review": "current", "diagnose": "current"})

    def test_uninstall_preserves_edits_and_foreign_skills(self):
        self.add("diagnose")
        edited = self.home / ".claude/skills/diagnose/SKILL.md"
        edited.write_text("mine")
        foreign = self.home / ".claude/skills/code-review"
        foreign.mkdir()
        result = self.json("--uninstall", "--provider", "claude", "--skill", "diagnose", "--skill", "code-review",
                           "--apply", code=1)
        self.assertEqual(len(result["conflicts"]), 2)
        self.assertEqual(edited.read_text(), "mine")
        self.assertTrue(foreign.is_dir())

    def test_interrupted_uninstall_is_recoverable(self):
        self.add("diagnose")
        target = self.home / ".claude/skills/diagnose"
        result = self.json("--uninstall", "--provider", "claude", "--skill", "diagnose", "--apply")
        journal = self.home / ".local/state/caiolombello-skills/transactions" / (result["transaction"] + ".json")
        installed = journal.parents[1] / "installed.json"
        record = json.loads(journal.read_text())
        # As if the process died after removing the folder and before recording it.
        installed.write_text(json.dumps({str(target): record["operations"][0]["previous_record"]}))
        record["status"] = "prepared"
        journal.write_text(json.dumps(record))
        self.run_cli("--rollback", result["transaction"], "--apply")
        self.assertTrue((target / "SKILL.md").is_file())

    def test_all_conflicts_are_reported_and_can_be_skipped(self):
        for name in ("diagnose", "code-review"):
            (self.home / ".claude/skills" / name).mkdir(parents=True)
        pick = ["--provider", "claude", "--area", "review", "--area", "cloud", "--apply"]
        refused = self.json(*pick, code=1)
        self.assertEqual(len(refused["conflicts"]), 2)
        self.assertFalse((self.home / ".claude/skills/terraform-iac-expert").exists())
        done = self.json(*pick, "--skip-conflicts")
        self.assertTrue(done["applied"])
        self.assertTrue((self.home / ".claude/skills/terraform-iac-expert/SKILL.md").is_file())
        self.assertEqual(list((self.home / ".claude/skills/diagnose").iterdir()), [])

    def test_update_covers_installed_copies_only(self):
        self.add("diagnose", "code-review", "terraform-iac-expert")
        self.skill("diagnose", "Use when anything breaks.")
        shutil.rmtree(self.repo / "terraform-iac-expert")
        shutil.rmtree(self.home / ".claude/skills/code-review")
        self.assertEqual(self.json("--status")["roots"][0]["skills"],
                         {"diagnose": "outdated", "code-review": "missing", "terraform-iac-expert": "source-removed"})
        result = self.json("--update", "--apply")
        self.assertEqual({op["skill"]: op["action"] for op in result["operations"]},
                         {"diagnose": "update", "code-review": "missing", "terraform-iac-expert": "source-removed"})
        self.assertIn("anything breaks", (self.home / ".claude/skills/diagnose/SKILL.md").read_text())
        self.assertFalse((self.home / ".claude/skills/code-review").exists())
        self.assertTrue((self.home / ".claude/skills/terraform-iac-expert").exists())

    def test_update_skips_a_root_that_became_an_alias(self):
        self.add("diagnose")
        self.add("diagnose", provider="kiro")
        self.skill("diagnose", "Use when anything breaks.")
        (self.home / ".kiro/skills").rename(self.home / "moved")
        (self.home / ".kiro/skills").symlink_to(self.home / "moved")
        self.assertEqual([op["target"] for op in self.json("--update", "--apply")["operations"]],
                         [str(self.home / ".claude/skills/diagnose")])

    def test_links_follow_the_checkout_and_uninstall(self):
        pick = ["--provider", "claude", "--skill", "diagnose"]
        self.assertEqual(self.json(*pick, "--link", "--apply")["operations"][0]["action"], "link")
        target = self.home / ".claude/skills/diagnose"
        self.assertEqual(target.resolve(), self.repo / "diagnose")
        self.assertEqual(self.json("--status")["roots"][0]["skills"], {"diagnose": "linked"})
        self.assertEqual(self.json(*pick, "--link", "--apply")["operations"][0]["action"], "existing-link")
        self.assertEqual(self.json("--uninstall", *pick, "--apply")["operations"][0]["action"], "unlink")
        self.assertFalse(target.is_symlink())
        self.assertTrue((self.repo / "diagnose/SKILL.md").is_file())

    def test_link_does_not_replace_a_copy_or_another_checkout(self):
        self.add("diagnose")
        self.assertIn("uninstall it before", self.json("--provider", "claude", "--skill", "diagnose", "--link", code=1)["conflicts"][0])
        other = self.root / "other"
        (other / "setup").mkdir(parents=True)
        (other / "setup/install.py").write_text("")
        shutil.copytree(self.repo / "code-review", other / "code-review")
        (self.home / ".claude/skills/code-review").symlink_to(other / "code-review")
        self.assertEqual(self.json("--status")["roots"][0]["skills"]["code-review"], "linked-elsewhere")
        self.assertEqual(self.json("--recommend")["linked_to"], [str(other)])
        self.assertIn("another checkout", self.json("--provider", "claude", "--skill", "code-review", code=1)["conflicts"][0])
        self.assertIn("preserve", self.json("--uninstall", "--provider", "claude", "--skill", "code-review", code=1)["conflicts"][0])

    def test_link_after_a_hand_deleted_copy_needs_the_record_cleared(self):
        self.add("diagnose")
        shutil.rmtree(self.home / ".claude/skills/diagnose")
        pick = ["--provider", "claude", "--skill", "diagnose"]
        self.assertIn("--uninstall", self.json(*pick, "--link", code=1)["conflicts"][0])
        self.run_cli("--uninstall", *pick, "--apply")
        self.run_cli(*pick, "--link", "--apply")
        self.assertEqual(self.json("--status")["roots"][0]["skills"], {"diagnose": "linked"})

    def test_wrong_usage_exits_2_and_points_agents_to_the_guide(self):
        self.assertIn("INSTALL.md", self.run_cli(code=2).stderr)
        for arguments in (["--list", "--status"], ["--status", "--apply"], ["--update", "--link"], ["--for", "x"]):
            self.run_cli(*arguments, code=2)
        self.assertIn("Unknown area", self.json("--list", "--area", "nope", code=1)["error"])
        self.assertIn("Unknown area", self.json("--provider", "claude", "--area", "nope", code=1)["error"])

    def test_json_stdout_is_one_document_even_when_refused(self):
        result = self.json("--provider", "claude", "--skill", "missing-skill", "--apply", code=1)
        self.assertFalse(result["applied"])
        self.assertIn("missing-skill", result["error"])
        self.assertFalse((self.home / ".local/state/caiolombello-skills/lock").exists())

    def test_undo_command_works_as_printed(self):
        undo = self.add("diagnose")["undo"]
        subprocess.run(undo, shell=True, check=True, capture_output=True)
        self.assertFalse((self.home / ".claude/skills/diagnose").exists())


class RecommendTests(Base):
    def suggest(self, *arguments, path=None):
        result = self.json("--recommend", *arguments, path=path)
        return {skill["name"]: skill for skill in result["suggestions"]}, result

    def test_project_files_tools_and_words_give_reasons(self):
        project = self.root / "app"
        (project / "infra").mkdir(parents=True)
        (project / "infra/main.tf").write_text("")
        (project / "node_modules").mkdir()
        tools = self.root / "bin"
        tools.mkdir()
        (tools / "terraform").write_text("#!/bin/sh\n")
        (tools / "terraform").chmod(0o755)
        found, _ = self.suggest("--project", str(project), "--for", "terraform", path=str(tools))
        skill = found["terraform-iac-expert"]
        self.assertEqual(skill["basis"], "asked")
        self.assertEqual(skill["why"], ['matches "terraform"', "project has infra/main.tf", "terraform is installed"])
        self.assertEqual(skill["note"], "Applies through a pipeline.")
        self.assertEqual(found["diagnose"]["basis"], "starter")

    def test_installed_and_foreign_names_are_marked(self):
        self.run_cli("--provider", "claude", "--skill", "diagnose", "--apply")
        (self.home / ".agents/skills/diagnose").mkdir(parents=True)
        (self.home / ".agents/skills/diagnose/SKILL.md").write_text("other")
        found, _ = self.suggest()
        self.assertEqual(found["diagnose"]["installed_in"], [str(self.home / ".claude/skills")])
        self.assertEqual(found["diagnose"]["same_name_from_elsewhere_in"], [str(self.home / ".agents/skills")])

    def test_unknown_words_are_reported(self):
        self.assertEqual(self.suggest("--for", "banana cake")[1]["no_match_for"], ["banana cake"])

    def test_missing_project_is_refused(self):
        self.assertIn("not found", self.json("--recommend", "--project", str(self.root / "none"), code=1)["error"])


class GuidedTests(Base):
    def guide(self, *answers):
        spec = load_module(self.repo / "setup/install.py")
        replies = iter(answers)
        args = spec.arguments(["--home", str(self.home)])[1]
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            result = discover.guided(spec, args, self.home, ask=lambda _: next(replies))
        self.assertEqual(list(replies), [])
        return result, out.getvalue()

    def test_nothing_is_written_without_the_final_yes(self):
        (self.home / ".claude").mkdir()
        for answers in (("", "", ""), ("", "terraform", "1", "n"), ("", "terraform", "1", "")):
            result, shown = self.guide(*answers)
            self.assertFalse(result["applied"])
            self.assertIn("Nothing written.", shown)
        self.assertEqual(self.tree(), [".claude"])

    def test_choice_is_previewed_then_installed(self):
        (self.home / ".claude").mkdir()
        result, shown = self.guide("", "terraform", "9", "x", "1", "y")
        self.assertTrue(result["applied"])
        self.assertIn("out of range: 9", shown)
        self.assertIn("Undo with:", shown)
        self.assertNotIn("Dry-run", shown)
        self.assertTrue((self.home / ".claude/skills/terraform-iac-expert/SKILL.md").is_file())

    def test_client_is_asked_when_none_is_found(self):
        with self.assertRaises(ValueError):
            self.guide("nope")
        self.assertTrue(self.guide("kiro", "", "terraform", "1", "yes")[0]["applied"])
        self.assertTrue((self.home / ".kiro/skills/terraform-iac-expert").is_dir())

    def test_number_ranges(self):
        self.assertEqual(discover.parse_choice("1 3-5, 3", 5), [0, 2, 3, 4])
        for text in ("0", "6", "5-3", "a", "1-9"):
            with self.assertRaises(ValueError):
                discover.parse_choice(text, 5)


class RepositoryTests(unittest.TestCase):
    def test_rules_notes_and_areas_name_real_public_skills(self):
        titles, skills = discover.catalog(ROOT)
        data = json.loads((ROOT / "setup/catalog-groups.json").read_text())
        signals = json.loads((ROOT / "setup/signals.json").read_text())
        named = set(data["notes"]) | set(signals["starter"]["skills"])
        named |= {name for names in signals["commands"].values() for name in names}
        named |= {name for rule in signals["files"] for name in rule["skills"]}
        self.assertEqual(named - {name for name, skill in skills.items() if skill["area"]}, set())
        self.assertEqual(set(titles.values()), set(data["groups"]))

    def test_agent_guide_commands_are_valid(self):
        guide = (ROOT / "INSTALL.md").read_text(encoding="utf-8")
        commands = re.findall(r"python3 setup/install\.py ([^\n`]*)", guide)
        self.assertGreaterEqual(len(commands), 6)
        for command in commands:
            command = command.replace(" 2>/dev/null", "").replace("--rollback ID", "--rollback " + "a" * 32)
            with self.subTest(command):
                self.assertIsInstance(install.arguments(shlex.split(command))[1], argparse.Namespace)
        areas = json.loads((ROOT / "setup/catalog-groups.json").read_text())["areas"]
        for area in areas:
            self.assertIn(f"`{area}`", guide)


def load_module(path):
    spec = importlib.util.spec_from_file_location("library_installer", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


if __name__ == "__main__":
    unittest.main()
