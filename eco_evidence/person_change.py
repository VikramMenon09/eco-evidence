"""Exact changes in constant-price GDP per person from two WDI archives."""

from decimal import localcontext

from . import __version__, change
from .archive import read_bundle
from .change_text import _quantity_lines
from .core import EvidenceError, MAX_BYTES
from .inspection import _bounded_json, _literal, _overview, _overview_lines
from .study import PER_PERSON_UNIT, REQUIRED_CODES

MAX_REPORT_BYTES = MAX_BYTES
LIMITATIONS = (
    "The calculations do not independently validate the accuracy or quality of the source values or estimates.",
    "GDP per person is derived from constant-price domestic output and population. "
    "It does not measure household income, purchasing power or company performance.",
    "The two series can have different retrieval dates, revisions, definitions and source flags. "
    "Matching country codes and years alone does not ensure consistency.",
    *change.LIMITATIONS[1:],
)


def _methodology():
    return {
        **change._methodology(),
        "row_universe": "All countries in the common query, sorted by country code. Both source rows are retained for each selected year.",
        "gdp_per_person": "NY.GDP.MKTP.KD / SP.POP.TOTL for the same country and year. Missing or omitted inputs and zero population prevent calculation. Reasons are joined in GDP then population order.",
        "absolute_change": "to.gdp_per_person - from.gdp_per_person in constant 2015 US$ per person when both ratios are available.",
        "relative_change_percent": "100 * absolute_change / from.gdp_per_person, in %. An unavailable ratio gives endpoint_unavailable for both changes. Otherwise a zero initial ratio gives zero_baseline for relative change only.",
        "arithmetic_scope": "Use exact fractions for ratios and changes. Round only for display. Any negative or out-of-bounds selected source operand rejects the report, even if another input is unavailable.",
        "summary_counts": "Each endpoint counts calculated and unavailable ratios across all countries. Both-endpoints-available equals absolute-calculated. Relative-calculated plus the two mutually exclusive reasons for unavailable relative change equals country_count.",
    }


def _endpoint(indexed, country, year):
    sources = {alias: rows[country, year] for alias, rows in indexed.items()}
    values = {}
    reasons = []
    for alias, source in sources.items():
        value = change._operand(source)
        if value is None:
            reasons.append(f"{alias}_{source['status']}")
        elif value < 0:
            raise EvidenceError(f"Negative {alias} is outside the supported domain: {country} {year}.")
        values[alias] = value
    if values["population"] == 0:
        reasons.append("population_zero")
    if reasons:
        ratio = None
        quantity = change._not_calculated(";".join(reasons), PER_PERSON_UNIT)
    else:
        ratio = values["gdp"] / values["population"]
        quantity = change._calculated(ratio, PER_PERSON_UNIT)
    return {"country_code": country, "year": year, **sources, "gdp_per_person": quantity}, ratio


def _country_change(indexed, country, from_year, to_year):
    before, start = _endpoint(indexed, country, from_year)
    after, end = _endpoint(indexed, country, to_year)
    if start is None or end is None:
        absolute = change._not_calculated("endpoint_unavailable", PER_PERSON_UNIT)
        relative = change._not_calculated("endpoint_unavailable", "%")
    else:
        difference = end - start
        absolute = change._calculated(difference, PER_PERSON_UNIT)
        relative = (change._not_calculated("zero_baseline", "%") if start == 0
                    else change._calculated(difference / start * 100, "%"))
    return {"country_code": country, "from": before, "to": after,
            "absolute_change": absolute, "relative_change_percent": relative}


def _summary(rows):
    absolute_count = sum(row["absolute_change"]["status"] == "calculated" for row in rows)
    return {
        "country_count": len(rows),
        "both_endpoints_available_count": absolute_count,
        "absolute_calculated_count": absolute_count,
        "relative_calculated_count": sum(row["relative_change_percent"]["status"] == "calculated" for row in rows),
        "endpoint_status_counts": {
            endpoint: {status: sum(row[endpoint]["gdp_per_person"]["status"] == status for row in rows)
                       for status in ("calculated", "not_calculated")}
            for endpoint in ("from", "to")
        },
        "relative_not_calculated_counts": {
            reason: sum(row["relative_change_percent"]["reason"] == reason for row in rows)
            for reason in ("endpoint_unavailable", "zero_baseline")
        },
    }


