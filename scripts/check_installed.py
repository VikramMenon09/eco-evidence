"""Check the built package's public CLI, independently of source-tree imports.

Install a wheel, then run: python -I scripts/check_installed.py
Uses only the standard library, synthetic fixtures and attributed real archives.
"""

import csv
from fractions import Fraction
import hashlib
from importlib.metadata import version
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig
import tempfile

import eco_evidence


def main():
    checkout = Path(__file__).resolve().parents[1]
    if Path(eco_evidence.__file__).resolve().is_relative_to(checkout / "eco_evidence"):
        raise RuntimeError("This check must import an installed wheel, not the source tree.")
    command = Path(sysconfig.get_path("scripts")) / ("eco-evidence.exe" if os.name == "nt" else "eco-evidence")
    environment = dict(os.environ)
    environment.pop("PYTHONPATH", None)
    environment.pop("PYTHONHOME", None)
    environment["PYTHONNOUSERSITE"] = "1"
    fixture = checkout / "examples" / "synthetic-population"
    manufacturing = checkout / "examples/manufacturing-share"
    input_directories = (fixture, checkout / "examples/synthetic-gdp",
                         checkout / "examples/synthetic-population-revised",
                         checkout / "examples/output-energy-study", checkout / "examples/noaa-global-co2",
                         manufacturing)

    def fixture_snapshot():
        return {path.relative_to(checkout): path.read_bytes() if path.is_file() else None
                for directory in input_directories for path in (directory, *directory.rglob("*"))}

    original_fixtures = fixture_snapshot()
    installed_version = version("eco-evidence")
    if eco_evidence.__version__ != installed_version:
        raise RuntimeError("Package metadata and runtime versions disagree.")

    with tempfile.TemporaryDirectory(prefix="eco-installed-check-") as directory:
        def run(arguments, expected=0):
            result = subprocess.run(
                [str(command), *arguments], cwd=directory, env=environment,
                text=True, capture_output=True, timeout=30, check=False,
            )
            if result.returncode != expected:
                raise RuntimeError(f"Installed command returned {result.returncode}: {result.stderr}")
            return result

        if run(["--version"]).stdout.strip() != f"eco-evidence {installed_version}":
            raise RuntimeError("The installed version command disagrees with package metadata.")
        arguments = [
            "fetch", "--indicator", "population", "--countries", "USA",
            "--start-year", "2020", "--end-year", "2022",
            "--offline", str(fixture), "--output", "replay",
        ]
        result = json.loads(run(arguments).stdout)
        bundle = Path(directory) / "replay"
        csv_bytes = (bundle / "data.csv").read_bytes()
        if csv_bytes != (fixture / "data.csv").read_bytes():
            raise RuntimeError("Installed replay changed the synthetic fixture's CSV.")
        manifest = json.loads((bundle / "provenance.json").read_text(encoding="utf-8"))
        if manifest["tool_version"] != installed_version:
            raise RuntimeError("Exported provenance records the wrong installed version.")
        if manifest["csv_sha256"] != hashlib.sha256(csv_bytes).hexdigest():
            raise RuntimeError("Exported CSV checksum is incorrect.")
        rows = list(csv.DictReader(io.StringIO(csv_bytes.decode("utf-8"))))
        expected_rows = [("2020", "not_returned", ""), ("2021", "missing", ""), ("2022", "available", "0")]
        if ([(row["year"], row["status"], row["value"]) for row in rows] != expected_rows
                or any(row["data_origin"] != "synthetic_fixture" for row in rows)):
            raise RuntimeError("Zero, missing, omitted or synthetic-origin semantics changed.")
        if result["rows"] != 3 or result["data_origin"] != "synthetic_fixture":
            raise RuntimeError("Installed CLI summary is inconsistent with its output.")

        run(["fetch", "--indicator", "manufacturing", "--countries", "BRA,CAN,DEU,IND,USA,ZAF",
             "--start-year", "2019", "--end-year", "2023", "--offline", str(manufacturing),
             "--output", "manufacturing"])
        if (Path(directory) / "manufacturing/data.csv").read_bytes() != (manufacturing / "data.csv").read_bytes():
            raise RuntimeError("Installed manufacturing replay changed the archived CSV.")
        shares = json.loads(run([
            "change", "--bundle", "manufacturing", "--from-year", "2019", "--to-year", "2023",
            "--format", "json",
        ]).stdout)
        by_country = {row["country_code"]: row for row in shares["rows"]}
        if (shares["data_origin"] != "worldbank_api"
                or shares["input"]["indicator"]["unit"] != "% of GDP"
                or shares["summary"]["absolute_calculated_count"] != 5
                or by_country["BRA"]["absolute_change"]["unit"] != "percentage points"
                or by_country["BRA"]["absolute_change"]["decimal_display"] != "2.9206630895004"
                or by_country["CAN"]["to"]["status"] != "missing"
                or by_country["CAN"]["absolute_change"]["reason"] != "endpoint_unavailable"):
            raise RuntimeError("Installed manufacturing comparison changed units, values or missingness.")

        def snapshot():
            return {path.relative_to(directory): path.read_bytes() if path.is_file() else None
                    for path in Path(directory).rglob("*")}

        original = snapshot()
        refused = run(arguments, expected=2)
        if refused.stdout or "Output already exists" not in refused.stderr:
            raise RuntimeError("The second command did not refuse the existing output as expected.")
        if original != snapshot():
            raise RuntimeError("Refusing an existing output changed the earlier evidence.")

        panel_arguments = ["panel", "--bundle", str(fixture), "--bundle",
                           str(checkout / "examples/synthetic-gdp"), "--output", "panel"]
        panel_result = json.loads(run(panel_arguments).stdout)
        panel = Path(directory) / "panel"
        panel_bytes = (panel / "panel.csv").read_bytes()
        coverage_bytes = (panel / "coverage.json").read_bytes()
        panel_manifest = json.loads((panel / "provenance.json").read_text(encoding="utf-8"))
        coverage = json.loads(coverage_bytes)
        if (panel_result["rows"] != 7 or panel_result["complete_cases"] != 1
                or panel_result["indicators"] != ["gdp", "population"]
                or panel_result["data_origin"] != "synthetic_fixture"):
            raise RuntimeError("Installed panel CLI summary disagrees with the synthetic example.")
        if (panel_manifest["tool_version"] != installed_version
                or panel_manifest["panel_csv_sha256"] != hashlib.sha256(panel_bytes).hexdigest()
                or panel_manifest["coverage_sha256"] != hashlib.sha256(coverage_bytes).hexdigest()):
            raise RuntimeError("Installed panel provenance has incorrect version or file checksums.")
        panel_rows = {(row["country_code"], row["year"]): row
                      for row in csv.DictReader(io.StringIO(panel_bytes.decode("utf-8")))}
        if (set(panel_rows) != {("IND", str(year)) for year in range(2021, 2024)}
                              | {("USA", str(year)) for year in range(2020, 2024)}
                or panel_rows[("USA", "2022")]["gdp_value"] != "12345.67890123456789"
                or panel_rows[("USA", "2022")]["population_value"] != "0"):
            raise RuntimeError("Installed panel lost country-years or exact source numeric values.")
        expected_counts = {
            "gdp": {"available": 3, "missing": 1, "not_returned": 2, "not_requested": 1},
            "population": {"available": 1, "missing": 1, "not_returned": 1, "not_requested": 4},
        }
        if (coverage["row_count"] != 7 or coverage["complete_case_count"] != 1
                or any(coverage["indicators"][alias]["counts"] != counts
                       for alias, counts in expected_counts.items())):
            raise RuntimeError("Installed panel coverage collapsed distinct missing-data states.")
        run(["panel", "--bundle", str(panel / "inputs/gdp"), "--bundle",
             str(panel / "inputs/population"), "--output", "panel-replay"])
        for filename, expected in (("panel.csv", panel_bytes), ("coverage.json", coverage_bytes)):
            if (Path(directory) / "panel-replay" / filename).read_bytes() != expected:
                raise RuntimeError("Embedded inputs did not reproduce the installed panel exactly.")
        original = snapshot()
        refused = run(panel_arguments, expected=2)
        if (refused.stdout or "Output already exists" not in refused.stderr or original != snapshot()):
            raise RuntimeError("Panel overwrite refusal failed to preserve existing research.")

        joint_args = ["panel-coverage", "--bundle", str(checkout / "examples/synthetic-gdp"),
                      "--bundle", str(fixture)]
        joint_json = run([*joint_args, "--format", "json"]).stdout
        joint_text = run(joint_args).stdout
        joint = json.loads(joint_json)
        summary = joint["summary"]
        if (joint["tool_version"] != installed_version
                or joint["data_origin"] != "synthetic_fixture"
                or (summary["row_count"], summary["jointly_requested_count"], summary["complete_case_count"]) != (7, 2, 1)
                or joint["pairs"][0]["both_available_count"] != 1
                or joint["pairs"][0]["one_available_count"] != 2
                or joint["pairs"][0]["neither_available_count"] != 4):
            raise RuntimeError("Installed joint coverage changed the synthetic overlap counts.")
        for row in joint["rows"]:
            exported = {key: str(value) if key == "year" else value for key, value in row.items()
                        if key != "complete_case"}
            if exported != panel_rows[(row["country_code"], str(row["year"]))]:
                raise RuntimeError("Joint coverage ledger disagrees with the exported panel.")
        if (not joint_text.isascii() or "Complete cases: 1" not in joint_text
                or "full selected-indicator union" not in joint_text):
            raise RuntimeError("Installed joint coverage text omits counts or denominator scope.")
        for output_format, expected in (("json", joint_json), ("text", joint_text)):
            module = subprocess.run(
                [sys.executable, "-I", "-m", "eco_evidence", *joint_args, "--format", output_format],
                cwd=directory, env=environment, text=True, capture_output=True, timeout=30,
            )
            if module.returncode != 0 or module.stderr or module.stdout != expected:
                raise RuntimeError("Installed module and console joint coverage disagree.")
        study_inputs = checkout / "examples/output-energy-study/inputs"
        study_args = [arg for alias in ("gdp", "population", "renewables")
                      for arg in ("--bundle", str(study_inputs / alias))]
        real_joint = json.loads(run(["panel-coverage", *study_args, "--format", "json"]).stdout)
        if (real_joint["summary"]["row_count"] != 30
                or real_joint["summary"]["complete_case_count"] != 18
                or [y["complete_case_count"] for y in real_joint["years"]] != [6, 6, 6, 0, 0]
                or [p["both_available_count"] for p in real_joint["pairs"]] != [30, 18, 18]):
            raise RuntimeError("Installed joint coverage changed the attributed real sample.")
        refused = run(["panel-coverage", "--bundle", str(fixture), "--bundle", str(fixture)], expected=2)
        if refused.stdout or "Traceback" in refused.stderr or original != snapshot():
            raise RuntimeError("Joint coverage changed files or accepted duplicate indicators.")

        def run_windows(arguments):
            """Check the installed console and isolated module on the same inputs."""
            console = run(arguments)
            module = subprocess.run(
                [sys.executable, "-I", "-m", "eco_evidence", *arguments],
                cwd=directory, env=environment, text=True, capture_output=True, timeout=30,
            )
            if console.stderr or module.returncode or module.stderr or module.stdout != console.stdout:
                raise RuntimeError("Installed panel windows console and module disagree.")
            return console.stdout

        windows_args = ["panel-windows", *study_args]
        windows_json = run_windows([*windows_args, "--format", "json"])
        windows = json.loads(windows_json)
        countries = ["BRA", "CAN", "DEU", "IND", "USA", "ZAF"]
        if (windows["tool_version"] != installed_version or windows["coverage"] != real_joint
                or windows["minimum_countries"] != 6 or windows["longest_year_count"] != 3
                or windows["by_minimum_countries"] != [
                    {"minimum_countries": k, "longest_year_count": 3, "window_count": 1}
                    for k in range(1, 7)]
                or windows["windows"] != [
                    {"start_year": 2019, "end_year": 2021, "country_codes": countries}]
                or [y["longest_year_count"] for y in windows["by_end_year"]] != [1, 2, 3, 0, 0]):
            raise RuntimeError("Installed panel windows changed the six-country sample or ledger.")
        windows_text = run_windows(windows_args)
        if ("2019-2021  (6)  BRA, CAN, DEU, IND, USA, ZAF" not in windows_text
                or "Minimum countries    Longest run (years)    Tied periods" not in windows_text):
            raise RuntimeError("Installed panel windows text lost the country list or minimums.")
        sample_args = ["panel-windows", *joint_args[1:], "--format", "json"]
        sample = json.loads(run_windows(sample_args))
        subset = json.loads(run_windows([*sample_args, "--min-countries", "1"]))
        if not run_windows(["panel-windows", *joint_args[1:], "--format", "text"]).endswith(joint_text):
            raise RuntimeError("Installed panel windows omitted the synthetic coverage audit.")
        if (sample["windows"] or sample["longest_year_count"] != 0 or sample["coverage"] != joint
                or sample["by_minimum_countries"] != subset["by_minimum_countries"]
                or sample["by_minimum_countries"] != [
                    {"minimum_countries": 1, "longest_year_count": 1, "window_count": 1},
                    {"minimum_countries": 2, "longest_year_count": 0, "window_count": 0}]
                or subset["coverage"] != joint or subset["windows"] != [
                    {"start_year": 2022, "end_year": 2022, "country_codes": ["USA"]}]):
            raise RuntimeError("Installed panel windows lost query scope or the reported zero.")
        refused = run([*sample_args, "--min-countries", "3"], expected=2)
        if refused.stdout or "Traceback" in refused.stderr or original != snapshot():
            raise RuntimeError("Panel windows changed files or accepted an impossible threshold.")

        change_args = ["change", "--bundle", str(checkout / "examples/synthetic-population-revised"),
                       "--from-year", "2021", "--to-year", "2022"]
        change_json = run([*change_args, "--format", "json"]).stdout
        change_text = run(change_args).stdout
        change = json.loads(change_json)
        endpoint = change["rows"][0]
        absolute, relative = endpoint["absolute_change"], endpoint["relative_change_percent"]
        if (change["tool_version"] != installed_version or change["data_origin"] != "synthetic_fixture"
                or change["summary"]["country_count"] != 1
                or change["summary"]["relative_calculated_count"] != 1
                or (endpoint["from"]["value"], endpoint["to"]["value"]) != ("42", "10")
                or (absolute["exact_numerator"], absolute["exact_denominator"], absolute["unit"]) != ("-32", "1", "people")
                or (relative["exact_numerator"], relative["exact_denominator"], relative["unit"]) != ("-1600", "21", "%")
                or relative["decimal_display"] != "-76.19047619047619047619047619"
                or not change_text.isascii() or "-1600/21" not in change_text):
            raise RuntimeError("Installed endpoint changes lost exact arithmetic, units or source cells.")
        for output_format, expected in (("json", change_json), ("text", change_text)):
            module = subprocess.run(
                [sys.executable, "-I", "-m", "eco_evidence", *change_args, "--format", output_format],
                cwd=directory, env=environment, text=True, capture_output=True, timeout=30,
            )
            if module.returncode != 0 or module.stderr or module.stdout != expected:
                raise RuntimeError("Installed module and console endpoint reports disagree.")
        for year, expected_available in ((2021, 6), (2023, 0)):
            real_change = json.loads(run([
                "change", "--bundle", str(checkout / "examples/output-energy-study/inputs/renewables"),
                "--from-year", "2019", "--to-year", str(year), "--format", "json",
            ]).stdout)
            if (real_change["data_origin"] != "worldbank_api"
                    or real_change["summary"]["country_count"] != 6
                    or real_change["summary"]["absolute_calculated_count"] != expected_available
                    or real_change["summary"]["relative_calculated_count"] != expected_available
                    or any(row["absolute_change"]["unit"] != "percentage points" for row in real_change["rows"])):
                raise RuntimeError("Installed endpoint report dropped countries or substituted renewable endpoints.")
        missing_change = json.loads(run([
            "change", "--bundle", str(fixture), "--from-year", "2020", "--to-year", "2022", "--format", "json",
        ]).stdout)["rows"][0]
        if (missing_change["from"]["status"] != "not_returned" or missing_change["to"]["value"] != "0"
                or missing_change["absolute_change"]["reason"] != "endpoint_unavailable"):
            raise RuntimeError("Installed endpoint report confused an absent endpoint with zero.")
        refused = run(["change", "--bundle", str(fixture), "--from-year", "2022", "--to-year", "2020"], expected=2)
        if refused.stdout or "Traceback" in refused.stderr or original != snapshot():
            raise RuntimeError("Endpoint changes modified files or accepted reversed years.")

        person_args = ["person-change", "--gdp-bundle", str(study_inputs / "gdp"),
                       "--population-bundle", str(study_inputs / "population"), "--from-year", "2019"]
        person_json = run([*person_args, "--to-year", "2023", "--format", "json"]).stdout
        person_text = run([*person_args, "--to-year", "2023"]).stdout
        person = json.loads(person_json)
        brazil = person["rows"][0]
        if (person["tool_version"] != installed_version or person["summary"]["relative_calculated_count"] != 6
                or brazil["country_code"] != "BRA" or brazil["from"]["population"]["value"] != "207455459"
                or brazil["to"]["gdp"]["value"] != "1961080794855.6"
                or brazil["absolute_change"]["decimal_display"] != "516.5865017789382097795443881"
                or not person_text.isascii() or "377127921645675677873/730038280804826850" not in person_text):
            raise RuntimeError("Installed GDP per person comparison lost the source values or exact change.")
        for output_format, expected in (("json", person_json), ("text", person_text)):
            module = subprocess.run(
                [sys.executable, "-I", "-m", "eco_evidence", *person_args, "--to-year", "2023", "--format", output_format],
                cwd=directory, env=environment, capture_output=True, text=True, timeout=30, check=True,
            )
            if module.stdout != expected or module.stderr:
                raise RuntimeError("Installed person-change and module outputs differ.")
        refused = run([*person_args, "--to-year", "2019"], expected=2)
        if refused.stdout or "ascending" not in refused.stderr or "Traceback" in refused.stderr or original != snapshot():
            raise RuntimeError("GDP per person comparison modified files or accepted equal years.")

        inspection = json.loads(run(["inspect", "--bundle", str(bundle), "--baseline",
                                     str(fixture), "--format", "json"]).stdout)
        if (inspection["tool_version"] != installed_version
                or inspection["bundle"]["data_origin"] != "synthetic_fixture"
                or inspection["bundle"]["indicator"]["unit"] != "people"
                or inspection["comparison"]["changed_row_count"] != 0
                or inspection["comparison"]["metadata_changes"]):
            raise RuntimeError("Installed inspection changed the meaning of an archived replay.")
        revised_fixture = checkout / "examples/synthetic-population-revised"
        revision = json.loads(run(["inspect", "--bundle", str(revised_fixture),
                                   "--baseline", str(fixture), "--format", "json"]).stdout)["comparison"]
        if (revision["changed_row_count"] != 3 or revision["numeric_value_change_count"] != 1
                or revision["row_field_change_counts"]["status"] != 2
                or revision["source_update_changed"]):
            raise RuntimeError("Installed inspection confused source dates, values or missing-data revisions.")
        text = run(["inspect", "--bundle", str(bundle)]).stdout
        if "SP.POP.TOTL" not in text or "synthetic_fixture" not in text:
            raise RuntimeError("Installed inspection text omitted source identity or origin.")
        refused = run(["inspect", "--bundle", str(bundle), "--baseline",
                       str(checkout / "examples/synthetic-gdp"), "--format", "json"], expected=2)
        if refused.stdout or "Traceback" in refused.stderr or original != snapshot():
            raise RuntimeError("Inspection changed inputs or failed to reject incomparable queries cleanly.")

        quality_arguments = ["quality", "--bundle", str(fixture)]
        quality_json = run([*quality_arguments, "--format", "json"]).stdout
        quality = json.loads(quality_json)
        if (quality["tool_version"] != installed_version
                or quality["bundle"]["data_origin"] != "synthetic_fixture"
                or quality["summary"]["counts"] != {"available": 1, "missing": 1, "not_returned": 1}
                or quality["summary"]["zero_value_count"] != 1
                or quality["summary"]["gap_year_count"] != 2
                or quality["countries"][0]["gaps"] != [{
                    "start_year": 2020, "end_year": 2021, "length": 2,
                    "position": "leading", "counts": {"missing": 1, "not_returned": 1}}]
                or [(row["year"], row["status"], row["value"]) for row in quality["rows"]]
                   != [(2020, "not_returned", ""), (2021, "missing", ""), (2022, "available", "0")]):
            raise RuntimeError("Installed quality audit lost source rows, zero or gap distinctions.")
        quality_text = run(quality_arguments).stdout
        if (not quality_text.isascii() or "synthetic_fixture" not in quality_text
                or "SP.POP.TOTL" not in quality_text or "leading" not in quality_text):
            raise RuntimeError("Installed quality text omitted source identity or gap interpretation.")
        for output_format, expected_report in (("json", quality_json), ("text", quality_text)):
            module = subprocess.run(
                [sys.executable, "-I", "-m", "eco_evidence", *quality_arguments, "--format", output_format],
                cwd=directory, env=environment, text=True, capture_output=True, timeout=30,
            )
            if module.returncode != 0 or module.stdout != expected_report or module.stderr:
                raise RuntimeError("Installed module and console quality reports disagree.")
        renewable_quality = json.loads(run([
            "quality", "--bundle", str(checkout / "examples/output-energy-study/inputs/renewables"),
            "--format", "json",
        ]).stdout)
        if (renewable_quality["bundle"]["data_origin"] != "worldbank_api"
                or renewable_quality["summary"]["row_count"] != 30
                or renewable_quality["summary"]["counts"] != {"available": 18, "missing": 12, "not_returned": 0}
                or renewable_quality["summary"]["gap_position_counts"]["trailing"] != 6
                or renewable_quality["rule"]["maximum"] != "100"):
            raise RuntimeError("Installed quality audit changed the retained renewable archive's coverage.")
        refused = run(["quality", "--bundle", str(checkout / "examples/noaa-global-co2")], expected=2)
        if refused.stdout or "Traceback" in refused.stderr or original != snapshot():
            raise RuntimeError("Quality audit changed files or accepted an incompatible climate archive.")

        study_example = checkout / "examples/output-energy-study"

        def study_arguments(inputs, output):
            return ["study", "--gdp-bundle", str(inputs / "gdp"), "--population-bundle",
                    str(inputs / "population"), "--renewables-bundle", str(inputs / "renewables"),
                    "--output", str(output)]

        study = Path(directory) / "study"
        study_result = json.loads(run(study_arguments(study_example / "inputs", study)).stdout)
        if (study_result["rows"], study_result["derived"], study_result["complete_pairs"], study_result["data_origin"]) != (30, 30, 18, "worldbank_api"):
            raise RuntimeError("Installed worked study changed coverage or source origin.")
        study_manifest = json.loads((study / "provenance.json").read_text(encoding="utf-8"))
        if study_manifest["tool_version"] != installed_version:
            raise RuntimeError("Study records the wrong installed version.")
        study_replay = Path(directory) / "study-replay"
        run(study_arguments(study / "inputs", study_replay))
        for filename, hash_key in (("study.csv", "study_csv_sha256"), ("summary.json", "summary_sha256")):
            content = (study / filename).read_bytes()
            if (content != (study_example / filename).read_bytes()
                    or content != (study_replay / filename).read_bytes()
                    or hashlib.sha256(content).hexdigest() != study_manifest[hash_key]):
                raise RuntimeError("Installed study cannot reproduce its archived calculation and coverage.")
        original = snapshot()
        refused = run(study_arguments(study_example / "inputs", study), expected=2)
        if refused.stdout or "Output already exists" not in refused.stderr or original != snapshot():
            raise RuntimeError("Study overwrite refusal did not preserve earlier research.")
        climate_example = checkout / "examples/noaa-global-co2"
        climate_arguments = ["climate", "--start-year", "2020", "--end-year", "2026",
                             "--offline", str(climate_example), "--output", "climate"]
        climate_result = json.loads(run(climate_arguments).stdout)
        climate = Path(directory) / "climate"
        climate_bytes = (climate / "data.csv").read_bytes()
        climate_manifest = json.loads((climate / "provenance.json").read_text(encoding="utf-8"))
        if (climate_result["rows"] != 7 or climate_result["data_origin"] != "noaa_gml"
                or climate_result["counts"] != {"available": 6, "not_returned": 1}
                or climate_bytes != (climate_example / "data.csv").read_bytes()
                or climate_manifest["tool_version"] != installed_version
                or climate_manifest["data_csv_sha256"] != hashlib.sha256(climate_bytes).hexdigest()):
            raise RuntimeError("Installed NOAA climate replay lost coverage, exact source tokens or provenance.")
        climate_rows = list(csv.DictReader(io.StringIO(climate_bytes.decode("utf-8"))))
        if (climate_rows[-1]["year"] != "2026" or climate_rows[-1]["status"] != "not_returned"
                or climate_rows[-1]["co2_mean"] or climate_rows[-1]["co2_uncertainty"]
                or any(row["spatial_scope"] != "global_marine_surface" or row["unit"] != "ppm"
                       for row in climate_rows)):
            raise RuntimeError("Installed NOAA climate replay changed geography, units or absent-year semantics.")
        run(["climate", "--start-year", "2020", "--end-year", "2026",
             "--offline", str(climate), "--output", "climate-replay"])
        climate_replay = Path(directory) / "climate-replay"
        if ((climate_replay / "data.csv").read_bytes() != climate_bytes
                or json.loads((climate_replay / "provenance.json").read_text())["raw_sources"]
                != climate_manifest["raw_sources"]):
            raise RuntimeError("Installed NOAA archive cannot reproduce its original values, uncertainty and retrieval lineage.")
        original = snapshot()
        refused = run(climate_arguments, expected=2)
        if refused.stdout or "Output already exists" not in refused.stderr or original != snapshot():
            raise RuntimeError("NOAA climate overwrite refusal did not preserve earlier research.")

        inspection_arguments = ["climate-inspect", "--bundle", str(climate),
                                "--baseline", str(climate_example)]
        noaa_json = run([*inspection_arguments, "--format", "json"]).stdout
        noaa_text = run(inspection_arguments).stdout
        noaa_report = json.loads(noaa_json)
        if (noaa_report["tool_version"] != installed_version
                or noaa_report["bundle"]["counts"] != {"available": 6, "not_returned": 1}
                or noaa_report["bundle"]["row_count"] != 7
                or noaa_report["comparison"]["changed_row_count"] != 0
                or noaa_report["comparison"]["metadata_changes"]
                or noaa_report["comparison"]["raw_source_changes"]
                or not noaa_text.isascii()):
            raise RuntimeError("Installed NOAA inspection lost rows or treated replay as a source revision.")
        for row, expected in zip(noaa_report["bundle"]["rows"], climate_rows, strict=True):
            if any(str(row[key]) != value for key, value in expected.items()):
                raise RuntimeError("Installed inspection disagrees with independently checked NOAA replay rows.")
        for output_format, expected_report in (("json", noaa_json), ("text", noaa_text)):
            module = subprocess.run(
                [sys.executable, "-I", "-m", "eco_evidence", *inspection_arguments, "--format", output_format],
                cwd=directory, env=environment, text=True, capture_output=True, timeout=30,
            )
            if module.returncode != 0 or module.stdout != expected_report or module.stderr:
                raise RuntimeError("Installed NOAA inspection module and console reports disagree.")
        if original != snapshot():
            raise RuntimeError("NOAA inspection changed the input archives.")

        difference_arguments = ["climate-differences", "--bundle", str(climate)]
        difference_json = run([*difference_arguments, "--format", "json"]).stdout
        difference_text = run(difference_arguments).stdout
        differences = json.loads(difference_json)
        if (differences["tool_version"] != installed_version
                or differences["artifact_type"] != "climate_annual_mean_differences"
                or differences["input"] != noaa_report["bundle"]
                or differences["summary"]["interval_count"] != 6
                or differences["summary"]["calculated_count"] != 5
                or differences["summary"]["not_calculated_count"] != 1
                or not difference_text.isascii()):
            raise RuntimeError("Installed annual-mean differences lost coverage, source context or version identity.")
        for index, expected in enumerate(("2.26", "2.38", "2.27", "3.44", "2.84", None)):
            row = differences["rows"][index]
            if (row["from"] != noaa_report["bundle"]["rows"][index]
                    or row["to"] != noaa_report["bundle"]["rows"][index + 1]):
                raise RuntimeError("Annual-mean differences substituted source years or changed source cells.")
            value = row["mean_difference"]
            if value["exact_decimal"] != expected or value["unit"] != "ppm":
                raise RuntimeError("Installed annual-mean difference disagrees with the worked archive example.")
            if expected is None:
                if (value["status"] != "not_calculated" or value["reason"] != "endpoint_unavailable"
                        or value["exact_numerator"] is not None or value["exact_denominator"] is not None):
                    raise RuntimeError("Missing annual mean was filled or calculated.")
            else:
                exact = Fraction(expected)
                if (value["status"] != "calculated" or value["reason"] is not None
                        or value["exact_numerator"] != str(exact.numerator)
                        or value["exact_denominator"] != str(exact.denominator)
                        or f"Exact fraction: {exact.numerator}/{exact.denominator}" not in difference_text):
                    raise RuntimeError("Exact annual-mean differences were rounded or mislabeled.")
            if row["difference_uncertainty"] != {
                "status": "not_calculated", "reason": "joint_uncertainty_not_provided", "value": None, "unit": "ppm",
            }:
                raise RuntimeError("The installed command invented a difference uncertainty.")
        for output_format, expected_report in (("json", difference_json), ("text", difference_text)):
            module = subprocess.run(
                [sys.executable, "-I", "-m", "eco_evidence", *difference_arguments, "--format", output_format],
                cwd=directory, env=environment, text=True, capture_output=True, timeout=30,
            )
            repeated = run([*difference_arguments, "--format", output_format])
            if (module.returncode != 0 or module.stdout != expected_report or module.stderr
                    or repeated.stdout != expected_report or repeated.stderr):
                raise RuntimeError("Installed annual-mean difference entry points are not deterministic.")
        refused = run(["climate-differences", "--bundle", str(fixture)], expected=2)
        if refused.stdout or "Traceback" in refused.stderr or original != snapshot():
            raise RuntimeError("Annual-mean differences changed files or accepted a World Bank archive.")

        # Derived test copies are explicitly synthetic, never official source vintages.
        synthetic_paths = [Path(directory) / name for name in ("synthetic-noaa-base", "synthetic-noaa-revised")]
        for index, path in enumerate(synthetic_paths):
            shutil.copytree(climate, path)
            raw_path = path / "raw/co2_annmean_gl.txt"
            body = b"# Synthetic revision test; values are not official NOAA observations.\n" + raw_path.read_bytes()
            if index:
                body = b"".join(b"2020 412.4400 0.08\n" if line.split()[:1] == [b"2020"] else line
                                for line in body.splitlines(keepends=True))
            raw_path.write_bytes(body)
            manifest_path = path / "provenance.json"
            manifest = json.loads(manifest_path.read_bytes())
            manifest["data_origin"] = "synthetic_fixture"
            manifest["raw_sources"][0]["sha256"] = hashlib.sha256(body).hexdigest()
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            (path / "data.csv").unlink()
        original = snapshot()
        revision = json.loads(run(["climate-inspect", "--bundle", str(synthetic_paths[1]),
                                   "--baseline", str(synthetic_paths[0]), "--format", "json"]).stdout)
        comparison = revision["comparison"]
        if (revision["bundle"]["data_origin"] != "synthetic_fixture"
                or comparison["changed_row_count"] != 1
                or comparison["numeric_value_change_counts"] != {"co2_mean": 0, "co2_uncertainty": 1}
                or comparison["representation_change_counts"] != {"co2_mean": 1, "co2_uncertainty": 0}
                or comparison["source_file_creation_changed"] or comparison["chronology_inferred"]):
            raise RuntimeError("Installed NOAA comparison confused uncertainty, representation or source chronology.")
        refused = run(["climate-inspect", "--bundle", str(climate), "--baseline", str(synthetic_paths[0])], expected=2)
        if refused.stdout or "Traceback" in refused.stderr or original != snapshot():
            raise RuntimeError("NOAA comparison changed archives or accepted mixed synthetic and source origins.")
        for path in synthetic_paths:
            report = json.loads(run(["climate-differences", "--bundle", str(path), "--format", "json"]).stdout)
            if (report["data_origin"] != "synthetic_fixture"
                    or report["rows"][0]["mean_difference"]["exact_decimal"] != "2.26"):
                raise RuntimeError("Annual-mean differences lost the synthetic label or confused representation with magnitude.")
        if original != snapshot():
            raise RuntimeError("Annual-mean differences modified the synthetic source archives.")
        if fixture_snapshot() != original_fixtures:
            raise RuntimeError("An installed command changed one of the original example archives.")
    print(f"Installed eco-evidence {installed_version}: fetch, panel, panel-coverage, panel-windows, inspect, quality, change, person-change, study, climate, climate-inspect, climate-differences, offline replay and preservation passed.")


if __name__ == "__main__":
    main()
