---
name: pass-cli-secrets
description: Use when the user needs a password, token, or credential, generated code/IaC/CI/env will hold a secret, or a repo uses varlock/.env.schema. Routes by owner, with personal credentials in Proton Pass (pass-cli), organization or team credentials in the org Bitwarden/Vaultwarden vault (bw), and workloads in AWS SM/SSM; never echo or commit secrets.
---
# Secrets: pick the store by owner, then handle the value safely

Personal credentials live in Proton Pass (`pass-cli`). Organization, team, and client credentials live in the organization's Bitwarden-compatible vault (Bitwarden or self-hosted Vaultwarden, `bw`). AWS workloads read Secrets Manager or SSM SecureString through their own IAM identity.

## Choose the store first

Pick the store by who owns the credential, not by which CLI happens to be unlocked.

| The credential belongs to | Store | Access |
|---|---|---|
| The user personally: own accounts, personal tokens, side projects | Proton Pass | `pass-cli` (sections below) |
| An organization, team, or client: shared service accounts, client consoles, team API keys, anything a colleague must also reach | The organization vault | `bw`; read [references/bitwarden-vaultwarden.md](references/bitwarden-vaultwarden.md) first |
| An AWS workload at runtime | Secrets Manager or SSM SecureString | The workload's IAM role |

Resolve ownership in this order and stop at the first that answers:

1. What the user said, or the mapping in the user's or project's rules file (which organization or client uses which vault, server, and collection).
2. The work context: repository owner and remote, client or project directory, the git identity in use, and the cloud account or SaaS tenant the credential authenticates to.
3. Who else needs it. A credential that teammates must read belongs in the organization vault even if one person created it.

If ownership is still unclear, ask once. Do not search one store and then the other hoping for a match: a similarly named item in the wrong store is the failure this rule prevents.

- Never copy a secret from one store to the other unless the user asks. It changes who can read it and whether it leaves with the person.
- Store a new or rotated secret where its owner is. For the organization vault that means the right organization and collection, not the individual vault.
- Keep the organization-to-vault mapping (server URL, organization, collection names) in private rules, not in a public repository.

The handling rules below apply to every store. The Proton Pass examples use `pass-cli`; the `bw` equivalents are in the reference.

Official docs: https://protonpass.github.io/pass-cli/ — repo: https://github.com/protonpass/pass-cli

Changing instructions or researching a command does not authorize executing secret/account operations. Prefer official documentation or installed source for schemas: a template/metadata command can still initialize the client and affect authentication state. If the session or local key provider fails, stop credential operations; do not force logout, switch key providers, repair credential files, or reauthenticate as a documentation check. Follow the runtime's private credential/authentication workflow when that work is actually requested.

## Non-negotiable rules

1. Never print, log, comment, or pass a retrieved secret as a command-line argument.
2. Never run a secret-returning command by itself through an agent tool; its stdout becomes agent context.
3. Use a documented consumer input channel: stdin, a protected temporary file, or `pass-cli run` environment injection. Confirm that the consumer actually supports that channel.
4. Disable shell tracing before handling secrets. Keep temporary files under a private directory, use `umask 077`, and remove them with a trap.
5. Never save secrets to project files. Offer to store a newly generated secret in the store that owns it.

## Retrieve and consume a secret

Use `item view` only as part of a pipeline or redirect its output to a protected temporary file. A standalone `item view --field password` prints the secret and is for a human's private terminal only, never an agent tool result.

For tools that accept a password on stdin, pipe it directly. Set `pipefail` so a failed retrieval stops the pipeline instead of feeding the consumer an empty value:

```bash
set -o pipefail
pass-cli item view --vault-name '<vault>' --item-title 'Docker Registry' --field password |
  docker login --username '<user>' --password-stdin

pass-cli item view --vault-name '<vault>' --item-title 'GitLab Token' --field password |
  glab auth login --stdin
```

Use `pass-cli run` for a command that consumes a credential from an environment variable. Proton Pass documents `pass://` references in environment variables and resolves them before starting the command:

```bash
GITLAB_TOKEN='pass://<vault>/GitLab/token' pass-cli run -- \
  glab mr list --repo 'https://<gitlab-host>/<group>/<project>'

PGPASSWORD='pass://<vault>/DBProd/password' pass-cli run -- \
  psql -h <db-host> -U <db-user> -d <database> -c '\dt'
```

`psql` reads `PGPASSWORD` through libpq; stdin to `psql` is SQL input, not a password channel. Environment variables can be visible to processes with sufficient local privileges, so prefer a consumer's supported stdin or secret-file interface when available. Do not put an environment variable value into the same command that expands it, for example `TOKEN=... command "$TOKEN"`; the expansion happens before the assignment.

