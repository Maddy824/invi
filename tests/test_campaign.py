import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from examples.generate_campaign import generate
from tests.test_snapshot_report import embedded, ReportMarkup


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class CampaignTests(unittest.TestCase):
    def test_generated_demo_and_exports_are_current_and_offline(self):
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory)
            with patch("socket.socket", side_effect=AssertionError("Unexpected network access")):
                generate(destination)
            expected = {p.relative_to(destination) for p in destination.rglob("*") if p.is_file()}
            committed = {p.relative_to(EXAMPLES) for p in (EXAMPLES / "campaign").glob("*.json")}
            committed.add(Path("demo.html"))
            self.assertEqual(committed, expected)
            for name in sorted(expected):
                with self.subTest(name=name):
                    self.assertEqual((EXAMPLES / name).read_bytes(), (destination / name).read_bytes())
        html = (EXAMPLES / "demo.html").read_text(encoding="utf-8")
        tags = ReportMarkup(html).tags
        csp = next(attrs["content"] for tag, attrs in tags
                   if tag == "meta" and attrs.get("http-equiv") == "Content-Security-Policy")
        self.assertIn("connect-src 'none'", csp)
        self.assertIn("default-src 'none'", csp)
        for tag, attrs in tags:
            self.assertFalse(set(attrs) & {"src", "srcset", "href", "action", "poster", "data"}, tag)

    def test_story_is_supported_by_engine_evidence(self):
        payload = embedded((EXAMPLES / "demo.html").read_text(encoding="utf-8"))
        self.assertTrue(payload["fictional"])
        self.assertEqual(len(payload["comparisons"]), 3)
        recovery = payload["comparisons"][payload["initial"]]["result"]
        early = payload["comparisons"][0]["result"]
        full = payload["comparisons"][2]["result"]
        self.assertEqual(early["counts"]["no-longer-observed"], 1)
        self.assertEqual(recovery["counts"]["added"], 2)
        self.assertTrue(any("collection errors" in w for w in recovery["warnings"]))
        record = next(r for r in recovery["changes"] if r["id"] == "seed-library")
        self.assertEqual(record["status"], "added")
        self.assertEqual(record["after"][0]["record"]["likes"], 310)
        restored = next(r for r in full["changes"] if r["id"] == "seed-library")
        self.assertEqual(restored["status"], "changed")
        self.assertEqual(next(f["delta"] for f in restored["fields"] if f["field"] == "likes"), 10)
        totals = next(m for m in recovery["metrics"] if m["platform"] == "twitter")
        self.assertEqual(totals["before"]["likes"], {"sum": 44, "known": 2, "observed": 2})
        self.assertEqual(totals["after"]["likes"], {"sum": 379, "known": 4, "observed": 4})


if __name__ == "__main__":
    unittest.main()
