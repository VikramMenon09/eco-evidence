"""Complete, bounded, terminal-safe NOAA inspection reports."""

import json

from .core import EvidenceError, MAX_BYTES

MAX_REPORT_BYTES = MAX_BYTES


def _literal(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True)


def _overview_lines(title, overview):
    lines = [title]
    for key in ("query", "data_origin", "original_manifest_sha256", "row_count", "counts"):
        lines.append(f"  {key}: {_literal(overview[key])}")
    lines.append("  Source metadata reconstructed from raw text:")
    for key, value in sorted(overview["source"].items()):
        lines.append(f"    {key}: {_literal(value)}")
    lines.append("  Raw source lineage:")
    for key, value in sorted(overview["raw_source"].items()):
        lines.append(f"    {key}: {_literal(value)}")
    lines.extend([
        "  All requested annual rows (source tokens retained; empty strings mean not_returned):",
        "    year | co2_mean | co2_uncertainty | status | unit | spatial_scope | data_origin",
    ])
    fields = ("year", "co2_mean", "co2_uncertainty", "status", "unit", "spatial_scope", "data_origin")
    for row in overview["rows"]:
        lines.append("    " + " | ".join(_literal(row[field]) for field in fields))
    return lines


def render_climate_inspection_text(report):
    """Render the entire verified report before any bytes are sent to stdout."""
    lines = [f"EcoEvidence {report['tool_version']} - NOAA archive inspection", ""]
    for key in ("schema_version", "artifact_type", "tool"):
        lines.append(f"{key}: {_literal(report[key])}")
    lines.extend(["", "Interpretation and evidence policies:"])
    for key, value in sorted(report["policies"].items()):
        lines.append(f"  {key}: {_literal(value)}")
    lines.extend(["", *_overview_lines("Selected bundle", report["bundle"])])
    comparison = report["comparison"]
    if comparison is None:
        lines.extend(["", "No baseline selected; no revision comparison was performed."])
    else:
        lines.extend(["", "Comparison direction: baseline -> selected bundle; chronology is not inferred.",
                      "", *_overview_lines("Baseline bundle", comparison["baseline"]), ""])
        for key in (
            "direction", "chronology_inferred", "row_count", "changed_row_count",
            "row_field_change_counts", "numeric_value_change_counts", "representation_change_counts",
            "availability_change_count", "metadata_change_count", "source_file_creation_changed",
            "raw_source_field_change_count", "raw_body_changed", "retrieval_timestamp_changed",
            "original_manifest_changed",
        ):
            lines.append(f"{key}: {_literal(comparison[key])}")
        lines.append("Annual row changes:")
        for change in comparison["row_changes"]:
            lines.append(f"  Year {change['year']}:")
            for field, values in sorted(change["fields"].items()):
                lines.append(f"    {field}: {_literal(values['baseline'])} -> {_literal(values['bundle'])}")
            for key in ("numeric_value_changed", "value_representation_changed"):
                lines.append(f"    {key}: {_literal(change[key])}")
        for title, key in (("Source metadata changes", "metadata_changes"),
                           ("Raw source lineage changes", "raw_source_changes")):
            lines.append(title + ":")
            for change in comparison[key]:
                lines.append(f"  {change['field']}: {_literal(change['baseline'])} -> {_literal(change['bundle'])}")
    text = "\n".join(lines) + "\n"
    if len(text.encode("ascii")) > MAX_REPORT_BYTES:
        raise EvidenceError(f"Rendered climate inspection exceeds the {MAX_REPORT_BYTES:,}-byte limit; no partial report is returned.")
    return text
