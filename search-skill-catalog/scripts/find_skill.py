#!/usr/bin/env python3
"""Search a local skill library and print the SKILL.md files that fit a task.

Standard library only. Read-only, offline, and live: it reads SKILL.md files on
every run, so there is no index to regenerate and nothing to go stale.

  find_skill.py "gitlab pipeline runs twice on merge requests"
  find_skill.py --name kubectl-workflows
  find_skill.py --list
  find_skill.py --hook      # UserPromptSubmit hook for Claude Code and Codex

Library lookup order: --library, $AGENT_SKILLS_LIBRARY, the checkout this script
really lives in (symlinks resolved), then the checkout that setup/install.py
recorded when this skill was installed as a copy.
"""
import argparse
import json
import math
import os
import re
import sys
import unicodedata
from pathlib import Path

STATE = ".local/state/caiolombello-skills"
SELF = "search-skill-catalog"
FIELD_WEIGHTS = {"name": 3.0, "description": 2.0, "triggers": 1.0, "body": 0.1}
STOP = set("""a an and any are as at be before but by can do does for from has have how i if in into is it its me
my new no not of on or our so such that the their them then there these this to up use used user using was we what
when where which who why will with you your after about only should would just
ao aos com como da das de dela dele dos e ela ele em entre era essa esse esta este eu foi isso ja mais mas me meu
minha muito na nas nem nos num numa o os ou para pela pelo por pra qual quando que quero se sem ser seu so sobre sua
ta tem um uma vc voce""".split())
# Sentences that say what a skill is NOT for would rank it for exactly the wrong task.
NEGATIVE = re.compile(r"^(?:not|never|avoid|do not|don't|for .{0,80}\buse\b)", re.IGNORECASE)


# Hook limits: a hint costs context on every prompt, so silence beats a weak guess.
HOOK_LIMIT, HOOK_SCORE, HOOK_CHARS, HOOK_DESCRIPTION = 3, 4.0, 1500, 200
HOOK_TERMS = 12  # Scores add up per term, so prompts longer than this need a higher score.
ALIASES = Path(__file__).resolve().parents[1] / "assets/aliases.json"


class LibraryError(Exception):
    pass


def frontmatter(text):
    """Return (name, description, body). Handles plain, quoted and folded scalars."""
    parts = re.split(r"^---[ \t]*$", text, maxsplit=2, flags=re.MULTILINE)
    if len(parts) != 3 or parts[0].strip():
        return None
    values, key = {}, None
    for line in parts[1].splitlines():
        match = re.match(r"([A-Za-z][\w-]*):(?:[ \t]+(.*))?$", line)
        if match:
            key = match.group(1)
            value = (match.group(2) or "").strip()
            values[key] = [] if re.fullmatch(r"[>|][+-]?\d*", value) else [value]
        elif key and line[:1] in (" ", "\t"):
            values[key].append(line.strip())
    flat = {}
    for key, lines in values.items():
        value = " ".join(part for part in lines if part)
        if len(value) > 1 and value[0] == value[-1] == '"':
            value = value[1:-1].replace('\\"', '"').replace("\\\\", "\\")
        elif len(value) > 1 and value[0] == value[-1] == "'":
            value = value[1:-1].replace("''", "'")
        flat[key] = value
    if not flat.get("name") or not flat.get("description"):
        return None
    return flat["name"], flat["description"], parts[2]


