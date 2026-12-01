"""Joint-coverage acceptance with attributed archives and invented fixtures."""

from copy import deepcopy
import csv
from decimal import Decimal
from itertools import permutations
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from eco_evidence import __version__
from eco_evidence import panel_coverage as audit
from eco_evidence.archive import read_bundle
from eco_evidence.core import EvidenceError, digest
from eco_evidence.inspection import _bounded_json, _overview
from eco_evidence.panel import STATUSES, export_panel, reconstruct_panel
from test_panel import (PRECISE, STAMP, file_snapshot, mutate_source, read_json,
                        rewrite_manifest, synthetic_bundle)

ROOT = Path(__file__).resolve().parents[1]
SYNTHETIC = [ROOT / "examples/synthetic-gdp", ROOT / "examples/synthetic-population"]
REAL = [ROOT / "examples/output-energy-study/inputs" / alias
        for alias in ("gdp", "population", "renewables")]
# Captured from the unchanged 0.8.0 exporter before extracting reconstruction.
PRIOR_ARTIFACTS = {
    "synthetic": {"panel.csv": "792031a47ffb6ed800f46d3dbe49abb20b4af2a1edc2b0775063d66d9a411b94",
                  "coverage.json": "02afd4667db6485d12419b1c97bf4102a67e37855a8a3139c006edbbb55545be"},
    "real": {"panel.csv": "43c92c54a925bf65470eeb8997efe162ac52af024d3b177e36c3793c7210828b",
             "coverage.json": "466cbf44a9ae584b4a6cf8d747bf4a46193ac8973bd6ad2b91ab5aeaaa6613ff"},
}


class PanelCoverageTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="eco-joint-coverage-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def three_inputs(self):
        gdp = synthetic_bundle(
            self.root / "gdp", "gdp", ("USA",), 2020, 2022,
            {("USA", 2020): Decimal(PRECISE), ("USA", 2021): None, ("USA", 2022): 0},
            names={"USA": "GDP-specific café name"},
            flags={("USA", 2020): "Invented estimate flag"},
        )
        population = synthetic_bundle(
            self.root / "population", "population", ("USA",), 2021, 2023,
            {("USA", 2021): 10, ("USA", 2022): 0},
            names={"USA": "Population-specific name"},
        )
        renewables = synthetic_bundle(
            self.root / "renewables", "renewables", ("USA", "CAN"), 2022, 2024,
            {("CAN", 2022): 5, ("CAN", 2023): None, ("USA", 2022): 50,
             ("USA", 2023): 60, ("USA", 2024): 70},
        )
        return [gdp, population, renewables]

    def test_shared_reconstruction_preserves_prior_csv_coverage_and_field_order(self):
        for label, paths in (("synthetic", SYNTHETIC), ("real", REAL)):
            with self.subTest(archive=label):
                panel = reconstruct_panel(paths)
                output = self.root / label
                export_panel(paths, output)
                for filename, expected in PRIOR_ARTIFACTS[label].items():
                    self.assertEqual(digest((output / filename).read_bytes()), expected)
                self.assertEqual(panel["coverage"], read_json(output / "coverage.json"))
                with (output / "panel.csv").open(newline="", encoding="utf-8") as stream:
                    reader = csv.DictReader(stream)
                    exported_rows = list(reader)
                    self.assertEqual(reader.fieldnames, list(panel["rows"][0]))
                for row in exported_rows:
                    row["year"] = int(row["year"])
                self.assertEqual(panel["rows"], exported_rows)
                self.assertEqual([item["alias"] for item in panel["inputs"]], sorted(item["alias"] for item in panel["inputs"]))

    def test_existing_synthetic_archives_have_seven_rows_two_joint_requests_one_complete_zero(self):
        report = audit.inspect_panel_coverage(SYNTHETIC)
        self.assertEqual(report["summary"], {
            "row_count": 7, "jointly_requested_count": 2, "complete_case_count": 1,
            "incomplete_case_count": 6,
            "status_counts": {
                "gdp": {"available": 3, "missing": 1, "not_returned": 2, "not_requested": 1},
                "population": {"available": 1, "missing": 1, "not_returned": 1, "not_requested": 4},
            },
        })
        self.assertEqual([(row["country_code"], row["year"]) for row in report["rows"]], [
            ("IND", 2021), ("IND", 2022), ("IND", 2023),
            ("USA", 2020), ("USA", 2021), ("USA", 2022), ("USA", 2023),
        ])
        complete = [row for row in report["rows"] if row["complete_case"]]
        self.assertEqual(len(complete), 1)
        self.assertEqual((complete[0]["country_code"], complete[0]["year"]), ("USA", 2022))
        self.assertEqual(complete[0]["population_value"], "0")
        self.assertEqual(complete[0]["gdp_value"], "12345.67890123456789")
        self.assertEqual(report["pairs"], [{
            "indicators": ["gdp", "population"], "row_count": 7,
            "jointly_requested_count": 2, "both_available_count": 1,
            "one_available_count": 2, "neither_available_count": 4,
        }])
        self.assertEqual([(r["country_code"], r["row_count"], r["jointly_requested_count"], r["complete_case_count"])
                          for r in report["countries"]], [("IND", 3, 0, 0), ("USA", 4, 2, 1)])
        self.assertEqual([(r["year"], r["row_count"], r["jointly_requested_count"], r["complete_case_count"])
                          for r in report["years"]], [(2020, 1, 0, 0), (2021, 2, 1, 0), (2022, 2, 1, 1), (2023, 2, 0, 0)])

    def test_real_three_indicator_archive_keeps_all_30_rows_and_pair_specific_availability(self):
        report = audit.inspect_panel_coverage(REAL)
        self.assertEqual(report["data_origin"], "worldbank_api")
        self.assertEqual(report["summary"]["row_count"], 30)
        self.assertEqual(report["summary"]["jointly_requested_count"], 30)
        self.assertEqual(report["summary"]["complete_case_count"], 18)
        self.assertEqual(report["summary"]["incomplete_case_count"], 12)
        self.assertEqual([(r["year"], r["complete_case_count"]) for r in report["years"]],
                         [(2019, 6), (2020, 6), (2021, 6), (2022, 0), (2023, 0)])
        self.assertTrue(all(group["row_count"] == 5 and group["complete_case_count"] == 3
                            for group in report["countries"]))
        self.assertEqual([(r["indicators"], r["both_available_count"], r["one_available_count"], r["neither_available_count"])
                          for r in report["pairs"]], [
            (["gdp", "population"], 30, 0, 0), (["gdp", "renewables"], 18, 12, 0),
            (["population", "renewables"], 18, 12, 0),
        ])
        self.assertTrue(all(pair["row_count"] == pair["jointly_requested_count"] == 30 for pair in report["pairs"]))
        self.assertEqual(report["status_patterns"], [
            {"statuses": {"gdp": "available", "population": "available", "renewables": "available"}, "row_count": 18},
            {"statuses": {"gdp": "available", "population": "available", "renewables": "missing"}, "row_count": 12},
        ])

    def test_third_only_rows_stay_in_every_pair_denominator_without_invented_crossproduct(self):
        report = audit.inspect_panel_coverage(self.three_inputs())
        self.assertEqual([(row["country_code"], row["year"]) for row in report["rows"]], [
            ("CAN", 2022), ("CAN", 2023), ("CAN", 2024),
            ("USA", 2020), ("USA", 2021), ("USA", 2022), ("USA", 2023), ("USA", 2024),
        ])
        self.assertEqual(report["summary"]["row_count"], 8)
        self.assertEqual(report["summary"]["jointly_requested_count"], 1)
        self.assertEqual(report["summary"]["complete_case_count"], 1)
        self.assertEqual(report["pairs"], [
            {"indicators": ["gdp", "population"], "row_count": 8, "jointly_requested_count": 2,
             "both_available_count": 1, "one_available_count": 2, "neither_available_count": 5},
            {"indicators": ["gdp", "renewables"], "row_count": 8, "jointly_requested_count": 1,
             "both_available_count": 1, "one_available_count": 4, "neither_available_count": 3},
            {"indicators": ["population", "renewables"], "row_count": 8, "jointly_requested_count": 2,
             "both_available_count": 1, "one_available_count": 4, "neither_available_count": 3},
        ])
        self.assertIn("including rows requested only by a third indicator", report["definitions"]["pair_row_universe"])

    def test_patterns_have_explicit_status_order_and_independently_known_counts(self):
        report = audit.inspect_panel_coverage(self.three_inputs())
        self.assertEqual([(tuple(p["statuses"].values()), p["row_count"]) for p in report["status_patterns"]], [
            (("available", "available", "available"), 1),
            (("available", "not_requested", "not_requested"), 1),
            (("missing", "available", "not_requested"), 1),
            (("not_requested", "not_returned", "available"), 1),
            (("not_requested", "not_requested", "available"), 2),
            (("not_requested", "not_requested", "missing"), 1),
            (("not_requested", "not_requested", "not_returned"), 1),
        ])

    def test_each_dimension_and_pattern_reconciles_to_the_full_row_summary(self):
        report = audit.inspect_panel_coverage(self.three_inputs())
        aliases = report["indicator_order"]
        summary = report["summary"]
        for dimension in ("countries", "years"):
            for key in ("row_count", "jointly_requested_count", "complete_case_count", "incomplete_case_count"):
                self.assertEqual(sum(group[key] for group in report[dimension]), summary[key])
            for group in report[dimension]:
                self.assertEqual(group["complete_case_count"] + group["incomplete_case_count"], group["row_count"])
                self.assertLessEqual(group["complete_case_count"], group["jointly_requested_count"])
                for alias in aliases:
                    self.assertEqual(set(group["status_counts"][alias]), set(STATUSES))
                    self.assertEqual(sum(group["status_counts"][alias].values()), group["row_count"])
            for alias in aliases:
                for status in STATUSES:
                    self.assertEqual(sum(group["status_counts"][alias][status] for group in report[dimension]),
                                     summary["status_counts"][alias][status])
        self.assertEqual(sum(pattern["row_count"] for pattern in report["status_patterns"]), summary["row_count"])
        for alias in aliases:
            for status in STATUSES:
                self.assertEqual(sum(pattern["row_count"] for pattern in report["status_patterns"]
                                     if pattern["statuses"][alias] == status), summary["status_counts"][alias][status])
        for pair in report["pairs"]:
            self.assertEqual(pair["both_available_count"] + pair["one_available_count"] + pair["neither_available_count"], pair["row_count"])

    def test_exact_values_zero_source_flags_names_and_units_are_unchanged(self):
        report = audit.inspect_panel_coverage(self.three_inputs())
        rows = {(r["country_code"], r["year"]): r for r in report["rows"]}
        precise = rows[("USA", 2020)]
        self.assertEqual(precise["gdp_value"], PRECISE)
        self.assertEqual(precise["gdp_source_obs_status"], "Invented estimate flag")
        joint = rows[("USA", 2022)]
        self.assertEqual(joint["gdp_value"], "0")
        self.assertEqual(joint["population_value"], "0")
        self.assertIs(joint["complete_case"], True)
        self.assertEqual(joint["gdp_country_name"], "GDP-specific café name")
        self.assertEqual(joint["population_country_name"], "Population-specific name")
        self.assertEqual(joint["gdp_unit"], "constant 2015 US$")
        self.assertEqual(joint["population_unit"], "people")
        self.assertEqual(joint["renewables_unit"], "% of total final energy consumption")
        outside = rows[("CAN", 2022)]
        self.assertEqual((outside["gdp_status"], outside["gdp_value"], outside["gdp_country_name"], outside["gdp_source_obs_status"]),
                         ("not_requested", "", "", ""))
        self.assertEqual(outside["gdp_unit"], "constant 2015 US$")
        self.assertTrue(all("country_name" not in country for country in report["countries"]))

    def test_readonly_overviews_preserve_manifest_hashes_raw_dates_metadata_and_qualified_licenses(self):
        paths = self.three_inputs()
        before = file_snapshot(self.root)
        with patch("eco_evidence.core.open_official", side_effect=AssertionError("Network forbidden")):
            report = audit.inspect_panel_coverage(paths)
        self.assertEqual(file_snapshot(self.root), before)
        for path in paths:
            archive = read_bundle(path)
            overview = report["inputs"][archive["alias"]]
            self.assertEqual(overview, _overview(archive))
            self.assertEqual(overview["original_manifest_sha256"], digest((path / "provenance.json").read_bytes()))
            self.assertTrue(all(source["retrieved_at"] == STAMP for source in overview["raw_sources"]))
            self.assertEqual(overview["indicator"]["source_organization"], "EcoEvidence synthetic fixture authors")
            self.assertIn("no indicator-specific", overview["licensing"]["scope"])
            manifest = read_json(path / "provenance.json")
            self.assertEqual({(s["url"], s["sha256"]) for s in overview["raw_sources"]},
                             {(s["url"], s["sha256"]) for s in manifest["raw_sources"]})

    def test_argument_order_does_not_change_reports_and_inspection_copies_panel_rows(self):
        paths = self.three_inputs()
        expected = audit.inspect_panel_coverage(paths)
        for order in permutations(paths):
            self.assertEqual(audit.inspect_panel_coverage(order), expected)
        panel = reconstruct_panel(paths)
        before_rows, before_coverage = deepcopy(panel["rows"]), deepcopy(panel["coverage"])
        with patch.object(audit, "reconstruct_panel", return_value=panel):
            report = audit.inspect_panel_coverage(paths)
        self.assertEqual(panel["rows"], before_rows)
        self.assertEqual(panel["coverage"], before_coverage)
        for original, copied in zip(panel["rows"], report["rows"]):
            self.assertIsNot(copied, original)
            self.assertEqual({k: v for k, v in copied.items() if k != "complete_case"}, original)
        report["rows"][0]["gdp_value"] = "changed"
        self.assertEqual(panel["rows"], before_rows)

    def test_no_available_values_still_have_all_rows_and_requested_counts(self):
        gdp = synthetic_bundle(self.root / "gdp", "gdp", ("USA",), 2020, 2021, {("USA", 2020): None})
        population = synthetic_bundle(self.root / "population", "population", ("USA",), 2021, 2022, {("USA", 2021): None})
        report = audit.inspect_panel_coverage([gdp, population])
        self.assertEqual(report["summary"]["row_count"], 3)
        self.assertEqual(report["summary"]["complete_case_count"], 0)
        self.assertEqual(report["summary"]["jointly_requested_count"], 1)
        self.assertEqual(report["pairs"][0]["neither_available_count"], 3)
        self.assertTrue(all(row["complete_case"] is False for row in report["rows"]))

    def test_available_does_not_certify_factor_domains_or_screen_out_values(self):
        paths = [synthetic_bundle(self.root / alias, alias, ("USA",), 2020, 2020, {("USA", 2020): value})
                 for alias, value in (("gdp", -1), ("population", 0), ("renewables", 150))]
        report = audit.inspect_panel_coverage(paths)
        self.assertEqual(report["summary"]["complete_case_count"], 1)
        row = report["rows"][0]
        self.assertEqual((row["gdp_value"], row["population_value"], row["renewables_value"]), ("-1", "0", "150"))

    def test_derived_input_csv_and_manifest_summaries_are_not_used_as_evidence(self):
        paths = self.three_inputs()
        expected = audit.inspect_panel_coverage(paths)
        for path in paths:
            (path / "data.csv").unlink()
            manifest = read_json(path / "provenance.json")
            manifest["indicator"]["unit"] = "untrusted derived unit"
            manifest["counts"] = {"available": 99999}
            rewrite_manifest(path, manifest)
        report = audit.inspect_panel_coverage(paths)
        self.assertEqual(report["rows"], expected["rows"])
        self.assertEqual(report["summary"], expected["summary"])
        self.assertTrue(all(not (path / "data.csv").exists() for path in paths))
        for alias in report["indicator_order"]:
            self.assertEqual(report["inputs"][alias]["indicator"], expected["inputs"][alias]["indicator"])
            self.assertNotEqual(report["inputs"][alias]["original_manifest_sha256"], expected["inputs"][alias]["original_manifest_sha256"])

    def test_wrong_input_count_duplicate_aliases_and_mixed_origins_are_rejected(self):
        paths = self.three_inputs()
        for selected in (None, str(paths[0]), [], paths[:1], paths + paths[:1], [paths[0], paths[0]]):
            with self.subTest(selected=selected), self.assertRaises(EvidenceError):
                audit.inspect_panel_coverage(selected)
        duplicate = synthetic_bundle(self.root / "other-gdp", "gdp", ("CAN",), 2025, 2025, {("CAN", 2025): 1})
        with self.assertRaisesRegex(EvidenceError, "Duplicate indicators"):
            audit.inspect_panel_coverage([paths[0], duplicate])
        manifest = read_json(paths[0] / "provenance.json")
        manifest["data_origin"] = "worldbank_api"  # Deliberately false label, only to test mixed-origin rejection.
        rewrite_manifest(paths[0], manifest)
        with self.assertRaisesRegex(EvidenceError, "Cannot mix"):
            audit.inspect_panel_coverage(paths)

    def test_checksum_semantic_and_recorded_query_corruption_fail_without_changes(self):
        paths = self.three_inputs()
        source = paths[0] / "raw/003.json"
        original = source.read_bytes()
        source.write_bytes(original + b"\n")
        before = file_snapshot(self.root)
        with self.assertRaises(EvidenceError):
            audit.inspect_panel_coverage(paths)
        self.assertEqual(file_snapshot(self.root), before)
        source.write_bytes(original)
        manifest_path = paths[0] / "provenance.json"
        original_manifest = manifest_path.read_bytes()
        manifest = json.loads(original_manifest)
        manifest["query"]["end_year"] = 2023
        rewrite_manifest(paths[0], manifest)
        with self.assertRaises(EvidenceError):
            audit.inspect_panel_coverage(paths)
        manifest_path.write_bytes(original_manifest)
        mutate_source(paths[0], "metadata", lambda payload: payload[1][0].update(unit="thousands"))
        with self.assertRaises(EvidenceError):
            audit.inspect_panel_coverage(paths)

    def test_existing_export_destination_and_read_bundle_mock_contract_stay_intact(self):
        output = self.root / "earlier"
        output.mkdir()
        with patch("eco_evidence.panel.read_bundle") as read:
            with self.assertRaisesRegex(EvidenceError, "Output already exists"):
                export_panel(SYNTHETIC, output)
            read.assert_not_called()
        with patch("eco_evidence.panel.read_bundle", wraps=read_bundle) as read:
            reconstruct_panel(SYNTHETIC)
            self.assertEqual(read.call_count, 2)
        with patch("eco_evidence.panel.read_bundle", wraps=read_bundle) as read:
            export_panel(SYNTHETIC, self.root / "new")
            self.assertEqual(read.call_count, 2)

    def test_report_schema_definitions_and_limits_match_the_declared_scope(self):
        report = audit.inspect_panel_coverage(SYNTHETIC)
        self.assertEqual(set(report), {"schema_version", "artifact_type", "tool", "tool_version", "data_origin",
                                      "indicator_order", "inputs", "definitions", "summary", "countries", "years",
                                      "pairs", "status_patterns", "rows", "limitations"})
        self.assertEqual((report["schema_version"], report["artifact_type"], report["tool"], report["tool_version"]),
                         (1, "panel_coverage_audit", "eco-evidence", __version__))
        self.assertTrue({"row_universe", "complete_case", "jointly_requested", *STATUSES}.issubset(report["definitions"]))
        self.assertIn("not a data-quality score", " ".join(report["limitations"]))
        self.assertIn("No causal effect, forecast", " ".join(report["limitations"]))

    def test_complete_json_is_ascii_deterministic_and_checked_at_its_encoded_limit(self):
        paths = self.three_inputs()
        report = audit.inspect_panel_coverage(paths)
        encoded = _bounded_json(report, audit.MAX_REPORT_BYTES, "test")
        self.assertEqual(audit.MAX_REPORT_BYTES, 5_000_000)
        self.assertTrue(encoded.isascii())
        self.assertIn(b"caf\\u00e9", encoded)
        self.assertEqual(json.loads(encoded), report)
        self.assertEqual(_bounded_json(audit.inspect_panel_coverage(paths), audit.MAX_REPORT_BYTES, "test"), encoded)
        with patch.object(audit, "MAX_REPORT_BYTES", len(encoded)):
            self.assertEqual(audit.inspect_panel_coverage(paths), report)
        with patch.object(audit, "MAX_REPORT_BYTES", len(encoded) - 1):
            with self.assertRaisesRegex(EvidenceError, "Complete panel coverage report exceeds"):
                audit.inspect_panel_coverage(paths)

    def test_valid_large_source_rows_exceeding_report_cap_are_rejected_not_truncated(self):
        countries = ("ARG", "AUS", "BRA", "CAN", "CHL", "CHN", "DEU", "EGY", "ESP", "FRA",
                     "GBR", "IDN", "IND", "ITA", "JPN", "MEX", "NGA", "USA", "ZAF", "ZMB")
        keys = [(country, year) for country in countries for year in range(1960, 2027)]
        # The existing helper emits one page of at most 1,000 observations.
        # Unreported requested rows still carry their declared country names.
        reported = keys[:1000]
        paths = [synthetic_bundle(
            self.root / alias, alias, countries, 1960, 2026,
            {key: 1 for key in reported}, names={country: "N" * 1024 for country in countries},
            flags={key: "F" * 256 for key in reported},
        ) for alias in ("gdp", "population", "renewables")]
        before = file_snapshot(self.root)
        with self.assertRaisesRegex(EvidenceError, "Complete panel coverage report exceeds the 5,000,000-byte limit"):
            audit.inspect_panel_coverage(paths)
        self.assertEqual(file_snapshot(self.root), before)


if __name__ == "__main__":
    unittest.main()
