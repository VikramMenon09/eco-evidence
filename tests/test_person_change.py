"""Synthetic archives exercise exact ratios and source-specific exclusions."""

from decimal import Decimal, Inexact, ROUND_UP, localcontext
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from eco_evidence.core import EvidenceError, digest
from eco_evidence.person_change import format_person_change, person_change
from test_panel import (STAMP, file_snapshot, read_json, rewrite_manifest,
                        synthetic_bundle)


UNIT = "constant 2015 US$ per person"


class PersonChangeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="eco-person-change-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.serial = 0

    def bundle(self, alias, before, after, country="USA", end=2022, middle=1, **kwargs):
        self.serial += 1
        values = {(country, 2020): before, (country, 2021): middle, (country, end): after}
        return synthetic_bundle(self.root / str(self.serial), alias, (country,), 2020, end,
                                values, **kwargs)

    def calculated(self, quantity, numerator, denominator, display, unit=UNIT):
        self.assertEqual(quantity, {
            "status": "calculated", "reason": None, "unit": unit,
            "exact_numerator": str(numerator), "exact_denominator": str(denominator),
            "decimal_display": display,
        })

    def unavailable(self, quantity, reason, unit=UNIT):
        self.assertEqual(quantity, {
            "status": "not_calculated", "reason": reason, "unit": unit,
            "exact_numerator": None, "exact_denominator": None, "decimal_display": None,
        })

    def test_rising_total_output_can_coincide_with_falling_output_per_person(self):
        gdp = self.bundle("gdp", 120, 150, names={"USA": "Synthetic α GDP"},
                          flags={("USA", 2020): "Estimate\n\x1b"}, revision="2026-11-20")
        population = self.bundle("population", 3, 5, names={"USA": "Synthetic β people"},
                                 flags={("USA", 2020): "Preliminary"})
        (gdp / "data.csv").write_text("not evidence\n", encoding="ascii")
        (population / "data.csv").unlink()
        original = file_snapshot(self.root)
        with patch("eco_evidence.core.open_official", side_effect=AssertionError("Network forbidden")):
            report = person_change(gdp, population, 2020, 2022)
            text = format_person_change(report)
        self.assertEqual(file_snapshot(self.root), original)
        self.assertEqual((report["schema_version"], report["artifact_type"], report["data_origin"]),
                         (1, "gdp_per_person_change_report", "synthetic_fixture"))
        row, = report["rows"]
        self.calculated(row["from"]["gdp_per_person"], 40, 1, "40")
        self.calculated(row["to"]["gdp_per_person"], 30, 1, "30")
        self.calculated(row["absolute_change"], -10, 1, "-10")
        self.calculated(row["relative_change_percent"], -25, 1, "-25", "%")
        self.assertEqual(row["from"]["gdp"]["country_name"], "Synthetic α GDP")
        self.assertEqual(row["from"]["gdp"]["source_obs_status"], "Estimate\n\x1b")
        self.assertEqual(row["from"]["population"]["country_name"], "Synthetic β people")
        self.assertEqual(row["from"]["population"]["source_obs_status"], "Preliminary")
        self.assertTrue(text.isascii() and text.endswith("\n"))
        self.assertNotIn("\x1b", text)
        self.assertIn("Exact: -25/1", text)
        for alias, path, revision in (("gdp", gdp, "2026-11-20"), ("population", population, "2026-11-21")):
            overview = report["inputs"][alias]
            self.assertEqual(overview["source"]["last_updated"], revision)
            manifest = path / "provenance.json"
            self.assertEqual(overview["original_manifest_sha256"], digest(manifest.read_bytes()))
            self.assertIn(overview["original_manifest_sha256"], text)
            self.assertEqual({(raw["url"], raw["sha256"], raw["retrieved_at"]) for raw in overview["raw_sources"]},
                             {(raw["url"], raw["sha256"], STAMP) for raw in read_json(manifest)["raw_sources"]})
            for key in ("from", "to"):
                self.assertIn(json.dumps(row[key][alias], sort_keys=True), text)

    def test_exact_changes_survive_identical_rounded_displays_and_hostile_context(self):
        gdp = self.bundle("gdp", 1, Decimal("1." + "0" * 39 + "1"))
        population = self.bundle("population", 3, 3)
        with localcontext() as context:
            context.prec, context.capitals, context.rounding = 2, 0, ROUND_UP
            context.traps[Inexact] = True
            row, = person_change(gdp, population, 2020, 2022)["rows"]
        self.assertEqual(row["from"]["gdp_per_person"]["decimal_display"],
                         row["to"]["gdp_per_person"]["decimal_display"])
        self.calculated(row["absolute_change"], 1, 3 * 10**40, "3." + "3" * 27 + "E-41")
        self.calculated(row["relative_change_percent"], 1, 10**38, "1E-38", "%")

    def test_extreme_valid_operands_retain_long_fraction_strings(self):
        # Both GDP coefficients use 256 digits. Their exact per-person levels
        # are (10**255 + 1) / 10**55 and (10**255 + 3) / 10**455.
        gdp = self.bundle("gdp", Decimal("1." + "0" * 254 + "1e100"),
                          Decimal("1." + "0" * 254 + "3e-100"))
        population = self.bundle("population", Decimal("1e-100"), Decimal("1e100"))
        original_limit = sys.get_int_max_str_digits()
        try:
            sys.set_int_max_str_digits(640)
            row, = person_change(gdp, population, 2020, 2022)["rows"]
            self.assertEqual(sys.get_int_max_str_digits(), 640)
        finally:
            sys.set_int_max_str_digits(original_limit)
        numerator = Decimal(10**255 + 3 - (10**255 + 1) * 10**400)
        self.calculated(row["absolute_change"], numerator, 10**455, "-1." + "0" * 27 + "E+200")
        self.calculated(row["relative_change_percent"], numerator, Decimal((10**255 + 1) * 10**398),
                        "-100." + "0" * 25, "%")

    def test_missing_omitted_and_zero_sources_keep_all_countries_and_reasons(self):
        countries = ("USA", "IND", "FRA", "DEU", "CAN", "BRA")
        gdp = synthetic_bundle(self.root / "g", "gdp", countries, 2020, 2021, {
            ("BRA", 2020): 0, ("BRA", 2021): 6,
            ("CAN", 2020): 3, ("CAN", 2021): 0,
            ("DEU", 2020): None,
            ("FRA", 2020): 2, ("FRA", 2021): None,
            ("IND", 2020): 0, ("IND", 2021): 1,
            ("USA", 2020): 1, ("USA", 2021): 2,
        })
        population = synthetic_bundle(self.root / "p", "population", countries, 2020, 2021, {
            ("BRA", 2020): 7, ("BRA", 2021): 2,
            ("CAN", 2020): 2, ("CAN", 2021): 3,
            ("DEU", 2021): None,
            ("FRA", 2020): 0, ("FRA", 2021): 0,
            ("IND", 2020): 1, ("IND", 2021): None,
            ("USA", 2021): 2,
        })
        report = person_change(gdp, population, 2020, 2021)
        rows = {row["country_code"]: row for row in report["rows"]}
        self.assertEqual(list(rows), sorted(countries))
        self.calculated(rows["BRA"]["absolute_change"], 3, 1, "3")
        self.unavailable(rows["BRA"]["relative_change_percent"], "zero_baseline", "%")
        self.calculated(rows["CAN"]["absolute_change"], -3, 2, "-1.5")
        self.calculated(rows["CAN"]["relative_change_percent"], -100, 1, "-100", "%")
        for country, key, reason in (
            ("DEU", "from", "gdp_missing;population_not_returned"),
            ("DEU", "to", "gdp_not_returned;population_missing"),
            ("FRA", "from", "population_zero"), ("FRA", "to", "gdp_missing;population_zero"),
            ("IND", "to", "population_missing"), ("USA", "from", "population_not_returned"),
        ):
            self.unavailable(rows[country][key]["gdp_per_person"], reason)
            self.unavailable(rows[country]["absolute_change"], "endpoint_unavailable")
            self.unavailable(rows[country]["relative_change_percent"], "endpoint_unavailable", "%")
        self.assertEqual(report["summary"], {
            "country_count": 6, "both_endpoints_available_count": 2,
            "absolute_calculated_count": 2, "relative_calculated_count": 1,
            "endpoint_status_counts": {key: {"calculated": 3, "not_calculated": 3} for key in ("from", "to")},
            "relative_not_calculated_counts": {"endpoint_unavailable": 4, "zero_baseline": 1},
        })

    def test_rejects_incompatible_inputs_even_when_selected_years_overlap(self):
        gdp = self.bundle("gdp", 1, 2)
        population = self.bundle("population", 3, 4)
        for invalid in (gdp, self.bundle("population", 3, 4, country="CAN"),
                        self.bundle("population", 3, 4, end=2023)):
            with self.subTest(path=invalid), self.assertRaises(EvidenceError):
                person_change(gdp, invalid, 2020, 2022)
        with self.assertRaisesRegex(EvidenceError, "NY.GDP.MKTP.KD"):
            person_change(population, gdp, 2020, 2022)
        manifest = read_json(population / "provenance.json")
        manifest["data_origin"] = "worldbank_api"  # Deliberate mismatch to exercise rejection.
        rewrite_manifest(population, manifest)
        with self.assertRaisesRegex(EvidenceError, "same data origin"):
            person_change(gdp, population, 2020, 2022)

    def test_strict_years_and_operand_bounds_apply_to_selected_sources_only(self):
        gdp = self.bundle("gdp", 1, 2, middle=-1)
        population = self.bundle("population", 2, 4, middle=Decimal("1e101"))
        row, = person_change(gdp, population, 2020, 2022)["rows"]
        self.calculated(row["absolute_change"], 0, 1, "0")
        for years in ((True, 2021), (2020, "2022"), (2020.0, 2022), (2020, 2020),
                      (2022, 2020), (2019, 2021), (2020, 2023)):
            with self.subTest(years=years), self.assertRaises(EvidenceError):
                person_change(gdp, population, *years)
        for alias in ("gdp", "population"):
            for bad in (-1, Decimal("1e-101"), Decimal("1e101"), Decimal("0." + "1" * 257)):
                with self.subTest(alias=alias, bad=bad), self.assertRaises(EvidenceError):
                    person_change(self.bundle("gdp", None, bad if alias == "gdp" else None),
                                  self.bundle("population", None, bad if alias == "population" else None),
                                  2020, 2022)

    def test_hash_and_size_failures_never_return_partial_results(self):
        gdp = self.bundle("gdp", 2, 10)
        population = self.bundle("population", 3, 5)
        report = person_change(gdp, population, 2020, 2022)
        with patch("eco_evidence.person_change.MAX_REPORT_BYTES", 50):
            with self.assertRaisesRegex(EvidenceError, "no partial report"):
                person_change(gdp, population, 2020, 2022)
            with self.assertRaisesRegex(EvidenceError, "no partial report"):
                format_person_change(report)
        raw = population / read_json(population / "provenance.json")["raw_sources"][0]["file"]
        raw.write_bytes(raw.read_bytes() + b" ")
        with self.assertRaises(EvidenceError):
            person_change(gdp, population, 2020, 2022)
