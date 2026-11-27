from datetime import datetime, timezone
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research_scout.cli import main
from research_scout.evidence import age_status, canonical, collect, excerpt, tokens
from research_scout.net import FetchError, fetch, public_addresses
from research_scout.report import render_html, render_markdown, write_report
from research_scout.sources import CHANNELS, html_article, parse_feed, parse_github
from research_scout.synthesis import synthesize, validate_output

NOW = datetime(2026, 11, 27, 13, tzinfo=timezone.utc)


def doc(**overrides):
    return {"title": "MCP tool transport release", "url": "https://example.com/release", "origin": "Test publisher",
            "published": "2026-11-26T10:00:00+00:00", "date_basis": "feed publication field",
            "prerelease": False, "needs_fetch": False,
            "text": "MCP tools now reconnect after a transport interruption. Test your client before upgrading.", **overrides}


def report(rows=None, **options):
    return collect("MCP tools", channels=["mcp-python"], as_of=NOW,
                   discover_fn=lambda _: [doc()] if rows is None else rows, **options)


class EvidenceTests(unittest.TestCase):
    def test_setup_line_does_not_outrank_release_change(self):
        text = '`pip install -U mcp`. Docs: https://example.com/\nMCP tools resolve references within the tool schema and reject an unresolved reference.'
        self.assertTrue(excerpt(text, 'MCP tool validation').startswith('MCP tools resolve'))
        self.assertIn('tool', tokens('Tools.'))

    def test_code_only_matches_do_not_outrank_explanation(self):
        text = 'To change it: `mcp.run(transport="http", tools=True)` in your application.\nMCP tools now reconnect after interruptions to the transport.'
        self.assertTrue(excerpt(text, 'MCP transport tools').startswith('MCP tools now'))

    def test_recent_source_retains_evidence_and_date_provenance(self):
        r = report()
        s = r["sources"][0]
        self.assertTrue(s["excerpt_match"])
        self.assertIn(s["excerpt"], doc()["text"])
        self.assertLessEqual(len(s["excerpt"].split()), 25)
        self.assertEqual(s["date_basis"], "feed publication field")
        self.assertEqual(s["freshness"], "in window")
        self.assertEqual(r["findings"], [])

    def test_old_future_and_undated_are_not_current(self):
        rows = [doc(published="2025-01-01"), doc(published=None), doc(published="2027-01-01")]
        r = report(rows)
        self.assertEqual(r["sources"], [])
        self.assertEqual(set(r["exclusions"]), {"outside time window", "undated", "future dated"})

    def test_opt_in_catch_up_and_undated_keep_labels(self):
        self.assertEqual(report([doc(published=None)], include_undated=True)["sources"][0]["freshness"], "undated")
        self.assertEqual(report([doc(published="2025-01-01")], catch_up=True)["sources"][0]["freshness"], "catch-up")
        self.assertEqual(report([doc(published="2027-01-01")], catch_up=True)["sources"], [])

    def test_boundary_inclusive_and_offset_normalized(self):
        self.assertEqual(age_status(doc(published="2026-11-13T08:00:00-05:00"), NOW, 14), "in window")
        self.assertTrue(age_status(doc(published="2026-11-13T07:59:59-05:00"), NOW, 14).startswith("exclude:"))

    def test_dedupe_tracking_urls_and_identical_content(self):
        rows = [doc(), doc(url="https://example.com/release?utm_source=mail#top"), doc(url="https://mirror.example.com/release")]
        self.assertEqual(len(report(rows)["sources"]), 1)

    def test_functional_queries_are_preserved(self):
        self.assertNotEqual(canonical("https://example.com/?version=1"), canonical("https://example.com/?version=2"))

    def test_similar_titles_are_not_assumed_duplicate(self):
        rows = [doc(), doc(url="https://example.com/2", text="MCP tool registration validates the schema before connecting to the transport.")]
        self.assertEqual(len(report(rows)["sources"]), 2)

    def test_irrelevant_candidates_are_excluded(self):
        self.assertEqual(report([doc(title="Dinner", text="A cooking recipe with carrots and many ingredients.")])["sources"], [])

    def test_unreadable_page_never_becomes_a_feed_snippet(self):
        def fail(_):
            raise FetchError("HTTP 403")
        r = report([doc(needs_fetch=True)], read_fn=fail)
        self.assertFalse(r["sources"])
        self.assertEqual(r["errors"][0]["reason"], "HTTP 403")

    def test_failed_article_reads_have_a_budget(self):
        reads = []
        def fail(url):
            reads.append(url)
            raise FetchError("HTTP 404")
        r = report([doc(url=f"https://example.com/{i}", needs_fetch=True) for i in range(30)], read_fn=fail)
        self.assertEqual(len(reads), 12)
        self.assertEqual(r["exclusions"]["article read budget"], 18)

    def test_article_date_can_disqualify_current_feed_entry(self):
        r = report([doc(needs_fetch=True)], read_fn=lambda _: doc(published="2025-01-01"))
        self.assertFalse(r["sources"])

    def test_conflicting_dates_are_not_overridden_by_feed(self):
        r = report([doc(needs_fetch=True)], read_fn=lambda _: doc(published=None, date_basis="conflicting publication metadata"))
        self.assertFalse(r["sources"])

    def test_failed_channel_leaves_coverage_gap(self):
        def fail(_):
            raise FetchError("HTTP 429")
        r = collect("MCP", channels=["mcp-python"], as_of=NOW, discover_fn=fail)
        self.assertTrue(r["errors"])
        self.assertIn("unanswered", r["not_verified"][0])


