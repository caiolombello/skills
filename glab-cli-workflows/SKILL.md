---
name: glab-cli-workflows
description: Use when running glab against more than one GitLab host or account (gitlab.com plus self-managed, SSH aliases, several remotes), or when MR/push calls fail with 403 or the wrong project.
---

# GitLab CLI (`glab`) Workflows

GitLab's `glab` CLI is the official equivalent of GitHub's `gh`. It supports creating MRs, listing issues, watching pipelines, managing releases — all from the terminal. Like `gh`, it has **one active auth context per host** at a time, which becomes a problem when a machine talks to multiple GitLab accounts or a mix of `gitlab.com` + self-hosted GitLab.

This skill is the GitLab companion of [`gh-cli-workflows`](../gh-cli-workflows). Most rules transfer; the vocabulary and commands differ.

## Golden rules

1. **Verify the auth host matches the remote host.** The classic failure: `glab mr create` against a self-hosted GitLab while authenticated only to `gitlab.com`, or vice versa.
2. **Use a fully qualified `--repo https://HOST/GROUP/PROJECT` for project commands when the host is ambiguous.** For host-scoped operations use that command's documented `--hostname` or `GITLAB_HOST` route; `--host` is not a universal flag. Do not trust the working-directory remote alone.
3. **Authenticate once per host.** `glab auth login --hostname gitlab.example.com` gives you a distinct token per host.
4. **Short-lived tokens.** Prefer Personal Access Tokens with minimal scopes; rotate. Do not commit `GITLAB_TOKEN` to dotfiles.
5. **Use `glab auth status` at the start of any risky action.** Catches wrong-account drift before it causes a 403.

## Initial setup

### Install

```bash
# macOS
brew install glab
# Other platforms: use the package manager or the release page linked from
# https://gitlab.com/gitlab-org/cli (verify checksums/signatures published with the release)
```

### Authenticate (one host at a time)

```bash
# Default: gitlab.com
glab auth login --hostname gitlab.com

# Self-hosted instance
glab auth login --hostname gitlab.internal.example.com

# Multiple accounts on the SAME host (e.g., two gitlab.com identities):
# glab does not support this as cleanly as gh does.
# Workaround: separate config files per account (see "Multi-account on same host" below).
```

List configured hosts:

```bash
glab auth status
# Hostname: gitlab.com
#   ✓ Logged in as alice (oauth_token)
#   ✓ Token: *******************
# Hostname: gitlab.internal.example.com
#   ✓ Logged in as alice.work (personal_access_token)
```

## Pre-flight — always check first

Before any command that creates, updates, or destroys, run this sequence:

```bash
# 1. Where am I?
glab auth status

# 2. Where is the git remote pointing?
git remote -v
# origin  git@gitlab.com:alice/my-project.git (fetch)
# origin  git@gitlab.com:alice/my-project.git (push)

# 3. What's the current branch?
git branch --show-current
```

If `auth status` host and `remote -v` host disagree → stop. Fix auth before running `glab mr create`.

## Multi-remote / multi-host pattern

A repo with both a public mirror on gitlab.com and an internal GitLab:

```
$ git remote -v
origin    git@gitlab.com:public-org/my-project.git (fetch/push)
internal  git@gitlab.internal:private-group/my-project.git (fetch/push)
```

Every `glab` command becomes ambiguous. Be explicit:

```bash
# Against the internal remote's project:
glab mr create --source-branch feature/xyz \
  --target-branch main \
  --repo https://gitlab.internal.example.com/private-group/my-project

# Against origin (gitlab.com) — default host:
glab mr create --source-branch feature/xyz \
  --target-branch main \
  --repo public-org/my-project
```

### SSH config pattern

Mirror what works on GitHub: distinct SSH Host aliases for each account / instance.

```sshconfig
# ~/.ssh/config
Host gitlab.com
  HostName gitlab.com
  User git
  IdentityFile ~/.ssh/id_gitlab_public

Host gitlab-internal
  HostName gitlab.internal.example.com
  User git
  IdentityFile ~/.ssh/id_gitlab_internal
```

Then in a repo:

```bash
git remote set-url origin git@gitlab-internal:private-group/my-project.git
```

SSH aliases select Git's configured transport identity. `glab` resolves the GitLab API host from its repository/configuration inputs, which can differ from that alias:

