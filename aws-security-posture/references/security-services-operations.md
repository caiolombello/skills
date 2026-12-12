# AWS Security Services Operations

Use this reference to decide how to enable, scope, and keep healthy the AWS security services as an
organization-wide posture program: what to turn on, where coverage silently drops, and what drives cost. It
complements [security-hub-governance.md](security-hub-governance.md), which owns finding status semantics,
exceptions, suppression safety, and the remediation evidence chain (not repeated here). Threat investigation
belongs to [`aws-security-incident-response`](../../aws-security-incident-response). Verify current AWS
documentation; features, quotas, and Regions change.

## Contents

1. Organization rollout pattern
2. Security Hub and Security Hub CSPM
3. GuardDuty, Detective, and Security Lake coverage
4. Inspector
5. Macie
6. IAM Access Analyzer
7. Continuum code vulnerabilities and AWS Security Agent
8. Coverage checklist
9. Primary sources

## 1. Organization rollout pattern

1. Enable trusted access in AWS Organizations (all features) for the service.
2. Register one delegated administrator in a dedicated security tooling account, ideally shared across services.
   Delegate from the management account, then work from the administrator.
3. Enable the service in the administrator, enroll existing members, and set auto-enable for new accounts. These
   are separate actions.
4. Repeat per Region; choose the home/aggregation Region and enabled Regions deliberately.
5. Prefer organization policies, central configuration, or IaC to console one-offs. Console "Deployments"
   (GuardDuty, Security Hub CSPM) are one-time, have no API, and miss new accounts.
6. Verify in member accounts and Regions, not only the administrator view.

| Service | Exception to the pattern |
|---|---|
| Security Hub | One delegation covers Security Hub and Security Hub CSPM; each reaches members differently |
| Inspector | Register via the Inspector delegated administrator API (Organizations alone is not enough); same administrator in all Regions |
| GuardDuty | Administrator and member enrollment are per Region |
| Detective | GuardDuty must be on first; behavior graphs have an account quota |
| Security Lake | Security Reference Architecture suggests the Log Archive account as administrator |
| Access Analyzer | Organization analyzers live in the administrator; unused access analyzers are not Regional |

- An organization has one Organizations resource (delegation) policy: merge new service statements into it,
  never paste over it, and back it up first. In per-account loops use paginated list calls (`ListMembers`), with backoff.

```bash
aws organizations describe-resource-policy --profile <profile> --region <region>
aws organizations list-targets-for-policy --policy-id <policy-id> --profile <profile> --region <region>
aws organizations describe-effective-policy --policy-type GUARDDUTY_POLICY --target-id <account-id> --profile <profile> --region <region>
```

## 2. Security Hub and Security Hub CSPM

### 2.1 What each is

- **AWS Security Hub** is the unified solution that correlates signals from GuardDuty, Inspector, Macie,
  and Security Hub CSPM into exposure findings. Its organization administrator feature token is
  `SecurityHubV2`; findings use OCSF.
- **AWS Security Hub CSPM** (the former "Security Hub") is posture management: standards, controls, and
  aggregation. Feature token `SecurityHub` (default).
- Accounts may run CSPM alone, both, or neither; a mixed estate is supported. Use [SKILL.md](../SKILL.md) and
  the governance reference for CSPM controls and findings.

### 2.2 What the newer Security Hub adds

- **Exposure findings** correlate threats, vulnerabilities, and misconfigurations. Severity is a Likelihood and
  Impact matrix, so a vulnerability on a broadly privileged resource rates higher; re-baseline prioritization
  runbooks built on the earlier model.
- **Attack paths** show how issues chain to critical resources.
- **Traits and signals**: Reachability, Vulnerability, Misconfiguration, Sensitive Data, Assumability, and
  Impact traits are backed by signals from other services. Without Macie there is no Sensitive Data trait,
  without Inspector no Vulnerability trait; exposure findings still work with thinner context.
