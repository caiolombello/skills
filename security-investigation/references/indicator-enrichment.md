# Indicator Enrichment

How to investigate an IP, domain, URL, or hash without tipping off the actor,
leaking your case, or mistaking a score for a conclusion.

## Contents

1. Before any lookup
2. Running the script
3. Manual lookups
4. Reading the results
5. Pivot to your own logs
6. Domains, URLs, and hashes
7. Blocking
8. Sources and terms

## 1. Before any lookup

**Is this the real client address?** Behind a CDN, load balancer, or NAT, the
logged address may be your own proxy. `X-Forwarded-For` is attacker-controlled
except for the entries your trusted proxies appended.

**Is it ours or expected?** Check inventory, cloud public IPs, VPN and office
egress, monitoring, approved scanners, pen-test windows, partners, and clients.
Confirm against a record, not memory. An internal source is usually worse news
than an external one: it suggests a foothold.

**Can we disclose it?** Every per-address lookup tells the provider someone cares
about that address.

| Situation | Use |
|---|---|
| Ordinary internet scanner or brute force | Full script |
| Targeted attack, embargoed or TLP:RED indicator, client restriction | `--no-disclose` (bulk lists matched locally) |
| Private, CGNAT, or own range | Inventory, DHCP, flow logs; never a third party |

Reverse DNS is not fully passive: resolving a PTR can reach name servers run by
whoever controls the block. The script skips it unless `--ptr` is given.

## 2. Running the script

```bash
python3 scripts/enrich_ip.py <ip> [<ip>...] --at <event-time-UTC> --format md
python3 scripts/enrich_ip.py --file ips.txt --own-range <cidr> > enrichment.json
```

- `--at` matters. Addresses are reassigned, so it adds the origin ASN at the time
  of the event, compares the registration date, and prints a Tor history link.
- Rank before enriching. Start with addresses that **succeeded** at something;
  put all of them in one run so each bulk list downloads once.
- Optional keys come from the environment: `ABUSEIPDB_API_KEY`, `VT_API_KEY`,
  `GREYNOISE_API_KEY`. Get them through
  [`pass-cli-secrets`](../../pass-cli-secrets), never on the command line, and
  check the terms in section 8 first.
- Store the JSON with the case. Reputation changes; `queried_at` is evidence.

Status meanings: `ok` answered with data; `not_listed` answered and has nothing;
`rate_limited`, `error`, and `skipped` mean **unknown**. Exit code 1 means no
source answered. GreyNoise and DShield cover IPv4 only.

## 3. Manual lookups

Use these to confirm a decisive fact or when the script cannot run:

```bash
curl -sSL https://rdap.org/ip/<ip> | jq '{name, handle, country, events}'   # registry, structured
whois <ip>                                                                  # registry, free text
whois -h whois.cymru.com " -v <ip>"                                         # origin ASN and prefix
curl -sS "https://stat.ripe.net/data/abuse-contact-finder/data.json?resource=<ip>" | jq .data.abuse_contacts
```

The registry record may be thin: RIPE and AFRINIC entries sometimes name only a
maintainer. Then use the network name, the origin ASN, and the abuse contact.
For Brazilian addresses the registro.br record names the organization and its
registration number.

Whois `country` is where the holder registered, not where the machine is. The
holder of a hosting block is the provider, not its customer; only the provider
can identify the customer, through the abuse contact or a legal request.

Search engines with history (Shodan, Censys, passive DNS, certificate
transparency) help answer "what else ran here at the time". Viewing them is
passive; asking them to scan or fetch the target on demand is not.

## 4. Reading the results

| Observation | Supports | Does not prove |
|---|---|---|
| Scans the whole internet (GreyNoise noise, DShield) | Opportunistic; you are one of many | That it failed against you |
| Listed nowhere | Nothing | That it is safe. Quiet plus successful is **more** suspicious |
| Spamhaus DROP, recent C2 listing | Hostile network; strong lead for **outbound** traffic | Who the operator is |
| Old C2 or blocklist entry | Past abuse | Current control; addresses get recycled |
| Tor exit, VPN, proxy | Someone hid their origin | Malice by itself |
| Cloud or hosting provider | Rented or hijacked server | That it is trustworthy, or that it is a customer of yours |
| Residential or mobile ISP | Real user, infected device, or residential proxy | Innocence |
| CGNAT or corporate egress | Many people behind one address | That one user did everything |
| Open RDP, SMB, or known CVEs on the source | A victim used as a relay | Actor's own machine |
| Registered days before the event | Purpose-built infrastructure | Malice by itself |

Rules:

- **Direction changes meaning.** Inbound from a bad address is common. One of your
  hosts connecting *out* to a bad address is a probable compromise.
