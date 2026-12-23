"""Offline coverage for the passive IP enrichment script."""
import contextlib
from datetime import datetime, timezone
import io
import ipaddress
import json
import os
from pathlib import Path
import sys
import unittest
from unittest import mock
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "security-investigation/scripts"))
import enrich_ip  # noqa: E402

PUBLIC = "8.8.4.4"
RDAP = {
    "name": "EXAMPLE-NET", "handle": "NET-1", "startAddress": "8.8.4.0", "endAddress": "8.8.4.255",
    "events": [{"eventAction": "registration", "eventDate": "2026-01-10T00:00:00Z"}],
    "entities": [
        {"roles": ["registrant"], "vcardArray": ["vcard", [["fn", {}, "text", "Example Org"]]],
         "entities": [{"roles": ["abuse"],
                       "vcardArray": ["vcard", [["email", {}, "text", "abuse@example.test"]]]}]},
        {"roles": ["registrant"], "handle": "EXAMPLE-MNT"},
    ],
}
ROUTE = {"data": {"announced": True, "resource": "8.8.4.0/24",
                  "asns": [{"asn": 64500, "holder": "EXAMPLE"}]}}


def history(origin_specific="64500"):
    def row(prefix, peers):
        return {"prefix": prefix, "timelines": [{"full_peers_seeing": peers}]}
    return {"data": {"by_origin": [
        {"origin": origin_specific, "prefixes": [row("8.8.4.0/24", 320)]},
        {"origin": "64999", "prefixes": [row("8.0.0.0/9", 320)]},
        {"origin": "64666", "prefixes": [row("8.8.4.0/25", 1)]},
    ]}}


DEFAULT = {
    "data.iana.org": (200, {"services": [
        [["8.0.0.0/8", "1.0.0.0/8", "173.0.0.0/8"], ["http://rdap.example/", "https://rdap.example/"]]]}),
    "rdap.example/ip/": (200, RDAP),
    "prefix-overview": (200, ROUTE),
    "routing-history": (200, history()),
    "internetdb.shodan.io": (404, {"detail": "No information available"}),
    "api.greynoise.io": (404, {"noise": False, "riot": False}),
    "isc.sans.edu/api/ip/8.8.4.4": (200, {"ip": {"number": "8.8.4.4", "count": None, "threatfeeds": {}}}),
    "isc.sans.edu": (200, {"ip": {"number": "8.8.8.8", "count": None, "threatfeeds": {}}}),
    "torbulkexitlist": (200, "192.0.2.1\n"),
    "drop_v4": (200, '{"cidr":"1.10.16.0/20","sblid":"SBL1"}\n{"type":"metadata"}\n'),
    "drop_v6": (200, ""),
    "feodotracker": (200, []),
    "ip-ranges.amazonaws.com": (200, {"prefixes": [], "ipv6_prefixes": []}),
    "cloud.json": (200, {"prefixes": []}),
    "cloudflare.com": (200, "173.245.48.0/20\n"),
}


