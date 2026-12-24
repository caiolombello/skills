"""Catalog search: library lookup, parsing, and retrieval quality on the real library."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import hermetic_git

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "setup"))
from skill_metadata import metadata, source_skills  # noqa: E402

SKILL = REPO / "search-skill-catalog"
spec = importlib.util.spec_from_file_location("find_skill", SKILL / "scripts/find_skill.py")
find_skill = importlib.util.module_from_spec(spec)
spec.loader.exec_module(find_skill)


def public_skills():
    # A private gitignored skill on a developer machine must not change the result.
    names = {path.name for path in source_skills(REPO)}
    return [item for item in find_skill.load(REPO) if item["name"] in names and item["name"] != find_skill.SELF]


class RetrievalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.skills = public_skills()

    def misses(self, cases, limit=6):
        return [(query, expected) for query, expected in cases
                if expected not in [item["name"] for _, item in find_skill.rank(self.skills, query)[:limit]]]

    def test_parser_agrees_with_yaml(self):
        for item in find_skill.load(REPO):
            data = metadata(Path(item["path"]).parent)
            self.assertEqual(item["name"], data["name"])
            self.assertEqual(" ".join(item["description"].split()), " ".join(data["description"].split()))

    def test_routing_prompts_surface_the_primary_skill(self):
        cases = json.loads((REPO / "setup/evals/description-routing.json").read_text(encoding="utf-8"))["cases"]
        cases = [(case["prompt"], case["primary"]) for case in cases
                 if case["primary"] not in ("none", find_skill.SELF)]
        misses = self.misses(cases)
        self.assertLessEqual(len(misses), len(cases) // 20, misses)

    def test_short_queries_surface_the_expected_skill(self):
        cases = json.loads((SKILL / "evals/retrieval.json").read_text(encoding="utf-8"))["cases"]
        # Descriptions of unrelated skills shift ranks; tolerate a little drift, not a trend.
        misses = self.misses([(case["query"], case["expected"]) for case in cases])
        self.assertLessEqual(len(misses), 2, misses)

    def test_hook_prompts(self):
        cases = json.loads((SKILL / "evals/retrieval.json").read_text(encoding="utf-8"))["hook"]
        skills = [item for item in self.skills if item["name"] not in cases["installed"]]

        def hints(prompt):
            return [item["name"] for item in find_skill.suggest(skills, prompt)]
        missed = [case for case in cases["suggest"] if case["expected"] not in hints(case["prompt"])]
        self.assertLessEqual(len(missed), 2, missed)
        noisy = [prompt for prompt in cases["silent"] if hints(prompt)]
        self.assertLessEqual(len(noisy), 1, noisy)

    def test_negative_sentences_do_not_attract_a_query(self):
        skills = [{"name": "alpha", "description": "Use for charts. Not for kubernetes.", "triggers": "", "body": ""},
                  {"name": "beta", "description": "Use for kubernetes.", "triggers": "", "body": ""}]
        self.assertEqual([item["name"] for _, item in find_skill.rank(skills, "kubernetes")], ["beta"])


class LibraryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve() / "home with space"
        self.library = self.home / "library"
        (self.library / "setup").mkdir(parents=True)
        (self.library / "setup/skill_metadata.py").write_text("")
        for name, header in (("demo", "description: Use for demos."),
                             ("folded", "description: >\n  Use for\n  folded text."),
                             ("broken", "nothing: here")):
            (self.library / name).mkdir()
            (self.library / name / "SKILL.md").write_text(f"---\nname: {name}\n{header}\n---\nBody\n")
        shutil.copytree(SKILL, self.library / find_skill.SELF)
        patch = mock.patch.dict(os.environ)
        patch.start()
        self.addCleanup(patch.stop)
        os.environ.pop("AGENT_SKILLS_LIBRARY", None)

    def script(self, root):
        return root / find_skill.SELF / "scripts/find_skill.py"

    def test_linked_install_resolves_to_its_checkout(self):
        installed = self.home / ".agents/skills"
        installed.mkdir(parents=True)
        (installed / find_skill.SELF).symlink_to(self.library / find_skill.SELF)
        self.assertEqual(find_skill.find_library(script=self.script(installed), home=self.home), self.library)

    def test_copied_install_uses_the_installer_journal(self):
        provider = self.home / ".kiro/skills"
        subprocess.run([sys.executable, str(REPO / "setup/install.py"), "--home", str(self.home), "--provider", "kiro",
                        "--skill", find_skill.SELF, "--apply"], check=True, capture_output=True,
                       env=hermetic_git.git_env(self.home))
        self.assertTrue(self.script(provider).is_file())
        self.assertEqual(find_skill.find_library(script=self.script(provider), home=self.home), REPO)

    def test_unknown_copy_fails_instead_of_searching_the_install_root(self):
        provider = self.home / ".kiro/skills"
        shutil.copytree(SKILL, provider / find_skill.SELF)
        with self.assertRaises(find_skill.LibraryError):
            find_skill.find_library(script=self.script(provider), home=self.home)

    def test_explicit_library_must_contain_skills(self):
        with self.assertRaises(find_skill.LibraryError):
            find_skill.find_library(str(self.home))

    def hook(self, event, script=None):
        return find_skill.hook(io.StringIO(event), str(self.library), script or self.script(self.library), self.home)

    def test_hook_suggests_only_skills_that_are_not_installed(self):
        event = json.dumps({"prompt": "folded folded"})
        with mock.patch.object(find_skill, "HOOK_SCORE", 0.1), contextlib.redirect_stderr(io.StringIO()):
            self.assertIn("- folded: Use for folded text.", self.hook(event))
            installed = self.home / ".agents/skills"
            (installed / "folded").mkdir(parents=True)
            (installed / "folded/SKILL.md").write_text("")
            (installed / find_skill.SELF).symlink_to(self.library / find_skill.SELF)
            self.assertEqual(self.hook(event, self.script(installed)), "")

    def test_hook_never_fails_or_blocks_the_prompt(self):
        for event in ("", "not json", "[]", "{}", '{"prompt": null}', '{"prompt": "/deploy"}', '{"prompt": "<note>"}'):
            result = subprocess.run([sys.executable, "-B", str(SKILL / "scripts/find_skill.py"), "--hook",
                                     "--library", str(self.home / "absent")],
                                    input=event, capture_output=True, text=True)
            self.assertEqual((result.returncode, result.stdout), (0, ""), event)

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = find_skill.main(["--library", str(self.library), *args])
        return code, out.getvalue(), err.getvalue()

    def test_cli_results_and_exit_codes(self):
        code, out, err = self.run_main("folded", "text", "--json")
        self.assertEqual((code, [item["name"] for item in json.loads(out)]), (0, ["folded"]))
        self.assertIn("skipped unreadable", err)
        self.assertEqual(json.loads(out)[0]["description"], "Use for folded text.")
        self.assertEqual(self.run_main("--name", "missing")[0], 1)
        self.assertIn("demo, folded", self.run_main("--list")[1])


if __name__ == "__main__":
    unittest.main()
