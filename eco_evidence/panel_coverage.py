"""Read-only joint availability over the complete selected-indicator row union."""

from collections import Counter
from itertools import combinations

from . import __version__
from .core import MAX_BYTES
from .inspection import _bounded_json, _overview
from .panel import STATUSES, reconstruct_panel

MAX_REPORT_BYTES = MAX_BYTES
DEFINITIONS = {
    "row_universe": "The full outer union of country-year keys requested by any selected indicator, not a new cross-product of all countries and years. Every row is retained.",
    "complete_case": "Every selected indicator has status available at the country-year; a reported zero counts as available.",
    "jointly_requested": "Every selected indicator requested the country-year: none has status not_requested. Missing and not_returned cells still count as requested.",
    "incomplete_case": "A row that is not a complete case; at least one selected indicator is missing, not_returned, or not_requested.",
    "pair_row_universe": "Each pair uses the full selected-indicator outer union as its denominator, including rows requested only by a third indicator. Pair counts do not use a smaller pair-specific union.",
    "pair_jointly_requested": "Both indicators in this pair requested the country-year, regardless of any other selected indicator's query or availability.",
    "pair_availability": "Both, one, or neither pair indicator has status available. These three counts partition the full pair row universe; no value or status is filled in.",
    "status_patterns": "Distinct status combinations in sorted indicator order, ordered by available, missing, not_returned, not_requested on each indicator axis. Each row contributes to exactly one pattern.",
    "available": "The source returned a number, including zero.",
    "missing": "The source explicitly returned null for a requested country-year.",
    "not_returned": "The country-year was requested but absent from the complete source response.",
    "not_requested": "The country-year falls outside this indicator bundle's recorded query.",
}
LIMITATIONS = (
    "Availability is not a data-quality score, source authentication, or certification. A supplied number may be an estimate and is not independently verified by this audit.",
    "Complete cases describe this selected sample, not a recommendation to discard incomplete rows. Requested countries and years affect every coverage count.",
    "Joining by country code and year does not establish comparable definitions, time coverage, units, historical meaning, or scientific suitability.",
    "Country names, source observation flags, exact reconstructed values and units remain separate for each indicator; names are not reconciled or used as join keys.",
    "No rows are filtered, values imputed, rounded, converted, ranked, or combined into ratios. No causal effect, forecast or company-specific conclusion is inferred.",
    "Input data.csv and derived manifest summaries are not evidence. Rows and metadata are reconstructed from checksum-verified raw responses; original numeric spelling remains in those raw bytes.",
    "Manifest and raw hashes identify supplied bytes, not source signatures or independent proof of historical retrieval. Original retrieval timestamps and database update labels have different meanings.",
    "Catalog-level licensing context does not establish indicator-specific reuse permission. Review the original providers, definitions and applicable terms before redistribution.",
)


def _summary(rows, aliases):
    complete = sum(all(row[f"{alias}_status"] == "available" for alias in aliases)
                   for row in rows)
    return {
        "row_count": len(rows),
        "jointly_requested_count": sum(
            all(row[f"{alias}_status"] != "not_requested" for alias in aliases)
            for row in rows
        ),
        "complete_case_count": complete,
        "incomplete_case_count": len(rows) - complete,
        "status_counts": {
            alias: {status: sum(row[f"{alias}_status"] == status for row in rows)
                    for status in STATUSES}
            for alias in aliases
        },
    }


def inspect_panel_coverage(bundle_paths):
    """Describe joint coverage without network requests or filesystem writes."""
    panel = reconstruct_panel(bundle_paths)
    aliases = [item["alias"] for item in panel["inputs"]]
    rows = [
        {**row, "complete_case": all(row[f"{alias}_status"] == "available" for alias in aliases)}
        for row in panel["rows"]
    ]
    pairs = []
    for left, right in combinations(aliases, 2):
        availability = Counter(
            int(row[f"{left}_status"] == "available")
            + int(row[f"{right}_status"] == "available")
            for row in rows
        )
        pairs.append({
            "indicators": [left, right], "row_count": len(rows),
            "jointly_requested_count": sum(
                row[f"{left}_status"] != "not_requested"
                and row[f"{right}_status"] != "not_requested"
                for row in rows
            ),
            "both_available_count": availability[2],
            "one_available_count": availability[1],
            "neither_available_count": availability[0],
        })
    patterns = Counter(tuple(row[f"{alias}_status"] for alias in aliases) for row in rows)
    status_rank = {status: index for index, status in enumerate(STATUSES)}
    report = {
        "schema_version": 1, "artifact_type": "panel_coverage_audit",
        "tool": "eco-evidence", "tool_version": __version__,
        "data_origin": panel["coverage"]["data_origin"],
        "indicator_order": aliases,
        "inputs": {item["alias"]: _overview(item) for item in panel["inputs"]},
        "definitions": dict(DEFINITIONS), "summary": _summary(rows, aliases),
        "countries": [
            {"country_code": country,
             **_summary([row for row in rows if row["country_code"] == country], aliases)}
            for country in sorted({row["country_code"] for row in rows})
        ],
        "years": [
            {"year": year, **_summary([row for row in rows if row["year"] == year], aliases)}
            for year in sorted({row["year"] for row in rows})
        ],
        "pairs": pairs,
        "status_patterns": [
            {"statuses": dict(zip(aliases, statuses)), "row_count": patterns[statuses]}
            for statuses in sorted(patterns, key=lambda values: tuple(status_rank[value] for value in values))
        ],
        "rows": rows, "limitations": list(LIMITATIONS),
    }
    _bounded_json(report, MAX_REPORT_BYTES, "Complete panel coverage report")
    return report
