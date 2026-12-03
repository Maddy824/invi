# Social Media Scraping & Analytics System

A Python toolkit for developers and analysts who want to turn social media data into local JSON reports, CSV exports and basic engagement summaries. Start with synthetic data, then analyze JSON results from data you are authorized to collect and use.

## Compare saved snapshots (offline)

![Snapshot comparison report for the fictional garden campaign](examples/demo.png)

Open [the fictional garden campaign report](examples/demo.html) in a browser (or download the file and open it locally). Switch between three observation ranges, filter by platform or change type, and expand a post to see its before/after values and source records. Can you explain the apparent jump in recorded likes on May 17?

Compare two of the included exports yourself from the repository directory, with Python 3.9+ and **no installed packages**:

```bash
python3 -m snapshots --before examples/campaign/2025-05-10-twitter.json --after examples/campaign/2025-05-17-twitter.json
python3 -m snapshots --before examples/campaign/2025-05-10-*.json --after examples/campaign/2025-05-17-*.json --html comparison.html
```

The first command prints JSON; the second writes a standalone HTML report, including both platforms. Open `comparison.html` directly in a browser. Supply one or more saved `ScrapeResult` JSON exports for each observation; no collection is performed.

- Identity is platform + post/video ID. Exact repeated records count once; conflicting variants are retained without choosing a winner. Posts nested in profiles are included.
- Added and no longer observed describe presence in the selected exports, **not** publication or deletion. Collection errors, changed platform/query scopes, invalid records and reversed/overlapping observation times are flagged. The selected before/after order is retained.
- Missing fields and explicit nulls differ from recorded zero. Numeric deltas require two unambiguous recorded counts; legacy exports may already contain default zeros. Engagement sums are per platform and show their known-value denominators, not estimates of overall campaign performance.
- The report embeds source records, so review it for personal information before sharing. Use only data you are authorized to handle.

Regenerate the fictional exports and report with `python3 -m examples.generate_campaign`. Run their dependency-free tests with:

```bash
python3 -m unittest tests.test_snapshots tests.test_snapshot_report tests.test_campaign -v
```

## Quickstart (offline)

From the repository directory, with Python 3.11 installed:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py --report examples/sample.json
python -m unittest discover -s tests -v
```

The sample contains two fictional posts. The command writes `data/report_<timestamp>.json`, with two collected posts, 20 total likes, six total retweets and `garden` as the most frequent hashtag. No API key, browser, database or platform access is required to run the report or tests.

## Analyze your own saved results

- `python main.py --report` reads all JSON exports in `data/`, excluding generated reports.
- `python main.py --report path/to/result.json another.json` analyzes only the specified files.
- Input files use the `ScrapeResult` JSON structure produced by the exporter (see [the sample](examples/sample.json)). CSV files are not report inputs; use `EXPORT_FORMAT=json` or `both` to retain JSON data.
- The report includes the number of input results with collection errors. It counts records as supplied, so overlapping exports and repeated snapshots can double-count posts. Select a non-overlapping set for aggregate metrics.

Engagement metrics are descriptive, not estimates of audience-wide behavior. Sentiment is a basic TextBlob score for post captions, not a reliable assessment of intent or context. Hashtag counts reflect the selected data, not trends over time.

## Optional live collection

Live integrations are experimental. Platform endpoints and access policies may change, and these integrations have not been verified against live services. Use only data you have permission to collect, respect platform terms and rate limits, and do not circumvent access controls. Prefer official APIs where available. Avoid collecting or sharing personal information unnecessarily.

Copy `.env.example` to `.env` and configure only the targets and credentials you are authorized to use. Keep your credentials out of version control. Browser-based collection also requires a compatible Chrome installation. The YouTube integration requires a YouTube Data API key.

The CLI supports `python main.py --platform youtube --target "machine learning"` for a single target, `python main.py` for a configured collection cycle, and `python main.py --schedule` for recurring cycles. Run these only after reviewing configuration and authorization. They are not part of the offline quickstart.

## Architecture

```
invi/
├── main.py              # CLI entry point
├── config.py            # Centralized configuration (.env-based)
├── scrapers/            # Instagram, Twitter/X and YouTube integrations
├── models/schemas.py    # Structured data models
├── storage/             # JSON/CSV export and JSON input; optional MongoDB method
├── analytics/analyzer.py # Engagement, hashtag and caption sentiment summaries
├── scheduler/runner.py  # Recurring collection orchestration
├── examples/sample.json # Synthetic offline input
├── tests/               # Offline regression tests
└── data/                # Output directory (git-ignored)
```

MongoDB export is available through the `DataExporter.to_mongo` Python method, not through the CLI. No database is required for local reports.
