# Provider setup

Reviewed against official documentation on 2026-10-02; client versions named
below are a snapshot from that review, not the current releases. Install only the skills
you need. This setup copies skills or exposes the optional frontend plugin;
it does not install providers, run hooks, configure models, change permissions,
or grant connector access. Python 3.9+ and Git are the only prerequisites for
the local copy workflow.

## The installer

`python3 setup/install.py` works offline, previews by default, and never overwrites
content it did not install. Agents should follow [INSTALL.md](../INSTALL.md).

| Command | What it does |
| --- | --- |
| *(no options, in a terminal)* | Guided setup: suggests, previews, asks, then writes |
| `--recommend [--project DIR] [--for "TASK"]` | Suggests skills with reasons, from fixed rules in [`signals.json`](signals.json) |
| `--list [--area NAME]` | Lists skills by area |
| `--status` | Shows what is current, outdated, edited, linked, or from elsewhere |
| `--provider auto --skill NAME` | Previews an install. Repeat `--skill`, or use `--area NAME` or `--manifest PATH` |
| `--update` | Previews updates of every copy it installed |
| `--uninstall --provider auto --skill NAME` | Previews removal of its copies and links |
| `--rollback ID` | Previews undoing a transaction, removals included |

Add `--apply` to write and `--json` for one JSON document on stdout, with messages on
stderr. Exit codes are 0 for done, 1 for refused, and 2 for wrong usage. A refused
plan or a conflict writes nothing; `--skip-conflicts` does the rest and
leaves the conflicting skills as they are.

`--provider auto` finds your clients and picks the fewest folders that reach them. Codex,
OpenCode, Gemini, and Cursor all read `~/.agents/skills`, so they share one copy. Repeat
`--provider NAME` to choose folders yourself.

`--link` creates links to this checkout instead of copies, so `git pull` updates them
at once and the checkout must stay in place. Links hold no content, so they have no
rollback; remove them with `--uninstall`.

Skills are not installed in bulk by default. A missing name fails before anything is
written. `codex-keep.txt` is the core set for any client, despite its name.

Focused public profiles complement the existing keep-set:

| Profile | Selection |
| --- | --- |
| `writing.txt` | Natural messages and article writing |
| `review.txt` | Code review, feedback handling, verification, and PR workflow |
| `aws-infra.txt` | AWS CLI, infrastructure, security, cost, deployment, and recovery |
| `frontend.txt` | Design, AI interfaces, and frontend implementation |

Use the [generated catalog](../CATALOG.md) for exact membership. Profiles are
additive; selecting a smaller profile does not remove skills already installed.
They do not install CLI dependencies, grant account access, or change models.

## Shrink an old bulk install

If Claude/OpenCode/Gemini/Kiro still have dozens of skills from a previous "install everything", prune **only** symlinks that point into this repo and are not in a keep manifest (real dirs and external skills are preserved). By default every `install-manifests/*.txt` profile counts as keep, so only links to skills that left the manifests are removed. Add `--codex-keep-only` to shrink to the always-on set (`codex-keep.txt` + optional `codex-keep.local.txt`):

```bash
# dry-run: remove links to skills no longer in any manifest
./install-manifests/prune-stale-installs.sh

# dry-run: shrink to the always-on keep-set
./install-manifests/prune-stale-installs.sh --codex-keep-only

# apply (add --apply to either form after reviewing the dry-run)
./install-manifests/prune-stale-installs.sh --codex-keep-only --apply
```

After a `--codex-keep-only` prune, `search-skill-catalog` still finds the unlinked skills. Re-link the ones a machine uses every week.

## Read-only diagnostics and generated catalog

The installer remains standard-library only. Metadata/catalog checks use
the pinned PyYAML dependency and its safe loader; they never execute skill payloads.

```sh
python3 -m pip install -r setup/requirements-checks.txt
python3 -B setup/doctor.py
python3 -B setup/doctor.py --installed --provider codex --provider claude
python3 -B setup/doctor.py --installed --format json
python3 -B setup/build_catalog.py
```

