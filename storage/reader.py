"""Load JSON exports for offline analysis."""

import json
from pathlib import Path

from models.schemas import ScrapeResult


def _records(value, field):
    if not isinstance(value, list) or any(not isinstance(row, dict) for row in value):
        raise ValueError(f"{field} must be a list of objects")
    return value


def _validate_post(post):
    for field in ("likes", "shares"):
        _validate_count(post, field)
    if not isinstance(post.get("caption", ""), str):
        raise ValueError("caption must be a string")
    tags = post.get("hashtags", [])
    if not isinstance(tags, list) or any(not isinstance(tag, str) for tag in tags):
        raise ValueError("hashtags must be a list of strings")


def _validate_count(record, field):
    count = record.get(field, 0)
    if type(count) is not int or count < 0:
        raise ValueError(f"{field} must be a non-negative integer")


def load_result(path: Path) -> ScrapeResult:
    """Read the format produced by DataExporter.to_json, not a report."""
    try:
        with path.open(encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("expected a JSON object")
        if data.get("platform") not in ("instagram", "twitter", "youtube"):
            raise ValueError("expected a scrape result with a supported platform")
        if not isinstance(data.get("query"), str):
            raise ValueError("query must be a string")
        for post in _records(data.get("posts", []), "posts"):
            _validate_post(post)
        for profile in _records(data.get("profiles", []), "profiles"):
            _validate_count(profile, "followers")
            for post in _records(profile.get("posts", []), "profile posts"):
                _validate_post(post)
        for video in _records(data.get("videos", []), "videos"):
            for field in ("views", "likes"):
                _validate_count(video, field)
        if not isinstance(data.get("errors", []), list):
            raise ValueError("errors must be a list")
        return ScrapeResult(**data)
    except (OSError, ValueError, TypeError) as exc:
        raise ValueError(f"{path}: {exc}") from exc
