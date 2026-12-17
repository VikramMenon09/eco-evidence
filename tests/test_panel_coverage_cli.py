"""Normal read-only CLI journeys and exact text/JSON coverage correspondence."""

from contextlib import redirect_stderr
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
from eco_evidence.core import EvidenceError
from eco_evidence.panel_coverage import inspect_panel_coverage
from eco_evidence.panel_coverage_text import render_panel_coverage_text

ROOT = Path(__file__).resolve().parents[1]
GDP = ROOT / "examples/synthetic-gdp"
POP = ROOT / "examples/synthetic-population"
REAL = ROOT / "examples/output-energy-study/inputs"
STATUSES = ("available", "missing", "not_returned", "not_requested")
GUARDED_MAIN = r'''
import os, runpy, sys
sys.dont_write_bytecode = True
def guard(event, args):
    if event in ("socket.connect", "socket.getaddrinfo", "os.mkdir", "os.remove", "os.rename", "os.rmdir"):
        raise AssertionError("Unexpected network or filesystem mutation: " + event)
    if event == "open":
        path, mode, flags = args
        if isinstance(path, (str, bytes)) and os.fsdecode(path).endswith(("/data.csv", "/panel.csv", "/coverage.json")):
            raise AssertionError("Derived input files must not be read")
        if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
            raise AssertionError("Unexpected writable file")
sys.addaudithook(guard)
sys.argv[0] = "eco-evidence"
runpy.run_module("eco_evidence", run_name="__main__")
'''


def snapshot(directory):
    return {str(path.relative_to(directory)): path.read_bytes() if path.is_file() else None
            for path in directory.rglob("*")}


def run_panel_audit(command, *arguments, guarded=True):
    """Exercise both read-only panel commands under the same audit hook."""
    launch = ([sys.executable, "-c", GUARDED_MAIN] if guarded else
              [sys.executable, "-m", "eco_evidence"])
    return subprocess.run(
        [*launch, command, *map(str, arguments)], cwd=ROOT,
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="ascii"),
        capture_output=True, timeout=30,
    )


