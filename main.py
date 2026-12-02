#!/usr/bin/env python3
"""
Social Media Scraping System — CLI Entry Point
================================================
Usage:
    python main.py                     # run one full scrape cycle
    python main.py --schedule          # run on a recurring schedule
    python main.py --platform instagram --target natgeo
    python main.py --platform youtube  --target "machine learning"
    python main.py --platform twitter  --target "python programming"
    python main.py --report            # generate analytics report from saved JSON data
"""

import argparse
import logging
import sys
from pathlib import Path

from rich.console import Console
from rich.logging import RichHandler
from rich.table import Table

import config
from analytics.analyzer import SocialAnalyzer
from storage.reader import load_result
from storage.exporter import DataExporter

console = Console()

logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    datefmt="[%X]",
    handlers=[RichHandler(rich_tracebacks=True, console=console)],
)
logger = logging.getLogger("scraper")

def single_scrape(platform: str, target: str):
    """Run a one-off scrape for a specific platform and target."""
    from scrapers.instagram import InstagramScraper
    from scrapers.twitter import TwitterScraper
    from scrapers.youtube import YouTubeScraper

    SCRAPERS = {
        "instagram": InstagramScraper,
        "twitter": TwitterScraper,
        "youtube": YouTubeScraper,
    }
    if platform not in SCRAPERS:
        console.print(f"[red]Unknown platform: {platform}[/red]")
        console.print(f"Available: {', '.join(SCRAPERS.keys())}")
        sys.exit(1)

    exporter = DataExporter()
    analyzer = SocialAnalyzer()

    console.print(f"\n[bold cyan]Scraping {platform}[/bold cyan] → {target}")
    scraper_cls = SCRAPERS[platform]

    if platform in ("instagram", "twitter"):
        with scraper_cls() as scraper:
            result = scraper.scrape(target)
    else:
        scraper = scraper_cls()
        result = scraper.scrape(target)

    exporter.export(result)
    analyzer.add(result)

    _print_summary(result)

    report = analyzer.generate_report(save=True)
    console.print("\n[bold green]Analytics report generated.[/bold green]")
    return report


def report_only(paths: list[Path]):
    """Generate a report without contacting a platform."""
    if not paths:
        paths = sorted(
            path for path in config.DATA_DIR.glob("*.json")
            if not path.name.startswith("report_")
        )
    if not paths:
        raise ValueError("No saved JSON results found. Pass JSON files to --report.")

    analyzer = SocialAnalyzer()
    for path in paths:
        analyzer.add(load_result(path))
    report = analyzer.generate_report(save=True)
    console.print(f"Analytics report generated from {len(paths)} JSON result(s).")
    return report


def _print_summary(result):
    """Pretty-print a quick summary table."""
    table = Table(title=f"{result.platform.upper()} — {result.query}")

    if result.profiles:
        table.add_column("Username", style="cyan")
        table.add_column("Followers", justify="right")
        table.add_column("Posts", justify="right")
        for p in result.profiles:
            d = p.to_dict() if hasattr(p, "to_dict") else p
            table.add_row(d["username"], str(d["followers"]), str(len(d.get("posts", []))))

    if result.videos:
        table.add_column("Title", style="cyan")
        table.add_column("Views", justify="right")
        table.add_column("Likes", justify="right")
        for v in result.videos:
            d = v.to_dict() if hasattr(v, "to_dict") else v
            table.add_row(d["title"][:60], str(d["views"]), str(d["likes"]))

    if result.posts:
        table.add_column("Post ID", style="cyan")
        table.add_column("Likes", justify="right")
        table.add_column("Text", max_width=50)
        for p in result.posts[:15]:
            d = p.to_dict() if hasattr(p, "to_dict") else p
            table.add_row(d["post_id"][:16], str(d["likes"]), d["caption"][:50])

    if result.errors:
        console.print(f"[red]Errors: {result.errors}[/red]")

    console.print(table)


def main():
    parser = argparse.ArgumentParser(
        description="Automated Social Media Scraping System"
    )
    parser.add_argument(
        "--platform", "-p",
        choices=["instagram", "twitter", "youtube"],
        help="Target a single platform",
    )
    parser.add_argument("--target", "-t", help="Username or search query")
    parser.add_argument(
        "--schedule", "-s",
        action="store_true",
        help="Run on a recurring schedule (uses SCRAPE_INTERVAL_MINUTES from .env)",
    )
    parser.add_argument(
        "--report", "-r",
        nargs="*", type=Path, metavar="JSON",
        help="Report from JSON files (defaults to saved results in data/); no scraping",
    )

    args = parser.parse_args()

    if args.report is not None and (args.platform or args.target or args.schedule):
        parser.error("--report cannot be combined with scraping or scheduling options")
    if bool(args.platform) != bool(args.target):
        parser.error("--platform and --target must be supplied together")

    console.print(
        "\n[bold magenta]Social Media Scraping System[/bold magenta] v1.0\n"
    )

    if args.report is not None:
        try:
            report_only(args.report)
        except (OSError, ValueError) as exc:
            parser.exit(1, f"Report failed: {exc}\n")
    elif args.platform and args.target:
        single_scrape(args.platform, args.target)
    else:
        from scheduler.runner import ScrapeScheduler

        scheduler = ScrapeScheduler()
        if args.schedule:
            scheduler.start()
            return
        console.print("[cyan]Running one full scrape cycle across all configured platforms...[/cyan]\n")
        scheduler.run_cycle()


if __name__ == "__main__":
    main()
