"""Exact, read-only differences between adjacent archived annual CO2 means."""

from fractions import Fraction

from . import __version__
from .climate_inspection import inspect_climate_bundle
from .core import EvidenceError, MAX_BYTES
from .inspection import _bounded_json

MAX_REPORT_BYTES = MAX_BYTES
SOURCE_STATUSES = ("available", "not_returned")
LIMITATIONS = (
    "This derived difference of annual means is not NOAA's official annual growth-rate series, an emissions rate, a significance test, a trend estimate, or a company or country estimate.",
    "No relative percent change, uncertainty propagation, interpolation, forecasting, or aggregation over missing pairs is performed. Available identifies a source value, not an independent validation of its scientific suitability.",
    "Original annual-mean uncertainty tokens are retained in each endpoint. They are not confidence bounds; no independence assumption or joint uncertainty model is supplied for a difference, including when a source uncertainty is zero.",
    "Source records may be revised. The source file-creation label has no timezone and differs from the archived retrieval timestamp; neither is replaced by this report's generation time.",
    "Source metadata and attribution describe the archived NOAA product. This derived report is EcoEvidence output and does not claim NOAA endorsement; synthetic_fixture values remain invented test data.",
)


def _exact_decimal(value):
    """Format a terminating rational using integers only, without rounding."""
    if not value:
        return "0"
    denominator = value.denominator
    twos = fives = 0
    while denominator % 2 == 0:
        denominator //= 2
        twos += 1
    while denominator % 5 == 0:
        denominator //= 5
        fives += 1
    if denominator != 1:
        raise EvidenceError("Annual-mean difference does not have a terminating exact decimal.")
    places = max(twos, fives)
    coefficient = abs(value.numerator) * 2 ** (places - twos) * 5 ** (places - fives)
    digits = str(coefficient)
    if places:
        digits = digits.zfill(places + 1)
        digits = (digits[:-places] + "." + digits[-places:]).rstrip("0").rstrip(".")
    return ("-" if value < 0 else "") + digits


def _mean_difference(before, after):
    result = {"status": "not_calculated", "reason": "endpoint_unavailable",
              "exact_numerator": None, "exact_denominator": None,
              "exact_decimal": None, "unit": "ppm"}
    if before["status"] == after["status"] == "available":
        value = Fraction(after["co2_mean"]) - Fraction(before["co2_mean"])
        result.update({"status": "calculated", "reason": None,
                       "exact_numerator": str(value.numerator),
                       "exact_denominator": str(value.denominator),
                       "exact_decimal": _exact_decimal(value)})
    return result


def _methodology():
    return {
        "calculation": "For each available adjacent pair, subtract the earlier annual mean from the later annual mean: to.co2_mean - from.co2_mean, in ppm.",
        "adjacency": "Retain every pair of consecutive calendar years in the archive's recorded query, in ascending order. Never use a nearby available year or an observation outside that query.",
        "exact_arithmetic": "Source plain-decimal tokens are converted directly to exact reduced rational values. The signed numerator, positive denominator and canonical plain decimal are exact; no binary floats, Decimal arithmetic, rounding or ambient numeric context is used.",
        "missingness": "Calculate only when both endpoint statuses are available. Otherwise retain the complete pair with endpoint_unavailable and null numeric results; never bridge a gap.",
        "uncertainty": "Retain original per-year uncertainty tokens. Difference uncertainty is always not_calculated with joint_uncertainty_not_provided; no confidence-bound interpretation or independence assumption is made.",
        "source_basis": "The complete requested-year ledger and source metadata are reconstructed from checksum-verified archived NOAA raw text with the shared strict climate reader. Source parsed_coverage covers the full archived file, including years outside the query. Input data.csv, derived manifest summaries and attribution files are not read as evidence.",
        "lineage": "Retain the original manifest hash, raw hash, source URL, archived retrieval timestamp, source file-creation label and supplied data_origin. Hashes identify bytes, not NOAA signatures or independent authentication of origin or historical retrieval.",
        "product_distinction": "NOAA's official annual growth rate uses seasonal-cycle-adjusted December/January averages around consecutive January 1 values, a different calculation from subtracting annual means. See https://gml.noaa.gov/ccgg/trends/gl_gr.html .",
    }


def annual_mean_differences(bundle_path):
    """Return every adjacent-year pair without network calls or archive writes."""
    overview = inspect_climate_bundle(bundle_path)["bundle"]
    source_rows = overview["rows"]
    rows = []
    for before, after in zip(source_rows, source_rows[1:]):
        rows.append({
            "from": dict(before), "to": dict(after),
            "mean_difference": _mean_difference(before, after),
            "difference_uncertainty": {"status": "not_calculated",
                                       "reason": "joint_uncertainty_not_provided",
                                       "value": None, "unit": "ppm"},
        })
    calculated = sum(row["mean_difference"]["status"] == "calculated" for row in rows)
    report = {
        "schema_version": 1, "artifact_type": "climate_annual_mean_differences",
        "tool": "eco-evidence", "tool_version": __version__,
        "data_origin": overview["data_origin"], "input": overview,
        "methodology": _methodology(),
        "summary": {
            "requested_year_count": len(source_rows), "interval_count": len(rows),
            "calculated_count": calculated, "not_calculated_count": len(rows) - calculated,
            "endpoint_status_counts": {
                endpoint: {status: sum(row[endpoint]["status"] == status for row in rows)
                           for status in SOURCE_STATUSES}
                for endpoint in ("from", "to")
            },
        },
        "rows": rows, "limitations": list(LIMITATIONS),
    }
    _bounded_json(report, MAX_REPORT_BYTES, "Complete climate annual-mean differences report")
    return report
