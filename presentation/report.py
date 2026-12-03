"""Render a portable, offline comparison report from the snapshot engine."""

import json
from pathlib import Path


def _value_text(value):
    if not value["present"]:
        return "Not recorded"
    raw = value["value"]
    if raw is None:
        return "Unknown (null)"
    if isinstance(raw, str):
        return raw or "(empty string)"
    return json.dumps(raw, ensure_ascii=False)


def _display(result):
    """Format numbers in Python so the browser never rounds large recorded integers."""
    changes = []
    for change in result["changes"]:
        display = {side: [json.dumps(v["record"], ensure_ascii=False, indent=2)
                          for v in change[side]] for side in ("before", "after")}
        display["fields"] = [
            dict(before=_value_text(field["before"]), after=_value_text(field["after"]),
                 delta="n/a" if field["delta"] is None else f"{field['delta']:+d}".replace("+0", "0"))
            for field in change["fields"]
        ]
        changes.append(display)
    metrics = {}
    for entry in result["metrics"]:
        metrics[entry["platform"]] = {}
        for name, before in entry["before"].items():
            after = entry["after"][name]
            maximum = max(before["sum"] or 0, after["sum"] or 0, 1)
            metrics[entry["platform"]][name] = {
                side: dict(total="Unknown" if item["sum"] is None else str(item["sum"]),
                           width=100 * ((item["sum"] or 0) / maximum))
                for side, item in (("before", before), ("after", after))
            }
    return dict(changes=changes, metrics=metrics)


def render_report(comparisons, *, fictional=False, initial=0):
    if not comparisons or not 0 <= initial < len(comparisons):
        raise ValueError("select a valid initial comparison")
    payload = dict(comparisons=comparisons, fictional=fictional, initial=initial,
                   display=[_display(c["result"]) for c in comparisons])
    # Escaping HTML syntax protects the inert script element's closing boundary.
    data = (json.dumps(payload, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
            .replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e"))
    template = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
    return template.replace("__REPORT_DATA__", data, 1)