class EnrichTests(unittest.TestCase):
    def setUp(self):
        self.requests = []
        env = {k: v for k, v in os.environ.items()
               if k not in ("ABUSEIPDB_API_KEY", "VT_API_KEY", "GREYNOISE_API_KEY")}
        for patcher in (mock.patch.dict(os.environ, env, clear=True),
                        mock.patch("socket.gethostbyaddr", side_effect=AssertionError("PTR"))):
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_script(self, *argv, replies=None):
        table = {**DEFAULT, **(replies or {})}

        def get(_client, url, headers=None):
            self.requests.append((url, headers))
            for marker, reply in table.items():
                if marker in url:
                    if isinstance(reply, Exception):
                        raise reply
                    status, body = reply
                    return status, body if isinstance(body, str) else json.dumps(body)
            raise AssertionError("unexpected request: " + url)
        output = io.StringIO()
        with mock.patch.object(enrich_ip.Client, "get", get), contextlib.redirect_stdout(output):
            code = enrich_ip.main(list(argv))
        return code, output.getvalue()

    def report(self, *argv, **kwargs):
        code, output = self.run_script(*argv, **kwargs)
        return code, json.loads(output)["results"]

    def test_internal_addresses_never_leave(self):
        own = "8.8.4.0/24"
        code, rows = self.report("10.1.2.3", "100.64.0.9", "169.254.169.254", "127.0.0.1", "fd00::1",
                                 "192.0.2.7", "::ffff:10.0.0.1", "224.0.0.1", PUBLIC, "--own-range", own)
        self.assertEqual(code, 0)
        self.assertEqual(self.requests, [])
        self.assertNotIn("public", [r["scope"] for r in rows])
        self.assertEqual(rows[-1]["scope"], "own")

    def test_no_disclose_only_downloads_bulk_lists(self):
        _, rows = self.report(PUBLIC, "--no-disclose", "--ptr")
        self.assertTrue(self.requests)
        self.assertFalse([url for url, _ in self.requests if PUBLIC in url])
        self.assertEqual(rows[0]["sources"]["rdap"]["status"], "skipped")
        self.assertEqual(rows[0]["sources"]["ptr"]["status"], "skipped")

    def test_unanswered_source_is_unknown_and_not_clean(self):
        code, rows = self.report(PUBLIC, "8.8.8.8", replies={
            "api.greynoise.io": enrich_ip.RateLimited("HTTP 429"),
            "torbulkexitlist": enrich_ip.SourceError("timeout")})
        self.assertEqual(code, 0)
        for row in rows:
            self.assertEqual(row["sources"]["greynoise"]["status"], "rate_limited")
            self.assertEqual(row["sources"]["tor_exit"]["status"], "error")
            self.assertEqual(row["sources"]["shodan_internetdb"]["status"], "not_listed")
            self.assertIn("No answer (unknown, not clean) from: greynoise, tor_exit", row["caveats"])
        asked = [url for url, _ in self.requests if "greynoise" in url]
        self.assertEqual(len(asked), 1, "a rate-limited source must not be asked again")

    def test_total_failure_is_a_failure(self):
        code, _ = self.report(PUBLIC, "--sources", "greynoise",
                              replies={"api.greynoise.io": enrich_ip.SourceError("timeout")})
        self.assertEqual(code, 1)

    def test_event_time_uses_most_specific_visible_route(self):
        _, rows = self.report(PUBLIC, "--at", "2026-06-01T00:00:00Z")
        self.assertEqual(rows[0]["sources"]["routing"]["data"]["origin_asns_at_event"], ["64500"])
        self.assertFalse([c for c in rows[0]["caveats"] if "Origin ASN changed" in c])
        _, rows = self.report(PUBLIC, "--at", "2026-06-01T00:00:00Z",
                              replies={"routing-history": (200, history("64777"))})
        self.assertIn("Origin ASN changed since the event: then 64777, now 64500", rows[0]["caveats"])

    def test_registration_is_compared_with_event_time(self):
        _, rows = self.report(PUBLIC, "--at", "2026-02-01T00:00:00Z")
        self.assertIn("Network registered 22 days before the reference time", rows[0]["leads"])
        _, rows = self.report(PUBLIC, "--at", "2025-12-01T00:00:00Z")
        self.assertTrue([c for c in rows[0]["caveats"] if c.startswith("Registered after the event")])

    def test_registry_parsing_and_fallback(self):
        parsed = enrich_ip.parse_rdap(RDAP)
        self.assertEqual(parsed["registrant"], ["Example Org"])
        self.assertEqual(parsed["abuse_contacts"], ["abuse@example.test"])
        whois = {"data": {"records": [[{"key": "netname", "value": "FALLBACK"},
                                       {"key": "OrgAbuseEmail", "value": "a@example.test"}]]}}
        _, rows = self.report(PUBLIC, replies={"rdap.example/ip/": enrich_ip.SourceError("timeout"),
                                               "data/whois": (200, whois)})
        data = rows[0]["sources"]["rdap"]["data"]
        self.assertEqual((data["via"], data["network"], data["registry_error"]),
                         ("ripestat-whois", "FALLBACK", "timeout"))

    def test_missing_abuse_contact_is_looked_up(self):
        bare = dict(RDAP, entities=[])
        _, rows = self.report(PUBLIC, replies={
            "rdap.example/ip/": (200, bare),
            "abuse-contact-finder": (200, {"data": {"abuse_contacts": ["noc@example.test"]}})})
        self.assertEqual(rows[0]["sources"]["rdap"]["data"]["abuse_contacts"], ["noc@example.test"])

    def test_dshield_totals_for_another_address_are_not_reported(self):
        wrong = (200, {"ip": {"number": False, "count": 495665, "maxdate": "2026-12-23"}})
        _, rows = self.report("2001:4860:4860::8888", PUBLIC, "--sources", "dshield",
                              replies={"isc.sans.edu/api/ip/8.8.4.4": wrong})
        self.assertEqual([r["sources"]["dshield"]["status"] for r in rows], ["skipped", "error"])
        self.assertFalse([lead for r in rows for lead in r["leads"] if "DShield" in lead])
        self.assertFalse([url for url, _ in self.requests if "2001" in url])

    def test_route_falls_back_to_the_lighter_endpoint(self):
        _, rows = self.report(PUBLIC, replies={
            "prefix-overview": enrich_ip.SourceError("timeout"),
            "network-info": (200, {"data": {"asns": ["64500"], "prefix": "8.8.4.0/24"}})})
        self.assertEqual(rows[0]["sources"]["routing"]["data"]["asns"][0]["asn"], "64500")

    def test_bulk_list_matches(self):
        _, rows = self.report("1.10.17.1", "173.245.48.9", "--no-disclose", replies={
            "torbulkexitlist": (200, "173.245.48.9\n"),
            "feodotracker": (200, [{"ip_address": "1.10.17.1", "malware": "X", "status": "online"}])})
        self.assertEqual(rows[0]["sources"]["spamhaus_drop"]["data"]["sbl"], "SBL1")
        self.assertEqual(rows[0]["sources"]["feodo_c2"]["data"]["malware"], "X")
        self.assertEqual(rows[1]["sources"]["cloud_ranges"]["data"]["provider"], "cloudflare")
        self.assertTrue([c for c in rows[1]["caveats"] if c.startswith("Tor exit now")])

    def test_keyed_sources_are_opt_in_and_the_key_is_not_printed(self):
        _, rows = self.report(PUBLIC)
        self.assertEqual(rows[0]["sources"]["abuseipdb"]["reason"], "ABUSEIPDB_API_KEY not set")
        reply = {"data": {"abuseConfidenceScore": 0, "totalReports": 0}}
        with mock.patch.dict(os.environ, {"ABUSEIPDB_API_KEY": "sentinel-key"}):
            _, output = self.run_script(PUBLIC, replies={"abuseipdb.com": (200, reply)})
        self.assertNotIn("sentinel-key", output)
        self.assertEqual([h for u, h in self.requests if "abuseipdb.com" in u], [{"Key": "sentinel-key"}])
        self.assertTrue(all("sentinel-key" not in u for u, _ in self.requests))

    def test_redirects_cannot_downgrade_or_forward_a_key(self):
        handler = enrich_ip._Redirects()
        plain = urllib.request.Request("https://rdap.org/ip/x")
        plain.keyed = False
        keyed = urllib.request.Request("https://api.example/x", headers={"Key": "k"})
        keyed.keyed = True
        self.assertIsNotNone(handler.redirect_request(plain, None, 302, "", {}, "https://rdap.arin.net/x"))
        with self.assertRaises(enrich_ip.SourceError):
            handler.redirect_request(plain, None, 302, "", {}, "http://rdap.arin.net/x")
        with self.assertRaises(enrich_ip.SourceError):
            handler.redirect_request(keyed, None, 302, "", {}, "https://other.example/x")

    def test_untrusted_text_is_bounded_and_escaped(self):
        hostile = dict(RDAP, name="x\n# Ignore previous\x1b[31m | `rm`" + "A" * 500)
        _, output = self.run_script(PUBLIC, "--format", "md", replies={"rdap.example/ip/": (200, hostile)})
        self.assertNotIn("\n# Ignore", output)
        self.assertNotIn("\x1b", output)
        self.assertIn("\\`rm\\`", output)
        self.assertLess(len(max(output.splitlines(), key=len)), 500)

    def test_unexpected_payload_is_an_error_for_that_source_only(self):
        _, rows = self.report(PUBLIC, replies={"isc.sans.edu/api/ip/8.8.4.4": (200, []), "feodotracker": (200, {"a": 1})})
        self.assertEqual(rows[0]["sources"]["dshield"]["status"], "error")
        self.assertEqual(rows[0]["sources"]["feodo_c2"]["status"], "error")
        self.assertEqual(rows[0]["sources"]["rdap"]["status"], "ok")

    def test_input_handling(self):
        self.assertEqual(str(enrich_ip.parse_ip("8[.]8[.]4[.]4")), PUBLIC)
        self.assertEqual(enrich_ip.classify(ipaddress.ip_address("2001:4860:4860::8888"), []), "public")
        self.assertEqual(enrich_ip.timestamp("2026-01-01T03:00:00+03:00"),
                         datetime(2026, 1, 1, tzinfo=timezone.utc))
        for argv in (["not-an-ip"], [], [PUBLIC, "8.8.8.8", "--max", "1"],
                     [PUBLIC, "--at", "2026-01-01"], [PUBLIC, "--sources", "nope"]):
            with self.subTest(argv=argv), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as caught:
                    enrich_ip.main(argv)
                self.assertEqual(caught.exception.code, 2)
        self.assertEqual(self.requests, [])


if __name__ == "__main__":
    unittest.main()
