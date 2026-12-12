---
name: disaster-recovery
description: "Use when designing or auditing backup and recovery: restore tests, integrity, RTO/RPO, failover drills, and multi-region or ransomware recovery. Not routine deploy rollback."
---

# Disaster Recovery

A backup you have never restored is not a backup — it is a prayer. DR is the discipline of turning that prayer into a tested, timed, documented capability.

The fundamental question: **if the primary region / cluster / database disappears in the next five minutes, how long until service is restored, and how much data is lost?** Those two numbers — **RTO** and **RPO** — are business decisions expressed in seconds and dollars.

This skill is about the full loop: **define targets → design to meet them → test → operate → audit**. It pairs with [`incident-response`](../incident-response) (a DR event is an incident), [`observability`](../observability) (backup age is an SLI), [`database-migrations`](../database-migrations) (backups are the only real rollback for irreversible DDL).

## When to use

- Designing a backup strategy for a new service or system.
- Reviewing an existing backup strategy that has never been tested.
- Setting or negotiating RTO / RPO with the business.
- Planning a DR drill / failover game-day / chaos experiment.
- Auditing whether backups actually restore.
- Architecting multi-region / multi-AZ fallback.
- After an incident revealed a gap in recovery.

### When NOT to use

- Application-layer rollback of a single deploy → [`deploy-safety`](../deploy-safety).
- Schema migrations → [`database-migrations`](../database-migrations).
- In-process failures with no data-loss risk → [`diagnose`](../diagnose).

## RTO and RPO — make them concrete

**RPO (Recovery Point Objective)** — the maximum tolerable data loss, measured in time. "We can lose at most 5 minutes of writes."

**RTO (Recovery Time Objective)** — the maximum tolerable downtime, measured in time. "Service restored within 1 hour."

These are not technical numbers; they are business decisions. They drive architecture and cost.

### Typical tiers

| Tier | RPO | RTO | Pattern | Cost multiplier |
|------|-----|-----|---------|-----------------|
| **Cold standby** | hours | hours - day | Periodic backup; rebuild on failure | 1x |
| **Pilot light** | minutes | < 1h | Core data replicated; compute scaled on demand | 1.5-2x |
| **Warm standby** | seconds-minutes | minutes | Running replica at reduced capacity | 2-3x |
| **Hot standby / active-active** | near-zero | seconds | Two primaries in sync | 3-5x |

Pick per system, not per company. A user-facing checkout likely needs warm; a nightly report pipeline likely does cold.

### RTO/RPO per domain

Break down the system into RTO/RPO-distinct units:

```
Checkout API        → RPO 1 min,    RTO 10 min   (revenue impact)
User profile        → RPO 1 hour,   RTO 1 hour   (login still works)
Analytics pipeline  → RPO 1 day,    RTO 1 day    (reports delayed)
Logs / observability → RPO 1 hour,  RTO 4 hours  (post-incident review)
Documents / S3      → RPO 15 min,   RTO 30 min   (compliance)
```

Never claim a single global RTO/RPO. The number hides the weak link.

## Backup types — know the trade-offs

### Application / database

| Type | Captures | Restore time | Typical RPO |
|------|----------|-------------|-------------|
| **Logical dump** (`pg_dump`, `mysqldump`) | Schema + data as SQL | Slow; proportional to data size | Last dump — usually daily |
| **Physical snapshot** (RDS, EBS, VolumeSnapshot) | Block-level state | Fast (attach volume) | Last snapshot — usually hourly |
| **Continuous WAL / binlog shipping** | Every transaction | PITR possible | Seconds |
| **Logical replication** (streaming) | Every transaction | Already hot | Seconds - zero |
| **Hot standby / multi-AZ** | Every transaction, synchronous | Already hot | Zero |

Most production systems combine: **physical snapshot for baseline + WAL for PITR + replica for HA**.

### Object storage

- **Versioning on S3 / GCS / Azure Blob** + lifecycle policies + Object Lock / retention policies for compliance.
- **Cross-region replication** for regional redundancy.
- **Do not rely on soft-delete** — configure Object Lock (or MFA Delete, with the caveats in the AWS reference) for true immutability.

### Configuration / secrets / infra

