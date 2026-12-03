import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from snapshots import compare, load_snapshot, make_snapshot


def export(posts=(), *, platform="twitter", query="garden", time="2025-01-01T10:00:00Z", **fields):
    return dict(platform=platform, query=query, scraped_at=time, posts=list(posts),
                profiles=[], videos=[], errors=[]) | fields


def post(id, **fields):
    return dict(post_id=id, **fields)


def snapshot(*exports):
    return make_snapshot([(f"export-{i}.json", result) for i, result in enumerate(exports)])


class SnapshotTests(unittest.TestCase):
    def test_duplicates_collisions_and_conflicts(self):
        a = post("same", likes=5)
        before = snapshot(export([a, a], profiles=[{"posts": [a]}]),
                          export([post("same", likes=7)], platform="instagram"),
                          export([post("conflict", likes=1), post("conflict", likes=2)]))
        after = snapshot(export([post("same", likes=8), post("conflict", likes=3)]),
                         export([post("same", likes=7)], platform="instagram"))
        report = compare(before, after)
        rows = {(row["platform"], row["id"]): row for row in report["changes"]}
        self.assertEqual(rows["twitter", "same"]["status"], "changed")
        self.assertEqual(rows["twitter", "same"]["fields"][0]["delta"], 3)
        self.assertEqual(len(rows["twitter", "same"]["before"][0]["sources"]), 3)
        self.assertEqual(rows["instagram", "same"]["status"], "unchanged")
        self.assertEqual(rows["twitter", "conflict"]["status"], "conflict")
        self.assertEqual(rows["twitter", "conflict"]["fields"], [])
        self.assertEqual(len(rows["twitter", "conflict"]["before"]), 2)
        self.assertEqual(before["coverage"][0]["duplicates"], 2)

    def test_repeated_export_is_not_double_counted(self):
        result = export([post("a", likes=9)])
        imported = snapshot(result, result)
        self.assertEqual(imported["coverage"][1]["duplicates"], 1)
        report = compare(imported, snapshot(result))
        self.assertEqual(report["counts"]["unchanged"], 1)
        self.assertEqual(report["metrics"][0]["before"]["likes"]["sum"], 9)
        self.assertEqual(len(report["changes"][0]["before"][0]["sources"]), 2)

    def test_cli_runs_without_site_packages_and_protects_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            before, after, html = [Path(directory) / name for name in ("a.json", "b.json", "out.html")]
            before.write_text(json.dumps(export([post("a", likes=1)])), encoding="utf-8")
            after.write_text(json.dumps(export([post("a", likes=3)])), encoding="utf-8")
            command = [sys.executable, "-S", "-m", "snapshots", "--before", str(before), "--after", str(after)]
            run = subprocess.run(command, capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(run.stdout)["counts"]["changed"], 1)
            subprocess.run(command + ["--html", str(html)], capture_output=True, text=True, check=True)
            self.assertIn("report-data", html.read_text(encoding="utf-8"))
            original = before.read_bytes()
            run = subprocess.run(command + ["--html", str(before)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 1)
            self.assertEqual(before.read_bytes(), original)

    def test_missing_null_and_zero_are_distinct(self):
        before = snapshot(export([post("1", likes=0), post("2"), post("3", likes=None)]))
        after = snapshot(export([post("1"), post("2", likes=0), post("3", likes=0)]))
        rows = compare(before, after)["changes"]
        self.assertEqual([r["status"] for r in rows], ["changed"] * 3)
        fields = [r["fields"][0] for r in rows]
        self.assertEqual(fields[0]["before"], {"present": True, "value": 0})
        self.assertEqual(fields[0]["after"], {"present": False})
        self.assertEqual(fields[2]["before"], {"present": True, "value": None})
        self.assertTrue(all(f["delta"] is None for f in fields))

    def test_partial_and_mismatched_scope(self):
        before = snapshot(export([post("1"), post("2")]), export([], platform="instagram"))
        after = snapshot(export([post("3")], query="other", errors=["limited collection"]))
        report = compare(before, after)
        self.assertEqual(report["counts"]["added"], 1)
        self.assertEqual(report["counts"]["no-longer-observed"], 2)
        self.assertTrue(any("scope" in w.lower() for w in report["warnings"]))
        self.assertTrue(any("error" in w.lower() for w in report["warnings"]))
        self.assertIn("limited collection", after["coverage"][0]["errors"])

    def test_video_identity_and_invalid_records(self):
        observed = snapshot(export(platform="youtube", videos=[
            {"video_id": "v", "views": 0}, {"video_id": ""}, {"video_id": "bad", "views": -4}
        ]))
        self.assertEqual(observed["coverage"][0]["excluded"], 2)
        rows = compare(snapshot(export(platform="youtube")), observed)["changes"]
        self.assertEqual([(r["id"], r["status"]) for r in rows], [("v", "added")])

    def test_observation_order_not_silently_reversed(self):
        report = compare(snapshot(export(time="2025-03-01T00:00:00Z")),
                         snapshot(export(time="2025-02-01T00:00:00Z")))
        self.assertTrue(any("order" in w.lower() for w in report["warnings"]))

    def test_load_preserves_raw_fields_and_rejects_wrong_shape(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "result.json"
            path.write_text(json.dumps(export([post("a")])), encoding="utf-8")
            result = load_snapshot([path])
            self.assertEqual(result["records"][("twitter", "a")][0]["record"], post("a"))
            path.write_text('{"total_scrapes": 2}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "result.json"):
                load_snapshot([path])

    def test_platform_separated_totals_exclude_unknown_and_conflicts(self):
        before = snapshot(export([post("a", likes=0), post("b"), post("c", likes=4),
                                  post("c", likes=5)]))
        report = compare(before, before)
        summary = report["metrics"][0]["before"]["likes"]
        self.assertEqual(summary, {"sum": 0, "known": 1, "observed": 3})


if __name__ == "__main__":
    unittest.main()