def load(library):
    skills = []
    for path in sorted(library.glob("*/SKILL.md")):
        if path.parent.name.startswith("."):
            continue
        try:
            parsed = frontmatter(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            parsed = None
        if not parsed:
            print(f"warning: skipped unreadable {path}", file=sys.stderr)
            continue
        name, description, body = parsed
        section = re.search(r"^##+ When to use\s*$(.*?)(?=^##+ |\Z)", body, re.MULTILINE | re.DOTALL | re.IGNORECASE)
        skills.append({"name": name, "description": description, "path": str(path),
                       "triggers": section.group(1) if section else "", "body": body})
    return skills


def is_library(folder):
    """A checkout keeps its catalog tooling beside the skills; an install root does not."""
    return (folder / "setup/skill_metadata.py").is_file() and any(folder.glob("*/SKILL.md"))


def recorded_checkout(skill_folder, home):
    """The checkout setup/install.py copied this skill from, read from its journal."""
    state = home / STATE
    try:
        installed = json.loads((state / "installed.json").read_text(encoding="utf-8"))
        transaction = installed[str(skill_folder)]["transaction"]
        if not re.fullmatch(r"[a-f0-9]{32}", transaction):
            return None
        journal = json.loads((state / "transactions" / (transaction + ".json")).read_text(encoding="utf-8"))
        for operation in journal["operations"]:
            if operation["target"] == str(skill_folder):
                return Path(operation["source"]).parent
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return None


def find_library(explicit=None, script=None, home=None):
    script, home = Path(script or __file__), Path(home or Path.home())
    chosen = explicit or os.environ.get("AGENT_SKILLS_LIBRARY")
    if chosen:
        folder = Path(chosen).expanduser().resolve()
        if not any(folder.glob("*/SKILL.md")):
            raise LibraryError(f"no */SKILL.md under {folder}")
        return folder
    checkout = script.resolve().parents[2]
    if is_library(checkout):
        return checkout
    # A copied install: match the recorded target with and without aliases resolved.
    for folder in dict.fromkeys((Path(os.path.abspath(script)).parents[1], script.resolve().parents[1])):
        source = recorded_checkout(folder, home)
        if source and is_library(source):
            return source
    raise LibraryError("skill library not found; pass --library PATH or set AGENT_SKILLS_LIBRARY to your checkout")


def stem(word):
    for suffix, keep in (("ization", 4), ("ations", 4), ("ation", 4), ("ments", 4), ("ment", 4), ("ings", 4),
                         ("ing", 4), ("ies", 3), ("ied", 3), ("ers", 4), ("er", 4), ("ed", 4), ("es", 4),
                         ("e", 4), ("s", 3), ("y", 4)):
        if word.endswith(suffix) and len(word) - len(suffix) >= keep and not word.endswith("ss"):
            return word[:-len(suffix)]
    return word


def words(text):
    folded = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    return [word for word in re.findall(r"[a-z0-9]+", folded) if word not in STOP and len(word) > 1]


def tokens(text):
    return [stem(word) for word in words(text)]


def query_tokens(query):
    """Skills are written in English; add the English term for common words of other languages."""
    try:
        aliases = json.loads(ALIASES.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        aliases = {}
    wanted = set()
    for word in words(query):
        translated = [table[word] for table in aliases.values() if word in table]
        wanted.update(tokens(" ".join(translated)) if translated else [stem(word)])
    return wanted


def positive(text):
    return " ".join(part for part in re.split(r"(?<=[.;])\s+", text) if not NEGATIVE.match(part.strip()))


def term_counts(skill):
    """Weighted terms of one skill, computed once per loaded skill."""
    if "counts" not in skill:
        counts = {}
        for field, weight in FIELD_WEIGHTS.items():
            for token in tokens(positive(skill[field])):
                counts[token] = counts.get(token, 0) + weight
        skill["counts"] = counts
    return skill["counts"]


def rank(skills, query):
    """BM25 over weighted fields, so a rare word in a name beats a common one in prose."""
    documents = [term_counts(skill) for skill in skills]
    if not documents:
        return []
    lengths = [sum(counts.values()) for counts in documents]
    average = sum(lengths) / len(lengths) or 1
    wanted = query_tokens(query)
    idf = {}
    for token in wanted:
        containing = sum(token in counts for counts in documents)
        idf[token] = math.log(1 + (len(documents) - containing + 0.5) / (containing + 0.5))
    scored = []
    for skill, counts, length in zip(skills, documents, lengths):
        score = 0.0
        for token in wanted:
            frequency = counts.get(token)
            if frequency:
                score += idf[token] * frequency * 2.2 / (frequency + 1.2 * (0.4 + 0.6 * length / average))
        if score:
            scored.append((score, skill))
    return sorted(scored, key=lambda item: (-item[0], item[1]["name"]))


def suggest(skills, prompt):
    """Skills worth a hint for a whole prompt, which unlike a query can be long and off topic."""
    prompt = prompt[:HOOK_CHARS]
    needed = HOOK_SCORE * max(1, len(query_tokens(prompt)) / HOOK_TERMS) ** 0.75
    return [skill for score, skill in rank(skills, prompt)[:HOOK_LIMIT] if score >= needed]


def hook(stream, library=None, script=None, home=None):
    """Suggest skills for a submitted prompt. Never blocks it: any problem means no hint."""
    try:
        prompt = json.load(stream)["prompt"].strip()
        # Slash commands and injected notifications are not requests to search for.
        if not prompt or prompt[0] in "/<":
            return ""
        script = Path(script or __file__)
        source = find_library(library, script, home)
        # Skills installed next to this one are already in the client's own list.
        installed = Path(os.path.abspath(script)).parents[2]
        skills = [skill for skill in load(source) if skill["name"] != SELF
                  and (installed == source or not (installed / skill["name"] / "SKILL.md").is_file())]
        found = suggest(skills, prompt)
    except Exception:  # noqa: BLE001 - a hint must never break the user's prompt
        return ""
    if not found:
        return ""
    lines = [f"- {skill['name']}: {skill['description'][:HOOK_DESCRIPTION]} ({skill['path']})" for skill in found]
    return ("Skills in the user's library that are not installed but may fit this request. If one matches the "
            "subject, read its SKILL.md in full before answering; otherwise ignore this list.\n" + "\n".join(lines))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("query", nargs="*", help="the task in English: action, tool, artifact, symptom")
    parser.add_argument("--name", help="show one skill by exact name")
    parser.add_argument("--list", action="store_true", help="list every skill name, for when a search misses")
    parser.add_argument("--limit", type=int, default=6)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--hook", action="store_true", help="read a hook event on stdin and print a hint, if any")
    parser.add_argument("--library", help="skill library checkout")
    args = parser.parse_args(argv)
    query = " ".join(args.query).strip()
    if sum(map(bool, (query, args.name, args.list, args.hook))) != 1:
        parser.error("give a query, --name NAME, --list, or --hook")
    if args.limit < 1:
        parser.error("--limit must be at least 1")
    if args.hook:
        hint = hook(sys.stdin, args.library)
        if hint:
            print(hint)
        return 0
    try:
        library = find_library(args.library)
    except LibraryError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    skills = [skill for skill in load(library) if skill["name"] != SELF]
    if args.list:
        found = skills
    elif args.name:
        found = [skill for skill in skills if skill["name"] == args.name]
    else:
        found = [skill for _, skill in rank(skills, query)[:args.limit]]
    if args.json:
        print(json.dumps([{key: skill[key] for key in ("name", "description", "path")} for skill in found], indent=2))
    elif args.list:
        print(f"{len(found)} skills in {library}\n" + ", ".join(skill["name"] for skill in found))
    else:
        for skill in found:
            print(f"{skill['name']}\n  {skill['description']}\n  {skill['path']}")
    if not found:
        print("no match; rephrase in English or use --list", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