def person_change(gdp_path, population_path, from_year, to_year):
    """Compare two selected years without network requests or archive writes."""
    if type(from_year) is not int or type(to_year) is not int:
        raise EvidenceError("Endpoint years must be integers, not Boolean values or strings.")
    if from_year >= to_year:
        raise EvidenceError("Endpoint years must be distinct and ascending: from_year < to_year.")
    # Isolate Decimal formatting during reconstruction as well as final display.
    with localcontext(change._decimal_context()):
        archives = {"gdp": read_bundle(gdp_path), "population": read_bundle(population_path)}
    query = archives["gdp"]["query"]
    origin = archives["gdp"]["provenance"]["data_origin"]
    indexed = {}
    for alias, archive in archives.items():
        other = archive["query"]
        if other.indicator != REQUIRED_CODES[alias]:
            raise EvidenceError(f"The {alias} input must contain reviewed indicator {REQUIRED_CODES[alias]}.")
        if (other.countries, other.start_year, other.end_year) != (query.countries, query.start_year, query.end_year):
            raise EvidenceError("Both inputs must have exactly the same countries and year window.")
        if archive["provenance"]["data_origin"] != origin:
            raise EvidenceError("Both inputs must have the same data origin.")
        indexed[alias] = {(row["country_code"], row["year"]): row for row in archive["rows"]}
    if not query.start_year <= from_year < to_year <= query.end_year:
        raise EvidenceError("Both endpoint years must be within the common recorded query.")
    rows = [_country_change(indexed, country, from_year, to_year) for country in sorted(query.countries)]
    report = {
        "schema_version": 1, "artifact_type": "gdp_per_person_change_report",
        "tool": "eco-evidence", "tool_version": __version__, "data_origin": origin,
        "from_year": from_year, "to_year": to_year,
        "inputs": {alias: _overview(item) for alias, item in archives.items()},
        "methodology": _methodology(), "summary": _summary(rows),
        "rows": rows, "limitations": list(LIMITATIONS),
    }
    _bounded_json(report, MAX_REPORT_BYTES, "Complete GDP per person change report")
    return report


def format_person_change(report):
    """Render a complete person_change() result with source text escaped."""
    summary = report["summary"]
    lines = [
        f"EcoEvidence {report['tool_version']} - GDP per person changes", "",
        f"Data origin: {report['data_origin']}",
        f"Selected years: {report['from_year']} -> {report['to_year']}",
        "Exact fractions are authoritative. Decimal displays use 28 significant digits, ROUND_HALF_EVEN.",
        "", "Coverage",
        f"  Requested countries: {summary['country_count']}",
        f"  Both endpoints available: {summary['both_endpoints_available_count']}",
        f"  Absolute changes calculated: {summary['absolute_calculated_count']}",
        f"  Relative changes calculated: {summary['relative_calculated_count']}",
        f"  Endpoint status counts: {_literal(summary['endpoint_status_counts'])}",
        f"  Relative changes not calculated: {_literal(summary['relative_not_calculated_counts'])}",
        "", "GDP per person by country",
    ]
    for row in report["rows"]:
        lines.append(f"Country {row['country_code']}")
        for key in ("from", "to"):
            endpoint = row[key]
            lines.extend(_quantity_lines(f"{endpoint['year']} GDP per person", endpoint["gdp_per_person"]))
            lines.append(f"    GDP: {_literal(endpoint['gdp'])}")
            lines.append(f"    Population: {_literal(endpoint['population'])}")
        lines.extend(_quantity_lines("Absolute change", row["absolute_change"]))
        lines.extend(_quantity_lines("Relative change", row["relative_change_percent"]))
    lines.extend(["", "Methodology"])
    lines.extend(f"  {key}: {_literal(value)}" for key, value in report["methodology"].items())
    for alias, overview in report["inputs"].items():
        lines.extend(["", *_overview_lines(f"Source metadata and retrieval lineage ({alias})", overview)])
    lines.extend(["", "Interpretation and limits"])
    lines.extend(f"  {_literal(note)}" for note in report["limitations"])
    text = "\n".join(lines) + "\n"
    if len(text.encode("ascii")) > MAX_REPORT_BYTES:
        raise EvidenceError(f"Rendered GDP per person change report exceeds the {MAX_REPORT_BYTES:,}-byte limit; no partial report is returned.")
    return text
