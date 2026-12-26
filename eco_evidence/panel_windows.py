"""Consecutive years with a stable set of complete country observations."""

from .core import EvidenceError


def find_panel_windows(rows, min_countries=None):
    """Find all longest windows in a reconstructed panel-coverage ledger.

    Every country in a window must have a complete case in every calendar
    year of that window. By default the threshold includes even countries
    with no complete cases anywhere in the query union.
    """
    countries = set()
    complete_by_year = {}
    for row in rows:
        code = row["country_code"]
        countries.add(code)
        complete = complete_by_year.setdefault(row["year"], set())
        if row["complete_case"]:
            complete.add(code)

    if not countries:
        raise EvidenceError("Panel windows require at least one country-year row.")
    if min_countries is None:
        min_countries = len(countries)
    if type(min_countries) is not int or not 1 <= min_countries <= len(countries):
        raise EvidenceError(
            f"Minimum countries must be an integer from 1 to {len(countries)} "
            "across the selected queries."
        )

    by_minimum = [
        {"minimum_countries": k, "longest_year_count": 0, "window_count": 0}
        for k in range(1, len(countries) + 1)
    ]
    selected = by_minimum[min_countries - 1]
    windows = []
    by_end_year = []
    runs = {}
    previous = None
    for year in sorted(complete_by_year):
        # An absent year breaks every run. Rebuilding with only currently
        # complete codes also breaks runs for individually absent countries.
        if previous != year - 1:
            runs = {}
        runs = {code: runs.get(code, 0) + 1 for code in complete_by_year[year]}
        previous = year

        # At least k countries cover a suffix exactly when the kth longest
        # run covers it. A single ranking gives this length for every k.
        ranked = sorted(runs.values(), reverse=True)
        previous_best = selected["longest_year_count"]
        for summary, duration in zip(by_minimum, ranked):
            # Each end year contributes at most one positive-length period
            # per minimum, regardless of how many country subsets qualify.
            if duration > summary["longest_year_count"]:
                summary["longest_year_count"] = duration
                summary["window_count"] = 1
            elif duration == summary["longest_year_count"]:
                summary["window_count"] += 1

        length = ranked[min_countries - 1] if len(ranked) >= min_countries else 0
        by_end_year.append({
            "year": year,
            "complete_country_count": len(runs),
            "longest_year_count": length,
        })
        if length == 0 or length < previous_best:
            continue
        if length > previous_best:
            windows = []
        windows.append({
            "start_year": year - length + 1,
            "end_year": year,
            "country_codes": sorted(code for code, run in runs.items() if run >= length),
        })

    return {
        "country_count": len(countries),
        "minimum_countries": min_countries,
        "longest_year_count": selected["longest_year_count"],
        "windows": windows,
        "by_minimum_countries": by_minimum,
        "by_end_year": by_end_year,
    }
