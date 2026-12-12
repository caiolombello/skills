---
name: project-rules-file
description: "Use when creating, auditing, or trimming agent rules files (AGENTS.md, CLAUDE.md, .cursor/rules; project or global) or REVIEW.md. Keep verified context concise, preserve existing user preferences and authorization boundaries, and keep secrets out."
---

<!-- Inspired by addyosmani/agent-skills context-engineering (MIT). See ../CREDITS.md -->

# Project Rules File

The rules file is the persistent, session-level context every coding agent reads first. Get it right once and every future session in that repo starts aligned. Get it wrong and every session starts with the agent hallucinating conventions.

This skill covers: **which file, what goes in it, what stays out, how to keep it current**.

Preserve existing user preferences, provider adaptations, and project policies. A rules audit is not authorization to migrate models, change permissions, set up CI, publish, or create extra documentation. For authorized global quality preferences, [assets/quality-core.pt-BR.md](assets/quality-core.pt-BR.md) supplies a small reusable output snippet (in Brazilian Portuguese); do not install it merely because this skill was read.

## Which file to use

Different agents read different filenames, all Markdown. Verified against each vendor's current documentation:

| Agent / tool | Reads | Needs an alias for `AGENTS.md`? |
|--------------|-------|--------------------------------|
| OpenAI Codex | `AGENTS.md`, from the project root down to the working directory (closest wins) | No |
| Claude Code | `CLAUDE.md`; reads `AGENTS.md` itself only when no `CLAUDE.md` exists in or above the working directory (recent versions; some sessions cannot) | No if there is no `CLAUDE.md`. Otherwise an `@AGENTS.md` import or a symlink |
| GitHub Copilot | `AGENTS.md`, `.github/copilot-instructions.md`, and a root `CLAUDE.md` or `GEMINI.md` as an alternative | No |
| Gemini CLI | `GEMINI.md` by default; `context.fileName` in settings can list `AGENTS.md`; `@file.md` imports work | Yes: set `context.fileName`, or a `GEMINI.md` that imports `@AGENTS.md` |
| Windsurf | `AGENTS.md` (project root and subdirectories); legacy `.windsurfrules` is still imported | No |
| Cursor, Kiro | Cursor: `.cursor/rules/*.mdc` (glob-scoped) or legacy `.cursorrules`. Kiro: `.kiro/steering/*.md` | Not verified here; check the client's docs |

**Recommended pattern**: write canonical rules in **`AGENTS.md`**, the file most agents read natively. Add only the aliases the table says are needed.

For Claude Code, when a `CLAUDE.md` is wanted (Claude-specific instructions, or sessions that cannot read `AGENTS.md`), make it import the canonical file. A Markdown link or a sentence such as "See AGENTS.md" is **not** followed: Claude Code loads only the content of `CLAUDE.md`, so the redirect leaves it with no rules.

```markdown
<!-- CLAUDE.md -->
@AGENTS.md

## Claude Code
<Claude-specific instructions, if any>
```

If there is nothing Claude-specific, a symlink also works: `ln -s AGENTS.md CLAUDE.md`. Imports are written `@path` outside code spans and resolve relative to the importing file.

For Cursor `.cursor/rules/*.mdc` (glob-scoped rules), split one file per concern with `globs:` frontmatter; the root rules still live in `AGENTS.md`.

Check `.gitignore` and the requested sharing scope. Commit project rules when version-control publication is authorized. Personal global files remain local unless the user explicitly approves publishing their contents.

## What goes in it

A rules file answers the questions every coding agent needs resolved before writing a line of code. In order of leverage (examples for each section: [references/section-examples.md](references/section-examples.md)):

1. **Verified stack and versions.** Specific versions read from the lockfile or manifest, not "latest".
2. **Commands the task actually needs.** The exact install, dev, build, typecheck, lint, test (including a single test), and format commands. If the project uses `make`, `task`, `just`, or `mise run`, surface those too and name the source of truth.
3. **Code conventions.** Short, declarative, scannable. No essays.
4. **Boundaries.** What the agent must NOT do. Highest leverage: prohibitions prevent more bad output than preferences.
5. **Patterns / prior art.** Point at one existing file for each recurring pattern. Concrete beats abstract.
6. **Architecture (large repos).** A 5-10 line map of where things live. Prioritize verified invariants, a small domain glossary, and recurring failure paths; do not copy another product's architecture.
7. **Commit / PR conventions**, if enforced.
8. **Domain glossary**, if the domain is non-obvious.

## What stays OUT

Every line in the rules file competes for the agent's attention on every turn. Ruthlessly exclude:

- **General programming advice.** "Write clean code" — already baked into the model.
- **Things covered by the type system / linter / formatter.** The tooling enforces them; restating is noise.
- **Historical context.** "We used to use X but migrated to Y in 2023." Irrelevant unless it affects current decisions.
- **One-off decisions that already happened.** Put those in ADRs under `docs/adr/`, not the rules file.
- **Long explanations.** If a rule needs 3 paragraphs to justify, it is really an ADR. Link it: `See docs/adr/012-validation.md`.
- **Personal preferences that the project doesn't actually enforce.** If the codebase mixes both styles, do not lie in the rules file.
- **Secrets, tokens, connection strings, private URLs.** The rules file is committed.

Rule of thumb: **every line must change the agent's output**. If removing the line would not change any future session's behavior, remove it.

## Length target

Use the shortest file that supplies the context this project actually needs. There is no minimum line count or universal token quota. Keep important constraints visible and load substantial details through relevant references.

