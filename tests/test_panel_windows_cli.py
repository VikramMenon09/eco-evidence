"""Stable-sample reports from original source bytes, including the full audit."""

from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from eco_evidence import __version__, panel_windows_report as windows
from eco_evidence.core import EvidenceError
from eco_evidence.panel_coverage import inspect_panel_coverage
from test_panel import PRECISE, synthetic_bundle
from test_panel_coverage_cli import GDP, POP, REAL, run_panel_audit, snapshot


def arguments(inputs):
    return [arg for path in inputs for arg in ("--bundle", path)]


class PanelWindowsReportTests(unittest.TestCase):
    def run_cli(self, *args, guarded=True):
        return run_panel_audit("panel-windows", *args, guarded=guarded)

    def result(self, inputs, *args):
        result = self.run_cli(*arguments(inputs), *args, "--format", "json")
        self.assertEqual((result.returncode, result.stderr), (0, b""))
        return json.loads(result.stdout.decode("ascii"))

    def test_real_study_uses_every_country_and_keeps_later_source_gaps(self):
        before = snapshot(REAL)
        paths = [REAL / alias for alias in ("gdp", "population", "renewables")]
        report = self.result(paths)
        self.assertEqual(report["tool_version"], __version__)
        self.assertEqual(report["artifact_type"], "panel_windows")
        self.assertEqual(report["schema_version"], 1)
        self.assertEqual(report["data_origin"], "worldbank_api")
        self.assertIsNone(report["requested_min_countries"])
        self.assertEqual((report["minimum_countries"], report["country_count"]), (6, 6))
        self.assertEqual(report["longest_year_count"], 3)
        self.assertEqual(report["by_minimum_countries"], [
            {"minimum_countries": k, "longest_year_count": 3, "window_count": 1}
            for k in range(1, 7)
        ])
        countries = ["BRA", "CAN", "DEU", "IND", "USA", "ZAF"]
        self.assertEqual(report["windows"], [
            {"start_year": 2019, "end_year": 2021, "country_codes": countries},
        ])
        self.assertEqual([(row["year"], row["complete_country_count"], row["longest_year_count"])
                          for row in report["by_end_year"]], [
            (2019, 6, 1), (2020, 6, 2), (2021, 6, 3), (2022, 0, 0), (2023, 0, 0),
        ])
        self.assertEqual(report["coverage"], inspect_panel_coverage(paths))
        rows = report["coverage"]["rows"]
        self.assertEqual(len(rows), 30)
        self.assertEqual(sum(row["renewables_status"] == "missing" for row in rows), 12)
        pair = self.result(paths[:2])
        self.assertEqual(pair["by_minimum_countries"], [
            {"minimum_countries": k, "longest_year_count": 5, "window_count": 1}
            for k in range(1, 7)
        ])
        self.assertEqual(pair["windows"], [
            {"start_year": 2019, "end_year": 2023, "country_codes": countries},
        ])
        self.assertEqual(snapshot(REAL), before)

    def test_derived_files_are_ignored_and_a_flagged_zero_can_qualify(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            gdp = synthetic_bundle(
                root / "gdp", "gdp", ("USA",), 2019, 2022,
                {("USA", 2019): 0, ("USA", 2020): None, ("USA", 2022): Decimal(PRECISE)},
                flags={("USA", 2019): "estimate"}, names={"USA": "Invented Ω"},
            )
            pop = synthetic_bundle(root / "population", "population", ("USA",), 2018, 2022,
                                   {("USA", year): 1 for year in range(2018, 2023)})
            (gdp / "data.csv").write_bytes(b"ignored fake coverage")
            manifest = gdp / "provenance.json"
            metadata = json.loads(manifest.read_bytes())
            metadata["counts"] = {"available": 999}
            manifest.write_text(json.dumps(metadata), encoding="utf-8")
            before = snapshot(root)
            report = self.result([gdp, pop])
            self.assertEqual(report["windows"], [
                {"start_year": year, "end_year": year, "country_codes": ["USA"]}
                for year in (2019, 2022)
            ])
            coverage = report["coverage"]
            self.assertEqual(coverage["inputs"]["gdp"]["original_manifest_sha256"],
                             sha256(manifest.read_bytes()).hexdigest())
            rows = coverage["rows"]
            self.assertEqual([r["gdp_status"] for r in rows],
                             ["not_requested", "available", "missing", "not_returned", "available"])
            self.assertEqual((rows[1]["gdp_value"], rows[1]["gdp_source_obs_status"]), ("0", "estimate"))
            self.assertEqual(rows[-1]["gdp_value"], PRECISE)
            self.assertEqual(snapshot(root), before)

    def test_rotating_membership_breaks_the_window_despite_equal_year_counts(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            members = {2019: ("BRA", "CAN"), 2020: ("BRA", "CAN"),
                       2021: ("CAN", "IND"), 2022: ("CAN", "IND")}
            codes = ("BRA", "CAN", "IND")
            gdp = synthetic_bundle(root / "gdp", "gdp", codes, 2019, 2022, {
                (code, year): 1 if code in selected else None
                for year, selected in members.items() for code in codes
            })
            pop = synthetic_bundle(root / "pop", "population", codes, 2019, 2022,
                                   {(code, year): 2 for year in members for code in codes})
            report = self.result([pop, gdp], "--min-countries", "2")
            self.assertEqual(report["requested_min_countries"], 2)
            self.assertEqual([r["complete_country_count"] for r in report["by_end_year"]], [2] * 4)
            self.assertEqual([r["longest_year_count"] for r in report["by_end_year"]], [1, 2, 1, 2])
            self.assertEqual(report["windows"], [
                {"start_year": 2019, "end_year": 2020, "country_codes": ["BRA", "CAN"]},
                {"start_year": 2021, "end_year": 2022, "country_codes": ["CAN", "IND"]},
            ])
            relaxed = self.result([gdp, pop], "--min-countries", "1")
            self.assertEqual(relaxed["windows"], [
                {"start_year": 2019, "end_year": 2022, "country_codes": ["CAN"]},
            ])
            self.assertEqual(report["coverage"], relaxed["coverage"])
            self.assertEqual(report["by_minimum_countries"], relaxed["by_minimum_countries"])
            self.assertEqual(report["by_minimum_countries"], [
                {"minimum_countries": 1, "longest_year_count": 4, "window_count": 1},
                {"minimum_countries": 2, "longest_year_count": 2, "window_count": 2},
                {"minimum_countries": 3, "longest_year_count": 0, "window_count": 0},
            ])
            text = self.run_cli(*arguments([gdp, pop]), "--min-countries", "2").stdout
            table = text.split(b"Minimum countries    Longest run (years)    Tied periods\n", 1)[1]
            self.assertEqual([line.split() for line in table.splitlines()[:3]],
                             [[b"1", b"4", b"1"], [b"2", b"2", b"2"], [b"3", b"0", b"0"]])
            self.assertIn(b"2019-2020  (2)  BRA, CAN", text)
            self.assertIn(b"2021-2022  (2)  CAN, IND", text)

    def test_normal_module_and_guarded_entry_points_preserve_counts_and_source_cells(self):
        args = arguments([GDP, POP])
        report = self.result([GDP, POP])
        self.assertEqual(report["data_origin"], "synthetic_fixture")
        self.assertEqual(report["minimum_countries"], 2)
        self.assertEqual(report["windows"], [])
        self.assertEqual(report["longest_year_count"], 0)
        self.assertEqual(len(report["coverage"]["rows"]), 7)
        default = self.run_cli(*args, guarded=False)
        self.assertEqual(default.stdout, self.run_cli(*args, "--format", "text").stdout)
        self.assertEqual(default.stdout, self.run_cli(*arguments([POP, GDP])).stdout)
        self.assertIn(b"No consecutive window", default.stdout)
        # JSON serialization sorts keys, so compare the actual text commands directly.
        audit = run_panel_audit("panel-coverage", *args)
        self.assertEqual((audit.returncode, audit.stderr), (0, b""))
        self.assertTrue(default.stdout.isascii())
        self.assertTrue(default.stdout.endswith(audit.stdout))
        restricted = self.result([POP, GDP], "--min-countries", "1")
        self.assertEqual(restricted["windows"], [
            {"start_year": 2022, "end_year": 2022, "country_codes": ["USA"]},
        ])
        self.assertEqual(restricted["coverage"], report["coverage"])
        self.assertIn(b"2022  (1)  USA", self.run_cli(*args, "--min-countries", "1").stdout)
        self.assertEqual(self.run_cli(*args, "--format", "json").stdout,
                         self.run_cli(*arguments([POP, GDP]), "--format", "json").stdout)

    def test_non_ascii_country_code_is_rejected_before_rendering(self):
        with TemporaryDirectory() as temp:
            altered = Path(temp) / "population"
            shutil.copytree(POP, altered)
            path = altered / "provenance.json"
            data = json.loads(path.read_bytes())
            data["query"]["countries"] = ["USÅ"]
            path.write_text(json.dumps(data), encoding="utf-8")
            before = snapshot(altered)
            for form in ("text", "json"):
                result = self.run_cli(*arguments([GDP, altered]), "--format", form)
                self.assertEqual((result.returncode, result.stdout), (2, b""))
                self.assertNotIn(b"Traceback", result.stderr)
                self.assertIn(b"ASCII", result.stderr)
            self.assertEqual(snapshot(altered), before)

    def test_untrusted_inputs_fail_without_results_or_source_mutation(self):
        with TemporaryDirectory() as temp:
            damaged = Path(temp) / "pop"
            shutil.copytree(POP, damaged)
            source = next((damaged / "raw").glob("*.json"))
            source.write_bytes(source.read_bytes() + b" ")
            before = snapshot(damaged)
            args = arguments([GDP, POP])
            cases = [arguments(paths) for paths in (
                [GDP], [GDP, GDP], [GDP, REAL / "population"], [GDP, damaged],
            )]
            cases.extend([*args, "--min-countries", n] for n in ("0", "-1", "3", "1.0", "True"))
            cases.append([*args, "--min-countries", "2", "--min-countries", "1"])
            for invalid in cases:
                with self.subTest(invalid=invalid):
                    result = self.run_cli(*invalid)
                    self.assertEqual((result.returncode, result.stdout), (2, b""))
                    self.assertNotIn(b"Traceback", result.stderr)
            self.assertEqual(snapshot(damaged), before)

    def test_final_report_limit_includes_the_wrapper_and_last_newline(self):
        paths = [GDP, POP]
        report = windows.inspect_panel_windows(paths)
        payload = (json.dumps(report, indent=2, sort_keys=True) + "\n").encode("ascii")
        review = windows.render_panel_windows_text(report)
        self.assertTrue(review.endswith("\n"))
        for size, call, expected in (
            (len(payload), lambda: windows.inspect_panel_windows(paths), report),
            (len(review.encode("ascii")), lambda: windows.render_panel_windows_text(report), review),
        ):
            with patch.object(windows, "MAX_REPORT_BYTES", size):
                self.assertEqual(call(), expected)
            with patch.object(windows, "MAX_REPORT_BYTES", size - 1), self.assertRaises(EvidenceError):
                call()


if __name__ == "__main__":
    unittest.main()
