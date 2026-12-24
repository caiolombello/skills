# skills

A provider-agnostic library of **agent skills** for LLM coding assistants that read `SKILL.md`. See [provider setup](setup/README.md) for installation paths and the separate limits of file validation, native discovery, and runtime checks.

## What this is, in 30 seconds

A "skill" is a self-contained folder with a `SKILL.md` (YAML frontmatter +
instructions) plus optional scripts or references. The format follows the
[Open Agent Skills specification](https://agentskills.io/specification) and the
[Codex skill-authoring guidance](https://learn.chatgpt.com/docs/build-skills).
Agents typically inject only `name + description + path` at session start
(**progressive disclosure**). When a task matches, the agent loads the full
body.

**Why this library exists**: most public skill collections are Claude-specific and assume subagents, personas, or slash commands that do not exist in other tools. The skills here drop those assumptions, use plural rules-file vocabulary (`AGENTS.md` / `CLAUDE.md` / `.cursor/rules/` / `.windsurfrules`), and are written to trigger reliably across providers.

**Catalog/context cost:** clients expose skill descriptions differently and may truncate or omit entries under version-specific limits. Keep descriptions concise and discriminating, load details progressively, and verify the installed client's actual behavior instead of assuming a universal character/token budget. Prefer a focused keep-set; keep the rest available for on-demand use.

## Quickstart

Clone the library, then preview and apply only the subset you need:

```sh
git clone https://github.com/caiolombello/skills.git
cd skills
python3 setup/install.py --provider codex --manifest install-manifests/frontend.txt
python3 setup/install.py --provider codex --manifest install-manifests/frontend.txt --apply
```

Use `codex-keep.txt` instead of `frontend.txt` for the existing keep-set.
For narrower selections, use `review.txt`, `writing.txt`, or `aws-infra.txt`.
Repeat `--provider` for the local tools you use. The installer defaults to
preview, preserves other installations, detects managed updates, and provides
backup and rollback. Existing links into this checkout remain links.

The generated [full catalog](CATALOG.md) lists every source description,
profile membership, and available behavioral scenarios. Preview repository or
local installation problems without changing anything:

```sh
python3 -m pip install -r setup/requirements-checks.txt
python3 -B setup/doctor.py
python3 -B setup/doctor.py --installed --provider codex
```

The diagnostic reports issues; it never repairs or prunes installations.

For UI work with any model (Codex/GPT, Claude, Gemini, Cursor), install the
frontend subset and paste
[`frontend-design/assets/agents-snippet.md`](frontend-design/assets/agents-snippet.md)
into your project's `AGENTS.md` so every UI change goes through the same brief,
craft defaults, and screenshot-critique loop. Model-specific tips:
[`frontend-design/references/model-notes.md`](frontend-design/references/model-notes.md).

See [provider setup](setup/README.md) for the verified destinations, native
GitHub/CLI imports, optional frontend plugin/power, update commands, and test
limits. Codex, Claude, Cursor and Kiro use different package manifests; the
repository does not claim one universal plugin format or automatic cloud sync.

### Suggested starter set (universal)

| Skill | One-liner |
|-------|-----------|
| [`llm-coding-discipline`](./llm-coding-discipline) | Baseline anti-failure-mode behaviors. |
| [`investigate-before-editing`](./investigate-before-editing) | Read code + conventions before editing. |
| [`diagnose`](./diagnose) | Disciplined bug / flaky-test loop. |
| [`code-review`](./code-review) | Find supported defects with review depth proportional to risk. |
| [`git-hygiene`](./git-hygiene) | Safe git defaults, Conventional Commits. |
| [`no-docs-unless-asked`](./no-docs-unless-asked) | Stop unrequested README/CHANGELOG creation. |
| [`search-skill-catalog`](./search-skill-catalog) | Find any other skill here when a task needs it. |
| [`verification-before-completion`](./verification-before-completion) | Prove done with evidence. |

### On-demand (found when a task needs them)

Install the core and let [`search-skill-catalog`](./search-skill-catalog) find the rest: a prompt hook suggests matching skills that are not installed. [Setup and measurements](search-skill-catalog/references/on-demand-setup.md).

See [`install-manifests/codex-on-demand.txt`](./install-manifests/codex-on-demand.txt) for situational skills (`aidlc-workflow`, `mcp-development`, `deploy-safety`, CI workflows, migrations, FinOps, observability, AWS security, planning, …). Symlink individual folders only when you need them:

```bash
ln -sfn "$PWD/deploy-safety" ~/.agents/skills/deploy-safety
```


### Migrate from an old bulk install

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

### Anti-pattern: install everything

**Do not bulk-symlink the whole library into Codex.** That recreates description truncation and skill omission. The repo is the library; the agent path is a curated projection.

If you need a larger set in a particular client, verify its current discovery/context behavior and grow deliberately from the keep-set.

## Full catalog

Every skill below is independent — pick exactly what you need. Skills marked **tooling-specific** have a hard dependency on a tool other than the agent itself; skip them if you do not use that tool.

### Core coding workflow

| Skill | What it does |
|-------|--------------|
| [`llm-coding-discipline`](./llm-coding-discipline) | Baseline behaviors to prevent the common LLM failure modes: silent assumptions, sycophancy, overengineering, scope creep, skipped verification. Apply before anything non-trivial. |
| [`project-rules-file`](./project-rules-file) | Create, audit, and maintain `AGENTS.md` / `CLAUDE.md` / `.cursor/rules/` and friends — the single highest-leverage context for any coding agent. |
| [`context-engineering`](./context-engineering) | Curate the right context at the right time. Hierarchy from rules file → spec → source → errors → history. Anti-patterns for context starvation / flooding / staleness. |
| [`brainstorming`](./brainstorming) | Refine rough ideas before planning or coding. Socratic questions, option tradeoffs, explicit assumptions, recommended next artifact. |
| [`product-management`](./product-management) | Decide what product work should happen and why: outcomes, evidence, metrics, roadmap themes, prioritization, and stakeholder tradeoffs. |
| [`delivery-coordination`](./delivery-coordination) | Keep intake, cards, backlog readiness, ownership, dependencies, blockers, delivery status, and follow-up aligned. |
| [`spec-first-planning`](./spec-first-planning) | Specify → Plan → Tasks → Implement. Lightweight spec, dependency map, ordered verifiable tasks. For anything non-trivial. |
| [`aidlc-workflow`](./aidlc-workflow) | Explicit, on-demand AI-DLC coordinator: compose adaptive phases, depth, gates and traceability from the focused skills already in this library. Defers to a complete native upstream runtime when present. |
| [`zoom-out`](./zoom-out) | Produce a higher-level map of an area of code — modules, callers, gotchas — before diving in. |
| [`throwaway-prototype`](./throwaway-prototype) | Build a disposable prototype to answer one design question. Logic branch (terminal) or UI branch (variants on one route). |
| [`frontend-design`](./frontend-design) | Design, build, or review user-facing UI to an explicit quality bar: design brief, visual direction, craft defaults, states, accessibility, and a screenshot-critique loop with bundled lint, audit, and contrast tools. |
| [`ai-interface-design`](./ai-interface-design) | Extend frontend design for AI-native products: model states, streaming, tools, generated artifacts, trust, user control, visual specificity, and value evidence. Custom source-available terms exclude gambling use. |
| [`frontend-development`](./frontend-development) | Implement production frontend UI in the project’s stack (or a minimal new one) and design system, with complete states, accessibility, security, tests, and frontend-design's visual gate. |
| [`web-discoverability`](./web-discoverability) | SEO and discoverability review/fixes: indexing, robots.txt, canonicals, sitemaps, hreflang, JSON-LD, Core Web Vitals, AI search and crawlers, agent readiness — read-only by default, no ranking promises. |
| [`docs-verified-coding`](./docs-verified-coding) | Detect version → fetch official docs → implement as documented → cite the source. Prevents the "library API invented from memory" failure mode. |
| [`investigate-before-editing`](./investigate-before-editing) | Forces the agent to read relevant code and learn repo conventions before changing anything. Match house style, never invent symbols. |
| [`incremental-implementation`](./incremental-implementation) | Build in small usable slices, verify each, and commit only within the authorized workflow. |
| [`executing-plans`](./executing-plans) | Execute an approved plan task-by-task with TDD, verification, and checkpoints. Stops when the plan conflicts with reality. |
| [`test-driven-development`](./test-driven-development) | Red-green-refactor with vertical slices. Bug fixes via the Prove-It pattern (reproduce with a test before fixing). |
| [`verification-before-completion`](./verification-before-completion) | Prove work is complete before saying done. Records exact checks run, skipped checks, and evidence quality. |
| [`project-verification`](./project-verification) | Create or maintain a reusable project-specific verification procedure: isolated launch, doctor, real journeys, evidence, cleanup and drift checks. |
| [`formal-verification`](./formal-verification) | Create and maintain scoped formal checks, code/model correspondence, bounds, counterexamples and proof drift; includes an isolated finite-state calibration example. |
| [`api-and-interface-design`](./api-and-interface-design) | Stable API design — REST / GraphQL / gRPC / webhooks / events / SDK. Versioning, deprecation lifecycle, error shapes, contract testing. |
| [`mcp-development`](./mcp-development) | Secure MCP client/server development — protocol and SDK selection, trust boundaries, strict tool contracts, per-call authorization, sandboxing, poisoning defenses, and adversarial tests. |
| [`diagnose`](./diagnose) | Disciplined debug loop: feedback-loop-first, reproduce, hypothesise, instrument, fix, regression-test, cleanup. For hard bugs, flaky tests, perf regressions. |
| [`performance-optimization`](./performance-optimization) | Measure → identify → fix → verify → guard. Profile before optimizing. Frontend, backend, DB, build. |
| [`code-review`](./code-review) | Review actionable defects and material risks, with supported scenarios and proportionate depth. |
| [`receiving-code-review`](./receiving-code-review) | Process PR/MR review feedback: classify accept/clarify/defer/reject, apply surgically, verify, and respond with evidence. |
| [`code-simplification`](./code-simplification) | Reduce complexity while preserving exact behavior. Chesterton's Fence; rule of three; refactor split from feature work. |
| [`security-hardening`](./security-hardening) | Application-layer security — OWASP Top 10 patterns for input validation, authn/authz, injection, SSRF, CSP. Separate from container/IaC/secret storage. |
| [`security-audit`](./security-audit) | Source-first vulnerability review and, on explicit request, a full multi-phase audit: candidate gate, `confirmed`/`needs_validation`/`rejected` verdicts, sandboxed execution only, coverage ledger, independent verification, and validated findings. |
| [`doubt-driven-review`](./doubt-driven-review) | Independently challenge consequential decisions or uncertain correctness claims when the risk justifies it. |
| [`dispatching-parallel-agents`](./dispatching-parallel-agents) | Coordinate parallel subagents or sessions safely with tight briefs, file ownership, worktree isolation, and result synthesis. |
| [`no-docs-unless-asked`](./no-docs-unless-asked) | Blocks the reflex to create `README.md`, `CHANGELOG.md`, `ARCHITECTURE.md` etc. "to be helpful". Updates to existing docs are fine. |

Workflow precedence: use `brainstorming` to shape vague ideas,
`product-management` to decide outcomes and priorities, `delivery-coordination`
to govern cards and delivery flow, `spec-first-planning` to create the
technical plan, `executing-plans` while working through approved tasks,
`verification-before-completion` before saying done, and
`finishing-a-development-branch` when preparing PR/merge/handoff or worktree
cleanup. Invoke `aidlc-workflow` only when the user explicitly asks for AI-DLC
or an auditable end-to-end lifecycle; it coordinates these skills rather than
replacing them.

### Git & version control

| Skill | What it does |
|-------|--------------|
| [`git-hygiene`](./git-hygiene) | Read-before-write, Conventional Commits, safe push/force-push rules, amend guardrails, reflog recovery, secret checks before commit. |
| [`using-git-worktrees`](./using-git-worktrees) | Isolate parallel branches and risky experiments with git worktrees. Explicit base branch, no secret copying, safe cleanup. |
| [`finishing-a-development-branch`](./finishing-a-development-branch) | Final branch wrap-up: inspect diff, run required checks, summarize evidence, and present merge/PR/keep/discard options. |
| [`setup-pre-commit`](./setup-pre-commit) | Install pre-commit hooks (`pre-commit` / lefthook / Husky). Format, lint, typecheck, secret-scan before every commit. |
| [`gh-cli-workflows`](./gh-cli-workflows) | **tooling-specific: requires `gh`.** Keeps `gh` commands pointed at the right GitHub account when the machine has multiple accounts and SSH host aliases. |
| [`glab-cli-workflows`](./glab-cli-workflows) | **tooling-specific: requires `glab`.** GitLab CLI companion — correct host + account selection, multi-instance, token scoping. |
| [`atlassian-acli`](./atlassian-acli) | **tooling-specific: requires `acli`.** Jira/Confluence Cloud via Atlassian CLI — Markdown bodies converted to ADF via `scripts/md2adf.py` (acli does not render Markdown), multi-account OAuth. |
| [`pr-workflow`](./pr-workflow) | PRs / MRs that reviewers can actually review. Title + body structure, before/after screenshots for visual changes, draft vs ready, pre-flight checklist, merge strategies. Host-agnostic. |

### Infra & cloud

| Skill | What it does |
|-------|--------------|
| [`architecture-diagrams`](./architecture-diagrams) | Create and review professional, editable Draw.io or Excalidraw diagrams for software, cloud, Kubernetes, C4, topology, sequence, BPMN, and infrastructure, with official icon provenance and structural/visual validation. |
| [`awscli-workflows`](./awscli-workflows) | **tooling-specific: requires `aws`.** Read-only inventory, diagnosis and verification with explicit `--profile`/`--region`, target pre-flight and output control. Infrastructure changes are routed to Terraform (`terraform-iac-expert`). |
| [`aws-security-architecture`](./aws-security-architecture) | Preventive AWS security architecture and review across accounts, identity, network and edge (WAF, Network Firewall, DNS Firewall, certificates), data, logging, workloads, and cross-account automation. |
| [`aws-security-posture`](./aws-security-posture) | Security Hub / Security Hub CSPM and compliance-control governance, plus rollout, coverage, and cost of GuardDuty, Inspector, Macie, Access Analyzer, Detective, and Security Lake: validate findings, prioritize contextual risk, manage exceptions, plan remediation, and revalidate. |
| [`aws-security-incident-response`](./aws-security-incident-response) | AWS compromise response for GuardDuty/IAM/root/compute/S3/container/data events: preserve evidence, contain reversibly, eradicate, recover, and improve detections. |
| [`cost-optimization-aws`](./cost-optimization-aws) | FinOps discipline for AWS: visibility (CUR + tagging), right-sizing, Savings Plans, NAT/data-transfer waste, CloudWatch Logs hygiene. |
| [`kubectl-workflows`](./kubectl-workflows) | **tooling-specific: requires `kubectl`.** Explicit `--context`/`--namespace`, server-side dry-run + diff, `kubectl debug` over `exec`, safe deletes. |
| [`karpenter-workflows`](./karpenter-workflows) | **tooling-specific: requires `kubectl`; provider docs required; cloud CLI may be needed for provider-side verification.** Safe design, tuning, and troubleshooting of Karpenter `NodePool` / `NodeClass` capacity control. |
| [`helm-workflows`](./helm-workflows) | **tooling-specific: requires `helm`.** Chart authoring + safe upgrade. `helm diff` before upgrade, automatic rollback on failure (`--atomic` on Helm 3, `--rollback-on-failure` on Helm 4), values hierarchy, ArgoCD/Helmfile patterns. |
| [`terraform-iac-expert`](./terraform-iac-expert) | **tooling-specific: requires Terraform/OpenTofu.** Module design, project structure, state, testing, governance. Detailed knowledge base in `references/best-practices.md`. |
| [`container-image-hardening`](./container-image-hardening) | Secure, fast, small container images. Dockerfile structure, BuildKit cache mounts, multi-arch, Trivy/Grype scan, Syft SBOM, cosign; rebuild to fix CVEs (Copacetic only as an emergency patch). |
| [`monorepo-strategy`](./monorepo-strategy) | Task runner + affected-graph + remote cache + boundary enforcement. Turborepo / Nx / Bazel / pnpm-Yarn-uv-Cargo workspaces. Polyglot-ready. |

### Release & production operations (SRE)

| Skill | What it does |
|-------|--------------|
| [`github-actions-workflows`](./github-actions-workflows) | **tooling-specific: requires GitHub Actions.** OIDC, SHA-pinned actions, least-privilege permissions, caching, concurrency, path filters, composite vs reusable. |
| [`gitlab-ci-workflows`](./gitlab-ci-workflows) | **tooling-specific: requires GitLab CI.** `rules:` + `needs:` DAGs, OIDC federated cloud auth, `include:` templates, parent-child pipelines. |
| [`deploy-safety`](./deploy-safety) | Progressive delivery: canary / blue-green / rolling / feature flags. Rollback-first, SLO-gated, DB expand-contract migrations, Kubernetes probe discipline. |
| [`database-migrations`](./database-migrations) | Safe production schema changes. Expand/contract, online DDL, `CONCURRENTLY`, `NOT VALID`, throttled backfills, lock timeouts, ORM + `pt-osc` / `gh-ost` / Atlas. |
| [`disaster-recovery`](./disaster-recovery) | Backups that restore, RTO/RPO per domain, 3-2-1-1-0, restore tests as SLIs, quarterly drills, ransomware-specific hardening. |
| [`observability`](./observability) | Golden signals, SLIs/SLOs, burn-rate alerts, cardinality control, structured logs, OpenTelemetry traces, dashboards that work at 3am. |
| [`incident-response`](./incident-response) | Live incident command: declare → triage → stabilize → communicate → resolve → blameless postmortem. Pair with `aws-security-incident-response` for AWS compromise. |
| [`incident-triage`](./incident-triage) | First-response from a pasted PagerDuty/Alertmanager/monitoring alert — normalize, scope, gather Grafana/kubectl/AWS evidence. Not full IC command (use `incident-response`). |
| [`security-investigation`](./security-investigation) | Investigate suspicious activity on any platform: passive IP/domain enrichment (whois, ASN, reputation) with a bundled script, log correlation, forensic preservation, and severity by where the attacker could get, not by the finding's label. |
| [`runbook-authoring`](./runbook-authoring) | Write runbooks that on-call can follow at 3am. Scoped per alert, copy-paste commands, verify-after-action, escalation on top. |
| [`architecture-decision-records`](./architecture-decision-records) | Capture significant decisions as short, immutable ADRs (MADR format). Supersede instead of edit. Linked from the rules file. |

### Secrets & services

| Skill | What it does |
|-------|--------------|
| [`pass-cli-secrets`](./pass-cli-secrets) | **tooling-specific: references Proton Pass CLI and Bitwarden CLI.** Secrets hygiene with store routing by owner: personal creds via pass-cli, organization/team creds via `bw` (Bitwarden or Vaultwarden), AWS Secrets Manager / SSM for workloads. Swap the CLI layer for your own secret backend if different (1Password CLI, `pass`, HashiCorp Vault CLI, etc.) — the discipline ("AI-blind piping", "never echo the value") transfers. |
| [`ax`](./ax) | **tooling-specific: requires [`ax`](https://ax.yusuke.run).** AI-era curl — fetch/discover/extract web pages as structured, token-cheap output instead of curl + throwaway parsers. |

### Productivity & meta

| Skill | What it does |
|-------|--------------|
| [`handoff`](./handoff) | Produces a concise handoff briefing: what was done, what's pending, important context. |
| [`ultrathink`](./ultrathink) | Opt-in rigor preference: edge cases, a security pass and self-review when the user asks for extra care. Does not change model or effort. |
| [`rtk-token-optimized-cli`](./rtk-token-optimized-cli) | **tooling-specific: requires [RTK](https://github.com/rtk-ai/rtk).** When to use RTK to compress noisy CLI output (git diff, kubectl logs, test runners, aws cli). |
| [`codex-claude-resume`](./codex-claude-resume) | **tooling-specific: requires Claude Code local session history.** Lists, inspects and imports local Claude Code sessions so you can continue the work in another agent. |
| [`natural-writing`](./natural-writing) | Write natural messages, emails, group notices, and everyday replies with appropriate voice and formality. Preserve facts and commitments; optional personal samples through `write-like-me`. |
| [`technical-writing`](./technical-writing) | Structure developer tutorials, how-to guides, references and explanations around the reader's task, verified examples and version scope; complements natural-writing. |
| [`content-production`](./content-production) | Create/edit video, images, voiceovers, podcasts, music/SFX and marketing packages, with local/paid routes, source consistency, audio mixing and export QA. |
| [`computer-use`](./computer-use) | Operate an actually available UI through observe, act, verify and recovery; preserve session ownership and distinguish input delivery from confirmed effects. |
| [`t3-workflows`](./t3-workflows) | **tooling-specific: T3 Code.** Route delegation, schedules/webhooks, continuation and supported surfaces through current app-owned tools. |
| [`blog-posting`](./blog-posting) | Draft and edit articles with a clear purpose, supported claims, and the author's voice. Complements `natural-writing`; the bundled lint offers advisory review, not an authorship test. |
| [`pr-followup`](./pr-followup) | Follow a requested PR/MR through checks and verified feedback, using native events when available, preserving scope and stopping before any unauthorized merge. |
| [`backstage-scaffolder-architect`](./backstage-scaffolder-architect) | Generates Backstage Scaffolder templates (template.yaml + skeleton) using `${{ ... }}` consistently in template.yaml and skeleton content, file names and paths. Useful if you run a Backstage developer portal. |
| [`search-skill-catalog`](./search-skill-catalog) | Search the local library offline and load the best match, with a prompt hook that suggests skills you have not installed. |
| [`skill-creator`](./skill-creator) | Official Anthropic skill for creating and iteratively improving skills. Vendored from [anthropics/skills](https://github.com/anthropics/skills) under Apache 2.0. |
| [`skill-creator-opencode`](./skill-creator-opencode) | Adapter that runs the skill-creator trigger-eval loop against OpenCode instead of `claude -p`. Works with any provider / model. |

For writing, `natural-writing` is the general keep-set skill; `blog-posting`
adds article-specific structure and verification on demand. `technical-writing`
owns developer-document purpose and usable examples. The optional `write-like-me`
plugin retrieves real style examples; these workflows do not require it.
Installation enables selection, not guaranteed invocation on every
turn. Put an explicitly requested universal style preference in the applicable
rules file rather than relying on skill discovery alone.

## Install (tiered)

For review, `code-review` owns the risk-based finding policy.
`doubt-driven-review` is an optional
independent challenge for consequential uncertainty, and
`receiving-code-review` handles verified feedback. Opening a PR belongs to
`pr-workflow`; ongoing requested monitoring belongs to `pr-followup`.

Optional project review guidance and a PT-BR global-quality output snippet live
under [project-rules-file](project-rules-file/SKILL.md). They are not installed
as rules merely by installing a skill. Behavioral exercises live in
[code-review/evals/scenarios.json](code-review/evals/scenarios.json) and
[pr-followup/evals/scenarios.json](pr-followup/evals/scenarios.json); they do not
certify native discovery, host approvals, or production behavior.

| Manifest | Purpose |
|---|---|
| `install-manifests/codex-keep.txt` | Existing public keep-set |
| `install-manifests/codex-on-demand.txt` | Situational skills; select what is relevant |
| `install-manifests/frontend.txt` | Focused frontend design, implementation, AI interface and web discoverability subset |
| `install-manifests/review.txt` | Code review, review follow-up and evidence |
| `install-manifests/aws-infra.txt` | AWS infrastructure, security and recovery work |
| `install-manifests/agent-workflows.txt` | Optional agent runtime and verification workflows |
| `install-manifests/writing.txt` | Messages and articles |
| `install-manifests/content.txt` | Optional content production workflows |
| `install-manifests/codex-keep.local.txt` | Gitignored private/company subset; copy from `codex-keep.local.example.txt` and explicitly opt in |

Use [the selective installer and native provider instructions](setup/README.md).
Do not bulk-install the library or run a prune operation as part of installation.
Leave `~/.codex/skills/.system` and synced/plugin caches untouched. Installation
paths, skill discovery, account plugin activation and cloud distribution are
separate concerns.

## Skill anatomy

```
<skill-name>/
  SKILL.md          # YAML frontmatter (name + description) and instructions
  agents/
    openai.yaml     # optional Codex/ChatGPT UI metadata and dependencies
  scripts/          # optional helpers
  references/       # optional longer docs loaded on demand
```

### Description rules (summary)

- Trigger = **when**, not a workflow essay.
- Distinct branches only; no synonym lists.
- Prefer concise always-on descriptions; the bundled validator caps them at 1024 characters.
- YAML-safe (quote if needed); no `<`/`>`.
- Aggregate catalog budget matters more than per-skill max — see CONTRIBUTING.

Validate with `skill-creator/scripts/quick_validate.py` and optional trigger evals via `skill-creator-opencode/`.

See [`skill-creator-opencode/SMOKE-AUDIT-2026-05-10.md`](./skill-creator-opencode/SMOKE-AUDIT-2026-05-10.md) for a historical trigger quality report (a 2026-05-10 snapshot; skill names and descriptions have changed since).

## Credits

Several skills here are **inspired by** excellent upstream projects — rewritten
to be provider-agnostic and consistent with the rest of the library. See
[CREDITS.md](CREDITS.md) for the complete provenance, including
[addyosmani/agent-skills](https://github.com/addyosmani/agent-skills),
[mattpocock/skills](https://github.com/mattpocock/skills),
[obra/superpowers](https://github.com/obra/superpowers),
[aws/agent-toolkit-for-aws](https://github.com/aws/agent-toolkit-for-aws),
[awslabs/aidlc-workflows](https://github.com/awslabs/aidlc-workflows),
[heliocosta-dev/revenue-centric-design](https://github.com/heliocosta-dev/revenue-centric-design),
[modelcontextprotocol/modelcontextprotocol](https://github.com/modelcontextprotocol/modelcontextprotocol),
[cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill),
[GoogleChrome/modern-web-guidance-src](https://github.com/GoogleChrome/modern-web-guidance-src),
[pbakaus/impeccable](https://github.com/pbakaus/impeccable),
[AgriciDaniel/claude-seo](https://github.com/AgriciDaniel/claude-seo),
[heygen-com/hyperframes](https://github.com/heygen-com/hyperframes),
the [NSA MCP security design guide](https://media.defense.gov/2026/Jun/02/2003943289/-1/-1/0/CSI_MCP_SECURITY.PDF),
and the other reviewed sources.

## Contributing

PRs welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for conventions (skill layout, description style, install tiers, how to propose a new skill, how to suggest cuts or merges).

## License

Original and adapted material is MIT under the root [LICENSE](LICENSE), except
where a skill directory specifies different terms. In particular,
[`ai-interface-design`](ai-interface-design/LICENSE) is source-available with
attribution and a restriction on gambling/betting use; it is not MIT. These terms
also accompany its copy in the frontend package.

`skill-creator/` is a vendored copy of the [official Anthropic skill](https://github.com/anthropics/skills/tree/main/skills/skill-creator) and is licensed under Apache 2.0 — see `skill-creator/LICENSE.txt` and `skill-creator/README.md` for attribution details.
