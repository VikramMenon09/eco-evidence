"""Exercise the public offline command and complete literal text report."""

from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from eco_evidence import __version__
from eco_evidence.change import endpoint_change
from eco_evidence.change_text import render_change_text
from eco_evidence.core import EvidenceError
from test_panel import file_snapshot, synthetic_bundle

ROOT = Path(__file__).resolve().parents[1]
REAL = ROOT / "examples/output-energy-study/inputs"
SYNTHETIC = ROOT / "examples/synthetic-population"
GUARDED_MAIN = r'''
import os, runpy, sys
sys.dont_write_bytecode = True
def guard(event, args):
    if event in ("socket.connect", "socket.getaddrinfo", "os.mkdir", "os.remove", "os.rename", "os.rmdir"):
        raise AssertionError("Unexpected network or filesystem mutation: " + event)
    if event == "open":
        path, mode, flags = args
        if isinstance(path, (str, bytes)) and os.fsdecode(path).endswith("/data.csv"):
            raise AssertionError("Derived CSV must not be read")
        if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
            raise AssertionError("Unexpected writable file")
sys.addaudithook(guard)
sys.argv = ["eco-evidence", *sys.argv[1:]]
runpy.run_module("eco_evidence", run_name="__main__")
'''


class ChangeCLITests(unittest.TestCase):
    def run_cli(self, *args, command="change"):
        return subprocess.run(
            [sys.executable, "-c", GUARDED_MAIN, command, *map(str, args)], cwd=ROOT,
            env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="ascii"),
            capture_output=True, timeout=30,
        )

    def test_person_change_is_offline_read_only_and_explains_unavailable_ratios(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            gdp = synthetic_bundle(root / "gdp", "gdp", ("USA",), 2020, 2021,
                                   {("USA", 2020): 0, ("USA", 2021): 12})
            population = synthetic_bundle(root / "pop", "population", ("USA",), 2020, 2021,
                                          {("USA", 2020): 4, ("USA", 2021): 0})
            args = ["--gdp-bundle", gdp, "--population-bundle", population,
                    "--from-year", "2020", "--to-year", "2021"]
            for extra in ([], ["--format", "json"]):
                result = self.run_cli(*args, *extra, command="person-change")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stderr, b"")
                self.assertTrue(result.stdout.isascii())
                self.assertIn(b"population_zero", result.stdout)
                self.assertIn(b"endpoint_unavailable", result.stdout)
                self.assertIn(b"synthetic_fixture", result.stdout)
            row, = json.loads(result.stdout)["rows"]
            self.assertEqual(row["from"]["gdp_per_person"]["decimal_display"], "0")
            self.assertIsNone(row["to"]["gdp_per_person"]["decimal_display"])

    def test_person_change_rejects_mismatches_without_partial_output(self):
        for population, start, end in [(REAL / "gdp", 2019, 2023), (SYNTHETIC, 2020, 2021),
                                       (REAL / "population", 2021, 2019), (REAL / "population", 2018, 2021)]:
            with self.subTest(population=population, start=start, end=end):
                result = self.run_cli("--gdp-bundle", REAL / "gdp", "--population-bundle", population,
                                      "--from-year", start, "--to-year", end, "--format", "json",
                                      command="person-change")
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(result.stdout, b"")
                self.assertNotIn(b"Traceback", result.stderr)

    def test_default_text_and_json_preserve_all_real_countries_and_lineage(self):
        before = file_snapshot(REAL)
        args = ["--bundle", REAL / "renewables", "--from-year", 2019, "--to-year", 2021]
        default, text, encoded = (self.run_cli(*args, *extra) for extra in
                                  ([], ["--format", "text"], ["--format", "json"]))
        for result in (default, text, encoded):
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, b"")
            result.stdout.decode("ascii")
        self.assertEqual(default.stdout, text.stdout)
        self.assertEqual(encoded.stdout, self.run_cli(*args, "--format", "json").stdout)
        report = json.loads(encoded.stdout)
        self.assertEqual(report["tool_version"], __version__)
        self.assertEqual(report["data_origin"], "worldbank_api")
        self.assertEqual([r["country_code"] for r in report["rows"]], ["BRA", "CAN", "DEU", "IND", "USA", "ZAF"])
        self.assertEqual(report["summary"]["absolute_calculated_count"], 6)
        self.assertEqual(report["summary"]["relative_calculated_count"], 6)
        self.assertTrue(all(r["absolute_change"]["unit"] == "percentage points" for r in report["rows"]))
        self.assertIn(b"rounded display", text.stdout)
        for source in report["input"]["raw_sources"]:
            self.assertIn(source["sha256"].encode(), text.stdout)
            self.assertIn(source["retrieved_at"].encode(), text.stdout)
        self.assertEqual(before, file_snapshot(REAL))

    def test_unavailable_endpoints_remain_without_substituting_another_year(self):
        report = json.loads(self.run_cli("--bundle", REAL / "renewables", "--from-year", 2019,
                                        "--to-year", 2023, "--format", "json").stdout)
        self.assertEqual(report["summary"]["country_count"], 6)
        self.assertEqual(report["summary"]["absolute_calculated_count"], 0)
        for row in report["rows"]:
            self.assertEqual(row["to"]["year"], 2023)
            self.assertEqual(row["to"]["status"], "missing")
            self.assertEqual(row["absolute_change"]["reason"], "endpoint_unavailable")
        report = json.loads(self.run_cli("--bundle", SYNTHETIC, "--from-year", 2020,
                                        "--to-year", 2022, "--format", "json").stdout)
        self.assertEqual(report["rows"][0]["from"]["status"], "not_returned")
        self.assertEqual(report["rows"][0]["to"]["value"], "0")

    def test_text_contains_each_source_field_exact_fraction_and_declared_method(self):
        with tempfile.TemporaryDirectory() as directory:
            bundle = synthetic_bundle(Path(directory) / "input", "renewables", ("USA", "CAN"), 2020, 2022,
                {("USA", 2020): 3, ("USA", 2022): 4, ("CAN", 2020): 0, ("CAN", 2022): Decimal("1.25")},
                names={"USA": "Invented caf\u00e9\nCountry\x1b[2J"},
                flags={("USA", 2022): "Invented\tflag\x1b"})
            report = endpoint_change(bundle, 2020, 2022)
            text = render_change_text(report)
            self.assertTrue(text.isascii())
            self.assertNotIn("\x1b", text)
            self.assertIn("zero_baseline", text)
            self.assertIn("100/3", text)
            self.assertIn("33.33333333333333333333333333", text)
            for row in report["rows"]:
                self.assertIn("Country " + row["country_code"], text)
                for endpoint in ("from", "to"):
                    self.assertIn(json.dumps(row[endpoint], ensure_ascii=True, sort_keys=True), text)
                for kind in ("absolute_change", "relative_change_percent"):
                    quantity = row[kind]
                    if quantity["status"] == "calculated":
                        self.assertIn(quantity["exact_numerator"] + "/" + quantity["exact_denominator"], text)
                        self.assertIn(quantity["decimal_display"], text)
                    else:
                        self.assertIn(quantity["reason"], text)
            for key, value in report["methodology"].items():
                self.assertIn(key + ": " + json.dumps(value, ensure_ascii=True, sort_keys=True), text)
            for note in report["limitations"]:
                self.assertIn(json.dumps(note, ensure_ascii=True), text)

    def test_derived_csv_and_manifest_summaries_are_not_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            bundle = Path(directory) / "input"
            shutil.copytree(REAL / "gdp", bundle)
            (bundle / "data.csv").write_text("Not evidence. Must not be opened.")
            path = bundle / "provenance.json"
            manifest = json.loads(path.read_bytes())
            manifest["counts"] = {"available": 0}
            manifest["indicator"]["unit"] = "false unit"
            path.write_text(json.dumps(manifest))
            before = file_snapshot(bundle)
            result = self.run_cli("--bundle", bundle, "--from-year", 2019, "--to-year", 2021, "--format", "json")
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["summary"]["absolute_calculated_count"], 6)
            self.assertEqual(report["input"]["indicator"]["unit"], "constant 2015 US$")
            self.assertEqual(report["input"]["original_manifest_sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertEqual(before, file_snapshot(bundle))

    def test_failures_emit_no_partial_report_or_archive_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            corrupt = Path(directory) / "corrupt"
            shutil.copytree(SYNTHETIC, corrupt)
            raw = next((corrupt / "raw").glob("*"))
            raw.write_bytes(raw.read_bytes() + b" ")
            before = file_snapshot(corrupt)
            for bundle, start, end in ((SYNTHETIC, 2020, 2020), (SYNTHETIC, 2022, 2021),
                    (SYNTHETIC, 2019, 2022), (SYNTHETIC, 2020, 2023), (corrupt, 2020, 2022),
                    (ROOT / "examples/noaa-global-co2", 2020, 2022),
                    (Path(directory) / "absent", 2020, 2022), (SYNTHETIC, "nonsense", 2022)):
                with self.subTest(bundle=bundle, start=start, end=end):
                    result = self.run_cli("--bundle", bundle, "--from-year", start, "--to-year", end)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertEqual(result.stdout, b"")
                    self.assertNotIn(b"Traceback", result.stderr)
            self.assertEqual(before, file_snapshot(corrupt))

    def test_text_bound_refuses_complete_report(self):
        report = endpoint_change(SYNTHETIC, 2020, 2022)
        with patch("eco_evidence.change_text.MAX_REPORT_BYTES", 100):
            with self.assertRaisesRegex(EvidenceError, "no partial report"):
                render_change_text(report)

    @unittest.skipUnless(os.name == "posix", "POSIX closed stdout")
    def test_closed_stdout_is_a_clean_failure(self):
        launcher = "import os,sys;os.close(1);os.execv(sys.executable,[sys.executable,'-m','eco_evidence','change',*sys.argv[1:]])"
        result = subprocess.run([sys.executable, "-c", launcher, "--bundle", str(SYNTHETIC),
                                 "--from-year", "2020", "--to-year", "2022"],
                                cwd=ROOT, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, b"")
        self.assertNotIn(b"Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
