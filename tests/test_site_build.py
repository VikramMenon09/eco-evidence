"""Public-site acceptance against the existing attributed research archives."""

import csv
from decimal import Decimal
from fractions import Fraction
import hashlib
import importlib.util
import io
from itertools import combinations
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from eco_evidence.climate import ClimateQuery, export_climate
from eco_evidence.change import endpoint_change
from eco_evidence.core import EvidenceError
from eco_evidence.person_change import person_change
from eco_evidence.study import export_study


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("eco_site_builder", ROOT / "scripts/build_site.py")
builder = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(builder)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


class SiteBuildTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="eco-site-test-")
        self.addCleanup(temporary.cleanup)
        self.temporary = Path(temporary.name)
        self.root = self.temporary / "checkout"
        for name in ("output-energy-study", "noaa-global-co2", "manufacturing-share"):
            shutil.copytree(ROOT / "examples" / name, self.root / "examples" / name)
        (self.root / "web").mkdir()
        for name in builder.REQUIRED_ASSETS:
            (self.root / "web" / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / "web" / name).write_text(f"Test public asset: {name}\n", encoding="utf-8")

    def build(self, name="site"):
        output = self.temporary / name
        with patch("socket.create_connection", side_effect=AssertionError("Network forbidden")), \
                patch("urllib.request.urlopen", side_effect=AssertionError("Network forbidden")), \
                patch("eco_evidence.climate.open_noaa", side_effect=AssertionError("Network forbidden")):
            receipt = builder.build_site(output, root=self.root)
        return output, receipt, read_json(output / "data.json")

    def test_exact_reconstructed_records_and_missingness_reach_the_browser(self):
        output, receipt, data = self.build()
        self.assertEqual(receipt["network_requests"], 0)
        self.assertEqual((receipt["country_rows"], receipt["climate_rows"]), (30, 7))
        self.assertEqual(data["schema_version"], 1)
        study, climate = data["study"], data["climate"]
        self.assertEqual(study["default_year"], 2021)
        self.assertEqual(study["years"], [2019, 2020, 2021, 2022, 2023])
        self.assertEqual([item["code"] for item in study["countries"]], builder.COUNTRIES)
        self.assertEqual(sum(row["renewables_status"] == "missing" for row in study["rows"]), 12)
        self.assertEqual(sum(row["pair_complete"] == "true" for row in study["rows"]), 18)
        for row in study["rows"]:
            self.assertIsInstance(row["year"], int)
            self.assertIsInstance(row["gdp_per_person"], str)
            self.assertEqual(row["data_origin"], "worldbank_api")
            if row["renewables_status"] == "missing":
                self.assertEqual(row["renewables_value"], "")
                self.assertNotEqual(row["gdp_per_person"], "")
        self.assertEqual(climate["rows"][-1], {
            "year": 2026, "co2_mean": "", "co2_uncertainty": "", "unit": "ppm",
            "status": "not_returned", "spatial_scope": "global_marine_surface", "data_origin": "noaa_gml",
        })
        self.assertEqual((climate["rows"][3]["co2_mean"], climate["rows"][3]["co2_uncertainty"]), ("419.35", "0.10"))
        for section, filename, original in (
            (study, "study.csv", self.root / "examples/output-energy-study/study.csv"),
            (climate, "data.csv", self.root / "examples/noaa-global-co2/data.csv"),
        ):
            exported = (output / section["downloads"]["csv"]).read_bytes()
            self.assertEqual(exported, original.read_bytes())
            rows = list(csv.DictReader(io.StringIO(exported.decode("utf-8"))))
            for row in rows:
                row["year"] = int(row["year"])
            self.assertEqual(section["rows"], rows)

    def test_sources_retain_original_dates_definitions_providers_and_qualified_terms(self):
        _, _, data = self.build()
        self.assertNotIn("built_at", data)
        for item in data["study"]["sources"]:
            original = read_json(self.root / "examples/output-energy-study/inputs" / item["alias"] / "provenance.json")
            self.assertEqual(item["indicator"]["source_note"], original["indicator"]["source_note"])
            self.assertEqual(item["indicator"]["source_organization"], original["indicator"]["source_organization"])
            self.assertEqual(item["source"]["last_updated"], "2026-11-11")
            self.assertEqual({raw["retrieved_at"] for raw in item["raw_sources"]},
                             {raw["retrieved_at"] for raw in original["raw_sources"]})
            self.assertIn("no indicator-specific", item["licensing"]["scope"])
        self.assertEqual(data["climate"]["retrieved_at"], ["2026-11-27T07:34:50Z"])
        self.assertIn("monte carlo", data["climate"]["source"]["uncertainty_definition"])
        self.assertEqual(data["study"]["calculation"]["precision_significant_digits"], 28)

    def test_every_relative_download_exists_and_complete_zips_replay_offline(self):
        output, _, data = self.build()
        unpacked = self.temporary / "unpacked"
        for key, directory in (("study", "country-study"), ("climate", "global-co2"),
                               ("manufacturing", "manufacturing-share")):
            for relative in data[key]["downloads"].values():
                self.assertTrue(relative.startswith("downloads/"))
                self.assertNotIn("..", Path(relative).parts)
                self.assertTrue((output / relative).is_file())
            with ZipFile(output / data[key]["downloads"]["bundle"]) as archive:
                self.assertIn(directory + "/ATTRIBUTION.md", archive.namelist())
                self.assertIn(directory + "/provenance.json", archive.namelist())
                self.assertTrue(all(name.startswith(directory + "/") for name in archive.namelist()))
                archive.extractall(unpacked)
        study = unpacked / "country-study"
        export_study(*(study / "inputs" / alias for alias in builder.ALIASES), self.temporary / "replay-study")
        export_climate(ClimateQuery(2020, 2026), self.temporary / "replay-climate", offline=unpacked / "global-co2")
        self.assertEqual((self.temporary / "replay-study/study.csv").read_bytes(), (output / data["study"]["downloads"]["csv"]).read_bytes())
        self.assertEqual((self.temporary / "replay-climate/data.csv").read_bytes(), (output / data["climate"]["downloads"]["csv"]).read_bytes())
        self.assertEqual((study / "ATTRIBUTION.md").read_bytes(), (self.root / "examples/output-energy-study/ATTRIBUTION.md").read_bytes())

    def test_preexisting_derived_csvs_are_not_used_as_evidence(self):
        expected = (self.root / "examples/output-energy-study/study.csv").read_bytes()
        shares = (self.root / "examples/manufacturing-share/data.csv").read_bytes()
        for path in self.root.glob("examples/**/data.csv"):
            path.write_text("tampered derived file\n", encoding="utf-8")
        (self.root / "examples/output-energy-study/study.csv").write_text("not evidence\n", encoding="utf-8")
        output, _, data = self.build()
        self.assertEqual((output / data["study"]["downloads"]["csv"]).read_bytes(), expected)
        self.assertEqual((output / data["manufacturing"]["downloads"]["csv"]).read_bytes(), shares)
        self.assertEqual(data["climate"]["rows"][0]["co2_mean"], "412.44")
        self.assertEqual(data["climate"]["differences"]["rows"][0]["mean_difference"]["exact_decimal"], "2.26")

    def test_climate_differences_retain_all_consecutive_pairs_and_source_tokens(self):
        output, _, data = self.build()
        self.assertEqual((output / "climate.js").read_bytes(), (self.root / "web/climate.js").read_bytes())
        climate = data["climate"]
        report = climate["differences"]
        for field in ("query", "data_origin", "source", "raw_source", "counts", "rows"):
            self.assertEqual(report["input"][field], climate[field])
        self.assertEqual(climate["years"], list(range(2020, 2027)))
        self.assertEqual(report["summary"]["interval_count"], 6)
        self.assertEqual([row["from"] for row in report["rows"]], climate["rows"][:-1])
        self.assertEqual([row["to"] for row in report["rows"]], climate["rows"][1:])
        self.assertEqual(report["summary"]["calculated_count"], 5)
        self.assertEqual(report["summary"]["not_calculated_count"], 1)
        changes = [row["mean_difference"] for row in report["rows"]]
        self.assertEqual([change["exact_decimal"] for change in changes],
                         ["2.26", "2.38", "2.27", "3.44", "2.84", None])
        self.assertEqual([change["status"] for change in changes], ["calculated"] * 5 + ["not_calculated"])
        self.assertEqual(changes[-1]["reason"], "endpoint_unavailable")
        self.assertEqual(report["rows"][-1]["to"]["status"], "not_returned")
        for row in report["rows"]:
            self.assertEqual(row["mean_difference"]["unit"], "ppm")
            self.assertEqual(row["difference_uncertainty"]["status"], "not_calculated")
            self.assertIsNone(row["difference_uncertainty"]["value"])

    def test_climate_difference_download_replays_from_the_packaged_archive(self):
        output, _, data = self.build()
        climate = data["climate"]
        downloads = climate["downloads"]
        self.assertEqual(downloads["differences"], "downloads/global-co2-differences.json")
        download = (output / downloads["differences"]).read_bytes()
        self.assertEqual(json.loads(download), climate["differences"])
        unpacked = self.temporary / "climate-inputs"
        with ZipFile(output / downloads["bundle"]) as archive:
            archive.extractall(unpacked)
        bundle = unpacked / "global-co2"
        manifest = (bundle / "provenance.json").read_bytes()
        self.assertEqual(manifest, (output / downloads["provenance"]).read_bytes())
        raw = (bundle / "raw/co2_annmean_gl.txt").read_bytes()
        self.assertEqual(raw, (self.root / "examples/noaa-global-co2/raw/co2_annmean_gl.txt").read_bytes())
        source = climate["differences"]["input"]
        self.assertEqual(source["original_manifest_sha256"], hashlib.sha256(manifest).hexdigest())
        self.assertEqual(source["raw_source"]["sha256"], hashlib.sha256(raw).hexdigest())
        result = subprocess.run([
            sys.executable, "-m", "eco_evidence", "climate-differences", "--bundle", str(bundle), "--format", "json",
        ], cwd=ROOT, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, b"")
        self.assertEqual(result.stdout, download)

    def test_oversized_climate_difference_report_prevents_publication(self):
        output = self.temporary / "oversized-climate/site"
        with patch("eco_evidence.climate_differences.MAX_REPORT_BYTES", 1):
            with self.assertRaisesRegex(EvidenceError, "annual-mean differences report exceeds"):
                builder.build_site(output, root=self.root)
        self.assertFalse(output.parent.exists())

    def test_every_endpoint_download_replays_from_the_exact_packaged_inputs(self):
        before = {str(path): path.read_bytes() for path in self.root.glob("examples/**/*") if path.is_file()}
        output, receipt, data = self.build()
        self.assertEqual(receipt["change_reports"], 50)
        changes = data["changes"]
        self.assertEqual({key: value for key, value in changes.items() if key != "reports"}, {
            "schema_version": 1, "default_indicator": "renewables",
            "default_from_year": 2019, "default_to_year": 2021,
        })
        self.assertEqual([(item["alias"], item["from_year"], item["to_year"]) for item in changes["reports"]],
                         [(alias, start, end) for alias in ("gdp", "population", "renewables", "gdp_per_person",
                                                          "manufacturing")
                          for start, end in combinations(range(2019, 2024), 2)])
        unpacked = self.temporary / "change-inputs"
        for section in ("study", "manufacturing"):
            with ZipFile(output / data[section]["downloads"]["bundle"]) as archive:
                archive.extractall(unpacked)
        inputs = {alias: unpacked / "country-study/inputs" / alias for alias in builder.ALIASES}
        inputs["manufacturing"] = unpacked / "manufacturing-share"
        sources = {item["alias"]: item for item in data["study"]["sources"]}
        sources["manufacturing"] = data["manufacturing"]["source"]
        for item in changes["reports"]:
            with self.subTest(alias=item["alias"], start=item["from_year"], end=item["to_year"]):
                years = item["from_year"], item["to_year"]
                if item["alias"] == "gdp_per_person":
                    expected = person_change(inputs["gdp"], inputs["population"], *years)
                    self.assertEqual(set(expected["inputs"]), {"gdp", "population"})
                    overviews = expected["inputs"]
                else:
                    expected = endpoint_change(inputs[item["alias"]], *years)
                    overviews = {item["alias"]: expected["input"]}
                self.assertEqual(item["report"], expected)
                expected_path = f"downloads/changes/{item['alias']}-{item['from_year']}-{item['to_year']}.json"
                self.assertEqual(item["download"], expected_path)
                self.assertEqual((output / expected_path).read_bytes(),
                                 (json.dumps(expected, ensure_ascii=True, indent=2, sort_keys=True) + "\n").encode("utf-8"))
                for alias, overview in overviews.items():
                    manifest = (inputs[alias] / "provenance.json").read_bytes()
                    self.assertEqual(overview["original_manifest_sha256"], hashlib.sha256(manifest).hexdigest())
                    source = sources[alias]
                    for field in ("indicator", "source", "raw_sources", "licensing"):
                        self.assertEqual(overview[field], source[field])
        self.assertEqual(before, {str(path): path.read_bytes() for path in self.root.glob("examples/**/*") if path.is_file()})

    def test_cli_replays_available_and_missing_endpoint_downloads_byte_for_byte(self):
        output, _, data = self.build()
        unpacked = self.temporary / "cli-change-inputs"
        with ZipFile(output / data["study"]["downloads"]["bundle"]) as archive:
            archive.extractall(unpacked)
        for year in (2021, 2023):
            with self.subTest(to_year=year):
                result = subprocess.run([
                    sys.executable, "-m", "eco_evidence", "change", "--bundle",
                    str(unpacked / "country-study/inputs/renewables"),
                    "--from-year", "2019", "--to-year", str(year), "--format", "json",
                ], cwd=ROOT, capture_output=True, timeout=15)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stderr, b"")
                self.assertEqual(result.stdout,
                                 (output / f"downloads/changes/renewables-2019-{year}.json").read_bytes())

    def test_person_downloads_replay_on_cli_and_use_unrounded_source_values(self):
        output, _, data = self.build()
        with ZipFile(output / data["study"]["downloads"]["bundle"]) as archive:
            archive.extractall(self.temporary / "person-replay")
        inputs = self.temporary / "person-replay/country-study/inputs"
        source = {(row["country_code"], row["year"]): row for row in data["study"]["rows"]}
        checked = 0
        for start, end in combinations(range(2019, 2024), 2):
            result = subprocess.run([
                sys.executable, "-m", "eco_evidence", "person-change",
                "--gdp-bundle", str(inputs / "gdp"), "--population-bundle", str(inputs / "population"),
                "--from-year", str(start), "--to-year", str(end), "--format", "json",
            ], cwd=ROOT, capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, b"")
            self.assertEqual(result.stdout, (output / f"downloads/changes/gdp_per_person-{start}-{end}.json").read_bytes())
            for row in json.loads(result.stdout)["rows"]:
                ratios = []
                for key, year in (("from", start), ("to", end)):
                    original = source[row["country_code"], year]
                    for alias in ("gdp", "population"):
                        for field in ("value", "status", "unit", "country_name", "source_obs_status"):
                            self.assertEqual(row[key][alias][field], original[f"{alias}_{field}"])
                    ratios.append(Fraction(original["gdp_value"]) / Fraction(original["population_value"]))
                delta = ratios[1] - ratios[0]
                for quantity, value in ((row["from"]["gdp_per_person"], ratios[0]),
                                        (row["to"]["gdp_per_person"], ratios[1]),
                                        (row["absolute_change"], delta),
                                        (row["relative_change_percent"], 100 * delta / ratios[0])):
                    self.assertEqual((quantity["exact_numerator"], quantity["exact_denominator"]),
                                     (str(value.numerator), str(value.denominator)))
                checked += 1
        self.assertEqual(checked, 60)

    def test_single_indicator_matrix_retains_every_source_cell_and_exact_arithmetic(self):
        _, _, data = self.build()
        source_rows = {(row["country_code"], row["year"]): row for row in data["study"]["rows"]}
        manufacturing = {(row["country_code"], row["year"]): row for row in data["manufacturing"]["rows"]}
        calculated = unavailable = 0
        for item in data["changes"]["reports"]:
            alias, report = item["alias"], item["report"]
            if alias == "gdp_per_person":
                continue
            self.assertEqual([row["country_code"] for row in report["rows"]], builder.COUNTRIES)
            self.assertEqual(report["summary"]["country_count"], 6)
            for row in report["rows"]:
                for endpoint, year in (("from", item["from_year"]), ("to", item["to_year"])):
                    if alias == "manufacturing":
                        self.assertEqual(row[endpoint], manufacturing[row["country_code"], year])
                        continue
                    source = source_rows[(row["country_code"], year)]
                    self.assertEqual(row[endpoint]["year"], year)
                    self.assertEqual(row[endpoint]["country_code"], row["country_code"])
                    self.assertEqual(row[endpoint]["data_origin"], "worldbank_api")
                    for field in ("value", "status", "unit", "country_name", "source_obs_status"):
                        self.assertEqual(row[endpoint][field], source[f"{alias}_{field}"])
                absolute, relative = row["absolute_change"], row["relative_change_percent"]
                unit = "percentage points" if alias in ("renewables", "manufacturing") else row["from"]["unit"]
                self.assertEqual(absolute["unit"], unit)
                self.assertEqual(relative["unit"], "%")
                if row["from"]["status"] == row["to"]["status"] == "available":
                    first, last = (Fraction(Decimal(row[key]["value"])) for key in ("from", "to"))
                    self.assertGreater(first, 0)  # This attributed archive has positive baselines.
                    for result, value in ((absolute, last - first), (relative, (last - first) / first * 100)):
                        self.assertEqual(result["status"], "calculated")
                        self.assertIsNone(result["reason"])
                        self.assertEqual((result["exact_numerator"], result["exact_denominator"]),
                                         (str(value.numerator), str(value.denominator)))
                    calculated += 1
                else:
                    for result in (absolute, relative):
                        self.assertEqual(result["status"], "not_calculated")
                        self.assertEqual(result["reason"], "endpoint_unavailable")
                        for field in ("exact_numerator", "exact_denominator", "decimal_display"):
                            self.assertIsNone(result[field])
                    unavailable += 1
            if alias == "renewables" and item["to_year"] == 2023:
                self.assertEqual(report["summary"]["both_endpoints_available_count"], 0)
                self.assertTrue(all(row["to"]["status"] == "missing" and row["to"]["value"] == ""
                                    for row in report["rows"]))
        self.assertEqual((calculated, unavailable), (138 + 56, 42 + 4))

    def test_manufacturing_downloads_preserve_the_separate_archive_and_null(self):
        original = self.root / "examples/manufacturing-share"
        (original / "unrelated.txt").write_text("private notes", encoding="ascii")
        output, receipt, data = self.build()
        series = data["manufacturing"]
        source, downloads = series["source"], series["downloads"]
        self.assertEqual(receipt["manufacturing_rows"], 30)
        self.assertEqual(source["query"]["indicator"], "NV.IND.MANF.ZS")
        self.assertEqual(source["counts"], {"available": 29, "missing": 1, "not_returned": 0})
        self.assertEqual(source["source"]["last_updated"], "2026-12-16")
        self.assertEqual(source["data_origin"], "worldbank_api")
        self.assertEqual(source["indicator"]["unit"], "% of GDP")
        self.assertEqual(len(series["rows"]), 30)
        self.assertEqual([(r["country_code"], r["year"], r["value"], r["status"]) for r in series["rows"]
                          if r["status"] != "available"], [("CAN", 2023, "", "missing")])
        metadata = read_json(original / "provenance.json")
        self.assertEqual({r["url"]: (r["retrieved_at"], r["sha256"]) for r in source["raw_sources"]},
                         {r["url"]: (r["retrieved_at"], r["sha256"]) for r in metadata["raw_sources"]})
        with ZipFile(output / downloads["bundle"]) as archive:
            self.assertEqual(set(archive.namelist()), {
                "manufacturing-share/" + name for name in
                ["data.csv", "provenance.json", "ATTRIBUTION.md", "raw/001.json", "raw/002.json", "raw/003.json"]
            })
            for filename, key in (("data.csv", "csv"), ("provenance.json", "provenance"),
                                  ("ATTRIBUTION.md", "attribution")):
                content = archive.read("manufacturing-share/" + filename)
                self.assertEqual(content, (output / downloads[key]).read_bytes())
                if key != "provenance":
                    self.assertEqual(content, (original / filename).read_bytes())
            for record in metadata["raw_sources"]:
                self.assertEqual(archive.read("manufacturing-share/" + record["file"]),
                                 (original / record["file"]).read_bytes())
        self.assertEqual([item["alias"] for item in data["study"]["sources"]], list(builder.ALIASES))

    def test_public_manufacturing_source_must_be_a_real_matching_wdi_archive(self):
        source = self.root / "examples/manufacturing-share"
        manifest = source / "provenance.json"
        original = read_json(manifest)
        output = self.temporary / "bad-source/site"
        manifest.write_text(json.dumps({**original, "data_origin": "synthetic_fixture"}), encoding="utf-8")
        with self.assertRaisesRegex(EvidenceError, "public manufacturing archive"):
            builder.build_site(output, root=self.root)
        self.assertFalse(output.parent.exists())
        shutil.rmtree(source)
        shutil.copytree(self.root / "examples/output-energy-study/inputs/gdp", source)
        with self.assertRaisesRegex(EvidenceError, "public manufacturing archive"):
            builder.build_site(output, root=self.root)
        self.assertFalse(output.parent.exists())

    def test_endpoint_failure_or_payload_limit_leaves_inputs_and_output_untouched(self):
        before = {str(path): path.read_bytes() for path in self.root.glob("examples/**/*") if path.is_file()}
        output = self.temporary / "endpoint-failure/site"
        with patch.object(builder, "endpoint_change", side_effect=EvidenceError("selected endpoint cannot be calculated")):
            with self.assertRaisesRegex(EvidenceError, "selected endpoint"):
                builder.build_site(output, root=self.root)
        self.assertFalse(output.parent.exists())
        with patch.object(builder, "person_change", side_effect=EvidenceError("invalid paired input")):
            with self.assertRaisesRegex(EvidenceError, "invalid paired input"):
                builder.build_site(output, root=self.root)
        self.assertFalse(output.parent.exists())
        with patch.object(builder, "MAX_DATA_BYTES", 100_000):
            with self.assertRaisesRegex(EvidenceError, "Public site data exceeds"):
                builder.build_site(output, root=self.root)
        self.assertFalse(output.parent.exists())
        self.assertEqual(before, {str(path): path.read_bytes() for path in self.root.glob("examples/**/*") if path.is_file()})

    def test_changed_raw_input_fails_without_publication_or_input_writes(self):
        for relative in ("output-energy-study/inputs/gdp/raw/003.json", "noaa-global-co2/raw/co2_annmean_gl.txt",
                         "manufacturing-share/raw/003.json"):
            with self.subTest(archive=relative):
                path = self.root / "examples" / relative
                original = path.read_bytes()
                path.write_bytes(original + b"\n")
                before = {str(p): p.read_bytes() for p in (self.root / "examples").rglob("*") if p.is_file()}
                output = self.temporary / "new-parent/site"
                with self.assertRaises(EvidenceError):
                    builder.build_site(output, root=self.root)
                self.assertFalse(output.parent.exists())
                self.assertEqual(before, {str(p): p.read_bytes() for p in (self.root / "examples").rglob("*") if p.is_file()})
                path.write_bytes(original)

    def test_rebuild_only_changes_report_manifest_hashes_when_export_dates_change(self):
        payloads = []
        provenance_dates = []
        manifest_hashes = []
        for index, stamp in enumerate(("2026-11-30T10:00:00Z", "2026-11-30T11:00:00Z")):
            with patch("eco_evidence.study.utc_now", return_value=stamp), \
                    patch("eco_evidence.core.utc_now", return_value=stamp), \
                    patch("eco_evidence.climate.utc_now", return_value=stamp):
                output, _, data = self.build(f"site-{index}")
            hashes = {}
            with ZipFile(output / data["study"]["downloads"]["bundle"]) as archive:
                for alias in builder.ALIASES:
                    hashes[alias] = hashlib.sha256(archive.read(f"country-study/inputs/{alias}/provenance.json")).hexdigest()
            with ZipFile(output / data["climate"]["downloads"]["bundle"]) as archive:
                hashes["climate"] = hashlib.sha256(archive.read("global-co2/provenance.json")).hexdigest()
            with ZipFile(output / data["manufacturing"]["downloads"]["bundle"]) as archive:
                hashes["manufacturing"] = hashlib.sha256(archive.read("manufacturing-share/provenance.json")).hexdigest()
            self.assertEqual(data["manufacturing"]["source"].pop("original_manifest_sha256"),
                             hashes["manufacturing"])
            manifest_hashes.append(hashes)
            for source in data["study"]["sources"]:
                self.assertEqual(source.pop("original_manifest_sha256"), hashes[source["alias"]])
            for item in data["changes"]["reports"]:
                report = item["report"]
                inputs = report["inputs"] if item["alias"] == "gdp_per_person" else {item["alias"]: report["input"]}
                for alias, overview in inputs.items():
                    self.assertEqual(overview.pop("original_manifest_sha256"), hashes[alias])
            climate_input = data["climate"]["differences"]["input"]
            self.assertEqual(climate_input.pop("original_manifest_sha256"), hashes["climate"])
            # Complete report lineage binds to the particular packaged export.
            # Only that manifest hash changes; all source rows/dates/results and
            # the earlier study/climate presentation data remain byte-stable.
            payloads.append(json.dumps(data, sort_keys=True).encode("utf-8"))
            provenance_dates.append(read_json(output / data["study"]["downloads"]["provenance"])["created_at"])
        self.assertEqual(payloads[0], payloads[1])
        for alias in (*builder.ALIASES, "climate", "manufacturing"):
            self.assertNotEqual(manifest_hashes[0][alias], manifest_hashes[1][alias])
        self.assertNotEqual(provenance_dates[0], provenance_dates[1])

    def test_public_modes_are_independent_of_umask_and_archives_stay_private(self):
        archives = self.root / "examples"
        for path in (archives, *archives.rglob("*")):
            path.chmod(0o700 if path.is_dir() else 0o600)
        before = {str(path): (stat.S_IMODE(path.stat().st_mode), path.read_bytes() if path.is_file() else None)
                  for path in (archives, *archives.rglob("*"))}
        parent = self.temporary / "private-parent"
        parent.mkdir(mode=0o700)
        previous_umask = os.umask(0o077)
        try:
            output, _, data = self.build("private-parent/site")
        finally:
            os.umask(previous_umask)
        for path in (output, *output.rglob("*")):
            with self.subTest(published=str(path.relative_to(output))):
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o755 if path.is_dir() else 0o644)
        self.assertEqual(stat.S_IMODE(parent.stat().st_mode), 0o700)
        self.assertEqual(before, {
            str(path): (stat.S_IMODE(path.stat().st_mode), path.read_bytes() if path.is_file() else None)
            for path in (archives, *archives.rglob("*"))
        })
        # ZIP files are public downloads; reconstructed research files inside
        # those archives were not chmodded as part of hosting preparation.
        with ZipFile(output / data["climate"]["downloads"]["bundle"]) as archive:
            self.assertEqual(stat.S_IMODE(archive.getinfo("global-co2/data.csv").external_attr >> 16), 0o600)

    def test_no_complete_comparison_year_fails_before_publication(self):
        directory = self.root / "examples/output-energy-study/inputs/renewables"
        manifest_path = directory / "provenance.json"
        manifest = read_json(manifest_path)
        raw = next(item for item in manifest["raw_sources"]
                   if "/country/" in item["url"] and "/indicator/" in item["url"])
        path = directory / raw["file"]
        payload = read_json(path)
        # Invent an all-missing variant only within this temporary test copy.
        # Reconstruct through the real exporter instead of mocking its summary.
        for row in payload[1]:
            row["value"] = None
        content = (json.dumps(payload) + "\n").encode("utf-8")
        path.write_bytes(content)
        raw["sha256"] = hashlib.sha256(content).hexdigest()
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        before = {str(item): item.read_bytes() for item in directory.rglob("*") if item.is_file()}
        output = self.temporary / "no-complete-year/site"
        with self.assertRaisesRegex(EvidenceError, "at least one complete comparison year"):
            builder.build_site(output, root=self.root)
        self.assertFalse(output.parent.exists())
        self.assertEqual(before, {str(item): item.read_bytes() for item in directory.rglob("*") if item.is_file()})

    def test_existing_output_and_input_locations_are_protected(self):
        output = self.temporary / "existing"
        output.mkdir()
        for content in (None, "Earlier research"):
            if content:
                (output / "notes.txt").write_text(content)
            with self.assertRaisesRegex(EvidenceError, "already exists"):
                builder.build_site(output, root=self.root)
            if content:
                self.assertEqual((output / "notes.txt").read_text(), content)
        for protected in ("examples/new-site", "web/new-site"):
            with self.assertRaisesRegex(EvidenceError, "outside source"):
                builder.build_site(self.root / protected, root=self.root)
            self.assertFalse((self.root / protected).exists())

    def test_only_allowlisted_assets_are_published_and_symlinks_are_rejected(self):
        (self.root / "web/.env").write_text("PRIVATE_EXAMPLE=not-for-publication\n")
        (self.root / "web/notes.txt").write_text("private local notes\n")
        output, _, _ = self.build()
        self.assertFalse((output / ".env").exists())
        self.assertFalse((output / "notes.txt").exists())
        target = self.root / "web/app.js"
        target.unlink()
        target.symlink_to(self.root / "web/notes.txt")
        with self.assertRaisesRegex(EvidenceError, "symbolic link"):
            builder.build_site(self.temporary / "linked-site", root=self.root)

    def test_missing_or_oversized_asset_fails_before_creating_output(self):
        output = self.temporary / "new-parent/site"
        for name in ("styles.css", "ui.js", "climate.js", "fonts/dm-sans-normal-latin.woff2", "fonts/LICENSE-DM-Sans.txt"):
            with self.subTest(missing=name):
                target = self.root / "web" / name
                content = target.read_bytes()
                target.unlink()
                with self.assertRaises(OSError):
                    builder.build_site(output, root=self.root)
                self.assertFalse(output.parent.exists())
                target.write_bytes(content)
        target = self.root / "web/styles.css"
        target.write_bytes(b"x" * (builder.MAX_ASSET_BYTES + 1))
        with self.assertRaises(EvidenceError):
            builder.build_site(output, root=self.root)
        self.assertFalse(output.parent.exists())

    def test_packaging_failure_removes_the_incomplete_site(self):
        output = self.temporary / "new-parent/site"
        with patch.object(builder, "_zip_directory", side_effect=OSError("simulated disk failure")):
            with self.assertRaisesRegex(OSError, "simulated"):
                builder.build_site(output, root=self.root)
        self.assertFalse(output.exists())
        self.assertEqual(list(output.parent.glob(".site-*")), [])

    def test_command_reports_failure_without_traceback_or_replacing_a_directory(self):
        output = self.temporary / "earlier-work"
        output.mkdir()
        result = subprocess.run([sys.executable, str(ROOT / "scripts/build_site.py"), "--output", str(output)],
                                cwd=self.temporary, text=True, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("Output already exists", result.stderr)
        self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