- Also: resource inventory, AI inventory (self-hosted discovery needs Inspector SBOMs and GuardDuty DNS),
  Network Scanning, automation rules with ticketing, Trends, Security Hub Extended, and an Azure connector.

### 2.3 Enable and configure

- Pick a home Region; linked Regions aggregate to it and take configuration from it. Upstream describes a
  composite, not one switch: Security Hub enablement, a `SECURITYHUB_POLICY` (essentials plus Network Scanning),
  an `INSPECTOR_POLICY`, GuardDuty organization enablement, and a CSPM central configuration policy. Enable the
  policy types on the root first.
- Vary capability by account purpose with separate policies (full for production, essentials for development and
  sandbox).
- Enable Network Scanning through the policy so members cannot disable it. Agree the exclusion path (tag
  `SecurityHubNetworkScanExclusion` on the resource holding the public address) and any internal notice first.
  Short-lived resources may never be scanned.
- CSPM: start with the FSBP default and add only standards tied to real obligations; extra standards mostly add
  volume. Enable the AI Security Best Practices standard early for Bedrock, AgentCore, and SageMaker workloads.
  Use central configuration, not per-account toggles; controls are added and retired continuously, so hand-kept
  disabled lists drift.

### 2.4 AWS Config dependency (conditional)

- Security Hub plus CSPM both enabled: CSPM manages a service-linked recorder, ignores your own recorder, and
  `Config.1` always passes.
- CSPM standalone: you own the recorder. Gaps appear as `WARNING` findings; do not scope recording below what
  current and new controls need, and ask other owners (CMDB, custom rules, conformance packs, audit) before
  reducing Config.

### 2.5 Behaviors that break assumptions

- Control findings are updated in place; ticketing keyed on "new finding" misses transitions or reopens closed
  tickets. Key on finding ID.
- Periodic controls refresh generally within 12 to 24 hours or on a recorded change; there is no on-demand
  re-check, so build the wait into verification.
- Archived findings are retained 30 days; export to S3 with an EventBridge custom action before an audit needs
  history.

### 2.6 Cost levers

- Plans: Essentials (per resource; includes Inspector-powered vulnerability management and CSPM posture), Threat
  analytics (per event and GB analyzed), and optional Lambda code scanning. Extended bills through Marketplace
  and Macie bills separately. Accounts without Security Hub keep individual-service billing. IAM users and roles
  are billable resources.
- Use the console Cost Estimator (needs Cost Explorer) and Usage page; changes take 24 to 48 hours to reach
  billing.
- No-tradeoff levers: remove unused resources (stale ECR images, idle instances, stale IAM principals) and drop
  duplicate CSPM aggregation, after inventorying consumers (SIEM, ticketing, EventBridge, Lambda) of the
  CSPM-ingested GuardDuty, Inspector, and Macie findings.
- Under Essentials, ECR scan mode does not change the bill; choose by risk. Standalone CSPM cost follows checks,
  ingested findings, and automation rule evaluations; tune lower environments first and pair a disabled control
  for an unused service with a preventive SCP.

## 3. GuardDuty, Detective, and Security Lake coverage

### 3.1 GuardDuty

- Foundational sources (CloudTrail management events, VPC Flow Logs, DNS logs) cannot be removed; optional
  protection plans can.
- Per-plan options: enable for all accounts, auto-enable for new accounts, or do not enable. Existing accounts
  must be added as members and verified per Region; new-account auto-enable does not enroll them.
- `GUARDDUTY_POLICY` sets enablement once per root, OU, or account. The administrator cannot create policies
  until the management account's resource policy grants it (merge). Enabling the policy type stops Regional
  auto-enable even before a policy is attached. A root-attached policy turns plans such as Runtime Monitoring on
  everywhere and changes cost: pilot on a test OU and check the effective policy. Terraform and CloudFormation
  do not yet accept it.

