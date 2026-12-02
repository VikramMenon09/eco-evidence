"""Endpoint arithmetic checked with invented values and attributed archives."""

from copy import deepcopy
from decimal import (Decimal, DefaultContext, Inexact, ROUND_UP, Rounded,
                     localcontext)
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from eco_evidence import __version__, change
from eco_evidence.archive import read_bundle
from eco_evidence.core import EvidenceError, digest
from eco_evidence.inspection import _bounded_json, _overview
from test_panel import (STAMP, file_snapshot, mutate_source, read_json,
                        rewrite_manifest, synthetic_bundle)

ROOT = Path(__file__).resolve().parents[1]
REAL = ROOT / "examples/output-energy-study/inputs"
CALCULATION_FIELDS = {"status", "reason", "exact_numerator", "exact_denominator",
                      "decimal_display", "unit"}


def context_state(context):
    return {key: getattr(context, key).copy() if key in ("flags", "traps")
            else getattr(context, key)
            for key in ("prec", "rounding", "Emin", "Emax", "capitals", "clamp", "flags", "traps")}


class EndpointChangeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="eco-endpoint-change-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.serial = 0

    def bundle(self, before, after, alias="gdp", **kwargs):
        self.serial += 1
        return synthetic_bundle(self.root / f"bundle-{self.serial}", alias, ("USA",), 2020, 2021,
                                {("USA", 2020): before, ("USA", 2021): after}, **kwargs)

    def calculated(self, actual, numerator, denominator, display, unit):
        self.assertEqual(actual, {
            "status": "calculated", "reason": None,
            "exact_numerator": str(numerator), "exact_denominator": str(denominator),
            "decimal_display": display, "unit": unit,
        })

    def unavailable(self, actual, reason, unit):
        self.assertEqual(actual, {
            "status": "not_calculated", "reason": reason, "exact_numerator": None,
            "exact_denominator": None, "decimal_display": None, "unit": unit,
        })

    def test_hand_worked_mixed_sign_and_availability_cases_preserve_all_countries(self):
        countries = ("FRA", "EGY", "DEU", "ESP", "CHN", "CHL", "CAN", "BRA", "AUS", "ARG")
        values = {
            ("ARG", 2020): 100, ("ARG", 2021): 125,
            ("AUS", 2020): 20, ("AUS", 2021): -5,
            ("BRA", 2020): 0, ("BRA", 2021): 7,
            ("CAN", 2020): -10, ("CAN", 2021): 5,
            ("CHL", 2020): -5, ("CHL", 2021): -8,
            ("CHN", 2020): None, ("CHN", 2021): 5,
            ("DEU", 2020): 3, ("DEU", 2021): None,
            ("EGY", 2021): 2, ("ESP", 2020): 2, ("FRA", 2020): None,
        }
        bundle = synthetic_bundle(self.root / "mixed", "gdp", countries, 2020, 2021, values)
        report = change.endpoint_change(bundle, 2020, 2021)
        rows = {row["country_code"]: row for row in report["rows"]}
        self.assertEqual(list(rows), sorted(countries))
        for country, difference in (("ARG", 25), ("AUS", -25), ("BRA", 7), ("CAN", 15), ("CHL", -3)):
            self.calculated(rows[country]["absolute_change"], difference, 1, str(difference), "constant 2015 US$")
        self.calculated(rows["ARG"]["relative_change_percent"], 25, 1, "25", "%")
        self.calculated(rows["AUS"]["relative_change_percent"], -125, 1, "-125", "%")
        self.unavailable(rows["BRA"]["relative_change_percent"], "zero_baseline", "%")
        for country in ("CAN", "CHL"):
            self.unavailable(rows[country]["relative_change_percent"], "negative_baseline", "%")
        for country in ("CHN", "DEU", "EGY", "ESP", "FRA"):
            self.unavailable(rows[country]["absolute_change"], "endpoint_unavailable", "constant 2015 US$")
            self.unavailable(rows[country]["relative_change_percent"], "endpoint_unavailable", "%")
        self.assertEqual(report["summary"], {
            "country_count": 10, "both_endpoints_available_count": 5,
            "absolute_calculated_count": 5, "relative_calculated_count": 2,
            "endpoint_status_counts": {
                "from": {"available": 7, "missing": 2, "not_returned": 1},
                "to": {"available": 7, "missing": 1, "not_returned": 2},
            },
            "relative_not_calculated_counts": {
                "endpoint_unavailable": 5, "zero_baseline": 1, "negative_baseline": 2,
            },
        })

    def test_renewable_share_change_uses_percentage_points_and_separate_relative_percent(self):
        report = change.endpoint_change(self.bundle(20, 25, "renewables"), 2020, 2021)
        row = report["rows"][0]
        self.calculated(row["absolute_change"], 5, 1, "5", "percentage points")
        self.calculated(row["relative_change_percent"], 25, 1, "25", "%")
        self.assertEqual(row["from"]["unit"], "% of total final energy consumption")
        self.assertEqual(row["to"]["unit"], "% of total final energy consumption")
        unavailable = change.endpoint_change(self.bundle(None, 25, "renewables"), 2020, 2021)["rows"][0]
        self.unavailable(unavailable["absolute_change"], "endpoint_unavailable", "percentage points")

    def test_available_values_outside_economic_review_domains_still_get_mathematical_changes(self):
        for before, after, absolute, relative in ((100, 150, 50, 50), (20, -5, -25, -125)):
            row = change.endpoint_change(self.bundle(before, after, "renewables"), 2020, 2021)["rows"][0]
            self.calculated(row["absolute_change"], absolute, 1, str(absolute), "percentage points")
            self.calculated(row["relative_change_percent"], relative, 1, str(relative), "%")

    def test_zero_endpoints_unchanged_values_and_negative_zero_keep_explicit_meaning(self):
        for before, after, difference, percent, reason in (
            (10, 0, -10, -100, None), (10, 10, 0, 0, None),
            (0, 0, 0, None, "zero_baseline"), (Decimal("-0E+999999999"), 3, 3, None, "zero_baseline"),
            (Decimal("0E-999999999"), 0, 0, None, "zero_baseline"),
        ):
            with self.subTest(before=before, after=after):
                row = change.endpoint_change(self.bundle(before, after, "population"), 2020, 2021)["rows"][0]
                self.calculated(row["absolute_change"], difference, 1, str(difference), "people")
                if reason:
                    self.unavailable(row["relative_change_percent"], reason, "%")
                else:
                    self.calculated(row["relative_change_percent"], percent, 1, str(percent), "%")
                self.assertEqual(row["from"]["value"], str(before))

    def test_endpoint_unavailability_takes_precedence_over_nonpositive_baseline(self):
        for start in (0, -1):
            row = change.endpoint_change(self.bundle(start, None), 2020, 2021)["rows"][0]
            self.unavailable(row["relative_change_percent"], "endpoint_unavailable", "%")

    def test_exact_difference_survives_far_beyond_display_precision(self):
        # A 256-digit coefficient: the endpoints differ by 10^-155 at a 10^100 level.
        before = Decimal("1E+100")
        after = Decimal("1" + "0" * 254 + "1E-155")
        row = change.endpoint_change(self.bundle(before, after), 2020, 2021)["rows"][0]
        self.calculated(row["absolute_change"], 1, "1" + "0" * 155, "1E-155", "constant 2015 US$")
        self.calculated(row["relative_change_percent"], 1, "1" + "0" * 253, "1E-253", "%")
        self.assertNotEqual(row["from"]["value"], row["to"]["value"])

    def test_repeating_relative_fraction_and_half_even_display_have_independent_oracles(self):
        row = change.endpoint_change(self.bundle(3, 4), 2020, 2021)["rows"][0]
        self.calculated(row["relative_change_percent"], 100, 3, "33.33333333333333333333333333", "%")
        for token, display in (
            ("1.2345678901234567890123456785", "1.234567890123456789012345678"),
            ("1.2345678901234567890123456795", "1.234567890123456789012345680"),
        ):
            row = change.endpoint_change(self.bundle(0, Decimal(token)), 2020, 2021)["rows"][0]
            # Both terminating inputs reduce by 5; the exact rational is not the rounded display.
            numerator = int(token.replace(".", "")) // 5
            self.calculated(row["absolute_change"], numerator, 2 * 10 ** 27, display, "constant 2015 US$")

    def test_supported_magnitude_endpoints_can_produce_a_larger_relative_result(self):
        row = change.endpoint_change(self.bundle(Decimal("1E-100"), Decimal("1E+100")), 2020, 2021)["rows"][0]
        self.calculated(row["absolute_change"], 10 ** 200 - 1, 10 ** 100,
                        "1.000000000000000000000000000E+100", "constant 2015 US$")
        self.calculated(row["relative_change_percent"], 100 * (10 ** 200 - 1), 1,
                        "1.000000000000000000000000000E+202", "%")

    def test_hostile_current_and_default_decimal_contexts_do_not_change_source_or_results(self):
        bundle = self.bundle(Decimal("3E-50"), Decimal("4E-50"))
        expected = change.endpoint_change(bundle, 2020, 2021)
        expected_bytes = _bounded_json(expected, change.MAX_REPORT_BYTES, "test")
        defaults = context_state(DefaultContext)
        try:
            DefaultContext.prec = 2
            DefaultContext.rounding = ROUND_UP
            DefaultContext.Emin = -1
            DefaultContext.Emax = 1
            DefaultContext.capitals = 0
            DefaultContext.clamp = 1
            for signal in DefaultContext.traps:
                DefaultContext.traps[signal] = True
                DefaultContext.flags[signal] = True
            with localcontext() as ambient:
                ambient.prec = 3
                ambient.rounding = ROUND_UP
                ambient.Emin = -2
                ambient.Emax = 2
                ambient.capitals = 0
                ambient.clamp = 1
                ambient.traps[Inexact] = ambient.traps[Rounded] = True
                before = context_state(ambient)
                actual = change.endpoint_change(bundle, 2020, 2021)
                self.assertEqual(context_state(ambient), before)
                self.assertEqual(_bounded_json(actual, change.MAX_REPORT_BYTES, "test"), expected_bytes)
                self.assertEqual(actual["rows"][0]["from"]["value"], "3E-50")
        finally:
            for key, value in defaults.items():
                setattr(DefaultContext, key, value)

    def test_selected_available_operand_limits_fail_before_fraction_even_with_other_endpoint_missing(self):
        bad = (Decimal("1E+101"), Decimal("-1E+101"), Decimal("1E-101"),
               Decimal("-1E-101"), Decimal("1." + "2" * 256), Decimal("1." + "0" * 256))
        for number in bad:
            with self.subTest(number=number):
                bundle = self.bundle(number, None)
                before = file_snapshot(bundle)
                with patch.object(change, "Fraction", side_effect=AssertionError("Unbounded Fraction conversion")):
                    with self.assertRaisesRegex(EvidenceError, "Endpoint operand exceeds"):
                        change.endpoint_change(bundle, 2020, 2021)
                self.assertEqual(file_snapshot(bundle), before)
        # The digit check also applies before zero's special magnitude handling.
        bundle = self.bundle(0, None)
        with patch.object(change, "MAX_COEFFICIENT_DIGITS", 0):
            with self.assertRaisesRegex(EvidenceError, "coefficient limit"):
                change.endpoint_change(bundle, 2020, 2021)

    def test_out_of_bounds_to_value_fails_whole_report_and_nonselected_values_do_not_enter_arithmetic(self):
        bundle = self.bundle(None, Decimal("1E+101"))
        with self.assertRaisesRegex(EvidenceError, "Endpoint operand exceeds"):
            change.endpoint_change(bundle, 2020, 2021)
        middle = synthetic_bundle(self.root / "middle", "gdp", ("USA",), 2020, 2022,
                                  {("USA", 2020): 1, ("USA", 2021): Decimal("1E+1000"), ("USA", 2022): 2})
        row = change.endpoint_change(middle, 2020, 2022)["rows"][0]
        self.calculated(row["absolute_change"], 1, 1, "1", "constant 2015 US$")
        self.assertEqual((row["from"]["year"], row["to"]["year"]), (2020, 2022))
        with self.assertRaises(EvidenceError):
            change.endpoint_change(middle, 2020, 2021)

    def test_no_nearest_year_substitution_even_when_intermediate_values_are_available(self):
        bundle = synthetic_bundle(self.root / "no-substitution", "population", ("USA", "CAN"), 2020, 2024,
                                  {("USA", 2020): None, ("USA", 2021): 10, ("USA", 2023): 20,
                                   ("CAN", 2020): 5, ("CAN", 2022): 10, ("CAN", 2024): None})
        report = change.endpoint_change(bundle, 2020, 2024)
        self.assertEqual(report["summary"]["country_count"], 2)
        self.assertEqual(report["summary"]["absolute_calculated_count"], 0)
        self.assertEqual([r["to"]["status"] for r in report["rows"]], ["missing", "not_returned"])
        self.assertTrue(all(r["from"]["year"] == 2020 and r["to"]["year"] == 2024 for r in report["rows"]))

    def test_years_require_strict_integers_ascending_distinct_and_within_original_query(self):
        for start, end in ((True, 2021), (2020, False), (2020.0, 2021), (2020, "2021"),
                           (None, 2021), (Decimal(2020), 2021), (2021, 2020), (2020, 2020)):
            with self.subTest(start=start, end=end), patch.object(change, "read_bundle") as read:
                with self.assertRaises(EvidenceError):
                    change.endpoint_change("unused", start, end)
                read.assert_not_called()
        bundle = self.bundle(1, 2)
        for start, end in ((2019, 2021), (2020, 2022), (0, 2021), (2020, 10 ** 20)):
            with self.subTest(start=start, end=end), self.assertRaisesRegex(EvidenceError, "recorded query"):
                change.endpoint_change(bundle, start, end)

    def test_complete_copied_source_snapshots_retain_names_flags_values_and_metadata(self):
        bundle = self.bundle(Decimal("12.3400"), Decimal("14.500"),
                             names={"USA": "Synthetic café\nname"},
                             flags={("USA", 2020): "Invented estimate\tflag", ("USA", 2021): "P"})
        archive = read_bundle(bundle)
        original_rows = deepcopy(archive["rows"])
        with patch.object(change, "read_bundle", return_value=archive):
            report = change.endpoint_change(bundle, 2020, 2021)
        row = report["rows"][0]
        self.assertEqual(row["from"], original_rows[0])
        self.assertEqual(row["to"], original_rows[1])
        self.assertIsNot(row["from"], archive["rows"][0])
        self.assertIsNot(row["to"], archive["rows"][1])
        self.assertEqual((row["from"]["value"], row["to"]["value"]), ("12.3400", "14.500"))
        self.assertEqual(report["input"], _overview(archive))
        self.assertEqual(report["input"]["original_manifest_sha256"], digest((bundle / "provenance.json").read_bytes()))
        self.assertTrue(all(source["retrieved_at"] == STAMP for source in report["input"]["raw_sources"]))
        self.assertIn("no indicator-specific", report["input"]["licensing"]["scope"])
        row["from"]["value"] = "modified report copy"
        self.assertEqual(archive["rows"], original_rows)

    def test_readonly_reconstruction_never_uses_stored_csv_or_derived_metadata(self):
        bundle = self.bundle(2, 5)
        expected = change.endpoint_change(bundle, 2020, 2021)
        (bundle / "data.csv").unlink()
        manifest = read_json(bundle / "provenance.json")
        manifest["counts"] = {"available": 99999}
        manifest["row_count"] = 99999
        manifest["indicator"]["unit"] = "untrusted derived unit"
        rewrite_manifest(bundle, manifest)
        before = file_snapshot(bundle)
        with patch("eco_evidence.core.open_official", side_effect=AssertionError("Network forbidden")), \
                patch("socket.socket", side_effect=AssertionError("Socket forbidden")), \
                patch.object(Path, "write_bytes", side_effect=AssertionError("Writing forbidden")), \
                patch.object(Path, "write_text", side_effect=AssertionError("Writing forbidden")), \
                patch.object(Path, "mkdir", side_effect=AssertionError("Writing forbidden")):
            actual = change.endpoint_change(bundle, 2020, 2021)
        self.assertEqual(actual["rows"], expected["rows"])
        self.assertEqual(actual["summary"], expected["summary"])
        self.assertEqual(actual["input"]["indicator"], expected["input"]["indicator"])
        self.assertNotEqual(actual["input"]["original_manifest_sha256"], expected["input"]["original_manifest_sha256"])
        self.assertEqual(file_snapshot(bundle), before)

    def test_corrupt_hash_query_duplicate_observation_or_unit_is_rejected(self):
        bundle = self.bundle(1, 2)
        source = bundle / "raw/003.json"
        original = source.read_bytes()
        source.write_bytes(original + b"\n")
        before = file_snapshot(bundle)
        with self.assertRaises(EvidenceError):
            change.endpoint_change(bundle, 2020, 2021)
        self.assertEqual(file_snapshot(bundle), before)
        source.write_bytes(original)
        manifest_path = bundle / "provenance.json"
        manifest_bytes = manifest_path.read_bytes()
        manifest = json.loads(manifest_bytes)
        manifest["query"]["end_year"] = 2022
        rewrite_manifest(bundle, manifest)
        with self.assertRaises(EvidenceError):
            change.endpoint_change(bundle, 2020, 2021)
        manifest_path.write_bytes(manifest_bytes)
        mutate_source(bundle, "metadata", lambda payload: payload[1][0].update(unit="thousands"))
        with self.assertRaises(EvidenceError):
            change.endpoint_change(bundle, 2020, 2021)

        def duplicate(payload):
            payload[1].append(deepcopy(payload[1][0]))
            payload[0]["total"] += 1

        other = self.bundle(1, 2)
        mutate_source(other, "observation", duplicate)
        with self.assertRaises(EvidenceError):
            change.endpoint_change(other, 2020, 2021)

    def test_real_archived_queries_retain_six_countries_and_unavailable_endpoints(self):
        for alias in ("gdp", "population", "renewables"):
            with self.subTest(alias=alias):
                early = change.endpoint_change(REAL / alias, 2019, 2021)
                later = change.endpoint_change(REAL / alias, 2019, 2023)
                self.assertEqual(early["input"]["row_count"], 30)
                self.assertEqual(early["summary"]["country_count"], 6)
                self.assertEqual(early["summary"]["both_endpoints_available_count"], 6)
                self.assertEqual(early["summary"]["relative_calculated_count"], 6)
                self.assertEqual(later["summary"]["country_count"], 6)
                self.assertEqual([row["country_code"] for row in later["rows"]], ["BRA", "CAN", "DEU", "IND", "USA", "ZAF"])
                self.assertEqual(later["data_origin"], "worldbank_api")
                count = 0 if alias == "renewables" else 6
                self.assertEqual(later["summary"]["absolute_calculated_count"], count)
                self.assertEqual(later["summary"]["relative_calculated_count"], count)
                self.assertEqual(later["summary"]["endpoint_status_counts"]["to"], {
                    "available": count, "missing": 6 - count, "not_returned": 0,
                })

    def test_summary_reconciles_endpoint_statuses_and_all_calculation_reasons(self):
        report = change.endpoint_change(ROOT / "examples/synthetic-gdp", 2021, 2023)
        summary = report["summary"]
        self.assertEqual(summary["country_count"], len(report["rows"]))
        for counts in summary["endpoint_status_counts"].values():
            self.assertEqual(sum(counts.values()), summary["country_count"])
            self.assertEqual(set(counts), {"available", "missing", "not_returned"})
        self.assertEqual(summary["both_endpoints_available_count"], summary["absolute_calculated_count"])
        self.assertEqual(summary["relative_calculated_count"] + sum(summary["relative_not_calculated_counts"].values()), summary["country_count"])
        self.assertEqual(summary["absolute_calculated_count"] + summary["relative_not_calculated_counts"]["endpoint_unavailable"], summary["country_count"])

    def test_report_contract_documents_exact_arithmetic_bounds_and_no_inferred_path(self):
        report = change.endpoint_change(self.bundle(3, 4), 2020, 2021)
        self.assertEqual(set(report), {"schema_version", "artifact_type", "tool", "tool_version", "data_origin",
                                       "from_year", "to_year", "input", "methodology", "summary", "rows", "limitations"})
        self.assertEqual((report["schema_version"], report["artifact_type"], report["tool"], report["tool_version"]),
                         (1, "endpoint_change_report", "eco-evidence", __version__))
        self.assertEqual(set(report["rows"][0]), {"country_code", "from", "to", "absolute_change", "relative_change_percent"})
        self.assertEqual(set(report["rows"][0]["absolute_change"]), CALCULATION_FIELDS)
        self.assertEqual((change.MAX_COEFFICIENT_DIGITS, change.MIN_EXPONENT, change.MAX_EXPONENT, change.PRECISION), (256, -100, 100, 28))
        numeric = report["methodology"]["numeric_representation"]
        self.assertEqual(numeric["decimal_display_rounding"], "ROUND_HALF_EVEN")
        self.assertEqual(numeric["decimal_display_significant_digits"], 28)
        self.assertIs(numeric["decimal_display_is_authoritative"], False)
        self.assertEqual(numeric["display_context_adjusted_exponent_range"], [-1000, 1000])
        self.assertIn("not a data-quality certification", " ".join(report["limitations"]))
        self.assertIn("No intermediate path", " ".join(report["limitations"]))
        self.assertIn("Only the selected years", " ".join(report["limitations"]))

    def test_complete_ascii_json_is_deterministic_and_bounded_before_return(self):
        bundle = self.bundle(3, 4, names={"USA": "Synthetic café\nname"})
        report = change.endpoint_change(bundle, 2020, 2021)
        raw = _bounded_json(report, change.MAX_REPORT_BYTES, "test")
        self.assertEqual(change.MAX_REPORT_BYTES, 5_000_000)
        self.assertTrue(raw.isascii())
        self.assertIn(b"caf\\u00e9", raw)
        self.assertEqual(json.loads(raw), report)
        self.assertEqual(_bounded_json(change.endpoint_change(bundle, 2020, 2021), change.MAX_REPORT_BYTES, "test"), raw)
        with patch.object(change, "MAX_REPORT_BYTES", len(raw)):
            self.assertEqual(change.endpoint_change(bundle, 2020, 2021), report)
        with patch.object(change, "MAX_REPORT_BYTES", len(raw) - 1):
            with self.assertRaisesRegex(EvidenceError, "Complete endpoint change report exceeds"):
                change.endpoint_change(bundle, 2020, 2021)


if __name__ == "__main__":
    unittest.main()