- **Weigh sources.** Crowd reports count noise and can be poisoned. Prefer
  curated lists with a last-seen date near the event.
- **Do not double count.** Feeds copy each other. Three sites repeating one feed
  are one source.
- **An IP is a weak anchor.** In David Bianco's Pyramid of Pain, hashes, addresses,
  and domains are trivial for an adversary to change; tools and TTPs are costly.
  Use the address to find the behaviour, then hunt the behaviour.

## 5. Pivot to your own logs

Ask, in order: first and last seen, volume and rhythm, targets touched, success
versus failure, identities used, what the same identity did from other addresses,
and which other addresses share the user agent, payload, or timing.

```bash
# Web (combined format): status codes, then what succeeded
awk -v ip="<ip>" '$1==ip {print $9}' access.log | sort | uniq -c | sort -rn
awk -v ip="<ip>" '$1==ip && $9 ~ /^2/ {print $4, $6, $7}' access.log | head -50

# SSH: failures followed by a success, from any address
journalctl -u ssh -u sshd --utc --since "<start>" --until "<end>" | grep -E 'Accepted|Failed|Invalid user'

# CloudTrail files: which calls by this address were allowed or denied
jq -r --arg ip "<ip>" '.Records[] | select(.sourceIPAddress==$ip)
  | [.eventTime, .userIdentity.arn, .eventSource, .eventName, (.errorCode // "OK")] | @tsv' *.json

# Kubernetes audit log (JSON lines)
jq -r --arg ip "<ip>" 'select((.sourceIPs // []) | index($ip))
  | [.requestReceivedTimestamp, .user.username, .verb, .objectRef.resource, .responseStatus.code] | @tsv' audit.log
```

A 200 on an exploit URL is not proof of success: many applications return 200
for errors. Compare response size with a normal request, then look for effects
(new file, child process, outbound connection).

## 6. Domains, URLs, and hashes

- **Domain:** `curl -sSL https://rdap.org/domain/<domain>` for registrar and
  creation date. Look for recent registration, look-alike names, and shared name
  servers or certificates. Resolving it queries the owner's DNS; prefer passive DNS.
- **URL:** defang in notes (`hxxps://example[.]com`). Never open it. Public
  sandboxes publish submissions, and the URL may hold a victim's token.
- **Hash:** compute SHA-256 locally and search by hash. A miss means nobody shared
  that file, not that it is clean. Uploading a sample publishes it and can alert
  the actor; it needs authority.
- **Email:** read `Received` headers from your own server outward; anything below
  your boundary can be forged. Check SPF, DKIM, and DMARC results.

## 7. Blocking

- Revoke access first; the actor can change address in seconds.
- Do not block cloud, CDN, or CGNAT ranges broadly. Prefer the exact address, a
  rate limit, or a behavioural WAF rule.
- Give each block an owner, reason, case ID, and expiry.
- Blocking tells the actor they were seen. In a targeted case, finish scoping
  and cut every foothold together.
- An abuse report is an external message: get approval, send UTC timestamps and
  minimal log lines, and remove internal and client data.

## 8. Sources and terms

Reviewed 2026-12-23. Limits and terms change; read the provider's page before
adding one to a workflow, especially for work done for clients.

| Source | Key | Discloses the address | Terms noted at review |
|---|---|---|---|
| Regional registries (RDAP, located through IANA), RIPEstat | No | Yes | Public registry and routing data |
| Tor exit list, Feodo Tracker, Spamhaus DROP, cloud ranges | No | No (bulk) | Feodo is CC0; DROP is free under its terms |
| [Shodan InternetDB](https://blog.shodan.io/introducing-the-internetdb-api/) | No | Yes | Usable inside a company, not to build a paid product; refreshed weekly |
| [DShield / SANS ISC](https://isc.sans.edu/api/) | No | Yes | Protecting your own company is allowed; reselling is not |
| [GreyNoise Community](https://docs.greynoise.io/docs/using-the-greynoise-community-api) | Optional | Yes | Very small quota, a few lookups a day without a key |
| [AbuseIPDB](https://docs.abuseipdb.com/) | Yes | Yes | Free plan forbids commercial use |
| [VirusTotal public API](https://docs.virustotal.com/reference/public-vs-premium-api) | Yes | Yes | Forbids commercial products and business workflows that contribute no files |

DShield asks API users to put contact details in the user agent. The script sends
a generic name instead, so nothing identifies you; expect stricter throttling.

Background: [CTID, Summiting the Pyramid](https://center-for-threat-informed-defense.github.io/summiting-the-pyramid/overview/),
[FIRST TLP 2.0](https://www.first.org/tlp/).
