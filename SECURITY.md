# Security policy

## Report a vulnerability

Use [private vulnerability reporting](https://github.com/caiolombello/skills/security/advisories/new).
Do not open a public issue. Include the skill or script, the steps to reproduce,
and what an attacker gains.

One person maintains this project, so responses are best effort.

## What counts

- A bundled script that runs unintended commands, writes outside its target, or leaks data.
- An instruction that leads an agent to expose secrets, skip a confirmation, or widen its own permissions.
- A way for untrusted content, such as a log, page, or issue, to take control through a skill.
- A credential or private detail committed to this repository.
- A weakness in the installer, its rollback, or the CI workflow.

Bad advice with no security impact is a normal [issue](https://github.com/caiolombello/skills/issues/new/choose).
Report problems in a client, or in a tool that a skill calls, to that project.

## Supported version

Only the current `main` branch receives fixes. Installed copies do not update
themselves; rerun the installer after an update.

## Before you install any skill

A skill is a set of instructions your agent follows with your permissions, and it
may include scripts. Read both first, pin a commit when you need repeatability,
and keep your client's approval prompts on for destructive actions.
