"""Manufacturing share integration with invented WDI-shaped observations."""

from decimal import Decimal
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from eco_evidence.archive import read_bundle
from eco_evidence.core import EvidenceError
from eco_evidence.panel import reconstruct_panel
from eco_evidence.quality import quality_bundle
from eco_evidence.study import export_study
from test_panel import STAMP, mutate_source, read_json, synthetic_bundle


ROOT = Path(__file__).resolve().parents[1]
CODE = "NV.IND.MANF.ZS"


class ManufacturingShareTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "eco_evidence", *map(str, args)], cwd=ROOT,
            capture_output=True, check=True, text=True, timeout=30,
        ).stdout

    def test_code_replays_alias_with_specific_review_date_and_original_sources(self):
        bundle = synthetic_bundle(self.root / "source", "manufacturing", ("USA",), 2020, 2020,
                                  {("USA", 2020): Decimal("12.34567890123456789")})
        replay = self.root / "replay"
        self.cli("fetch", "--indicator", CODE, "--countries", "USA", "--start-year", 2020,
                 "--end-year", 2020, "--offline", bundle, "--output", replay)
        self.assertEqual((replay / "data.csv").read_bytes(), (bundle / "data.csv").read_bytes())
        self.assertEqual(read_bundle(replay)["rows"][0]["value"], "12.34567890123456789")
        manifest = read_json(replay / "provenance.json")
        self.assertEqual(manifest["data_origin"], "synthetic_fixture")
        self.assertEqual(manifest["source"]["id"], "2")
        self.assertEqual(manifest["query"]["indicator"], CODE)
        self.assertEqual({item["retrieved_at"] for item in manifest["raw_sources"]}, {STAMP})
        indicator = manifest["indicator"]
        self.assertEqual(indicator["name"], "Manufacturing, value added (% of GDP)")
        self.assertEqual(indicator["unit"], "% of GDP")
        self.assertEqual(indicator["registry_checked_on"], "2027-01-01")
        for alias in ("gdp", "population", "renewables"):
            previous = synthetic_bundle(self.root / alias, alias, ("USA",), 2020, 2020,
                                        {("USA", 2020): 1})
            original = read_json(previous / "provenance.json")
            self.assertEqual(original["indicator"]["registry_checked_on"], "2026-11-22")

    def test_unit_drift_rejected_even_when_the_supplied_unit_sounds_correct(self):
        for kind in ("metadata", "observation"):
            with self.subTest(kind=kind):
                bundle = synthetic_bundle(self.root / kind, "manufacturing", ("USA",), 2020, 2020,
                                          {("USA", 2020): 18})
                mutate_source(bundle, kind, lambda payload: payload[1][0].update(unit="% of GDP"))
                with self.assertRaisesRegex(EvidenceError, "unit"):
                    read_bundle(bundle)

    def test_changes_distinguish_percentage_points_percent_and_unavailable_values(self):
        bundle = synthetic_bundle(
            self.root / "shares", "manufacturing", ("BRA", "CAN", "IND"), 2020, 2021,
            {("BRA", 2020): 10, ("BRA", 2021): Decimal("12.5"),
             ("CAN", 2020): 0, ("CAN", 2021): 3, ("IND", 2020): None},
        )
        report = json.loads(self.cli("change", "--bundle", bundle, "--from-year", 2020,
                                     "--to-year", 2021, "--format", "json"))
        increase, zero, gap = report["rows"]
        for row in report["rows"]:
            self.assertEqual(row["absolute_change"]["unit"], "percentage points")
            self.assertEqual(row["relative_change_percent"]["unit"], "%")
        self.assertEqual(increase["absolute_change"]["exact_numerator"], "5")
        self.assertEqual(increase["absolute_change"]["exact_denominator"], "2")
        self.assertEqual(increase["relative_change_percent"]["decimal_display"], "25")
        self.assertEqual(zero["absolute_change"]["decimal_display"], "3")
        self.assertEqual(zero["relative_change_percent"]["reason"], "zero_baseline")
        self.assertEqual((gap["from"]["status"], gap["to"]["status"]), ("missing", "not_returned"))
        self.assertEqual(gap["absolute_change"]["reason"], "endpoint_unavailable")
        self.assertIsNone(gap["absolute_change"]["decimal_display"])

    def test_screening_is_inclusive_and_keeps_flagged_values(self):
        values = [Decimal("-0.01"), 0, 100, Decimal("100.00000000000000001")]
        bundle = synthetic_bundle(self.root / "shares", "manufacturing", ("USA",), 2020, 2023,
                                  {("USA", 2020 + i): value for i, value in enumerate(values)})
        rows = quality_bundle(bundle)["rows"]
        self.assertEqual([row["flags"] for row in rows],
                         [["value_below_minimum"], [], [], ["value_above_maximum"]])
        self.assertEqual([row["value"] for row in rows], list(map(str, values)))
        self.assertTrue(all(row["status"] == "available" for row in rows))

    def test_different_share_denominators_do_not_make_the_indicators_interchangeable(self):
        shares, renewables, gdp, people = [
            synthetic_bundle(self.root / alias, alias, ("USA",), 2020, 2020, {("USA", 2020): 10})
            for alias in ("manufacturing", "renewables", "gdp", "population")
        ]
        row, = reconstruct_panel([shares, renewables, gdp])["rows"]
        self.assertEqual(row["manufacturing_unit"], "% of GDP")
        self.assertEqual(row["renewables_unit"], "% of total final energy consumption")
        with self.assertRaisesRegex(EvidenceError, "2–3"):
            reconstruct_panel([shares, renewables, gdp, people])
        with self.assertRaisesRegex(EvidenceError, "renewables"):
            export_study(gdp, people, shares, self.root / "invalid-study")
