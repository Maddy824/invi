"""Regenerate the fictional campaign exports and report with the snapshot engine."""

import json
from pathlib import Path

from models.schemas import ScrapeResult
from presentation.report import render_report
from snapshots import load_snapshot, compare


def post(id, caption, **fields):
    return dict(post_id=id, caption=caption, **fields)


def observations():
    """Three invented visits to the same fictional campaign query."""
    seed = "Borrow seeds from the garden library. Return what you can."
    beds = "Raised beds are ready for planting."
    compost = "Bring your kitchen scraps to the compost workshop."
    dates = ("2025-05-03", "2025-05-10", "2025-05-17")
    twitter = [
        [post("seed-library", seed, likes=300, shares=45),
         post("raised-beds", beds, likes=21, shares=3)],
        [post("raised-beds", beds, likes=27, shares=4),
         post("compost", compost, likes=17, shares=0)],
        [post("seed-library", seed, likes=310, shares=46),
         post("raised-beds", beds, likes=32, shares=5),
         post("compost", compost, likes=25, shares=2),
         post("open-day", "Come explore our garden on Saturday.", likes=12, shares=1)],
    ]
    instagram = [
        [post("raised-beds", "Painted signs for the new plots.", likes=18, comments_count=0)],
        [post("raised-beds", "Painted signs for the new plots.", likes=24, comments_count=2),
         post("herbs", "A tray of mint and basil.", likes=9)],
        [post("raised-beds", "Painted signs for the new plots.", likes=28, comments_count=3),
         post("herbs", "A tray of mint and basil.", likes=14, comments_count=0)],
    ]
    for i, date in enumerate(dates):
        time = date + "T10:00:00Z"
        query = "Fictional Orchard Lane community garden"
        yield date, [
            ScrapeResult("twitter", query, scraped_at=time,
                         posts=[dict(platform="twitter", **row) for row in twitter[i]],
                         errors=["Fictional collection stopped before the final page; results are partial."] if i == 1 else []),
            ScrapeResult("instagram", query, scraped_at=time,
                         profiles=[{"platform": "instagram", "username": "fictional-garden",
                                    "posts": [dict(platform="instagram", **row) for row in instagram[i]]}]),
        ]


def generate(destination):
    campaign = destination / "campaign"
    campaign.mkdir(parents=True, exist_ok=True)
    snapshots = []
    for date, results in observations():
        paths = []
        for result in results:
            path = campaign / f"{date}-{result.platform}.json"
            path.write_text(json.dumps(result.to_dict(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            paths.append(path)
        snapshots.append((date, load_snapshot(paths)))
    comparisons = []
    for i, j in ((0, 1), (1, 2), (0, 2)):
        before, after = snapshots[i], snapshots[j]
        comparisons.append(dict(before=before[0], after=after[0], result=compare(before[1], after[1])))
    (destination / "demo.html").write_text(render_report(comparisons, fictional=True, initial=1), encoding="utf-8")


if __name__ == "__main__":
    generate(Path(__file__).resolve().parent)
