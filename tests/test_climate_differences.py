"""Adjacent climate differences; constructed observations are invented."""

from collections import Counter
from copy import deepcopy
from decimal import DefaultContext, ROUND_DOWN, localcontext
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import eco_evidence.climate as climate_module
from eco_evidence import __version__
from eco_evidence.climate import ClimateQuery, SOURCE_URL
from eco_evidence.climate_differences import annual_mean_differences
from eco_evidence.climate_inspection import inspect_climate_bundle
from eco_evidence.core import EvidenceError, digest
from test_climate import CREATION, REVISION, UNCERTAINTY, file_snapshot, read_json, synthetic_body
from test_climate_inspection import BASE_STAMP, build_fixture, replace_raw


ROOT = Path(__file__).resolve().parents[1]
ROWS = (
    "1979 999.00 0.03\n"
    "1980 000400.1200 000.000\n"
    "1981 401.3700 0.1000\n"
    "1982 399.8700 0.20\n"
    "1983 000399.870 0\n"
    "1985 403.00 0.25\n"
    "1987 407.00 0.75\n"
)


class ClimateDifferencesTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="eco-climate-differences-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bundle = build_fixture(self.root / "bundle", synthetic_body(ROWS))

    def test_complete_schema_and_signed_canonical_results(self):
        report = annual_mean_differences(self.bundle)
        self.assertEqual(set(report), {
            "schema_version", "artifact_type", "tool", "tool_version", "data_origin",
            "input", "methodology", "summary", "rows", "limitations",
        })
        self.assertEqual(report["schema_version"], 1)
        self.assertEqual(report["artifact_type"], "climate_annual_mean_differences")
        self.assertEqual(report["tool"], "eco-evidence")
        self.assertEqual(report["tool_version"], __version__)
        self.assertEqual(report["data_origin"], "synthetic_fixture")
        self.assertEqual(report["input"], inspect_climate_bundle(self.bundle)["bundle"])
        expected = [("5", "4", "1.25"), ("-3", "2", "-1.5"), ("0", "1", "0")]
        for row, (numerator, denominator, decimal) in zip(report["rows"], expected):
            self.assertEqual(row["mean_difference"], {
                "status": "calculated", "reason": None, "exact_numerator": numerator,
                "exact_denominator": denominator, "exact_decimal": decimal, "unit": "ppm",
            })
        self.assertEqual(json.loads(json.dumps(report)), report)
        self.assertEqual(report, annual_mean_differences(self.bundle))

    def test_every_adjacent_pair_and_missing_endpoint_is_retained_without_gap_bridging(self):
        report = annual_mean_differences(self.bundle)
        self.assertEqual([(row["from"]["year"], row["to"]["year"]) for row in report["rows"]],
                         [(1980, 1981), (1981, 1982), (1982, 1983),
                          (1983, 1984), (1984, 1985), (1985, 1986)])
        for row in report["rows"][3:]:
            self.assertEqual(row["mean_difference"], {
                "status": "not_calculated", "reason": "endpoint_unavailable",
                "exact_numerator": None, "exact_denominator": None,
                "exact_decimal": None, "unit": "ppm",
            })
        self.assertEqual(report["rows"][3]["to"], {
            "year": 1984, "co2_mean": "", "co2_uncertainty": "", "unit": "ppm",
            "status": "not_returned", "spatial_scope": "global_marine_surface",
            "data_origin": "synthetic_fixture",
        })
        self.assertEqual(report["summary"], {
            "requested_year_count": 7, "interval_count": 6,
            "calculated_count": 3, "not_calculated_count": 3,
            "endpoint_status_counts": {
                "from": {"available": 5, "not_returned": 1},
                "to": {"available": 4, "not_returned": 2},
            },
        })

    def test_source_tokens_metadata_and_lineage_are_retained_completely(self):
        report = annual_mean_differences(self.bundle)
        overview = report["input"]
        raw = synthetic_body(ROWS)
        self.assertEqual(overview["query"], {
            "series": "co2_global_annual", "start_year": 1980, "end_year": 1986,
        })
        self.assertEqual(overview["counts"], {"available": 5, "not_returned": 2})
        self.assertEqual(overview["row_count"], 7)
        self.assertEqual(overview["original_manifest_sha256"],
                         digest((self.bundle / "provenance.json").read_bytes()))
        self.assertEqual(overview["raw_source"], {
            "url": SOURCE_URL, "sha256": digest(raw), "retrieved_at": BASE_STAMP,
            "byte_count": len(raw),
        })
        source = overview["source"]
        self.assertEqual(source["parsed_coverage"], {"start_year": 1979, "end_year": 1987, "row_count": 7})
        self.assertEqual(source["source_file_creation"], CREATION)
        self.assertEqual(source["uncertainty_definition"], UNCERTAINTY)
        self.assertEqual(source["revision_caveat"], REVISION)
        self.assertEqual(source["header_comments"],
                         [line for line in raw.decode().splitlines() if line.startswith("#")])
        for index, row in enumerate(report["rows"]):
            self.assertEqual(row["from"], overview["rows"][index])
            self.assertEqual(row["to"], overview["rows"][index + 1])
        self.assertEqual(report["rows"][0]["from"]["co2_mean"], "000400.1200")
        self.assertEqual(report["rows"][0]["from"]["co2_uncertainty"], "000.000")
        self.assertEqual(report["rows"][0]["to"]["co2_uncertainty"], "0.1000")

    def test_difference_uncertainty_is_never_inferred_from_zero_nonzero_or_absent_source_tokens(self):
        report = annual_mean_differences(self.bundle)
        for row in report["rows"]:
            self.assertEqual(row["difference_uncertainty"], {
                "status": "not_calculated", "reason": "joint_uncertainty_not_provided",
                "value": None, "unit": "ppm",
            })
        self.assertIn("joint_uncertainty_not_provided", report["methodology"]["uncertainty"])
        self.assertIn("no confidence-bound interpretation or independence assumption",
                      report["methodology"]["uncertainty"])

    def test_product_distinction_and_archive_evidence_scope_are_explicit(self):
        report = annual_mean_differences(self.bundle)
        self.assertEqual(set(report["methodology"]), {
            "calculation", "adjacency", "exact_arithmetic", "missingness",
            "uncertainty", "source_basis", "lineage", "product_distinction",
        })
        self.assertTrue(all(isinstance(value, str) for value in report["methodology"].values()))
        self.assertTrue(all(isinstance(value, str) for value in report["limitations"]))
        distinction = report["methodology"]["product_distinction"]
        self.assertIn("seasonal-cycle-adjusted December/January", distinction)
        self.assertIn("consecutive January 1", distinction)
        self.assertIn("https://gml.noaa.gov/ccgg/trends/gl_gr.html", distinction)
        self.assertIn("not NOAA's official annual growth-rate series", " ".join(report["limitations"]))
        self.assertIn("attribution files are not read as evidence", report["methodology"]["source_basis"])
        self.assertIn("not NOAA signatures", report["methodology"]["lineage"])
        self.assertNotIn("policies", report)
        self.assertNotIn("comparison", report)

    def test_independently_worked_tiny_large_and_representation_only_results(self):
        tiny = "0." + "0" * 61 + "1"
        near_one = "1." + "0" * 61 + "1"
        largest = "9" * 64
        large_difference = "9" * 63 + "8"
        cases = (
            ("1", "1.2", "1", "5", "0.2"),
            ("1", "1.1250", "1", "8", "0.125"),
            ("1", "1.05", "1", "20", "0.05"),
            ("00012.000", "12", "0", "1", "0"),
            ("1", near_one, "1", str(10 ** 62), tiny),
            (near_one, "1", "-1", str(10 ** 62), "-" + tiny),
            (tiny, "0." + "0" * 61 + "2", "1", str(10 ** 62), tiny),
            ("1", largest, large_difference, "1", large_difference),
            (largest, "1", "-" + large_difference, "1", "-" + large_difference),
            ("1.00", "101.000", "100", "1", "100"),
        )
        for index, (before, after, numerator, denominator, decimal) in enumerate(cases):
            with self.subTest(case=index):
                bundle = build_fixture(self.root / f"numeric-{index}",
                                       synthetic_body(f"1979 {before} 0.00\n1980 {after} 0.00\n"),
                                       query=ClimateQuery(1979, 1980))
                result = annual_mean_differences(bundle)["rows"][0]
                self.assertEqual(result["from"]["co2_mean"], before)
                self.assertEqual(result["to"]["co2_mean"], after)
                self.assertEqual(result["mean_difference"], {
                    "status": "calculated", "reason": None, "exact_numerator": numerator,
                    "exact_denominator": denominator, "exact_decimal": decimal, "unit": "ppm",
                })

    def test_hostile_ambient_and_default_decimal_contexts_do_not_affect_report_or_flags(self):
        expected = annual_mean_differences(self.bundle)
        original_default = DefaultContext.copy()
        settings = ("prec", "rounding", "Emin", "Emax", "capitals", "clamp")
        try:
            DefaultContext.prec = 1
            DefaultContext.rounding = ROUND_DOWN
            DefaultContext.Emin = 0
            DefaultContext.Emax = 0
            DefaultContext.capitals = 0
            DefaultContext.clamp = 1
            for signal in DefaultContext.traps:
                DefaultContext.traps[signal] = True
            DefaultContext.clear_flags()
            with localcontext(DefaultContext) as context:
                before_flags = dict(context.flags)
                self.assertEqual(annual_mean_differences(self.bundle), expected)
                self.assertEqual(dict(context.flags), before_flags)
            self.assertFalse(any(DefaultContext.flags.values()))
        finally:
            for setting in settings:
                setattr(DefaultContext, setting, getattr(original_default, setting))
            DefaultContext.traps = original_default.traps.copy()
            DefaultContext.flags = original_default.flags.copy()

    def test_query_boundaries_exclude_raw_neighbors(self):
        bundle = build_fixture(self.root / "inner-query", synthetic_body(ROWS),
                               query=ClimateQuery(1981, 1983))
        report = annual_mean_differences(bundle)
        self.assertEqual([(row["from"]["year"], row["to"]["year"]) for row in report["rows"]],
                         [(1981, 1982), (1982, 1983)])
        self.assertEqual([row["mean_difference"]["exact_decimal"] for row in report["rows"]],
                         ["-1.5", "0"])
        self.assertEqual(report["input"]["source"]["parsed_coverage"]["start_year"], 1979)
        self.assertEqual(report["input"]["source"]["parsed_coverage"]["end_year"], 1987)

    def test_single_year_retains_complete_available_or_unreturned_ledger_with_zero_intervals(self):
        for year, status in ((1980, "available"), (1984, "not_returned")):
            with self.subTest(year=year):
                bundle = build_fixture(self.root / f"single-{year}", synthetic_body(ROWS),
                                       query=ClimateQuery(year, year))
                report = annual_mean_differences(bundle)
                self.assertEqual(report["rows"], [])
                self.assertEqual(len(report["input"]["rows"]), 1)
                self.assertEqual(report["input"]["rows"][0]["status"], status)
                self.assertEqual(report["summary"], {
                    "requested_year_count": 1, "interval_count": 0,
                    "calculated_count": 0, "not_calculated_count": 0,
                    "endpoint_status_counts": {
                        "from": {"available": 0, "not_returned": 0},
                        "to": {"available": 0, "not_returned": 0},
                    },
                })

    def test_completely_unreported_query_keeps_every_missing_pair(self):
        bundle = build_fixture(self.root / "absent", synthetic_body(ROWS), query=ClimateQuery(1988, 1990))
        report = annual_mean_differences(bundle)
        self.assertEqual([(row["from"]["year"], row["to"]["year"]) for row in report["rows"]],
                         [(1988, 1989), (1989, 1990)])
        self.assertEqual(report["summary"], {
            "requested_year_count": 3, "interval_count": 2,
            "calculated_count": 0, "not_calculated_count": 2,
            "endpoint_status_counts": {
                "from": {"available": 0, "not_returned": 2},
                "to": {"available": 0, "not_returned": 2},
            },
        })
        self.assertTrue(all(row["mean_difference"]["reason"] == "endpoint_unavailable"
                            for row in report["rows"]))

    def test_every_summary_partition_matches_the_complete_interval_universe(self):
        for start, end in ((1980, 1986), (1980, 1980), (1983, 1985), (1988, 1990)):
            bundle = build_fixture(self.root / f"counts-{start}-{end}", synthetic_body(ROWS),
                                   query=ClimateQuery(start, end))
            report = annual_mean_differences(bundle)
            summary = report["summary"]
            self.assertEqual(summary["requested_year_count"], end - start + 1)
            self.assertEqual(summary["interval_count"], end - start)
            self.assertEqual(summary["calculated_count"] + summary["not_calculated_count"], end - start)
            for endpoint in ("from", "to"):
                self.assertEqual(sum(summary["endpoint_status_counts"][endpoint].values()), end - start)
            self.assertEqual(summary["calculated_count"],
                             sum(row["from"]["status"] == row["to"]["status"] == "available"
                                 for row in report["rows"]))

    def test_real_archived_vintage_retains_noaa_origin_and_expected_annual_mean_differences(self):
        report = annual_mean_differences(ROOT / "examples/noaa-global-co2")
        self.assertEqual(report["data_origin"], "noaa_gml")
        self.assertEqual([row["mean_difference"]["exact_decimal"] for row in report["rows"]],
                         ["2.26", "2.38", "2.27", "3.44", "2.84", None])
        self.assertEqual([row["from"]["year"] for row in report["rows"]], list(range(2020, 2026)))
        self.assertEqual(report["rows"][-1]["to"]["status"], "not_returned")

    def test_report_is_read_only_reads_one_manifest_snapshot_and_ignores_derived_files(self):
        before = file_snapshot(self.bundle)
        actual_reader = climate_module.read_bounded_file
        reads = Counter()

        def guarded_reader(filename, limit):
            path = Path(filename).resolve()
            self.assertIn(path, ((self.bundle / "provenance.json").resolve(),
                                 (self.bundle / "raw/co2_annmean_gl.txt").resolve()))
            reads[path] += 1
            return actual_reader(filename, limit)

        with patch.object(climate_module, "read_bounded_file", side_effect=guarded_reader), \
             patch.object(climate_module, "open_noaa", side_effect=AssertionError("Network forbidden")), \
             patch.object(climate_module, "_fetch_snapshot", side_effect=AssertionError("Fetch forbidden")), \
             patch.object(climate_module, "utc_now", side_effect=AssertionError("Timestamp forbidden")), \
             patch("builtins.open", side_effect=AssertionError("Unexpected file access")), \
             patch("pathlib.Path.open", side_effect=AssertionError("Unexpected file access")), \
             patch("pathlib.Path.mkdir", side_effect=AssertionError("Writes forbidden")):
            report = annual_mean_differences(self.bundle)
        self.assertEqual(reads[(self.bundle / "provenance.json").resolve()], 1)
        self.assertEqual(reads[(self.bundle / "raw/co2_annmean_gl.txt").resolve()], 1)
        self.assertEqual(sum(reads.values()), 2)
        self.assertEqual(file_snapshot(self.bundle), before)
        self.assertEqual(report["input"]["original_manifest_sha256"], digest(before["provenance.json"]))

    def test_tampered_csv_attribution_and_manifest_summaries_are_not_evidence(self):
        expected = annual_mean_differences(self.bundle)
        (self.bundle / "data.csv").unlink()
        (self.bundle / "ATTRIBUTION.md").write_text("Invented untrusted source claim", encoding="utf-8")
        manifest_path = self.bundle / "provenance.json"
        manifest = read_json(manifest_path)
        manifest.update({"source": {"unit": "bad"}, "row_count": -100, "counts": {},
                         "data_csv_sha256": "0" * 64})
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        report = annual_mean_differences(self.bundle)
        self.assertEqual(report["input"]["original_manifest_sha256"], digest(manifest_path.read_bytes()))
        self.assertNotEqual(report["input"]["original_manifest_sha256"], expected["input"]["original_manifest_sha256"])
        report["input"]["original_manifest_sha256"] = expected["input"]["original_manifest_sha256"]
        self.assertEqual(report, expected)

    def test_source_validation_is_applied_to_full_archive_before_any_difference(self):
        raw = synthetic_body(ROWS)
        cases = {
            "units": raw.replace(b"micromol/mol", b"millimol/mol"),
            "method": raw.replace(b"computes 200 global", b"computes 201 global"),
            "schema": raw.replace(b"# year mean unc", b"# year mean unc extra"),
            "duplicate-year": raw + b"1987 408.00 0.1\n",
            "outside-query-negative": raw.replace(b"1979 999.00", b"1979 -999.00"),
            "truncated-row": raw.rstrip(b"\n"),
        }
        for label, invalid in cases.items():
            with self.subTest(case=label):
                target = self.root / label
                shutil.copytree(self.bundle, target)
                replace_raw(target, invalid)
                before = file_snapshot(target)
                with self.assertRaises(EvidenceError):
                    annual_mean_differences(target)
                self.assertEqual(file_snapshot(target), before)

    def test_bad_hash_ambiguous_manifest_and_wrong_artifact_are_rejected(self):
        raw_path = self.bundle / "raw/co2_annmean_gl.txt"
        raw_path.write_bytes(raw_path.read_bytes() + b" ")
        with self.assertRaises(EvidenceError):
            annual_mean_differences(self.bundle)
        ambiguous = build_fixture(self.root / "ambiguous", synthetic_body(ROWS))
        manifest_path = ambiguous / "provenance.json"
        manifest_path.write_bytes(manifest_path.read_bytes().replace(
            b'"schema_version": 1', b'"schema_version": 1, "schema_version": 1', 1))
        with self.assertRaises(EvidenceError):
            annual_mean_differences(ambiguous)
        with self.assertRaises(EvidenceError):
            annual_mean_differences(ROOT / "examples/synthetic-population")

    def test_invalid_query_origin_url_and_manifest_schema_are_rejected(self):
        mutations = (
            ("query", {"series": "co2_global_annual", "start_year": 1980, "end_year": True}),
            ("query", {"series": "other_series", "start_year": 1980, "end_year": 1986}),
            ("query", {"series": "co2_global_annual", "start_year": 1980, "end_year": 1986, "extra": 1}),
            ("data_origin", "unknown_origin"),
            ("schema_version", True),
        )
        for index, (field, value) in enumerate(mutations):
            with self.subTest(case=index):
                target = self.root / f"manifest-{index}"
                shutil.copytree(self.bundle, target)
                manifest = read_json(target / "provenance.json")
                manifest[field] = value
                (target / "provenance.json").write_text(json.dumps(manifest), encoding="utf-8")
                with self.assertRaises(EvidenceError):
                    annual_mean_differences(target)
        manifest = read_json(self.bundle / "provenance.json")
        manifest["raw_sources"][0]["url"] = "https://example.invalid/co2.txt"
        (self.bundle / "provenance.json").write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaises(EvidenceError):
            annual_mean_differences(self.bundle)

    def test_traversal_and_symlink_escape_are_rejected(self):
        outside = self.root / "outside.txt"
        outside.write_bytes(synthetic_body(ROWS))
        manifest = read_json(self.bundle / "provenance.json")
        for filename in ("../outside.txt", str(outside), "raw\\outside.txt"):
            with self.subTest(filename=filename):
                manifest["raw_sources"][0]["file"] = filename
                (self.bundle / "provenance.json").write_text(json.dumps(manifest), encoding="utf-8")
                with self.assertRaises(EvidenceError):
                    annual_mean_differences(self.bundle)
        manifest["raw_sources"][0]["file"] = "raw/co2_annmean_gl.txt"
        (self.bundle / "provenance.json").write_text(json.dumps(manifest), encoding="utf-8")
        raw_path = self.bundle / "raw/co2_annmean_gl.txt"
        raw_path.unlink()
        raw_path.symlink_to(outside)
        with self.assertRaises(EvidenceError):
            annual_mean_differences(self.bundle)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "Named pipes are unavailable")
    def test_nonregular_manifest_and_raw_files_fail_without_consuming_a_pipe(self):
        for relative in ("provenance.json", "raw/co2_annmean_gl.txt"):
            with self.subTest(file=relative):
                target = self.root / ("fifo-manifest" if relative == "provenance.json" else "fifo-raw")
                shutil.copytree(self.bundle, target)
                path = target / relative
                path.unlink()
                os.mkfifo(path)
                try:
                    with self.assertRaisesRegex(EvidenceError, "Offline climate bundle failed verification"):
                        annual_mean_differences(target)
                finally:
                    path.unlink()

    def test_complete_json_byte_cap_is_inclusive_and_counts_escaping_and_final_newline(self):
        raw = synthetic_body(ROWS).replace(
            b"# year mean unc", ("# Invented Unicode header: " + "\u4f60\u597d\u202e" * 1000 + "\n# year mean unc").encode())
        bundle = build_fixture(self.root / "unicode", raw)
        report = annual_mean_differences(bundle)
        wire = (json.dumps(report, indent=2, sort_keys=True) + "\n").encode("ascii")
        self.assertGreater(len(wire), len(json.dumps(report, ensure_ascii=False).encode("utf-8")))
        with patch("eco_evidence.climate_differences.MAX_REPORT_BYTES", len(wire)):
            self.assertEqual(annual_mean_differences(bundle), report)
        with patch("eco_evidence.climate_differences.MAX_REPORT_BYTES", len(wire) - 1):
            with self.assertRaisesRegex(EvidenceError, "Complete climate annual-mean differences report exceeds"):
                annual_mean_differences(bundle)

    def test_endpoint_copies_do_not_alias_the_input_ledger_or_each_other(self):
        overview = inspect_climate_bundle(self.bundle)["bundle"]
        original = deepcopy(overview)
        with patch("eco_evidence.climate_differences.inspect_climate_bundle", return_value={"bundle": overview}):
            report = annual_mean_differences(self.bundle)
        self.assertEqual(overview, original)
        report["rows"][0]["to"]["co2_mean"] = "untrusted caller edit"
        self.assertEqual(report["input"], original)
        self.assertEqual(report["rows"][1]["from"]["co2_mean"], "401.3700")


if __name__ == "__main__":
    unittest.main()
