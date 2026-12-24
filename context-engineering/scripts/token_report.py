#!/usr/bin/env python3
"""Show where agent tokens go, from local Claude Code and Codex transcripts.

Read-only, offline, standard library only. Prints aggregates: no prompt, command
line, file name, or project name unless you pass --details.

  token_report.py --days 30
  token_report.py --days 30 --by-project --details    # local names; do not share

Cost is an API-price equivalent used to compare activities. It is not a bill and
does not say how a subscription counts usage. Long-context rates are not modelled. Prices: ../assets/model-prices.json
"""
import argparse
import collections
from concurrent.futures import ProcessPoolExecutor
import datetime
import json
import os
import re
import sys
from pathlib import Path

PRICES = Path(__file__).resolve().parents[1] / "assets/model-prices.json"
PARTS = ("start", "history", "new", "miss", "output")
LABELS = {
    "start": "First request (system, tools, skills, rules, first message), read again on every call",
    "history": "Conversation and tool output, read again on every call",
    "new": "New content entering the context",
    "miss": "Context written again after a cache miss or expiry",
    "output": "Model output, including reasoning",
}
SPLIT = re.compile(r"\s*(?:;|&&|\|\||\n)\s*")
HEREDOC = re.compile(r"(<<-?\s*['\"]?(\w+)['\"]?).*?\n\2\b", re.S)
INLINE = re.compile(r"\b(?:python[\d.]*|node)\b[^\n|;]*(?:<<|\s-c\s|\s-e\s)")
WAIT = re.compile(r"\bsleep \d|gh pr checks|gh run (?:watch|view)|--watch\b|\b(?:until|while) ")
SUBCOMMANDS = {"git": 1, "gh": 2, "glab": 2, "aws": 2, "kubectl": 1, "docker": 1, "podman": 1, "npm": 2, "pnpm": 2,
               "yarn": 1, "bun": 2, "cargo": 1, "go": 1, "helm": 1, "terraform": 1, "systemctl": 1}
NOISE = {"cd", "echo", "set", "export", "true", "for", "do", "done", "if", "then", "fi", "else", "printf", "pwd",
         "date", "local", "return", "{", "}", "[", "[["}
READ = {"sed", "cat", "grep", "rg", "ls", "head", "tail", "wc", "find", "nl", "awk", "jq", "stat", "file", "tree",
        "sort", "diff", "cut", "git show", "git grep", "git ls-files", "git ls-tree"}
TOOLS = {"Read", "Grep", "Glob", "Edit", "Write", "Agent", "Task", "Skill", "ToolSearch", "WebFetch", "WebSearch",
         "exec", "write_stdin", "apply_patch", "spawn_agent", "wait_agent", "curl", "make", "ruff", "pytest"}
OUTPUT_LIMIT = 8000
CHECKS = re.compile(r"\b(?:pytest|unittest|ruff|mypy|tsc|eslint|vitest|jest|shellcheck)\b|"
                    r"\b(?:npm|pnpm|bun|yarn|cargo|go) (?:run )?(?:test|build|lint|check|typecheck|clippy|vet)\b")


def signature(segment):
    """Program and subcommand only; arguments can hold private data."""
    segment = re.sub(r"^(?:\w+=\S*\s+|sudo\s+|timeout\s+\S+\s+|time\s+|env\s+|command\s+|\(+\s*|!\s*)+", "",
                     segment.strip())
    parts = segment.split()
    if not parts:
        return None
    if "/" in parts[0]:
        return "local script"
    program = parts[0].strip("\"'$(){}")
    if not re.fullmatch(r"[A-Za-z\[{}][\w.+-]{0,29}|\[\[?", program):
        return None
    if re.fullmatch(r"python[\d.]*|node", program):
        return "python/node script"
    words = [word for word in parts[1:] if re.fullmatch(r"[a-z][a-z-]*", word)]
    return " ".join([program] + words[:SUBCOMMANDS.get(program, 0)])


def signatures(command):
    body = HEREDOC.sub(r"\1", command)
    found = (signature(part.split("|")[0]) for part in SPLIT.split(body))
    return list(dict.fromkeys(name for name in found if name and name not in NOISE))


