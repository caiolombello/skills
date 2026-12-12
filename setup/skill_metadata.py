"""Read source metadata without importing or executing skill payloads."""
import os
import re
from pathlib import Path
import subprocess

import yaml

NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
FIELDS = {"name", "description", "license", "allowed-tools", "metadata", "compatibility"}


def git_ignored(repo, names):
    """Top-level folder names in ``repo`` that git ignores; None outside a git work tree.

    The user's global excludes file is disabled so local results match CI;
    .gitignore and .git/info/exclude still apply. Both the folder and its SKILL.md
    are asked about, so patterns such as ``name/*`` or ``/name/**`` count as well.
    A checkout that git cannot inspect is an error: a private skill must never be
    treated as public because the question could not be answered.
    """
    if not names:
        return set()

    def git(*args, **options):
        return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, **options)
    try:
        inside = git("rev-parse", "--is-inside-work-tree")
    except OSError:
        inside = None
    if inside is None or inside.returncode or inside.stdout.strip() != "true":
        if (repo / ".git").exists():
            raise ValueError(f"git cannot inspect {repo}; gitignored (private) skills cannot be told apart")
        return None
    paths = [path for name in names for path in (name, name + "/SKILL.md")]
    result = git("-c", "core.excludesFile=" + os.devnull, "check-ignore", "-z", "--stdin",
                 input="\0".join(paths) + "\0")
    # check-ignore exits 1 when nothing is ignored; anything else must not pass silently.
    if result.returncode not in (0, 1):
        raise ValueError("git check-ignore failed: " + result.stderr.strip())
    return {path.split("/", 1)[0] for path in result.stdout.split("\0") if path}


def source_skills(repo, public=True):
    """Skill folders at the repository top; public excludes gitignored (private) folders."""
    skills = [p for p in sorted(repo.iterdir()) if not p.name.startswith(".")
              and (p / "SKILL.md").exists()]
    if public:
        hidden = git_ignored(repo, [p.name for p in skills])
        if hidden:
            skills = [p for p in skills if p.name not in hidden]
    return skills


def metadata(skill):
    if not (skill / "SKILL.md").is_file():
        raise ValueError("SKILL.md must be a regular file")
    text = (skill / "SKILL.md").read_text(encoding="utf-8")
    parts = re.split(r"^---\s*$", text, maxsplit=2, flags=re.MULTILINE)
    if len(parts) != 3 or parts[0].strip():
        raise ValueError("SKILL.md must start with YAML frontmatter")
    try:
        data = yaml.safe_load(parts[1])
    except yaml.YAMLError as error:
        raise ValueError("invalid or unsupported YAML frontmatter") from error
    if not isinstance(data, dict):
        raise ValueError("frontmatter must be a mapping")
    if any(not isinstance(key, str) for key in data):
        raise ValueError("frontmatter keys must be strings")
    name, description = data.get("name"), data.get("description")
    if (not isinstance(name, str) or len(name) > 64 or not NAME.fullmatch(name)
            or name != skill.name):
        raise ValueError("name must match the kebab-case folder (max 64 characters)")
    if (not isinstance(description, str) or not description.strip()
            or len(description) > 1024 or "<" in description or ">" in description):
        raise ValueError("description must be a nonempty string, max 1024 characters, without angle brackets")
    if set(data) - FIELDS:
        raise ValueError("unsupported frontmatter fields: " + ", ".join(sorted(set(data) - FIELDS)))
    return data


def manifests(repo):
    """Public profiles only. Private/local selections are deliberately excluded."""
    folder = repo / "install-manifests"
    if folder.is_symlink():
        raise ValueError(f"profile directory is a symlink: {folder}")
    if not folder.exists():
        return {}
    result = {}
    for path in sorted(folder.glob("*.txt")):
        if ".local" in path.name:
            continue
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"profile must be a regular file: {path}")
        result[path.stem] = [line.split("#", 1)[0].strip()
                             for line in path.read_text(encoding="utf-8").splitlines()
                             if line.split("#", 1)[0].strip()]
    return result
