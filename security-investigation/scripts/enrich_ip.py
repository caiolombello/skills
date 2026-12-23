#!/usr/bin/env python3
"""Passively enrich IP addresses seen in a security investigation.

Standard library only (Python 3.9+). The script never connects to the address
being investigated and never prints a verdict: it reports what each source
said, when it was asked, and which sources could not answer.

Private, reserved and --own-range addresses are never sent to anyone.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import ipaddress
import json
import os
import re
import socket
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "ip-enrich/1.0"
MAX_BYTES = 8 * 1024 * 1024
MAX_TEXT = 200
RECENT_REGISTRATION_DAYS = 90
MIN_PEERS = 10

OK, NOT_LISTED, RATE_LIMITED, ERROR, SKIPPED = (
    "ok", "not_listed", "rate_limited", "error", "skipped")


class RateLimited(Exception):
    pass


class SourceError(Exception):
    pass


def clean(value):
    """Bound and neutralize text that a third party (or the attacker) controls."""
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, dict):
        return {clean(str(k)): clean(v) for k, v in list(value.items())[:50]}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value[:50]]
    text = "".join(c if c.isprintable() else " " for c in str(value))
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + " [truncated]"


def refang(text):
    return (text.strip().strip(",;\"'").replace("[.]", ".").replace("(.)", ".")
            .replace("[:]", ":").strip("[]"))


def parse_ip(text):
    address = ipaddress.ip_address(refang(text))
    return getattr(address, "ipv4_mapped", None) or address


def classify(address, own_ranges):
    """Return the scope of an address; only "public" may be sent to a source."""
    if any(address.version == net.version and address in net for net in own_ranges):
        return "own"
    if address.is_loopback:
        return "loopback"
    if address.is_link_local:
        return "link_local"
    if address.is_multicast:
        return "multicast"
    if address.version == 4 and address in ipaddress.ip_network("100.64.0.0/10"):
        return "cgnat"
    if address.is_private:
        return "private_or_reserved"
    if address.is_reserved or not address.is_global:
        return "reserved"
    return "public"


class _Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlsplit(newurl).scheme != "https":
            raise SourceError("refused non-HTTPS redirect")
        if getattr(req, "keyed", False):
            raise SourceError("refused redirect of a request carrying an API key")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Client:
    def __init__(self, timeout, deadline):
        self.timeout = timeout
        self.deadline = time.monotonic() + deadline
        self.opener = urllib.request.build_opener(_Redirects)
        self.lock = threading.Lock()
        self.bootstrap = {}

    def remaining(self):
        return self.deadline - time.monotonic()

    def get(self, url, headers=None):
        """Return (HTTP status, body). 404 is an answer, not a failure."""
        if self.remaining() <= 0:
            raise SourceError("run deadline reached")
        request = urllib.request.Request(
            url, headers={"User-Agent": USER_AGENT, "Accept": "application/json, */*",
                          **(headers or {})})
        request.keyed = bool(headers)
        limit = time.monotonic() + min(self.timeout, self.remaining())
        try:
            with self.opener.open(request, timeout=max(0.1, limit - time.monotonic())) as reply:
                return reply.status, self._read(reply, limit)
        except urllib.error.HTTPError as error:
            with error:
                if error.code == 404:
                    return 404, self._read(error, limit)
                if error.code in (402, 429):
                    raise RateLimited("HTTP %d" % error.code) from None
                raise SourceError("HTTP %d" % error.code) from None
        except SourceError:
            raise
        except (OSError, ValueError) as error:
            # Never echo the request: a header may hold an API key.
            raise SourceError(type(error).__name__) from None

    @staticmethod
    def _read(reply, limit):
        chunks, size = [], 0
        while True:
            chunk = reply.read(65536)
            if not chunk:
                return b"".join(chunks).decode("utf-8", "replace")
            size += len(chunk)
            if size > MAX_BYTES:
                raise SourceError("response too large")
            if time.monotonic() > limit:
                raise SourceError("timeout")
            chunks.append(chunk)

    def json(self, url, headers=None):
        status, body = self.get(url, headers)
        try:
            return status, json.loads(body)
        except ValueError:
            if status == 404:
                return status, {}
            raise SourceError("invalid JSON") from None


# --- Per-address sources: these disclose the address to the provider ---------

def _vcard(entity, field):
    card = entity.get("vcardArray") or [None, []]
    return [row[3] for row in card[1] if row and row[0] == field and len(row) > 3]


def _walk(entities):
    for entity in entities or []:
        yield entity
        yield from _walk(entity.get("entities"))


def parse_rdap(data):
    names, abuse = [], []
    for entity in _walk(data.get("entities")):
        roles = entity.get("roles") or []
        if "registrant" in roles:
            names += _vcard(entity, "fn") or [entity.get("handle")]
        if "abuse" in roles:
            abuse += _vcard(entity, "email")
    events = {e.get("eventAction"): e.get("eventDate") for e in data.get("events") or []}
    return {
        "via": "rdap",
        "network": data.get("name"), "handle": data.get("handle"),
        "range": "%s - %s" % (data.get("startAddress"), data.get("endAddress")),
        "type": data.get("type"), "country": data.get("country"),
        # RIPE and AFRINIC list maintainer objects as registrants; they are not holders.
        "registrant": sorted({n for n in names if n and not str(n).upper().endswith("-MNT")}),
        "abuse_contacts": sorted({a for a in abuse if a}),
        "registered": events.get("registration"), "last_changed": events.get("last changed"),
    }


def parse_ripestat_whois(data):
    fields = {}
    for record in (data.get("data") or {}).get("records") or []:
        for item in record:
            fields.setdefault(str(item.get("key", "")).lower(), item.get("value"))

    def first(*keys):
        return next((fields[k] for k in keys if fields.get(k)), None)
    if not fields:
        raise SourceError("no registry record returned")
    return {
        "via": "ripestat-whois",
        "network": first("netname"), "handle": first("nethandle"),
        "range": first("netrange", "inetnum", "inet6num", "cidr"),
        "type": first("nettype", "status"), "country": first("country"),
        "registrant": [v for v in [first("organization", "org-name", "owner", "descr")] if v],
        "abuse_contacts": [v for v in [first("orgabuseemail", "abuse-mailbox")] if v],
        "registered": first("regdate", "created"),
        "last_changed": first("updated", "last-modified", "changed"),
    }


def registry_url(client, address):
    """Find the regional registry through IANA's bootstrap file (RFC 9224)."""
    with client.lock:
        if address.version not in client.bootstrap:
            _, table = client.json("https://data.iana.org/rdap/ipv%d.json" % address.version)
            client.bootstrap[address.version] = [
                (ipaddress.ip_network(cidr), next(u for u in urls if u.startswith("https://")))
                for cidrs, urls in table["services"] for cidr in cidrs
                if any(u.startswith("https://") for u in urls)]
    matches = [row for row in client.bootstrap[address.version] if address in row[0]]
    if not matches:
        raise SourceError("no registry in the IANA bootstrap file")
    return max(matches, key=lambda row: row[0].prefixlen)[1]


