"""Read-only NOAA archive inspection and explicit baseline-to-bundle comparison.

The shared climate reader enforces the original series, units and method. Values
are exact source tokens; comparisons identify changes without subtracting them.
"""

from copy import deepcopy
from decimal import Decimal

from . import __version__
from .climate import read_climate_bundle
from .core import EvidenceError, MAX_BYTES, digest
from .inspection import _bounded_json

MAX_REPORT_BYTES = MAX_BYTES
NUMERIC_FIELDS = ("co2_mean", "co2_uncertainty")
ROW_FIELDS = (*NUMERIC_FIELDS, "status")
RAW_FIELDS = ("url", "sha256", "retrieved_at", "byte_count")
POLICIES = {
    "inspection_basis": "Requested-year rows and source metadata are reconstructed from checksum-verified archived NOAA raw text using the same strict parser as climate export.",
    "input_data_policy": "Input data.csv, derived manifest summaries, and attribution files are not read as evidence or authenticated by this inspection.",
    "lineage_policy": "Manifest and raw hashes identify the supplied bytes, not NOAA signatures or independent authentication of an origin label or historical retrieval.",
    "source_update_semantics": "The source file-creation label has no timezone and is distinct from the archived retrieval timestamp. Neither label establishes the chronology of a comparison.",
    "comparison_scope": "Row comparisons cover only the identical requested query. Source parsed_coverage and raw hashes cover the full archived file, including years outside that query; full-source validation still applies.",
    "numeric_change_definition": "For each mean or uncertainty field, both rows must be available and exact Decimal values unequal. Availability transitions are counted separately, not as numeric changes.",
    "representation_change_definition": "For each mean or uncertainty field, both rows must be available with equal Decimal values but different original numeric tokens. Such a change is representation-only for that field.",
    "interpretation": "Baseline-to-bundle direction is chosen by the caller. No chronology, trend, significance, causal effect, arithmetic difference, or uncertainty of a difference is inferred. Available means reported in the archived source; absent requested years remain not_returned.",
}


def _overview(archive):
    snapshot = archive["snapshot"]
    rows = deepcopy(archive["rows"])
    return {
        "query": archive["query"].as_dict(), "data_origin": snapshot.origin,
        "original_manifest_sha256": archive["original_manifest_sha256"],
        "source": deepcopy(archive["source"]), "row_count": len(rows),
        "counts": {status: sum(row["status"] == status for row in rows)
                   for status in ("available", "not_returned")},
        "rows": rows,
        "raw_source": {"url": snapshot.url, "sha256": digest(snapshot.body),
                       "retrieved_at": snapshot.retrieved_at, "byte_count": len(snapshot.body)},
    }


def _comparison(baseline, bundle):
    if baseline["query"] != bundle["query"]:
        raise EvidenceError("Baseline and bundle must have exactly the same canonical climate query.")
    if baseline["data_origin"] != bundle["data_origin"]:
        raise EvidenceError("Baseline and bundle must have the same climate data origin; synthetic and NOAA-labeled archives cannot be compared.")
    old_rows = {row["year"]: row for row in baseline["rows"]}
    new_rows = {row["year"]: row for row in bundle["rows"]}
    if old_rows.keys() != new_rows.keys():
        raise EvidenceError("Reconstructed climate rows do not match the common query.")
    field_counts = dict.fromkeys(ROW_FIELDS, 0)
    numeric_counts = dict.fromkeys(NUMERIC_FIELDS, 0)
    representation_counts = dict.fromkeys(NUMERIC_FIELDS, 0)
    changes = []
    for year in sorted(old_rows):
        before, after = old_rows[year], new_rows[year]
        fields = {field: {"baseline": before[field], "bundle": after[field]}
                  for field in ROW_FIELDS if before[field] != after[field]}
        if not fields:
            continue
        numeric = dict.fromkeys(NUMERIC_FIELDS, False)
        representation = dict.fromkeys(NUMERIC_FIELDS, False)
        if before["status"] == after["status"] == "available":
            for field in NUMERIC_FIELDS:
                numeric[field] = Decimal(before[field]) != Decimal(after[field])
                representation[field] = not numeric[field] and before[field] != after[field]
                numeric_counts[field] += int(numeric[field])
                representation_counts[field] += int(representation[field])
        for field in fields:
            field_counts[field] += 1
        changes.append({"year": year, "fields": fields,
                        "numeric_value_changed": numeric,
                        "value_representation_changed": representation})
    old_source, new_source = baseline["source"], bundle["source"]
    metadata_changes = [
        {"field": "source." + field,
         "baseline": deepcopy(old_source.get(field)), "bundle": deepcopy(new_source.get(field))}
        for field in sorted(old_source.keys() | new_source.keys())
        if old_source.get(field) != new_source.get(field)
    ]
    old_raw, new_raw = baseline["raw_source"], bundle["raw_source"]
    raw_changes = [{"field": field, "baseline": old_raw[field], "bundle": new_raw[field]}
                   for field in RAW_FIELDS if old_raw[field] != new_raw[field]]
    return {
        "direction": "baseline_to_bundle", "chronology_inferred": False,
        "baseline": baseline, "row_count": len(old_rows), "changed_row_count": len(changes),
        "row_field_change_counts": field_counts, "numeric_value_change_counts": numeric_counts,
        "representation_change_counts": representation_counts,
        "availability_change_count": field_counts["status"], "row_changes": changes,
        "metadata_change_count": len(metadata_changes), "metadata_changes": metadata_changes,
        "source_file_creation_changed": old_source["source_file_creation"] != new_source["source_file_creation"],
        "raw_source_field_change_count": len(raw_changes), "raw_source_changes": raw_changes,
        "raw_body_changed": old_raw["sha256"] != new_raw["sha256"],
        "retrieval_timestamp_changed": old_raw["retrieved_at"] != new_raw["retrieved_at"],
        "original_manifest_changed": baseline["original_manifest_sha256"] != bundle["original_manifest_sha256"],
    }


def inspect_climate_bundle(bundle_path, baseline_path=None):
    """Return a complete bounded report, with no network calls or file writes."""
    bundle = _overview(read_climate_bundle(bundle_path))
    report = {
        "schema_version": 1, "artifact_type": "climate_inspection",
        "tool": "eco-evidence", "tool_version": __version__, "policies": dict(POLICIES),
        "bundle": bundle, "comparison": None,
    }
    if baseline_path is not None:
        baseline = _overview(read_climate_bundle(baseline_path))
        report["comparison"] = _comparison(baseline, bundle)
    _bounded_json(report, MAX_REPORT_BYTES, "Complete climate inspection report")
    return report