class PanelCoverageCLITests(unittest.TestCase):
    def run_cli(self, *arguments, guarded=True):
        return run_panel_audit("panel-coverage", *arguments, guarded=guarded)

    def test_normal_default_json_text_and_permuted_inputs_are_deterministic(self):
        before = {str(p): snapshot(p) for p in (GDP, POP)}
        args = ["--bundle", GDP, "--bundle", POP]
        default = self.run_cli(*args)
        text = self.run_cli(*args, "--format", "text")
        encoded = self.run_cli(*args, "--format", "json")
        permuted = self.run_cli("--bundle", POP, "--bundle", GDP, "--format", "json")
        for result in (default, text, encoded, permuted):
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, b"")
            result.stdout.decode("ascii")
        self.assertEqual(default.stdout, text.stdout)
        self.assertEqual(encoded.stdout, permuted.stdout)
        report = json.loads(encoded.stdout)
        self.assertEqual(report["tool_version"], __version__)
        self.assertEqual(report["data_origin"], "synthetic_fixture")
        summary = report["summary"]
        self.assertEqual((summary["row_count"], summary["jointly_requested_count"], summary["complete_case_count"]), (7, 2, 1))
        self.assertEqual([(r["country_code"], r["year"]) for r in report["rows"] if r["complete_case"]], [("USA", 2022)])
        complete = next(r for r in report["rows"] if r["complete_case"])
        self.assertEqual(complete["population_value"], "0")
        self.assertEqual(complete["gdp_value"], "12345.67890123456789")
        self.assertIn(b"synthetic_fixture", text.stdout)
        self.assertIn(b"Requested by every indicator: 2", text.stdout)
        self.assertEqual(before, {str(p): snapshot(p) for p in (GDP, POP)})

    def test_real_archive_quantifies_three_indicator_sample_loss_without_dropping_rows(self):
        before = snapshot(REAL)
        result = self.run_cli(*[argument for alias in ("gdp", "population", "renewables")
                                for argument in ("--bundle", REAL / alias)], "--format", "json")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["data_origin"], "worldbank_api")
        self.assertEqual(report["summary"]["row_count"], 30)
        self.assertEqual(report["summary"]["complete_case_count"], 18)
        self.assertEqual([(y["year"], y["complete_case_count"]) for y in report["years"]],
                         [(2019, 6), (2020, 6), (2021, 6), (2022, 0), (2023, 0)])
        self.assertEqual({tuple(p["indicators"]): p["both_available_count"] for p in report["pairs"]},
                         {("gdp", "population"): 30, ("gdp", "renewables"): 18, ("population", "renewables"): 18})
        self.assertEqual(len(report["rows"]), 30)
        self.assertTrue(all(c["complete_case_count"] == 3 and c["row_count"] == 5 for c in report["countries"]))
        self.assertEqual(snapshot(REAL), before)

    def test_derived_csv_and_manifest_summaries_are_not_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            altered = Path(directory) / "population"
            shutil.copytree(POP, altered)
            (altered / "data.csv").write_text("Deliberately invalid derived CSV that must not be read.")
            path = altered / "provenance.json"
            manifest = json.loads(path.read_bytes())
            manifest["counts"] = {"available": 999}
            manifest["indicator"]["unit"] = "untrusted summary unit"
            path.write_text(json.dumps(manifest))
            before = snapshot(altered)
            result = self.run_cli("--bundle", GDP, "--bundle", altered, "--format", "json")
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["summary"]["complete_case_count"], 1)
            self.assertEqual(report["inputs"]["population"]["indicator"]["unit"], "people")
            self.assertEqual(report["inputs"]["population"]["original_manifest_sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertEqual(snapshot(altered), before)

    def test_invalid_inputs_leave_no_partial_report_or_mutation(self):
        with tempfile.TemporaryDirectory() as directory:
            corrupt = Path(directory) / "corrupt"
            shutil.copytree(POP, corrupt)
            raw = next((corrupt / "raw").glob("*"))
            raw.write_bytes(raw.read_bytes() + b" ")
            before = snapshot(corrupt)
            cases = [
                ["--bundle", GDP],
                ["--bundle", GDP, "--bundle", GDP],
                ["--bundle", GDP, "--bundle", POP, "--bundle", GDP, "--bundle", POP],
                ["--bundle", GDP, "--bundle", REAL / "population"],
                ["--bundle", GDP, "--bundle", ROOT / "examples/noaa-global-co2"],
                ["--bundle", GDP, "--bundle", corrupt],
                ["--bundle", GDP, "--bundle", POP, "--format", "html"],
            ]
            for args in cases:
                with self.subTest(args=args):
                    result = self.run_cli(*args)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertEqual(result.stdout, b"")
                    self.assertNotIn(b"Traceback", result.stderr)
            self.assertEqual(snapshot(corrupt), before)

    @unittest.skipUnless(os.name == "posix", "POSIX closed stdout")
    def test_closed_stdout_and_failed_pipe_are_clean_failures(self):
        args = ["--bundle", str(GDP), "--bundle", str(POP)]
        closed = "import os,sys;os.close(1);os.execv(sys.executable,[sys.executable,'-m','eco_evidence','panel-coverage',*sys.argv[1:]])"
        result = subprocess.run([sys.executable, "-c", closed, *args], cwd=ROOT, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 2)
        self.assertIn(b"Standard output is closed", result.stderr)
        self.assertNotIn(b"Traceback", result.stderr)
        read_fd, write_fd = os.pipe()
        os.close(read_fd)
        try:
            result = subprocess.run([sys.executable, "-m", "eco_evidence", "panel-coverage", *args, "--format", "json"],
                                    cwd=ROOT, stdout=write_fd, stderr=subprocess.PIPE, timeout=30)
        finally:
            os.close(write_fd)
        self.assertEqual(result.returncode, 2)
        self.assertNotIn(b"Traceback", result.stderr)
        self.assertNotIn(b"Exception ignored", result.stderr)


class PanelCoverageTextTests(unittest.TestCase):
    def test_text_contains_every_source_cell_and_each_labeled_count(self):
        report = inspect_panel_coverage([GDP, POP])
        text = render_panel_coverage_text(report)
        self.assertTrue(text.isascii())
        self.assertEqual(text, render_panel_coverage_text(report))
        for row in report["rows"]:
            block = text.split(f"Row {row['country_code']} {row['year']}: ", 1)[1].split("\nRow ", 1)[0].split("\nSource metadata", 1)[0]
            self.assertTrue(block.startswith("complete_case=" + ("yes" if row["complete_case"] else "no")))
            for alias in report["indicator_order"]:
                line = next(line for line in block.splitlines() if line.startswith(f"  {alias}: "))
                values = json.loads(line.split(": ", 1)[1])
                expected = {field: row[f"{alias}_{field}"] for field in ("value", "status", "unit", "country_name", "source_obs_status")}
                self.assertEqual(values, expected)
        groups = [("Overall coverage", report["summary"])]
        groups += [(f"Country {c['country_code']}", c) for c in report["countries"]]
        groups += [(f"Year {y['year']}", y) for y in report["years"]]
        for heading, group in groups:
            lines = text.split(heading + "\n", 1)[1].splitlines()
            self.assertEqual(lines[:4], [f"  Union rows: {group['row_count']}",
                f"  Requested by every indicator: {group['jointly_requested_count']}",
                f"  Complete cases: {group['complete_case_count']}",
                f"  Incomplete cases: {group['incomplete_case_count']}"])
            for index, alias in enumerate(report["indicator_order"], 4):
                self.assertEqual(json.loads(lines[index].split(": ", 1)[1]), group["status_counts"][alias])
        for pair in report["pairs"]:
            lines = text.split("Pair " + " + ".join(pair["indicators"]) + "\n", 1)[1].splitlines()
            self.assertEqual(lines[:5], [f"  Union rows: {pair['row_count']}", f"  Requested by both: {pair['jointly_requested_count']}",
                f"  Both available: {pair['both_available_count']}", f"  One available: {pair['one_available_count']}",
                f"  Neither available: {pair['neither_available_count']}"])
        for pattern in report["status_patterns"]:
            self.assertIn(f"  Statuses: {json.dumps(pattern['statuses'], sort_keys=True)}; rows={pattern['row_count']}", text)
        for alias, source in report["inputs"].items():
            self.assertIn("Input " + alias, text)
            self.assertIn(source["original_manifest_sha256"], text)
            for raw in source["raw_sources"]:
                self.assertIn(raw["retrieved_at"], text)
                self.assertIn(raw["sha256"], text)

    def test_text_escapes_source_control_characters_and_enforces_inclusive_bound(self):
        report = inspect_panel_coverage([GDP, POP])
        hostile = 'Caf\u00e9\n\t\u202e\x1b[31m'
        # Renderer receives a trusted report; mutate only for its escaping test.
        report["rows"][0]["gdp_country_name"] = hostile
        report["rows"][0]["gdp_source_obs_status"] = hostile
        text = render_panel_coverage_text(report)
        self.assertTrue(all(c == "\n" or 32 <= ord(c) < 127 for c in text))
        self.assertIn(json.dumps(hostile), text)
        size = len(text.encode("ascii"))
        with patch("eco_evidence.panel_coverage_text.MAX_REPORT_BYTES", size):
            self.assertEqual(render_panel_coverage_text(report), text)
        with patch("eco_evidence.panel_coverage_text.MAX_REPORT_BYTES", size - 1):
            with self.assertRaises(EvidenceError):
                render_panel_coverage_text(report)

    def test_json_and_text_limit_failures_are_reported_before_stdout(self):
        args = ["panel-coverage", "--bundle", str(GDP), "--bundle", str(POP)]
        for module, fmt in (("panel_coverage", "json"), ("panel_coverage_text", "text")):
            with patch(f"eco_evidence.{module}.MAX_REPORT_BYTES", 1), redirect_stderr(io.StringIO()) as errors:
                self.assertEqual(main([*args, "--format", fmt]), 2)
            self.assertIn("no partial report", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