def shell_command(tool, text):
    """The shell text of a tool call, or None when the tool is not a shell."""
    if tool == "Bash":
        return text
    if tool not in ("exec", "exec_command", "shell", "local_shell_call"):
        return None
    try:
        data = json.loads(text)
        command = data.get("cmd") or data.get("command") if isinstance(data, dict) else None
        if command:
            return command if isinstance(command, str) else " ".join(map(str, command))
    except ValueError:
        pass
    strings = re.findall(r"cmd[\"']?\s*:\s*(\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'|`(?:[^`\\]|\\.)*`)", text, re.S)
    strings += re.findall(r"\)\)\(\s*(`(?:[^`\\]|\\.)*`)", text, re.S)
    commands = []
    for value in strings:
        try:
            commands.append(json.loads(value, strict=False) if value[0] == '"' else value[1:-1])
        except ValueError:
            commands.append(value[1:-1])
    return "\n".join(commands) or None


def kind(tool, text, command):
    if tool in ("Read", "Grep", "Glob"):
        return "read or search files"
    if tool in ("Edit", "Write", "NotebookEdit", "apply_patch"):
        return "edit files"
    if re.search(r"wait|task_status|list_agents|write_stdin|Monitor|TaskOutput|ScheduleWakeup", tool):
        return "wait or poll"
    if command is None:
        if tool == "exec":
            return ("edit files" if "apply_patch" in text else
                    "wait or poll" if re.search(r"write_stdin|wait_agent|tools\.wait", text) else "other tool")
        return "other tool"
    if WAIT.search(command):
        return "wait or poll"
    if INLINE.search(command):
        return "inline script"
    if CHECKS.search(command):
        return "test, lint, build"
    names = set(signatures(command))
    if names and names <= READ:
        return "read or search files"
    if names and all(name.split()[0] in ("git", "gh", "glab") or name in READ for name in names):
        return "git and code host"
    return "other shell"