- **GitOps** — infra is code; restore = re-apply from git. Terraform state itself needs backup (versioned S3 bucket; with the S3 backend use native locking, see [`terraform-iac-expert`](../terraform-iac-expert)).
- **Secrets**: AWS Secrets Manager / HashiCorp Vault have their own replication model; verify for your vendor.
- **Kubernetes state**: [Velero](https://velero.io/) backs up Kubernetes API objects plus volume snapshots or file-system backups of PVs, not etcd itself. Use `etcdctl snapshot save` for self-managed control planes.

### Logs / metrics / traces

Often overlooked:
- **Metric series**: Prometheus remote-write to a long-term store (Thanos / Mimir / Cortex / vendor).
- **Logs**: ship to S3 / GCS with lifecycle rules; replicate across regions.
- **Traces**: same, though retention is usually shorter.

Without these during a DR event you fly blind.

## 3-2-1-1-0 rule (modern)

Classic "3-2-1" backup rule, updated for ransomware / supply-chain:

- **3** copies of data.
- **2** different storage media.
- **1** off-site copy (different region / cloud / provider).
- **1** offline / immutable copy (Object Lock, air-gapped, write-once).
- **0** errors after restore verification.

The final "0" is what separates hope from capability.

## Test the restore, not the backup

The only thing that matters is: **can we restore, and how long does it take?**

Every backup must have a paired **test job** that runs on a schedule:

1. Pick a recent backup.
2. Restore to a scratch environment.
3. Run a data-integrity check (row counts, checksums, application smoke test).
4. Measure duration.
5. Alert on failure or duration regression.
6. Report metrics: `backup_age`, `last_successful_restore_age`, `last_restore_duration_seconds`.

If you cannot restore on demand, you do not have backups.

### Restore test cadence

| System importance | Restore test cadence |
|------------------|---------------------|
| SEV-1 data (revenue, compliance, user data) | Weekly |
| SEV-2 data | Monthly |
| SEV-3 data (internal) | Quarterly |

Cadence decays with data criticality; never "once a year" for critical data — drift accumulates.

### Backup-age SLI / SLO

Treat backup freshness as an SLI. Example Prometheus alert:

```yaml
- alert: BackupAgeHigh
  expr: time() - backup_last_success_timestamp{service="postgres-prod"} > 6 * 3600
  for: 5m
  labels:
    severity: page
    team: platform
  annotations:
    summary: "Postgres backup age > 6h"
    runbook: https://runbooks/platform/postgres-backup-age
```

Similarly alert on `restore_last_success_age` — if the automated restore hasn't run successfully recently, the backup is untested again.

See [`observability`](../observability).

## DR drill — quarterly game-day

A plan on paper is a wish. Exercise it.

### Drill scope levels

1. **Tabletop** — walk through the runbook with the team; confirm access, escalation, ownership. Lightweight, no production impact. Run quarterly.
2. **Partial failover** — failover one dependency to its standby (read replica → primary promotion, one AZ down simulation).
3. **Full regional failover** — take the primary region offline, bring up DR region, run for hours. Intensive, annual.
4. **Red team / chaos** — unannounced failure injection. Only when the team is ready.

Each drill produces action items. File them like [`incident-response`](../incident-response) postmortems.

### Drill readiness checklist

Before a drill:

- [ ] Everyone on-call knows it is happening.
- [ ] Customer-facing comm plan (status page note "planned exercise").
- [ ] Abort criteria defined — when do we call it off?
- [ ] Time-bounded — if drill runs over N hours, declare "exercise failed to meet RTO" and restore normal ops.
- [ ] Observation-only stance first; record data, do not fix issues live unless the exercise depends on the fix.

### Post-drill

- Blameless postmortem — what went well, what went badly (see [`incident-response`](../incident-response)).
- Actions tracked in the issue tracker.
- Run the same drill shape again in 6 months to measure improvement.

## Chaos, Kubernetes, AWS and SaaS dependencies

Read [references/aws-and-k8s-dr.md](references/aws-and-k8s-dr.md) when the system runs on Kubernetes or AWS, depends on critical SaaS (identity, DNS, CDN, email, payments), or you are designing a chaos experiment for DR.

## Ransomware-specific

Modern DR includes ransomware as a primary threat:

- **Immutable backups** (Object Lock, WORM, tapes) that even admins cannot delete.
- **Air-gapped or offline copies** of the most critical data.
- **Separate credentials** for backup systems — compromised prod credentials cannot also wipe backups.
- **Regular restore to a clean environment** — confirm backups themselves are not infected.
- **Detect before encrypt** — unusual file-modification rates as an alert signal.

## Documentation — the DR runbook

Every DR capability has a runbook. See [`runbook-authoring`](../runbook-authoring) for structure.

Minimum per critical system:

Per critical system, the runbook (shaped per `runbook-authoring`) carries: RTO and RPO targets, owner and escalation, last drill date and result, detection signals, failover decision criteria, exact fail-over commands each with a verify step, validation (smoke test and data integrity), communication, a separate fail-back procedure (not attempted during initial recovery), and post-event reconciliation.

## Anti-patterns

| Anti-pattern | Why it hurts |
|--------------|-------------|
| "We have backups" with no recent restore test | Almost always broken in ways you will discover at the worst moment |
| RTO/RPO picked without business input | Over-engineered in the wrong place; under-engineered in the critical place |
| Single-region architecture with no DR plan | One AWS us-east-1 event and you are out for a day |
| Backups in the same account / same region as primary | Ransomware or account compromise takes both |
| Credentials for backup system shared with prod | One compromise = total loss |
| DR runbook lives only in Confluence | Paywalled by Confluence being up |
| Nobody owns the backup job | Silent failure; nobody notices until disaster |
| Full-stack failover but untested DNS TTL | Customers still resolve to the dead primary |
| Manual steps in DR runbook that require an engineer's local tool | That engineer may be on holiday |
| Assumed read replicas are DR | They are not, until you test promotion under load |
| Tabletop-only drills | Only catches documentation gaps, not runtime gaps |
| DR tested only in the good-case scenario | Real DR is during the incident, at 3am, with half the team unavailable |
| "We will restore from X and figure it out" plan | Plans written during incidents cost minutes; RTO misses |
| Config / infra as code not in git | Nothing to reconcile against during cluster rebuild |

## Interaction with other skills

- [`incident-response`](../incident-response) — a DR event IS an incident. Combine the two disciplines.
- [`observability`](../observability) — `backup_age`, `last_restore_duration` are SLIs. Burn-rate alerts on them.
- [`database-migrations`](../database-migrations) — PITR is the only true rollback for some migrations. Verify PITR retention before the migration.
- [`runbook-authoring`](../runbook-authoring) — every DR capability has a runbook.
- [`deploy-safety`](../deploy-safety) — DR is not rollback. Application rollback is a different scope.
- [`security-hardening`](../security-hardening) — backup access control, backup encryption, key management.
- [`terraform-iac-expert`](../terraform-iac-expert) — infra as code is itself a DR asset.
- [`kubectl-workflows`](../kubectl-workflows) / [`helm-workflows`](../helm-workflows) — cluster + workload restoration path.
- [`awscli-workflows`](../awscli-workflows) — safe-by-default for the commands that touch DR assets.
- [`architecture-decision-records`](../architecture-decision-records) — record RTO/RPO decisions; record the choice of pilot-light vs warm-standby.
- [`pass-cli-secrets`](../pass-cli-secrets) — credentials for backup / DR paths are themselves in scope.

## Verification checklist

**Design phase:**

- [ ] RTO and RPO defined per system, agreed with business owners.
- [ ] Backup strategy documented per data class (app DB, object storage, secrets, K8s state, metrics / logs).
- [ ] 3-2-1-1-0 rule applied: ≥3 copies, ≥2 media, ≥1 off-site, ≥1 immutable.
- [ ] Backup credentials distinct from production credentials.
- [ ] Cross-region copies configured for critical data.
- [ ] Runbook written per critical system.

**Operating:**

- [ ] Automated restore test running on schedule; success / duration metrics published.
- [ ] `backup_age` alert configured with SLO.
- [ ] `last_successful_restore_age` alert configured.
- [ ] Drill performed within the last 6 months (partial or full).
- [ ] Action items from the last drill closed or tracked.

**During a DR event:**

- [ ] Incident declared (see [`incident-response`](../incident-response)).
- [ ] Runbook followed; deviations documented.
- [ ] Evidence preserved for postmortem.
- [ ] Customer communication on cadence.
- [ ] Clear resolution criteria before declaring recovered.
