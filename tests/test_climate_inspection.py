"""Read-only climate inspection tests; constructed observations are invented."""

from collections import Counter
from copy import deepcopy
from decimal import Inexact, Rounded, localcontext
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import eco_evidence.climate as climate_module
from eco_evidence import __version__
from eco_evidence.climate import (ClimateQuery, ClimateSnapshot, SOURCE_URL,
                                  export_climate, read_climate_bundle)
from eco_evidence.climate_inspection import inspect_climate_bundle
from eco_evidence.core import EvidenceError, digest
from test_climate import CREATION, REVISION, file_snapshot, read_json, synthetic_body


ROOT = Path(__file__).resolve().parents[1]
BASE_STAMP = "2026-11-29T14:00:00Z"
SELECTED_STAMP = "2026-11-28T14:00:00Z"
SMALLER_MEAN = "400.1234567890123456789012345678901"
LARGER_MEAN = "400.1234567890123456789012345678902"
SMALLER_UNC = "0.2000000000000000000000000000001"
LARGER_UNC = "0.2000000000000000000000000000002"
BASE_ROWS = (
    "1979 399.00 0.03\n"
    f"1980 {SMALLER_MEAN} 0.10\n"
    f"1981 401.00 {SMALLER_UNC}\n"
    "1982 000402.000 00.000\n"
    "1984 404.00 0.25\n"
    "1985 405.00 0.500\n"
    "1987 407.00 0.75\n"
)
SELECTED_ROWS = (
    "1979 399.99 0.03\n"
    f"1980 {LARGER_MEAN} 0.10\n"
    f"1981 401.00 {LARGER_UNC}\n"
    "1982 402.0 0.0\n"
    "1983 403.00 0.300\n"
    "1985 405.00 0.50\n"
    "1987 407.00 0.75\n"
)


def build_fixture(directory, body, *, query=None, retrieved_at=BASE_STAMP):
    snapshot = ClimateSnapshot(SOURCE_URL, body, retrieved_at, "synthetic_fixture")
    with patch.object(climate_module, "_fetch_snapshot", return_value=snapshot), \
         patch.object(climate_module, "utc_now", return_value="2026-11-29T15:00:00Z"):
        export_climate(query or ClimateQuery(1980, 1986), directory)
    return Path(directory)


def replace_raw(directory, body):
    """Update invented raw bytes and their hash to reach source validation."""
    manifest = read_json(directory / "provenance.json")
    (directory / manifest["raw_sources"][0]["file"]).write_bytes(body)
    manifest["raw_sources"][0]["sha256"] = digest(body)
    (directory / "provenance.json").write_text(json.dumps(manifest), encoding="utf-8")


class ClimateInspectionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="eco-climate-inspection-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.baseline = build_fixture(self.root / "baseline", synthetic_body(BASE_ROWS))
        self.bundle = build_fixture(self.root / "bundle", synthetic_body(SELECTED_ROWS),
                                    retrieved_at=SELECTED_STAMP)

    def test_selected_overview_retains_all_requested_rows_and_full_source_coverage(self):
        report = inspect_climate_bundle(self.baseline)
        overview = report["bundle"]
        self.assertEqual(report["schema_version"], 1)
        self.assertEqual(report["artifact_type"], "climate_inspection")
        self.assertEqual(report["tool"], "eco-evidence")
        self.assertEqual(report["tool_version"], __version__)
        self.assertIsNone(report["comparison"])
        self.assertEqual(overview["query"], {"series": "co2_global_annual", "start_year": 1980, "end_year": 1986})
        self.assertEqual(overview["row_count"], 7)
        self.assertEqual(overview["counts"], {"available": 5, "not_returned": 2})
        self.assertEqual([row["year"] for row in overview["rows"]], list(range(1980, 1987)))
        self.assertEqual(overview["rows"][0], {
            "year": 1980, "co2_mean": SMALLER_MEAN, "co2_uncertainty": "0.10",
            "unit": "ppm", "status": "available", "spatial_scope": "global_marine_surface",
            "data_origin": "synthetic_fixture",
        })
        self.assertEqual(overview["rows"][3], {
            "year": 1983, "co2_mean": "", "co2_uncertainty": "",
            "unit": "ppm", "status": "not_returned", "spatial_scope": "global_marine_surface",
            "data_origin": "synthetic_fixture",
        })
        self.assertEqual(overview["rows"][2]["co2_mean"], "000402.000")
        self.assertEqual(overview["rows"][2]["co2_uncertainty"], "00.000")
        self.assertEqual(overview["source"]["parsed_coverage"],
                         {"start_year": 1979, "end_year": 1987, "row_count": 7})
        self.assertEqual(json.loads(json.dumps(report)), report)
        self.assertEqual(report, inspect_climate_bundle(self.baseline))

    def test_exact_numeric_and_representation_counts_are_separate_for_each_measure(self):
        comparison = inspect_climate_bundle(self.bundle, self.baseline)["comparison"]
        self.assertEqual(comparison["direction"], "baseline_to_bundle")
        self.assertFalse(comparison["chronology_inferred"])
        self.assertEqual(comparison["row_count"], 7)
        self.assertEqual(comparison["changed_row_count"], 6)
        self.assertEqual(comparison["row_field_change_counts"],
                         {"co2_mean": 4, "co2_uncertainty": 5, "status": 2})
        self.assertEqual(comparison["numeric_value_change_counts"],
                         {"co2_mean": 1, "co2_uncertainty": 1})
        self.assertEqual(comparison["representation_change_counts"],
                         {"co2_mean": 1, "co2_uncertainty": 2})
        self.assertEqual(comparison["availability_change_count"], 2)
        self.assertEqual([row["year"] for row in comparison["row_changes"]], list(range(1980, 1986)))
        indexed = {row["year"]: row for row in comparison["row_changes"]}
        self.assertEqual(indexed[1980]["fields"], {
            "co2_mean": {"baseline": SMALLER_MEAN, "bundle": LARGER_MEAN},
        })
        self.assertEqual(indexed[1980]["numeric_value_changed"],
                         {"co2_mean": True, "co2_uncertainty": False})
        self.assertEqual(indexed[1981]["fields"], {
            "co2_uncertainty": {"baseline": SMALLER_UNC, "bundle": LARGER_UNC},
        })
        self.assertEqual(indexed[1981]["numeric_value_changed"],
                         {"co2_mean": False, "co2_uncertainty": True})
        self.assertEqual(indexed[1982]["value_representation_changed"],
                         {"co2_mean": True, "co2_uncertainty": True})
        self.assertEqual(indexed[1985]["value_representation_changed"],
                         {"co2_mean": False, "co2_uncertainty": True})
        self.assertEqual(indexed[1983]["fields"]["status"],
                         {"baseline": "not_returned", "bundle": "available"})
        self.assertEqual(indexed[1984]["fields"]["status"],
                         {"baseline": "available", "bundle": "not_returned"})
        for year in (1983, 1984):
            self.assertEqual(indexed[year]["numeric_value_changed"],
                             {"co2_mean": False, "co2_uncertainty": False})
            self.assertEqual(indexed[year]["value_representation_changed"],
                             {"co2_mean": False, "co2_uncertainty": False})
        self.assertEqual(float(SMALLER_MEAN), float(LARGER_MEAN))
        self.assertEqual(float(SMALLER_UNC), float(LARGER_UNC))
        with localcontext() as context:
            context.prec = 1
            context.Emax = 1
            context.Emin = -1
            context.traps[Inexact] = True
            context.traps[Rounded] = True
            self.assertEqual(inspect_climate_bundle(self.bundle, self.baseline)["comparison"], comparison)
            self.assertFalse(any(context.flags.values()))

    def test_unchanged_creation_label_does_not_hide_values_or_infer_chronology(self):
        report = inspect_climate_bundle(self.bundle, self.baseline)
        comparison = report["comparison"]
        self.assertFalse(comparison["source_file_creation_changed"])
        self.assertEqual(comparison["metadata_changes"], [])
        self.assertEqual(comparison["metadata_change_count"], 0)
        self.assertEqual(report["bundle"]["source"]["source_file_creation"], CREATION)
        self.assertEqual(report["bundle"]["raw_source"]["retrieved_at"], SELECTED_STAMP)
        self.assertEqual(comparison["baseline"]["raw_source"]["retrieved_at"], BASE_STAMP)
        self.assertTrue(comparison["retrieval_timestamp_changed"])
        self.assertTrue(comparison["raw_body_changed"])
        self.assertEqual(comparison["changed_row_count"], 6)
        self.assertIn("No chronology, trend, significance", report["policies"]["interpretation"])
        self.assertIn("uncertainty of a difference", report["policies"]["interpretation"])

    def test_reversed_comparison_reverses_values_without_changing_field_counts(self):
        forward = inspect_climate_bundle(self.bundle, self.baseline)["comparison"]
        reverse = inspect_climate_bundle(self.baseline, self.bundle)["comparison"]
        for key in ("changed_row_count", "row_field_change_counts", "numeric_value_change_counts",
                    "representation_change_counts", "availability_change_count"):
            self.assertEqual(reverse[key], forward[key])
        self.assertFalse(reverse["chronology_inferred"])
        for left, right in zip(forward["row_changes"], reverse["row_changes"]):
            self.assertEqual(left["year"], right["year"])
            for field, pair in left["fields"].items():
                self.assertEqual(pair["baseline"], right["fields"][field]["bundle"])
                self.assertEqual(pair["bundle"], right["fields"][field]["baseline"])

    def test_self_comparison_is_empty_but_both_complete_row_ledgers_remain(self):
        report = inspect_climate_bundle(self.bundle, self.bundle)
        comparison = report["comparison"]
        self.assertEqual(report["bundle"], comparison["baseline"])
        self.assertEqual(len(comparison["baseline"]["rows"]), 7)
        self.assertEqual(comparison["row_changes"], [])
        self.assertEqual(comparison["changed_row_count"], 0)
        self.assertEqual(comparison["numeric_value_change_counts"], {"co2_mean": 0, "co2_uncertainty": 0})
        self.assertEqual(comparison["representation_change_counts"], {"co2_mean": 0, "co2_uncertainty": 0})
        self.assertEqual(comparison["metadata_changes"], [])
        self.assertEqual(comparison["raw_source_changes"], [])
        self.assertFalse(comparison["raw_body_changed"])
        self.assertFalse(comparison["retrieval_timestamp_changed"])
        self.assertFalse(comparison["original_manifest_changed"])

    def test_changed_headers_method_whitespace_and_full_coverage_are_explicit_metadata_changes(self):
        raw = synthetic_body(BASE_ROWS + "1988 408.00 0.80\n", revision=REVISION + " Extra synthetic caveat.")
        raw = raw.replace(CREATION.encode(), b"Another synthetic creation label")
        raw = raw.replace(b"network.  The", b"network. The")
        raw = raw.replace(b"# year mean unc", "# Synthetic attribution: Caf\u00e9\u202e\n# year mean unc".encode())
        changed = build_fixture(self.root / "metadata", raw)
        comparison = inspect_climate_bundle(changed, self.baseline)["comparison"]
        self.assertEqual(comparison["row_changes"], [])
        self.assertEqual({entry["field"] for entry in comparison["metadata_changes"]}, {
            "source.header_comments", "source.parsed_coverage", "source.revision_caveat",
            "source.source_file_creation", "source.uncertainty_definition",
        })
        self.assertEqual(comparison["metadata_change_count"], 5)
        self.assertTrue(comparison["source_file_creation_changed"])
        indexed = {entry["field"]: entry for entry in comparison["metadata_changes"]}
        self.assertEqual(indexed["source.parsed_coverage"]["baseline"],
                         {"start_year": 1979, "end_year": 1987, "row_count": 7})
        self.assertEqual(indexed["source.parsed_coverage"]["bundle"],
                         {"start_year": 1979, "end_year": 1988, "row_count": 8})
        self.assertIn("Caf\u00e9\u202e", "\n".join(indexed["source.header_comments"]["bundle"]))

    def test_changes_outside_query_and_retrieval_only_changes_stay_separate(self):
        outside = build_fixture(self.root / "outside", synthetic_body(BASE_ROWS.replace("399.00", "398.00")))
        comparison = inspect_climate_bundle(outside, self.baseline)["comparison"]
        self.assertEqual(comparison["row_changes"], [])
        self.assertEqual(comparison["metadata_changes"], [])
        self.assertTrue(comparison["raw_body_changed"])
        self.assertFalse(comparison["retrieval_timestamp_changed"])
        self.assertEqual(comparison["raw_source_changes"], [{
            "field": "sha256", "baseline": digest(synthetic_body(BASE_ROWS)),
            "bundle": digest(synthetic_body(BASE_ROWS.replace("399.00", "398.00"))),
        }])
        self.assertEqual(comparison["raw_source_field_change_count"], 1)
        retrieved = build_fixture(self.root / "retrieved", synthetic_body(BASE_ROWS), retrieved_at=SELECTED_STAMP)
        comparison = inspect_climate_bundle(retrieved, self.baseline)["comparison"]
        self.assertFalse(comparison["raw_body_changed"])
        self.assertTrue(comparison["retrieval_timestamp_changed"])
        self.assertEqual(comparison["row_changes"], [])
        self.assertEqual(comparison["metadata_changes"], [])
        self.assertEqual(comparison["raw_source_changes"], [
            {"field": "retrieved_at", "baseline": BASE_STAMP, "bundle": SELECTED_STAMP},
        ])

    def test_entirely_absent_queries_do_not_create_numeric_or_representation_changes(self):
        query = ClimateQuery(1988, 1989)
        before = build_fixture(self.root / "absent-before", synthetic_body(BASE_ROWS), query=query)
        after = build_fixture(self.root / "absent-after", synthetic_body(SELECTED_ROWS), query=query)
        report = inspect_climate_bundle(after, before)
        self.assertEqual(report["bundle"]["counts"], {"available": 0, "not_returned": 2})
        self.assertEqual([row["year"] for row in report["bundle"]["rows"]], [1988, 1989])
        self.assertTrue(all(row["co2_mean"] == row["co2_uncertainty"] == ""
                            for row in report["bundle"]["rows"]))
        self.assertEqual(report["comparison"]["row_changes"], [])
        self.assertTrue(report["comparison"]["raw_body_changed"])

    def test_lineage_uses_same_single_manifest_snapshot_for_query_and_hash(self):
        manifest_path = (self.baseline / "provenance.json").resolve()
        original = manifest_path.read_bytes()
        changed = json.loads(original)
        changed["query"]["start_year"] = 1981
        alternative = json.dumps(changed).encode()
        actual_reader = climate_module.read_bounded_file
        reads = []

        def snapshot_reader(filename, limit):
            path = Path(filename).resolve()
            if path == manifest_path:
                reads.append(path)
                return original if len(reads) == 1 else alternative
            return actual_reader(filename, limit)

        with patch.object(climate_module, "read_bounded_file", side_effect=snapshot_reader):
            archive = read_climate_bundle(self.baseline)
        self.assertEqual(reads, [manifest_path])
        self.assertEqual(archive["query"], ClimateQuery(1980, 1986))
        self.assertEqual(archive["original_manifest_sha256"], digest(original))
        self.assertEqual(archive["rows"][0]["year"], 1980)

    def test_read_only_inspection_reads_each_manifest_once_and_never_reads_csv(self):
        before = file_snapshot(self.root)
        actual_reader = climate_module.read_bounded_file
        reads = Counter()

        def guarded_reader(filename, limit):
            path = Path(filename).resolve()
            self.assertNotEqual(path.name, "data.csv")
            reads[path] += 1
            return actual_reader(filename, limit)

        with patch.object(climate_module, "read_bounded_file", side_effect=guarded_reader), \
             patch.object(climate_module, "open_noaa", side_effect=AssertionError("Network forbidden")), \
             patch.object(climate_module, "_fetch_snapshot", side_effect=AssertionError("Fetch forbidden")), \
             patch.object(climate_module, "utc_now", side_effect=AssertionError("No new export timestamp")), \
             patch("pathlib.Path.write_bytes", side_effect=AssertionError("Writes forbidden")), \
             patch("pathlib.Path.write_text", side_effect=AssertionError("Writes forbidden")), \
             patch("pathlib.Path.mkdir", side_effect=AssertionError("Writes forbidden")):
            report = inspect_climate_bundle(self.bundle, self.baseline)
        self.assertEqual(reads[(self.bundle / "provenance.json").resolve()], 1)
        self.assertEqual(reads[(self.baseline / "provenance.json").resolve()], 1)
        self.assertEqual(sum(reads.values()), 4)
        self.assertEqual(file_snapshot(self.root), before)
        for path, overview in ((self.bundle, report["bundle"]),
                               (self.baseline, report["comparison"]["baseline"])):
            manifest = read_json(path / "provenance.json")
            raw = (path / manifest["raw_sources"][0]["file"]).read_bytes()
            self.assertEqual(overview["original_manifest_sha256"], digest((path / "provenance.json").read_bytes()))
            self.assertEqual(overview["raw_source"], {
                "url": SOURCE_URL, "sha256": digest(raw), "byte_count": len(raw),
                "retrieved_at": manifest["raw_sources"][0]["retrieved_at"],
            })

    def test_derived_csv_summary_and_local_directory_are_not_evidence(self):
        expected = inspect_climate_bundle(self.baseline)
        duplicate = self.root / "copied"
        shutil.copytree(self.baseline, duplicate)
        self.assertEqual(inspect_climate_bundle(duplicate), expected)
        manifest = read_json(duplicate / "provenance.json")
        manifest.update({"source": {"source_file_creation": "Untrusted"},
                         "row_count": -9, "counts": {}, "data_csv_sha256": "0" * 64})
        (duplicate / "provenance.json").write_text(json.dumps(manifest), encoding="utf-8")
        (duplicate / "data.csv").unlink()
        actual = inspect_climate_bundle(duplicate)
        self.assertNotEqual(actual["bundle"]["original_manifest_sha256"], expected["bundle"]["original_manifest_sha256"])
        actual["bundle"]["original_manifest_sha256"] = expected["bundle"]["original_manifest_sha256"]
        self.assertEqual(actual, expected)

    def test_different_query_or_origin_cannot_be_compared(self):
        other_query = build_fixture(self.root / "other-query", synthetic_body(BASE_ROWS),
                                    query=ClimateQuery(1980, 1985))
        with self.assertRaisesRegex(EvidenceError, "exactly the same canonical climate query"):
            inspect_climate_bundle(other_query, self.baseline)
        labeled = self.root / "supplied-origin-label"
        shutil.copytree(self.baseline, labeled)
        manifest = read_json(labeled / "provenance.json")
        manifest["data_origin"] = "noaa_gml"
        (labeled / "provenance.json").write_text(json.dumps(manifest), encoding="utf-8")
        # Relabeling illustrates why the preserved origin is not authentication.
        self.assertEqual(inspect_climate_bundle(labeled)["bundle"]["data_origin"], "noaa_gml")
        with self.assertRaisesRegex(EvidenceError, "same climate data origin"):
            inspect_climate_bundle(labeled, self.baseline)

    def test_corruption_and_unsupported_source_schema_are_rejected_in_read_only_path(self):
        base_raw = synthetic_body(BASE_ROWS)
        cases = {
            "units": base_raw.replace(b"micromol/mol", b"millimol/mol"),
            "method": base_raw.replace(b"computes 200 global", b"computes 201 global"),
            "outside-query-negative": base_raw.replace(b"1979 399.00", b"1979 -399.00"),
            "truncated-row": base_raw.rstrip(b"\n"),
            "duplicate-year": base_raw + b"1987 408.00 0.1\n",
        }
        for label, raw in cases.items():
            directory = self.root / label
            shutil.copytree(self.baseline, directory)
            replace_raw(directory, raw)
            before = file_snapshot(directory)
            with self.subTest(case=label), self.assertRaises(EvidenceError):
                inspect_climate_bundle(directory)
            self.assertEqual(file_snapshot(directory), before)
        broken = self.root / "bad-hash"
        shutil.copytree(self.baseline, broken)
        (broken / "raw/co2_annmean_gl.txt").write_bytes(base_raw + b" ")
        with self.assertRaises(EvidenceError):
            inspect_climate_bundle(broken)
        duplicate = self.root / "duplicate-manifest-key"
        shutil.copytree(self.baseline, duplicate)
        manifest_path = duplicate / "provenance.json"
        manifest_path.write_bytes(manifest_path.read_bytes().replace(
            b'"schema_version": 1', b'"schema_version": 1, "schema_version": 1', 1))
        with self.assertRaises(EvidenceError):
            inspect_climate_bundle(duplicate)
        with self.assertRaises(EvidenceError):
            inspect_climate_bundle(ROOT / "examples/synthetic-population")

    def test_complete_ascii_json_size_includes_escaping_indentation_and_newline(self):
        raw = synthetic_body(BASE_ROWS).replace(
            b"# year mean unc", ("# Invented Unicode header: " + "\u4f60\u597d\u202e" * 1000 + "\n# year mean unc").encode())
        unicode_bundle = build_fixture(self.root / "unicode", raw)
        report = inspect_climate_bundle(unicode_bundle, self.baseline)
        wire = (json.dumps(report, indent=2, sort_keys=True) + "\n").encode("ascii")
        self.assertGreater(len(wire), len(json.dumps(report, ensure_ascii=False).encode("utf-8")))
        with patch("eco_evidence.climate_inspection.MAX_REPORT_BYTES", len(wire) - 1):
            with self.assertRaisesRegex(EvidenceError, "Complete climate inspection report exceeds"):
                inspect_climate_bundle(unicode_bundle, self.baseline)
        with patch("eco_evidence.climate_inspection.MAX_REPORT_BYTES", len(wire)):
            self.assertEqual(inspect_climate_bundle(unicode_bundle, self.baseline), report)

    def test_inspection_does_not_mutate_reconstructed_archive_objects(self):
        selected = read_climate_bundle(self.bundle)
        baseline = read_climate_bundle(self.baseline)
        original_selected, original_baseline = deepcopy(selected), deepcopy(baseline)
        with patch("eco_evidence.climate_inspection.read_climate_bundle", side_effect=[selected, baseline]):
            report = inspect_climate_bundle(self.bundle, self.baseline)
        self.assertEqual(selected, original_selected)
        self.assertEqual(baseline, original_baseline)
        report["bundle"]["rows"][0]["co2_mean"] = "untrusted caller edit"
        report["bundle"]["source"]["header_comments"].append("untrusted caller edit")
        self.assertEqual(selected, original_selected)


if __name__ == "__main__":
    unittest.main()