- If a remote uses `git@gitlab-internal:...`, confirm how the installed client resolves that alias; do not invent a hostname by appending a suffix.
- **Fix**: for project commands pass a real-host repository URL with `--repo`; use documented host-specific inputs for other commands. Do not change Git remotes or SSH configuration unless that change is requested.

The [MR list reference](https://docs.gitlab.com/cli/mr/list/) documents full repository URLs; the [login reference](https://docs.gitlab.com/cli/auth/login/) documents `--hostname`, stdin and host-scoped environment overrides. Verify the target without changing the user's account/configuration as a test.

## Multi-account on the same host

`glab` does not natively support multiple accounts on the **same** host. Two viable workarounds:

### Option A: environment variable override

Source the token from your secret store without putting it in argv, history, or `.envrc`; routing by owner (personal vs organization vault) is in [`pass-cli-secrets`](../pass-cli-secrets). Use that store's stdout-only retrieval (`<secret-stdout-command>` below is a placeholder for it) and set `GITLAB_TOKEN` for a single command; an environment variable is not part of `glab`'s argument list:

```bash
GITLAB_TOKEN="$(<secret-stdout-command>)" \
  glab mr list --repo 'https://<gitlab-host>/<group>/<project>'
```

For a one-time login, `glab auth login --stdin` reads the token from standard input; set the intended host explicitly:

```bash
<secret-stdout-command> | glab auth login --hostname <gitlab-host> --stdin
```

Never put a token value in `.envrc`, shell history, or command arguments.

### Option B: separate `GLAB_CONFIG_DIR`

```bash
alias glab-work='GLAB_CONFIG_DIR=$HOME/.config/glab-work glab'
alias glab-personal='GLAB_CONFIG_DIR=$HOME/.config/glab-personal glab'

glab-work auth login --hostname gitlab.com
glab-personal auth login --hostname gitlab.com
```

Two aliases; two distinct configs; never confused.

## Common commands

### MRs

```bash
# Create
glab mr create \
  --source-branch "$(git branch --show-current)" \
  --target-branch main \
  --title "feat(auth): add SSO support" \
  --description-file mr-body.md \
  --assignee @me \
  --label backend,security \
  --remove-source-branch \
  --squash-before-merge

# List
glab mr list --assignee=@me          # opened by default; --merged / --closed / --all to change

# Status of the current branch's MR
glab mr status

# Check out an MR locally
glab mr checkout 1234

# Approve + merge (when rules allow)
glab mr approve 1234
glab mr merge 1234 --squash --remove-source-branch
```

Prefer `--draft` for work-in-progress MRs; flip to ready later with `glab mr update 1234 --ready`.

### Issues

```bash
glab issue create --title "Rate limit on /login" --label bug --assignee @me
glab issue list --label security     # opened by default; --closed / --all to change
glab issue view 42 --web      # open in browser
```

### Pipelines

```bash
glab ci list                   # recent pipelines on the current branch
glab ci view                   # interactive UI for the latest pipeline
glab ci trace                  # stream logs of the current pipeline
glab ci run --branch main      # trigger a new run

# Retry a failed job without restarting the whole pipeline
glab ci retry <job-id>
```

### Releases

```bash
glab release create v2.1.0 \
  --name "v2.1.0" \
  --notes-file CHANGELOG-v2.1.0.md \
  --milestone "Q2-2025"
```

### Snippets

Rarely used; useful when you need to share a log excerpt without email:

```bash
glab snippet create --title "Failing trace" \
  --visibility internal \
  trace.log
```

## Scripting with `glab`

```bash
# List the MRs assigned to me as JSON, pipe through jq
glab mr list --assignee=@me --output json \
  | jq '.[] | {id, title, web_url}'

# Who approved an MR, and who is eligible to approve
glab api "projects/:id/merge_requests/1234/approvals" | jq '.approved_by'
glab mr approvers 1234
```

`:id` expands to the current project (see `glab api --help`). Many list/view commands accept `--output json` (some use `-O` or `-F`; check `glab <command> --help`). Prefer JSON output for any script — the default table output is not stable across `glab` versions.

## Error modes

| Error | Cause | Fix |
|-------|-------|-----|
| `authentication required` | No auth for this host, or token expired | `glab auth login --hostname <host>` |
| `403 Forbidden` on push or MR create | Token lacks `write_repository` or is from wrong account | Check `glab auth status`; re-login with correct scopes |
| `project not found` | Wrong repository path or resolved API host | Verify account and a fully qualified `--repo` URL |
| `invalid token scope` | Token scope too narrow | Rotate token with `api`, `write_repository`, `read_user` as needed |
| Silent success on wrong project | Default host picked up the wrong repo | Use a fully qualified `--repo` URL on multi-host setups |
| `glab ci trace` hangs | Pipeline is waiting on approval or runner | `glab ci view` to inspect; may need `glab ci trigger` on manual jobs |

## Security hygiene

- **Scope tokens minimally.** `read_api` + `write_repository` covers most CLI workflows; do not hand out `api` (full) unless truly needed.
- **Short expiration.** Tokens that never expire are a time bomb.
- **Never log or print the token.** `glab` obscures it by default; never `echo $GITLAB_TOKEN`.
- **Revoke + rotate** on any machine loss or suspected leak.
- **Do not commit `.envrc`** or anything containing `glpat-*`.

See [`pass-cli-secrets`](../pass-cli-secrets) for the full secret-hygiene story.

## CI uses its own auth

GitLab CI pipelines authenticate to their own project via `CI_JOB_TOKEN`, whose API scope is limited. `glab` in CI should use the job token, not a personal token. For most commands, auto-login is enough; use an explicit job-token login for commands that need it:

```yaml
# .gitlab-ci.yml
job:
  script:
    # preferred: auto-login with the job token
    - GLAB_ENABLE_CI_AUTOLOGIN=true glab release list -R "$CI_PROJECT_PATH"
    # explicit login, when a command does not support auto-login
    - glab auth login --hostname "$CI_SERVER_FQDN" --job-token "$CI_JOB_TOKEN" --api-protocol "$CI_SERVER_PROTOCOL"
```

If a command is rejected with 401/403, the job token lacks scope for that endpoint: use a project/group access token with minimal scopes stored as a protected, masked CI variable instead.

See [`gitlab-ci-workflows`](../gitlab-ci-workflows) for the pipeline-side discipline. Never use a developer's PAT in CI — rotate pain and audit trail loss.

## Anti-patterns

| Anti-pattern | Why it hurts |
|--------------|--------------|
| `glab` commands without checking `auth status` first | Drift: command succeeds against the wrong host / account |
| Relying on an SSH alias as proof of the API host | Git transport selection and CLI API resolution may differ |
| Long-lived PAT without expiration | Leak detection is slower than rotation |
| Full `api` scope tokens | Unnecessary blast radius on leak |
| Assuming a universal host flag across commands | Unsupported flags fail or leave target selection ambiguous |
| Using a developer PAT in CI jobs | Lost audit trail; rotation pain; violates separation of concerns |
| Chaining `glab` commands without `set -e` in scripts | Silent partial execution |
| `glab` + `gh` installed for the same repo mirror | Wrong tool picked up the wrong remote |

## Interaction with other skills

- [`gh-cli-workflows`](../gh-cli-workflows) — GitHub companion. Same pattern, different platform.
- [`gitlab-ci-workflows`](../gitlab-ci-workflows) — CI side. `glab` is the client CLI, `.gitlab-ci.yml` is the server side.
- [`git-hygiene`](../git-hygiene) — `git remote`, branches, pushes. `glab` extends this.
- [`pr-workflow`](../pr-workflow) — MR body structure, merge strategy, pre-flight. Host-agnostic; this skill is the tooling layer.
- [`pass-cli-secrets`](../pass-cli-secrets) — where `GITLAB_TOKEN` comes from and how to not leak it.

## Verification checklist

Before running `glab` that writes (create, approve, merge, close, delete):

- [ ] `glab auth status` shows the expected host and user.
- [ ] `git remote -v` shows a URL whose hostname matches that host.
- [ ] If the machine has multiple accounts / hosts, the command includes an explicit `--repo <full URL>` (and `GITLAB_HOST` where a host-level command needs it).
- [ ] `GITLAB_TOKEN` (if set) corresponds to the intended identity.
- [ ] Token scope is minimum-needed; expiration is set.
- [ ] For CI, `CI_JOB_TOKEN` is used, not a developer PAT.