| Plan | Decision rule |
|---|---|
| S3 Protection | Enable explicitly; Extended Threat Detection does not, and S3 compromise sequences depend on it |
| Runtime Monitoring | Prefer GuardDuty-managed agents (EC2, ECS Fargate, EKS); scope with inclusion or exclusion tags; check runtime coverage after changes |
| Malware Protection for S3 | Per bucket, for untrusted uploads, not estate-wide; needs a scan role with KMS access and no bucket deny |
| Malware Protection for Backup | Independent of other plans; start with recovery-critical vaults |
| AI Protection | Layer on foundational GuardDuty, alone, where Bedrock or SageMaker AI runs; prompt injection findings need enforced Bedrock Guardrails; Region availability varies |
| Extended Threat Detection | Automatic; quality rises with Runtime Monitoring, S3 Protection, Inspector, Macie, CSPM |

Runtime Monitoring gaps that silently reduce coverage:

- EC2 must be SSM managed (Default Host Management via Quick Setup; allow about 30 minutes).
- ECS Fargate needs platform 1.4.0 or later and a task execution role (`CannotPullContainerError` signals a
  missing or weak one); existing services need a new deployment after enabling.
- EKS on Fargate is unsupported; follow the prerequisites even where a console step mentions Fargate. "VPC
  Endpoint Creation Failed" points to shared VPCs (enable it in the VPC owner account) or custom DNS (keep VPC
  DNS resolution enabled).

Suppression is a triage topic: see [GuardDuty noise reduction](../../aws-security-incident-response/references/detection-and-investigation-services.md) (section 4) before adding any rule. Cost drivers: CloudTrail management and S3 data event volume, Flow Log and DNS volume, each optional
plan, and newly added or resumed members (billed as threat analytics under Security Hub). Levers: CloudWatch
alarms on per-plan usage metrics and dated plan rollouts. Treat disabling a plan as a coverage decision first;
plans feed Extended Threat Detection.

### 3.2 Detective

- Enable GuardDuty first, then Detective in the same administrator account; enroll all accounts and turn on
  auto-enable. Enable it in every account and Region you make available (cost follows ingested volume).
- Excluding sandbox accounts is a real trade-off: you cannot investigate them later. Drop duplicate log
  collection only after confirming other consumers.
- Set up PrivateLink endpoints before an incident for restricted responder networks. If Detective predates the
  security-finding and EKS audit log feeds, enable them manually.

### 3.3 Security Lake

- Requires a multi-Region organization trail with read and write management events. Enable in all Regions
  (unused ones add little cost) or block them by SCP; decide explicitly.
- Default sources: CloudTrail management and Lambda data events, EKS audit logs, Route 53 resolver logs,
  Security Hub CSPM findings, VPC Flow Logs. Opt-in, high volume: CloudTrail S3 data events and WAF logs. Setup
  applies one source set everywhere; refine per source, Region, or account afterward, and keep "apply to new
  accounts" on.
- Rollup Regions replicate, not move; set lifecycle expiry on contributor buckets and on the original CloudTrail
  bucket. Enabling a native source you already collect creates a second copy: migrate consumers first.
  Orchestration services bill separately, mostly in the administrator.

## 4. Inspector

| Scan type | Needs | Silent gap |
|---|---|---|
| EC2 | Enhanced EC2 Scanning with the VM Scanner (replaces the SSM plugin), or agentless/hybrid (about daily) | Software outside default paths is unscanned unless added as a deep inspection custom path, yet the instance shows as scanned |
| ECR | Continuous scanning; re-scan window by push and pull date | Images outside the window stop being monitored; align with lifecycle policies |
| Lambda | Standard scanning; optional code scanning | Code scanning off on some accounts |
| Code Security | SCM connection (GitHub, GitLab) for SAST, SCA, IaC | Repositories never connected |
| CIS scans | Deep scanning plus SSM-managed instances (stays on the SSM plugin) | SSM still required after moving to the VM Scanner |

