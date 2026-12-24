#!/usr/bin/env python3
"""Check the README index, shelf artwork and Claude marketplace against the source; write only with --apply.

Every book in the artwork is a real skill: a longer name makes a taller book,
filled books are the keep-set, and outlined ones are found on demand.
"""
import sys

sys.dont_write_bytecode = True
import argparse
import json
import math
from pathlib import Path

try:
    from skill_metadata import manifests, source_skills
except ImportError:
    sys.exit("Install check dependencies with: python3 -m pip install -r setup/requirements-checks.txt")

# ink: installed core. line: on demand. found: the book a task pulls out. paper: bands on solid books.
THEMES = {
    "light": {"ink": "#1f3a44", "line": "#8496a0", "found": "#d9480f", "paper": "#ffffff"},
    "dark": {"ink": "#c9dbe0", "line": "#64777f", "found": "#ff8a4c", "paper": "#0d1117"},
}
FOUND = "database-migrations"
WIDTH, HEIGHT, MARGIN, BOARDS = 1200, 376, 20, (182, 368)


def load_groups(repo, names):
    data = json.loads((repo / "setup/catalog-groups.json").read_text(encoding="utf-8"))
    groups, requires = data["groups"], data["requires"]
    listed = [name for members in groups.values() for name in members]
    problems = [f"listed twice: {name}" for name in sorted({n for n in listed if listed.count(n) > 1})]
    problems += [f"not in any group: {name}" for name in sorted(set(names) - set(listed))]
    problems += [f"unknown skill: {name}" for name in sorted((set(listed) | set(requires)) - set(names))]
    if problems:
        raise ValueError("setup/catalog-groups.json: " + "; ".join(problems))
    return groups, requires


def index(groups, requires, core):
    lines = ["| Area | Skills |", "| --- | --- |"]
    for group, members in groups.items():
        cells = []
        for name in members:
            link = f"[{name}]({name}/SKILL.md)"
            cells.append((f"**{link}**" if name in core else link) + ("\\*" if name in requires else ""))
        lines.append(f"| {group} | {' · '.join(cells)} |")
    return "\n".join(lines)


def badge(count):
    return (f'<a href="CATALOG.md"><img alt="{count} skills" '
            f'src="https://img.shields.io/badge/skills-{count}-1f3a44"></a>')


def spine(name, x, base, width, height, core, colors):
    """One book. Bands echo the words in the skill name, so no two groups look alike."""
    found = name == FOUND
    top = base - height - (34 if found else 0)  # pulled up: the one skill this task needs
    solid = found or name in core
    fill = colors["found"] if found else colors["ink"]
    band = colors["paper"] if solid else colors["line"]
    if solid:
        body = f'<rect x="{x:.1f}" y="{top:.1f}" width="{width:.1f}" height="{height:.1f}" rx="2" fill="{fill}"/>'
    else:
        body = (f'<rect x="{x + 1:.1f}" y="{top + 1:.1f}" width="{width - 2:.1f}" height="{height - 1:.1f}" rx="2" '
                f'fill="none" stroke="{colors["line"]}" stroke-width="2"/>')
    words = min(name.count("-") + 1, 4)
    bands = "".join(f'<path d="M{x + 5:.1f} {top + 13 + 6 * i:.1f}h{width - 10:.1f}" stroke="{band}" '
                    f'stroke-width="2"/>' for i in range(words))
    return body + bands


def row(groups, core, colors, base):
    """Fill one board edge to edge; the last book of each group leans on its neighbours."""
    lean, group_gap, gap = 7, 40.0, 2.0
    names = [name for members in groups for name in members]
    units = {name: 1 + 0.16 * (len(name) % 4) for name in names}
    usable = WIDTH - 2 * MARGIN - group_gap * len(groups) - gap * len(names)
    unit = usable / sum(units.values())
    parts, x = [], float(MARGIN)
    for members in groups:
        for position, name in enumerate(members):
            width, height = unit * units[name], 74 + 2.4 * len(name)
            drawn = spine(name, x, base, width, height, core, colors)
            if position == len(members) - 1 and name != FOUND:
                # Rotate about the bottom-right corner, then slide until the top edge meets the row.
                slide = height * math.sin(math.radians(lean)) + 1
                drawn = f'<g transform="translate({slide:.1f} 0) rotate(-{lean} {x:.1f} {base})">{drawn}</g>'
            parts.append(drawn)
            x += width + gap
        x += group_gap
    parts.append(f'<rect x="0" y="{base}" width="{WIDTH}" height="7" rx="1" fill="{colors["ink"]}"/>')
    return parts


