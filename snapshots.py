"""Compare saved ScrapeResult JSON exports without importing collection code."""

import argparse
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

PLATFORMS = ("instagram", "twitter", "youtube")
METRICS = ("likes", "views", "shares", "comments_count")
STATUSES = ("added", "changed", "no-longer-observed", "conflict", "unchanged")


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False)


def _time(value):
    if not isinstance(value, str):
        return None
    try:
        date = datetime.fromisoformat(value.replace("Z", "+00:00"))
        # The existing exporter uses naive UTC timestamps.
        return date.replace(tzinfo=timezone.utc) if date.tzinfo is None else date.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        return None


def _objects(value, name):
    if not isinstance(value, list) or any(not isinstance(row, dict) for row in value):
        raise ValueError(f"{name} must be a list of objects")
    return value


def _rows(data):
    for i, row in enumerate(_objects(data.get("posts", []), "posts")):
        yield "post_id", f"posts[{i}]", row
    for i, profile in enumerate(_objects(data.get("profiles", []), "profiles")):
        for j, row in enumerate(_objects(profile.get("posts", []), "profile posts")):
            yield "post_id", f"profiles[{i}].posts[{j}]", row
    for i, row in enumerate(_objects(data.get("videos", []), "videos")):
        yield "video_id", f"videos[{i}]", row


def make_snapshot(exports):
    """Group explicitly selected exports into one observation; preserve source records."""
    records = defaultdict(dict)
    coverage = []
    for index, (name, data) in enumerate(exports, 1):
        try:
            if not isinstance(data, dict) or data.get("platform") not in PLATFORMS:
                raise ValueError("expected a ScrapeResult with a supported platform")
            platform, query = data["platform"], data.get("query")
            if not isinstance(query, str):
                raise ValueError("query must be a string")
            errors = data.get("errors", [])
            if not isinstance(errors, list):
                raise ValueError("errors must be a list")
            time = data.get("scraped_at")
            item = dict(source=index, file=name, platform=platform, query=query,
                        scraped_at=time, errors=errors, errors_recorded="errors" in data,
                        rows=0, observed=0, duplicates=0, excluded=0, issues=[])
            seen = set()
            for id_field, location, record in _rows(data):
                item["rows"] += 1
                identity = record.get(id_field)
                issue = None
                if not isinstance(identity, str) or not identity.strip():
                    issue = "missing or invalid identifier"
                elif record.get("platform", platform) != platform:
                    issue = "record platform disagrees with export"
                elif (platform == "youtube") != (id_field == "video_id"):
                    issue = "record type disagrees with export platform"
                elif any(record.get(metric) is not None and
                         (type(record[metric]) is not int or record[metric] < 0)
                         for metric in METRICS):
                    issue = "invalid engagement count"
                if issue:
                    item["excluded"] += 1
                    item["issues"].append(f"{location}: {issue}")
                    continue
                key = (platform, identity)
                seen.add(key)
                # Exact repeats share one variant, but all source locations survive.
                signature = _canonical(record)
                variants = records[key]
                if signature in variants:
                    item["duplicates"] += 1
                else:
                    variants[signature] = {"record": record, "sources": []}
                variants[signature]["sources"].append({"source": index, "file": name, "location": location})
            item["observed"] = len(seen)
            coverage.append(item)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"{name}: {exc}") from exc
    if not coverage:
        raise ValueError("select at least one export per snapshot")
    return {
        "records": {key: [variants[sig] for sig in sorted(variants)]
                    for key, variants in records.items()},
        "coverage": coverage,
    }


def load_snapshot(paths):
    exports = []
    for path in paths:
        path = Path(path)
        try:
            with path.open(encoding="utf-8") as handle:
                data = json.load(handle)
            _canonical(data)  # Reject non-standard JSON numbers, even in metadata.
        except (OSError, ValueError) as exc:
            raise ValueError(f"{path.name}: {exc}") from exc
        exports.append((path.name, data))
    return make_snapshot(exports)


def _value(record, key):
    return {"present": True, "value": record[key]} if key in record else {"present": False}


