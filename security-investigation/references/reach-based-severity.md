# Reach-Based Severity

A finding's label describes the hole. Severity must describe what is on the other
side of it. "Defenders think in lists. Attackers think in graphs"
([John Lambert](https://github.com/JohnLaTwC/Shared)): rate the path, not the item.

## Contents

1. Why the vendor label is not enough
2. Build the path
3. Rate it
4. Keep it honest
5. Finding edges by environment
6. Worked examples
7. Sources

## 1. Why the vendor label is not enough

- A CVSS Base score covers one vulnerability in isolation. FIRST's user guide
  tells analysts to add threat and environment data, and allows scoring a chain
  using the least restrictive exploitability and the most severe impact in it.
- CISA's SSVC guide considers chaining explicitly: an authentication barrier
  stops counting when another flaw gives the attacker an account. Disclosing
  credentials that give total control of a component is "Total" impact.
- Some tools fall back to likelihood when they cannot determine impact (Security
  Hub exposure findings document this). An unknown destination then looks mild.

## 2. Build the path

1. **Entry.** Who can trigger it today: internet, any customer, any employee, an
   existing foothold, an administrator? Is the actor already there?
2. **Gain.** What exactly do they hold afterwards: a file read, a request from the
   server, a token, a shell, an identity? Name it; "access" is not a gain.
3. **Edges.** What does that gain open? Identities it can become, secrets it can
   read, networks it can reach, systems that trust it, code it can change.
4. **Repeat** from each new position until you reach a destination or a control
   that stops it.
5. **Destination.** Classify the worst one reached:

| Tier | Destination | Examples |
|---|---|---|
| A Control | Can take over many systems or erase recovery | Cloud organization or account admin, cluster-admin, domain admin, identity provider, CI/CD with production deploy, secrets manager, hypervisor, backups |
| B Crown data or money | Direct serious harm | Customer or regulated data, production database, payments, signing keys, client environments |
| C Foothold | One production workload or internal network position | Application shell without sensitive access |
| D Contained | Isolated, non-production, or public data | Sandbox, marketing page |

Label every hop:

- `observed`: evidence shows the attacker did it.
- `derived`: configuration or a safe check proves it is possible.
- `assumed`: plausible, not checked.

## 3. Rate it

| Path state | A or B | C | D |
|---|---|---|---|
| Destination reached (`observed`) | Critical | High | Medium |
| Complete path (all hops `observed` or `derived`), entry open to the actor or the public | Critical | High | Low |
| Complete path, entry needs insider access, a rare condition, or strong privileges | High | Medium | Low |
| One or more hops `assumed` | High, provisional | Medium, provisional | Low |
| A control verifiably breaks every path | Rate only what stays exposed before the break, using the row above for that tier | Same | Same |

Then adjust:

- **Never go below demonstrated impact.** Reach can raise priority; a broken path
  cannot erase harm that already happened.
- **Raise at most one level in total**, for an active actor, a path that already
  worked here (below), or a CVE on the path listed in
  [CISA KEV](https://www.cisa.gov/known-exploited-vulnerabilities-catalog).
  Missing logs lower confidence and go under gaps; they do not raise the level.
- **Unknown is not tier D.** If nobody listed what the position can reach, the
  destination is `assumed`: use the worst tier plausible for that kind of asset,
  mark it provisional, and enumerate.
- **EPSS** estimates the probability of exploitation in general, not against you.
  Use it to order similar items, never to lower a path that is already proven.
- **Provisional ratings expire.** Give each assumed hop its cheapest check, an
  owner, and a time limit; then re-rate up or down.

```bash
curl -sS "https://api.first.org/data/v1/epss?cve=<CVE>" | jq '.data[0] | {cve, epss, percentile, date}'
curl -sS https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json \
  | jq --arg c "<CVE>" '.vulnerabilities[] | select(.cveID==$c)'
```

### Has this path been used here before?

Always look: past incidents, tickets, and logs for the same entry, identity, or
hop. Match the path, not the actor; proving it is the same person is rarely
possible and not needed.

| History in this environment | Effect |
|---|---|
| Worked before and is still open, or open again | Those hops become `observed`. Raise one level, reopen or link the earlier incident, and treat it as an incident |
| Worked before, now verifiably closed | No raise. Test that the fix holds on every equivalent entry |
| Tried before and failed | No raise by itself. Verify the control that stopped it and note the interest |
| Logs do not go back far enough | Unknown, not "never used". Record the gap |

A path that works twice means the first response missed something: the entry, a
credential, or persistence. Scope from the **first** use, not from today's alert,
and do not close until the root cause is removed and the path is retested.

### Urgency and response

Priority sets urgency, not the kind of response:

| Situation | Treat as |
|---|---|
| Evidence of an actor (stage 2 or later), now or in an earlier use of a path still open | Declared incident. Critical maps to SEV-1, High to SEV-2, Medium to SEV-3, Low to SEV-4 in [`incident-response`](../../incident-response), unless the organization has its own scale |
| Exposure with no sign of use | Urgent fix, not an incident: Critical today, High this week, then normal backlog. Hunt for past use before closing |

The SEV table's public status updates are for outages. For a security incident the
security lead and legal decide what is said, to whom, and when; an early public
note can warn the actor.

## 4. Keep it honest

Reach is powerful and easy to abuse. If everything is Critical, nothing is.

- Every raised rating shows the full path. No path, no raise.
- Test each hop by trying to **break** it: network policy, permission boundary,
  MFA, token audience, read-only role, segmentation, short lifetime.
- A control counts only when verified in the live configuration. "There should be
  a firewall" is `assumed`, in either direction.
- Prove possibility from configuration, permissions, and simulators. Do not
  exploit the next hop to win the argument; that needs explicit authorization.
- State the vendor rating next to yours and one sentence on why they differ.
- Several findings on one path are one risk with several fixes. Report the path
  once.
- **Fix the choke point.** Prefer the hop shared by most paths, often an
  over-privileged role or a reused secret, over the noisiest finding.

## 5. Finding edges by environment

Read-only checks. Run them with an authorized identity against a named target,
never with the credential under investigation.

| Position | Ask | Where to look |
|---|---|---|
| Web app or API | What does the process hold? SSRF to metadata or internal services? | Environment and mounted secrets (names, not values), database grants, egress rules |
| Linux host | Which credentials and trusts live here? | SSH keys and agents, `sudo -l`, cloud CLI profiles, service tokens, Docker socket, mounted shares |
| Container or pod | Can it reach the node, API server, or cloud role? | Service account, `privileged`, `hostPath`, host namespaces, NetworkPolicy, workload identity |
| Kubernetes identity | What can it create or read? | `kubectl --context <ctx> auth can-i --list --as=system:serviceaccount:<ns>:<sa> -n <ns>`; creating pods or reading secrets usually means more than it seems |
| AWS principal | Which roles, data, and services? | [AWS reach analysis](../../aws-security-incident-response/references/reach-analysis.md) |
| CI/CD | Can a pull request or branch reach deploy credentials? | OIDC trust conditions, runner sharing, protected environments, secret scopes |
| User account | What does single sign-on open? | Groups, OAuth grants, mailbox (password resets), admin consoles, API tokens |
| Vendor or client link | Whose environment is next? | Cross-account trust, VPN, shared credentials, support access |

Graph tools such as BloodHound (directory and identity) help when the environment
is already collected. Running a new collector is noisy and needs approval.

## 6. Worked examples

**Low becomes Critical.** Scanner: "debug endpoint exposes environment", Low.

```text
Internet -> /debug [observed: 200 from 192.0.2.10 at 12:04Z]
  -> CI token in the output [observed: variable present in the response]
  -> pipeline can assume the deploy role [derived: trust policy allows this project]
  -> role writes to production and reads the customer bucket [derived: policy simulation]
Vendor: Low. Demonstrated: High (live credential disclosed). Reach: tier A, complete. Priority: Critical.
Do now: revoke the token, then close the endpoint. Hunt for token use since 12:04Z.
```

**Low stays Low.** Same finding, but the only variable is a public analytics ID
and the service has no role, no secrets, and egress denied (all verified).
Destination tier D. Fix it in the normal backlog and record what was checked.

**Critical comes down.** CVE rated 9.8 in a library on an isolated batch host: no
inbound path, vulnerable function not loaded, no credentials, all verified. It
rates Low (tier D) with a normal patch deadline. If any of those three were only
assumed, the rating would stay up until checked.

**Medium becomes High, provisional.** Internal wiki allows stored script. An administrator
session may reach user management, but nobody checked whether it uses a separate
login. Rate High, provisional; ask the wiki owner today.

## 7. Sources

- [FIRST CVSS v4.0 User Guide](https://www.first.org/cvss/v4.0/user-guide), vulnerability chaining and environmental assessment.
- [CISA SSVC Guide](https://www.cisa.gov/sites/default/files/publications/cisa-ssvc-guide%20508c.pdf), automatable, technical impact, and chaining.
- [FIRST EPSS FAQ](https://www.first.org/epss/faq).
- [NIST SP 800-61r3](https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-61r3.pdf), RS.MA-02/03 (triage, prioritize) and RS.AN-08 (magnitude, including other potential targets).
- [Security Hub exposure severity](https://docs.aws.amazon.com/securityhub/latest/userguide/exposure-findings-severity.html).

The tiers and the matrix are this repository's synthesis of those sources, not a
published standard. Replace them with the organization's policy where one exists.