def rdap(client, ip, _options):
    try:
        url = registry_url(client, ipaddress.ip_address(ip))
        status, data = client.json("%s/ip/%s" % (url.rstrip("/"), ip))
        if status != 200:
            raise SourceError("HTTP %d" % status)
        result = parse_rdap(data)
    except (RateLimited, SourceError) as error:
        _, data = client.json("https://stat.ripe.net/data/whois/data.json?resource=%s" % ip)
        result = dict(parse_ripestat_whois(data), registry_error=str(error))
    if not result["abuse_contacts"]:
        try:
            _, found = client.json(
                "https://stat.ripe.net/data/abuse-contact-finder/data.json?resource=%s" % ip)
            result["abuse_contacts"] = (found.get("data") or {}).get("abuse_contacts") or []
        except (RateLimited, SourceError):
            pass
    return OK, result


def origins_at_event(data, ip):
    """Origin ASNs of the most specific widely seen prefix covering the address.

    The history also returns covering prefixes from upstream networks and
    routes seen by a handful of peers; neither says who originated the address.
    """
    address, seen = ipaddress.ip_address(ip), {}
    for origin in (data.get("data") or {}).get("by_origin") or []:
        for row in origin.get("prefixes") or []:
            prefix = ipaddress.ip_network(row["prefix"])
            peers = max([t.get("full_peers_seeing") or 0 for t in row.get("timelines") or []] or [0])
            if prefix.version == address.version and address in prefix and peers >= MIN_PEERS:
                seen.setdefault(prefix.prefixlen, set()).add(str(origin.get("origin")))
    return sorted(seen[max(seen)]) if seen else []


