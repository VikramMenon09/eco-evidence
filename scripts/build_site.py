"""Build the public research interface from validated, attributed local archives.

The browser receives presentation data, never a second implementation of the
research calculations. This script makes no network requests and publishes a
new directory only after reconstruction, asset checks and packaging succeed.
"""

import argparse
import csv
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from eco_evidence import __version__
from eco_evidence.archive import read_bundle
from eco_evidence.change import endpoint_change
from eco_evidence.climate import ClimateQuery, export_climate
from eco_evidence.climate_differences import annual_mean_differences
from eco_evidence.core import EvidenceError, Query, export_bundle, read_bounded_file
from eco_evidence.inspection import inspect_bundle
from eco_evidence.panel import _FrozenReader
from eco_evidence.person_change import person_change
from eco_evidence.study import export_study


MAX_ASSET_BYTES = 5_000_000
MAX_ATTRIBUTION_BYTES = 200_000
MAX_DATA_BYTES = 5_000_000
MAX_SITE_BYTES = 25_000_000
ALIASES = ("gdp", "population", "renewables")
COUNTRIES = ["BRA", "CAN", "DEU", "IND", "USA", "ZAF"]
REQUIRED_ASSETS = (
    "index.html", "app.js", "ui.js", "changes.js", "climate.js", "styles.css", "fonts.css", "favicon.svg",
    "fonts/dm-sans-normal-latin.woff2", "fonts/dm-sans-normal-latin-ext.woff2",
    "fonts/instrument-serif-normal-latin.woff2", "fonts/instrument-serif-normal-latin-ext.woff2",
    "fonts/instrument-serif-italic-latin.woff2", "fonts/instrument-serif-italic-latin-ext.woff2",
    "fonts/LICENSE-DM-Sans.txt", "fonts/LICENSE-Instrument-Serif.txt", "fonts/SOURCES.json",
)
STUDY_DOWNLOADS = {
    "csv": "downloads/study.csv", "bundle": "downloads/country-study.zip",
    "provenance": "downloads/study-provenance.json", "attribution": "downloads/country-ATTRIBUTION.md",
}
MANUFACTURING_DOWNLOADS = {
    "csv": "downloads/manufacturing-share.csv", "bundle": "downloads/manufacturing-share.zip",
    "provenance": "downloads/manufacturing-provenance.json",
    "attribution": "downloads/manufacturing-ATTRIBUTION.md",
}
CLIMATE_DOWNLOADS = {
    "csv": "downloads/global-co2.csv", "bundle": "downloads/global-co2.zip",
    "differences": "downloads/global-co2-differences.json",
    "provenance": "downloads/climate-provenance.json", "attribution": "downloads/climate-ATTRIBUTION.md",
}


def _json_bytes(value):
    content = (json.dumps(value, ensure_ascii=True, indent=2, sort_keys=True) + "\n").encode("utf-8")
    if len(content) > MAX_DATA_BYTES:
        raise EvidenceError("Public site data exceeds the 5 MB limit; no rows are dropped.")
    return content


def _read_asset(directory, relative, limit):
    path = directory / relative
    # This is an explicit public-asset allowlist. Do not follow a link from a
    # public filename to private local material, including a linked parent.
    for item in (path, *path.parents):
        if item.is_symlink():
            raise EvidenceError(f"Public asset must not use a symbolic link: {relative}")
        if item == directory:
            break
    return read_bounded_file(path, limit)


def _assets(root):
    directory = root / "web"
    return {name: _read_asset(directory, name, MAX_ASSET_BYTES) for name in REQUIRED_ASSETS}


def _read_rows(path):
    content = read_bounded_file(path, MAX_DATA_BYTES).decode("utf-8")
    rows = list(csv.DictReader(io.StringIO(content)))
    for row in rows:
        row["year"] = int(row["year"])
    return rows


def _zip_directory(directory, destination):
    with ZipFile(destination, "x", compression=ZIP_DEFLATED) as archive:
        for path in sorted(directory.rglob("*")):
            if path.is_file():
                archive.write(path, arcname=str(Path(directory.name) / path.relative_to(directory)))


