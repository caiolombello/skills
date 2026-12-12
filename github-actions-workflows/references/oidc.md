# OIDC for cloud deploys

Load when a workflow needs cloud credentials (AWS, GCP, Azure) or when replacing long-lived cloud keys stored as secrets.

Storing `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` in secrets is legacy. Use OIDC federation instead: GitHub mints a short-lived token the cloud IAM trusts. The job needs `permissions: id-token: write`.

## AWS

This job checks AWS identity through OIDC. For AWS infrastructure and deployments, use the PR and plan/apply workflow in [terraform-iac-expert](../../terraform-iac-expert/SKILL.md).

```yaml
permissions:
  id-token: write
  contents: read

jobs:
  verify-aws-identity:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1  # v7.0.1
        with:
          persist-credentials: false
      - uses: aws-actions/configure-aws-credentials@dc15517bef6b1d2dbba9c6871a971c61ecfbc08e  # v6.3.2
        with:
          role-to-assume: arn:aws:iam::123456789012:role/verify-aws-identity
          aws-region: us-east-1
      - run: aws sts get-caller-identity --no-cli-pager
```

SHAs resolved on 2026-12-12; refresh them with `git ls-remote --tags https://github.com/<owner>/<repo>.git <tag>` or Dependabot.

Role trust policy pattern (conditioned on the repo + ref):

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": { "Federated": "arn:aws:iam::123456789012:oidc-provider/token.actions.githubusercontent.com" },
    "Action": "sts:AssumeRoleWithWebIdentity",
    "Condition": {
      "StringEquals": { "token.actions.githubusercontent.com:aud": "sts.amazonaws.com" },
      "StringLike":   { "token.actions.githubusercontent.com:sub": "repo:owner/repo:ref:refs/heads/main" }
    }
  }]
}
```

Restrict `sub` to the exact repo, ref, or environment. Never `repo:*:*`: that trusts every repo on GitHub.

## GCP

Use [`google-github-actions/auth`](https://github.com/google-github-actions/auth) with a Workload Identity Pool + Provider bound to the repo.

## Azure

Use `azure/login` with OIDC. Configure a federated credential on the App Registration.