class ParserTests(unittest.TestCase):
    def test_html_ignores_scripts_and_modified_dates(self):
        result = html_article('<title>Tools</title><meta property="article:modified_time" content="2026-11-27"><script>steal()</script><nav>Sign in</nav><p>Actual tool documentation.</p>')
        self.assertIsNone(result["published"])
        self.assertEqual(result["text"], "Actual tool documentation.")

    def test_json_ld_publication_and_conflicting_dates(self):
        raw = '<script type="application/ld+json">{"datePublished":"2026-11-25"}</script><p>Tools</p>'
        self.assertEqual(html_article(raw)["published"][:10], "2026-11-25")
        self.assertIsNone(html_article(raw + '<meta property="article:published_time" content="2026-11-26">')["published"])

    def test_atom_updated_is_not_publication(self):
        raw = '<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Tool</title><link href="https://example.com/tool"/><updated>2026-11-27</updated><summary>Tool information.</summary></entry></feed>'
        self.assertIsNone(parse_feed(raw, CHANNELS["huggingface"])[0]["published"])

    def test_rss_publication_is_retained(self):
        raw = '<rss><channel><item><title>Tool</title><link>https://example.com/tool</link><pubDate>Thu, 26 Nov 2026 09:00:00 GMT</pubDate></item></channel></rss>'
        self.assertTrue(parse_feed(raw, CHANNELS["huggingface"])[0]["published"].startswith("2026-11-26"))

    def test_xml_entities_and_broken_feed_rejected(self):
        for raw in ['<!DOCTYPE a [<!ENTITY secret "abc">]><rss/>', '<rss>']:
            with self.assertRaises((FetchError, ValueError)):
                parse_feed(raw, CHANNELS["huggingface"])

    def test_github_publication_and_prerelease(self):
        raw = json.dumps([{"html_url":"https://github.com/a/b/releases/tag/v1", "tag_name":"v1", "created_at":"2025-01-01", "published_at":"2026-11-26", "prerelease":True, "body":"MCP tools release."}])
        row = parse_github(raw, CHANNELS["mcp-python"])[0]
        self.assertTrue(row["published"].startswith("2026-11-26"))
        self.assertTrue(row["prerelease"])


