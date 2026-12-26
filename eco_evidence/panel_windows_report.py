"""Offline balanced-panel windows with their complete source coverage audit."""

from .core import MAX_BYTES, EvidenceError
from .inspection import _bounded_json
from .panel_coverage import inspect_panel_coverage
from .panel_coverage_text import render_panel_coverage_text
from .panel_windows import find_panel_windows

MAX_REPORT_BYTES = MAX_BYTES
RULES = (
    "A country needs a number for every selected indicator in every year of the window.",
    "The same countries must qualify throughout. Zero and source-flagged numbers count.",
    "A missing or unrequested cell, an omitted observation or a calendar gap breaks a run.",
    "Each window lists all countries with complete data in every year of that period.",
    "All ties for longest duration are shown. A single complete year can qualify.",
    "Each minimum counts distinct longest periods, even if several country groups qualify.",
    "Annual counts alone cannot show whether the same countries are present over time.",
    "Availability alone does not establish comparability, representativeness or suitability.",
)


def inspect_panel_windows(bundle_paths, min_countries=None):
    """Use one verified coverage ledger for the search and its evidence."""
    coverage = inspect_panel_coverage(bundle_paths)
    result = find_panel_windows(coverage["rows"], min_countries)
    report = {
        "schema_version": 1,
        "artifact_type": "panel_windows",
        "tool": coverage["tool"],
        "tool_version": coverage["tool_version"],
        "data_origin": coverage["data_origin"],
        "indicator_order": coverage["indicator_order"],
        "requested_min_countries": min_countries,
        **result,
        "rules": list(RULES),
        "coverage": coverage,
    }
    _bounded_json(report, MAX_REPORT_BYTES, "Complete panel windows report")
    return report


def render_panel_windows_text(report):
    """Put the answer first, followed by the full unchanged coverage view."""
    threshold = report["minimum_countries"]
    count = report["country_count"]
    scope = "all requested countries" if report["requested_min_countries"] is None else "specified minimum"
    lines = [
        f"EcoEvidence {report['tool_version']} - consecutive years with the same countries",
        f"Data origin: {report['data_origin']}",
        f"Indicators: {', '.join(report['indicator_order'])}",
        f"Countries required: {threshold} of {count} ({scope})",
        f"Longest run in years: {report['longest_year_count']}",
        "",
    ]
    if not report["windows"]:
        lines.append("No consecutive window meets this requirement, even for one year.")
    for window in report["windows"]:
        start, end = window["start_year"], window["end_year"]
        period = str(start) if start == end else f"{start}-{end}"
        codes = window["country_codes"]
        lines.append(f"{period}  ({len(codes)})  {', '.join(codes)}")
    lines.extend([
        "", "How does the sample size affect the longest run?",
        "Minimum countries    Longest run (years)    Tied periods",
    ])
    for row in report["by_minimum_countries"]:
        lines.append(f"{row['minimum_countries']:>17}    {row['longest_year_count']:>19}    "
                     f"{row['window_count']:>12}")
    lines.extend([
        "", "Longest qualifying run ending in each requested year",
        "End year    Complete countries that year    Consecutive years",
    ])
    for row in report["by_end_year"]:
        lines.append(f"{row['year']:>8}    {row['complete_country_count']:>28}    "
                     f"{row['longest_year_count']:>17}")
    lines.extend([
        "", *report["rules"],
        "", "Full coverage and source evidence", "",
        render_panel_coverage_text(report["coverage"]),
    ])
    text = "\n".join(lines)
    if len(text.encode("ascii")) > MAX_REPORT_BYTES:
        raise EvidenceError(
            f"Rendered panel windows report exceeds the {MAX_REPORT_BYTES:,}-byte limit. "
            "No partial report is returned."
        )
    return text