def _study(root, temporary):
    source = root / "examples/output-energy-study"
    output = temporary / "country-study"
    provenance = export_study(*(source / "inputs" / alias for alias in ALIASES), output)
    if provenance["data_origin"] != "worldbank_api" or provenance["query"] != {
        "countries": COUNTRIES, "start_year": 2019, "end_year": 2023,
    }:
        raise EvidenceError("The public country study must match the attributed six-country 2019–2023 extract.")
    rows = _read_rows(output / "study.csv")
    summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
    sources = []
    for alias in ALIASES:
        overview = inspect_bundle(output / "inputs" / alias)["bundle"]
        # Inspect the newly reconstructed embedded snapshots, so the public
        # metadata and packaged records describe the same validated bytes.
        sources.append({"alias": alias, **{key: overview[key] for key in (
            "query", "indicator", "source", "counts", "raw_sources", "licensing", "original_manifest_sha256",
        )}})
    complete_years = [item["year"] for item in summary["by_year"]
                      if item["pair_complete_count"] == item["row_count"]]
    if not complete_years:
        raise EvidenceError("The public country study needs at least one complete comparison year; no site was published.")
    names = {row["country_code"]: row["gdp_country_name"] for row in rows}
    attribution = _read_asset(source, "ATTRIBUTION.md", MAX_ATTRIBUTION_BYTES)
    (output / "ATTRIBUTION.md").write_bytes(attribution)
    return {
        "title": "Output per person and renewable energy", "data_origin": provenance["data_origin"],
        "query": provenance["query"], "countries": [{"code": code, "name": names[code]} for code in COUNTRIES],
        "years": [item["year"] for item in summary["by_year"]],
        "default_year": max(complete_years),
        "rows": rows, "summary": summary, "calculation": provenance["calculation"],
        "interpretation": provenance["interpretation"], "sources": sources,
        "retrieved_at": sorted({raw["retrieved_at"] for source in sources for raw in source["raw_sources"]}),
        "downloads": dict(STUDY_DOWNLOADS),
    }, output, attribution


def _climate(root, temporary):
    source = root / "examples/noaa-global-co2"
    output = temporary / "global-co2"
    export_climate(ClimateQuery(2020, 2026), output, offline=source)
    # Use the exact manifest shipped in global-co2.zip. The report already
    # contains the inspected source rows, so both views share one reconstruction.
    differences = annual_mean_differences(output)
    overview = differences["input"]
    if overview["data_origin"] != "noaa_gml":
        raise EvidenceError("The public climate record must use the attributed NOAA archive.")
    attribution = _read_asset(source, "ATTRIBUTION.md", MAX_ATTRIBUTION_BYTES)
    (output / "ATTRIBUTION.md").write_bytes(attribution)
    return {
        "title": "Global atmospheric CO₂", "data_origin": overview["data_origin"],
        "query": overview["query"], "years": [row["year"] for row in overview["rows"]],
        "rows": overview["rows"], "source": overview["source"], "counts": overview["counts"],
        "raw_source": overview["raw_source"], "retrieved_at": [overview["raw_source"]["retrieved_at"]],
        "downloads": dict(CLIMATE_DOWNLOADS), "differences": differences,
    }, output, attribution


def _manufacturing(root, temporary):
    # The manufacturing extract has its own retrieval dates and attribution.
    # Keep it separate from the inputs and calculations of the original study.
    source = root / "examples/manufacturing-share"
    archive = read_bundle(source)
    if (archive["query"] != Query("manufacturing", tuple(COUNTRIES), 2019, 2023)
            or archive["provenance"]["data_origin"] != "worldbank_api"):
        raise EvidenceError("The public manufacturing archive must match the six-country 2019–2023 WDI extract.")
    output = temporary / "manufacturing-share"
    export_bundle(archive["query"], _FrozenReader(archive["snapshots"]), output)
    attribution = _read_asset(source, "ATTRIBUTION.md", MAX_ATTRIBUTION_BYTES)
    (output / "ATTRIBUTION.md").write_bytes(attribution)
    return {
        "source": inspect_bundle(output)["bundle"], "rows": _read_rows(output / "data.csv"),
        "downloads": dict(MANUFACTURING_DOWNLOADS),
    }, output, attribution


def _changes(study_directory, manufacturing_directory, years):
    # Read the reconstructed snapshots that travel in the two source ZIPs.
    # Their manifest hashes bind each report to that exact packaged input, not
    # to the earlier input manifest or an independently rebuilt copy.
    reports = []
    inputs = {alias: study_directory / "inputs" / alias for alias in ALIASES}
    inputs["manufacturing"] = manufacturing_directory
    for alias in (*ALIASES, "gdp_per_person", "manufacturing"):
        for from_year in years:
            for to_year in years:
                if from_year >= to_year:
                    continue
                reports.append({
                    "alias": alias, "from_year": from_year, "to_year": to_year,
                    "download": f"downloads/changes/{alias}-{from_year}-{to_year}.json",
                    "report": (person_change(inputs["gdp"], inputs["population"], from_year, to_year)
                               if alias == "gdp_per_person"
                               else endpoint_change(inputs[alias], from_year, to_year)),
                })
    return {"schema_version": 1, "default_indicator": "renewables",
            "default_from_year": 2019, "default_to_year": 2021, "reports": reports}