- Prefer VM Scanner automatic installation: no hard SSM dependency, so security enables scanning while instance
  owners control agents. After leaving the SSM plugin, re-check custom paths.
- Activate all scan types for all accounts with auto-activation for new members; better, use an
  `INSPECTOR_POLICY`, which stops members disabling policy-managed scanning through the API.
- Confirm deep inspection per account (no extra cost). Custom paths: 5 per account plus 5 from the
  administrator; inventory where teams really install software. A tag excludes single EC2 instances and excluded
  instances look clean, so narrow scope by resource, not by scan type.
- Check status per account and Region: `aws inspector2 batch-get-account-status --profile <profile> --region
  <region>`.
- Prioritize critical and high first, using the Inspector score and ECR-to-running-workload mapping so running
  images outrank unused ones. Application owners patch; security does not.
- Findings close when fixed. `lastScannedAt` shows scan currency; `updatedAt` and `lastObservedAt` move only on
  metadata change. Deleted-resource findings are removed after about 3 days and other closed findings after
  about 30, so export for time-to-remediate history. Suppression rules only filter and mark `Suppressed`
  (governance section 6); SBOM export is one-time, so schedule it.
- Cost: under Essentials, vulnerability management is per resource and ECR settings are not levers. Standalone,
  ECR bills per pushed image and per rescan, so scan mode and re-scan window matter (3 and 7 day windows exist);
  multi-arch images count once per platform. Prune with ECR lifecycle policies and avoid turning scan types off.

## 5. Macie

- Default to **automated sensitive data discovery** (daily sampling across large estates). Add **discovery
  jobs** only for bounded needs: a dataset needing full coverage, scans on ingest, or custom identifiers on a
  small subset.
- Publish **sensitive data findings** to Security Hub (policy findings publish by default). They feed the
  Sensitive Data trait and the `SENSITIVE_DATA` indicator in GuardDuty attack sequences; not publishing degrades
  prioritization across services.
- Configure the S3 results repository early; results are kept only about 90 days and record every file examined,
  including what could not be scanned.
- Coverage: supported formats, and bucket policies that allow Macie (explicit denies need the Macie
  service-linked role allowed). Review the coverage page; monitoring stops at a per-account bucket ceiling.
- Tuning: use all managed data identifiers (not billed per identifier), cut false positives with allow lists,
  and add custom identifiers only for organization data. Where sensitive data is normal, alert only on
  unexpected placement.
- Cost: billed separately from Security Hub Essentials. Drivers: preventive control monitoring, jobs, and
  automated discovery. Jobs are outside the trial, the usual first-bill surprise; job creation shows an
  estimate.

## 6. IAM Access Analyzer

| Capability | Answers | Cost posture |
|---|---|---|
| External access | What is shared outside the zone of trust, including public? | No additional charge |
| Internal access | Which internal principals reach chosen critical resources? | Paid per resource monitored |
| Unused access | Which roles, credentials, permissions are unused? | Paid per role or user analyzed |
| Policy validation | Grammar and best-practice errors | No additional charge |
| Custom policy checks | Does a policy meet my standard? | Paid per API call |
| Policy generation | Template from CloudTrail activity | No additional charge |

Adoption order: organization external analyzer per Region; unused access analyzer with a long period; internal
analyzer for critical resources; validation in CI/CD; custom checks for high-risk changes.

- **Zone of trust**: organization (default) reports access from outside it; account-level reports any other
  account and suits isolated regulated accounts. Intra-organization access needs the internal analyzer.
- External and internal analyzers are Regional; unused access is global (one per account or organization).
  Create organization analyzers in the delegated administrator.
- **Archive rules** only for reviewed, approved sharing, with periodic review. For `AWSReservedSSO_` roles
  archive external findings only; their unused findings show permission sets to tighten. Pair forbidden-sharing
  findings with an SCP or RCP.
