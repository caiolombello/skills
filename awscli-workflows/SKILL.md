---
name: awscli-workflows
description: Use whenever running the AWS CLI, for inventory, diagnosis, verification, or an authorized incident-time change, always with an explicit profile and Region. Routine infrastructure changes go through Terraform, not the CLI (see terraform-iac-expert).
---
# awscli-workflows

Use AWS CLI for inventory, diagnosis and verification. Create, update, delete and deploy AWS infrastructure through [terraform-iac-expert](../terraform-iac-expert/SKILL.md), which owns the workflow policy and the live-incident exception.

## Prefer bornage for inventory

If the `bornage` command is installed and `bornage target list` shows a target for the account and Region, use it with its [`bornage` skill](https://github.com/caiolombello/bornage/blob/main/skills/bornage/SKILL.md) for what exists, what uses it, and what is unused, exposed or expiring. It is read-only, limited to the targets the operator chose, and says what it could not read.

Use the AWS CLI when bornage is not installed, no target covers the account and Region, or the task needs something bornage does not read, such as logs, metrics or one setting outside its operations. If bornage denies a read, report the denial instead of repeating it with `aws`.

## Non-negotiables

1. Pass `--profile` explicitly for profile-based sessions and `--region` for regional services. For CI with injected OIDC credentials, verify the federated identity and target Region.
2. Confirm the account, principal and Region before querying target resources.
3. Narrow results with `--query` and `--output`. Keep secrets and temporary credentials out of stdout.
4. Disable the interactive pager with `--no-cli-pager` or `AWS_PAGER=""`.

## Pre-flight for target verification

```bash
aws --profile <profile> sts get-caller-identity --output json --no-cli-pager
aws --profile <profile> configure get region
```

Confirm:
- `Account` matches the intended account (dev vs stg vs prod).
- `Arn` is the expected principal (user, role, SSO session).
- Region is the expected one.

For SSO profiles, if the call returns `Error loading SSO Token` or `Token has expired`:
```bash
aws sso login --profile <profile>
```

## Standard invocation shape

```bash
AWS_PAGER="" aws \
  --profile <profile> \
  --region <region> \
  --output json \
  <service> <command> [flags]
```

Prefer:
- `--output json` for agents (structured, stable).
- `--output table` for user-facing summaries.
- `--output text` only when piping to `awk`/`cut`.
- `--query '<JMESPath>'` to narrow output before it reaches the context.

Avoid:
- `--output yaml-stream` unless specifically needed.
- `--debug` in agent sessions (prints full signed request, noisy).

## Reading (safe defaults)

### Identity and account
```bash
aws --profile <p> sts get-caller-identity
aws --profile <p> organizations describe-account --account-id <id>   # needs org access
```

### IAM
```bash
aws --profile <p> iam list-users --query 'Users[*].[UserName,CreateDate]' --output table
aws --profile <p> iam list-roles --query 'Roles[*].RoleName' --output text
aws --profile <p> iam get-role --role-name <name>
aws --profile <p> iam list-attached-role-policies --role-name <name>
aws --profile <p> iam simulate-principal-policy --policy-source-arn <arn> --action-names s3:GetObject --resource-arns <bucket-arn>
```

### S3
```bash
aws --profile <p> --region <r> s3 ls s3://<bucket>/<prefix>/ --recursive --human-readable --summarize
aws --profile <p> --region <r> s3api get-bucket-policy --bucket <bucket>
aws --profile <p> --region <r> s3api get-bucket-encryption --bucket <bucket>
aws --profile <p> --region <r> s3api get-bucket-versioning --bucket <bucket>
```

### EC2 / networking
```bash
aws --profile <p> --region <r> ec2 describe-instances --filters "Name=tag:Name,Values=<name>" \
  --query 'Reservations[*].Instances[*].[InstanceId,State.Name,PrivateIpAddress]' --output table
aws --profile <p> --region <r> ec2 describe-security-groups --group-ids <sg-id>
aws --profile <p> --region <r> ec2 describe-vpcs --query 'Vpcs[*].[VpcId,CidrBlock,Tags[?Key==`Name`].Value|[0]]' --output table
```

### Secrets Manager / SSM
```bash
aws --profile <p> --region <r> secretsmanager list-secrets --query 'SecretList[*].Name' --output text
aws --profile <p> --region <r> secretsmanager describe-secret --secret-id <name>
aws --profile <p> --region <r> ssm describe-parameters --max-results 50
```

### CloudWatch Logs
```bash
aws --profile <p> --region <r> logs describe-log-groups --log-group-name-prefix /aws/lambda/
aws --profile <p> --region <r> logs tail /aws/lambda/<fn> --since 15m
```

Use `--since` to limit the lookback. Add `--follow` only for ongoing monitoring.

## Federated access

Use a named profile with `role_arn` and its configured source credentials when assuming a role from a local session. Confirm the resulting identity with `sts get-caller-identity`. For SSO, renew the named profile via the authorized login workflow. Keep STS credentials out of tool output and local files.

## Secrets handling

- Use `describe-secret` and `describe-parameters` to check whether a secret exists. Keep decrypted values out of tool output.
- Follow [pass-cli-secrets](../pass-cli-secrets/SKILL.md) for private credential handling. In Terraform, reference secret metadata such as the ARN and let the workload retrieve the value at runtime.

## Output control

Narrow before it hits context:

```bash
# Just instance IDs
aws --profile <p> --region <r> ec2 describe-instances \
  --query 'Reservations[].Instances[].InstanceId' --output text

# State + private IP per running instance
aws --profile <p> --region <r> ec2 describe-instances \
  --filters 'Name=instance-state-name,Values=running' \
  --query 'Reservations[].Instances[].[InstanceId,PrivateIpAddress,Tags[?Key==`Name`]|[0].Value]' \
  --output table
```

For very large outputs, use `--max-items` and `--starting-token` for pagination instead of dumping everything.

## Common pitfalls

- Region and identity can drift between profiles. Verify the target account and principal, and pass the target Region explicitly.
- Use bounded pagination or backoff when a read is throttled.
- After an authorized apply, re-query if the result could be affected by propagation delay.
- In a single-quoted JMESPath expression, keep backtick literals inside the shell quotes.

## Pre-flight checklist

- [ ] The command queries metadata, diagnoses behavior or verifies a result. Infrastructure changes follow [terraform-iac-expert](../terraform-iac-expert/SKILL.md).
- [ ] Profile and target Region are explicit where applicable, and caller identity is verified.
- [ ] Output is bounded, secrets are excluded and the interactive pager is disabled.