def build_site(output, *, root=ROOT):
    """Return a concise build receipt; never replace an existing destination.

    ``root`` supports isolated build tests. The command-line interface always
    builds this checkout's committed, attributed example archives.
    """
    root = Path(root).resolve()
    output = Path(output)
    if output.exists() or output.is_symlink():
        raise EvidenceError("Output already exists; choose a new directory to preserve earlier work.")
    resolved_output = output.resolve()
    if any(resolved_output.is_relative_to((root / name).resolve()) for name in ("examples", "web")):
        raise EvidenceError("Site output must be outside source archives and web assets.")
    assets = _assets(root)
    with tempfile.TemporaryDirectory(prefix="eco-site-data-") as workspace:
        temporary = Path(workspace)
        study, study_directory, study_attribution = _study(root, temporary)
        climate, climate_directory, climate_attribution = _climate(root, temporary)
        manufacturing, manufacturing_directory, manufacturing_attribution = _manufacturing(root, temporary)
        changes = _changes(study_directory, manufacturing_directory, study["years"])
        public_data = _json_bytes({"schema_version": 1, "tool_version": __version__,
                                  "study": study, "climate": climate, "manufacturing": manufacturing,
                                  "changes": changes})
        report_downloads = {item["download"]: _json_bytes(item["report"]) for item in changes["reports"]}
        report_downloads[climate["downloads"]["differences"]] = _json_bytes(climate["differences"])
        # Inputs are validated before the destination parent or staging folder
        # is created. This does not fetch fresh observations or change inputs.
        output.parent.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(prefix=f".{output.name}-", dir=output.parent))
        try:
            for name, content in assets.items():
                destination = staging / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(content)
            (staging / "data.json").write_bytes(public_data)
            (staging / "downloads").mkdir()
            (staging / "downloads/changes").mkdir()
            for relative, content in report_downloads.items():
                (staging / relative).write_bytes(content)
            for bundle, directory, attribution, csv_name in (
                (study, study_directory, study_attribution, "study.csv"),
                (manufacturing, manufacturing_directory, manufacturing_attribution, "data.csv"),
                (climate, climate_directory, climate_attribution, "data.csv"),
            ):
                downloads = bundle["downloads"]
                (staging / downloads["csv"]).write_bytes(read_bounded_file(directory / csv_name, MAX_DATA_BYTES))
                (staging / downloads["provenance"]).write_bytes(read_bounded_file(directory / "provenance.json", MAX_DATA_BYTES))
                (staging / downloads["attribution"]).write_bytes(attribution)
                _zip_directory(directory, staging / downloads["bundle"])
            total_bytes = sum(path.stat().st_size for path in staging.rglob("*") if path.is_file())
            if total_bytes > MAX_SITE_BYTES:
                raise EvidenceError("Public site exceeds the 25 MB limit; nothing was published.")
            # A public hosting artifact must remain readable with a restrictive
            # caller umask. Normalize only this new staging tree; input archives,
            # private reconstruction folders and the destination parent retain
            # their existing permissions.
            for path in staging.rglob("*"):
                path.chmod(0o755 if path.is_dir() else 0o644)
            staging.chmod(0o755)
            if output.exists() or output.is_symlink():
                raise EvidenceError("Output appeared during the build; refusing to replace it.")
            staging.rename(output)
        except BaseException:
            shutil.rmtree(staging, ignore_errors=True)
            raise
    return {"output": str(output), "tool_version": __version__, "country_rows": len(study["rows"]),
            "manufacturing_rows": len(manufacturing["rows"]),
            "climate_rows": len(climate["rows"]), "change_reports": len(changes["reports"]),
            "network_requests": 0, "bytes": total_bytes}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build the research website offline from validated example archives.")
    parser.add_argument("--output", type=Path, default=Path("build/site"), help="new output directory (default: build/site)")
    args = parser.parse_args(argv)
    try:
        result = build_site(args.output)
    except (EvidenceError, OSError, ValueError) as exc:
        print(f"Site build failed: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