- Unused access: tracking period 1 to 365 days (only entities existing for the whole period count; start long);
  change it with `UpdateAnalyzer`. Pilot with a `resourceOwnerAccount` filter, not a second analyzer. Exclude
  break-glass roles and confirm rare-use permissions with owners. Remediate keys, passwords, roles, then
  permissions. Security Hub adds a free analyzer with a fixed 90-day lookback; one you create is separate and
  billed.
- **CI gates**: run policy validation first (the IAM Policy Validator tools for CloudFormation and Terraform
  fail builds on errors and security warnings), validate SCPs and RCPs before attaching, and run custom checks
  only when a policy changes (pull request stage): `CheckNoNewAccess` stops tightened policies re-expanding,
  `CheckAccessNotGranted` needs a shared, owned list of critical actions, `CheckNoPublicAccess` blocks public
  resource policies.
- Route via EventBridge and Security Hub CSPM (external and unused only). Check analyzers with `aws
  accessanalyzer list-analyzers --profile <profile> --region <region>` in every Region.

## 7. Continuum code vulnerabilities and AWS Security Agent

AWS Security Agent is now Continuum for penetration testing; the console, `securityagent` API/CLI, and IAM
policy names still say AWS Security Agent. Use the name the console shows. Both are AI-driven: treat output as
evidence to review.

Division of labor: Inspector covers vulnerable packages, binaries, and container images (Continuum flags a
library only if reachable from application code) and per-commit known-vulnerability gates through Code
Security; Continuum code vulnerabilities gives validated, context-ranked issues with patches; AWS Security
Agent penetration testing proves exploitability against a running application.

### 7.1 Code vulnerabilities

- Start with one known application; a first scan can yield hundreds of issues and pull requests. The first scan
  starts at creation even with `Manual only`, so set cost approval, a budget alert, focus mode, and issue limit
  first.
- Connect private repositories only (each fix is a pull request describing a vulnerability) and real source, not
  compiled output. Use one central environment account with a collector per workload account and Region; a new
  data access role replaces the stored one and must cover every collector.
- Source analysis means "traced", not a demonstrated exploit. Read likelihood and impact factors, not only
  severity. An empty list right after a successful scan is not clean; omitted `reachedCrownJewels` means
  unknown, not false; rescans of unchanged code add new issue IDs, so triage by flaw.
- A patch is a draft: keep generated, delivered, ready to deploy, and deployed-and-verified as separate states,
  and never auto-merge on delivery.
- Findings submitted from other scanners get a second opinion (confirm, discard, re-rate, patch) with little new
  detection. Sample one tool and keep the original tool. Not for runtime findings.
- Inference may run in another Region of the geography; check residency and access to source and patches. Treat
  these as application findings for the owner's backlog; they do not close CSPM control findings.

### 7.2 Penetration testing

- **Authorization first**: test only what you are authorized to test, under the AWS Acceptable Use Policy;
  unauthorized third-party testing can terminate tests. Verify domain ownership (DNS TXT, HTTP route, or Private
  VPC); subdomains are covered.
- **Scope**: target URLs are tested; accessible URLs are reachable but not tested (identity providers, SSO,
  CDNs), and every domain in a login redirect chain must be listed. Treat them as a trust boundary, since
  credentials may be sent there.
- **Out-of-scope paths** for destructive or irreversible actions and account-mutation paths (password reset,
  email change). Add defense in depth: pre-production target, non-production account, backups. A WAF bypass rule
  must be temporary and pre-production only, followed by a retest through the WAF.
- **Credentials**: dedicated test accounts with realistic user privileges, never administrators; Secrets Manager
  or a Lambda credential vendor, not inline; one per role to find privilege escalation; rotate or revoke
  afterward.
- **Access**: user role with `AWSSecurityAgentWebAppPolicy`, a separate administrator role with a
  customer-managed setup policy, never `securityagent:*`; scoped service role; one agent space per application;
  log to CloudWatch.
