"""Complete ASCII-safe view of verified adjacent annual-mean differences."""

from .climate_differences import MAX_REPORT_BYTES
from .climate_inspection_text import _literal, _overview_lines
from .core import EvidenceError


def render_climate_differences_text(report):
    """Render annual_mean_differences() output, not an arbitrary saved report."""
    lines = [
        f"EcoEvidence {report['tool_version']} - adjacent annual-mean CO2 differences",
        "EcoEvidence-derived arithmetic; distinct from NOAA's official annual growth-rate series.",
        "Exact differences are in ppm. Source uncertainties are retained; difference uncertainty is not calculated.",
        "",
    ]
    for key in ("schema_version", "artifact_type", "tool", "data_origin"):
        lines.append(f"{key}: {_literal(report[key])}")
    lines.extend(["", "Methodology"])
    for key, value in sorted(report["methodology"].items()):
        lines.append(f"  {key}: {_literal(value)}")
    lines.extend(["", "Coverage"])
    for key, value in sorted(report["summary"].items()):
        lines.append(f"  {key}: {_literal(value)}")
    lines.extend(["", "Complete adjacent-year ledger (source cells are JSON literals)"])
    if not report["rows"]:
        lines.append("  The query contains one year, so there are no adjacent-year pairs.")
    for row in report["rows"]:
        difference = row["mean_difference"]
        lines.extend([
            f"Years {row['from']['year']} -> {row['to']['year']}",
            f"  From: {_literal(row['from'])}",
            f"  To: {_literal(row['to'])}",
            f"  Difference status: {_literal(difference['status'])}; reason: {_literal(difference['reason'])}",
        ])
        if difference["status"] == "calculated":
            lines.extend([
                f"  Mean difference: {difference['exact_decimal']} {_literal(difference['unit'])} (exact decimal)",
                f"    Exact fraction: {difference['exact_numerator']}/{difference['exact_denominator']}",
            ])
        else:
            lines.extend([
                f"  Mean difference: not calculated; unit: {_literal(difference['unit'])}",
                f"    Exact decimal: {_literal(difference['exact_decimal'])}; numerator: {_literal(difference['exact_numerator'])}; denominator: {_literal(difference['exact_denominator'])}",
            ])
        lines.append(f"  Difference uncertainty: {_literal(row['difference_uncertainty'])}")
    lines.extend(["", *_overview_lines("Source metadata, all requested years and original retrieval lineage", report["input"]),
                  "", "Interpretation and limits"])
    lines.extend(f"  {_literal(note)}" for note in report["limitations"])
    text = "\n".join(lines) + "\n"
    if len(text.encode("ascii")) > MAX_REPORT_BYTES:
        raise EvidenceError(
            f"Rendered annual-mean differences exceed the {MAX_REPORT_BYTES:,}-byte limit; no partial report is returned."
        )
    return text
