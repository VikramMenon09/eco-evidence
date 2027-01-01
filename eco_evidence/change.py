"""Exact, read-only change between two selected years of one source archive."""

from decimal import (Clamped, Context, Decimal, DecimalException, DivisionByZero,
                     InvalidOperation, Overflow, ROUND_HALF_EVEN, Subnormal,
                     Underflow, localcontext)
from fractions import Fraction

from . import __version__
from .archive import read_bundle
from .core import EvidenceError, MAX_BYTES
from .inspection import _bounded_json, _overview
from .registry import get_indicator

MAX_REPORT_BYTES = MAX_BYTES
MAX_COEFFICIENT_DIGITS = 256
MIN_EXPONENT = -100
MAX_EXPONENT = 100
PRECISION = 28
# These are display-context bounds, not new source-value eligibility limits.
# A 256-digit operand in the supported magnitude range has a decimal exponent
# no smaller than -355. Differences and percent ratios fit comfortably here.
DISPLAY_MIN_EXPONENT = -1000
DISPLAY_MAX_EXPONENT = 1000
SOURCE_STATUSES = ("available", "missing", "not_returned")
RELATIVE_REASONS = ("endpoint_unavailable", "zero_baseline", "negative_baseline")
LIMITATIONS = (
    "This is mathematical endpoint arithmetic, not a data-quality certification. Available values, including negative values and source estimates, are not independently validated as economically or scientifically appropriate.",
    "Only the selected years are compared. No intermediate path, annualized growth, trend, interpolation, causal effect, forecast, ranking or company-specific conclusion is inferred.",
    "Country codes identify rows; retained source names, definitions, flags and units do not establish historical comparability or suitability for a research question.",
    "Input data.csv and derived manifest summaries are not evidence. Values and metadata are reconstructed from checksum-verified archived raw responses; original numeric spelling remains in those raw bytes.",
    "Manifest and raw hashes identify supplied bytes, not source signatures or proof of authenticity or historical retrieval. Database update labels and original retrieval timestamps have different meanings.",
    "Catalog-level licensing context does not establish indicator-specific reuse permission. Review original provider definitions and applicable terms before redistribution.",
)


def _decimal_context():
    # Specify every setting so neither the ambient context nor a modified
    # decimal.DefaultContext can change source spelling or rounded displays.
    return Context(prec=PRECISION, rounding=ROUND_HALF_EVEN,
                   Emin=DISPLAY_MIN_EXPONENT, Emax=DISPLAY_MAX_EXPONENT,
                   capitals=1, clamp=0, flags=[],
                   traps=[InvalidOperation, DivisionByZero, Overflow,
                          Underflow, Subnormal, Clamped])


def _operand(row):
    if row["status"] != "available":
        return None
    where = f"{row['country_code']} {row['year']}"
    try:
        number = Decimal(row["value"])
    except DecimalException as exc:
        raise EvidenceError(f"Endpoint value cannot be represented as a finite decimal: {where}.") from exc
    if not number.is_finite():
        raise EvidenceError(f"Endpoint value must be a finite decimal: {where}.")
    if len(number.as_tuple().digits) > MAX_COEFFICIENT_DIGITS:
        raise EvidenceError(f"Endpoint operand exceeds the {MAX_COEFFICIENT_DIGITS}-digit coefficient limit: {where}.")
    if not number.is_zero() and not MIN_EXPONENT <= number.adjusted() <= MAX_EXPONENT:
        raise EvidenceError(f"Endpoint operand exceeds the supported adjusted-exponent range [{MIN_EXPONENT}, {MAX_EXPONENT}]: {where}.")
    # A zero with an extreme recorded exponent has no magnitude. Avoid any
    # exponent expansion while preserving its original spelling in the row.
    return Fraction(0) if number.is_zero() else Fraction(number)


def _not_calculated(reason, unit):
    return {"status": "not_calculated", "reason": reason,
            "exact_numerator": None, "exact_denominator": None,
            "decimal_display": None, "unit": unit}


def _calculated(value, unit):
    try:
        with localcontext(_decimal_context()):
            numerator, denominator = Decimal(value.numerator), Decimal(value.denominator)
            display = str(numerator / denominator)
    except DecimalException as exc:
        raise EvidenceError("Endpoint result exceeds the supported decimal display range.") from exc
    return {"status": "calculated", "reason": None,
            # A 640-digit int-to-string limit can be configured in Python.
            # Four bounded operands can exceed it. Decimal conversion is exact.
            "exact_numerator": format(numerator, "f"),
            "exact_denominator": format(denominator, "f"),
            "decimal_display": display, "unit": unit}


