---
name: search-skill-catalog
description: "Use when a task calls for a specialized tool, platform, or workflow and no installed skill clearly fits. Searches the user's full local skill library offline, then loads the best match. Not for installing skills or finding third-party ones online."
---

# Search Skill Catalog

Keep a small set of skills installed and find the rest when a task needs them.
The library can hold far more skills than an agent should list in every session.

## When to use

- The task names a tool, platform, or practice that no installed skill covers.
- An installed skill points to another skill that is not in the current list.
- The user asks which skill fits, or asks to use a skill you cannot see.

## When NOT to use

- An installed skill already fits: load that one.
- Trivial questions and small, obvious edits.
- Creating or changing a skill: use [`skill-creator`](../skill-creator).

## Process

1. Search once, in **English**, whatever language the user writes in. Name the
   action, tool, artifact, and symptom rather than pasting the whole request.
   Run the script from this skill's folder:

   ```sh
   python3 scripts/find_skill.py "postgres add column large table no downtime"
   ```

2. Judge the results by their descriptions, not their order. Ranking is by
   words, so the right skill may be third, and a result always appears even when
   nothing fits.
3. If none fits, rephrase once or scan all names with `--list`. Then continue
   without a skill. Do not force a weak match.
4. Read the chosen `SKILL.md` at the printed path in full and follow it. Resolve
   its relative links and scripts from **its own folder**, not from the project.
5. Tell the user in one line which skill you loaded.

Use `--name NAME` when you already know the name. `--json` prints structured output.

## Boundaries

- Loading a skill adds guidance. It does not widen what the user authorized.
- Do not install, link, or edit skills as a side effect of a search.
- Usually one skill is enough. Load a second only for a distinct part of the task.
- The script is read-only and offline. It reads `SKILL.md` files from the local
  checkout and nothing else.

## Finding the library

The script uses, in order: `--library PATH`, `AGENT_SKILLS_LIBRARY`, the checkout
it is linked from, and the checkout `setup/install.py` recorded for a copied
install. If all fail it exits with code 2; ask the user where the checkout is.

## Make it automatic

Agents rarely decide to search on their own. In a small comparison with Claude
Code (see [the measurements](references/on-demand-setup.md)), the script alone
was rarely used, while a prompt hook did about as well as installing everything.

`--hook` reads a `UserPromptSubmit` event, searches the library with the prompt,
and prints up to three skills that are **not installed**. It stays silent without
a good match and never blocks a prompt. Setup for Claude Code and Codex is in
[references/on-demand-setup.md](references/on-demand-setup.md). Editing a client's
settings needs the user's request.

For clients without hooks, use [the rules-file snippet](assets/agents-snippet.md).
It is weaker, but costs nothing to try.

## Interaction with other skills

- [`project-rules-file`](../project-rules-file): owns edits to rules files.
- [`context-engineering`](../context-engineering): decides what else to load.
- [`skill-creator`](../skill-creator): use it when the search shows a real gap.