For a shell variable that must be used in a later statement, assign it first, keep tracing disabled, and clear it on exit:

```bash
set +x
GITLAB_TOKEN="$(pass-cli item view --vault-name '<vault>' --item-title 'GitLab Token' --field password)"
trap 'unset GITLAB_TOKEN' EXIT
printf '%s\n' "$GITLAB_TOKEN" | glab auth login --stdin
```

Use only consumer flags confirmed by that consumer's installed help or official documentation. Do not assume a CLI accepts stdin because another CLI does. Avoid `curl -u "user:$TOKEN"`, headers containing an expanded token, or any other secret-bearing argument: those expose the value in process arguments. Never use `kubectl create secret` as a supposedly agent-blind path; the Kubernetes API persists that value as a Secret object.

## Keep secrets out of output and history

- Do not use `set -x`, `bash -x`, `echo`, `printf` to terminal, `printenv`, verbose HTTP logging, or debug flags with credentials in scope.
- Do not put credentials in command arguments, container environment options, URLs, error-prone connection strings, CI command bodies, or shell history.
- Do not use `tee` or redirect a secret to a project file. A process substitution does not stop the receiving tool from storing a Kubernetes Secret or logging the value.
- Treat any command's stdout and stderr as agent-visible. Redirect only to a private temporary file when the tool's output contains a one-time secret and the next operation consumes that file safely.

## Local applications and CI

For an application with a documented environment variable, prefer `pass-cli run`:

```bash
OPENAI_API_KEY='pass://<vault>/OpenAI/api-key' pass-cli run -- python app.py
```

Mark secret-bearing Terraform variables and outputs sensitive, and avoid printing plans or state that may contain values. For Docker and CI secret creation, use the platform's secret-management interface or a documented file/stdin facility. Do not use `docker run -e`, `gh secret set --body`, or an equivalent command argument to transfer a secret.

## Creating or rotating secrets

