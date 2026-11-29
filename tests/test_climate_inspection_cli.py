"""Independent NOAA revision/CLI acceptance; generated values are invented."""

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
from eco_evidence.climate_inspection import inspect_climate_bundle
from eco_evidence.climate_inspection_text import render_climate_inspection_text
from eco_evidence.core import EvidenceError
from test_climate import synthetic_body

ROOT = Path(__file__).resolve().parents[1]
REAL = ROOT / "examples/noaa-global-co2"
BASE = "1979 400.00 0.10\n1980 401.0 0.20\n1981 402.00 0.00\n1983 403.0 0.5\n1984 404.00 0.6\n1985 405.0 0.7\n"
REVISED = "1979 400.01 0.10\n1980 401.0 0.25\n1981 0402.0 00.0\n1982 402.5 0.30\n1984 404.00 0.6\n1985 405.0 0.7\n"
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
sys.argv = ["eco-evidence", "climate-inspect", *sys.argv[1:]]
runpy.run_module("eco_evidence", run_name="__main__")
'''


def snapshot(directory):
    return {str(path.relative_to(directory)): path.read_bytes() if path.is_file() else None
            for path in directory.rglob("*")}


def write_fixture(path, rows, revision=None):
    """Write a minimal archive independently of the production exporter."""
    path.mkdir()
    (path / "raw").mkdir()
    body = synthetic_body(rows, **({"revision": revision} if revision else {}))
    (path / "raw/co2_annmean_gl.txt").write_bytes(body)
    manifest = {
        "schema_version": 1, "artifact_type": "noaa_global_annual_co2",
        "data_origin": "synthetic_fixture",
        "query": {"series": "co2_global_annual", "start_year": 1979, "end_year": 1985},
        "raw_sources": [{"url": "https://gml.noaa.gov/webdata/ccgg/trends/co2/co2_annmean_gl.txt",
                         "file": "raw/co2_annmean_gl.txt", "sha256": hashlib.sha256(body).hexdigest(),
                         "retrieved_at": "2026-11-29T12:00:00Z"}],
    }
    (path / "provenance.json").write_text(json.dumps(manifest), encoding="utf-8")


class ClimateInspectionCLITests(unittest.TestCase):
    def run_cli(self, *arguments, guarded=True):
        command = ([sys.executable, "-c", GUARDED_MAIN] if guarded else
                   [sys.executable, "-m", "eco_evidence", "climate-inspect"])
        environment = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="ascii")
        return subprocess.run([*command, *map(str, arguments)], cwd=ROOT, env=environment,
                              capture_output=True, timeout=30)

    def test_real_archive_has_complete_exact_rows_and_safe_deterministic_formats(self):
        before = snapshot(REAL)
        default = self.run_cli("--bundle", REAL)
        explicit = self.run_cli("--bundle", REAL, "--format", "text")
        result = self.run_cli("--bundle", REAL, "--format", "json")
        repeated = self.run_cli("--bundle", REAL, "--format", "json")
        for item in (default, explicit, result, repeated):
            self.assertEqual(item.returncode, 0, item.stderr)
            self.assertEqual(item.stderr, b"")
            item.stdout.decode("ascii")
        self.assertEqual(default.stdout, explicit.stdout)
        self.assertEqual(result.stdout, repeated.stdout)
        report = json.loads(result.stdout)
        self.assertEqual(report["tool_version"], __version__)
        self.assertIsNone(report["comparison"])
        bundle = report["bundle"]
        self.assertEqual(bundle["counts"], {"available": 6, "not_returned": 1})
        raw = (REAL / "raw/co2_annmean_gl.txt").read_text()
        tokens = {int(f[0]): (f[1], f[2]) for line in raw.splitlines()
                  if (f := line.split()) and not f[0].startswith("#")}
        self.assertEqual([r["year"] for r in bundle["rows"]], list(range(2020, 2027)))
        for row in bundle["rows"]:
            mean, unc = tokens.get(row["year"], ("", ""))
            self.assertEqual((row["co2_mean"], row["co2_uncertainty"]), (mean, unc))
            self.assertEqual(row["status"], "available" if row["year"] in tokens else "not_returned")
            self.assertEqual((row["unit"], row["spatial_scope"], row["data_origin"]),
                             ("ppm", "global_marine_surface", "noaa_gml"))
            line = "    " + " | ".join(json.dumps(row[k]) for k in
                ("year", "co2_mean", "co2_uncertainty", "status", "unit", "spatial_scope", "data_origin"))
            self.assertIn(line.encode("ascii"), default.stdout)
        self.assertEqual(bundle["raw_source"]["sha256"], hashlib.sha256(raw.encode()).hexdigest())
        self.assertEqual(snapshot(REAL), before)

    def test_revision_separates_mean_uncertainty_representation_and_availability(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            base, revised = root / "baseline", root / "revised"
            write_fixture(base, BASE)
            write_fixture(revised, REVISED)
            before = snapshot(root)
            result = self.run_cli("--bundle", revised, "--baseline", base, "--format", "json")
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            comparison = report["comparison"]
            self.assertEqual(comparison["changed_row_count"], 5)
            self.assertEqual(comparison["row_field_change_counts"],
                             {"co2_mean": 4, "co2_uncertainty": 4, "status": 2})
            self.assertEqual(comparison["numeric_value_change_counts"], {"co2_mean": 1, "co2_uncertainty": 1})
            self.assertEqual(comparison["representation_change_counts"], {"co2_mean": 1, "co2_uncertainty": 1})
            self.assertEqual(comparison["availability_change_count"], 2)
            self.assertFalse(comparison["source_file_creation_changed"])
            self.assertFalse(comparison["chronology_inferred"])
            self.assertEqual(comparison["metadata_changes"], [])
            self.assertEqual(len(comparison["baseline"]["rows"]), 7)
            self.assertEqual(len(report["bundle"]["rows"]), 7)
            text = self.run_cli("--bundle", revised, "--baseline", base)
            self.assertEqual(text.returncode, 0, text.stderr)
            for change in comparison["row_changes"]:
                self.assertIn(f"Year {change['year']}:".encode(), text.stdout)
                for field, values in change["fields"].items():
                    expected = f"{field}: {json.dumps(values['baseline'])} -> {json.dumps(values['bundle'])}"
                    self.assertIn(expected.encode(), text.stdout)
            reversed_result = self.run_cli("--bundle", base, "--baseline", revised, "--format", "json")
            self.assertEqual(reversed_result.returncode, 0, reversed_result.stderr)
            reverse = json.loads(reversed_result.stdout)["comparison"]
            self.assertEqual(reverse["numeric_value_change_counts"], comparison["numeric_value_change_counts"])
            self.assertEqual(reverse["row_changes"][0]["fields"]["co2_mean"],
                             {"baseline": "400.01", "bundle": "400.00"})
            self.assertEqual(snapshot(root), before)

    def test_hostile_header_text_is_literal_and_complete_in_both_formats(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture"
            note = 'NOTE: Synthetic only; ESC \x1b[31m and Unicode \u96ea; "quoted" \\ path.'
            write_fixture(path, BASE, note)
            text = self.run_cli("--bundle", path)
            self.assertEqual(text.returncode, 0, text.stderr)
            self.assertNotIn(b"\x1b", text.stdout)
            self.assertIn(json.dumps(note).encode("ascii"), text.stdout)
            result = self.run_cli("--bundle", path, "--format", "json")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["bundle"]["source"]["revision_caveat"], note)

    def test_untrusted_csv_and_summary_fields_are_never_read_as_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bundle"
            shutil.copytree(REAL, path)
            (path / "data.csv").unlink()
            (path / "data.csv").mkdir()
            manifest_path = path / "provenance.json"
            manifest = json.loads(manifest_path.read_bytes())
            manifest["source"] = {"unit": "invented misleading unit"}
            manifest["row_count"] = -5
            manifest["counts"] = {"available": 999}
            manifest_path.write_text(json.dumps(manifest))
            before = snapshot(path)
            result = self.run_cli("--bundle", path, "--baseline", REAL, "--format", "json")
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["bundle"]["source"]["unit"], "ppm")
            self.assertEqual(report["bundle"]["row_count"], 7)
            self.assertEqual(report["comparison"]["changed_row_count"], 0)
            self.assertTrue(report["comparison"]["original_manifest_changed"])
            self.assertEqual(snapshot(path), before)

    def test_invalid_inputs_fail_without_partial_reports(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "corrupt"
            shutil.copytree(REAL, path)
            raw = path / "raw/co2_annmean_gl.txt"
            raw.write_bytes(raw.read_bytes() + b" ")
            before = snapshot(path)
            for args in (("--bundle", path), ("--bundle", REAL, "--baseline", path),
                         ("--bundle", ROOT / "examples/synthetic-population"),
                         ("--bundle", REAL, "--format", "csv")):
                result = self.run_cli(*args)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(result.stdout, b"")
                self.assertNotIn(b"Traceback", result.stderr)
            self.assertEqual(snapshot(path), before)

    def test_text_limit_checks_complete_encoded_report(self):
        report = inspect_climate_bundle(REAL, REAL)
        text = render_climate_inspection_text(report)
        size = len(text.encode("ascii"))
        with patch("eco_evidence.climate_inspection_text.MAX_REPORT_BYTES", size):
            self.assertEqual(render_climate_inspection_text(report), text)
        with patch("eco_evidence.climate_inspection_text.MAX_REPORT_BYTES", size - 1):
            with self.assertRaises(EvidenceError):
                render_climate_inspection_text(report)
        for module, output_format in (("climate_inspection", "json"), ("climate_inspection_text", "text")):
            script = (f"import eco_evidence.{module} as report; report.MAX_REPORT_BYTES=1; "
                      "import sys; from eco_evidence.cli import main; raise SystemExit(main(sys.argv[1:]))")
            result = subprocess.run([sys.executable, "-c", script, "climate-inspect", "--bundle", str(REAL),
                                     "--format", output_format], cwd=ROOT, capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertEqual(result.stdout, b"")

    def test_failed_stdout_streams_exit_cleanly(self):
        for output_format in ("text", "json"):
            read_fd, write_fd = os.pipe()
            os.close(read_fd)
            try:
                result = subprocess.run([sys.executable, "-m", "eco_evidence", "climate-inspect",
                    "--bundle", str(REAL), "--format", output_format], cwd=ROOT, stdout=write_fd,
                    stderr=subprocess.PIPE, timeout=30)
            finally:
                os.close(write_fd)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertNotIn(b"Traceback", result.stderr)
            self.assertNotIn(b"Exception ignored", result.stderr)
            self.assertIn(b"eco-evidence:", result.stderr)
        script = ('import os, sys; os.close(1); '
                  'os.execv(sys.executable, [sys.executable, "-m", "eco_evidence", *sys.argv[1:]])')
        result = subprocess.run([sys.executable, "-c", script, "climate-inspect", "--bundle", str(REAL)],
                                cwd=ROOT, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, b"")
        self.assertNotIn(b"Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