Doctor checks source frontmatter, public profile entries and inline Markdown
local links outside fenced examples, plus scenario shape, unique IDs and fixture
paths in the maintained evaluation datasets. It does not resolve prose/code paths,
reference-style Markdown links, remote URLs or heading anchors. Missing local
references are warnings because some target optional/private skills. In a git
checkout, skill folders matched by `.gitignore` or `.git/info/exclude` (not the
user's global excludes) are private: doctor validates them and lists them
separately, but they are not part of the public skill set, profiles or catalog,
and a public link into one is reported like a missing target, as in CI.
`node_modules`, `__pycache__`, `*.pyc` and `.DS_Store` inside a source skill are
ignored. A checkout that git cannot inspect is an error rather than a guess. `--strict` also fails on warnings; default exit codes are 0 for no blocking errors, 1 for
findings with errors, and 2 for invalid invocation or an unreadable root.

`--installed` explicitly opts into known local provider roots and installer
ownership state under the selected `--home`. It distinguishes valid source
links, managed copies needing updates, local edits, unmanaged divergent copies,
broken links, and duplicate skill names/aliases for the same client. Shared
roots are checked for Codex, Gemini, OpenCode and Cursor; Codex's legacy root
is also inspected. Unknown external links and roots outside the selected home
are not read. No provider is launched and no installation is repaired or pruned.
This is a stable-filesystem inspection, not protection against hostile concurrent
path replacement or a complete inventory of project/plugin discovery roots.

Regenerate the catalog only when authoring an intended source change:

```sh
python3 -B setup/build_catalog.py --apply
```

The default checks freshness and never writes. The generated catalog contains
public source metadata, profiles and scenario links, with no local paths,
credentials, private manifests, gitignored skills, client-version claims or
activation guarantees.

| Provider / local surface | `--provider` | Native destination | Official reference |
|---|---|---|---|
| Codex CLI/IDE/desktop local | `codex` | `~/.agents/skills` | [Build skills](https://learn.chatgpt.com/docs/build-skills) |
| Claude Code local | `claude` | `~/.claude/skills` | [Skills](https://code.claude.com/docs/en/skills) |
| OpenCode | `opencode` | `~/.config/opencode/skills` | [Agent skills](https://opencode.ai/docs/skills/) |
| Gemini CLI | `gemini` | `~/.gemini/skills` | [Agent skills](https://geminicli.com/docs/cli/skills/) |
| Kiro IDE/CLI local | `kiro` | `~/.kiro/skills` | [Agent skills](https://kiro.dev/docs/skills/) |
| Cursor local | `cursor` | `~/.cursor/skills` | [Skills](https://cursor.com/docs/skills) |
| Antigravity IDE/2.0 | `antigravity` | `~/.gemini/config/skills` | [Skills by surface](https://antigravity.google/docs/skills/) |
| Antigravity CLI | `antigravity-cli` | `~/.gemini/antigravity-cli/skills` | [CLI locations](https://antigravity.google/docs/skills/) |

OpenCode's current global path is plural `skills`, not the older singular
`skill` shown in past versions of this README. The installer does not delete
legacy directories. Codex/Gemini/OpenCode/Cursor also discover the shared
`.agents` location: avoid installing duplicate copies into several discovered
roots for the same runtime. Claude and Kiro use their own native roots.

Copies are portable; source checkout symlinks already pointing to this library
are recognized and left unchanged. An existing provider-root alias within the
chosen home (such as `.claude/skills -> .agents/skills`) is respected and
deduplicated. Aliases outside that home are refused. Unmanaged directories,
foreign links, broken links, and edits to managed copies are never overwritten.
This is file installation; provider discovery and activation must be confirmed
in a new/reloaded session. No catalog-budget or cross-version guarantee is made.

## Updates, backup and rollback

```sh
git pull --ff-only
python3 setup/install.py --update
python3 setup/install.py --update --apply
```

Updates compare complete source trees with managed installed snapshots.
`__pycache__`, `*.pyc`, `.DS_Store` and `node_modules` in the source are never
copied. In an installed copy, only what running a skill creates is tolerated
(`__pycache__` folders holding only `*.pyc`, and `.DS_Store`); anything else
there, `node_modules` included, counts as a local edit and is preserved.
No-op reruns produce no new transaction. A managed copy deleted by hand is
installed again. A changed copy is backed up before replacing
it. State, backups and transaction journals are in
`~/.local/state/caiolombello-skills/`; do not remove this directory until you no
longer need rollback. Source-checkout symlinks update with the checkout, outside
the copy installer's transaction history.

Use the transaction ID that `--apply` prints before its first write:

```sh
python3 setup/install.py --rollback TRANSACTION_ID
python3 setup/install.py --rollback TRANSACTION_ID --apply
```

Preview precedes restoration. Rollback verifies current content and backups,
refuses to overwrite edits, and restores only that transaction's destinations.
Undo later transactions first. Empty provider directories and backup history
remain. Rollback restores from backups, so it also works from another clone or
after moving the checkout. Ctrl-C during `--apply` prints the recovery command.
An ownership record whose provider root later became an alias is kept and
reported as a warning; it does not block other skills or providers.
If a process was killed, inspect journals with `status: prepared` and
use that journal's filename ID for recovery; restore only destinations still
matching the recorded before/after snapshot, or absent during a recorded
publishing phase with an intact verified backup. Recovery reconciles ownership
metadata as well as file content. State aliases and invalid journals are refused. A stale `lock` directory requires
manual inspection of whether another installer is running before removing it.
Restoration copies into a journal-owned sibling staging directory on the same
filesystem, verifies its content, then retires the live directory and publishes
staging using renames. Each rename is atomic; the two-renames sequence has a
recoverable absent interval, not a single atomic directory exchange. Interrupted
staging may be retried only if its existing content matches backup content or a
partial byte prefix; edited scratch or live content is refused. Backups remain
intact. After journal completion, an interruption during scratch cleanup may
leave `.caio-rollback-*` siblings for manual inspection; installed content and
ownership are already complete. Filesystems must support ordinary same-directory
rename. Power loss durability/fsync and adversarial concurrent path replacement
are not certified by the process-interruption tests.
Use `--uninstall` to remove skills. Neither command touches skills installed by other tools.

## Native link / command workflows

These commands are alternatives to local copies. Running native add/install or
choosing Import/Install in a provider is an explicit user action: inspect the
package and accept the provider's trust/install prompts. A repository URL alone
does not activate a plugin. Claude/Codex marketplace add registers a source;
plugin install/add separately installs the selected package. Cursor requires the
user to select/install the package; Kiro requires the user to confirm the skill
or Power import. Gemini keeps its native skill-install confirmation. Existing
sessions may require restart/reload and the user should verify discovery there.

Choose one mechanism per skill; do not combine copies and plugins merely to get the same capability twice.

Gemini CLI can fetch one root skill from this repository:

```sh
gemini skills install https://github.com/caiolombello/skills.git --path frontend-design --scope user
gemini skills list --all
```

Repeat with another skill path as needed. Keep Gemini's normal confirmation;
the setup does not pass `--consent`. Kiro's skill importer accepts a GitHub
subdirectory URL, for example
`https://github.com/caiolombello/skills/tree/main/frontend-design`, under
Agent Steering & Skills → Import a skill → GitHub. A repository root is not
a single-skill import URL. Native commands are documented, not executed against
the user's account by the tests here.

## Optional frontend plugin / power

`plugins/caio-frontend` contains the three frontend skills with their references,
assets, and on-demand QA scripts (Python 3.9+; `visual_qa.mjs` also needs Node 18+
and Playwright, which the package does not install).
It has a root Agent Plugins manifest, plus separate compatibility manifests for
Codex, Claude, and Cursor. Repo marketplaces also have distinct formats:

- Codex: `.agents/plugins/marketplace.json`; [package documentation](https://developers.openai.com/plugins/build/plugins).
- Claude: `.claude-plugin/marketplace.json`; [marketplace reference](https://code.claude.com/docs/en/plugins/marketplace-reference).
- Cursor: `.cursor-plugin/marketplace.json`; [plugin reference](https://cursor.com/docs/reference/plugins).
- Kiro Power: root `plugin.json` inside the package; [create powers](https://kiro.dev/docs/powers/create/) and [install powers](https://kiro.dev/docs/powers/installation/).

For a local checkout, inspect the payload before using the provider:

```sh
claude plugin validate ./plugins/caio-frontend
claude --plugin-dir ./plugins/caio-frontend
```

For repository distribution, after these setup artifacts are published:

```sh
claude plugin marketplace add caiolombello/skills
claude plugin install caio-frontend@caio-skills
```

The Claude marketplace also has one plugin per area, such as `caio-security` or
`caio-review`. `build_readme.py` generates those entries from
[`catalog-groups.json`](catalog-groups.json). They read the root folders, so Claude Code
caches a copy of the repository for each plugin, about 7 MB, but loads only the listed skills.

Invoke `/caio-frontend:frontend-design` in Claude. Update with the provider's
marketplace/update mechanism rather than the copy installer's rollback.

At that review, Codex CLI 0.159.0 advertised these native commands (availability
differs across surfaces/versions; check `codex plugin --help` on yours):

```sh
codex plugin marketplace add caiolombello/skills
codex plugin add caio-frontend@caio-skills
```

For local authoring, the marketplace add source can instead be `.` from this
checkout. Do not add the user's personal marketplace automatically. A desktop
local marketplace can be browsed from the plugin directory after restart.
Public universal-directory submission is a separate action and has not occurred.

Cursor: Customize → From GitHub Repository →
`https://github.com/caiolombello/skills`, then choose `caio-frontend`. This uses
the committed Cursor marketplace, not a fabricated public directory listing.
No marketplace listing or cloud sync is enabled automatically.

Kiro: Powers → Add Custom Power → Import power from a folder →
`plugins/caio-frontend`. The native manifest makes this a skills-only power;
there is no MCP companion. Public GitHub power import is supported by Kiro,
but multi-directory selection has not been exercised here. Prefer the verified
single-skill GitHub URLs or local package until that UI path is tested.

OpenCode and Antigravity receive native skill directories through the selective
copy workflow. Their executable/plugin systems are different and no runtime
plugin or extension for them is claimed by this package. Gemini receives native
skills directly; a separate Gemini extension is not required for this workflow.

## Validation and release boundaries

```sh
python3 -m unittest discover -s setup/tests -v
python3 -B setup/doctor.py
python3 -B setup/build_catalog.py
python3 -B setup/build_readme.py
python3 setup/build_frontend.py
claude plugin validate ./plugins/caio-frontend --strict
claude plugin validate . --strict
```

Tests use temporary homes and synthetic skill trees, without launching models
or installing providers. The builder checks versioned payloads against the
original root skills; `--apply` regenerates only those payloads and bundled
license files. Bundle regeneration is a sequential authoring operation, not
the installer transaction system; if interrupted, rerun the builder and checks. It does not change account settings. Keep generated copies
and sources in the same commit; bump every plugin manifest together for releases.

`.github/workflows/validate.yml` runs these inexpensive checks on pushes and
pull requests with Python 3.9/3.14, SHA-pinned actions, a read-only repository
token and no persisted checkout credentials. It does not access AWS, send
messages, publish content, run model evaluations, modify approval rules, or
certify a provider. Browser tests skip when Playwright/Chromium is unavailable;
a successful structural job does not imply those checks ran.

Behavioral model scenarios live under individual skills' `evals/scenarios.json`;
description-only selection cases live in `setup/evals/description-routing.json`.
Run them separately with an explicitly selected, authorized model in an isolated
read-only session. Supply prompts and relevant skill instructions, withhold the
expectations while generating answers, then inspect actual outputs against the
expectations. Include abstention and near misses; record model/version, checked
source revision, deviations and unexecuted integrations. No cost-incurring
model runner is attached to push/PR CI. A simulation is not native discovery,
live cloud validation, or evidence that a message was sent or content published.

Claude manifest validation is executable locally. Codex's plugin-creator helpers
are not available in this executor; the compatible shape was checked against
official documentation and coordinator-provided skill guidance. Portable
manifest/schema fields and local paths are inspected, but Codex/Cursor/Kiro
runtime activation has not been certified. Codex's native catalog query returned
no available entries, so it did not confirm discovery. At that review, Claude 2.1.284 passed
strict package and marketplace validation and completed native marketplace
add/install/list in an isolated `CLAUDE_CONFIG_DIR`; package version 0.1.0 (current at the time) was enabled
and its cached skill payload matched the reviewed bundle. No model was launched
and no real provider account configuration was changed.
Linux filesystem behavior was tested; Windows, remote/cloud and device UI were
not exercised. Local paths do not propagate to cloud sessions automatically.

The AI skill retains its own restricted LICENSE. Do not describe the whole
bundle as MIT or remove existing attributions. Adjacent skills linked from the
three workflows remain optional and are not silently bundled.