def shelf(groups, core, theme):
    members = list(groups.values())
    # Split where the two boards hold the most similar number of books.
    total = sum(map(len, members))
    half = min(range(1, len(members)), key=lambda i: abs(total - 2 * sum(map(len, members[:i])))) \
        if len(members) > 1 else 1
    parts = []
    for board, base in ((members[:half], BOARDS[0]), (members[half:], BOARDS[1])):
        if board:
            parts += row(board, core, THEMES[theme], base)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" '
            f'aria-label="Two shelves with one book per skill">\n'
            f"<!-- Generated by setup/build_readme.py -->\n" + "\n".join(parts) + "\n</svg>\n")


def replace(text, marker, content):
    start, end = f"<!-- {marker}:start -->", f"<!-- {marker}:end -->"
    if text.count(start) != 1 or text.count(end) != 1 or text.index(start) > text.index(end):
        raise ValueError(f"README.md needs exactly one {start} ... {end} pair")
    head, tail = text.split(start)[0], text.split(end)[1]
    return f"{head}{start}\n{content}\n{end}{tail}"


def marketplace(text, areas, groups):
    """One Claude plugin per area, reading the root folders, so no skill is duplicated in the repository.

    The frontend area is left to the hand-written caio-frontend package, which other clients use too.
    """
    data = json.loads(text)
    data["plugins"] = [entry for entry in data["plugins"] if entry["source"] != "./"]
    for area, title in areas.items():
        if area != "frontend":
            members = groups[title]
            data["plugins"].append({"name": f"caio-{area}", "source": "./", "strict": False,
                                    "description": f"{title}: {', '.join(members)}",
                                    "skills": [f"./{name}" for name in members]})
    return json.dumps(data, indent=2) + "\n"


def render(repo):
    names = [path.name for path in source_skills(repo)]
    groups, requires = load_groups(repo, names)
    core = set(manifests(repo)["codex-keep"])
    readme = (repo / "README.md").read_text(encoding="utf-8")
    readme = replace(readme, "skill-count", badge(len(names)))
    readme = replace(readme, "skill-index", index(groups, requires, core))
    files = {"README.md": readme}
    plugins = repo / ".claude-plugin/marketplace.json"
    if plugins.is_file():
        areas = json.loads((repo / "setup/catalog-groups.json").read_text(encoding="utf-8")).get("areas", {})
        if set(areas.values()) != set(groups):
            raise ValueError("setup/catalog-groups.json: every group needs exactly one area")
        files[".claude-plugin/marketplace.json"] = marketplace(plugins.read_text(encoding="utf-8"), areas, groups)
    for theme in THEMES:
        files[f"assets/shelf-{theme}.svg"] = shelf(groups, core, theme)
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    repo = args.repo.resolve()
    try:
        stale = []
        for name, content in render(repo).items():
            target = repo / name
            if target.is_symlink():
                raise ValueError(f"refusing symlink: {name}")
            if not target.exists() or target.read_text(encoding="utf-8") != content:
                stale.append(name)
                if args.apply:
                    target.parent.mkdir(exist_ok=True)
                    target.write_text(content, encoding="utf-8")
    except (OSError, ValueError, KeyError) as error:
        parser.exit(2, f"Cannot build README index: {error}\n")
    if stale and not args.apply:
        print("Stale: " + ", ".join(stale) + "; regenerate with python3 setup/build_readme.py --apply")
        return 1
    print("Generated " + ", ".join(stale) if stale else "README index, artwork and Claude marketplace match the source")
    return 0


if __name__ == "__main__":
    sys.exit(main())
