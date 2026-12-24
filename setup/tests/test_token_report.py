import contextlib
import datetime
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "context-engineering/scripts"))
import token_report  # noqa: E402

NOW = datetime.datetime.now(datetime.timezone.utc)
PRICES = json.loads(token_report.PRICES.read_text(encoding="utf-8"))["models"]


def at(minutes):
    return (NOW - datetime.timedelta(hours=5) + datetime.timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def claude_call(number, minutes, read, write, output=100, command=None, hour=0, model="claude-opus-5-5"):
    content = [{"type": "tool_use", "id": f"t{number}", "name": "Bash", "input": {"command": command}}] if command else []
    return {"type": "assistant", "timestamp": at(minutes), "cwd": "/home/x/secret-client", "message": {
        "id": f"m{number}", "model": model, "content": content,
        "usage": {"input_tokens": 0, "cache_creation_input_tokens": write, "cache_read_input_tokens": read,
                  "cache_creation": {"ephemeral_1h_input_tokens": hour}, "output_tokens": output}}}


def claude_result(number, text):
    return {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": f"t{number}", "content": text}]}}


class TokenReportTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name)

    def write(self, name, rows):
        path = self.home / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    def analyse(self):
        since = NOW - datetime.timedelta(days=1)
        sessions = [token_report.parse(job) for job in token_report.discover(self.home, since.timestamp())]
        return token_report.analyse([item for item in sessions if item], PRICES, since.strftime("%Y-%m-%dT%H:%M:%S"))

    def report(self, *arguments):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(token_report.main(["--home", str(self.home), "--days", "1", "--jobs", "1", *arguments]), 0)
        return out.getvalue()

    def test_cost_is_split_into_exclusive_parts(self):
        self.write(".claude/projects/p/a.jsonl", [claude_call(1, 0, 0, 100_000), claude_call(2, 1, 100_000, 10_000)])
        parts = self.analyse()["parts"]
        self.assertAlmostEqual(parts["start"], .5 + .02)
        self.assertAlmostEqual(parts["new"], .05)
        self.assertAlmostEqual(parts["output"], .004)
        self.assertAlmostEqual(parts["miss"], 0)

    def test_one_response_on_several_lines_counts_once_with_its_last_output(self):
        self.write(".claude/projects/p/a.jsonl", [claude_call(1, 0, 0, 1000, output=1), claude_call(1, 0, 0, 1000, output=50)])
        result = self.analyse()
        self.assertEqual(result["calls"], 1)
        self.assertAlmostEqual(result["parts"]["output"], 50 * 20 / 1e6)

    def test_history_copied_into_a_resumed_session_counts_once(self):
        old = [claude_call(1, 0, 0, 1000, command="git status"), claude_result(1, "x" * 400)]
        self.write(".claude/projects/p/a.jsonl", old)
        self.write(".claude/projects/p/b.jsonl", old + [claude_call(2, 5, 1000, 10)])
        result = self.analyse()
        self.assertEqual(result["calls"], 2)
        self.assertEqual(result["commands"]["git status"][0], 1)

    def test_long_waits_in_a_subagent_are_reported_as_expired_cache(self):
        rows = [claude_call(1, 0, 0, 100_000), claude_call(2, 10, 0, 100_000), claude_call(3, 20, 0, 100_000)]
        self.write(".claude/projects/p/s/subagents/a.jsonl", rows)
        result = self.analyse()
        self.assertEqual(list(result["roles"]), ["Claude subagent"])
        self.assertEqual(result["misses"], 2)
        self.assertEqual(result["waits"][0], 2)
        self.assertAlmostEqual(result["waits"][1], 1.0)
        # Three 5-minute writes, against one 1-hour write and two reads.
        self.assertAlmostEqual(result["waits"][2], 1.5 - (.8 + .04))

    def test_compaction_is_not_a_cache_miss_and_ends_the_carry(self):
        rows = [claude_call(1, 0, 0, 100_000, command="cat a"), claude_result(1, "x" * 4000),
                {"type": "system", "subtype": "compact_boundary"}, claude_call(2, 1, 0, 60_000), claude_call(3, 2, 60_000, 10)]
        self.write(".claude/projects/p/a.jsonl", rows)
        result = self.analyse()
        self.assertEqual(result["misses"], 0)
        self.assertAlmostEqual(result["commands"]["cat"][2], 1000 * 5 / 1e6)

    def test_codex_usage_and_wrapped_commands(self):
        def usage(minutes, total, last):
            return {"timestamp": at(minutes), "type": "event_msg", "payload": {"type": "token_count", "info": {
                "total_token_usage": {"total_tokens": total}, "last_token_usage": last}}}
        first = {"input_tokens": 1000, "cached_input_tokens": 0, "output_tokens": 10}
        self.write(".codex/sessions/2026/r.jsonl", [
            {"timestamp": at(0), "type": "session_meta", "payload": {"cwd": "/home/x/secret-client"}},
            {"timestamp": at(0), "type": "turn_context", "payload": {"model": "gpt-6.1-sol"}},
            {"timestamp": at(0), "type": "response_item", "payload": {
                "type": "custom_tool_call", "call_id": "c", "name": "exec", "input": 'await tools.exec_command({cmd: "git diff a"})'}},
            usage(0, 1010, first), usage(1, 1010, first),
            {"timestamp": at(1), "type": "response_item", "payload": {
                "type": "custom_tool_call_output", "call_id": "c", "output": "x" * 40}},
            usage(2, 2100, {"input_tokens": 1080, "cached_input_tokens": 1000, "output_tokens": 10})])
        result = self.analyse()
        self.assertEqual(result["calls"], 2)
        self.assertEqual(list(result["commands"]), ["git diff"])
        self.assertAlmostEqual(result["models"]["gpt-6.1-sol"], (1000 * 2 + 80 * 2 + 1000 * .1 + 20 * 10) / 1e6)

    def test_private_names_stay_out_unless_requested(self):
        rows = [claude_call(1, 0, 0, 900_000, command="acme-internal-cli --token abc; ./acme-deploy.sh"),
                claude_result(1, "private output " * 900), claude_call(2, 1, 900_000, 10)]
        self.write(".claude/projects/p/a.jsonl", rows)
        shown = self.report("--by-project")
        for text in ("secret-client", "acme", "abc", "private output"):
            self.assertNotIn(text, shown)
        self.assertIn("project 1", shown)
        detailed = self.report("--by-project", "--details")
        self.assertIn("secret-client", detailed)
        self.assertIn("acme-internal-cli", detailed)
        self.assertNotIn("abc", detailed)

    def test_project_filters_unknown_models_and_empty_history(self):
        self.assertIn("No priced model calls", self.report())
        self.write(".claude/projects/p/a.jsonl", [claude_call(1, 0, 0, 10_000, model="future-model"), claude_call(2, 1, 0, 10_000)])
        shown = self.report("--project", "secret-client")
        self.assertIn("1 model calls", shown)
        self.assertIn("future-model (10k tokens)", shown)
        self.assertIn("No priced model calls", self.report("--exclude-project", "secret-client"))

    def test_damaged_lines_are_skipped(self):
        path = self.home / ".claude/projects/p/a.jsonl"
        self.write(".claude/projects/p/a.jsonl", [claude_call(1, 0, 0, 1000)])
        path.write_text('{"type":"assistant", broken\n' + path.read_text(encoding="utf-8"), encoding="utf-8")
        self.assertEqual(self.analyse()["calls"], 1)

    def test_calls_are_classified_by_what_they_do(self):
        cases = {"sed -n 1,5p a | head": "read or search files", "git diff && gh pr view 1": "git and code host",
                 "sleep 30; gh pr checks 1": "wait or poll", "python3 - <<'E'\nprint(1)\nE": "inline script",
                 "npm run build": "test, lint, build", "cat build.log": "read or search files", "kubectl get pods": "other shell"}
        for command, expected in cases.items():
            self.assertEqual(token_report.kind("Bash", command, command), expected, command)

    def test_price_file_is_complete(self):
        for name, price in PRICES.items():
            self.assertEqual(set(price), {"input", "write_5m", "write_1h", "read", "output"}, name)
            self.assertLess(price["read"], price["input"])
            self.assertGreater(price["write_1h"], price["write_5m"])


if __name__ == "__main__":
    unittest.main()
