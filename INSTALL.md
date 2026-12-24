# Installing skills for someone

This page is for the agent. A person asked you to look at this library and take what
suits them. Finish with a few skills that match their work, and nothing else changed.

## 1. Get a checkout

Use an existing clone if there is one. Otherwise clone to a folder that will stay:

```sh
git clone https://github.com/caiolombello/skills.git ~/.local/share/caiolombello-skills
```

Without a shell, choose from [CATALOG.md](CATALOG.md), then give the person the commands below.

## 2. Ask the installer, not the whole catalog

From the checkout, with Python 3.9 or later:

```sh
python3 setup/install.py --recommend --project PROJECT_DIR --for "terraform on aws" --for "kubernetes" --json 2>/dev/null
```

Give one short `--for`, in English, per kind of work the person mentioned. Leave out
`--project` if there is no project. The answer has the clients found and, per skill:

| Field | Meaning |
| --- | --- |
| `basis`, `why` | `asked` and `project` are good reasons. `tool` only means a command exists on this machine. `starter` suits any codebase |
| `needs`, `note` | A tool it depends on; a policy, license, or data flow the person should hear about |
| `scripts` | It ships scripts |
| `installed_in` | Already there. Leave it out |
| `same_name_from_elsewhere_in` | A different skill has that name. Leave it alone |

If `linked_to` is not empty, this person links skills to that checkout instead of copying.
Run the installer from there and add `--link` in steps 4 and 5, so they keep one source.

To look further, use `--list --area NAME`. Areas are `plan`, `code`, `frontend`, `review`,
`git`, `security`, `cloud`, `operations`, `writing`, and `agents`.

If the person uses the `bornage` or `falatrace` command, its skill is in that tool's own
repository. The [README](README.md#skills-that-live-with-their-tool) has the links. The installer does not manage it.

## 3. Choose three to eight

Every installed description takes space in every session, and clients cut the list when
it is long. Prefer the skills they will use every week. Search words can mislead, so drop
what does not match their work.

Read the `SKILL.md` of each skill you pick, and its scripts if it has any. The person's
agent will follow that text. Skip a skill that conflicts with their own rules.

## 4. Preview

```sh
python3 setup/install.py --provider auto --skill NAME --skill NAME
```

`auto` finds the clients by the folders and commands they leave, and shares one copy where it
can. Old folders count too, so name the client instead, such as `--provider claude`, if the
person told you which one they use. If there is a conflict, nothing is
written: drop that skill or add `--skip-conflicts`. Do not delete or replace what is there.

## 5. Apply only what they asked for

- **They asked you to install, add, or get skills:** add `--apply` to the previewed command.
- **They asked you to look, compare, or recommend:** stop here. Show the list and the command.

Ask first, whatever they said, before you install more than eight skills, remove or
replace a skill, add a hook or plugin, edit settings or rules files, or install a tool.

## 6. Report

Run `python3 setup/install.py --status`, then tell the person:

- what you installed, where, and one reason for each;
- every `note`, and any tool from `needs` that is missing;
- the undo command that `--apply` printed;
- that a new session may be needed before the skills load.

If they want the rest of the library within reach without installing it, mention
[`search-skill-catalog`](search-skill-catalog/references/on-demand-setup.md). Its hook needs their OK.

## Later

| Task | Command, a preview until you add `--apply` |
| --- | --- |
| Update | `git pull --ff-only`, then `python3 setup/install.py --update` |
| Remove | `python3 setup/install.py --uninstall --provider auto --skill NAME` |
| Undo | `python3 setup/install.py --rollback ID` |

Exit codes: 0 done, 1 refused, 2 wrong usage. Other options are in
[setup/README.md](setup/README.md). Do not copy folders by hand: the installer could not
update or remove them later.
