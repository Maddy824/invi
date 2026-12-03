import json
import re
import unittest
from html.parser import HTMLParser
from unittest.mock import patch

from presentation.report import render_report
from snapshots import compare
from tests.test_snapshots import export, post, snapshot


class ReportMarkup(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.tags = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


def embedded(html):
    return json.loads(re.search(r'<script id="report-data" type="application/json">(.*?)</script>',
                                html, re.S).group(1))


class SnapshotReportTests(unittest.TestCase):
    def test_embedded_data_preserves_records_and_escapes_script_boundary(self):
        caption = '</script><img src="https://invalid.example/a" onerror="alert(1)"> & café'
        result = compare(snapshot(export([post("a", caption=caption)])),
                         snapshot(export([post("a", caption="new")])))
        comparisons = [{"before": "First", "after": "Second", "result": result}]
        html = render_report(comparisons)
        self.assertEqual(embedded(html)["comparisons"], comparisons)
        self.assertNotIn(caption, html)
        self.assertFalse(any(tag == "img" for tag, _ in ReportMarkup(html).tags))

    def test_exact_large_integer_display(self):
        value = 2 ** 53 + 1
        result = compare(snapshot(export([post("a", likes=value)])),
                         snapshot(export([post("a", likes=value + 3)])))
        formatted = embedded(render_report([{"before": "A", "after": "B", "result": result}]))["display"][0]
        change = formatted["changes"][0]
        self.assertEqual(change["fields"][0], {"before": str(value), "after": str(value + 3), "delta": "+3"})
        self.assertIn(str(value), change["before"][0])
        self.assertEqual(formatted["metrics"]["twitter"]["likes"]["before"]["total"], str(value))

    def test_network_is_blocked_and_no_external_resources(self):
        result = compare(snapshot(export()), snapshot(export()))
        with patch("socket.socket", side_effect=AssertionError("Network access")):
            html = render_report([{"before": "A", "after": "B", "result": result}])
        tags = ReportMarkup(html).tags
        csp = next(attrs["content"] for tag, attrs in tags
                   if tag == "meta" and attrs.get("http-equiv") == "Content-Security-Policy")
        for directive in ("default-src 'none'", "connect-src 'none'", "form-action 'none'",
                          "base-uri 'none'", "img-src 'none'"):
            self.assertIn(directive, csp)
        for tag, attrs in tags:
            self.assertFalse(set(attrs) & {"src", "srcset", "href", "action", "poster", "data"}, tag)
            self.assertFalse(any(key.startswith("on") for key in attrs))
        self.assertNotRegex(html, r'\b(?:fetch\s*\(|XMLHttpRequest|WebSocket|sendBeacon|EventSource)')
        self.assertNotRegex(html, r'\b(?:innerHTML|outerHTML|insertAdjacentHTML|document\.write)\b')


if __name__ == "__main__":
    unittest.main()
