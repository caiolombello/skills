#!/usr/bin/env python3
"""Selective, offline Agent Skills installer. Python 3.9+, standard library only.

  install.py                                    guided setup, in a terminal
  install.py --recommend --project DIR          what fits this machine and project
  install.py --list                             every skill, by area
  install.py --provider auto --skill NAME       preview; add --apply to write
  install.py --status                           what is installed, linked or outdated
  install.py --update                           preview updates of installed copies
  install.py --uninstall --skill NAME           preview removal; undo with --rollback

Everything previews by default and works offline. Add --json for machine-readable
output on stdout. Exit codes: 0 done, 1 refused with nothing written, 2 wrong usage.
"""
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import sys
import uuid

PROVIDERS = {
    "codex": ".agents/skills",
    "claude": ".claude/skills",
    "opencode": ".config/opencode/skills",
    "gemini": ".gemini/skills",
    "kiro": ".kiro/skills",
    "cursor": ".cursor/skills",
    "antigravity": ".gemini/config/skills",
    "antigravity-cli": ".gemini/antigravity-cli/skills",
}
# Clients that also read ~/.agents/skills. One copy there serves all of them.
SHARED = ("codex", "opencode", "gemini", "cursor")
# How to tell that a client is present: a command, or a folder it creates.
CLIENTS = {
    "claude": (("claude",), (".claude",)),
    "codex": (("codex",), (".codex",)),
    "opencode": (("opencode",), (".config/opencode",)),
    "gemini": (("gemini",), (".gemini/settings.json",)),
    "cursor": (("cursor", "cursor-agent"), (".cursor",)),
    "kiro": (("kiro", "kiro-cli"), (".kiro",)),
    "antigravity": (("antigravity",), (".gemini/config",)),
    "antigravity-cli": ((), (".gemini/antigravity-cli",)),
}
REPO = Path(__file__).resolve().parents[1]
NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
# Two rules, on purpose.
#
# Source trees (the checkout, the generated bundle): anything with these names is
# development residue and never payload, so it is not copied or fingerprinted.
IGNORED_NAMES = ("__pycache__", ".DS_Store", "node_modules")
IGNORED_SUFFIXES = (".pyc",)
IGNORE = shutil.ignore_patterns(*IGNORED_NAMES, *("*" + s for s in IGNORED_SUFFIXES))
# Installed copies: only what merely running a skill creates is tolerated, so
# normal use cannot block updates or rollback. Everything else found there,
# including node_modules or a stray *.pyc, is the user's content: it counts as a
# local edit, blocks the operation and is preserved. Backups are always complete.
CACHE_DIR, CACHE_SUFFIX, OS_METADATA = "__pycache__", ".pyc", ".DS_Store"


def ignored(name):
    """Source rule: True for a file or folder name that is never payload."""
    return name in IGNORED_NAMES or name.endswith(IGNORED_SUFFIXES)


def cache(child):
    """Installed-copy rule: an interpreter cache folder holding only *.pyc, or .DS_Store."""
    if child.is_symlink():
        return False
    if child.name == OS_METADATA:
        return child.is_file()
    if child.name == CACHE_DIR and child.is_dir():
        return all(entry.name.endswith(CACHE_SUFFIX) and entry.is_file() and not entry.is_symlink()
                   for entry in child.iterdir())
    return False


def walk(path, source=False):
    """Yield descendants without following symlinks; skip non-payload (see rules above)."""
    for child in sorted(path.iterdir()):
        if ignored(child.name) if source else cache(child):
            continue
        yield child
        if child.is_dir() and not child.is_symlink():
            yield from walk(child, source)


def normalize(snapshot):
    """Apply the installed-copy rule to a recorded snapshot (records may predate it)."""
    if not (isinstance(snapshot, dict) and snapshot.get("kind") == "directory"
            and isinstance(snapshot.get("files"), dict)):
        return snapshot
    files = snapshot["files"]
    regular = lambda entry: isinstance(entry, dict) and "sha256" in entry
    drop = set()
    for name, entry in files.items():
        if not isinstance(name, str):
            continue
        last = name.rsplit("/", 1)[-1]
        if last == OS_METADATA and regular(entry):
            drop.add(name)
        elif last == CACHE_DIR and isinstance(entry, dict) and entry.get("directory"):
            inside = [key for key in files if isinstance(key, str) and key.startswith(name + "/")]
            if all("/" not in key[len(name) + 1:] and key.endswith(CACHE_SUFFIX) and regular(files[key])
                   for key in inside):
                drop.update([name, *inside])
    return dict(snapshot, files={name: entry for name, entry in files.items() if name not in drop})


