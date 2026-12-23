# AWS Reach Analysis

How far could this principal or resource take an attacker? Use it while scoping
and before accepting a Low or Medium severity. The rating method (tiers, hop
labels, matrix) is in
[reach-based-severity.md](../../security-investigation/references/reach-based-severity.md);
this file only finds AWS edges. Everything here is read-only, from a clean
responder identity, never with the credential under investigation.

## Contents

1. Read the source address correctly
2. Start from the position held
3. Permissions that extend reach
4. Prove an edge
5. Destinations
6. Primary sources

## 1. Read the source address correctly

- `sourceIPAddress` in CloudTrail may be a public address, a private one (VPC
  endpoint), a service DNS name, or `AWS Internal/#`. The last two are not
  addresses to enrich; find the principal that invoked the service.
- Match public addresses against your own NAT gateways, Elastic IPs, VPN, and
  office egress in **every** account first.
- An address in AWS ranges but not yours means someone else's instance. "It is
  AWS" does not make it trusted.
- Instance role credentials used from an address outside your network are a strong
  sign of theft, whatever the reputation of that address.
- Enrich the rest with
  [`security-investigation`](../../security-investigation), passing `--at` and your
  ranges as `--own-range`. Pivot on access key ID, session, and user agent too.

## 2. Start from the position held

| Position | First edges to list |
|---|---|
| IAM user or access key | Attached, inline, and group policies; roles that trust it; console login |
| Assumed role | Its policies, permissions boundary, session policy, SCPs; roles it can chain into |
| EC2 instance | Instance profile role, IMDS version, user data, SSM, security-group peers, volumes, other ENIs |
| ECS task or EKS pod | Task or workload role, node role, cluster access entries, mounted secrets |
| Lambda function | Execution role, environment, event sources, who can update its code |
| S3 bucket | Objects holding secrets, state files, or deploy artifacts that something else runs |
| CI/CD federation | OIDC trust conditions: which repository, branch, and environment match |

## 3. Permissions that extend reach

Any of these can turn a small foothold into a larger one. Check resource scope
and conditions before counting them.

| Capability | Why it matters |
|---|---|
| `iam:PassRole` with a service that runs code (EC2, Lambda, ECS, Glue, CloudFormation) | Runs as the passed role |
| `iam:CreateAccessKey`, `iam:CreateLoginProfile`, `iam:Attach*Policy`, `iam:Put*Policy`, `iam:CreatePolicyVersion`, `iam:UpdateAssumeRolePolicy` | Becomes or rewrites another identity |
| `sts:AssumeRole`, especially cross-account | Changes account; repeat the analysis there |
| `lambda:UpdateFunctionCode`, image push to a deployed repository, write to a deploy bucket | Runs as whatever deploys or executes it |
| `ssm:SendCommand`, `ssm:StartSession`, `ec2-instance-connect:SendSSHPublicKey` | Shell on instances and their roles |
| `secretsmanager:GetSecretValue`, `ssm:GetParameter*`, `kms:Decrypt` | Credentials for systems outside IAM |
| `ec2:CreateSnapshot` with `ec2:ModifySnapshotAttribute`, RDS snapshot sharing | Copies whole datasets out |
| `cloudtrail:StopLogging`, `guardduty:UpdateDetector`, backup or key deletion | Blinds responders or removes recovery |

## 4. Prove an edge

```bash
aws --profile <clean-ir-profile> iam get-role --role-name <role> --query 'Role.AssumeRolePolicyDocument'
aws --profile <clean-ir-profile> iam simulate-principal-policy --policy-source-arn <principal-arn> \
  --action-names <service:Action> --resource-arns <resource-arn> \
  --query 'EvaluationResults[].[EvalActionName,EvalDecision]' --output table
aws --profile <clean-ir-profile> --region <region> ec2 describe-instances --instance-ids <id> \
  --query 'Reservations[].Instances[].{Profile:IamInstanceProfile.Arn,Imds:MetadataOptions.HttpTokens,SGs:SecurityGroups}'
```

- An allowed simulation makes a hop `derived`, not `observed`. Outside the console
  the simulator does not fetch resource policies; supply the bucket, key, or
  secret policy yourself or the answer is incomplete.
- Where enabled, use Security Hub exposure findings (potential attack path) and
  Access Analyzer. Their severity falls back to likelihood when impact cannot be
  determined, so check the destination yourself.
- To learn whether the hop was **taken**, search CloudTrail for the target role
  or resource by the same session, then by the next role's sessions.
- S3 object reads need data events. Without them, "no evidence of access" means
  "cannot tell".

## 5. Destinations

Treat as tier A: the management account, delegated security or backup
administrators, IAM Identity Center, roles with administrator or IAM write
access, CI/CD deploy roles for production, and the log archive. Treat as tier B:
production data stores, their KMS keys and snapshots, secrets for payment or
customer systems, and any role into a client's account.

## 6. Primary sources

- [CloudTrail record contents](https://docs.aws.amazon.com/awscloudtrail/latest/userguide/cloudtrail-event-reference-record-contents.html)
- [IAM policy simulator](https://docs.aws.amazon.com/IAM/latest/UserGuide/access_policies_testing-policies.html)
- [Security Hub exposure findings](https://docs.aws.amazon.com/securityhub/latest/userguide/exposure-findings.html) and [their severity](https://docs.aws.amazon.com/securityhub/latest/userguide/exposure-findings-severity.html)
- [Revoking role sessions](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_use_revoke-sessions.html)
