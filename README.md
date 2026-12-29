<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/shelf-dark.svg">
  <img src="assets/shelf-light.svg" alt="Two bookshelves with one book per skill. Filled books are installed, outlined ones are found on demand, and one orange book is pulled out for the current task." width="100%">
</picture>

# skills

**A working library of agent skills for software, cloud, and security work.**
Install a few. The rest stays on the shelf until a task needs it.

<p>
<a href="https://github.com/caiolombello/skills/actions/workflows/validate.yml"><img alt="Validation status" src="https://github.com/caiolombello/skills/actions/workflows/validate.yml/badge.svg?branch=main"></a>
<!-- skill-count:start -->
<a href="CATALOG.md"><img alt="80 skills" src="https://img.shields.io/badge/skills-80-1f3a44"></a>
<!-- skill-count:end -->
<a href="https://agentskills.io/specification"><img alt="Format: Agent Skills" src="https://img.shields.io/badge/format-Agent%20Skills-1f3a44"></a>
<a href="#license"><img alt="License: MIT with exceptions" src="https://img.shields.io/badge/license-MIT%20with%20exceptions-1f3a44"></a>
</p>

A skill is a folder with a `SKILL.md`: when to use it, how to do the work, and
often scripts and references. An agent sees the name and description, then loads
the rest only when a task matches. Most of these avoid client-specific features, so
they fit Claude Code, Codex, OpenCode, Kiro, and other tools that read `SKILL.md`. [Provider setup](setup/README.md) lists paths and what was tested.

## Quickstart

**Ask your agent.** Paste this into Claude Code, Codex, or any agent with a shell:

> Look at https://github.com/caiolombello/skills and install what fits me and this
> project. Follow INSTALL.md in that repository.

[INSTALL.md](INSTALL.md) tells the agent to pick a few skills, read them, preview,
and leave your settings alone.

**Or choose yourself.** This needs Git and Python 3.9 or later, and asks before it writes:

```sh
git clone https://github.com/caiolombello/skills.git
cd skills
python3 setup/install.py
```

It finds your clients, looks at your project, and suggests skills with the reason
for each. The same script also works without questions:

```sh
python3 setup/install.py --list
python3 setup/install.py --provider auto --skill diagnose --skill code-review          # preview
python3 setup/install.py --provider auto --skill diagnose --skill code-review --apply
python3 setup/install.py --status        # also --update, --uninstall and --rollback
```

**Or use the tool you already have:**

```sh
npx skills add caiolombello/skills --skill diagnose           # skills CLI, this project; -g for all
claude plugin marketplace add caiolombello/skills             # Claude Code, one area
claude plugin install caio-security@caio-skills
```

Use one method per skill, or your client lists it twice. [Provider setup](setup/README.md)
covers every client, area, and option.

For UI work, also paste the
[frontend quality bar](frontend-design/assets/agents-snippet.md) into your project's
`AGENTS.md`. The frontend skills are available as a plugin too; see
[provider setup](setup/README.md).

## Why not install everything

Clients limit how much of the skill list they show. Past that limit, descriptions
are cut or dropped, and the agent sees a name with no reason to use it.

[`search-skill-catalog`](search-skill-catalog/SKILL.md) helps with a local
search and a prompt hook. When a request matches a skill you have not installed,
the hook points the agent to it. It runs offline, needs a clone of the library, and stays silent otherwise.
[Setup and measurements](search-skill-catalog/references/on-demand-setup.md).

## The shelf

**Bold** skills form the core. An asterisk marks a skill that needs a specific tool.
[CATALOG.md](CATALOG.md) names the tool and describes every skill.