def _fields(before, after):
    fields = []
    for field in sorted((before.keys() | after.keys()) - {"platform", "post_id", "video_id"}):
        a, b = _value(before, field), _value(after, field)
        if _canonical(a) != _canonical(b):
            x, y = a.get("value"), b.get("value")
            delta = y - x if field in METRICS and type(x) is int and type(y) is int else None
            fields.append({"field": field, "before": a, "after": b, "delta": delta})
    return fields


def _metrics(snapshot, platform):
    variants = [rows for (p, _), rows in snapshot["records"].items() if p == platform]
    summary = {}
    for metric in METRICS:
        values = [rows[0]["record"].get(metric) for rows in variants if len(rows) == 1]
        known = [value for value in values if type(value) is int]
        summary[metric] = {"sum": sum(known) if known else None,
                           "known": len(known), "observed": len(variants)}
    return summary


def _warnings(before, after, counts):
    warnings = []
    scopes = []
    times = []
    for side, snapshot in (("Before", before), ("After", after)):
        scope = set()
        dates = []
        for item in snapshot["coverage"]:
            scope.add((item["platform"], item["query"]))
            label = f"{side} export #{item['source']} · {item['file']}"
            if item["errors"]:
                warnings.append(f"{label}: collection errors reported; coverage may be partial.")
            if not item["errors_recorded"]:
                warnings.append(f"{label}: collection error list missing; coverage unknown.")
            if item["excluded"]:
                warnings.append(f"{label}: {item['excluded']} invalid record(s) excluded.")
            date = _time(item["scraped_at"])
            if date is None:
                warnings.append(f"{label}: missing or invalid observation time.")
            else:
                dates.append(date)
        scopes.append(scope)
        times.append(dates)
    if scopes[0] != scopes[1]:
        warnings.append("Collection scopes differ (platform/query pairs). Presence and totals may reflect the scope change.")
    if times[0] and times[1] and max(times[0]) >= min(times[1]):
        warnings.append("Observation order overlaps or is reversed. Before/after follows your selection, not a chronological sort.")
    if counts["conflict"]:
        warnings.append(f"{counts['conflict']} identities have conflicting records; no single value or delta is inferred for them.")
    return warnings


def compare(before, after):
    """Return a JSON-serializable evidence-backed comparison in selection order."""
    changes = []
    counts = dict.fromkeys(STATUSES, 0)
    for key in sorted(before["records"].keys() | after["records"].keys()):
        a, b = before["records"].get(key, []), after["records"].get(key, [])
        fields = []
        presence = "both" if a and b else "before only" if a else "after only"
        if len(a) > 1 or len(b) > 1:
            status = "conflict"
        elif not a:
            status = "added"
        elif not b:
            status = "no-longer-observed"
        else:
            fields = _fields(a[0]["record"], b[0]["record"])
            status = "changed" if fields else "unchanged"
        counts[status] += 1
        changes.append(dict(platform=key[0], id=key[1], status=status, presence=presence,
                            fields=fields, before=a, after=b))
    platforms = sorted({item["platform"] for snap in (before, after) for item in snap["coverage"]})
    return dict(counts=counts, changes=changes,
                warnings=_warnings(before, after, counts),
                coverage={"before": before["coverage"], "after": after["coverage"]},
                metrics=[dict(platform=p, before=_metrics(before, p), after=_metrics(after, p))
                         for p in platforms])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", nargs="+", required=True, type=Path, metavar="EXPORT")
    parser.add_argument("--after", nargs="+", required=True, type=Path, metavar="EXPORT")
    parser.add_argument("--html", type=Path, help="write standalone HTML instead of JSON to stdout")
    args = parser.parse_args(argv)
    try:
        result = compare(load_snapshot(args.before), load_snapshot(args.after))
        if args.html:
            from presentation.report import render_report
            if args.html.resolve() in {path.resolve() for path in args.before + args.after}:
                raise ValueError("HTML output must not overwrite an input export")
            args.html.write_text(render_report([{"before": "Before", "after": "After", "result": result}]),
                                 encoding="utf-8")
            print(f"Report written: {args.html}")
        else:
            print(json.dumps(result, indent=2, ensure_ascii=True))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Snapshot comparison failed: {exc}\n")


if __name__ == "__main__":
    main()
