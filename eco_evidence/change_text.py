"""Complete ASCII-safe endpoint report; quantities are calculated in change.py."""

from .change import MAX_REPORT_BYTES
from .core import EvidenceError
from .inspection import _literal, _overview_lines


def _quantity_lines(label, quantity):
    if quantity["status"] != "calculated":
        return [f"  {label}: not calculated ({quantity['reason']}); unit={_literal(quantity['unit'])}"]
    return [
        f"  {label}: {quantity['decimal_display']} {_literal(quantity['unit'])} (rounded display)",
        f"    Exact: {quantity['exact_numerator']}/{quantity['exact_denominator']}",
    ]


def render_change_text(report):
    """Render endpoint_change() output, not an arbitrary report file."""
    summary = report["summary"]
    lines = [
        f"EcoEvidence {report['tool_version']} - endpoint changes", "",
        f"Data origin: {report['data_origin']}",
        f"Selected years: {report['from_year']} -> {report['to_year']}",
        "All requested countries are retained; no substitute years or filled values.",
        "Decimal displays use 28 significant digits, ROUND_HALF_EVEN; exact fractions are authoritative.",
        "", "Methodology",
    ]
    lines.extend(f"  {key}: {_literal(value)}" for key, value in report["methodology"].items())
    lines.extend([
        "", "Coverage",
        f"  Requested countries: {summary['country_count']}",
        f"  Both endpoints available: {summary['both_endpoints_available_count']}",
        f"  Absolute changes calculated: {summary['absolute_calculated_count']}",
        f"  Relative changes calculated: {summary['relative_calculated_count']}",
        f"  Endpoint status counts: {_literal(summary['endpoint_status_counts'])}",
        f"  Relative changes not calculated: {_literal(summary['relative_not_calculated_counts'])}",
        "", "Complete endpoint ledger (source cells are JSON literals)",
    ])
    for row in report["rows"]:
        lines.extend([
            f"Country {row['country_code']}",
            f"  From: {_literal(row['from'])}",
            f"  To: {_literal(row['to'])}",
            *_quantity_lines("Absolute change", row["absolute_change"]),
            *_quantity_lines("Relative change", row["relative_change_percent"]),
        ])
    lines.extend(["", *_overview_lines("Source metadata and original retrieval lineage", report["input"]),
                  "", "Interpretation and limits"])
    lines.extend(f"  {_literal(note)}" for note in report["limitations"])
    text = "\n".join(lines) + "\n"
    if len(text.encode("ascii")) > MAX_REPORT_BYTES:
        raise EvidenceError(
            f"Rendered endpoint change report exceeds the {MAX_REPORT_BYTES:,}-byte limit; no partial report is returned."
        )
    return text