<!-- skill-index:start -->
| Area | Skills |
| --- | --- |
| Plan and decide | [brainstorming](brainstorming/SKILL.md) · [product-management](product-management/SKILL.md) · [delivery-coordination](delivery-coordination/SKILL.md) · [spec-first-planning](spec-first-planning/SKILL.md) · **[executing-plans](executing-plans/SKILL.md)** · [aidlc-workflow](aidlc-workflow/SKILL.md) · [architecture-decision-records](architecture-decision-records/SKILL.md) · [doubt-driven-review](doubt-driven-review/SKILL.md) · [throwaway-prototype](throwaway-prototype/SKILL.md) |
| Write code | **[llm-coding-discipline](llm-coding-discipline/SKILL.md)** · **[investigate-before-editing](investigate-before-editing/SKILL.md)** · [docs-verified-coding](docs-verified-coding/SKILL.md) · [incremental-implementation](incremental-implementation/SKILL.md) · **[test-driven-development](test-driven-development/SKILL.md)** · **[diagnose](diagnose/SKILL.md)** · [performance-optimization](performance-optimization/SKILL.md) · [code-simplification](code-simplification/SKILL.md) · [api-and-interface-design](api-and-interface-design/SKILL.md) · [mcp-development](mcp-development/SKILL.md) · [zoom-out](zoom-out/SKILL.md) |
| Frontend | **[frontend-design](frontend-design/SKILL.md)** · **[frontend-development](frontend-development/SKILL.md)** · [ai-interface-design](ai-interface-design/SKILL.md) · [web-discoverability](web-discoverability/SKILL.md) |
| Review and verify | **[code-review](code-review/SKILL.md)** · **[receiving-code-review](receiving-code-review/SKILL.md)** · **[verification-before-completion](verification-before-completion/SKILL.md)** · [project-verification](project-verification/SKILL.md) · [formal-verification](formal-verification/SKILL.md) |
| Git and pull requests | **[git-hygiene](git-hygiene/SKILL.md)** · [using-git-worktrees](using-git-worktrees/SKILL.md) · [setup-pre-commit](setup-pre-commit/SKILL.md) · **[gh-cli-workflows](gh-cli-workflows/SKILL.md)**\* · [glab-cli-workflows](glab-cli-workflows/SKILL.md)\* · **[pr-workflow](pr-workflow/SKILL.md)** · **[pr-followup](pr-followup/SKILL.md)** · [finishing-a-development-branch](finishing-a-development-branch/SKILL.md) |
| Security | **[security-investigation](security-investigation/SKILL.md)** · [aws-security-incident-response](aws-security-incident-response/SKILL.md) · **[security-audit](security-audit/SKILL.md)** · [security-hardening](security-hardening/SKILL.md) · [aws-security-architecture](aws-security-architecture/SKILL.md) · [aws-security-posture](aws-security-posture/SKILL.md) · **[pass-cli-secrets](pass-cli-secrets/SKILL.md)**\* |
| Cloud and infrastructure | **[awscli-workflows](awscli-workflows/SKILL.md)**\* · **[terraform-iac-expert](terraform-iac-expert/SKILL.md)**\* · [kubectl-workflows](kubectl-workflows/SKILL.md)\* · [helm-workflows](helm-workflows/SKILL.md)\* · [karpenter-workflows](karpenter-workflows/SKILL.md)\* · [container-image-hardening](container-image-hardening/SKILL.md) · [cost-optimization-aws](cost-optimization-aws/SKILL.md) · [monorepo-strategy](monorepo-strategy/SKILL.md) · [backstage-scaffolder-architect](backstage-scaffolder-architect/SKILL.md) |
| Ship and operate | [github-actions-workflows](github-actions-workflows/SKILL.md)\* · [gitlab-ci-workflows](gitlab-ci-workflows/SKILL.md)\* · **[deploy-safety](deploy-safety/SKILL.md)** · [database-migrations](database-migrations/SKILL.md) · [sql-safety-and-tuning](sql-safety-and-tuning/SKILL.md) · [observability](observability/SKILL.md) · **[incident-triage](incident-triage/SKILL.md)** · **[incident-response](incident-response/SKILL.md)** · [runbook-authoring](runbook-authoring/SKILL.md) · [disaster-recovery](disaster-recovery/SKILL.md) |
| Write and communicate | **[natural-writing](natural-writing/SKILL.md)** · [technical-writing](technical-writing/SKILL.md) · [blog-posting](blog-posting/SKILL.md) · [content-production](content-production/SKILL.md) · [architecture-diagrams](architecture-diagrams/SKILL.md) · [atlassian-acli](atlassian-acli/SKILL.md)\* |
| Run agents | **[search-skill-catalog](search-skill-catalog/SKILL.md)** · [project-rules-file](project-rules-file/SKILL.md) · [context-engineering](context-engineering/SKILL.md) · **[dispatching-parallel-agents](dispatching-parallel-agents/SKILL.md)** · [handoff](handoff/SKILL.md) · [codex-claude-resume](codex-claude-resume/SKILL.md)\* · [t3-workflows](t3-workflows/SKILL.md)\* · [computer-use](computer-use/SKILL.md) · [ax](ax/SKILL.md)\* · [rtk-token-optimized-cli](rtk-token-optimized-cli/SKILL.md)\* · [skill-creator](skill-creator/SKILL.md) |
<!-- skill-index:end -->