class ModelTests(unittest.TestCase):
    def valid(self):
        return {"findings":[{"claim":"The publisher describes reconnection support.", "citations":["S1"], "implication":"Test interrupted client connections."}], "conflicts":[], "not_verified":["Compatibility remains untested."]}

    def test_fabricated_citation_rejects_synthesis(self):
        data = self.valid()
        data["findings"][0]["citations"] = ["S900"]
        with self.assertRaisesRegex(ValueError, "Unknown"):
            validate_output(data, report()["sources"])

    def test_missing_citation_rejected(self):
        data = self.valid()
        data["findings"][0]["citations"] = []
        with self.assertRaises(ValueError):
            validate_output(data, report()["sources"])

    def test_conflict_needs_distinct_sources(self):
        data = self.valid()
        data["conflicts"] = [{"description":"Conflicting behavior", "citations":["S1", "S1"]}]
        with self.assertRaises(ValueError):
            validate_output(data, report()["sources"])

    def test_request_tool_free_and_response_validated(self):
        def fake(url, **kwargs):
            p = kwargs["payload"]
            self.assertNotIn("tools", p)
            self.assertFalse(p["store"])
            self.assertEqual(p["max_output_tokens"], 4000)
            return json.dumps({"status":"completed", "output":[{"content":[{"type":"output_text", "text":json.dumps(self.valid())}]}], "usage":{"total_tokens":45}}), url, "application/json"
        r = synthesize(report(), "test-model", "test-key", get=fake)
        self.assertEqual(r["mode"], "ai-assisted")
        self.assertEqual(r["usage"]["total_tokens"], 45)
        self.assertIn("not semantic", r["not_verified"][-1])

    def test_refusal_and_incomplete_responses_preserve_evidence(self):
        for response in [{"status":"incomplete"}, {"status":"completed", "output":[{"content":[{"type":"refusal"}]}]}]:
            r = report()
            with self.assertRaises(FetchError):
                synthesize(r, "test", "test", get=lambda *a, **k: (json.dumps(response), "", ""))
            self.assertEqual(r["mode"], "evidence")
            self.assertFalse(r["findings"])


class SafetyAndOutputTests(unittest.TestCase):
    def test_private_and_mixed_dns_are_blocked(self):
        for addresses in [["127.0.0.1"], ["169.254.169.254"], ["93.184.216.34", "10.0.0.1"], ["::1"]]:
            with patch("socket.getaddrinfo", return_value=[(2,1,6,"",(a,443)) for a in addresses]):
                with self.assertRaises(FetchError):
                    public_addresses("https://example.com")

    def test_unsupported_urls_are_blocked(self):
        for url in ["file:///etc/passwd", "http://example.com", "https://me:secret@example.com", "https://example.com:3000", "https://example.com/\nheader"]:
            with self.assertRaises(FetchError):
                public_addresses(url)

    def test_authentication_restricted_to_fixed_endpoint(self):
        with self.assertRaises(FetchError):
            fetch("https://example.com", payload={}, api_key="secret")

    def test_malicious_source_strings_render_as_text(self):
        r = report()
        r["sources"][0].update(title='<script>alert(1)</script>', excerpt='<img src=x onerror=alert(1)>', url='javascript:alert(1)')
        output = render_html(r)
        self.assertNotIn('<script>alert', output)
        self.assertNotIn('<img src=x', output)
        self.assertNotIn('href="javascript:', output)
        self.assertIn('&lt;img', output)
        self.assertNotIn('<img src=x', render_markdown(r))

    def test_report_portable_and_existing_runs_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)/"report"
            write_report(report(), dest)
            self.assertEqual({p.name for p in dest.iterdir()}, {"index.html", "report.json", "report.md", "report.css", "report.js"})
            with self.assertRaises(ValueError):
                write_report(report(), dest)

    def test_cli_preserves_evidence_on_rejected_ai(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", {"OPENAI_API_KEY":"test"}), patch("research_scout.cli.collect", return_value=report()), patch("research_scout.cli.synthesize", side_effect=ValueError("Unknown citation")), patch("sys.stdout", new_callable=StringIO), patch("sys.stderr", new_callable=StringIO):
            code = main(["research", "MCP", "--ai", "--model", "test", "--out", tmp])
            self.assertEqual(code, 2)
            output = json.loads((Path(tmp)/"report.json").read_text())
            self.assertEqual(output["mode"], "evidence")
            self.assertFalse(output["findings"])
            self.assertIn("Unknown citation", output["errors"][-1]["reason"])

    def test_empty_scan_exit_code_and_report(self):
        with tempfile.TemporaryDirectory() as tmp, patch("research_scout.cli.collect", return_value=report([])), patch("sys.stdout", new_callable=StringIO), patch("sys.stderr", new_callable=StringIO):
            self.assertEqual(main(["research", "MCP", "--out", tmp]), 3)
            self.assertTrue((Path(tmp)/"index.html").is_file())


if __name__ == "__main__":
    unittest.main()
