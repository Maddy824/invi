import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import config
from main import main, report_only
from models.schemas import ScrapeResult, ScrapedPost, ScrapedProfile, ScrapedVideo
from storage.exporter import DataExporter
from storage.reader import load_result


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=config.DATA_DIR)
        self.addCleanup(self.temp.cleanup)
        self.data_dir = Path(self.temp.name)
        directory = patch.object(config, "DATA_DIR", self.data_dir)
        directory.start()
        self.addCleanup(directory.stop)
        network = patch("socket.create_connection", side_effect=AssertionError("Unexpected network call"))
        network.start()
        self.addCleanup(network.stop)

    def save(self, result, name):
        DataExporter(self.data_dir).to_json(result, name)
        return self.data_dir / f"{name}.json"

    def test_export_round_trip_and_combined_report(self):
        instagram = ScrapeResult("instagram", "sample", profiles=[
            ScrapedProfile("instagram", "sample", followers=100, posts=[
                ScrapedPost("instagram", "1", caption="Lovely flowers", likes=10, hashtags=["Garden"]),
            ]),
        ])
        twitter = ScrapeResult("twitter", "sample", posts=[
            ScrapedPost("twitter", "2", caption="Great plants", likes=4, shares=2, hashtags=["garden"]),
        ], errors=["sample partial result"])
        youtube = ScrapeResult("youtube", "sample", videos=[
            ScrapedVideo("youtube", "3", title="Garden", views=42, likes=5),
        ])
        paths = [self.save(result, str(i)) for i, result in enumerate([instagram, twitter, youtube])]
        self.assertEqual(load_result(paths[0]).to_dict(), instagram.to_dict())
        report = report_only(paths)
        self.assertEqual(report["platforms_analysed"], ["instagram", "twitter", "youtube"])
        self.assertEqual(report["total_scrapes"], 3)
        self.assertEqual(report["scrapes_with_errors"], 1)
        self.assertEqual(report["instagram"]["profiles"][0]["engagement_rate"], "10.00%")
        self.assertEqual(report["twitter"]["total_retweets"], 2)
        self.assertEqual(report["youtube"]["total_views"], 42)
        self.assertEqual(report["top_hashtags"], [{"tag": "garden", "count": 2}])
        self.assertEqual(report["sentiment_summary"]["samples"], 2)
        saved = list(self.data_dir.glob("report_*.json"))
        self.assertEqual(len(saved), 1)
        self.assertEqual(json.loads(saved[0].read_text()), report)

    def test_default_report_excludes_generated_reports(self):
        self.save(ScrapeResult("twitter", "sample"), "twitter_sample")
        (self.data_dir / "report_previous.json").write_text('{}')
        self.assertEqual(report_only([])["total_scrapes"], 1)
        self.assertEqual(report_only([])["total_scrapes"], 1)

    def test_no_results_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "No saved JSON results"):
            report_only([])
        self.assertEqual(list(self.data_dir.glob("report_*.json")), [])

    def test_bad_input_is_rejected(self):
        path = self.data_dir / "invalid.json"
        for data in ["{", "[]", '{"total_scrapes": 2}',
                     '{"platform": "twitter", "query": "sample", "posts": [42]}',
                     '{"platform": "twitter", "query": "sample", "posts": [{"likes": "many"}]}']:
            with self.subTest(data=data):
                path.write_text(data)
                with self.assertRaisesRegex(ValueError, "invalid.json"):
                    report_only([path])
        self.assertEqual(list(self.data_dir.glob("report_*.json")), [])

    def test_cli_sample_report(self):
        sample = config.BASE_DIR / "examples" / "sample.json"
        with patch("sys.argv", ["main.py", "--report", str(sample)]):
            main()
        saved = list(self.data_dir.glob("report_*.json"))
        self.assertEqual(len(saved), 1)
        report = json.loads(saved[0].read_text())
        self.assertEqual(report["twitter"]["tweets_collected"], 2)
        self.assertEqual(report["twitter"]["total_likes"], 20)
        self.assertEqual(report["twitter"]["total_retweets"], 6)
        self.assertEqual(report["top_hashtags"][0], {"tag": "garden", "count": 2})

    def test_collection_modules_import_without_network(self):
        # Catch dependency/import regressions without constructing a scraper.
        from scheduler.runner import ScrapeScheduler

        self.assertTrue(callable(ScrapeScheduler))

    def test_cli_rejects_conflicting_modes(self):
        for args in [["--report", "--schedule"], ["--report", "--platform", "twitter", "--target", "sample"],
                     ["--platform", "twitter"], ["--target", "sample"]]:
            with self.subTest(args=args), patch("sys.argv", ["main.py", *args]), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as exc:
                    main()
                self.assertEqual(exc.exception.code, 2)

    def test_cli_missing_file_exits_nonzero(self):
        with patch("sys.argv", ["main.py", "--report", str(self.data_dir / "missing.json")]), contextlib.redirect_stderr(io.StringIO()) as stderr:
            with self.assertRaises(SystemExit) as exc:
                main()
            self.assertEqual(exc.exception.code, 1)
        self.assertIn("Report failed:", stderr.getvalue())
        self.assertEqual(list(self.data_dir.glob("report_*.json")), [])


if __name__ == "__main__":
    unittest.main()
