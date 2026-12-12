# DR for Kubernetes, AWS and SaaS dependencies

Load this when planning or auditing recovery for Kubernetes clusters, AWS services, SaaS dependencies, or when designing chaos experiments for DR.

## Contents

- Chaos engineering
- DR for Kubernetes
- DR for AWS (Backup / Elastic DR, RDS and Aurora, EBS, S3, DynamoDB, IAM and KMS)
- DR for SaaS dependencies

## Chaos engineering — a specific subset

Chaos is continuous, fine-grained DR practice:

- [Litmus](https://litmuschaos.io/) — Kubernetes chaos.
- [Chaos Mesh](https://chaos-mesh.org/) — similar, CNCF.
- [AWS Fault Injection Service](https://aws.amazon.com/fis/) — AZ failure, EC2 kill, latency injection.
- [Gremlin](https://www.gremlin.com/) — commercial.

Rules:
- **Start in staging**. Only graduate to production when the team understands the blast radius.
- **Hypothesis first** — "If we kill 1 Kafka broker, consumer lag peaks at X but does not fail". Chaos without a hypothesis is vandalism.
- **Abort switch ready** — can you stop injecting in under 10 seconds?
- **Observability in place** — chaos that you cannot observe is not an experiment.

## DR for Kubernetes

The cluster's own state + workloads.

### Cluster state

- **etcd snapshot**: `etcdctl snapshot save`. Store encrypted and off-cluster. For managed K8s (EKS / GKE / AKS) this is handled by the provider, but you cannot restore selectively — be aware.
- **Velero** — back up namespaces / resources / PersistentVolume snapshots. Scheduled, to object storage. Supports cross-region restore. Test restores.

### Workload state

- **Stateless services**: no backup needed; re-deploy from git / container registry.
- **Stateful services**: the data is in a PV / external DB. Back up the data, not the pod.
- **ConfigMaps / Secrets**: in git (encrypted via SOPS / sealed-secrets) or external secret store.

### GitOps as DR

If every workload is reconciled from git (ArgoCD / Flux), then restoring from disaster is:

1. Stand up a fresh cluster.
2. Point ArgoCD / Flux at the git repo.
3. Wait for sync.
4. Restore data volumes / databases from their own backups.

Test this annually with a `destroy-and-rebuild` drill.

See [`kubectl-workflows`](../../kubectl-workflows) and [`helm-workflows`](../../helm-workflows).

## DR for AWS

### RDS / Aurora

- **RDS DB instances:** enable automated backups with a retention period that meets the recovery target; use `RestoreDBInstanceToPointInTime` for point-in-time recovery within that retention window. Cross-Region automated backup replication is available only for supported engine/Region and instance configurations; verify current support and destination KMS settings. For snapshot recovery, restore a new DB instance with `RestoreDBInstanceFromDBSnapshot`.
- **Aurora DB clusters:** automated backups support PITR within the cluster retention window; use `RestoreDBClusterToPointInTime` to create a cluster from a selected time. Aurora does not support cross-Region automated backup replication. For regional DR, configure a supported manual cluster snapshot copy or AWS Backup cross-Region copy policy, including destination Region/KMS key, cadence, retention, and copy completion monitoring. These copies are snapshots, not continuous replicated transaction logs.
- For either product, test the matching restore path in an isolated account/VPC: restore an RDS DB instance from its DB snapshot/PITR, or restore an Aurora DB cluster from a cluster snapshot using `RestoreDBClusterFromSnapshot` (then create/verify the writer DB instance when required by the chosen API path). Validate connectivity, schema, representative data, permissions, and measured RTO/RPO. Never use an instance-restore API as an Aurora cluster procedure.
- Manual snapshots before risky DDL can supplement the recovery plan, but do not replace scheduled recovery tests. Read replicas are availability/replication mechanisms and should not be treated as independent backups.

Official references: [RDS automated backup replication](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_ReplicateBackups.html), [Aurora backup retention limitations](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/Aurora.Managing.Backups.Retaining.html), [copying Aurora cluster snapshots](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-copy-snapshot.html), and [restoring an Aurora cluster](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-restore-snapshot.html). Recheck engine/Region and API details before a real recovery.

### AWS Backup and Elastic Disaster Recovery

- **AWS Backup** centralizes backup policies across services (EBS, RDS, DynamoDB, EFS and others). Use backup vaults with Vault Lock for immutability, cross-account and cross-Region copy for blast-radius isolation, and a logically air-gapped vault for ransomware recovery. Verify current service support per resource type.
- **AWS Elastic Disaster Recovery** replicates servers continuously to a low-cost staging area in the recovery Region for fast failover of EC2-style workloads. Drill it with the built-in recovery drills.

### EBS

- Policies via [Amazon Data Lifecycle Manager](https://docs.aws.amazon.com/ebs/latest/userguide/snapshot-lifecycle.html).
- Tag-based snapshot scheduling.
- Cross-region copy for DR.

### S3

- **Versioning**: always on for any bucket with mutable data.
- **Object Lock** in compliance or governance mode for regulatory data.
- **Cross-Region Replication** for redundancy.
- **Lifecycle rules** to Glacier / deep archive for old versions — cheap, still durable.
- **MFA Delete** adds protection against version deletion, but it can only be enabled with the root user through the CLI/API and is not compatible with lifecycle configurations. Prefer Object Lock where lifecycle rules are needed.

### DynamoDB

- Point-in-time recovery on, always.
- On-demand backup before destructive operations.
- Global Tables for multi-region active-active.

### IAM and KMS

- Customer-managed KMS keys with key rotation + cross-region replicas.
- IAM identity providers, policies, and roles: managed via Terraform / CloudFormation (see [`terraform-iac-expert`](../../terraform-iac-expert)).
- Never store the only copy of a KMS key material in one region.

See [`awscli-workflows`](../../awscli-workflows) for the safe-read-before-write rules around DR ops.

## DR for SaaS dependencies

Your DR is only as good as your weakest dependency.

- **Identity provider** (Okta / Azure AD / Google Workspace) outage → no logins. Plan the break-glass.
- **DNS** (Route53 / Cloudflare / Cloudflare for SaaS) → cache / TTL / multi-provider setup.
- **CDN** (CloudFront / Cloudflare / Fastly) → origin shields, failover patterns.
- **Email / SMS provider** → can't send password resets → DR-drill this.
- **Payment processor** → revenue impact; must have fallback or degraded mode.

For each critical SaaS:
1. What is their SLA?
2. What is our fallback if they are down for 4 hours?
3. Is the fallback tested?