When a file becomes hard to navigate, use existing focused sources or split within the authorized documentation scope:
- `AGENTS.md` — stack, commands, conventions, boundaries, pointers.
- `docs/architecture.md` — architecture map + patterns.
- `docs/adr/NNNN-*.md` — one decision per file, linked from the rules file.

## Audit: symptoms of a bad rules file

For reviewer-specific rules, optional `REVIEW.md`, recurring failure prevention, and behavioral evaluation examples, read [references/review-policy.md](references/review-policy.md). This does not configure host gates: required CI, CODEOWNERS, branch protection, scanners, merge queues, and staged rollout need separately authorized project changes and real verification.

| Symptom | Cause | Fix |
|---------|-------|-----|
| Agent runs the wrong test command | Missing or outdated `Commands` section | Add exact commands; run them once to confirm |
| Agent uses default exports in a named-export codebase | Conventions not stated, or stated vaguely | Make it a hard rule: "Named exports only. No default exports." |
| Agent invents API signatures | Rules file has no pointer to the real source | Add `Patterns` with file paths |
| Agent keeps "improving" unrelated files | No scope-discipline rule | Add to Boundaries: "Touch only files required by the task" |
| Agent commits `.env` files | Secrets rule missing | Add to Boundaries; also check `.gitignore` |
| File is 600 lines long | Essays instead of bullets; history instead of rules | Split into ADRs; keep only what changes output |
| File says one thing, code does another | Rules rotted | Run the audit loop below |

## Audit loop

Run this when output drift is suspected, or every ~6 months.

1. **Read the current rules file end-to-end.** Note every claim it makes about the codebase.
2. **Verify each claim against the code.** Does the project actually use X? Is command Y still the right one?
3. **Delete stale claims.** Do not "update" — if it was wrong, the correction may also be wrong. Delete, then re-add what you verified.
4. **Add missing rules.** For each convention you see in recent PRs that is not in the rules file, consider adding it.
5. **Cut redundancy.** Keep useful constraints and remove stale/repeated material rather than trading lines against an arbitrary quota.
6. **When commits are authorized**, use a clear message such as `docs(agents): audit AGENTS.md`. Otherwise leave the verified edits uncommitted at the requested endpoint.

## Generating a rules file from scratch

When bootstrapping in a new repo:

1. **Read the repo first.** Run `ls`, open `package.json` / `pyproject.toml` / `Cargo.toml` / `go.mod`, open the README, open 2-3 representative source files, open the test config.
2. **Interview the user** for the 20% that cannot be inferred:
   - Which conventions are strict vs. suggested?
   - Which files are off-limits (generated, vendored)?
   - What workflow (branches, PRs, commit format)?
   - Any domain glossary?
3. **Draft** using the sections above. Mark uncertainties with `<!-- CONFIRM: … -->`.
4. **Verify commands against current tooling/source.** Run safe authorized checks, diagnose failures, and record unrun or unavailable scope. Do not execute production/mutating commands or repair unrelated infrastructure just to complete the draft.
5. **Resolve essential uncertainties.** Show a draft when the user asked to approve it first. If the changes are already approved and the facts verified, write within that scope without asking for the same permission again. Do not leave unresolved markers in active instructions.
6. **Write `AGENTS.md` at the repo root**, plus only the aliases the table above says are needed (for Claude Code, a `CLAUDE.md` that starts with `@AGENTS.md`).

## Minimal working template

Keep this small and concrete. Expand only with rules the project actually enforces.

```markdown
# <Project Name>

<1-sentence description of what this codebase is.>

## Tech Stack
- <Runtime + version>
- <Language + version + strictness flags>
- <Framework + version>
- <Datastore + version>
- <Test runner + version>

## Commands
- Install:   `<cmd>`
- Dev:       `<cmd>`
- Build:     `<cmd>`
- Typecheck: `<cmd>`
- Lint:      `<cmd>`
- Test:      `<cmd>`
- Format:    `<cmd>`

## Conventions
- <rule 1>
- <rule 2>
- <rule 3>

## Boundaries
- Never <thing 1>
- Never <thing 2>
- Ask before <thing 3>

## Patterns
- <Pattern name>: see `<path/to/example>`.

## Commits
- <format, e.g. Conventional Commits>
- <subject length cap>
```

## Interaction with other skills

- `context-engineering` — this skill is Level 1 of the context hierarchy. `context-engineering` covers the full stack (specs, source files, error output, history).
- `investigate-before-editing` — run it to **read** the code before writing the rules file.
- `no-docs-unless-asked` — exception: the rules file **is** a documentation file the user is asking for, so the rule to avoid creating docs does not apply here.
- `git-hygiene` — the commit that introduces the rules file should follow Conventional Commits (`docs(agents): ...`).

## Verification checklist

Before declaring the rules file done:

- [ ] The file exists at the right path for the project's primary agent (`AGENTS.md` unless otherwise justified).
- [ ] Commands match current source/tooling; safe authorized checks were exercised and any unrun or unavailable scope is identified. Production/mutating commands were not run just to fill a checklist.
- [ ] Tech stack includes specific versions read from the lockfile or manifest, not "latest".
- [ ] Boundaries section lists at least one "never" rule appropriate to this project.
- [ ] At least one `Patterns` entry points at a real, existing file in the repo.
- [ ] No secrets, tokens, or private URLs are in the file.
- [ ] The file is concise and relevant, with conditional detail behind clear references rather than a length quota.
- [ ] If a `CLAUDE.md` exists, it imports the canonical file with `@AGENTS.md` (or is a symlink to it); no alias relies on a Markdown link or prose pointer.
- [ ] Sharing/version-control actions match the requested scope; local personal instructions were not published by default.
