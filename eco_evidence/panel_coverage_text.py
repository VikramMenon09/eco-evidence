"""Complete bounded text view of reconstructed joint coverage; no new counts."""

from .core import EvidenceError
from .inspection import _literal, _overview_lines
from .panel import VALUE_FIELDS
from .panel_coverage import MAX_REPORT_BYTES


def _summary_lines(summary, aliases):
    lines = [
        f"  Union rows: {summary['row_count']}",
        f"  Requested by every indicator: {summary['jointly_requested_count']}",
        f"  Complete cases: {summary['complete_case_count']}",
        f"  Incomplete cases: {summary['incomplete_case_count']}",
    ]
    for alias in aliases:
        lines.append(f"  {alias} status counts: {_literal(summary['status_counts'][alias])}")
    return lines


def render_panel_coverage_text(report):
    """Render inspect_panel_coverage() output, not an arbitrary report file."""
    aliases = report["indicator_order"]
    lines = [
        f"EcoEvidence {report['tool_version']} - joint indicator coverage", "",
        f"Data origin: {report['data_origin']}",
        f"Indicator order: {', '.join(aliases)}",
        "No rows are filtered. Available includes numeric zero and source-flagged values.",
        "Complete coverage does not establish comparability or suitability for a derived calculation.",
        "", "Definitions and denominators",
    ]
    for name, definition in report["definitions"].items():
        lines.append(f"  {name}: {_literal(definition)}")
    lines.extend(["", "Overall coverage", *_summary_lines(report["summary"], aliases)])
    lines.extend(["", "Country coverage (names remain separate in source cells)"])
    for country in report["countries"]:
        lines.extend([f"Country {country['country_code']}", *_summary_lines(country, aliases)])
    lines.extend(["", "Year coverage"])
    for year in report["years"]:
        lines.extend([f"Year {year['year']}", *_summary_lines(year, aliases)])
    lines.extend([
        "", "Pairwise availability",
        "Every pair uses the full selected-indicator union as its row denominator.",
        "Rows requested only by a third indicator remain in that denominator.",
    ])
    for pair in report["pairs"]:
        lines.extend([
            f"Pair {' + '.join(pair['indicators'])}",
            f"  Union rows: {pair['row_count']}",
            f"  Requested by both: {pair['jointly_requested_count']}",
            f"  Both available: {pair['both_available_count']}",
            f"  One available: {pair['one_available_count']}",
            f"  Neither available: {pair['neither_available_count']}",
        ])
    lines.extend(["", "Joint status patterns"])
    for pattern in report["status_patterns"]:
        lines.append(f"  Statuses: {_literal(pattern['statuses'])}; rows={pattern['row_count']}")
    lines.extend(["", "Full country-year ledger (source cells are JSON literals)"])
    for row in report["rows"]:
        lines.append(
            f"Row {row['country_code']} {row['year']}: "
            f"complete_case={'yes' if row['complete_case'] else 'no'}; data_origin={row['data_origin']}"
        )
        for alias in aliases:
            values = {field: row[f"{alias}_{field}"] for field in VALUE_FIELDS}
            lines.append(f"  {alias}: {_literal(values)}")
    lines.extend(["", "Source metadata and original retrieval lineage"])
    for alias in aliases:
        lines.extend(_overview_lines(f"Input {alias}", report["inputs"][alias]))
        lines.append("")
    lines.append("Interpretation and limits")
    lines.extend(f"  {_literal(note)}" for note in report["limitations"])
    text = "\n".join(lines) + "\n"
    if len(text.encode("ascii")) > MAX_REPORT_BYTES:
        raise EvidenceError(
            f"Rendered panel coverage report exceeds the {MAX_REPORT_BYTES:,}-byte limit; no partial report is returned."
        )
    return text