Proton Pass documents `item create login --from-template <file>` and `--from-template -` for a JSON template on stdin in its [item reference](https://protonpass.github.io/pass-cli/commands/item/); environment injection is covered by the [run reference](https://protonpass.github.io/pass-cli/commands/contents/run/). The template schema has `title`, `username`, `email`, `password`, and `urls`. Prefer the file/stdin template route when importing an externally generated credential; never use `--password <secret>` or `item update --field password=<secret>` because those put the value in argv. Protect temporary plaintext with `umask 077`, keep it outside the project, remove it on exit, and capture the consumer's response privately if it can contain the supplied secret. If these limits are unacceptable, use an approved private UI/API transfer.

Manage AWS secret containers and access policies through [Terraform and the authorized apply pipeline](../terraform-iac-expert/SKILL.md#workflow-policy-aws-changes-and-deployments). Supply or rotate secret values through the approved secret-management workflow. Keep plaintext out of Terraform configurations, plans and state. For workloads that can use role-based credentials, prefer that approach over long-lived IAM keys.

### Import a privately captured IAM access key

When an approved credential workflow delivers a one-time IAM key response as a protected JSON file, import that response without exposing its fields. The block below writes to Proton Pass and fits a personal key; a key that belongs to an organization or client goes to the organization vault through the stdin route in [references/bitwarden-vaultwarden.md](references/bitwarden-vaultwarden.md) section 5. Run the block in Bash with the path to the protected file as the first argument. Keep the source file private and available until import is verified. Remove it through the approved workflow afterward.

```bash
set +x
set -eu
umask 077
response_file="${1:?Provide a protected IAM key response file}"
tmpdir="$(mktemp -d)"
trap 'rm -rf -- "$tmpdir"' EXIT

if ! python3 - "$response_file" "$tmpdir/pass-login.json" 2> "$tmpdir/prepare-error.log" <<'PYTHON'
import json
from pathlib import Path
import sys

key = json.loads(Path(sys.argv[1]).read_text())["AccessKey"]
template = {
    "title": "IAM <user> access key <rotation-date>",
    "username": key["AccessKeyId"],
    "password": key["SecretAccessKey"],
}
Path(sys.argv[2]).write_text(json.dumps(template))
PYTHON
then
  printf '%s\n' 'Could not prepare the private import. The source file was preserved.' >&2
  exit 1
fi

pass-cli item create login --vault-name '<vault-name>' --from-template "$tmpdir/pass-login.json" \
  > "$tmpdir/pass-result.json" 2> "$tmpdir/pass-error.log" || {
    status=$?
    printf '%s\n' 'Credential import failed. The source file was preserved.' >&2
    exit "$status"
  }
```

On failure, reconcile whether Proton Pass created the item before retrying. Keep the old credential active until consumers use the replacement and verification succeeds, subject to the approved containment procedure for a compromised credential.

## varlock: optional project layer over pass-cli

[varlock](https://varlock.dev) adds a committed `.env.schema` (names, types, `@sensitive`, docs, no values) on top of Proton Pass. Its [Proton Pass plugin](https://varlock.dev/plugins/proton-pass/) shells out to `pass-cli item view` with the same `pass://vault/item/field` references, so Proton Pass stays the store. It complements `pass-cli run`; it does not replace it.

Use it when:

- The repository already has `.env.schema` or varlock config. Follow it instead of ad hoc `pass-cli run` wrappers.
- An application repository needs several env vars across environments and the user approves adopting varlock there.
- The user wants a leak gate: `varlock scan --staged` exits `1` when a resolved `@sensitive` value appears in staged files.

Do not use it for one-off CLI commands (`pass-cli run` is enough), AWS workloads (Secrets Manager/SSM through IAM), Terraform, or Kubernetes secrets. Do not add varlock to a repository, `package.json`, or git hooks without the user's approval.

Minimal schema backed by Proton Pass, reusing the existing `pass-cli` session. The standalone binary requires an exact plugin version; check the current release before pinning:

```bash
# .env.schema (committed)
# @plugin(@varlock/proton-pass-plugin@<x.y.z>)
# @initProtonPass()
# ---
# @sensitive @required
GITLAB_TOKEN=protonPass(pass://<vault>/GitLab/token)
# @type=enum(development, staging, production)
APP_ENV=development
```

Agent-safe commands:

- `varlock load --agent`: validates config and prints JSON with `@sensitive` values redacted.
- `varlock run -- <command>`: injects resolved vars. When stdout/stderr is piped, as in agent tools, varlock redacts `@sensitive` values; a TTY passes through unredacted. Redaction matches the resolved values only, so encoded, split, or transformed values can still leak. Treat it as a second layer, never as permission to print a secret.
- `varlock scan --staged` or `varlock scan <build-dir>`: leak check with exit code.

Never run through an agent tool: `varlock load --format json|env|shell|json-full` without `--agent`, `varlock printenv`, `eval "$(varlock load --format shell)"`, `--no-redact-stdout`, or `--include-internal`. These print or expose resolved values.

Operational limits:

- Telemetry is on by default. Disable it before use with `varlock telemetry disable`, `DO_NOT_TRACK=1`, or `VARLOCK_TELEMETRY_DISABLED=true`.
- Install from the Homebrew tap or a GitHub release and verify the artifact when a checksum is published. Do not pipe the install script to `sh` without the user's approval.
- Locally, reuse the `pass-cli login` session. Do not store Proton Pass password or TOTP in `.env.local`. For CI, use a Proton Pass personal access token with a short expiration, held in the CI secret store.
- The credential proxy (`varlock proxy run`) is an early preview, runs as the same user as the agent, and is not a security boundary without an OS sandbox. Use it only when the user asks.

## AWS runtime preference

For Lambda, ECS, EKS, EC2, CodeBuild, App Runner, Glue, and other AWS workloads, the canonical runtime source is:

- AWS Secrets Manager for credentials with rotation, structured JSON, and DB/API secrets.
- SSM Parameter Store SecureString for simple secret configuration.

Use IAM roles, EKS Pod Identity or IRSA as supported so workloads read their own secret. Prefer Secrets Store CSI Driver when the EKS design calls for mounting external secrets. An explicitly approved Kubernetes Secret is a different persisted resource and needs the cluster's access/encryption controls; process substitution does not change that. For Terraform, use secret metadata or references and let the workload retrieve the value. Protect the state backend and access to it. Sensitive display flags alone do not prevent values from being stored.

## When the store is unavailable

If `pass-cli` fails (for example, an expired session) or `bw status` reports `locked`, `unauthenticated`, or an unexpected server, stop and tell the user. Do not fall back to the other store or to asking for the secret in chat. The user re-authenticates locally with the documented `pass-cli login` or `bw unlock` workflow.

## Auto-check before responding

- [ ] Was the store chosen by owner (personal, organization, workload), and is `bw` pointed at the expected server before any organization read?
- [ ] Is a secret about to appear in stdout, stderr, argv, shell history, a project file, or a container/CI command body? Stop and use a supported input channel.
- [ ] Is a secret retrieval command being run alone through an agent tool? Do not run it.
- [ ] Is a consumer's stdin/environment/file interface documented? Verify before writing the example.
- [ ] Was a new secret generated? Offer to store it in the owning store; an organization secret gets its organization and collection.
- [ ] Is varlock in use? Only `load --agent`, `run`, and `scan` go through agent tools; telemetry is disabled.
