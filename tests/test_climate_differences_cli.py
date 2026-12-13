"""Exercise exact annual-mean differences through the read-only CLI boundary."""

from contextlib import redirect_stderr
from fractions import Fraction
import hashlib
import io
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
from eco_evidence.cli import main
from eco_evidence.climate_differences import annual_mean_differences
from eco_evidence.climate_differences_text import render_climate_differences_text
from eco_evidence.core import EvidenceError
from test_climate_inspection_cli import GUARDED_MAIN, snapshot, write_fixture

ROOT = Path(__file__).resolve().parents[1]
REAL = ROOT / "examples/noaa-global-co2"
GUARDED_DIFFERENCES = GUARDED_MAIN.replace('"climate-inspect"', '"climate-differences"')
SYNTHETIC_ROWS = (
    "1979 400.10 00.0\n1980 399.90 0.20\n1981 0399.9000 00.0\n"
    "1983 400.000000000000000000000000000001 0.0001\n"
    "1984 400.000000000000000000000000000002 0.01\n"
)


class ClimateDifferencesCLITests(unittest.TestCase):
    def run_cli(self, *arguments, guarded=True):
        command = ([sys.executable, "-c", GUARDED_DIFFERENCES] if guarded else
                   [sys.executable, "-m", "eco_evidence", "climate-differences"])
        return subprocess.run(
            [*command, *map(str, arguments)], cwd=ROOT,
            env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="ascii"),
            capture_output=True, timeout=30,
        )

    def test_real_archive_exact_differences_and_complete_source_context_in_both_formats(self):
        before = snapshot(REAL)
        default = self.run_cli("--bundle", REAL)
        text = self.run_cli("--bundle", REAL, "--format", "text")
        encoded = self.run_cli("--bundle", REAL, "--format", "json")
        again = self.run_cli("--bundle", REAL, "--format", "json", guarded=False)
        for result in (default, text, encoded, again):
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, b"")
            result.stdout.decode("ascii")
        self.assertEqual(default.stdout, text.stdout)
        self.assertEqual(encoded.stdout, again.stdout)
        report = json.loads(encoded.stdout)
        self.assertEqual(report["tool_version"], __version__)
        self.assertEqual(report["artifact_type"], "climate_annual_mean_differences")
        self.assertEqual(report["summary"], {
            "requested_year_count": 7, "interval_count": 6,
            "calculated_count": 5, "not_calculated_count": 1,
            "endpoint_status_counts": {"from": {"available": 6, "not_returned": 0},
                                       "to": {"available": 5, "not_returned": 1}},
        })
        expected = ["2.26", "2.38", "2.27", "3.44", "2.84", None]
        self.assertEqual([row["mean_difference"]["exact_decimal"] for row in report["rows"]], expected)
        for index, row in enumerate(report["rows"]):
            self.assertEqual((row["from"]["year"], row["to"]["year"]), (2020 + index, 2021 + index))
            difference = row["mean_difference"]
            if expected[index] is not None:
                exact = Fraction(expected[index])
                self.assertEqual((difference["exact_numerator"], difference["exact_denominator"]),
                                 (str(exact.numerator), str(exact.denominator)))
                self.assertIn(f"Exact fraction: {exact.numerator}/{exact.denominator}".encode(), text.stdout)
                self.assertIn(f"Mean difference: {expected[index]} \"ppm\" (exact decimal)".encode(), text.stdout)
            else:
                self.assertEqual(difference["reason"], "endpoint_unavailable")
                self.assertIsNone(difference["exact_numerator"])
                self.assertIsNone(difference["exact_denominator"])
            self.assertEqual(row["difference_uncertainty"], {
                "status": "not_calculated", "reason": "joint_uncertainty_not_provided", "value": None, "unit": "ppm",
            })
            for key in ("from", "to", "difference_uncertainty"):
                self.assertIn(json.dumps(row[key], ensure_ascii=True, sort_keys=True).encode(), text.stdout)
        for value in report["methodology"].values():
            self.assertIn(json.dumps(value, ensure_ascii=True).encode(), text.stdout)
        for value in report["limitations"]:
            self.assertIn(json.dumps(value, ensure_ascii=True).encode(), text.stdout)
        for group in (report["input"]["source"], report["input"]["raw_source"], report["summary"]):
            for value in group.values():
                self.assertIn(json.dumps(value, ensure_ascii=True, sort_keys=True).encode(), text.stdout)
        self.assertIn(b"distinct from NOAA's official annual growth-rate series", text.stdout)
        self.assertEqual(report["input"]["raw_source"]["sha256"], hashlib.sha256((REAL / "raw/co2_annmean_gl.txt").read_bytes()).hexdigest())
        self.assertEqual(snapshot(REAL), before)

    def test_synthetic_negative_zero_tiny_and_missing_pairs_do_not_bridge_gaps(self):
        with tempfile.TemporaryDirectory() as directory:
            bundle = Path(directory) / "synthetic"
            write_fixture(bundle, SYNTHETIC_ROWS)
            before = snapshot(bundle)
            result = self.run_cli("--bundle", bundle, "--format", "json")
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["data_origin"], "synthetic_fixture")
            rows = report["rows"]
            self.assertEqual([row["mean_difference"]["exact_decimal"] for row in rows],
                             ["-0.2", "0", None, None, "0." + "0" * 29 + "1", None])
            self.assertEqual(report["summary"]["calculated_count"], 3)
            self.assertEqual(report["summary"]["not_calculated_count"], 3)
            self.assertEqual(rows[0]["from"]["co2_uncertainty"], "00.0")
            self.assertEqual(rows[1]["to"]["co2_mean"], "0399.9000")
            self.assertEqual(rows[2]["to"]["status"], "not_returned")
            self.assertEqual(rows[3]["from"]["status"], "not_returned")
            self.assertEqual([(row["from"]["year"], row["to"]["year"]) for row in rows],
                             [(year, year + 1) for year in range(1979, 1985)])
            self.assertEqual(snapshot(bundle), before)

    def test_single_missing_year_preserves_ledger_without_outside_query_substitution(self):
        with tempfile.TemporaryDirectory() as directory:
            bundle = Path(directory) / "synthetic"
            write_fixture(bundle, SYNTHETIC_ROWS)
            path = bundle / "provenance.json"
            manifest = json.loads(path.read_bytes())
            manifest["query"].update(start_year=1982, end_year=1982)
            path.write_text(json.dumps(manifest), encoding="utf-8")
            before = snapshot(bundle)
            result = self.run_cli("--bundle", bundle, "--format", "json")
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["rows"], [])
            self.assertEqual(report["input"]["row_count"], 1)
            self.assertEqual(report["input"]["rows"][0]["status"], "not_returned")
            self.assertEqual(report["summary"], {
                "requested_year_count": 1, "interval_count": 0, "calculated_count": 0, "not_calculated_count": 0,
                "endpoint_status_counts": {"from": {"available": 0, "not_returned": 0},
                                           "to": {"available": 0, "not_returned": 0}},
            })
            text = self.run_cli("--bundle", bundle)
            self.assertEqual(text.returncode, 0, text.stderr)
            self.assertIn(b"no adjacent-year pairs", text.stdout)
            self.assertEqual(snapshot(bundle), before)

    def test_terminal_controls_unicode_and_quote_metadata_are_literal(self):
        with tempfile.TemporaryDirectory() as directory:
            bundle = Path(directory) / "synthetic"
            write_fixture(bundle, SYNTHETIC_ROWS)
            raw = bundle / "raw/co2_annmean_gl.txt"
            raw.write_bytes('# Display note: \x1b[31m \u202e café "quoted"\n'.encode() + raw.read_bytes())
            path = bundle / "provenance.json"
            manifest = json.loads(path.read_bytes())
            manifest["raw_sources"][0]["sha256"] = hashlib.sha256(raw.read_bytes()).hexdigest()
            path.write_text(json.dumps(manifest), encoding="utf-8")
            before = snapshot(bundle)
            for fmt in ("text", "json"):
                result = self.run_cli("--bundle", bundle, "--format", fmt)
                self.assertEqual(result.returncode, 0, result.stderr)
                result.stdout.decode("ascii")
                self.assertNotIn(b"\x1b", result.stdout)
                self.assertIn(b"\\u001b", result.stdout)
                self.assertIn(b"\\u202e", result.stdout)
                self.assertIn(b"\\u00e9", result.stdout)
            self.assertEqual(snapshot(bundle), before)

    def test_corrupt_and_wrong_archives_fail_without_stdout_or_mutation(self):
        with tempfile.TemporaryDirectory() as directory:
            corrupt = Path(directory) / "corrupt"
            shutil.copytree(REAL, corrupt)
            raw = corrupt / "raw/co2_annmean_gl.txt"
            raw.write_bytes(raw.read_bytes().replace(b"412.44", b"999.99"))
            before = snapshot(corrupt)
            for source in (corrupt, ROOT / "examples/synthetic-population", Path(directory) / "absent"):
                for fmt in ("text", "json"):
                    result = self.run_cli("--bundle", source, "--format", fmt)
                    self.assertEqual(result.returncode, 2)
                    self.assertEqual(result.stdout, b"")
                    self.assertNotIn(b"Traceback", result.stderr)
            self.assertEqual(snapshot(corrupt), before)

    def test_derived_csv_is_not_read_and_original_tokens_are_reconstructed(self):
        with tempfile.TemporaryDirectory() as directory:
            bundle = Path(directory) / "copy"
            shutil.copytree(REAL, bundle)
            (bundle / "data.csv").write_bytes(b"not evidence; deliberately broken")
            before = snapshot(bundle)
            result = self.run_cli("--bundle", bundle, "--format", "json")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["rows"][0]["mean_difference"]["exact_decimal"], "2.26")
            self.assertEqual(snapshot(bundle), before)

    def test_text_cap_is_inclusive_and_cli_writes_nothing_on_render_failure(self):
        report = annual_mean_differences(REAL)
        text = render_climate_differences_text(report)
        with patch("eco_evidence.climate_differences_text.MAX_REPORT_BYTES", len(text.encode("ascii"))):
            self.assertEqual(render_climate_differences_text(report), text)
        with patch("eco_evidence.climate_differences_text.MAX_REPORT_BYTES", len(text.encode("ascii")) - 1):
            with self.assertRaises(EvidenceError):
                render_climate_differences_text(report)
        with patch("eco_evidence.climate_differences_text.MAX_REPORT_BYTES", 1), \
                patch("eco_evidence.cli._write_report_stdout") as writer, redirect_stderr(io.StringIO()):
            self.assertEqual(main(["climate-differences", "--bundle", str(REAL)]), 2)
            writer.assert_not_called()

    def test_argument_errors_and_closed_stdout_are_clean(self):
        for extra in (("--format", "csv"), ("--output", "unused"), ("--baseline", str(REAL))):
            result = self.run_cli("--bundle", REAL, *extra)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, b"")
        if os.name == "posix":
            code = 'import os, runpy, sys; sys.argv = ["eco-evidence", *sys.argv[1:]]; os.close(1); runpy.run_module("eco_evidence", run_name="__main__")'
            for command, bundle in (("climate-differences", REAL),
                                    ("quality", ROOT / "examples/synthetic-population")):
                for fmt in ("text", "json"):
                    result = subprocess.run(
                        [sys.executable, "-c", code, command, "--bundle", str(bundle), "--format", fmt],
                        cwd=ROOT, capture_output=True, timeout=30,
                    )
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertEqual(result.stdout, b"")
                    self.assertNotIn(b"Traceback", result.stderr)
                    self.assertNotIn(b"Exception ignored", result.stderr)
        help_result = self.run_cli("--help", guarded=False)
        self.assertEqual(help_result.returncode, 0)
        self.assertIn(b"distinct from NOAA growth rates", b" ".join(help_result.stdout.split()))


if __name__ == "__main__":
    unittest.main()