def parse(job):
    """One transcript as (turns, events). A turn is one model call."""
    path, client = job
    turns, events, calls, positions, compactions = [], [], {}, {}, []
    project, model = "", None

    def add_call(call_id, tool, text):
        command = shell_command(tool, text)
        calls[call_id] = (kind(tool, text, command), signatures(command) if command else [tool],
                          hash(text), len(text))

    def add_result(call_id, size):
        if call_id in calls:
            events.append((call_id, max(0, len(turns) - 1), size) + calls[call_id])

    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if client == "codex":
                    if not re.search(r'"(?:token_count|response_item|turn_context|compacted|session_meta)"', line[:240]):
                        continue
                elif not ('"assistant"' in line or '"tool_result"' in line or "compact_boundary" in line):
                    continue
                try:
                    data = json.loads(line)
                except ValueError:
                    continue
                stamp = data.get("timestamp") or ""
                if client == "codex":
                    payload = data.get("payload") or {}
                    entry, what = data.get("type"), payload.get("type")
                    if entry == "session_meta":
                        project = payload.get("cwd") or project
                    elif entry == "turn_context":
                        model = payload.get("model") or model
                    elif entry == "compacted":
                        compactions.append(len(turns))
                    elif what == "token_count":
                        info = payload.get("info") or {}
                        usage = info.get("last_token_usage") or {}
                        key = (stamp, (info.get("total_token_usage") or {}).get("total_tokens"))
                        if usage and (not turns or turns[-1][0][1] != key[1]):
                            cached, write = usage.get("cached_input_tokens", 0), usage.get("cache_write_input_tokens", 0)
                            turns.append([key, stamp, model, usage.get("input_tokens", 0) - cached - write, write, 0,
                                          cached, usage.get("output_tokens", 0)])
                    elif what in ("custom_tool_call", "function_call", "local_shell_call"):
                        text = payload.get("input") or payload.get("arguments") or json.dumps(payload.get("action"))
                        add_call(payload.get("call_id"), payload.get("name") or what, text or "")
                    elif what in ("custom_tool_call_output", "function_call_output"):
                        add_result(payload.get("call_id"), text_size(payload.get("output")))
                    continue
                project = project or data.get("cwd") or ""
                if data.get("subtype") == "compact_boundary":
                    compactions.append(len(turns))
                    continue
                message = data.get("message") or {}
                content = message.get("content")
                if data.get("type") == "assistant":
                    usage = message.get("usage") or {}
                    written = usage.get("cache_creation_input_tokens") or 0
                    hour = (usage.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0
                    turn = [message.get("id"), stamp, message.get("model"), usage.get("input_tokens") or 0,
                            written - hour, hour, usage.get("cache_read_input_tokens") or 0,
                            usage.get("output_tokens") or 0]
                    if message.get("id") in positions:
                        # One response spans several lines; the last one has the final output count.
                        turns[positions[message["id"]]][7] = max(turn[7], turns[positions[message["id"]]][7])
                    elif message.get("model") != "<synthetic>":
                        positions[message.get("id")] = len(turns)
                        turns.append(turn)
                    for block in content if isinstance(content, list) else []:
                        if block.get("type") == "tool_use":
                            value = block.get("input") or {}
                            text = value.get("command") if block.get("name") == "Bash" else json.dumps(value)
                            add_call(block.get("id"), block.get("name") or "?", text or "")
                elif isinstance(content, list):
                    for block in content:
                        if isinstance(block, dict) and block.get("type") == "tool_result":
                            add_result(block.get("tool_use_id"), text_size(block.get("content")))
    except OSError:
        return None
    if not turns:
        return None
    role = "Claude subagent" if "/subagents/" in path else "Claude" if client == "claude" else "Codex"
    return {"role": role, "project": project, "turns": turns, "events": events, "compactions": compactions}


def text_size(value):
    if isinstance(value, str):
        return len(value)
    if isinstance(value, list):
        return sum(len(item.get("text") or "") for item in value if isinstance(item, dict))
    return len(json.dumps(value)) if value else 0


def discover(home, since):
    roots = [(path, "claude") for path in home.glob(".claude*/projects")]
    roots += [(path, "codex") for name in ("sessions", "archived_sessions") for path in home.glob(f".codex*/{name}")]
    jobs = []
    for root, client in roots:
        for path in root.rglob("*.jsonl"):
            try:
                info = path.stat()
            except OSError:
                continue
            if info.st_mtime >= since:
                jobs.append((info.st_size, str(path), client))
    return [(path, client) for _, path, client in sorted(jobs, reverse=True)]


def price_of(model, prices):
    known = [name for name in prices if model and (model == name or model.startswith(name + "-20"))]
    return prices[max(known, key=len)] if known else None


def analyse(sessions, prices, since):
    """Split cost into exclusive parts. Resumed sessions copy history, so each call counts once."""
    result = {"roles": {}, "parts": collections.Counter(), "kinds": {}, "commands": {}, "projects": collections.Counter(),
              "models": collections.Counter(), "unpriced": collections.Counter(), "calls": 0, "repeats": [0, 0.0],
              "back_to_back": {}, "over": collections.Counter(), "misses": 0,
              "waits": [0, 0.0, 0.0], "long_output": [0, 0.0]}
    seen_turns, seen_calls = set(), set()
    # The copy that started first keeps shared history.
    for session in sorted(sessions, key=lambda item: (item["turns"][0][1], len(item["turns"]))):
        turns, boundaries = session["turns"], set(session["compactions"])
        first = sum(turns[0][3:7])
        role = result["roles"].setdefault(session["role"], {"sessions": 0, "calls": 0, "cost": 0.0, "first": [],
                                                              "context": [], "parts": collections.Counter()})
        kinds = collections.defaultdict(set)
        for event in session["events"]:
            kinds[event[1]].add(event[3])
        counted, previous, last_kind, last_stamp = 0, 0, None, ""
        waits, wait_cost, five_minutes, one_hour = 0, 0.0, 0.0, 0.0
        for index, (key, stamp, model, fresh, write, hour, read, output) in enumerate(turns):
            context = fresh + write + hour + read
            before, previous = previous, context
            gap, last_stamp = seconds(last_stamp, stamp), stamp
            if key in seen_turns or stamp < since:
                seen_turns.add(key)
                continue
            seen_turns.add(key)
            price = price_of(model, prices)
            if not price:
                result["unpriced"][model or "unknown"] += context + output
                continue
            entering = fresh + write + hour
            paid = (fresh * price["input"] + write * price["write_5m"] + hour * price["write_1h"]) / 1e6
            missed = 0
            if index and index not in boundaries and min(before, context) - read > 0.5 * before > 5000:
                missed = min(entering, min(before, context) - read)
                result["misses"] += 1
            miss_cost = paid * missed / entering if entering else 0.0
            expired = min(missed, write) if 290 <= gap < 3600 else 0
            if expired:
                waits += 1
                wait_cost += miss_cost
            five_minutes += write * price["write_5m"] / 1e6
            one_hour += ((write - expired) * price["write_1h"] + expired * price["read"]) / 1e6
            start_read = min(first, read)
            parts = {"start": start_read * price["read"] / 1e6, "history": (read - start_read) * price["read"] / 1e6,
                     "new": 0.0, "miss": miss_cost, "output": output * price["output"] / 1e6}
            parts["start" if index == 0 else "new"] += paid - miss_cost
            cost = sum(parts.values())
            counted += 1
            result["parts"].update(parts)
            role["parts"].update(parts)
            role["cost"] += cost
            role["context"].append(context)
            result["models"][model] += cost
            result["projects"][session["project"]] += cost
            result["over"].update({limit: max(0, context - limit) * price["read"] / 1e6 for limit in (150000, 200000)
                                   if read > limit})
            label = next(iter(kinds[index])) if len(kinds[index]) == 1 else "several kinds" if kinds[index] else "text only"
            bucket = result["kinds"].setdefault(label, [0, 0.0])
            bucket[0] += 1
            bucket[1] += cost
            if label == last_kind and label not in ("text only", "several kinds"):
                pair = result["back_to_back"].setdefault(label, [0, 0.0])
                pair[0] += 1
                pair[1] += read * price["read"] / 1e6
            last_kind = label
        if not counted:
            continue
        result["waits"][0] += waits
        result["waits"][1] += wait_cost
        if waits > 1:
            result["waits"][2] += five_minutes - one_hour
        role["sessions"] += 1
        role["calls"] += counted
        role["first"].append(first)
        result["calls"] += counted
        commands, ends = set(), sorted(boundaries) + [len(turns)]
        for call_id, index, size, _, names, digest, _ in session["events"]:
            if call_id in seen_calls or turns[index][1] < since:
                seen_calls.add(call_id)
                continue
            seen_calls.add(call_id)
            price = price_of(turns[index][2], prices)
            if not price:
                continue
            # Written once, then read by every later call until the next compaction.
            carried = next(end for end in ends if end > index) - index - 1
            cost = size / 4 * (price["write_5m"] + price["read"] * carried) / 1e6
            if size > OUTPUT_LIMIT:
                result["long_output"][0] += 1
                result["long_output"][1] += cost * (size - OUTPUT_LIMIT) / size
            for name in names or ["other"]:
                row = result["commands"].setdefault(name, [0, 0.0, 0.0])
                row[0] += 1
                row[1] += size / 4 / max(1, len(names))
                row[2] += cost / max(1, len(names))
            if digest in commands and size > 400:
                result["repeats"][0] += 1
                result["repeats"][1] += cost
            commands.add(digest)
    result["roles"] = {name: role for name, role in result["roles"].items() if role["calls"]}
    return result


def seconds(first, second):
    try:
        start, end = (datetime.datetime.fromisoformat(text.replace("Z", "+00:00")) for text in (first, second))
        return (end - start).total_seconds()
    except (TypeError, ValueError):
        return 0


def middle(values, at=0.5):
    return sorted(values)[min(len(values) - 1, int(len(values) * at))] if values else 0


def public_name(name):
    """Hide names that can identify a private tool or server."""
    if name.startswith("mcp__"):
        return "MCP tool"
    known = name in READ or name.split()[0] in SUBCOMMANDS or name in ("python/node script", "local script", "other")
    return name if known or name in TOOLS else "other program"


def thousands(value):
    return f"{value / 1e6:.1f}M" if value >= 1e6 else f"{value / 1e3:.0f}k"


def render(result, days, reviewed, by_project=False, details=False, top=12):
    total = sum(result["parts"].values())
    if not total:
        return "No priced model calls in this period."

    def share(cost):
        return f"${cost:,.0f} ({100 * cost / total:.1f}%)"
    lines = [f"Last {days} days: {result['calls']:,} model calls, about ${total:,.0f} at API prices "
             f"({reviewed}). Not a bill.", "", "Who", "  role              sessions   calls  cost            start ctx  median ctx  p90 ctx"]
    for name, role in sorted(result["roles"].items(), key=lambda item: -item[1]["cost"]):
        lines.append(f"  {name:16} {role['sessions']:9,} {role['calls']:7,}  {share(role['cost']):15} "
                     f"{thousands(middle(role['first'])):>9} {thousands(middle(role['context'])):>11} "
                     f"{thousands(middle(role['context'], .9)):>8}")
    lines += ["", "What the cost is made of"]
    lines += [f"  {share(result['parts'][part]):17} {LABELS[part]}" for part in
              sorted(PARTS, key=lambda part: -result["parts"][part])]
    lines += ["", "What the calls did (whole cost of the call)"]
    lines += [f"  {share(cost):17} {count:7,}  {name}" for name, (count, cost) in
              sorted(result["kinds"].items(), key=lambda item: -item[1][1])]
    lines += ["", "Same kind of call back to back (context re-read that one combined call would avoid, at most)"]
    lines += [f"  {share(cost):17} {count:7,}  {name}" for name, (count, cost) in
              sorted(result["back_to_back"].items(), key=lambda item: -item[1][1])[:6]]
    outputs = {}
    for name, row in result["commands"].items():
        group = outputs.setdefault(name if details else public_name(name), [0, 0.0, 0.0])
        for position, value in enumerate(row):
            group[position] += value
    lines += ["", "Tool output that costs most while it stays in context"]
    lines += [f"  {share(cost):17} {count:7,}  {thousands(size):>7}  {name}" for name, (count, size, cost) in
              sorted(outputs.items(), key=lambda item: -item[1][2])[:top]]
    waits, long_output = result["waits"], result["long_output"]
    lines += ["", "Signals (upper bounds; they overlap, so do not add them)",
              f"  {result['misses']:,} calls rewrote most of their context (cache expiry, or a changed prefix).",
              f"  {waits[0]:,} of them came 5 to 60 minutes after the previous call: {share(waits[1])}. A one-hour cache, only in "
              f"sessions with two or more such waits, would have saved {share(waits[2])}.",
              f"  {long_output[0]:,} tool outputs passed {OUTPUT_LIMIT:,} characters; the excess cost {share(long_output[1])}.",
              f"  {result['repeats'][0]:,} exact repeats of a command in one session: {share(result['repeats'][1])}.",
              f"  Reading context beyond 150k: {share(result['over'][150000])}; beyond 200k: {share(result['over'][200000])}. "
              "Compaction has its own cost, not subtracted here."]
    lines += ["", "Models"] + [f"  {share(cost):17} {name}" for name, cost in result["models"].most_common(8)]
    if by_project:
        lines += ["", "Projects"]
        for index, (name, cost) in enumerate(result["projects"].most_common(8), 1):
            lines.append(f"  {share(cost):17} {name if details else f'project {index}'}")
    if result["unpriced"]:
        lines += ["", "Not priced: " + ", ".join(f"{name} ({thousands(tokens)} tokens)" for name, tokens in
                                                  result["unpriced"].most_common(5))]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--home", type=Path, default=Path.home())
    parser.add_argument("--project", help="only sessions whose folder contains this text")
    parser.add_argument("--exclude-project", action="append", default=[], help="skip folders containing this text")
    parser.add_argument("--by-project", action="store_true")
    parser.add_argument("--details", action="store_true", help="print project folders and private tool names")
    parser.add_argument("--jobs", type=int, default=min(8, os.cpu_count() or 1))
    args = parser.parse_args(argv)
    if args.days < 1 or args.jobs < 1:
        parser.error("--days and --jobs must be at least 1")
    book = json.loads(PRICES.read_text(encoding="utf-8"))
    start = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=args.days)
    jobs = discover(args.home, start.timestamp())
    if len(jobs) > 1 and args.jobs > 1:
        with ProcessPoolExecutor(args.jobs) as pool:
            sessions = list(pool.map(parse, jobs, chunksize=4))
    else:
        sessions = [parse(job) for job in jobs]
    sessions = [item for item in sessions if item and (not args.project or args.project in item["project"])
                and not any(text in item["project"] for text in args.exclude_project)]
    since = start.strftime("%Y-%m-%dT%H:%M:%S")
    print(render(analyse(sessions, book["models"], since), args.days, book["reviewed"], args.by_project, args.details))
    return 0


if __name__ == "__main__":
    sys.exit(main())
