# AWS Network and Edge Protection

Use this reference to design or review how an AWS workload is protected at the
network, DNS, HTTP, DDoS, and certificate layers. It expands section 3
("Network and edge") of [architecture-review.md](architecture-review.md) and is
distilled from the AWS Security Services Best Practices guides (snapshot `11dcf73`,
MIT-0). Service behavior, quotas, and names change, so confirm version-sensitive
claims in current AWS documentation; where upstream pages conflict or are
incomplete, this file says so. For Terraform modelling of WAF and Network
Firewall rule groups see
[terraform-iac-expert best practices](../../terraform-iac-expert/references/best-practices.md#granular-configuration-per-rule-group).

## Contents

1. Choosing the control layer
2. AWS WAF and edge architecture
3. AWS Network Firewall
4. Route 53 Resolver DNS Firewall
5. Central management: Network Security Manager and Firewall Manager
6. Certificate services: ACM and AWS Private CA
7. Review checklist
8. Primary sources

## 1. Choosing the control layer

Start from the traffic and the control objective, then add layers; each layer
catches what the others cannot see.

| Control | Sees / enforces | Use for | Cannot do |
|---|---|---|---|
| Security groups | L3/L4 per ENI, stateful allow-only, group references | Primary resource access; east-west by workload identity | Deny, domain filtering |
| Network ACLs | L3/L4 per subnet, stateless allow/deny | Few stable denies; emergency CIDR blocks | Scale; reference groups |
| VPC endpoints | Keeps AWS-service traffic off the internet path | S3/DynamoDB gateway endpoints everywhere; interface endpoints for chatty services | Inspect content |
| DNS Firewall | Queries to the VPC .2 Resolver | Cheapest egress control; C2, malware, tunneling, DGA | Hardcoded IPs, DNS-over-HTTPS |
| Network Firewall | L3-L7 stateful (Suricata) on routed traffic | Egress allowlists, IPS/IDS, east-west, non-HTTP ingress | Web attack logic (use WAF); .2 Resolver DNS |
| AWS WAF | L7 HTTP(S) on supported resources | Every internet-facing web app or API | Non-HTTP; TLS ending on the workload |
| Shield Standard/Advanced | L3/L4 DDoS (automatic) / enhanced detection, SRT, cost protection | Standard everywhere; Advanced for revenue-critical apps | Replace WAF rules |

Network Firewall never sees DNS to the .2 Resolver, VPC peering, Global
Accelerator traffic, or same-subnet traffic; cover those with DNS Firewall and
security groups.

- **Web ingress:** decentralized; each workload owns its entry (CloudFront +
  WAF, or ALB + WAF) with baseline rules managed centrally. Shared ingress VPCs
  need a specific mandate (required proxy layer, central private-CA TLS).
- **Non-HTTP ingress:** per-VPC Network Firewall endpoints between internet
  gateway and workload, one per used AZ; decide client-IP preservation.
- **Egress:** a real trade-off. Decentralized keeps ownership and failure
  domains local, no transit processing. Centralized cuts endpoint/NAT count and
  gives one inspection point but adds Transit Gateway/Cloud WAN processing. The
  overview calls it roughly even; the Network Firewall guide leans centralized
  for multi-account. Decide on cost, ownership, and any mandate for one point.
- **Egress order:** VPC endpoints, security-group egress limits, DNS Firewall,
  Network Firewall, NAT.
- **East-west:** security-group references first; accounts are the strongest
  boundary (VPC Lattice or PrivateLink for service-level access). Add Network
  Firewall via Transit Gateway/Cloud WAN only for IPS, protocol or domain
  control, or when teams freely edit their own groups.
- Network Firewall Proxy (explicit proxy) is preview upstream; not for
  production designs yet.

## 2. AWS WAF and edge architecture

Since July 2025 the console says "protection pack" for web ACL; APIs, ARNs and
CLI keep "web ACL". The terms are interchangeable.

### 2.1 Placement, origin protection, pack design

- Put CloudFront in front of HTTP workloads where feasible: edge WAF scales for
  L7 floods without warm-up, blocks before origin compute, and CloudFront
  absorbs L3/L4 volume. Supported resources: CloudFront, ALB, API Gateway REST,
  AppSync, Cognito user pool, App Runner, Verified Access, Amplify (CloudFront
  and Amplify need us-east-1).
- Prevent WAF bypass: private ALB via CloudFront VPC Origins, or public ALB
  with the CloudFront managed prefix list plus a secret origin header (use
  both; they close different paths). API Gateway REST has no security groups,
  so CloudFront injects `x-api-key`; S3 uses origin access control.
- Behind CloudFront the origin sees edge IPs; regional WAF IP rules need the
  forwarded-IP header. Non-AWS origins can sit behind CloudFront too.
- WAF rarely pays off on private ALBs with narrow security groups or static
  cached S3 content. NLB cannot take WAF (put an ALB behind it for HTTP), and
  WAF needs TLS terminated on the WAF resource.
- Body inspection limits vary by resource and upstream pages disagree (ALB and
  AppSync fixed at 8 KB; others 16 KB default, up to 64 KB). Verify, then block
  oversized bodies except on named upload paths.
- Default Allow plus block rules is the norm. Shared pack: lower fixed cost,
  bigger blast radius, hostname-scoped exceptions. Dedicated per app: smaller
  blast radius, IaC-aligned, duplicated baseline (central management enforces
  it). WCU is fixed per rule group at creation; 5,000 per pack cap, 1,500
  covered by standard pricing.

### 2.2 Rule order (block the most, cheapest, earliest)

Allow and Block terminate evaluation; Challenge/CAPTCHA terminate only if
failed. Later rules, labels, and per-request charges then never apply, and a
label-matching rule must sit after the rule that adds the label.

| Group | Contents |
|---|---|
| 1 | Anti-DDoS managed group (`AWSManagedRulesAntiDDoSRuleSet`), before even IP allow lists |
| 2 | IP allow (sparingly) and block lists, geo, blanket and scoped rate rules, IP reputation and anonymous IP |
| 3 | Free managed baseline (Core Rule Set, Known Bad Inputs) and use-case groups (SQL, Linux, POSIX, Windows, PHP, WordPress) |
| 4 | False-positive exceptions and application-specific rules |
| 5 | Partner groups, Bot Control, Fraud Control (ATP/ACFP) with scope-down |

Upstream's table, prose, and NSM design order items inside group 2 differently;
treat group order as firm and intra-group order as judgment.

### 2.3 Managed rules, custom rules, labels

- Baseline everywhere: Anti-DDoS, Amazon IP reputation, Core Rule Set, Known Bad
  Inputs; keep reputation lists at least in Count for labels. Enforce
  `AnonymousIPList` where VPN/Tor has no legitimate use; enforce
  `HostingProviderIPList` only on browser-only endpoints (breaks API/webhooks).
  Enable use-case groups only for stacks you run.
- Typical false positives: `SizeRestrictions_BODY`, `CrossSiteScripting_*`,
  `Log4JRCE_BODY`. Prefer a **static, tested version**; subscribe to the
  version SNS topic and alarm on `DaysToExpiry` (`AWS/WAFV2`), since an expired
  static version silently moves to default. IP reputation lists are unversioned.
- Scope-down applies to a whole group: use it for cost (Bot Control) and IP
  exception sets, not per-rule false positives. Anti-DDoS may Challenge during
  events; tune for native apps and API clients. Partner groups are paid and
  often high-WCU; exhaust free AWS groups first.
- Blanket rate rule by client IP at a high bar, plus stricter scoped rules for
  login or costly URIs; composite keys (IP + cookie/token/host) where users
  share IPs. Windows are 60, 120, 300, or 600 seconds. Set thresholds from
  logged peaks plus a 50-100% buffer; run a lower twin in Count first.
- Geo blocking is coarse (mis-mapped IPs, VPN bypass): compliance or clear
  no-user regions only.
- False positives: set the managed rule to Count, re-implement the block below
  it with exclusions. Never add a blanket Allow; it skips every later rule.
- At scale use one exception rule per app/URI that only adds a custom label,
  plus one enforcement rule per AMR label that blocks unless that label is
  present: `awswaf:managed:aws:core-rule-set:CrossSiteScripting_Body` blocked
  unless `exception:core-rule-set:CrossSiteScripting_Body`. Each new AMR label
  (new group or version) needs its own block rule, or it is counted but never
  blocked.

### 2.4 Bot control, fraud, CAPTCHA, Challenge

| Feature | Guidance |
|---|---|
| Bot Control Common | Visibility/policy for self-identifying bots and AI crawlers; verified vs unverified (User-Agent never verifies); Web Bot Authentication (v4.0+) labels signed bots |
| Bot Control Targeted | Behavioral/ML detection of evasive bots; scope narrowly to high-value paths |
| ATP / ACFP | Need exact login/registration path and field mappings; response inspection only on CloudFront; best with SDK tokens; multi-endpoint and multi-step flows undocumented upstream |
| Challenge / CAPTCHA | Challenge is invisible and stops non-browser clients; CAPTCHA adds friction, reserve for rare high-value actions; reactive interstitials work only on GET for HTML |
| Integration | Passive SDK tokens at page load, proactive CAPTCHA before POST, reactive last |
| Immunity/token domain | Default 300 s; trade security, friction, cost; set token domain for multi-host apps |

Bot Control and Fraud Control bill per evaluated request, so scope down to
dynamic sensitive paths. Challenge/CAPTCHA issued as an AMR's own default action
is included; custom rules or overridden actions are billed.

### 2.5 Rollout, tuning, logging, cost

1. Start from a pre-configured pack or deliberate rule list, all rules Count.
2. Enable logging, queries, and dashboards before enforcing; collect 1-2 weeks.
3. Enforce low-risk rules first (no or clearly malicious hits, reputation,
   validated rate limits, baseline XSS/SQLi), then exceptions, then decide which
   rules stay Count. Repeat for every new rule or AMR version (run new versions
   in Count beside the old).

- Tuning queries: requests per source IP in the rate window's bin; matches per
  label by host/URI/method (concentrated means exception, widespread means
  attack); label hits lacking reputation labels.
- Log destinations: CloudWatch Logs (simple, native dashboard), S3 + Athena
  (cheap, long retention), OpenSearch Serverless (fast investigation), Firehose
  to SIEM. Central management cannot use CloudWatch Logs; use S3, Firehose, or
  Security Lake.
- Bodies are never logged. Redact `Authorization`, `Cookie`, API-key headers
  (permanent). Retain 30-90 days unless compliance says more. Filter only with a
  stated reason; filtered requests cannot be explained later.
- Cost drivers: packs, rules (a group counts once), requests, WCU above the
  included tier, extended body inspection, Challenge/CAPTCHA events, premium
  group subscriptions and per-request fees, partner groups, logging. Levers:
  scope-down, passive SDK, immunity time, dedicated vs shared packs, log
  filtering/retention. Shield Advanced waives standard WAF and Anti-DDoS fees on
  protected resources, not Bot Control Targeted, ATP, ACFP, or CAPTCHA.

## 3. AWS Network Firewall

### 3.1 Mental model and deployment

- The stateless engine (per packet, L3/L4) feeds the stateful Suricata engine
  (connection and L7 aware). Set the stateless default to forward to stateful
  and write **no** stateless rules; a broad stateless pass bypasses everything.
- Endpoints sit in dedicated subnets, one per used AZ; avoid combined
  deployment models as a start (two routing and policy sets).

| Model | Choose when | Watch |
|---|---|---|
| Centralized, native Transit Gateway attachment | Default for new centralized inspection | Appliance mode automatic; static TGW routes; per-account chargeback; no endpoint flow logs/metrics; no TGW encryption |
| Centralized, own inspection VPC | Central ingress inspection, endpoint metrics, TGW encryption | Enable appliance mode yourself; no firewall chargeback |
| Cloud WAN service insertion | Cloud WAN is already the backbone | Same VPC ownership |
| One firewall per VPC | Few accounts, independent failure domains | Endpoint cost multiplies |
| Multiple VPC endpoint associations | Local endpoints, one policy (up to 50 secondary per AZ) | No TLS inspection; east-west within AZ only |

- Keep inspection AZ-local with same-AZ routes; asymmetry causes mid-stream
  flows and silent inspection loss. Share via AWS RAM. Use Firewall Manager
  mainly for distributed fleets; central firewalls fit IaC plus Git review.

### 3.2 Policy settings

- **Strict rule order** only; Action Order reorders by action so pass beats drop.
- **Default actions:** "Application drop established (server-directed only)"
  plus its alert twin; drop without the twin discards silently. "Drop all"
  breaks SNI filtering; "Alert all" floods logs. Session holding conflicts.
- **`$HOME_NET`:** set once at policy level to all RFC 1918 ranges. The default
  is the firewall VPC CIDR, so managed signatures miss spoke traffic. Avoid
  rule-group overrides; deploy the `$HOME_NET` detection rule.
- **Stream exception policy:** Reject for most production. Changing it, or any
  stateful engine option, restarts the firewall; schedule it.
- **TCP idle timeout** (60-6000 s, default 350): at or below 350 s with a NAT
  gateway in path; otherwise prefer keepalives. Set it in IaC.
- New block rules hit only new flows; use Flow Flush, not a state-table reset.

### 3.3 Rules and managed groups

- Prefer plain custom Suricata rules (portable, versionable) over domain-list
  and builder abstractions. Unique SIDs, descriptive `msg:`.
- Add `flow:` (usually `flow:to_server`) to every `tcp`/`udp`/`ip` rule, or
  Suricata locks the verdict on the first packet and later L7 rules never run:

  ```text
  pass tcp $HOME_NET any -> any 80 (flow:to_server; sid:2;)
  ```
- `pass` ends inspection for the rest of the stream, including managed
  signatures: match `tls.sni`/`http.host`, not "any 443". Passes log only with
  `alert;`, which hit counters also need.
- Egress: domain allowlist (SNI and HTTP host) plus default drop, seeded with
  Traffic Analysis Mode (30 days of observed domains). Compromised clients can
  spoof SNI; TLS inspection closes that gap.
- Consolidate custom rules in one or few groups: the 20 stateful-group limit is
  shared with managed groups and capacity is fixed at creation (size via
  dry-run create, add headroom). Check current quotas; they can be raised.
- Every policy: Active Threat Defense (`AttackInfrastructureStrictOrder`) and the
  four domain/IP reputation groups; signatures baseline Botnet, Malware,
  Exploits, then by scenario (egress: BotnetWeb, MalwareWeb, Phishing;
  east-west: Scanners, IOC, WebAttacks; ingress: WebAttacks, IOC). Ship new and
  managed rules in alert (drop-to-alert override), then move ATD and reputation
  to drop first. IP-set references on prefix lists handle changing IPs.

### 3.4 TLS inspection

- Use for content/URL-path filtering, mandated decryption, or SNI-spoof
  protection; skip when SNI filtering suffices or clients pin certificates.
- Outbound needs your own CA (CA:TRUE, keyCertSign) imported into ACM, never a
  public CA, plus client trust-store distribution. Inbound: scope to specific
  CIDRs and ports (in-scope non-TLS or SNI-less traffic is dropped); public web
  apps should use CloudFront + WAF. Extra Advanced Inspection charge; no
  multi-endpoint support.

### 3.5 Logging, rollout, cost

- Alert, flow (after flow end), and TLS logs; one destination per type. Alarm on
  `StreamExceptionPolicyPackets`, `DroppedPackets`, `RejectedPackets`,
  `TLSErrors`, and unexpected zero `ReceivedPackets`. Review alerts daily for
  two weeks, then weekly; review rule hits monthly.
- **Safe rollout (monitor mode):** strict order, stateless forward, RFC 1918
  `$HOME_NET`, Reject, 350 s, alert-only default, managed groups with
  drop-to-alert, plus monitor rules (`$HOME_NET` check, plaintext HTTP,
  east-west, unexpected inbound). After observing: (1) remove overrides, ATD and
  reputation first; (2) add the drop default beside its alert twin; (3) add
  allowlist passes from observed domains; (4) convert east-west monitoring into
  explicit passes/drops. Request a stateful capacity quota increase early.
- Cost drivers: endpoint-hours per AZ, processed GB, TLS Advanced Inspection
  hours, data transfer, logs. Levers: centralize, delete idle endpoints,
  AZ-local routing, gateway endpoints, DNS Firewall, `noalert;` on helper
  rules. Zonal NAT gateways in the same path are credited against firewall
  usage (same Region and payer); regional NAT is excluded.

## 4. Route 53 Resolver DNS Firewall

- Associate with every VPC that uses the .2 Resolver (Network Firewall cannot
  see that path); enforce centrally with Firewall Manager for new VPCs.
- Layer AWS managed domain lists, DNS Firewall Advanced groups (tunneling,
  DGA), then custom lists; actions are allow, alert, block.
- Upstream gives no formal rollout. Recommended here: alert first, review query
  logs, then block, with an allow list for known-good domains. Enable Resolver
  query logging (CloudWatch Logs or S3) with retention.
- Fail-open vs fail-closed is not covered upstream; in a review ask which mode
  each VPC uses and whether it matches availability needs (verify in AWS docs).
- Limits: DNS only; hardcoded IPs and DNS-over-HTTPS bypass it.

## 5. Central management: Network Security Manager and Firewall Manager

Upstream names **AWS Network Security Manager (NSM)** as the recommended way to
manage AWS WAF and AWS Shield Advanced centrally going forward. Network Firewall
support in NSM is "coming soon" and its sync-troubleshooting page is a stub.
NSM is distinct from AWS Firewall Manager.

| Need | Manager |
|---|---|
| WAF and Shield Advanced across accounts | NSM (Firewall Manager remains for existing estates) |
| Network Firewall fleets, DNS Firewall, security groups, NACLs | Firewall Manager |

- **Resources:** NSM rules (inspection or firewall-configuration, no scope),
  optional templates, policies (one priority), scopes (accounts, OUs, resource
  types, tags, ARNs, properties), deployments (one or two policies to exactly
  one scope). Multi-account needs an NSM delegated administrator plus AWS RAM.
- **Versions:** drafts and up to 10 immutable snapshots per resource.
  Production references snapshots, not latest; promote by changing the
  reference. Saving an edit to an Active resource goes live immediately
  wherever latest is referenced.
- **Policies:** one per need, scope, and owner; separate per team. Priority is
  per firewall type; lower runs first and wins conflicts. Ranges: 1-9 mandatory
  exceptions, 10-99 mandatory baselines, 100-199 inspect (Count and label),
  200-9499 application exceptions, 9500-9999 enforce, 10,000+ defaults.
- **WAF reference order:** Anti-DDoS 10, logging 20, IP allow 30, threat intel
  40, IP reputation 50, geo 60, blanket rate 70, AMRs-in-Count 100, application
  exceptions 200-9499, AMR block-with-exceptions 9500, partner 9600, Bot
  Control 9700, Fraud Control 9800, default action 10,000.
- **WAF sections:** pre-process groups (central, not overridable), local web
  ACL rules, post-process groups. Priority orders only within a section;
  post-process groups cannot read local labels, so locals use a local Allow.
- **Label exceptions** (see 2.3): central Count policy, application-owned
  exception-label policy, central block-unless-excepted policy.
- **Scopes:** build from existing accounts, OUs, tags; one owner each; share
  broad stable scopes (for example "All Public Facing Resources"). CloudFront
  and regional resources need separate scopes and deployments; exclude private
  API Gateway stages explicitly (no endpoint-type condition).
- **Deployments:** one per team and scope; review what a scope matches before
  publishing. Sync troubleshooting: no upstream guidance; record sync status.
- **Shield Advanced:** NSM only enables per-resource protection; subscription,
  SRT access, and proactive engagement are configured outside NSM, and L7 DDoS
  rules live in the WAF Anti-DDoS rule.
- **Firewall Manager with WAF:** first rule groups run before account rules,
  last groups after. Central exceptions go in first groups; self-service puts
  enforcement in last groups. Keep compliance rules (embargo) central.

## 6. Certificate services: ACM and AWS Private CA

- ACM certificates work only with integrated services (load balancers,
  CloudFront, API Gateway); ACM is regional, CloudFront needs us-east-1, and
  certificates are not shared across accounts. Validity is fixed (upstream, as
  of snapshot: 198 days public, 13 months private); import for other terms.
- **Validation:** prefer DNS; renewal needs the record to remain and the
  certificate in use; email needs manual approval. Domain lists are immutable.
  Public certificates enter certificate transparency logs; keep sensitive names
  out.
- **Access:** ACM has no resource policies or RCPs. Use IAM and SCPs, separate
  production and non-production by account, and restrict `kms:CreateGrant`
  (optionally by `kms:EncryptionContext` certificate ARN). Do not pin
  ACM-issued certificates (renewal changes the key).
- **Expiry alerting:** ACM does not renew or notify for imported certificates or
  Private CA `IssueCertificate` output. Use the ACM approaching-expiration
  EventBridge event (daily from 45 days; `PutAccountConfiguration` sets 1-45),
  CloudWatch alarms, or Config rules; track imported renewals; tag owners;
  enable CloudTrail first.
- **Private CA hierarchy:** root in an isolated MFA-protected account, signing
  only subordinate CAs; subordinates issue leaves; 2-3 levels (max 5). Set CA
  validity at creation (leaves cannot outlast the CA). Use name constraints,
  templates, and periodic algorithm review.
- **Separation of duties:** distinct IAM roles for CA administration and
  issuance; condition issuance by domain; share issuing CAs through RAM or a CA
  resource policy (Regional); never share the root. The CA behind Network
  Firewall outbound TLS inspection is equally high-value.
- **Revocation:** enable OCSP or CRL. OCSP is a public endpoint and can lag up to
  about an hour; CRLs update about 30 minutes after revocation, optionally
  partitioned. Block Public Access on CRL buckets. Rotate CA keys and log to
  CloudTrail.

## 7. Review checklist

| Control | Evidence to collect | Common misconfiguration |
|---|---|---|
| Public entry points, origin protection | Inventory, route and SG reachability, prefix list, origin header, VPC Origin, OAC | Forgotten public ALB/API stage; origin reachable directly |
| WAF order and enforcement | Pack IaC, priorities, action per rule, Count list with owner/date | Anti-DDoS not first; paid groups early; broad Allow; Count forever |
| Managed versions | Static versions, SNS, `DaysToExpiry` alarm | Default drift; unnoticed expiry |
| Rate limits, bot/fraud scope | Blanket and sensitive-path rules, scope-down, login mappings | No rate rule; Bot Control on static assets; wrong ATP path |
| WAF logging | Destination, redaction, retention, filters | No logs; secrets logged; over-filtering |
| Shield Advanced | Subscription, protected resources, SRT contacts | Subscribed but resources unprotected |
| NFW policy | Strict order, default action pair, stream policy, timeout, stateless forward | Action Order; drop without alert twin; broad stateless pass |
| `$HOME_NET` | Policy variable, detection rule alerts | VPC-only default; managed rules never fire |
| Rule hygiene | `flow:`, SIDs, narrow passes, group count | No `flow:`; `pass tcp ... 443`; many tiny groups |
| Routing, managed rules | Route tables, appliance mode, AZ-local endpoints, ATD/reputation alert vs drop state | Cross-AZ routes; stuck on drop-to-alert override |
| TLS inspection | Scope, CA in ACM, trust store, `TLSErrors` | Any/any scope; public CA attempted |
| DNS Firewall | Per-VPC association, rules, query logs, fail mode | Unassociated VPCs; alert-only forever |
| Egress and segmentation | Endpoints, SG egress, NFW path, NAT, account/SG layout | Allow-all egress; S3 via firewall; CIDR-based SGs |
| Central policy | NSM/FMS scopes, owners, snapshots, sync status | Production on latest; scope widened; unsynced accounts |
| Certificates and Private CA | Inventory, validation, expiry alarms, hierarchy, root isolation, revocation | Email validation; unmonitored imports; root issuing leaves |

## 8. Primary sources

Upstream (AWS Security Services Best Practices, MIT-0). Page URL is
`https://aws.github.io/aws-security-services-best-practices/guides/<path>/`:

- `firewall-overview/{fundamentals,ingress-patterns,egress-patterns,segmentation,cost-and-reference}/docs/`
- `waf/{recommended-http-architecture,recommended-waf-rule-order,aws-managed-rules,custom-rules,bot-management,fraud-prevention,captcha-and-challenge,operationalizing,waf-logging,monitoring-waf-rules,waf-cost,prerequisites}/docs/`
- `network-firewall/{prerequisites,deployment-architecture,firewall-policy-configuration,customer-managed-rules,aws-managed-rules,tls-inspection,logging-and-monitoring,getting-started-policy,cost-considerations,quick-reference}/docs/`
- `dns-firewall/`, `certificate-services/`,
  `network-security-manager/{policies,policy-priority,scopes,deployments}/docs/`,
  `network-security-manager/firewall-types/{aws-waf,shield-advanced}/docs/`

AWS documentation cited by upstream:

- <https://docs.aws.amazon.com/waf/latest/developerguide/how-aws-waf-works-resources.html>
- <https://docs.aws.amazon.com/waf/latest/developerguide/waf-bot-control.html>
- <https://docs.aws.amazon.com/waf/latest/developerguide/fms-chapter.html>
- <https://docs.aws.amazon.com/network-firewall/latest/developerguide/suricata-rule-evaluation-order.html>
- <https://docs.aws.amazon.com/network-firewall/latest/developerguide/stream-exception-policy.html>
- <https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/resolver-dns-firewall-overview.html>
- <https://docs.aws.amazon.com/acm/latest/userguide/managed-renewal.html>
- <https://docs.aws.amazon.com/privateca/latest/userguide/PcaWelcome.html>