- **Results are non-deterministic**: run more than once, aggregate rather than diff, execute the verification
  scripts, and rank by application-specific severity and impact, not CVSS alone. Revalidate individual findings
  after a fix (Active or Resolved); review generated pull requests.
- **Cost**: set a maximum task-hour limit per run, scope by risk type, and tag spend.

## 8. Coverage checklist

| Service | Coverage check | Common silent gap |
|---|---|---|
| Security Hub | Administrator, home Region, root policy, new-account inheritance; Network Scanning policy and exclusion tags | One-time deployments assumed to cover new accounts; tag-excluded or short-lived resources unscanned |
| Security Hub CSPM | Central configuration; Config recording state | Standalone recorder scoped down, so controls show `NOT_AVAILABLE` or `WARNING` |
| GuardDuty | Members and plans per account and Region | Existing accounts not enrolled; policy type stops auto-enable |
| Runtime Monitoring, S3 Protection, Malware | Coverage tabs show Healthy; per-bucket malware plan and role | Unmanaged SSM, no Fargate task role, no new ECS deployment, custom DNS; assuming Extended Threat Detection enables S3 Protection |
| Detective | Accounts enrolled, auto-enable, GuardDuty on | Sandbox excluded, then needed in an incident |
| Security Lake | Sources by Region and account; trail present | Duplicate copies; opt-in sources off; contributor expiry unset |
| Inspector | Status by scan type, deep inspection, custom paths | Unscanned paths; excluded instances; code scanning off; old ECR images |
| Macie | Auto-enable, findings published, results bucket, coverage page | Unreadable buckets; findings unpublished; no results repository |
| Access Analyzer | External and internal per Region; one unused analyzer | Missing Region; management-account-only analyzer |
| Continuum code | Source selected; collectors associated; issues finished loading | Empty list read as clean; collector role replaced |
| AWS Security Agent | Verified domains, accessible URLs, exclusions, credentials | Unlisted login redirect domain; one run treated as exhaustive |

## 9. Primary sources

Upstream guides: `https://aws.github.io/aws-security-services-best-practices/guides/<dir>/` for `<dir>` in
security-hub, security-hub-cspm, guardduty, detective, security-lake, inspector, macie, access-analyzer,
continuum, security-agent ([index](https://aws.github.io/aws-security-services-best-practices/)).

AWS documentation those guides cite:

- [Security Hub user guide](https://docs.aws.amazon.com/securityhub/latest/userguide/what-is-securityhub-v2.html)
- [Enabling Security Hub](https://docs.aws.amazon.com/securityhub/latest/userguide/securityhub-v2-enable.html)
- [CSPM central configuration](https://docs.aws.amazon.com/securityhub/latest/userguide/central-configuration-intro.html)
- [Optimize AWS Config for Security Hub](https://aws.amazon.com/blogs/security/optimize-aws-config-for-aws-security-hub-to-effectively-manage-your-cloud-security-posture/)
- [GuardDuty Runtime Monitoring prerequisites](https://docs.aws.amazon.com/guardduty/latest/ug/runtime-monitoring-prerequisites.html)
- [Inspector VM Scanner](https://docs.aws.amazon.com/inspector/latest/user/inspector-vm-scanner.html)
- [Organizations Inspector policies](https://docs.aws.amazon.com/organizations/latest/userguide/orgs_manage_policies_inspector.html)
- [Macie discovery results repository](https://docs.aws.amazon.com/macie/latest/user/discovery-results-repository-s3.html)
- [IAM Access Analyzer user guide](https://docs.aws.amazon.com/IAM/latest/UserGuide/what-is-access-analyzer.html)
- [AWS Continuum user guide](https://docs.aws.amazon.com/continuum/latest/userguide/what-is-continuum.html)
- [AWS Security Agent user guide](https://docs.aws.amazon.com/securityagent/latest/userguide/)
- [Security Reference Architecture](https://docs.aws.amazon.com/prescriptive-guidance/latest/security-reference-architecture/organizations.html)
