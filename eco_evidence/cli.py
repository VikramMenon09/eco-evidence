"""Command-line entry point; no installation needed from the checkout."""

import argparse
import json
import os
from pathlib import Path
import sys

from . import __version__
from .change import endpoint_change
from .change_text import render_change_text
from .climate import ClimateQuery, export_climate
from .climate_differences import annual_mean_differences
from .climate_differences_text import render_climate_differences_text
from .climate_inspection import inspect_climate_bundle
from .climate_inspection_text import render_climate_inspection_text
from .core import BundleReader, EvidenceError, NetworkReader, Query, export_bundle
from .inspection import inspect_bundle, render_text
from .panel import export_panel
from .panel_coverage import inspect_panel_coverage
from .panel_coverage_text import render_panel_coverage_text
from .panel_windows_report import inspect_panel_windows, render_panel_windows_text
from .person_change import format_person_change, person_change
from .quality import quality_bundle, render_quality_text
from .registry import INDICATORS
from .study import export_study


def _write_report_stdout(payload):
    """Write a completed ASCII report and handle failed output streams cleanly."""
    if sys.stdout is None:
        raise OSError("Standard output is closed")
    try:
        sys.stdout.buffer.write(payload)
        sys.stdout.buffer.flush()
    except OSError:
        # Prevent another failed flush from changing the exit code at shutdown.
        stdout_fd = sys.stdout.fileno()
        sink_fd = os.open(os.devnull, os.O_WRONLY)
        # A closed stdout descriptor can be reused by open(). In that case
        # retain it for shutdown flushing instead of closing it a second time.
        if sink_fd != stdout_fd:
            try:
                os.dup2(sink_fd, stdout_fd)
            finally:
                os.close(sink_fd)
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(prog="eco-evidence", description="Create reproducible environmental economics evidence bundles.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("indicators", help="List the reviewed indicator registry (no network).")
    climate = commands.add_parser("climate", help="Fetch or replay NOAA global annual atmospheric CO2, with reported uncertainty.")
    climate.add_argument("--start-year", type=int, required=True)
    climate.add_argument("--end-year", type=int, required=True)
    climate.add_argument("--output", type=Path, required=True,
                         help="New climate bundle directory; never overwrites earlier evidence")
    climate.add_argument("--offline", type=Path,
                         help="Replay a NOAA climate bundle with the same years, with no network requests")
    climate.add_argument("--timeout", type=float, default=15,
                         help="Blocking network-operation timeout in seconds (1–30); one fresh request, no cache")
    climate_inspect = commands.add_parser(
        "climate-inspect", help="Inspect NOAA archives and compare annual means and uncertainty offline.")
    climate_inspect.add_argument("--bundle", type=Path, required=True,
                                 help="NOAA annual global CO2 archive to inspect")
    climate_inspect.add_argument("--baseline", type=Path,
                                 help="Reference archive with the same year query and origin; chronology is not inferred")
    climate_inspect.add_argument("--format", choices=("text", "json"), default="text",
                                 help="Complete report on stdout (default: text); no network or archive writes")
    climate_differences = commands.add_parser(
        "climate-differences", help="Calculate exact adjacent annual-mean CO2 differences offline.")
    climate_differences.add_argument("--bundle", type=Path, required=True,
                                    help="One NOAA annual global CO2 archive; every requested year is retained")
    climate_differences.add_argument("--format", choices=("text", "json"), default="text",
                                    help="Complete report on stdout (default: text); distinct from NOAA growth rates")
    fetch = commands.add_parser("fetch", help="Fetch one indicator, or replay an archived query offline.")
    fetch.add_argument("--indicator", required=True, help="Registry alias or World Bank indicator code")
    fetch.add_argument("--countries", required=True, help="Comma-separated ISO3-style World Bank economy codes, e.g. USA,IND")
    fetch.add_argument("--start-year", type=int, required=True)
    fetch.add_argument("--end-year", type=int, required=True)
    fetch.add_argument("--output", type=Path, required=True, help="New output directory; never overwrites an existing bundle")
    fetch.add_argument("--cache-dir", type=Path, default=Path(".cache/eco-evidence"))
    fetch.add_argument("--refresh", action="store_true", help="Retrieve every page afresh instead of reusing cache entries")
    fetch.add_argument("--offline", type=Path, help="Saved bundle to replay; makes zero network requests")
    fetch.add_argument("--timeout", type=float, default=15, help="Blocking network-operation timeout in seconds (1–30); not a total download deadline")
    panel = commands.add_parser("panel", help="Join 2–3 archived indicators by country and year, entirely offline.")
    panel.add_argument("--bundle", type=Path, action="append", required=True,
                       help="Input evidence bundle; repeat for each distinct indicator")
    panel.add_argument("--output", type=Path, required=True,
                       help="New panel directory; includes coverage and replayable input bundles")
    panel_coverage = commands.add_parser(
        "panel-coverage", help="Inspect joint availability of 2–3 archived indicators without filtering rows.")
    panel_windows = commands.add_parser(
        "panel-windows", help="Find the longest consecutive years with the same complete countries.",
        description="Find consecutive years with complete data for the same countries. "
                    "Compare the longest periods for every minimum country count.")
    panel_windows.add_argument(
        "--min-countries", type=int, action="append", metavar="N",
        help="Show dates and country lists for at least N countries throughout each period "
             "(default: all requested countries)")
    for audit in (panel_coverage, panel_windows):
        audit.add_argument("--bundle", type=Path, action="append", required=True,
                           help="World Bank indicator bundle; repeat for each distinct indicator")
        audit.add_argument("--format", choices=("text", "json"), default="text",
                           help="Complete report on stdout (default: text); no network or archive writes")
    inspect = commands.add_parser("inspect", help="Inspect archived metadata and compare source vintages offline.")
    inspect.add_argument("--bundle", type=Path, required=True, help="Indicator evidence bundle to inspect")
    inspect.add_argument("--baseline", type=Path,
                         help="Reference bundle with the exact same query; compares baseline to bundle")
    inspect.add_argument("--format", choices=("text", "json"), default="text",
                         help="Report format on stdout (default: text); never writes inside an archive")
    quality = commands.add_parser("quality", help="Audit archived World Bank coverage, gaps and review flags offline.")
    quality.add_argument("--bundle", type=Path, required=True, help="One World Bank indicator evidence bundle")
    quality.add_argument("--format", choices=("text", "json"), default="text",
                         help="Complete report on stdout (default: text); flags do not change source values")
    change = commands.add_parser("change", help="Calculate explicit endpoint changes within one World Bank archive offline.")
    change.add_argument("--bundle", type=Path, required=True, help="One World Bank indicator evidence bundle")
    person = commands.add_parser("person-change", help="Compare GDP per person across two archived years offline.")
    person.add_argument("--gdp-bundle", type=Path, required=True, help="GDP in constant 2015 US dollars")
    person.add_argument("--population-bundle", type=Path, required=True, help="Total population for the same query")
    for comparison in (change, person):
        comparison.add_argument("--from-year", type=int, required=True, help="Earlier year in the recorded query")
        comparison.add_argument("--to-year", type=int, required=True, help="Later year in the recorded query")
        comparison.add_argument("--format", choices=("text", "json"), default="text",
                                help="Complete report on stdout (default: text)")
    study = commands.add_parser("study", help="Compare output per person with renewable energy shares offline.")
    study.add_argument("--gdp-bundle", type=Path, required=True)
    study.add_argument("--population-bundle", type=Path, required=True)
    study.add_argument("--renewables-bundle", type=Path, required=True)
    study.add_argument("--output", type=Path, required=True,
                       help="New study directory; retains source inputs and all requested country-years")
    args = parser.parse_args(argv)
    if args.command == "indicators":
        for item in INDICATORS:
            print(f"{item.alias:13} {item.code:18} {item.unit}\n  {item.name}\n  {item.metadata_url}")
        return 0
    try:
        if args.command == "climate-differences":
            report = annual_mean_differences(args.bundle)
            text = (json.dumps(report, indent=2, sort_keys=True) + "\n"
                    if args.format == "json" else render_climate_differences_text(report))
            _write_report_stdout(text.encode("ascii"))
            return 0
        if args.command in ("change", "person-change"):
            if args.command == "person-change":
                report = person_change(args.gdp_bundle, args.population_bundle, args.from_year, args.to_year)
                render = format_person_change
            else:
                report = endpoint_change(args.bundle, args.from_year, args.to_year)
                render = render_change_text
            text = (json.dumps(report, indent=2, sort_keys=True) + "\n"
                    if args.format == "json" else render(report))
            _write_report_stdout(text.encode("ascii"))
            return 0
        if args.command == "panel-windows":
            if args.min_countries and len(args.min_countries) > 1:
                raise EvidenceError("Specify --min-countries only once.")
            threshold = args.min_countries[0] if args.min_countries else None
            report = inspect_panel_windows(args.bundle, threshold)
            text = (json.dumps(report, indent=2, sort_keys=True) + "\n"
                    if args.format == "json" else render_panel_windows_text(report))
            _write_report_stdout(text.encode("ascii"))
            return 0
        if args.command == "panel-coverage":
            report = inspect_panel_coverage(args.bundle)
            text = (json.dumps(report, indent=2, sort_keys=True) + "\n"
                    if args.format == "json" else render_panel_coverage_text(report))
            _write_report_stdout(text.encode("ascii"))
            return 0
        if args.command == "climate-inspect":
            report = inspect_climate_bundle(args.bundle, args.baseline)
            text = (json.dumps(report, indent=2, sort_keys=True) + "\n"
                    if args.format == "json" else render_climate_inspection_text(report))
            _write_report_stdout(text.encode("ascii"))
            return 0
        if args.command == "quality":
            report = quality_bundle(args.bundle)
            text = (json.dumps(report, indent=2, sort_keys=True) + "\n"
                    if args.format == "json" else render_quality_text(report))
            _write_report_stdout(text.encode("ascii"))
            return 0
        if args.command == "climate":
            provenance = export_climate(ClimateQuery(args.start_year, args.end_year), args.output,
                                        offline=args.offline, timeout=args.timeout)
            print(json.dumps({"output": str(args.output.resolve()), "rows": provenance["row_count"],
                              "counts": provenance["counts"], "data_origin": provenance["data_origin"]}, sort_keys=True))
            return 0
        if args.command == "study":
            provenance = export_study(args.gdp_bundle, args.population_bundle, args.renewables_bundle, args.output)
            print(json.dumps({"output": str(args.output.resolve()), "rows": provenance["row_count"],
                              "derived": provenance["derived_count"], "complete_pairs": provenance["pair_complete_count"],
                              "data_origin": provenance["data_origin"]}, sort_keys=True))
            return 0
        if args.command == "inspect":
            report = inspect_bundle(args.bundle, args.baseline)
            if args.format == "json":
                print(json.dumps(report, indent=2, sort_keys=True))
            else:
                print(render_text(report), end="")
            return 0
        if args.command == "panel":
            provenance = export_panel(args.bundle, args.output)
            print(json.dumps({"output": str(args.output.resolve()), "rows": provenance["row_count"],
                              "complete_cases": provenance["complete_case_count"],
                              "indicators": [item["alias"] for item in provenance["inputs"]],
                              "data_origin": provenance["data_origin"]}, sort_keys=True))
            return 0
        if args.offline and args.refresh:
            raise EvidenceError("--offline and --refresh cannot be combined.")
        query = Query(args.indicator, tuple(code.strip().upper() for code in args.countries.split(",")),
                      args.start_year, args.end_year)
        reader = BundleReader(args.offline) if args.offline else NetworkReader(args.cache_dir, refresh=args.refresh, timeout=args.timeout)
        provenance = export_bundle(query, reader, args.output)
    except (EvidenceError, OSError) as exc:
        print(f"eco-evidence: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"output": str(args.output.resolve()), "rows": provenance["row_count"],
                      "counts": provenance["counts"], "data_origin": provenance["data_origin"]}, sort_keys=True))
    return 0