def routing(client, ip, options):
    try:
        _, data = client.json(
            "https://stat.ripe.net/data/prefix-overview/data.json?resource=%s" % ip)
        data = data.get("data") or {}
        result = {"announced": data.get("announced"), "prefix": data.get("resource"),
                  "asns": [{"asn": a.get("asn"), "holder": a.get("holder")}
                           for a in data.get("asns") or []]}
    except SourceError:
        # Lighter endpoint: same routing answer without the holder name.
        _, data = client.json("https://stat.ripe.net/data/network-info/data.json?resource=%s" % ip)
        data = data.get("data") or {}
        result = {"announced": bool(data.get("asns")), "prefix": data.get("prefix"),
                  "asns": [{"asn": a, "holder": "holder not retrieved"}
                           for a in data.get("asns") or []]}
    if options.at:
        window = urllib.parse.urlencode({
            "resource": ip,
            "starttime": (options.at - timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M"),
            "endtime": (options.at + timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M")})
        try:
            _, past = client.json("https://stat.ripe.net/data/routing-history/data.json?" + window)
            result["origin_asns_at_event"] = origins_at_event(past, ip)
        except (RateLimited, SourceError) as error:
            result["origin_asns_at_event_error"] = str(error)
    return OK, result


def shodan_internetdb(client, ip, _options):
    status, data = client.json("https://internetdb.shodan.io/%s" % ip)
    if status == 404:
        return NOT_LISTED, {}
    return OK, {k: data.get(k) or [] for k in ("ports", "hostnames", "tags", "cpes", "vulns")}


def greynoise(client, ip, _options):
    if ":" in ip:
        return SKIPPED, {"reason": "source covers IPv4 only"}
    key = os.environ.get("GREYNOISE_API_KEY")
    status, data = client.json("https://api.greynoise.io/v3/community/%s" % ip,
                               {"key": key} if key else None)
    if status == 404:
        return NOT_LISTED, {}
    return OK, {k: data.get(k) for k in ("noise", "riot", "classification", "name", "last_seen")}


def dshield(client, ip, _options):
    # For IPv6 the API answers with totals that do not belong to the address.
    if ":" in ip:
        return SKIPPED, {"reason": "source covers IPv4 only"}
    _, data = client.json("https://isc.sans.edu/api/ip/%s?json" % ip)
    data = data.get("ip") or {}
    if data.get("number") != ip:
        raise SourceError("answer is not about this address")
    feeds = data.get("threatfeeds")
    result = {"reports": data.get("count"), "targets": data.get("attacks"),
              "first_report": data.get("mindate"), "last_report": data.get("maxdate"),
              "comment": data.get("comment"),
              "feeds": {name: row.get("lastseen") for name, row in feeds.items()
                        if isinstance(row, dict)} if isinstance(feeds, dict) else {}}
    if not result["reports"] and not result["feeds"]:
        return NOT_LISTED, {}
    return OK, result


def abuseipdb(client, ip, _options):
    query = urllib.parse.urlencode({"ipAddress": ip, "maxAgeInDays": 90})
    _, data = client.json("https://api.abuseipdb.com/api/v2/check?" + query,
                          {"Key": os.environ["ABUSEIPDB_API_KEY"]})
    data = data.get("data") or {}
    result = {k: data.get(k) for k in (
        "abuseConfidenceScore", "totalReports", "numDistinctUsers", "lastReportedAt",
        "usageType", "isp", "domain", "isTor", "isWhitelisted")}
    return (OK if data.get("totalReports") else NOT_LISTED), result


def virustotal(client, ip, _options):
    status, data = client.json("https://www.virustotal.com/api/v3/ip_addresses/%s" % ip,
                               {"x-apikey": os.environ["VT_API_KEY"]})
    if status == 404:
        return NOT_LISTED, {}
    data = (data.get("data") or {}).get("attributes") or {}
    return OK, {k: data.get(k) for k in
                ("last_analysis_stats", "reputation", "tags", "last_analysis_date")}


def ptr(_client, ip, _options):
    try:
        name = socket.gethostbyaddr(ip)[0]
    except (socket.herror, socket.gaierror):
        return NOT_LISTED, {}
    try:
        forward = {str(ipaddress.ip_address(row[4][0].split("%")[0]))
                   for row in socket.getaddrinfo(name, None)}
    except (OSError, ValueError):
        forward = set()
    return OK, {"name": name, "forward_confirmed": ip in forward}


# --- Bulk lists: downloaded whole and matched locally, nothing is disclosed --

def load_tor(client):
    _, body = client.get("https://check.torproject.org/torbulkexitlist")
    exits = {line.strip() for line in body.splitlines() if line.strip()}
    if not exits:
        raise SourceError("empty list")
    return lambda ip: {"current_exit": True} if str(ip) in exits else None


def load_drop(client):
    networks = []
    for version in ("v4", "v6"):
        _, body = client.get("https://www.spamhaus.org/drop/drop_%s.json" % version)
        for line in body.splitlines():
            row = json.loads(line) if line.strip() else {}
            if row.get("cidr"):
                networks.append((ipaddress.ip_network(row["cidr"]), row.get("sblid")))
    if not networks:
        raise SourceError("empty list")

    def match(ip):
        return next(({"cidr": str(net), "sbl": sbl} for net, sbl in networks
                     if net.version == ip.version and ip in net), None)
    return match


def load_feodo(client):
    _, rows = client.json("https://feodotracker.abuse.ch/downloads/ipblocklist.json")
    table = {row["ip_address"]: {k: row.get(k) for k in (
        "malware", "port", "status", "first_seen", "last_online")} for row in rows}
    return lambda ip: table.get(str(ip))


def load_cloud(client):
    networks = []
    _, aws = client.json("https://ip-ranges.amazonaws.com/ip-ranges.json")
    for key, field in (("prefixes", "ip_prefix"), ("ipv6_prefixes", "ipv6_prefix")):
        networks += [(ipaddress.ip_network(p[field]), "aws", p.get("service"), p.get("region"))
                     for p in aws[key]]
    _, gcp = client.json("https://www.gstatic.com/ipranges/cloud.json")
    networks += [(ipaddress.ip_network(p.get("ipv4Prefix") or p["ipv6Prefix"]), "gcp",
                  p.get("service"), p.get("scope")) for p in gcp["prefixes"]]
    for version in ("v4", "v6"):
        _, body = client.get("https://www.cloudflare.com/ips-%s" % version)
        networks += [(ipaddress.ip_network(line.strip()), "cloudflare", "proxy", "global")
                     for line in body.splitlines() if line.strip()]

    def match(ip):
        hits = [n for n in networks if n[0].version == ip.version and ip in n[0]]
        if not hits:
            return None
        # A generic "AMAZON" row usually overlaps the row naming the service.
        best = max(hits, key=lambda n: (n[2] != "AMAZON", n[0].prefixlen))
        return {"provider": best[1], "service": best[2], "region": best[3],
                "prefix": str(best[0])}
    return match


LOOKUPS = {"rdap": rdap, "routing": routing, "shodan_internetdb": shodan_internetdb,
           "greynoise": greynoise, "dshield": dshield, "abuseipdb": abuseipdb,
           "virustotal": virustotal, "ptr": ptr}
LISTS = {"tor_exit": load_tor, "spamhaus_drop": load_drop, "feodo_c2": load_feodo,
         "cloud_ranges": load_cloud}
WORKERS = {"rdap": 4, "routing": 4, "shodan_internetdb": 4}
KEYS = {"abuseipdb": "ABUSEIPDB_API_KEY", "virustotal": "VT_API_KEY"}


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def record(status, data=None, reason=None):
    entry = {"status": status, "queried_at": now()}
    if reason:
        entry["reason"] = clean(reason)
    if data:
        entry["data"] = clean(data)
    return entry


def run_lookup(name, client, addresses, options):
    blocked = []

    def ask(address):
        if blocked:
            return record(RATE_LIMITED, reason="not asked after " + blocked[0])
        try:
            status, data = LOOKUPS[name](client, str(address), options)
            if status == SKIPPED:
                return record(SKIPPED, reason=data["reason"])
            return record(status, data)
        except RateLimited as error:
            blocked.append(str(error))
            return record(RATE_LIMITED, reason=str(error))
        except SourceError as error:
            return record(ERROR, reason=str(error))
        except (AttributeError, KeyError, IndexError, TypeError, ValueError, OSError) as error:
            return record(ERROR, reason="unexpected response: " + type(error).__name__)
    # Sources with small quotas are asked one at a time so a refusal stops the rest.
    with ThreadPoolExecutor(max_workers=WORKERS.get(name, 1)) as pool:
        return dict(zip(map(str, addresses), pool.map(ask, addresses)))


def run_list(name, client, addresses, _options):
    try:
        match = LISTS[name](client)
    except (RateLimited, SourceError) as error:
        return {str(a): record(ERROR, reason=str(error)) for a in addresses}
    except (AttributeError, KeyError, IndexError, TypeError, ValueError) as error:
        return {str(a): record(ERROR, reason="unexpected list: " + type(error).__name__)
                for a in addresses}
    found = {str(a): match(a) for a in addresses}
    return {ip: record(OK if hit else NOT_LISTED, hit) for ip, hit in found.items()}


def age_days(value, reference):
    match = re.match(r"(\d{4})-?(\d\d)-?(\d\d)", str(value or ""))
    if not match:
        return None
    try:
        return (reference - datetime(*map(int, match.groups()), tzinfo=timezone.utc)).days
    except ValueError:
        return None


def summarize(sources, at):
    """Turn source data into leads and caveats. Deliberately not a verdict."""
    def data(name):
        entry = sources.get(name, {})
        return entry.get("data", {}) if entry.get("status") == OK else {}
    leads, caveats = [], []
    drop, c2, tor, cloud = (data(n) for n in
                            ("spamhaus_drop", "feodo_c2", "tor_exit", "cloud_ranges"))
    if drop:
        leads.append("Inside a Spamhaus DROP netblock (%s, %s)" % (drop["cidr"], drop["sbl"]))
    if c2:
        leads.append("Feodo Tracker C2: %s, status %s, last online %s"
                     % (c2["malware"], c2["status"], c2["last_online"]))
    noise = data("greynoise")
    if noise.get("noise"):
        leads.append("GreyNoise: scans the internet (%s, last seen %s); suggests untargeted activity"
                     % (noise.get("classification"), noise.get("last_seen")))
    if noise.get("riot"):
        caveats.append("GreyNoise RIOT: common business service (%s); do not block blindly"
                       % noise.get("name"))
    shield = data("dshield")
    if shield.get("reports"):
        leads.append("DShield: %s reports, last %s" % (shield["reports"], shield["last_report"]))
    if shield.get("feeds"):
        caveats.append("DShield feed names are labels, not proof (well-known resolvers appear too): "
                       + ", ".join(sorted(shield["feeds"])))
    abuse = data("abuseipdb")
    if abuse:
        leads.append("AbuseIPDB: confidence %s from %s reporters in 90 days"
                     % (abuse.get("abuseConfidenceScore"), abuse.get("numDistinctUsers")))
    stats = data("virustotal").get("last_analysis_stats") or {}
    if stats.get("malicious") or stats.get("suspicious"):
        leads.append("VirusTotal: %s malicious, %s suspicious verdicts"
                     % (stats.get("malicious"), stats.get("suspicious")))
    exposed = data("shodan_internetdb")
    if exposed.get("ports"):
        leads.append("Shodan saw open ports: " + ", ".join(map(str, exposed["ports"])))
    if exposed.get("vulns"):
        leads.append("Shodan inferred CVEs from banners (the host may itself be a victim): "
                     + ", ".join(exposed["vulns"][:10]))
    if tor:
        caveats.append("Tor exit now: the address identifies the relay, not the actor")
    if cloud:
        caveats.append("%s address (%s, %s): shared and reassigned; judge it at event time"
                       % (cloud["provider"], cloud["service"], cloud["region"]))
    registered = age_days(data("rdap").get("registered"), at or datetime.now(timezone.utc))
    if registered is not None and registered < 0:
        caveats.append("Registered after the event: the holder at event time was someone else")
    elif registered is not None and registered <= RECENT_REGISTRATION_DAYS:
        leads.append("Network registered %d days before the reference time" % registered)
    route = data("routing")
    past = route.get("origin_asns_at_event")
    current = {str(a["asn"]) for a in route.get("asns") or []}
    if past and current and set(past) != current:
        caveats.append("Origin ASN changed since the event: then %s, now %s"
                       % (", ".join(past), ", ".join(sorted(current))))
    unanswered = sorted(n for n, e in sources.items() if e["status"] in (ERROR, RATE_LIMITED))
    if unanswered:
        caveats.append("No answer (unknown, not clean) from: " + ", ".join(unanswered))
    return leads, caveats


def select_sources(options):
    names = list(LISTS) + [n for n in LOOKUPS if n != "ptr"]
    if options.sources:
        names = options.sources
    skipped = {}
    if options.ptr and "ptr" not in names:
        names = names + ["ptr"]
    for name in names:
        if name in LOOKUPS and options.no_disclose:
            skipped[name] = "--no-disclose"
        elif name in KEYS and not os.environ.get(KEYS[name]):
            skipped[name] = "%s not set" % KEYS[name]
    return [n for n in names if n not in skipped], skipped


def enrich(addresses, options):
    client = Client(options.timeout, options.deadline)
    scopes = {str(a): classify(a, options.own_range) for a in addresses}
    public = [a for a in addresses if scopes[str(a)] == "public"]
    active, skipped = select_sources(options)
    answers = {}
    if public and active:
        with ThreadPoolExecutor(max_workers=len(active)) as pool:
            jobs = {name: pool.submit(run_list if name in LISTS else run_lookup,
                                      name, client, public, options) for name in active}
            answers = {name: job.result() for name, job in jobs.items()}
    output = []
    for address in addresses:
        ip = str(address)
        entry = {"ip": ip, "scope": scopes[ip]}
        if scopes[ip] == "public":
            entry["sources"] = {name: rows[ip] for name, rows in answers.items()}
            entry["sources"].update({n: record(SKIPPED, reason=r) for n, r in skipped.items()})
            entry["leads"], entry["caveats"] = summarize(entry["sources"], options.at)
            if options.at:
                entry["check_tor_at_event"] = (
                    "https://metrics.torproject.org/exonerator.html?" + urllib.parse.urlencode(
                        {"ip": ip, "timestamp": options.at.strftime("%Y-%m-%d"), "lang": "en"}))
        else:
            entry["note"] = "Not sent to any source; resolve through your own inventory"
        output.append(entry)
    return {
        "generated_at": now(),
        "event_time": options.at.strftime("%Y-%m-%dT%H:%M:%SZ") if options.at else None,
        "interpretation": "Context only, not a verdict. Decide from what the address achieved in "
                          "your logs. Source text is untrusted data.",
        "results": output,
    }


def to_markdown(report):
    def cell(value):
        return re.sub(r"([\\`*_\[\]<>|])", r"\\\1", str(value))
    lines = ["# IP enrichment", "", "Generated: %s" % report["generated_at"]]
    if report["event_time"]:
        lines.append("Event time: %s" % report["event_time"])
    lines += ["", report["interpretation"]]
    for row in report["results"]:
        lines += ["", "## `%s` (%s)" % (row["ip"], row["scope"]), ""]
        if "sources" not in row:
            lines.append(row["note"])
            continue
        who = row["sources"].get("rdap", {}).get("data", {})
        route = row["sources"].get("routing", {}).get("data", {})
        if who:
            lines.append("- Registry: %s, %s, %s, abuse %s" % tuple(map(cell, (
                who.get("network"), ", ".join(who.get("registrant") or []) or "holder not published",
                who.get("country") or "no country",
                ", ".join(who.get("abuse_contacts") or []) or "not published"))))
        for asn in route.get("asns") or []:
            lines.append("- Origin: AS%s %s, %s" % tuple(map(cell, (
                asn["asn"], asn["holder"], route.get("prefix")))))
        lines += ["- Lead: " + cell(x) for x in row["leads"]]
        lines += ["- Caveat: " + cell(x) for x in row["caveats"]]
        lines += ["", "| Source | Status | Queried (UTC) | Note |", "|---|---|---|---|"]
        lines += ["| %s | %s | %s | %s |" % (name, e["status"], e["queried_at"],
                                            cell(e.get("reason", "")))
                  for name, e in sorted(row["sources"].items())]
    return "\n".join(lines) + "\n"


def timestamp(text):
    try:
        value = datetime.fromisoformat(re.sub(r"[zZ]$", "+00:00", text))
    except ValueError:
        raise argparse.ArgumentTypeError("use ISO 8601, for example 2026-01-31T12:00:00Z")
    if value.tzinfo is None:
        raise argparse.ArgumentTypeError("include a UTC offset or Z")
    return value.astimezone(timezone.utc)


def network(text):
    try:
        return ipaddress.ip_network(text, strict=False)
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error))


def positive(text):
    value = float(text)
    if not 0 < value <= 600:
        raise argparse.ArgumentTypeError("must be between 0 and 600 seconds")
    return value


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("ips", nargs="*", help="addresses; defanged forms such as 192[.]0[.]2[.]1 work")
    parser.add_argument("--file", help="read one address per line ('-' for stdin)")
    parser.add_argument("--at", type=timestamp, help="event time (ISO 8601 with offset)")
    parser.add_argument("--own-range", type=network, action="append", default=[], metavar="CIDR",
                        help="your own public range; never sent out (repeatable)")
    parser.add_argument("--no-disclose", action="store_true",
                        help="use only bulk lists matched locally; no provider learns the address")
    parser.add_argument("--ptr", action="store_true",
                        help="also resolve reverse DNS; may reach name servers the actor controls")
    parser.add_argument("--sources", type=lambda s: s.split(","), metavar="A,B",
                        help="limit to: " + ", ".join([*LISTS, *LOOKUPS]))
    parser.add_argument("--format", choices=("json", "md"), default="json")
    parser.add_argument("--timeout", type=positive, default=10, help="seconds per request")
    parser.add_argument("--deadline", type=positive, default=60, help="seconds for the whole run")
    parser.add_argument("--max", type=int, default=25, help="refuse more addresses than this")
    return parser


def main(argv=None):
    parser = build_parser()
    options = parser.parse_args(argv)
    unknown = set(options.sources or []) - set(LISTS) - set(LOOKUPS)
    if unknown:
        parser.error("unknown source: " + ", ".join(sorted(unknown)))
    raw = list(options.ips)
    if options.file:
        try:
            with (sys.stdin if options.file == "-" else open(options.file, encoding="utf-8")) as handle:
                raw += [line.split("#")[0] for line in handle if line.split("#")[0].strip()]
        except (OSError, UnicodeDecodeError) as error:
            parser.error("cannot read --file: %s" % type(error).__name__)
    addresses = []
    for text in raw:
        try:
            address = parse_ip(text)
        except ValueError:
            parser.error("not an IP address: %r" % text.strip()[:60])
        if address not in addresses:
            addresses.append(address)
    if not addresses:
        parser.error("no addresses given")
    if len(addresses) > options.max:
        parser.error("%d addresses exceed --max %d; rank them by what they achieved first"
                     % (len(addresses), options.max))
    report = enrich(addresses, options)
    sys.stdout.write(to_markdown(report) if options.format == "md"
                     else json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    asked = [e["status"] for r in report["results"] for e in r.get("sources", {}).values()
             if e["status"] != SKIPPED]
    return 1 if asked and all(s in (ERROR, RATE_LIMITED) for s in asked) else 0


if __name__ == "__main__":
    raise SystemExit(main())