def _methodology():
    return {
        "row_universe": "Every country in the archive's recorded query, sorted by country code, with both selected source rows retained regardless of availability.",
        "endpoint_selection": "Use exactly from_year and to_year within the recorded query. No nearest-year, intermediate-year or other-year substitution is permitted.",
        "absolute_change": "to.value - from.value when both endpoints are available. Differences in percentage shares use percentage points. Other measures retain their source units.",
        "relative_change_percent": "(to.value - from.value) / from.value * 100, in %, only when both endpoints are available and from.value is positive. Missing or omitted endpoints take reason endpoint_unavailable; otherwise a zero start takes zero_baseline and a negative start takes negative_baseline.",
        "numeric_representation": {
            "authoritative": "exact_numerator / exact_denominator",
            "decimal_display_significant_digits": PRECISION,
            "decimal_display_rounding": "ROUND_HALF_EVEN",
            "decimal_display_is_authoritative": False,
            "display_context_adjusted_exponent_range": [DISPLAY_MIN_EXPONENT, DISPLAY_MAX_EXPONENT],
        },
        "numeric_limits": {
            "max_coefficient_digits": MAX_COEFFICIENT_DIGITS,
            "min_adjusted_exponent": MIN_EXPONENT,
            "max_adjusted_exponent": MAX_EXPONENT,
            "zero_magnitude_policy": "Zero bypasses the adjusted-exponent limit, but its parsed Decimal coefficient remains subject to the digit limit.",
            "selected_available_endpoints_only": True,
        },
        "arithmetic_scope": "Exact rational arithmetic from parsed Decimal values; no source values are rounded, coerced to binary floats, filtered for their economic domain, or altered. An out-of-bounds selected available operand fails the whole report even if its other endpoint is unavailable.",
        "chronology": "from_year < to_year orders the requested observation periods only. Retrieval timestamps, database update labels and archive export times do not establish observation or revision chronology.",
        "summary_counts": "Counts use requested countries. Both-endpoints-available equals absolute-calculated. Relative-calculated plus the three mutually exclusive not-calculated reasons equals country_count. Each endpoint's three status counts also sum to country_count.",
    }


def endpoint_change(bundle_path, from_year, to_year):
    """Compare exact selected endpoints, without network calls or file writes."""
    if type(from_year) is not int or type(to_year) is not int:
        raise EvidenceError("Endpoint years must be integers, not Boolean values or strings.")
    if from_year >= to_year:
        raise EvidenceError("Endpoint years must be distinct and ascending: from_year < to_year.")
    # collect() formats Decimal source values with str(); isolate capitals there
    # as well as when displaying computed results. All archive validation stays
    # in the shared loader, including rows outside the chosen endpoints.
    with localcontext(_decimal_context()):
        archive = read_bundle(bundle_path)
        query = archive["query"]
        if not query.start_year <= from_year < to_year <= query.end_year:
            raise EvidenceError("Both endpoint years must be within the archive's recorded query.")
        indexed = {(row["country_code"], row["year"]): row for row in archive["rows"]}
        indicator = get_indicator(query.indicator)
        unit = "percentage points" if indicator.percentage_share else indicator.unit
        rows = []
        for country in sorted(query.countries):
            before = dict(indexed[(country, from_year)])
            after = dict(indexed[(country, to_year)])
            start, end = _operand(before), _operand(after)
            if start is None or end is None:
                absolute = _not_calculated("endpoint_unavailable", unit)
                relative = _not_calculated("endpoint_unavailable", "%")
            else:
                difference = end - start
                absolute = _calculated(difference, unit)
                if start == 0:
                    relative = _not_calculated("zero_baseline", "%")
                elif start < 0:
                    relative = _not_calculated("negative_baseline", "%")
                else:
                    relative = _calculated(difference / start * 100, "%")
            rows.append({"country_code": country, "from": before, "to": after,
                         "absolute_change": absolute, "relative_change_percent": relative})
    absolute_count = sum(row["absolute_change"]["status"] == "calculated" for row in rows)
    report = {
        "schema_version": 1, "artifact_type": "endpoint_change_report",
        "tool": "eco-evidence", "tool_version": __version__,
        "data_origin": archive["provenance"]["data_origin"],
        "from_year": from_year, "to_year": to_year,
        "input": _overview(archive), "methodology": _methodology(),
        "summary": {
            "country_count": len(rows),
            "both_endpoints_available_count": absolute_count,
            "absolute_calculated_count": absolute_count,
            "relative_calculated_count": sum(row["relative_change_percent"]["status"] == "calculated" for row in rows),
            "endpoint_status_counts": {
                endpoint: {status: sum(row[endpoint]["status"] == status for row in rows)
                           for status in SOURCE_STATUSES}
                for endpoint in ("from", "to")
            },
            "relative_not_calculated_counts": {
                reason: sum(row["relative_change_percent"]["reason"] == reason for row in rows)
                for reason in RELATIVE_REASONS
            },
        },
        "rows": rows, "limitations": list(LIMITATIONS),
    }
    _bounded_json(report, MAX_REPORT_BYTES, "Complete endpoint change report")
    return report