def fingerprint(path, source=False):
    """Snapshot a tree without following symlinks (including broken links)."""
    if path.is_symlink():
        return {"kind": "symlink", "target": os.readlink(path)}
    if not path.exists():
        return {"kind": "absent"}
    if not path.is_dir():
        return {"kind": "file", "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    files = {}
    for child in walk(path, source):
        rel = child.relative_to(path).as_posix()
        if child.is_symlink():
            files[rel] = {"link": os.readlink(child)}
        elif child.is_file():
            files[rel] = {"sha256": hashlib.sha256(child.read_bytes()).hexdigest()}
        elif child.is_dir():
            files[rel] = {"directory": True}
        else:
            raise ValueError(f"Unsupported special file: {child}")
    return {"kind": "directory", "files": files}


def read_json(path, default):
    return json.loads(path.read_text()) if path.exists() else default


def save_json(path, data):
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n")
    temporary.replace(path)


def remove(path):
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.exists():
        shutil.rmtree(path)


def bounded(path, home):
    resolved = path.resolve()
    if resolved != home and home not in resolved.parents:
        raise ValueError(f"Destination escapes selected home: {path}")
    return resolved


def check_state_paths(state, journal=None):
    """Refuse aliases on state paths this run can read or write.

    Checks ancestors, top-level state entries (installed.json, its temporary file,
    lock, backups, transactions) and, for a rollback, only that transaction's
    journal and backup tree, so the cost does not grow with backup history.
    """
    for path in [state, *state.parents]:
        if path.is_symlink():
            raise ValueError(f"State path contains symlink: {path}")
    if not state.exists():
        return
    paths = list(state.iterdir())
    if journal:
        name = journal + ".json"
        backup = state / "backups" / journal
        paths += [state / "transactions" / name, state / "transactions" / (name + ".tmp"), backup]
        if backup.is_dir() and not backup.is_symlink():
            paths += list(backup.rglob("*"))
    for path in paths:
        if path.is_symlink():
            raise ValueError(f"State contains symlink: {path}")


def native_target(value, home, strict=True):
    """Validate a recorded target; strict also requires its root to be unaliased now."""
    if not isinstance(value, str):
        raise ValueError("Invalid target")
    target = Path(value)
    if (not target.is_absolute() or str(target) != value or
            not NAME.fullmatch(target.name) or
            target.parent not in {home / p for p in PROVIDERS.values()} or
            (strict and bounded(target.parent, home) != target.parent)):
        raise ValueError(f"Invalid native skill target: {value}")
    return target


def check_snapshot(value, absent=False):
    if absent and value == {"kind": "absent"}:
        return
    if not isinstance(value, dict) or set(value) != {"kind", "files"} or value["kind"] != "directory" or not isinstance(value["files"], dict):
        raise ValueError("Invalid directory snapshot")
    for name, entry in value["files"].items():
        if not isinstance(name, str) or not name or Path(name).is_absolute() or ".." in Path(name).parts:
            raise ValueError("Invalid snapshot path")
        if entry != {"directory": True} and not (isinstance(entry, dict) and set(entry) == {"sha256"} and isinstance(entry["sha256"], str) and re.fullmatch(r"[a-f0-9]{64}", entry["sha256"])):
            raise ValueError("Invalid snapshot entry")


def check_owner(value):
    if not isinstance(value, dict) or set(value) != {"fingerprint", "transaction"} or not isinstance(value["transaction"], str) or not re.fullmatch(r"[a-f0-9]{32}", value["transaction"]):
        raise ValueError("Invalid ownership record")
    check_snapshot(value["fingerprint"])


def load_installed(state, home):
    installed = read_json(state / "installed.json", {})
    if not isinstance(installed, dict):
        raise ValueError("Invalid installed state: expected object")
    for target, owner in installed.items():
        # Shape only: a provider root that later became an alias must not block
        # unrelated operations. Targets an operation touches are checked strictly.
        path = native_target(target, home, strict=False)
        check_owner(owner)
        owner["fingerprint"] = normalize(owner["fingerprint"])
        try:
            aliased = bounded(path.parent, home) != path.parent
        except ValueError:
            aliased = True
        if aliased:
            print(f"warning: ownership record kept but not used; provider root is now an alias: {target}",
                  file=sys.stderr)
    return installed


def detect(home):
    """Clients present for this home. Commands count only for the real one, not a test home."""
    real = home == Path.home().resolve()
    return [name for name, (commands, folders) in CLIENTS.items()
            if any((home / folder).exists() for folder in folders)
            or (real and any(shutil.which(command) for command in commands))]


def providers(args, home):
    """Expand ``auto`` to the fewest skill folders that reach every client found."""
    chosen = []
    for name in args.provider or []:
        if name != "auto":
            chosen.append(name)
            continue
        found = detect(home)
        if not found:
            raise ValueError("No client found; name one with --provider (see --list-providers)")
        if not args.guided:
            print("Clients found: " + ", ".join(found))
        chosen += dict.fromkeys("codex" if client in SHARED else client for client in found)
    return list(dict.fromkeys(chosen))


def areas():
    """Area name to skills, from the same file that builds the README index."""
    data = read_json(REPO / "setup/catalog-groups.json", {})
    return {area: data["groups"][title] for area, title in data.get("areas", {}).items()}


def selected_names(args):
    names = []
    if args.manifest:
        for line in Path(args.manifest).read_text(encoding="utf-8").splitlines():
            name = line.split("#", 1)[0].strip()
            if name:
                names.append(name)
    for area in args.area or []:
        known = areas()
        if area not in known:
            raise ValueError(f"Unknown area: {area}. Choose from: {', '.join(known)}")
        names.extend(known[area])
    names.extend(args.skill or [])
    for name in names:
        if not NAME.fullmatch(name) or name in {"synced", "anthropic-skills"}:
            raise ValueError(f"Invalid/reserved skill name: {name}")
    return list(dict.fromkeys(names))


def load_source(name):
    source = REPO / name
    if source.is_symlink() or not (source / "SKILL.md").is_file():
        raise ValueError(f"Missing ordinary source skill: {name}")
    snapshot = fingerprint(source, source=True)
    if any("link" in value for value in snapshot["files"].values()):
        raise ValueError(f"Source contains symlinks; inspect separately: {name}")
    return source, snapshot


def selection(args):
    names = selected_names(args)
    if not names:
        raise ValueError("Select --skill NAME (repeatable), --area NAME or --manifest PATH; no bulk default")
    return [(name, *load_source(name)) for name in names]


def provider_roots(args, home):
    """Skill folders for the chosen providers, each once."""
    roots = {}
    for provider in providers(args, home):
        # Resolve an existing provider-root alias, but never a skill-name alias.
        root = bounded(home / PROVIDERS[provider], home)
        if root not in {home / path for path in PROVIDERS.values()}:
            raise ValueError(f"Provider root redirects outside native skill roots: {root}")
        roots.setdefault(root, provider)
    return list(roots)


def points_here(target, source):
    return target.is_symlink() and target.resolve() == source.resolve()


def other_checkout(target):
    """True for a link into another clone of this library, such as the one that updates itself."""
    source = target.resolve()
    return (target.is_symlink() and source.name == target.name and (source / "SKILL.md").is_file()
            and (source.parent / "setup/install.py").is_file())


def install_action(target, source, before, after, managed, link):
    """What installing one skill means for one destination. Raises when it would lose content."""
    if managed and before["kind"] != "absent" and before != managed["fingerprint"]:
        raise ValueError(f"Managed destination changed locally; preserve it: {target}")
    if before["kind"] == "absent":
        if managed and link:
            raise ValueError(f"A copy was deleted by hand; clear its record with --uninstall before linking: {target}")
        # Includes a managed copy deleted by hand: no user content is at risk.
        return "link" if link else "install"
    if managed:
        if link:
            raise ValueError(f"A managed copy exists; uninstall it before linking: {target}")
        return "unchanged" if before == after else "update"
    if points_here(target, source):
        # An existing live checkout link needs neither adoption nor copying.
        return "existing-link"
    if other_checkout(target):
        raise ValueError(f"Already linked to another checkout ({target.resolve().parent}); preserve it: {target}")
    raise ValueError(f"Unmanaged destination exists; no overwrite: {target}")


def uninstall_action(target, source, before, managed):
    if managed:
        if before["kind"] != "absent" and before != managed["fingerprint"]:
            raise ValueError(f"Managed destination changed locally; preserve it: {target}")
        return "remove"
    if before["kind"] == "absent":
        return "not-installed"
    if points_here(target, source):
        return "unlink"
    raise ValueError(f"Not installed by this tool; preserve it: {target}")


def plan(args, home, state):
    """Return (operations, installed, conflicts). Conflicts never carry an operation."""
    installed = load_installed(state, home)
    operations, conflicts = [], []

    def add(target, source, after, decide):
        before, managed = fingerprint(target), installed.get(str(target))
        try:
            action = decide(before, managed)
        except ValueError as error:
            conflicts.append(str(error))
            return
        operations.append({"action": action, "target": str(target), "source": str(source),
                           "before": before, "after": after})
    if args.update:
        roots = set(provider_roots(args, home)) if args.provider else None
        names = selected_names(args)
        for key in sorted(installed):
            target = Path(key)
            if (roots is not None and target.parent not in roots) or (names and target.name not in names):
                continue
            try:
                native_target(key, home)
            except ValueError:
                continue  # Its root is now an alias; load_installed already warned.
            source = REPO / target.name
            if not (source / "SKILL.md").is_file():
                add(target, source, installed[key]["fingerprint"], lambda before, managed: "source-removed")
                continue
            source, after = load_source(target.name)
            add(target, source, after, lambda before, managed: "missing" if before["kind"] == "absent" else
                install_action(target, source, before, after, managed, False))
        return operations, installed, conflicts
    if not args.provider:
        raise ValueError("Select --provider NAME (repeatable) or --provider auto; use --list-providers")
    if args.uninstall:
        names = selected_names(args)
        if not names:
            raise ValueError("Select what to uninstall with --skill NAME, --area NAME or --manifest PATH")
        for root in provider_roots(args, home):
            for name in names:
                target, source = root / name, REPO / name
                add(target, source, {"kind": "absent"},
                    lambda before, managed: uninstall_action(target, source, before, managed))
        return operations, installed, conflicts
    sources = selection(args)
    for root in provider_roots(args, home):
        for name, source, after in sources:
            target = root / name
            add(target, source, after,
                lambda before, managed: install_action(target, source, before, after, managed, args.link))
    return operations, installed, conflicts


def status(home, state):
    """Read-only view of every skill folder that exists, one entry per real folder."""
    installed = load_installed(state, home)
    result, seen = [], set()
    for provider, folder in PROVIDERS.items():
        root = (home / folder).resolve()
        if root in seen or not root.is_dir():
            continue
        seen.add(root)
        skills = {}
        for child in sorted(root.iterdir()):
            if child.name.startswith("."):
                continue
            source, managed = REPO / child.name, installed.get(str(child))
            if managed:
                current = fingerprint(child)
                skills[child.name] = ("edited" if current != managed["fingerprint"] else
                                      "source-removed" if not (source / "SKILL.md").is_file() else
                                      "current" if current == fingerprint(source, source=True) else "outdated")
            elif child.is_symlink() and not child.exists():
                skills[child.name] = "broken-link"
            elif source.is_dir() and points_here(child, source):
                skills[child.name] = "linked"
            elif other_checkout(child):
                skills[child.name] = "linked-elsewhere"
            elif (child / "SKILL.md").is_file():
                skills[child.name] = "other"
        for key in installed:
            if Path(key).parent == root and Path(key).name not in skills:
                skills[Path(key).name] = "missing"
        checkouts = {str(child.resolve().parent) for child in root.iterdir()
                     if skills.get(child.name) in ("linked", "linked-elsewhere")}
        result.append({"provider": provider, "path": str(root), "skills": skills, "linked_to": sorted(checkouts)})
    return result


def restore_paths(op, journal):
    target = Path(op["target"])
    prefix = ".caio-rollback-" + journal + "-" + op["backup"]
    return target.parent / (prefix + "-stage"), target.parent / (prefix + "-retired")


def check_restore_scratch(op, journal, backup_root):
    stage, retired = restore_paths(op, journal)
    for scratch in (stage, retired):
        if scratch.is_symlink():
            raise ValueError(f"Rollback scratch is a symlink: {scratch}")
        if scratch.exists() and op["phase"] != "restoring":
            raise ValueError(f"Unowned rollback scratch exists: {scratch}")
    if retired.exists() and fingerprint(retired) != op["after"]:
        raise ValueError(f"Retired destination changed; preserve it: {retired}")
    if stage.exists():
        partial = fingerprint(stage)
        expected = op["before"]
        if partial["kind"] != "directory" or expected["kind"] != "directory":
            raise ValueError(f"Invalid rollback staging: {stage}")
        for name, entry in partial["files"].items():
            wanted = expected["files"].get(name)
            if entry == wanted:
                continue
            # A killed file copy may have written only a byte prefix. This
            # allowance applies only to journal-owned scratch, never live work.
            if (wanted and "sha256" in wanted and "sha256" in entry and
                    (backup_root / op["backup"] / name).read_bytes().startswith((stage / name).read_bytes())):
                continue
            raise ValueError(f"Rollback staging changed; preserve it: {stage}")


def restore_operation(op, journal, record, journal_path, backup_root):
    """Copy before retiring live content; publish with same-filesystem rename."""
    target = Path(op["target"])
    stage, retired = restore_paths(op, journal)
    check_restore_scratch(op, journal, backup_root)
    op["phase"] = "restoring"
    save_json(journal_path, record)
    current = fingerprint(target)
    if current != op["before"]:
        if op["before"]["kind"] != "absent":
            # An interrupted partial staging tree is replaceable only after its
            # existing entries have been checked against the immutable backup.
            remove(stage)
            shutil.copytree(backup_root / op["backup"], stage)
            if fingerprint(stage) != op["before"]:
                raise ValueError("Rollback backup changed during staging")
        if fingerprint(target) != current:
            raise ValueError(f"Destination changed during rollback: {target}")
        if current["kind"] != "absent":
            if retired.exists():
                raise ValueError(f"Both live and retired destinations exist: {target}")
            target.rename(retired)
        if op["before"]["kind"] != "absent":
            stage.rename(target)
    # Scratch is retained until ownership and journal completion are recorded.


def rollback(journal, state, home, apply):
    path = state / "transactions" / (journal + ".json")
    record = read_json(path, None)
    if not isinstance(record, dict) or record.get("status") not in ("applied", "prepared"):
        raise ValueError("Rollback requires an applied or interrupted prepared transaction")
    if set(record) != {"status", "operations"} or not isinstance(record["operations"], list) or not record["operations"]:
        raise ValueError("Invalid transaction journal")
    installed = load_installed(state, home)
    seen = set()
    for index, op in enumerate(record["operations"]):
        fields = {"action", "target", "source", "before", "after", "backup", "previous_record", "phase"}
        if not isinstance(op, dict) or set(op) != fields:
            raise ValueError("Invalid transaction operation")
        target = native_target(op["target"], home)
        if str(target) in seen or op["backup"] != str(index) or op["phase"] not in {"ready", "publishing", "restoring"}:
            raise ValueError("Invalid transaction paths or phase")
        seen.add(str(target))
        # Rollback restores from backups, never from the source, so the journal
        # stays valid after the checkout is moved or used from another clone.
        if not isinstance(op["source"], str) or Path(op["source"]).name != target.name:
            raise ValueError("Invalid transaction source")
        check_snapshot(op["before"], absent=True)
        removed = op["action"] == "remove"
        check_snapshot(op["after"], absent=removed)
        op["before"], op["after"] = normalize(op["before"]), normalize(op["after"])
        previous = op["previous_record"]
        if previous is not None:
            check_owner(previous)
            previous["fingerprint"] = normalize(previous["fingerprint"])
        # An install or removal may carry the record of a managed copy that was deleted by hand.
        absent = op["before"] == {"kind": "absent"}
        recorded = previous is not None and previous["fingerprint"] == op["before"]
        if not {"install": absent, "update": recorded,
                "remove": op["after"] == {"kind": "absent"} and previous is not None and (absent or recorded),
                }.get(op["action"], False):
            raise ValueError("Inconsistent transaction operation")
        owner = installed.get(str(target))
        after_owner = None if removed else {"fingerprint": op["after"], "transaction": journal}
        if owner != after_owner and not (record["status"] == "prepared" and owner == previous):
            raise ValueError(f"Later or inconsistent transaction owns destination: {target}")
        check_restore_scratch(op, journal, state / "backups" / journal)
        current = fingerprint(target)
        recoverable = record["status"] == "prepared" and (current == op["before"] or (current == {"kind": "absent"} and op["phase"] in {"publishing", "restoring"}))
        if current != op["after"] and not recoverable:
            raise ValueError(f"Changed since install; rollback would overwrite work: {target}")
        if op["before"]["kind"] != "absent":
            if fingerprint(state / "backups" / journal / op["backup"]) != op["before"]:
                raise ValueError(f"Missing or changed backup; not restored: {target}")
        print(f"restore: {target}")
    if not apply:
        return
    record["status"] = "prepared"
    save_json(path, record)
    for op in reversed(record["operations"]):
        target = Path(op["target"])
        restore_operation(op, journal, record, path, state / "backups" / journal)
        if op["previous_record"] is None:
            installed.pop(str(target), None)
        else:
            installed[str(target)] = op["previous_record"]
    save_json(state / "installed.json", installed)
    record["status"] = "rolled-back"
    save_json(path, record)
    for op in record["operations"]:
        for scratch in restore_paths(op, journal):
            remove(scratch)


def change_links(operations):
    """Links to this checkout hold no content of their own, so they need no backup."""
    changed = 0
    for op in operations:
        target, source = Path(op["target"]), Path(op["source"])
        if op["action"] == "link":
            target.parent.mkdir(parents=True, exist_ok=True)
            target.symlink_to(source, target_is_directory=True)  # Fails if anything exists there.
        elif op["action"] == "unlink":
            if not points_here(target, source):
                raise ValueError(f"Destination changed during planning; rerun: {target}")
            target.unlink()
        else:
            continue
        changed += 1
    return changed


def install(operations, installed, state):
    """Apply a plan. Returns the transaction ID, or None when no copy changed."""
    linked = change_links(operations)
    changes = [op for op in operations if op["action"] in {"install", "update", "remove"}]
    if not changes:
        print(f"Changed {linked} links." if linked else "No changes; nothing to do.")
        return None
    transaction = uuid.uuid4().hex
    # Printed before the first write so an interrupted run can be recovered.
    print(f"Transaction: {transaction}", flush=True)
    journal = state / "transactions" / (transaction + ".json")
    try:
        apply_transaction(transaction, changes, installed, state, journal)
    except KeyboardInterrupt:
        if journal.exists():
            home = state.parents[2]
            selected = "" if home == Path.home().resolve() else f" --home {shlex.quote(str(home))}"
            print(f"Interrupted during transaction {transaction}. Preview recovery with:\n"
                  f"  python3 setup/install.py{selected} --rollback {transaction}\n"
                  "then add --apply to restore the previous state. If the preview refuses because a\n"
                  "destination was left half-written, its previous content is intact under\n"
                  f"  {state / 'backups' / transaction}", file=sys.stderr)
        else:
            print("Interrupted before any destination changed; no recovery needed. "
                  f"Remove {state / 'backups' / transaction} if it exists.", file=sys.stderr)
        raise
    print(f"Applied transaction: {transaction}")
    return transaction


def apply_transaction(transaction, changes, installed, state, journal):
    backup_root = state / "backups" / transaction
    backup_root.mkdir(parents=True)
    record = {"status": "prepared", "operations": []}
    journal.parent.mkdir(parents=True, exist_ok=True)
    # Back up and verify every operation before the first destination write.
    for index, op in enumerate(changes):
        target = Path(op["target"])
        removing = op["action"] == "remove"
        if fingerprint(target) != op["before"] or (
                not removing and fingerprint(Path(op["source"]), source=True) != op["after"]):
            raise ValueError("Source or destination changed during planning; rerun")
        op = dict(op, phase="ready", backup=str(index), previous_record=installed.get(str(target)))
        if op["before"]["kind"] != "absent":
            # Complete copy: whatever is in the destination can be restored.
            shutil.copytree(target, backup_root / str(index))
        record["operations"].append(op)
    save_json(journal, record)
    written = []
    try:
        for op in record["operations"]:
            target = Path(op["target"])
            if fingerprint(target) != op["before"]:
                raise ValueError(f"Destination changed during transaction: {target}")
            if op["action"] == "remove":
                op["phase"] = "publishing"
                save_json(journal, record)
                written.append(op)
                remove(target)
                installed.pop(str(target), None)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            staged = backup_root / ("staged-" + op["backup"])
            shutil.copytree(op["source"], staged, ignore=IGNORE)
            if fingerprint(staged) != op["after"]:
                raise ValueError("Source changed during copy; rerun")
            op["phase"] = "publishing"
            save_json(journal, record)
            remove(target)
            written.append(op)
            shutil.move(str(staged), str(target))
            installed[str(target)] = {"fingerprint": op["after"], "transaction": transaction}
        save_json(state / "installed.json", installed)
        record["status"] = "applied"
        save_json(journal, record)
    except Exception:
        # Reuse the recoverable rollback path, including atomic publication.
        rollback(transaction, state, state.parents[2], True)
        raise


def execute(args, home):
    """Preview or apply one request. Returns a JSON-ready summary and prints the readable one."""
    state = home / ".local/state/caiolombello-skills"
    lock = state / "lock"
    locked = False
    summary = {"applied": False, "operations": [], "conflicts": [], "transaction": None}
    try:
        check_state_paths(state, args.rollback)
        if args.status:
            summary = {"library": str(REPO), "clients": detect(home), "roots": status(home, state)}
            print("Clients found: " + (", ".join(summary["clients"]) or "none"))
            for root in summary["roots"]:
                print(f"\n{root['path']}")
                groups = {}
                for name, value in root["skills"].items():
                    groups.setdefault(value, []).append(name)
                for value, names in sorted(groups.items()):
                    print(f"  {value} ({len(names)}): {', '.join(names)}")
                for checkout in root["linked_to"]:
                    print(f"  links go to {checkout}; add more from there with --link")
            return summary
        if args.apply:
            state.mkdir(parents=True, exist_ok=True)
            try:
                lock.mkdir()  # Concurrent apply/rollback must not share a transaction.
            except FileExistsError:
                raise ValueError(f"Another run holds the lock, or one was killed. If none is running, remove: {lock}") from None
            locked = True
        if args.rollback:
            rollback(args.rollback, state, home, args.apply)
            summary.update(applied=args.apply, transaction=args.rollback)
            return summary
        operations, installed, conflicts = plan(args, home, state)
        summary["conflicts"] = conflicts
        summary["operations"] = [{"action": op["action"], "skill": Path(op["target"]).name, "target": op["target"]}
                                 for op in operations]
        for op in operations:
            print(f"{op['action']}: {op['target']}")
        for conflict in conflicts:
            print(f"conflict: {conflict}", file=sys.stderr)
        if conflicts and not args.skip_conflicts:
            raise ValueError(f"{len(conflicts)} conflict(s); nothing written. "
                             "Resolve them, or add --skip-conflicts to leave those skills as they are.")
        if args.apply:
            summary["transaction"] = install(operations, installed, state)
            summary["applied"] = True
            if summary["transaction"]:
                summary["undo"] = undo(home, summary["transaction"])
                print(f"Undo with: {summary['undo']}")
            if any(op["action"] in {"install", "update", "remove", "link", "unlink"} for op in operations):
                print("Start a new session in your client to load the change.")
        else:
            if not args.guided:
                print("Dry-run; nothing written. Add --apply after reviewing.")
        return summary
    except (ValueError, OSError) as error:
        summary["error"] = str(error)
        raise Refused(str(error), summary) from error
    finally:
        if locked:
            lock.rmdir()


class Refused(Exception):
    def __init__(self, message, summary):
        super().__init__(message)
        self.summary = summary


def undo(home, transaction):
    selected = "" if home == Path.home().resolve() else f" --home {shlex.quote(str(home))}"
    return f"python3 {shlex.quote(str(REPO / 'setup/install.py'))}{selected} --rollback {transaction} --apply"


def arguments(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    task = parser.add_argument_group("what to do (default: install the selected skills)")
    task.add_argument("--recommend", action="store_true", help="suggest skills with reasons; writes nothing")
    task.add_argument("--list", action="store_true", help="list skills by area; writes nothing")
    task.add_argument("--status", action="store_true", help="show installed skills; writes nothing")
    task.add_argument("--update", action="store_true", help="update installed copies from this checkout")
    task.add_argument("--uninstall", action="store_true", help="remove copies and links made from this checkout")
    task.add_argument("--rollback", metavar="ID", help="undo a transaction; preview unless --apply")
    task.add_argument("--list-providers", action="store_true", help="show where each client reads skills")
    pick = parser.add_argument_group("which skills and clients")
    pick.add_argument("--provider", choices=["auto", *PROVIDERS], action="append",
                      help="client to install for; repeatable. auto finds them and avoids duplicate copies")
    pick.add_argument("--skill", action="append", metavar="NAME", help="repeatable")
    pick.add_argument("--area", action="append", metavar="NAME", help="every skill of an area; see --list")
    pick.add_argument("--manifest", metavar="PATH", help="file with one skill name per line")
    pick.add_argument("--project", type=Path, metavar="DIR", help="project to look at, for --recommend")
    pick.add_argument("--for", dest="need", action="append", metavar="TEXT",
                      help="a task in English to search for, for --recommend; repeatable")
    how = parser.add_argument_group("how")
    how.add_argument("--apply", action="store_true", help="write; default is dry-run")
    how.add_argument("--link", action="store_true", help="link to this checkout instead of copying; git pull updates it")
    how.add_argument("--skip-conflicts", action="store_true", help="leave conflicting skills alone and do the rest")
    how.add_argument("--json", action="store_true", help="JSON on stdout; messages go to stderr")
    how.add_argument("--home", type=Path, default=Path.home(), help="override only for isolated tests")
    parser.set_defaults(guided=False)
    args = parser.parse_args(argv)
    modes = [name for name in ("recommend", "list", "status", "update", "uninstall", "rollback", "list_providers")
             if getattr(args, name)]
    if len(modes) > 1:
        parser.error("choose one of: --" + ", --".join(name.replace("_", "-") for name in modes))
    if args.rollback and not re.fullmatch(r"[a-f0-9]{32}", args.rollback):
        parser.error("Invalid transaction ID")
    if args.link and modes:
        parser.error("--link only applies when installing")
    if args.apply and set(modes) & {"recommend", "list", "status", "list_providers"}:
        parser.error("--apply does nothing here; this command only reads")
    if (args.project or args.need) and not args.recommend:
        parser.error("--project and --for go with --recommend")
    return parser, args, modes


def main():
    parser, args, modes = arguments()
    home = args.home.expanduser().resolve()
    # With --json, stdout carries one JSON document and every message moves to stderr.
    quiet = contextlib.redirect_stdout(sys.stderr) if args.json else contextlib.nullcontext()
    code = 0
    try:
        with quiet:
            if args.list_providers:
                result = {name: "~/" + path for name, path in PROVIDERS.items()}
                for name, path in result.items():
                    print(f"{name}: {path}")
            elif args.list or args.recommend:
                sys.dont_write_bytecode = True
                import discover
                result = (discover.show_list if args.list else discover.show_recommendations)(sys.modules[__name__], args, home)
            elif not modes and not (args.provider or args.skill or args.area or args.manifest):
                if args.json or not (sys.stdin.isatty() and sys.stdout.isatty()):
                    parser.error("nothing selected. Try --recommend, --list or --status; agents: read INSTALL.md")
                sys.dont_write_bytecode = True
                import discover
                result = discover.guided(sys.modules[__name__], args, home)
            else:
                result = execute(args, home)
    except Refused as error:
        result, code = error.summary, 1
        print(error, file=sys.stderr)
    except (ValueError, OSError) as error:
        result, code = {"error": str(error)}, 1
        print(error, file=sys.stderr)
    except (KeyboardInterrupt, EOFError):
        parser.exit(130, "Interrupted. Run the same --rollback command again to finish recovery.\n"
                    if args.rollback else "Interrupted.\n")
    if args.json:
        print(json.dumps(result, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())