<details>
<summary>Which one, when several seem to fit</summary>

Workflow precedence: use `brainstorming` to shape vague ideas,
`product-management` to decide outcomes and priorities, `delivery-coordination`
to govern cards and delivery flow, `spec-first-planning` to create the
technical plan, `executing-plans` while working through approved tasks,
`verification-before-completion` before saying done, and
`finishing-a-development-branch` when preparing PR/merge/handoff or worktree
cleanup. Invoke `aidlc-workflow` only when the user explicitly asks for AI-DLC
or an auditable end-to-end lifecycle; it coordinates these skills rather than
replacing them.

For review, `code-review` finds defects in a finished change,
`doubt-driven-review` challenges a consequential decision before it ships, and
`receiving-code-review` handles feedback you received. `pr-workflow` opens a pull
request and `pr-followup` watches it.

For incidents, `incident-triage` reads the first alert, `incident-response` runs a
live outage, and `security-investigation` takes over when an attacker may be
involved. `aws-security-incident-response` covers a compromised AWS account.

For writing, `natural-writing` covers messages, `blog-posting` articles, and
`technical-writing` developer documentation.

</details>

### Skills that live with their tool

These follow the version of a command-line tool, so they stay in its repository.
Install one only if you use the tool:

| Skill | Use it to | Install |
| --- | --- | --- |
| [bornage](https://github.com/caiolombello/bornage/blob/main/skills/bornage/SKILL.md) | Read AWS and Kubernetes inventory: what exists, what uses it, what is unused, exposed, or expiring | `npx skills add caiolombello/bornage` |
| [falatrace](https://github.com/caiolombello/falatrace/blob/main/skills/falatrace/SKILL.md) | Find a recorded meeting and answer from its transcript, with timestamps | `npx skills add caiolombello/falatrace` |

## What to expect from a skill

- **It says when not to use it.** Each description separates close neighbors.
- **It asks for evidence.** A task is done when something was checked, not when the agent says so.
- **It respects your authority.** Loading a skill never approves a deploy, a merge, or a message.
- **Its structure is checked.** CI validates metadata, links, and manifests, and tests the bundled scripts.
  It does not run a model, so it does not certify agent behavior.

Read a skill before you install it, from here or anywhere else. It is a set of
instructions your agent will follow, sometimes with scripts.

## Contributing

Issues and pull requests are welcome, including proposals to cut or merge skills.
Start with [CONTRIBUTING.md](CONTRIBUTING.md) and the [code of conduct](CODE_OF_CONDUCT.md).
Report vulnerabilities privately, as described in [SECURITY.md](SECURITY.md).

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

## License

Original and adapted material is MIT under the root [LICENSE](LICENSE), except
where a skill directory specifies different terms. In particular,
[`ai-interface-design`](ai-interface-design/LICENSE) is source-available with
attribution and a restriction on gambling/betting use; it is not MIT. These terms
also accompany its copy in the frontend package.

`skill-creator/` is a vendored copy of the [official Anthropic skill](https://github.com/anthropics/skills/tree/main/skills/skill-creator) and is licensed under Apache 2.0 — see `skill-creator/LICENSE.txt` and `skill-creator/README.md` for attribution details.
