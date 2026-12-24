"""Find skills worth installing: list, recommend and the guided setup of install.py.

Read-only and offline. The recommendation uses fixed rules from signals.json, so the
same machine and project always give the same answer, and each one carries its reason.
"""
import fnmatch
import importlib.util
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", "target", "vendor", ".terraform"}
MAX_FILES = 20000
ASKED_SCORE = 1.0
INSTALLED = {"current", "outdated", "edited", "linked", "linked-elsewhere", "source-removed"}


def load_search(repo):
    """Reuse the search and frontmatter reader that ship with search-skill-catalog."""
    path = repo / "search-skill-catalog/scripts/find_skill.py"
    spec = importlib.util.spec_from_file_location("find_skill", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def catalog(repo):
    data = json.loads((repo / "setup/catalog-groups.json").read_text(encoding="utf-8"))
    area_of = {name: area for area, title in data["areas"].items() for name in data["groups"][title]}
    skills = {}
    for skill in load_search(repo).load(repo):
        name = skill["name"]
        folder = repo / name
        skills[name] = {
            "name": name, "area": area_of.get(name), "description": skill["description"],
            "needs": data["requires"].get(name), "note": data["notes"].get(name),
            "scripts": (folder / "scripts").is_dir(), "path": skill["path"],
        }
    return data["areas"], skills


def short(text, limit=150):
    """The first sentence of a description, for people reading a terminal."""
    first = re.split(r"(?<=[.])\s", text, maxsplit=1)[0]
    return first if len(first) <= limit else first[:limit].rsplit(" ", 1)[0] + "…"


def project_files(project):
    """Relative paths of project files; git decides what is ignored when it can."""
    try:
        done = subprocess.run(["git", "-C", str(project), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                              capture_output=True, timeout=20)
        if done.returncode == 0:
            names = done.stdout.decode("utf-8", "surrogateescape").split("\0")
            return [name for name in names if name][:MAX_FILES]
    except (OSError, subprocess.TimeoutExpired):
        pass
    found = []
    for folder, folders, names in os.walk(project):
        folders[:] = sorted(name for name in folders if name not in SKIP_DIRS)
        for name in sorted(names):
            found.append((Path(folder) / name).relative_to(project).as_posix())
            if len(found) >= MAX_FILES:
                return found
    return found


def recommend(installer, home, project=None, needs=()):
    """Skills with reasons, strongest first: asked for, seen in the project, tool present, starter."""
    repo = installer.REPO
    _, skills = catalog(repo)
    signals = json.loads((repo / "setup/signals.json").read_text(encoding="utf-8"))
    picks, unmatched = {}, []

    def add(name, basis, why):
        if name in skills:
            entry = picks.setdefault(name, {"basis": basis, "why": []})
            if why not in entry["why"]:
                entry["why"].append(why)
    search = load_search(repo)
    library = [skill for skill in search.load(repo) if skill["name"] in skills]
    for need in needs or []:
        # The person asked, so a weaker match is worth showing than in the automatic hook.
        scored = search.rank(library, need)[:4]
        found = [skill for score, skill in scored if score >= max(ASKED_SCORE, 0.55 * scored[0][0])]
        for skill in found:
            add(skill["name"], "asked", f"matches \"{need}\"")
        if not found:
            unmatched.append(need)
    if project:
        if not project.is_dir():
            raise ValueError(f"Project folder not found: {project}")
        files = project_files(project)
        for rule in signals["files"]:
            hit = next((name for name in files for pattern in rule["match"]
                        if fnmatch.fnmatchcase(name if "/" in pattern else name.rsplit("/", 1)[-1], pattern)), None)
            if hit:
                for name in rule["skills"]:
                    add(name, "project", f"project has {hit}")
    for command, names in signals["commands"].items():
        if shutil.which(command):
            for name in names:
                add(name, "tool", f"{command} is installed")
    for name in signals["starter"]["skills"]:
        add(name, "starter", signals["starter"]["why"])
    roots = installer.status(home, home / ".local/state/caiolombello-skills")
    order = ["asked", "project", "tool", "starter"]
    result = []
    for name, pick in sorted(picks.items(), key=lambda item: order.index(item[1]["basis"])):
        have = [root["path"] for root in roots if root["skills"].get(name) in INSTALLED]
        other = [root["path"] for root in roots if root["skills"].get(name) == "other"]
        result.append({**skills[name], **pick, "installed_in": have, "same_name_from_elsewhere_in": other})
    linked = sorted({checkout for root in roots for checkout in root["linked_to"]})
    return {"clients": installer.detect(home), "linked_to": linked, "suggestions": result, "no_match_for": unmatched}


def describe(skill, number=None):
    label = f"{number:>3}. " if number else "  "
    lines = [f"{label}{skill['name']}: {short(skill['description'])}"]
    pad = " " * (len(label) + 2)
    if skill.get("why"):
        lines.append(f"{pad}why: {'; '.join(skill['why'])}")
    if skill["needs"]:
        lines.append(f"{pad}needs: {skill['needs']}")
    if skill["note"]:
        lines.append(f"{pad}note: {skill['note']}")
    if skill.get("installed_in"):
        lines.append(f"{pad}already installed")
    elif skill.get("same_name_from_elsewhere_in"):
        lines.append(f"{pad}a different skill with this name is already there; it would not be replaced")
    return "\n".join(lines)


def show_list(installer, args, home):
    titles, skills = catalog(installer.REPO)
    unknown = [area for area in args.area or [] if area not in titles]
    if unknown:
        raise ValueError(f"Unknown area: {', '.join(unknown)}. Choose from: {', '.join(titles)}")
    chosen = [skill for skill in skills.values() if not args.area or skill["area"] in args.area]
    for area, title in [*titles.items(), (None, "Only in this checkout")]:
        members = [skill for skill in chosen if skill["area"] == area]
        if members:
            print(f"\n{title} (--area {area})" if area else f"\n{title}")
            for skill in members:
                print(describe(skill) if args.area else f"  {skill['name']}")
    if not args.area:
        print("\nAdd --area NAME to read descriptions.")
    keep = ("name", "area", "description", "needs", "note", "scripts", "path")
    return {"areas": titles, "skills": [{key: skill[key] for key in keep} for skill in chosen]}


def show_recommendations(installer, args, home):
    project = args.project.expanduser().resolve() if args.project else None
    result = recommend(installer, home, project, args.need)
    print("Clients found: " + (", ".join(result["clients"]) or "none"))
    for checkout in result["linked_to"]:
        print(f"Existing links go to {checkout}; add more from there with --link")
    for skill in result["suggestions"]:
        print(describe(skill))
    for need in result["no_match_for"]:
        print(f"No clear match for \"{need}\"; try other words in English, or --list.")
    print("\nRules only see files, commands and words. Drop what does not fit how you work.")
    print("Preview an install with: --provider auto --skill NAME [--skill NAME ...]")
    return result


def parse_choice(text, count):
    """Turn "1 3-5, 8" into indexes; raises ValueError on anything else."""
    chosen = []
    for part in re.split(r"[\s,]+", text.strip()):
        match = re.fullmatch(r"(\d+)(?:-(\d+))?", part)
        if not match:
            raise ValueError(f"not a number: {part}")
        first, last = int(match[1]), int(match[2] or match[1])
        if not 1 <= first <= last <= count:
            raise ValueError(f"out of range: {part}")
        chosen += range(first - 1, last)
    return list(dict.fromkeys(chosen))


def guided(installer, args, home, ask=input):
    """Interactive setup: look, choose, preview, confirm. Nothing is written before the last yes."""
    print("Skills for your coding agent. Nothing is written until you confirm the preview.\n")
    args.guided = True
    clients = installer.detect(home)
    if clients:
        print("Clients found: " + ", ".join(clients))
        args.provider = ["auto"]
    else:
        print("No client found. Known clients: " + ", ".join(installer.PROVIDERS))
        name = ask("Which one do you use? ").strip()
        if name not in installer.PROVIDERS:
            raise ValueError(f"Unknown client: {name or 'none'}")
        args.provider = [name]
    here = Path.cwd().resolve()
    inside = here == installer.REPO or installer.REPO in here.parents
    default = None if inside or here == home else here
    answer = ask(f"Project folder to look at [{default or 'skip'}]: ").strip()
    project = Path(answer).expanduser().resolve() if answer else default
    need = ask("What do you want help with, in English? (Enter to skip): ").strip()
    result = recommend(installer, home, project, [need] if need else [])
    options = [skill for skill in result["suggestions"]
               if not skill["installed_in"] and not skill["same_name_from_elsewhere_in"]]
    if not options:
        print("\nEverything suggested is already installed. See the rest with --list.")
        return {"applied": False}
    print()
    for number, skill in enumerate(options, 1):
        print(describe(skill, number))
    while True:
        answer = ask("\nInstall which? Numbers such as 1 3-5, \"all\", or Enter to quit: ").strip().lower()
        if not answer:
            print("Nothing written.")
            return {"applied": False}
        try:
            chosen = range(len(options)) if answer == "all" else parse_choice(answer, len(options))
            break
        except ValueError as error:
            print(error)
    args.skill = [options[index]["name"] for index in chosen]
    print("\nPreview:")
    preview = installer.execute(args, home)
    if ask("\nWrite these changes? [y/N] ").strip().lower() not in ("y", "yes"):
        print("Nothing written.")
        return preview
    args.apply = True
    return installer.execute(args, home)
